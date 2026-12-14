import hashlib
import time

import numpy as np
import pandas as pd
import torch

from experiments import jepa_g1_explore as parent, jepa_g1_explore_metrics as geo
from experiments import jepa_g1_followup_metrics as followup
from experiments import jepa_g1_transfer_detect_metrics as m
from experiments.jepa_g1_transfer_detect import PACK, ROOT, read, sha, write, encode
from jepadrift.jepa import ca_tjepa, jr_gaussian as historical


ARMS=("XG1_C004","XG1_C040")
PCA="PCA8_RESIDUAL_TRAIN"
CONFIG=ROOT/"configs/jepa_g1_explore.json"
STATUS="EXPLORATORY_NOT_CONFIRMATORY"
REVIEW="NOT_INDEPENDENTLY_REVIEWED"


def array_sha(x):
    return hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()


def rng(*words):
    return np.random.default_rng(np.random.SeedSequence(words))


def table(path):
    return pd.read_csv(path,float_precision="round_trip")


def emit(path,rows):
    data=pd.DataFrame(rows)
    if "source_type" not in data:
        cohort=next((x for x in path.parts if x in ("T1-R","T1-N","T2-R","T2-N")),None)
        data["source_type"]="SERVER_REPRODUCTION" if cohort and cohort.endswith("-R") else (
            "SERVER_EXTENSION" if cohort else "SERVER_FROZEN_PREFLIGHT")
    parent.flat_csv(path,data.to_dict(orient="records"),tuple(data.columns))


def enforce(ok,detail):
    if not ok:
        raise ValueError(detail)


def check_allowed(allowed):
    if not allowed():
        raise InterruptedError("resource permission changed or STOP")


def signed_result(path,value):
    if path.exists():
        enforce(encode(read(path))==encode(value),f"frozen binding differs: {path.name}")
    else:
        write(path,value)


