import itertools
import math
import time

import numpy as np
import pandas as pd

from experiments import jepa_gaussian_data as history, pca_info_online as pio
from experiments import jepa_g1_transfer_detect_metrics as m
from experiments.jepa_g1_transfer_detect_work import (PACK, PCA, array_sha, check_allowed, emit,
    enforce, monitors, read, rng, sha, signed_result, table, write)


IDS=["panel","variant","seed"]
FAMILIES=tuple((name,pio.DRIFT_FAMILIES[name][1]) for name in history.FAMILIES)
ROLES={"cal":1,"hold":2,"alt":3}


def prior(config):
    return 2*math.log(config["horizon"]/config["alpha"])/(config["horizon"]*config["dimension"])


def directions(generator,support,n):
    """Draw the original whitened shifts, including the balanced sign design."""
    data=np.zeros((n,239))
    if support is None:
        z=generator.standard_normal((n,20))
        data[:,1:21]=z/np.linalg.norm(z,axis=1)[:,None]
    else:
        enforce(n%16==0,"unbalanced sign profile request")
        profiles=np.array(list(itertools.product((-1.,1.),repeat=4)))/2
        data[:,np.array(support)-1]=np.tile(profiles,(n//16,1))[generator.permutation(n)]
    np.testing.assert_allclose(np.sum(data**2,axis=1),1.,atol=1e-12,rtol=0.)
    return data


def monitor_seal(config,design,allowed):
    root,panels,bindings=monitors(config,design,allowed)
    dest=design/"T2_monitor"
    dest.mkdir(exist_ok=True)
    identity=[{k:v for k,v in row.items()} for row in bindings]
    signed_result(dest/"fit_seal.json",dict(state="ALL_MONITORS_FROZEN",fit_inventory=identity,
                                           s2=prior(config),horizon=config["horizon"]))
    emit(dest/"fit_inventory.csv",bindings)
    return root,panels,dest


def profile(config,design,allowed):
    root,panels,_=monitor_seal(config,design,allowed)
    generator=rng(2026121411,10)
    block=config["block"]
    start=time.process_time()
    repetitions=4
    for data in range(repetitions):
        check_allowed(allowed)
        raw=generator.standard_normal((block,config["horizon"],239))@root.T
        for rep in panels[data%2]["reps"]:
            m.scan(raw@rep["M"].T-rep["center"],prior(config))
    draw_cpu=(time.process_time()-start)/repetitions
    write(design/"profile.json",dict(block_cpu_s=draw_cpu,block=block,representations_per_block=7,
                                     repetitions=repetitions,kernel="NUMPY_PREFIX_GRAM",seed_words=[2026121411,10]))


def plan_n(config,design,spending,permission,remaining):
    profile=read(design/"profile.json")
    R=read(design/"T2-R/status.json")
    enforce(R["state"]=="COMPLETE_REPRODUCED","T2-R must reproduce before opening T2-N")
    block=config["block"]

    def nblocks(kind):
        c=config[kind]
        return 2*(math.ceil(c["cal"]/block)+math.ceil(c["hold"]/block)+4*math.ceil(c["alt"]/block))

    rows=spending()
    record=permission()
    budget,_,_=remaining(record,"T2",rows,config)
    used=sum(r["cpu_usage_us"] for r in rows if r["action"].startswith("T2-R-"))/1e6
    predicted=max(used*nblocks("T2-N")/nblocks("T2-R"),profile["block_cpu_s"]*nblocks("T2-N"))
    predicted=config["resource_projection_margin"]*predicted
    hpanel=math.ceil(config["T2-N"]["hold"]/block)*profile["block_cpu_s"]*config["resource_projection_margin"]+15
    permit=predicted<budget-3 and hpanel<record["wall_cap_per_invocation_s"]-18
    write(design/"T2-N/decision.json",dict(status="ADMITTED" if permit else "NOT_STARTED_RESOURCE",
                projected_cpu_s=predicted,remaining_cpu_s=budget,projected_max_panel_wall_s=hpanel,
                permission_sha256=sha(PACK/"handover/C_PERMISSION.json"),block_cpu_s=profile["block_cpu_s"]))


def batches(location,kind,stage,panel,family,n,root_seed,block,horizon,root,representations,s2,thresholds,
            shift,units,raw_kl,allowed):
    role=ROLES[stage]
    for index,start in enumerate(range(0,n,block)):
        check_allowed(allowed)
        path=location/f"{stage}-{panel}-{family}-{index:03}.json"
        size=min(block,n-start)
        words=[root_seed,panel,role,family,index]
        identity=dict(panel=panel,role=role,family=family,block=index,start=start,n=size,words=words)
        if path.is_file():
            saved=read(path)
            enforce(saved["identity"]==identity and len(saved["arms"])==7 and
                    all(len(x["values"])==size for x in saved["arms"]),f"block binding: {path.name}")
            continue
        raw=rng(*words).standard_normal((size,horizon,239))@root.T
        if shift is not None:
            raw+=shift[start:start+size,None,:]
        raw_sha=array_sha(raw)
        arms=[]
        for rep in representations:
            label=(rep["variant"],rep["seed"])
            scores=m.scan(raw@rep["M"].T-rep["center"],s2)
            payload=dict(variant=label[0],seed=label[1])
            if stage=="cal":
                payload["values"]=scores.max(axis=1).tolist()
            else:
                threshold=thresholds[(panel,*label)]
                payload["values"]=m.first_hits(scores,threshold).tolist()
                if kind=="T2-R":
                    payload["boundary_distance"]=np.min(np.abs(scores-threshold),axis=1).tolist()
                if units is not None:
                    retention=np.sum((units[start:start+size]@rep["basis"].T)**2,axis=1)
                    enforce(np.isfinite(retention).all() and (retention<=1+1e-8).all(),(panel,label,family,"DPI"))
                    payload["I_Z"]=(raw_kl*retention).tolist()
            arms.append(payload)
        write(path,dict(identity=identity,raw_sha=raw_sha,arms=arms))


def rows_from_blocks(location,stage):
    rows,cohorts=[],[]
    for path in sorted(location.glob(f"{stage}-*.json")):
        block=read(path)
        keys=block["identity"]
        cohorts.append(dict(keys,raw_sha=block["raw_sha"]))
        for arm in block["arms"]:
            for i,value in enumerate(arm["values"]):
                row=dict(panel=keys["panel"],variant=arm["variant"],seed=arm["seed"],
                         path=keys["start"]+i,raw_sha=block["raw_sha"])
                if stage=="cal":
                    row["maximum"]=value
                else:
                    row["first_hit"]=value
                    if "boundary_distance" in arm:
                        row["boundary_distance"]=arm["boundary_distance"][i]
                    if stage=="alt":
                        row["family"]=FAMILIES[keys["family"]-1][0]
                        row["I_Z"]=arm["I_Z"][i]
                rows.append(row)
    return rows,cohorts


def seal_cal(config,design,kind,location):
    path=design/kind
    rows,_=rows_from_blocks(location,"cal")
    n=config[kind]["cal"]
    data=pd.DataFrame(rows)
    enforce(len(data)==14*n,(kind,"CAL cardinality",len(data),14*n))
    results=[]
    for (panel,variant,seed),g in data.groupby(IDS,sort=True):
        values=g.sort_values("path").maximum.to_numpy()
        enforce(len(values)==n and len(g.path.unique())==n,(kind,panel,variant,seed,"CAL identity"))
        boundary,threshold,rank=m.rank_threshold(values,config["alpha"])
        results.append(dict(panel=int(panel),variant=variant,seed=int(seed),n=n,r=rank,boundary=boundary,
                            threshold=threshold,exceedances=int((values>=threshold).sum()),
                            rank_bound=(rank+1)/(n+1),maxima_sha=array_sha(values)))
    emit(path/"cal_maxima.csv",rows)
    emit(path/"calibration.csv",results)
    if kind=="T2-R":
        local=table(PACK/"local_detection/results_v2/calibration.csv").set_index(IDS).sort_index()
        current=pd.DataFrame(results).set_index(IDS).sort_index()
        pd.testing.assert_index_equal(local.index,current.index)
        delta=np.abs(current.threshold-local.threshold)
        cmp=current.assign(reference=local.threshold,abs_error=delta).reset_index()
        emit(path/"cal_replay_check.csv",cmp.to_dict(orient="records"))
        enforce((delta<=config["reproduction_atol"]).all() and (current.exceedances==local.exceedances).all(),
                (kind,"CAL reproduction",float(delta.max())))
    signed_result(path/"cal_seal.json",dict(state="ALL_THRESHOLDS_FROZEN",calibration_sha=sha(path/"calibration.csv"),
                                            maxima_sha=sha(path/"cal_maxima.csv"),
                                            monitor_sha=sha(design/"T2_monitor/fit_seal.json")))


def run_stage(config,design,kind,stage,selected,allowed):
    path=design/kind
    location=path/"blocks"
    location.mkdir(parents=True,exist_ok=True)
    if kind=="T2-N":
        enforce(read(path/"decision.json")["status"]=="ADMITTED","NOT_STARTED_RESOURCE")
    threshold={}
    if stage!="cal":
        seal=read(path/"cal_seal.json")
        enforce(seal["calibration_sha"]==sha(path/"calibration.csv") and seal["maxima_sha"]==sha(path/"cal_maxima.csv")
                and seal["monitor_sha"]==sha(design/"T2_monitor/fit_seal.json"),"changed CAL threshold binding")
        threshold={(row.panel,row.variant,row.seed):row.threshold for row in table(path/"calibration.csv").itertuples()}
        signed_result(path/f"{stage}_open.json",dict(calibration_sha=seal["calibration_sha"],phase=stage.upper()))
    root,pop,_=monitor_seal(config,design,allowed)
    settings=config[kind]
    root_seed=settings["root"]
    for panel in ((0,1) if selected is None else (selected,)):
        for f,support in ((i,s) for i,(_,s) in enumerate(FAMILIES,1)) if stage=="alt" else [(0,None)]:
            units,shift=None,None
            n=settings[stage]
            if stage=="alt":
                words=[root_seed,panel,4,f,0]
                units=directions(rng(*words),support,n)
                shift=math.sqrt(2*config["raw_kl"])*(units@root.T)
                signed_result(path/f"directions-{panel}-{f}.json",dict(words=words,n=n,unit_sha=array_sha(units),
                                 delta_sha=array_sha(shift),intensity=config["raw_kl"],
                                 pattern_counts=None if support is None else np.unique(units[:,np.array(support)-1],
                                                                                     axis=0,return_counts=True)[1].tolist()))
            batches(location,kind,stage,panel,f,n,root_seed,config["block"],config["horizon"],root,
                    pop[panel]["reps"],prior(config),threshold,shift,units,config["raw_kl"],allowed)
    if stage=="cal" and selected is None:
        seal_cal(config,design,kind,location)


def summarize(config,design,kind):
    path=design/kind
    settings=config[kind]
    frames={}
    cohorts=[]
    for stage in ("cal","hold","alt"):
        rows,scope=rows_from_blocks(path/"blocks",stage)
        target=14*settings[stage]*(4 if stage=="alt" else 1)
        enforce(len(rows)==target,(kind,stage,len(rows),target))
        frames[stage]=pd.DataFrame(rows)
        cohorts.extend(scope)
    enforce(len({tuple(r["words"]) for r in cohorts})==len(cohorts) and
            len({r["raw_sha"] for r in cohorts})==len(cohorts),(kind,"duplicate trajectories or addresses"))
    signed_result(path/"cohorts.json",cohorts)
    hold,alt=frames["hold"],frames["alt"]
    alt["I_X"]=config["raw_kl"]
    emit(path/"hold_paths.csv",hold.to_dict(orient="records"))
    emit(path/"alt_paths.csv",alt.to_dict(orient="records"))
    hold["alarm"]=hold.first_hit>0
    hs=hold.groupby(IDS).alarm.agg(hits="sum",n="count",fpr="mean").reset_index()
    bounds=[pio.cp_bounds(int(k),int(n),.025) for k,n in zip(hs.hits,hs.n,strict=True)]
    hs["lo95"],hs["hi95"]=np.array(bounds).T
    hs["null_diagnostic"]=np.where((hs.lo95>=.04)&(hs.hi95<=.06),"VALIDATED",
                                  np.where((hs.hi95<.04)|(hs.lo95>.06),"FAILED","INCONCLUSIVE"))
    emit(path/"hold_summary.csv",hs.to_dict(orient="records"))
    alt["alarm"]=alt.first_hit>0
    alt["censored_delay"]=np.where(alt.alarm,alt.first_hit,config["horizon"])
    a=alt.groupby([*IDS,"family"],as_index=False).agg(rmst=("censored_delay","mean"),
        power=("alarm","mean"),I_Z=("I_Z","mean"),I_X=("I_X","mean"),n=("first_hit","size"))
    a["censor_fraction"]=1-a.power
    emit(path/"alt_summary.csv",a.to_dict(orient="records"))
    panel=a.groupby(["panel","variant","family"],as_index=False)[["rmst","power","I_X","I_Z","censor_fraction"]].mean()
    emit(path/"family_by_panel.csv",panel.to_dict(orient="records"))
    families=panel.groupby(["variant","family"],as_index=False)[["rmst","power","I_X","I_Z","censor_fraction"]].mean()
    overall=families.groupby("variant",as_index=False)[["rmst","power","I_X","I_Z","censor_fraction"]].mean()
    overall["family"]="EQUAL_FAMILY"
    emit(path/"family_summary.csv",pd.concat([families,overall],ignore_index=True).to_dict(orient="records"))
    pp=alt[alt.variant==PCA][["panel","family","path","raw_sha","censored_delay","alarm"]].rename(
        columns={"censored_delay":"pca_delay","alarm":"pca_alarm"})
    paired=alt[alt.variant!=PCA].merge(pp,on=["panel","family","path","raw_sha"],validate="many_to_one")
    enforce(len(paired)==len(alt)-len(pp),(kind,"ALT pairs"))
    paired["delta_delay"]=paired.censored_delay-paired.pca_delay
    paired["delta_power"]=paired.alarm.astype(int)-paired.pca_alarm.astype(int)
    ps=paired.groupby([*IDS,"family"],as_index=False)[["delta_delay","delta_power"]].mean()
    equal=ps.groupby(IDS,as_index=False)[["delta_delay","delta_power"]].mean()
    equal["family"]="EQUAL_FAMILY"
    ps=pd.concat([ps,equal],ignore_index=True)
    emit(path/"paired_summary.csv",ps.to_dict(orient="records"))
    hc=hold[hold.variant==PCA][["panel","path","raw_sha","alarm"]].rename(columns={"alarm":"pca_alarm"})
    hc=hold[hold.variant!=PCA].merge(hc,on=["panel","path","raw_sha"],validate="many_to_one")
    comparisons=[]
    for (panel_id,variant,seed),g in hc.groupby(IDS):
        b10=int((g.alarm&~g.pca_alarm).sum())
        b01=int((~g.alarm&g.pca_alarm).sum())
        n=len(g)
        row=dict(panel=panel_id,variant=variant,seed=seed,n=n,b10=b10,b01=b01,delta_fpr=(b10-b01)/n,
                 state="NOT_PLANNED" if kind=="T2-R" or variant!="XG1_C040" else "NULL_COMPARABILITY_NOT_ESTABLISHED")
        if kind=="T2-N" and variant=="XG1_C040":
            lo,hi=pio.tango_interval(b10,b01,n,config["alpha"]/6)
            selected=hs[(hs.panel==panel_id)&((hs.variant==PCA)|((hs.variant==variant)&(hs.seed==seed)))]
            row.update(tango_lo=lo,tango_hi=hi,tail=config["alpha"]/6,confidence=1-2*config["alpha"]/6,
                       state="EQUIVALENT" if lo>-.01 and hi<.01 and (selected.null_diagnostic!="FAILED").all()
                       else "NULL_COMPARABILITY_NOT_ESTABLISHED")
        comparisons.append(row)
    emit(path/"fpr_comparisons.csv",comparisons)
    fpr=hs.groupby("variant",as_index=False).fpr.agg(["mean","min","max"]).reset_index()
    emit(path/"fpr_summary.csv",fpr.to_dict(orient="records"))
    mismatches=[]
    if kind=="T2-R":
        for stage,actual,index in (("hold",hold,[*IDS,"path"]),("alt",alt,[*IDS,"family","path"])):
            ref=table(PACK/"local_detection/results_v2"/f"{stage}_paths.csv")
            item=actual.merge(ref[index+["first_hit"]],on=index,validate="one_to_one",suffixes=("","_local"))
            enforce(len(item)==len(actual)==len(ref),(kind,stage,"local first-hit identity"))
            bad=item[item.first_hit!=item.first_hit_local]
            mismatches.extend(dict(phase=stage,**row) for row in bad[index+["first_hit","first_hit_local","boundary_distance"]].to_dict(orient="records"))
        emit(path/"local_first_hit_mismatches.csv",mismatches if mismatches else [
             dict(phase="all",result="EXACT_FIRST_HITS",mismatch_count=0)])
    complete="D3_REPRODUCTION_FAILED" if mismatches else "COMPLETE_REPRODUCED" if kind=="T2-R" else "COMPLETE"
    relevant=[r for r in comparisons if r["variant"]=="XG1_C040"]
    write(path/"status.json",dict(state=complete,cal_rows=len(frames["cal"]),hold_rows=len(hold),alt_rows=len(alt),
          first_hit_mismatches=len(mismatches),null_comparability="ALL_SIX_EQUIVALENT" if kind=="T2-N" and
          len(relevant)==6 and all(r["state"]=="EQUIVALENT" for r in relevant) else "NULL_COMPARABILITY_NOT_ESTABLISHED"))
    enforce(not mismatches,(kind,"first hit reproduction",len(mismatches)))
