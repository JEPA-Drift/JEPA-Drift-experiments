import argparse
import fcntl
import hashlib
import os
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

from experiments.jepa_g1_followup import ENV, cgroup_path, cpu, encode, read, sha, unchanged, write


ROOT=Path(__file__).resolve().parents[1]
PACK=Path("/home/m53/jepa_explore_20261214/jepa_g1_suite_20261214")
PERMISSION=PACK/"handover/C_PERMISSION.json"
LOCK=Path("/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock")
RESULTS=ROOT/"results/jepa_g1_transfer_detect"
LOGS=ROOT/"logs/jepa_g1_transfer_detect"
CONFIG=ROOT/"configs/jepa_g1_transfer_detect.json"
SOURCES=("configs/jepa_g1_transfer_detect.json","experiments/jepa_g1_transfer_detect.py",
         "experiments/jepa_g1_transfer_detect_metrics.py","experiments/jepa_g1_transfer_detect_work.py",
         "experiments/jepa_g1_transfer_detect_scan.py","tests/test_jepa_g1_transfer_detect.py",
         "tools/ops/run_jepa_g1_transfer_detect.sh")
AUDITOR=ROOT/"tools/ops/audit_jepa_g1_transfer_detect.py"
STOPS=(PACK/"STOP",PACK.parent/"STOP",PACK.parent/"complement_20261214/STOP")
SUPPORT=("lock-check","tests","profile","plan-n","audit","export-t1","export")
PHASES=("T1-R","T1-N",*(f"T2-{s}-{a}" for s in ("R","N") for a in ("cal","hold","alt","summary")),*SUPPORT)
STOP=False


def manifests(config):
    return [ROOT/"results"/folder/config[key]/"MANIFEST.sha256"
            for folder,key in (("jepa_g1_explore","parent"),("jepa_g1_followup","followup"))]