def monitors(config,design,allowed):
    pconfig=read(CONFIG)
    parent_root=ROOT/"results/jepa_g1_explore"/config["parent"]
    frame,directions=parent.family_inputs(pconfig)
    V,lam=frame
    root=V*np.sqrt(lam)
    paper_kl=table(parent_root/"family_summary.csv")
    paper_kl=paper_kl[(paper_kl.epoch==200) | ((paper_kl.epoch==0) & (paper_kl.variant==PCA))]
    paper_kl=paper_kl.set_index(["experiment","data_id","network_seed","variant","family"])
    paper_test=table(parent_root/"test_metrics.csv")
    paper_test=paper_test[(paper_test.experiment=="E1") & (paper_test.epoch==200)]
    paper_test=paper_test.set_index(["data_id","network_seed","variant"])
    directions={f:(delta@V)/np.sqrt(lam) for f,delta in directions}
    out={}
    checks=[]
    all_bindings=[]
    for data in (0,1):
        check_allowed(allowed)
        train=parent.panel(pconfig,"E1",data,"TRAIN")
        prior_test=parent.panel(pconfig,"E1",data,"TEST")
        slots=parent.balanced_slots(len(prior_test),parent.rng(pconfig,"E1",data,"test_slots"))
        warm=parent.options(pconfig,"E1",data,101)
        _,prep,anchor,_,_=parent.context(train,warm)
        bank=anchor.bank
        residual=followup.transforms(prep,np.zeros(train.shape[1],dtype=bool))[0]
        rows=train@residual.T
        pca=np.linalg.svd(rows-rows.mean(0),full_matrices=False)[2][:8]@residual
        reps=[]

        def append(name,seed,linear,extra):
            _,sing,basis=np.linalg.svd(linear@root,full_matrices=False)
            enforce(int(np.sum(sing>1e-12*sing[0]))==8,(data,seed,name,"rank"))
            for fam,delta in directions.items():
                actual=float(np.mean(np.sum((delta@basis.T)**2,axis=1)/np.sum(delta**2,axis=1)))
                expected=float(paper_kl.loc[[("E1",data,101 if seed==-1 else seed,name,fam)],"mean"].item())
                checks.append(dict(panel=data,seed=seed,variant=name,metric=fam,observed=actual,
                                   reference=expected,abs_error=abs(actual-expected)))
                np.testing.assert_allclose(actual,expected,atol=1e-8,rtol=0.)
            z=train@linear.T
            whitening=followup.whitener(z)
            M=whitening@linear
            center=whitening@z.mean(0)
            np.testing.assert_allclose(np.cov(train@M.T-center,rowvar=False),np.eye(8),atol=1e-8,rtol=0.)
            binding=dict(panel=data,seed=seed,variant=name,checkpoint_sha=extra["checkpoint_sha"],
                         train_sha=array_sha(train),map_sha=array_sha(linear),
                         monitor_sha=hashlib.sha256(M.tobytes()+center.tobytes()).hexdigest(),
                         cond=float(np.linalg.cond(np.cov(z,rowvar=False))),
                         **{key:extra[key] for key in ("anchor_sha","init_sha","target_sha","prep_sha") if key in extra})
            all_bindings.append(binding)
            reps.append(dict(binding,M=M,center=center,basis=basis,**{k:v for k,v in extra.items() if k!="checkpoint_sha"}))

        append(PCA,-1,pca,{"checkpoint_sha":"TRAIN_SVD"})
        for pair,(panel,seed) in enumerate(pconfig["pairs"],1):
            if panel!=data:
                continue
            opts=parent.options(pconfig,"E1",data,seed)
            net,same_prep,anchors,_,_=parent.context(train,opts)
            enforce(all(np.array_equal(a,b) for a,b in zip(prep,same_prep,strict=True)),(data,seed,"preprocessor"))
            enforce(np.array_equal(bank.masks,anchors.bank.masks),(data,seed,"mask bank"))
            endpoints=parent.frozen_pair(parent_root,pconfig,pair)
            initials=[]
            for entry,folder,sealed,journal in endpoints:
                variant=entry["variant"]
                parent.sealed_weight(net,folder,0)
                initials.append(historical._state_sha(net))
                checkpoint,state=parent.sealed_weight(net,folder,200)
                enforce(state["binding"]==sealed["binding"] and journal["fingerprints"]["init"]==initials[-1]
                        and journal["fingerprints"]["anchor"]==anchors.digest and
                        journal["fingerprints"]["train"]==historical._digest(train),
                        (data,seed,variant,"parent identity"))
                for component in ("online","target"):
                    enforce(np.isfinite(getattr(net,component).weight.detach().numpy()).all(),
                            (data,seed,variant,component))
                W=net.online.weight.detach().double().numpy()
                target=net.target.weight.detach().double().numpy()
                H=np.eye(8)+net.A.detach().double().numpy()
                B=net.B.detach().double().numpy()
                scale=anchors.spaces["target"].a
                groups=[]
                rhs=[]
                for k,mask in enumerate(bank.masks):
                    visible,hidden=followup.transforms(prep,mask)
                    U,T=W@visible,target@hidden
                    x=prior_test[slots==k]@U.T
                    y=prior_test[slots==k]@T.T
                    mu=(train[bank.train_slots==k]@T.T).mean(0)
                    groups.extend(np.mean(((x@H.T+B@mask-y)/scale)**2,axis=1))
                    rhs.extend(np.mean(((mu-y)/scale)**2,axis=1))
                gold=paper_test.loc[data,seed,variant]
                for field,val in (("risk_model",np.mean(groups)),("risk_id",np.mean(rhs))):
                    expected=float(gold[field])
                    checks.append(dict(panel=data,seed=seed,variant=variant,metric=field,observed=float(val),
                                       reference=expected,abs_error=float(abs(val-expected))))
                    np.testing.assert_allclose(val,expected,atol=config["reproduction_atol"],rtol=0.)
                full=geo.checked_map(net,prior_test[:64],prep,pconfig["information"])
                append(variant,seed,full,dict(checkpoint_sha=checkpoint,W=W,target=target,H=H,B=B,anchor=scale,
                                            anchor_sha=anchors.digest,init_sha=initials[-1],
                                            target_sha=array_sha(target),prep_sha=historical._digest(*prep)))
            enforce(len(set(initials))==1,(data,seed,"unpaired initial weights"))
        out[data]=dict(prep=prep,bank=bank.masks,reps=reps)
    outdir=design/"frozen_inputs"
    outdir.mkdir(exist_ok=True)
    signed_result(outdir/"identity.json",all_bindings)
    emit(outdir/"preflight.csv",checks)
    return root,out,all_bindings