def seed_book(config):
    seeds=[]
    for kind in ("T1-R","T1-N","T2-R","T2-N"):
        settings=config[kind]
        for panel in (0,1):
            if kind.startswith("T1"):
                roles=[(role,index) for role in range(1,6)
                       for index in range(settings["banks"] if role==3 else 1)]
            else:
                block=config["block"]
                roles=[(role,family,k) for role,count,families in ((1,settings["cal"],[0]),(2,settings["hold"],[0]),
                                                                (3,settings["alt"],range(1,5)))
                       for family in families for k in range((count+block-1)//block)]
                roles.extend((4,family,0) for family in range(1,5))
            seeds.extend(dict(phase=kind,words=[settings["root"],panel,*parts]) for parts in roles)
    if len({tuple(row["words"]) for row in seeds})!=len(seeds):
        raise ValueError("colliding cohort addresses")
    return seeds


def describe():
    config=read(CONFIG)
    unchanged(config)
    for source in manifests(config):
        subprocess.run(["sha256sum","--strict","--status","-c",source],cwd=ROOT,check=True)
    subprocess.run(["sha256sum","--strict","--status","-c","SHA256SUMS.txt"],cwd=PACK,check=True)
    source_hashes={name:sha(ROOT/name) for name in SOURCES}
    binding=dict(config=config, sources=source_hashes, seeds=seed_book(config),
                 parents={str(p.relative_to(ROOT)):sha(p) for p in manifests(config)},
                 pack={name:sha(PACK/name) for name in ("SHA256SUMS.txt","03_JX_EXECUTION.md","04_AUDITEUR_INDEPENDANT.md",
                                                        "05_SPEC.md","local_transfer/PROTOCOL.md","local_detection/PROTOCOL.md")},
                 environment=dict(python=sys.version.split()[0],env=ENV))
    result=RESULTS/hashlib.sha256(encode(binding)).hexdigest()
    write(result/"protocol.json",binding)
    write(result/"source_manifest.json",source_hashes)
    write(result/"seed_registry.json",binding["seeds"])
    write(result/"parent_bindings.json",binding["parents"])
    print(result)


def check_sources(design):
    config=read(CONFIG)
    unchanged(config)
    binding=read(design/"protocol.json")
    if (design.resolve().parent!=RESULTS or hashlib.sha256(encode(binding)).hexdigest()!=design.name
            or config!=binding["config"] or read(design/"seed_registry.json")!=binding["seeds"]):
        raise ValueError("design binding differs")
    for base,key in ((ROOT,"sources"),(ROOT,"parents"),(PACK,"pack")):
        for name,value in binding[key].items():
            if sha(base/name)!=value:
                raise ValueError(f"{key} hash differs: {name}")
    return config


def stopped():
    return STOP or any(os.path.lexists(p) for p in STOPS)


def permission():
    if stopped():
        raise InterruptedError("STOP")
    record=read(PERMISSION)
    if (record["source_session_uuid"]!="01a26860-43e4-7f51-a380-2717128f3e7a"
            or record["source_commit"]!=read(CONFIG)["base"] or record["permission_version"]<=5
            or record["permission_scope"]!="JEPA_G1_SUITE_T1_T2"
            or record["specification"]["sha256"]!=sha(PACK/"05_SPEC.md")
            or record["resource_mandate"]["sha256"]!=sha(PACK/"02_C_RESSOURCES.md")
            or record["allow_numeric_start"] is not True or record["pca_priority_reserved"] is not False
            or Path(record["lock_realpath"])!=LOCK or Path(record["supervisor_entrypoint"]).resolve()!=ROOT/SOURCES[-1]
            or Path(record["interpreter_realpath"]).resolve()!=Path(sys.executable).resolve()
            or record["parent_spent_cpu_s"]<read(CONFIG)["parent_min_consumed_cpu_s"]
            or record["max_workers"]!=1 or record["threads_per_worker"]!=1
            or not 0<record["memory_bytes"]<=8*2**30 or not 15<record["wall_cap_per_invocation_s"]<=600):
        raise InterruptedError("fresh suite C permission does not admit this invocation")
    return record


def spending(current=None):
    records=[]
    for marker in LOGS.glob("jx-*/active"):
        if marker.parent==current:
            continue
        row=read(marker.parent/"receipt.json")
        if row["cpu_usage_us"] is None or not row["drained"]:
            raise RuntimeError(f"unclosed accounting {marker.parent}")
        records.append(row)
    return records


def remaining(record,phase,rows,config):
    used=sum(r["cpu_usage_us"] for r in rows)/1e6
    phase_used=sum(r["cpu_usage_us"] for r in rows if r["budget_phase"]==phase)/1e6
    cap=min(config["additional_cap_cpu_s"],record["additional_cap_cpu_s"],
            min(config["aggregate_cap_cpu_s"],record["aggregate_cap_cpu_s"])-record["parent_spent_cpu_s"])
    phase_caps=record["phase_caps_cpu_s"]
    phase_cap=phase_caps.get(phase,phase_caps.get("qualification_review_export") if phase=="support" else None)
    if phase_cap is None:
        raise ValueError(f"C has no cap for {phase}")
    return min(cap-used,min(config["phase_cpu_s"][phase],phase_cap)-phase_used),used,phase_used


def stop_signal(_sig,_frame):
    global STOP
    STOP=True


def allowed():
    return not stopped() and PERMISSION.is_file() and sha(PERMISSION)==os.environ.get("JX_SUITE_NUMERIC")


def supervise(args):
    design,action,job=args.design,args.action,args.job
    config=check_sources(design)
    record=permission()
    digest=sha(PERMISSION)
    group=cgroup_path()
    if not group.name.startswith("jepa-jx-suite-") or not group.name.endswith(".service"):
        raise RuntimeError("unscoped numerical cgroup")
    wall=float(os.environ["JX_UNIT_WALL"])
    fd=os.open(LOCK,os.O_RDONLY|os.O_NOFOLLOW)
    if fd!=9:
        os.dup2(fd,9)
        os.close(fd)
    observed=os.fstat(9)
    lock=record.get("lock_identity") or read(PACK.parent/"handover/C_READY.json")["lock"]
    if not stat.S_ISREG(observed.st_mode) or (observed.st_dev,observed.st_ino)!=(lock["device"],lock["inode"]):
        raise RuntimeError("physical lock identity differs")
    fcntl.flock(9,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if (permission()!=record or sha(PERMISSION)!=digest or int((group/"memory.max").read_text())!=record["memory_bytes"]
            or float(record["wall_cap_per_invocation_s"])!=wall):
        raise InterruptedError("C permission changed before lock qualification")
    start=time.monotonic()
    check_sources(design)
    rows=spending()
    if action!="lock-check" and not any(r["action"]=="lock-check" and r["exit_code"]==0 and
                                        r["design_id"]==design.name and r["permission_sha256"]==digest for r in rows):
        raise InterruptedError("lock qualification required for the current design and permission")
    category=action[:2] if action not in SUPPORT else "support"
    budget,spent,phase_spent=remaining(record,category,rows,config)
    if budget<3:
        raise InterruptedError("NOT_STARTED_RESOURCE")
    if action.startswith("T2-N") and action.endswith("-cal"):
        plan=read(design/"T2-N/decision.json")
        if plan["permission_sha256"]!=digest or plan["status"]!="ADMITTED":
            raise InterruptedError("NOT_STARTED_RESOURCE")
        if not any(r["action"]=="T2-N-cal" for r in rows) and budget<plan["projected_cpu_s"]:
            raise InterruptedError("NOT_STARTED_RESOURCE")
    env={**os.environ,**ENV,"JX_SUITE_NUMERIC":digest,"JX_SUITE_JOB":str(job),"MPLCONFIGDIR":str(job/"matplotlib")}
    env.pop("PYTHONPATH",None)
    env.pop("PYTHONHOME",None)
    work=[sys.executable,"-B","-m","experiments.jepa_g1_transfer_detect","inner",action,str(design)]
    if args.panel is not None:
        work+=["--panel",str(args.panel)]
    if action=="audit":
        if sha(AUDITOR)!=(design/"auditor.sha256").read_text().strip():
            raise ValueError("auditor binding differs")
        work=[sys.executable,"-B","-m","tools.ops.audit_jepa_g1_transfer_detect",str(design)]
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,stop_signal)
    cpu(group)
    (job/"active").touch(exist_ok=False)
    child=None
    result,reason=74,"SUPERVISOR_ERROR"
    try:
        child=subprocess.Popen(work,cwd=ROOT,env=env,pass_fds=(9,),start_new_session=True)
        requested=None
        while child.poll() is None:
            use=cpu(group)/1e6
            revoked=stopped() or not PERMISSION.is_file() or sha(PERMISSION)!=digest
            limit=use>=budget-2 or time.monotonic()-start>=wall-18
            if requested is None and (revoked or limit):
                requested=time.monotonic()
                reason="RESOURCE_REVOKED_OR_STOP" if revoked else "PARTIAL_BUDGET"
                try:
                    os.killpg(child.pid,signal.SIGTERM)
                except ProcessLookupError:
                    pass
            if requested is not None and (time.monotonic()-requested>2 or use>=budget-.25):
                try:
                    os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
            time.sleep(.15)
        result=child.wait()
        if requested is None:
            reason="COMPLETE" if result==0 else "CHILD_FAILED"
    except (OSError,KeyError) as error:
        print(f"Supervisor incident: {error}",file=sys.stderr)
        reason="CPU_OR_PROCESS_COUNTER_LOST"
    finally:
        if child is not None and child.poll() is None:
            try:
                os.killpg(child.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
        drained={int(p) for p in (group/"cgroup.procs").read_text().split()}=={os.getpid()}
        observed=None if reason=="CPU_OR_PROCESS_COUNTER_LOST" else cpu(group)
        if observed is None or not drained or observed/1e6>budget:
            result=74
        write(job/"receipt.json",dict(action=action,panel=args.panel,design_id=design.name,budget_phase=category,
              cpu_usage_us=observed,previous_spent_s=spent,previous_phase_spent_s=phase_spent,
              budget_remaining_s=budget,memory_peak_bytes=int((group/"memory.peak").read_text()),
              wall_s=time.monotonic()-start,permission_sha256=digest,exit_code=result,
              reason=reason,drained=drained,cgroup=str(group)))
    return result if result>=0 else 128-result


def inner(args):
    config=check_sources(args.design)
    if (not allowed() or not cgroup_path().name.startswith("jepa-jx-suite-")
            or not os.path.samefile("/proc/self/fd/9",LOCK)
            or any(os.environ.get(key)!=value for key,value in ENV.items())):
        raise InterruptedError("unqualified lock or runtime")
    permission()
    if args.action=="lock-check":
        fd=os.open(LOCK,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        finally:
            os.close(fd)
        raise RuntimeError("a second descriptor acquired the common lock")
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,stop_signal)
    from experiments import jepa_g1_transfer_detect_work as work

    return work.run(args,config,allowed,lambda:spending(Path(os.environ["JX_SUITE_JOB"])),permission,remaining)


def main():
    parser=argparse.ArgumentParser(description="Frozen G1 transfer and sequential diagnostic under the shared cgroup.")
    parser.add_argument("mode",choices=("describe","admission","supervise","inner"))
    parser.add_argument("action",nargs="?",choices=PHASES)
    parser.add_argument("design",nargs="?",type=Path)
    parser.add_argument("--job",type=Path)
    parser.add_argument("--panel",type=int,choices=(0,1))
    args=parser.parse_args()
    try:
        if args.mode=="describe":
            describe()
            return 0
        if args.mode=="admission":
            check_sources(args.design)
            record=permission()
            spending()
            print(encode(record).decode())
            return 0
        return supervise(args) if args.mode=="supervise" else inner(args)
    except (InterruptedError,FileNotFoundError,BlockingIOError) as error:
        print(f"Admission or phase stopped: {error}",file=sys.stderr)
        return 75


if __name__=="__main__":
    sys.exit(main())