def t1(config,design,kind,allowed):
    out=design/kind
    out.mkdir(exist_ok=True)
    root,panels,bindings=monitors(config,design,allowed)
    settings=config[kind]
    saved=design/"T1-R/cohorts.json"
    if kind=="T1-N":
        enforce((design/"T1-R/status.json").is_file() and read(design/"T1-R/status.json")["state"]=="COMPLETE",
                "T1-R must be reproduced before T1-N")
        prior_masks={np.array(row,dtype=bool).tobytes() for r in read(saved) for row in r["masks"]}
    else:
        prior_masks=set()
    sign_settings=settings["root"]
    checks,fit_bindings,cohorts=[],[],[]
    covariance=root@root.T
    calibrated={}
    for data,panel in panels.items():
        check_allowed(allowed)
        novel=np.concatenate([m.bank(rng(sign_settings,data,3,j).permutation(239))
                              for j in range(settings["banks"])])
        masks=np.concatenate([panel["bank"],novel])
        enforce(len({mask.tobytes() for mask in masks})==len(masks) and
                not any(mask.tobytes() in prior_masks for mask in novel),(kind,data,"duplicate mask"))
        transforms=[followup.transforms(panel["prep"],mask) for mask in masks]
        raw=rng(sign_settings,data,1,0).standard_normal((settings["fit"],239))@root.T
        mu=raw.mean(0)
        cov=np.cov(raw,rowvar=False)
        centered=raw-mu
        groups=m.day_groups(rng(sign_settings,data,4,0),settings["fit"])
        enforce(np.all(np.sort(groups,axis=1)==np.arange(8)),(kind,data,"FIT pseudo groups"))
        weights=np.exp(-4*np.mean(novel[:,None,:]!=panel["bank"][None,:,:],axis=2))
        weights/=weights.sum(1,keepdims=True)
        panel_readers=[]
        for rep in panel["reps"]:
            if rep["variant"]==PCA:
                continue
            maps=[(rep["W"]@a,rep["target"]@b) for a,b in transforms]
            zs=np.stack([centered@u.T for u,_ in maps[:8]],axis=1)
            ys=np.stack([centered@t.T for _,t in maps[:8]],axis=1)
            shared,shared_cond=m.slope(zs.reshape(-1,8),ys.reshape(-1,8))
            fit=[m.slope(zs[:,k],ys[:,k]) for k in range(8)]
            perm=[m.slope(zs[groups==k],ys[groups==k]) for k in range(8)]
            lookup,proxy=(np.stack([v for v,_ in entries]) for entries in (fit,perm))
            plugin=np.stack([m.cov_slope(u,t,cov) for u,t in maps])
            oracle=np.stack([m.cov_slope(u,t,covariance) for u,t in maps])
            err=float(np.max(np.abs(plugin[:8]-lookup)))
            u,t=maps[8]
            probe,condition=m.slope(centered@u.T,centered@t.T)
            err_novel=float(np.max(np.abs(plugin[8]-probe)))
            enforce(max(err,err_novel)<1e-7,(kind,data,rep["seed"],rep["variant"],err,err_novel))
            interp,proxy_interp=(np.einsum("mk,kij->mij",weights,a) for a in (lookup,proxy))
            values=dict(shared=shared,lookup=lookup,perm=proxy,plugin=plugin,interp=interp,perm_interp=proxy_interp)
            identity={k:rep[k] for k in ("panel","seed","variant","checkpoint_sha","target_sha","anchor_sha","prep_sha","init_sha")}
            checks.append(dict(identity,old_ols_max_error=err,novel_ols_max_error=err_novel,
                               shared_condition=shared_cond,novel_svd_condition=condition,
                               maximum_svd_condition=max(v for _,v in fit+perm)))
            frozen=dict(identity,fit_sha=array_sha(raw),mask_sha=array_sha(masks),fit_group_sha=array_sha(groups),
                        reader_sha={role:array_sha(mat) for role,mat in values.items()},
                        slopes={role:mat.tolist() for role,mat in values.items()},fit_mu=mu.tolist(),
                        fit_covariance_sha=array_sha(cov))
            fit_bindings.append(frozen)
            panel_readers.append((rep,maps,values,oracle))
        calibrated[data]=(masks,mu,array_sha(raw),array_sha(groups),panel_readers)
    signed_result(out/"fit_bindings.json",fit_bindings)
    emit(out/"fit_checks.csv",checks)
    signed_result(out/"test_open.json",dict(state="ALL_FITS_FROZEN",fit_sha=sha(out/"fit_bindings.json"),
                                           root=sign_settings,settings=settings))
    records=[]
    for data,(masks,mu,fit_sha,group_sha,readers) in calibrated.items():
        check_allowed(allowed)
        X=rng(sign_settings,data,2,0).standard_normal((settings["test"],239))@root.T
        Xc=X-mu
        groups=m.day_groups(rng(sign_settings,data,5,0),settings["test"])
        enforce(np.all(np.sort(groups,axis=1)==np.arange(8)) and array_sha(X)!=fit_sha and
                array_sha(groups)!=group_sha,(kind,data,"TEST isolation"))
        if kind=="T1-N":
            r0=next(row for row in read(saved) if row["panel"]==data)
            enforce(not {array_sha(X),fit_sha}&{r0["test_sha"],r0["fit_sha"]},(kind,data,"R/N isolation"))
        cohort=dict(panel=data,fit_sha=fit_sha,test_sha=array_sha(X),fit_group_sha=group_sha,test_group_sha=array_sha(groups),
                    mask_sha=array_sha(masks),masks=masks.astype(int).tolist())
        cohorts.append(cohort)
        block=[]
        for rep,maps,values,oracle in readers:
            for k,(u,t) in enumerate(maps):
                z,y=Xc@u.T,Xc@t.T
                az,ay=X@u.T,X@t.T
                anchor=rep["anchor"]
                base=float(np.mean((y/anchor)**2))
                residuals={"LEARNED":az@rep["H"].T+rep["B"]@masks[k]-ay,
                           "SHARED_OLS":z@values["shared"].T-y,"PLUGIN":z@values["plugin"][k].T-y,
                           "ORACLE_EVAL_ONLY":az@oracle[k].T-ay}
                if k<8:
                    residuals.update(MASK_LOOKUP=z@values["lookup"][k].T-y,
                                     MASK_PERM=np.einsum("nij,nj->ni",values["perm"][groups[:,k]],z)-y)
                else:
                    residuals.update(MASK_INTERP=z@values["interp"][k-8].T-y,
                                     MASK_PERM_INTERP=z@values["perm_interp"][k-8].T-y)
                for reader,residual in residuals.items():
                    risk=float(np.mean((residual/anchor)**2))
                    enforce(np.isfinite(risk) and base>0,(kind,data,k,reader,"risk"))
                    block.append(dict(panel=data,seed=rep["seed"],variant=rep["variant"],domain="KNOWN" if k<8 else "NOVEL",
                                      bank=k//8,mask=k%8,reader=reader,risk=risk,baseline=base,score=1-risk/base))
        signed_result(out/f"panel-{data}.json",dict(cohort=cohort,rows=block))
        records.extend(block)
    signed_result(out/"cohorts.json",cohorts)
    emit(out/"preflight.csv",table(design/"frozen_inputs/preflight.csv").to_dict(orient="records"))
    emit(out/"fit_inventory.csv",bindings)
    df=pd.DataFrame(records)
    keys=["panel","seed","variant","domain","reader"]
    fit=df.groupby(keys,as_index=False)[["risk","baseline"]].mean()
    fit["score"]=1-fit.risk/fit.baseline
    panel=fit.groupby(["panel","variant","domain","reader"]).score.agg(["mean","min","max"]).reset_index()
    summary=panel.groupby(["variant","domain","reader"],as_index=False).agg(mean=("mean","mean"),
                                                                            min=("min","min"),max=("max","max"))
    compare=fit.merge(fit,on=["panel","seed","variant","domain"],suffixes=("","_reference"))
    compare=compare[compare.reader!=compare.reader_reference].copy()
    compare["delta_score"]=compare.score-compare.score_reference
    compare["delta_risk"]=compare.risk-compare.risk_reference
    for name,data in (("by_mask",df),("by_fit",fit),("by_panel",panel),("summary",summary),("comparisons",compare)):
        emit(out/f"{name}.csv",data.to_dict(orient="records"))
    comparisons=[]
    if kind=="T1-R":
        for name,actual,index in (("by_mask",df,keys+["bank","mask"]),("by_fit",fit,keys)):
            expected=table(PACK/"local_transfer/results"/f"{name}.csv")
            a,b=(x.set_index(index).sort_index() for x in (actual,expected))
            pd.testing.assert_index_equal(a.index,b.index)
            delta=float(np.max(np.abs(a[["risk","baseline","score"]].to_numpy()-b[["risk","baseline","score"]].to_numpy())))
            comparisons.append(dict(table=name,rows=len(actual),max_error=delta,
                                    state="REPRODUCED" if delta<=config["reproduction_atol"] else "MISMATCH"))
        emit(out/"local_reproduction.csv",comparisons)
    enforce(len(df)==2880 and len(fit)==144,(kind,len(df),len(fit)))
    mismatch=any(row["state"]!="REPRODUCED" for row in comparisons)
    write(out/"status.json",dict(state="D3_REPRODUCTION_FAILED" if mismatch else "COMPLETE",
                                by_mask=len(df),by_fit=len(fit),local_comparisons=comparisons))
    if mismatch:
        raise ValueError("T1-R reproduction exceeds the prespecified tolerance")


def markdown(data,columns):
    head=["| "+" | ".join(columns)+" |","| "+" | ".join("---" for _ in columns)+" |"]
    def format_value(x):
        return "—" if pd.isna(x) else f"{x:.4f}".replace(".",",") if isinstance(x,float) else str(x)
    return "\n".join(head+["| "+" | ".join(format_value(x) for x in row)+" |"
                            for row in data[columns].itertuples(index=False,name=None)])


def graph(path,frame,index,columns,measure,axis):
    import matplotlib.pyplot as plt

    chart=frame.pivot(index=index,columns=columns,values=measure).plot.bar(rot=18,ylabel=axis)
    chart.figure.tight_layout()
    for suffix in ("png","pdf"):
        chart.figure.savefig(path.with_suffix("."+suffix),bbox_inches="tight")
    plt.close(chart.figure)


def t1_dossier(design):
    entries=[]
    for label in ("T1-R","T1-N"):
        path=design/label
        if not (path/"status.json").is_file():
            continue
        status=read(path/"status.json")
        overview=table(path/"summary.csv")
        selection=overview[(overview.variant=="XG1_C040") & (overview.reader!="ORACLE_EVAL_ONLY")]
        if not (path/"readers_novel.pdf").is_file():
            graph(path/"readers_novel",selection[selection.domain=="NOVEL"],"reader","variant","mean","Score moyen")
        rows=["# Transfert à encodeur et cible figés","",
              f"`{STATUS}` · {label} · `{status['state']}`","",
              "T1-R reprend la graine locale. T1-N utilise des observations et des masques préspécifiés distincts. Les deux panneaux partagent les mêmes poids parent. Le score de chaque fit est calculé sur le risque moyen et le risque témoin moyen, à poids égaux par masque.","",
              "Le contrôle permute les groupes jour par jour, avec huit pentes et les moyennes du vrai masque. Le lecteur par covariance empirique est équivalent aux moindres carrés ordinaires sur les observations d’ajustement projetées pour le masque. Il utilise un nouvel estimateur du lecteur à poids figés sur la même information latente.","",
              markdown(overview,["variant","domain","reader","mean","min","max"]),"",
              "[Par panneau](by_panel.csv) · [Par fit](by_fit.csv) · [Par masque](by_mask.csv) · [Comparaisons](comparisons.csv) · [Contrôles des lecteurs](fit_checks.csv) · [Paramètres et empreintes](fit_bindings.json) · [Génération](cohorts.json)",""]
        if not (path/"report.md").is_file():
            (path/"report.md").write_text("\n".join(rows))
        entries.append(dict(phase=label,**status))
    if entries:
        write(design/"T1_delivery.json",dict(phases=entries))


def detection_dossier(design):
    summaries=[]
    for label in ("T2-R","T2-N"):
        path=design/label
        if not (path/"status.json").is_file():
            if (path/"decision.json").is_file():
                summaries.append(dict(phase=label,**read(path/"decision.json")))
            continue
        status=read(path/"status.json")
        families=table(path/"family_summary.csv")
        fig=families[families.family!="EQUAL_FAMILY"]
        graph(path/"rmst_by_family",fig,"family","variant","rmst","Temps moyen restreint, jours")
        hold=table(path/"hold_summary.csv")
        contrasts=table(path/"paired_summary.csv")
        panel=(contrasts[(contrasts.variant=="XG1_C040") & contrasts.family.isin(
            ("F1_TAIL_RESIDUAL","EQUAL_FAMILY"))].groupby(["panel","family"],as_index=False)[["delta_delay","delta_power"]].mean())
        text=["# Détection sur poids figés","",f"`{STATUS}` · {label} · `{status['state']}`","",
              "Deux panneaux gaussiens, trois graines de réseau par panneau, dimension huit. L’horizon est de 250 jours et l’intensité d’injection brute est de 0,25 nat. La moyenne entre familles leur donne des poids égaux.","",
              "La calibration par rang donne une borne marginale avant réalisation de CAL, sous échangeabilité conditionnellement à l’ajustement. Les taux de fausse alarme observés viennent du HOLD indépendant. Le temps moyen restreint compte la censure au jour 250.","",
              markdown(families,["variant","family","rmst","power","I_Z"]),"","## Contrastes primaires descriptifs C040 moins PCA8","",
              markdown(panel,["panel","family","delta_delay","delta_power"]),"",
              f"Comparabilité des fausses alarmes. `{status['null_comparability']}`.","",
              "[FPR par méthode, panel et graine](hold_summary.csv) · [Comparaisons appariées des nuls](fpr_comparisons.csv) · [Contrastes des ruptures](paired_summary.csv) · [Seuils et maxima](calibration.csv)",""]
        enforce(len(hold)==14,"individual HOLD inventory")
        (path/"report.md").write_text("\n".join(text))
        summaries.append(dict(phase=label,**status))
    write(design/"T2_delivery.json",dict(phases=summaries))


def export(design,only_t1):
    t1_dossier(design)
    if not only_t1:
        detection_dossier(design)
    t1=read(design/"T1_delivery.json")["phases"] if (design/"T1_delivery.json").exists() else []
    t2=read(design/"T2_delivery.json")["phases"] if (design/"T2_delivery.json").exists() else []
    findings=[f"- {row['phase']} · `{row.get('state',row.get('status'))}`" for row in t1+t2]
    original=ROOT/"results/jepa_g1_followup/fb3c76e0459d33f2a228db3fc7c3ad67571f23cd5533f212fd1ca4cb73fcb4a5"
    report=["# G1. Transfert de lecteur et détection sur poids figés","",f"`{STATUS}`","",*findings,"",
            "La campagne repose sur deux panneaux gaussiens, chacun avec trois graines de réseau. Le complément étudié ici réutilise les douze modèles parent à 0,04 et 0,40 et la référence à huit composantes principales ajustée sur chaque panneau.","",
            "## Géométrie des modèles parent","",
            "Le diagnostic parent observe 63 refus RankMe et 46 refus de participation. Les rangs valent huit. Le blanchiment commun d’apprentissage à 0,04 fait passer 38 vues sur 54 avec une rétention de divergence de Kullback–Leibler (KL) invariante. Les trois coefficients du complément antérieur ont donné zéro, trois et six fits conformes sur six.","",
            f"[Preuves parent]({original})",""]
    slides=["# Trois observations sur des poids figés","","## 1. La géométrie des vues répond au coefficient","",
            "À 0,40, les 54 vues du parent satisfont la règle de diversité. Le blanchiment appris à 0,04 rend 38 vues conformes, avec la même divergence de Kullback–Leibler (KL) retenue.","",
            "Notes orateur. Rappeler les 63 refus RankMe, les 46 refus de participation et le rang huit. Expliquer le changement de coordonnées et séparer les trois mesures. Environ trois minutes.",""]
    for section,body in ((t1,"## Transfert du lecteur"),(t2,"## Détection")):
        if section:
            report.extend([body,"",*[f"- [{row['phase']}]({row['phase']}/report.md)" if (design/row["phase"]/"report.md").is_file() else
                                      f"- {row['phase']} · `{row.get('status','INCOMPLETE')}`" for row in section],""])
    if t1:
        pick=next((x for x in reversed(t1) if x["state"]=="COMPLETE"),None)
        if pick:
            phase=pick["phase"]
            s=table(design/phase/"summary.csv")
            panel=s[(s.variant=="XG1_C040")&(s.domain=="NOVEL")]
            slides+=["---","","## 2. Le transfert dépend du lecteur sur les masques inédits","",
                     f"Score moyen à 0,40 sur les 32 masques inédits par panneau · {phase}.","",
                     markdown(panel,["reader","mean","min","max"]),"",
                     f"![Lecteurs et masques inédits]({phase}/readers_novel.png)","",
                     "Notes orateur. Distinguer cible EMA, ancres initiales et contrôle permuté à capacité égale. Le lecteur par covariance empirique correspond à des moindres carrés sur les projections de l’échantillon d’ajustement. Rappeler le score 0,3148 à 0,5998 de la banque parent et l’oracle à 0,6023. Environ trois minutes.",""]
    pick=next((x for x in reversed(t2) if x.get("state","").startswith("COMPLETE")),None)
    if pick:
        phase=pick["phase"]
        f=table(design/phase/"family_summary.csv")
        slides+=["---","","## 3. La détection et la rétention varient selon la famille","",
                 f"La matrice compare les representations à huit dimensions, avec un horizon de 250 jours et une rupture de 0,25 nat · {phase}.","",
                 markdown(f,["variant","family","rmst","power","I_Z"]),"",
                 f"![Délais restreints par famille]({phase}/rmst_by_family.png)","",
                 f"Notes orateur. Distinguer calibration, HOLD et alternatives. Les taux de fausse alarme sont dans le tableau HOLD. Lire la comparabilité des nuls comme `{pick['null_comparability']}`. Trois graines par panneau. Environ trois minutes.",""]
    for filename,document in (("report.md",report),("presentation_update.md",slides)):
        if only_t1:
            filename=filename.replace(".md","_T1.md")
        (design/filename).write_text("\n".join(document))


def run(args,config,allowed,spending,permission,remaining):
    ca_tjepa.configure()
    torch.set_num_interop_threads(1)
    enforce(torch.get_num_threads()==1 and torch.are_deterministic_algorithms_enabled(),"runtime thread or determinism")
    design,action=args.design,args.action
    if action=="tests":
        import pytest

        ret=int(pytest.main(["-q","-p","no:cacheprovider","tests/test_jepa_g1_transfer_detect.py"]))
        write(design/"technical_tests.json",dict(exit_code=ret,packages={x.__name__:str(x.__version__) for x in (np,pd,torch)}))
        return ret
    if action in ("T1-R","T1-N"):
        t1(config,design,action,allowed)
        return 0
    if action in ("export","export-t1"):
        export(design,action=="export-t1")
        return 0
    from experiments import jepa_g1_transfer_detect_scan as scan

    if action=="profile":
        matrix=rng(2026121411,20).standard_normal((4000,16))
        start=time.process_time()
        for _ in range(8):
            m.slope(matrix[:,:8],matrix[:,8:])
        write(design/"T1_profile.json",dict(cpu_s=time.process_time()-start,fits=8,rows=4000,seed_words=[2026121411,20]))
        scan.profile(config,design,allowed)
    elif action=="plan-n":
        scan.plan_n(config,design,spending,permission,remaining)
    else:
        kind,phase=action.rsplit("-",1)
        if phase=="summary":
            scan.summarize(config,design,kind)
        else:
            scan.run_stage(config,design,kind,phase,args.panel,allowed)
    return 0
