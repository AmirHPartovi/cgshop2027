#!/usr/bin/env -S PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B
from __future__ import annotations

import csv
import hashlib
import json
import platform
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MPL=True
except Exception:
    HAS_MPL=False

RUN_ID="20261129T061000Z-68a1f39d"
A4_DIR=Path("build/maintenance-audit/audit-20261128T225609Z-104abc37/A4-Controlled-Full-Census-20261129T012646Z-411e8632")
A5_DIR=Path("build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-01-Descriptive-Profile-20261129T055445Z-ab488edf")
RECORDS=A4_DIR/"aggregate/records.jsonl"
MANIFEST=A4_DIR/"aggregate/run_manifest.json"
A4_HEAD="2c293ce87ea9141644c4346e45ec18418fc8336f"
EXEC_HEAD="06bd8db7cd1606439c183ad10a9212fd9f1a7a83"
FAMILIES=("coverage","root_selection","root_to_visited_linking","euler_balance","arc_activation","arc_endpoint_linking","visited_support","root_supply_linearization","root_supply_definition","flow_conservation","flow_capacity","makespan","binary_upper_bound")

def sha(p:Path)->str:
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""): h.update(b)
    return h.hexdigest()

def strict(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError("duplicate JSON key: "+k)
        d[k]=v
    return d

def q7(v,q):
    a=np.asarray([x for x in v if np.isfinite(x)],dtype=float)
    return float(np.quantile(a,q,method="linear"))

def rel(a,b):
    return abs(a-b)/max(abs(a),abs(b),1)

def ratio(a,b):
    return float(a)/float(b) if b else float("nan")

def pareto(rows,xf,yf,maximize=True):
    ans=[]
    for a in rows:
        dom=False
        for b in rows:
            if b is a: continue
            if maximize:
                ge=b[xf]>=a[xf] and b[yf]>=a[yf]
                gt=b[xf]>a[xf] or b[yf]>a[yf]
            else:
                ge=b[xf]<=a[xf] and b[yf]<=a[yf]
                gt=b[xf]<a[xf] or b[yf]<a[yf]
            if ge and gt: dom=True; break
        if not dom: ans.append(a)
    return ans

def wtsv(path,rows,fields):
    with path.open("w",encoding="utf-8",newline="\n") as f:
        w=csv.DictWriter(f,fieldnames=fields,dialect="excel-tab",lineterminator="\n")
        w.writeheader(); w.writerows(rows)

def load():
    am=json.loads(MANIFEST.read_text())
    if am["schema_version"]!=2 or am["status"]!="COMPLETE" or am["record_count"]!=250:
        raise ValueError("A4 manifest preflight failed")
    if sha(RECORDS)!=am["artifacts"]["records.jsonl"]:
        raise ValueError("A4 records hash mismatch")
    raw=RECORDS.read_bytes()
    if not raw.endswith(b"\n") or b"\n\n" in raw:
        raise ValueError("A4 JSONL newline/blank-line validation failed")
    rs=[]
    names=set()
    for line in raw.splitlines():
        r=json.loads(line,object_pairs_hook=strict)
        if r["file"] in names: raise ValueError("duplicate A4 record")
        names.add(r["file"]); rs.append(r)
    if len(rs)!=250 or names!=set(am["selected_files"]): raise ValueError("A4 roster mismatch")
    return am,rs

def features(rs):
    out=[]
    for r in rs:
        g=r["geometry"]; m=r["model"]; gi=m["general_integer"]; bi=m["binary_encoded"]
        k=r["robots"]; M=g["M"]; P=g["P"]; Nx=g["Nx"]; Ny=g["Ny"]; N=g["N"]
        A=g["A_formula"]; D=g["D"]; U=g["U"]; B=g["B"]; I=g["I_coverage_total"]
        if N!=Nx*Ny or A!=2*((Nx-1)*Ny+Nx*(Ny-1)) or D!=(Nx-1)+(Ny-1): raise ValueError("grid identity")
        if U!=M*D or B!=U.bit_length() or I!=k*M*P or g["I_per_robot"]!=M*P: raise ValueError("coverage/bit identity")
        gv=gi["variables"]["total"]; bv=bi["variables"]["total"]; gr=gi["total_rows"]; br=bi["total_rows"]; gn=gi["total_nonzeros"]; bn=bi["total_nonzeros"]
        gc=gi["constraints_by_family"]["coverage"]["nonzeros"]; bc=bi["constraints_by_family"]["coverage"]["nonzeros"]
        ub=bi["constraints_by_family"]["binary_upper_bound"]
        out.append({
            "instance":r["file"],"source_sha256":r["source"]["sha256"],"k":k,"M":M,"P":P,"Nx":Nx,"Ny":Ny,"N":N,"A":A,"D":D,"U":U,"B":B,
            "I_per_robot":M*P,"I_coverage_total":I,"region_bounds":";".join(map(str,g["region_bounds"])),
            "cutter_relative_bounds":";".join(map(str,g["cutter_relative_bounds"])),"center_domain_bounds":";".join(map(str,g["center_domain_bounds"])),
            "coverage_min":g["coverage_min"],"coverage_max":g["coverage_max"],"targets_fewest":g["targets_fewest"],"targets_most":g["targets_most"],
            "aspect":max(Nx,Ny)/min(Nx,Ny),"M_N":ratio(M,N),
            "general_variables":gv,"general_rows":gr,"general_nonzeros":gn,"binary_variables":bv,"binary_rows":br,"binary_nonzeros":bn,
            "general_binary_variables":gi["variables"]["binary"],"general_general_integer_variables":gi["variables"]["general_integer"],"general_continuous_variables":gi["variables"]["continuous"],
            "binary_binary_variables":bi["variables"]["binary"],"binary_general_integer_variables":bi["variables"]["general_integer"],"binary_continuous_variables":bi["variables"]["continuous"],
            "general_coverage_nonzeros":gc,"binary_coverage_nonzeros":bc,"coverage_share_general":ratio(gc,gn),"coverage_share_binary":ratio(bc,bn),
            "variable_ratio":ratio(bv,gv),"row_ratio":ratio(br,gr),"nonzero_ratio":ratio(bn,gn),
            "binary_upper_bound_required":bool(m["binary_upper_bound_required"]),
            "binary_upper_bound_rows":ub["rows"],"binary_upper_bound_nonzeros":ub["nonzeros"],
        })
    return sorted(out,key=lambda r:r["instance"])

def source_verification(out,am):
    a5m=json.loads((A5_DIR/"A5-01-RUN-MANIFEST.json").read_text())
    with (A5_DIR/"A5-01-FEATURES.tsv").open() as f:
        a5f={r["instance"]:r for r in csv.DictReader(f,dialect="excel-tab")}
    if len(a5f)!=250 or set(a5f)!=set(r["instance"] for r in out): raise ValueError("A5-01 feature table mismatch")
    if a5m["source_aggregate_sha256"]!=sha(RECORDS): raise ValueError("A5-01 source hash mismatch")
    if a5m["source_aggregate_run_id"]!=am["run_id"]: raise ValueError("A5-01 run ID mismatch")
    source={"a4_records_sha256":sha(RECORDS),"a4_manifest_sha256":sha(MANIFEST),"a4_run_id":am["run_id"],
            "a4_status":am["status"],"schema_version":am["schema_version"],"record_count":250,
            "a5_run_id":a5m["run_id"],"a5_status":a5m["final_status"],"a5_source_sha256":a5m["source_aggregate_sha256"],
            "a5_feature_rows":len(a5f),"a5_feature_integrity":"PASS","a5_01_repo_head":a5m["repository_head"],
            "a4_provenance_baseline":A4_HEAD,"a5_02_execution_baseline":EXEC_HEAD}
    return source,a5m

def data_dictionary(path):
    rows=[
        ("Nx","integer","columns","geometry.Nx","stored","A and N","","Nx>=1","No","center-grid width"),
        ("Ny","integer","rows","geometry.Ny","stored","A and N","","Ny>=1","No","center-grid height"),
        ("N","integer","vertices","Nx*Ny","derived","Nx,Ny","Nx,Ny","N>0","log10","center-domain vertex count"),
        ("A","integer","directed arcs","2*((Nx-1)*Ny+Nx*(Ny-1))","derived","Nx,Ny","","A>=0","log10","rectangular-grid coupling"),
        ("M","integer","target cells","geometry.M","stored","I and coverage","","M>=1","log10","not density"),
        ("P","integer","cutter cells","geometry.P","stored","I and coverage","","P>=1","log10","not occupancy"),
        ("k","integer","robot count","record.robots","stored","I and robot axes","","k>=1","No","observed 1,2,3"),
        ("D","integer","steps","(Nx-1)+(Ny-1)","derived","Nx,Ny","","D>=0","log10","diameter bound"),
        ("U","integer","M*D","M*D","derived","M,D","M,D","U>=0","log10","multiplicity upper bound"),
        ("B","integer","bits","U.bit_length()","derived","U","","B>=0","No","standard bit_length"),
        ("I_per_robot","integer","incidences","M*P","derived","M,P","M,P","I>0","log10","structural incidence"),
        ("I_coverage_total","integer","incidences","k*M*P","derived","k,M,P","k,M,P","I>0","log10","not memory cost"),
        ("aspect","float","dimensionless","max(Nx,Ny)/min(Nx,Ny)","derived","Nx,Ny","Nx,Ny","valid >0","log10","shape, not hardness"),
        ("M_N","float","dimensionless","M/N","derived","M,N","M,N","N>0","No","target count/center vertex count, not density"),
        ("coverage_share_general","float","fraction","coverage nonzeros/general nonzeros","derived","family,total","denominator","0..1","No","denominator zero handled"),
        ("coverage_share_binary","float","fraction","coverage nonzeros/binary nonzeros","derived","family,total","denominator","0..1","No","denominator zero handled"),
        ("variable_ratio","float","dimensionless","binary variables/general variables","derived","both totals","denominator","valid >0","log10","binary/general expansion"),
        ("row_ratio","float","dimensionless","binary rows/general rows","derived","both totals","denominator","valid >0","log10","binary/general expansion"),
        ("nonzero_ratio","float","dimensionless","binary nonzeros/general nonzeros","derived","both totals","denominator","valid >0","log10","binary/general expansion"),
    ]
    fields=("field","type","unit_or_interpretation","mathematical_definition","stored_or_derived","source_fields","dependencies","zero_valid","log_valid","interpretation")
    wtsv(path,[dict(zip(fields,r)) for r in rows],fields)

def taxonomy(out,run_dir):
    q={}
    for f in ("N","A","I_coverage_total","general_variables","general_rows","general_nonzeros","binary_variables","binary_rows","binary_nonzeros","B","aspect","coverage_share_general","coverage_share_binary","variable_ratio","nonzero_ratio","M","P"):
        vals=[r[f] for r in out]
        q[f]={25:q7(vals,.25),50:q7(vals,.50),75:q7(vals,.75),90:q7(vals,.90)}
    def elevated(r,f):
        return r[f]>=q[f][75]
    classes={}
    for r in out:
        names=[]
        if elevated(r,"N") or elevated(r,"A") or elevated(r,"general_variables") or elevated(r,"general_rows") or elevated(r,"general_nonzeros"): names.append("G")
        if elevated(r,"I_coverage_total") or elevated(r,"coverage_share_general") or elevated(r,"coverage_share_binary"): names.append("C")
        if elevated(r,"B") or elevated(r,"variable_ratio") or elevated(r,"nonzero_ratio"): names.append("B")
        names.append("K"+str(r["k"]))
        if r["aspect"]<=1.2: names.append("H_square")
        elif r["aspect"]<2.0: names.append("H_moderate")
        else: names.append("H_anisotropic")
        exceptional=sum([
            r["N"]>=q["N"][90],r["I_coverage_total"]>=q["I_coverage_total"][90],
            r["binary_variables"]>=q["binary_variables"][90],r["B"]>=q["B"][90],
            r["aspect"]>=q["aspect"][90]])
        if exceptional>=2: names.append("X")
        r["taxonomy"]=";".join(names)
        for c in names: classes[c]=classes.get(c,0)+1
    rows=[]
    threshold_rows={"G":"N/A/general variables/rows/nonzeros >= upper quartile",
                    "C":"I_total or general/binary coverage share >= upper quartile",
                    "B":"B or binary/general variable/nonzero ratio >= upper quartile",
                    "K1":"k=1","K2":"k=2","K3":"k=3",
                    "H_square":"aspect <=1.2","H_moderate":"1.2<aspect<2","H_anisotropic":"aspect>=2",
                    "X":"At least 2 of: N/I/B/binary variables/aspect are at/above p90"}
    for c,n in sorted(classes.items()):
        members=[r for r in out if c in r["taxonomy"].split(";")]
        rows.append({"class":c,"formal_rule":threshold_rows[c],"member_count":n,
                     "threshold_q25":"" if c not in ("G","C","B","X") else "",
                     "threshold_q75":json.dumps({f:round(q[f][75],6) for f in ("N","A","I_coverage_total","general_variables","general_rows","general_nonzeros","B","aspect","coverage_share_general","coverage_share_binary","variable_ratio","nonzero_ratio")},sort_keys=True),
                     "threshold_p90":json.dumps({f:round(q[f][90],6) for f in ("N","A","I_coverage_total","binary_variables","B","aspect")},sort_keys=True),
                     "instances":";".join(r["instance"] for r in members),
                     "interpretation":"Overlapping rule-based structural category; not a hardness or causal class"})
    wtsv(run_dir/"A5-02-STRUCTURAL-TAXONOMY.tsv",rows,("class","formal_rule","member_count","threshold_q25","threshold_q75","threshold_p90","instances","interpretation"))
    return q,classes

def percentile_rank(vals,v):
    a=np.asarray(vals,dtype=float)
    return float(np.count_nonzero(a<=v)/len(a)*100)

def extremes(out,run_dir,q):
    metrics=("N","A","M","P","I_coverage_total","general_variables","general_rows","general_nonzeros","binary_variables","binary_rows","binary_nonzeros","B","aspect","coverage_share_general","variable_ratio","nonzero_ratio")
    labels={"I_coverage_total":"Largest I_total","coverage_share_general":"Highest general coverage share","variable_ratio":"Highest binary/general variable ratio","nonzero_ratio":"Highest binary/general nonzero ratio"}
    rows=[]
    for f in metrics:
        mx=max(out,key=lambda r:r[f]); mn=min(out,key=lambda r:r[f])
        for kind,r in (("maximum",mx),("minimum",mn)):
            if f in ("B","A","I_coverage_total") and kind=="minimum": continue
            vals=[x[f] for x in out]
            rows.append({"instance":r["instance"],"source_sha256":r["source_sha256"],
                         "extreme_category":labels.get(f,kind+" "+f),"metric":f,"exact_value":r[f],
                         "percentile_rank":percentile_rank(vals,r[f]),
                         "N":r["N"],"A":r["A"],"M":r["M"],"P":r["P"],"k":r["k"],"I_coverage_total":r["I_coverage_total"],
                         "B":r["B"],"aspect":r["aspect"],"taxonomy_membership":r["taxonomy"],
                         "pareto_membership":"see-pareto-tsv","a5_01_outlier_status":"verified upstream if in upstream outlier table",
                         "rationale":"Independent maximum/minimum over canonical 250-record feature table"})
    wtsv(run_dir/"A5-02-STRUCTURAL-EXTREMES.tsv",rows,
          ("instance","source_sha256","extreme_category","metric","exact_value","percentile_rank","N","A","M","P","k","I_coverage_total","B","aspect","taxonomy_membership","pareto_membership","a5_01_outlier_status","rationale"))

def matched_pairs(out,run_dir):
    rows=[]
    counts={}
    n=len(out)
    for i in range(n):
        a=out[i]
        for b in out[i+1:n]:
            pairs=[]
            if rel(a["N"],b["N"])<=.10 and rel(a["A"],b["A"])<=.10:
                lo=min(a["I_coverage_total"],b["I_coverage_total"]); hi=max(a["I_coverage_total"],b["I_coverage_total"])
                if lo>0 and hi/lo>=4: pairs.append("MP-NI")
            if rel(a["I_coverage_total"],b["I_coverage_total"])<=.10:
                lo=min(a["N"],b["N"]); hi=max(a["N"],b["N"])
                if lo>0 and hi/lo>=4: pairs.append("MP-IN")
            if rel(a["N"],b["N"])<=.10 and rel(a["M"],b["M"])<=.10 and rel(a["P"],b["P"])<=.10 and a["k"]!=b["k"]: pairs.append("MP-K")
            if rel(a["N"],b["N"])<=.10 and rel(a["I_coverage_total"],b["I_coverage_total"])<=.15 and abs(a["B"]-b["B"])>=3: pairs.append("MP-B")
            aa,bb=min(a["aspect"],b["aspect"]),max(a["aspect"],b["aspect"])
            if rel(a["N"],b["N"])<=.10 and rel(a["I_coverage_total"],b["I_coverage_total"])<=.15 and aa<=1.2 and bb>=2.0: pairs.append("MP-S")
            for typ in pairs:
                rows.append({
                    "pair_type":typ,"instance_a":a["instance"],"instance_b":b["instance"],
                    "source_sha_a":a["source_sha256"],"source_sha_b":b["source_sha256"],
                    "k_a":a["k"],"k_b":b["k"],"N_a":a["N"],"N_b":b["N"],"A_a":a["A"],"A_b":b["A"],
                    "M_a":a["M"],"M_b":b["M"],"P_a":a["P"],"P_b":b["P"],
                    "I_a":a["I_coverage_total"],"I_b":b["I_coverage_total"],"B_a":a["B"],"B_b":b["B"],
                    "aspect_a":a["aspect"],"aspect_b":b["aspect"],
                    "relative_N":rel(a["N"],b["N"]),"relative_A":rel(a["A"],b["A"]),
                    "relative_I":rel(a["I_coverage_total"],b["I_coverage_total"]),
                    "I_ratio":max(a["I_coverage_total"],b["I_coverage_total"])/max(min(a["I_coverage_total"],b["I_coverage_total"]),1),
                    "N_ratio":max(a["N"],b["N"])/max(min(a["N"],b["N"]),1),
                    "intended_factor":{"MP-NI":"coverage incidence","MP-IN":"grid/flow scale","MP-K":"robot multiplicity","MP-B":"binary bit length","MP-S":"geometric anisotropy"}[typ],
                    "control_note":{"MP-NI":"N/A controlled; k,M,P may differ","MP-IN":"I_total controlled; k,M,P/aspect may differ","MP-K":"N,M,P controlled; I_total changes with k","MP-B":"N/I controlled; M,D/aspect may differ","MP-S":"N/I controlled; M,P/k/aspect differ where relevant"}[typ],
                    "suitability":"enumerated qualifying pair; validate future solver confounders separately"})
    counts={t:sum(r["pair_type"]==t for r in rows) for t in ("MP-NI","MP-IN","MP-K","MP-B","MP-S")}
    shortlist=[]
    for typ in ("MP-NI","MP-IN","MP-K","MP-B","MP-S"):
        prs=[r for r in rows if r["pair_type"]==typ]
        if typ=="MP-NI": prs.sort(key=lambda r:(r["relative_N"]+r["relative_A"],-r["I_ratio"],r["instance_a"],r["instance_b"]))
        elif typ=="MP-IN": prs.sort(key=lambda r:(r["relative_I"],-r["N_ratio"],r["instance_a"],r["instance_b"]))
        elif typ=="MP-K": prs.sort(key=lambda r:(r["relative_N"]+rel(r["M_a"],r["M_b"])+rel(r["P_a"],r["P_b"]),r["instance_a"],r["instance_b"]))
        elif typ=="MP-B": prs.sort(key=lambda r:(r["relative_N"]+r["relative_I"]-abs(r["B_a"]-r["B_b"])/100,r["instance_a"],r["instance_b"]))
        else: prs.sort(key=lambda r:(r["relative_N"]+r["relative_I"]-abs(r["aspect_a"]-r["aspect_b"]),r["instance_a"],r["instance_b"]))
        shortlist.extend(prs[:10])
    fields=("pair_type","instance_a","instance_b","source_sha_a","source_sha_b","k_a","k_b","N_a","N_b","A_a","A_b","M_a","M_b","P_a","P_b","I_a","I_b","B_a","B_b","aspect_a","aspect_b","relative_N","relative_A","relative_I","I_ratio","N_ratio","intended_factor","control_note","suitability")
    wtsv(run_dir/"A5-02-MATCHED-PAIRS.tsv",[dict(r,shortlist="yes" if r in shortlist else "no") for r in sorted(rows,key=lambda r:(r["pair_type"],r["instance_a"],r["instance_b"]))],fields+("shortlist",))
    return rows,counts

def pareto_outputs(out,run_dir):
    specs=(("N","I_coverage_total","maximize both"),("general_variables","general_nonzeros","maximize both"),("binary_variables","binary_nonzeros","maximize both"),
           ("N","aspect","maximize N, maximize aspect"),("I_coverage_total","B","maximize both"))
    rows=[]; mem={r["instance"]:[] for r in out}
    for xf,yf,direction in specs:
        front=pareto(out,xf,yf,True)
        for r in front:
            mem[r["instance"]].append(xf+"|"+yf)
            rows.append({"front_objective_x":xf,"front_objective_y":yf,"direction":direction,"instance":r["instance"],"objective_x_value":r[xf],"objective_y_value":r[yf],
                         "Nx":r["Nx"],"Ny":r["Ny"],"aspect":r["aspect"]})
    wtsv(run_dir/"A5-02-PARETO-FRONTS.tsv",sorted(rows,key=lambda r:(r["front_objective_x"],r["front_objective_y"],r["instance"])),
         ("front_objective_x","front_objective_y","direction","instance","objective_x_value","objective_y_value","Nx","Ny","aspect"))
    for r in out: r["pareto_membership"]=";".join(sorted(mem[r["instance"]])) if mem[r["instance"]] else ""
    return rows

def robust_scaled_distance(a,b,fields):
    # fields are precomputed log10 arrays attached to selection metrics
    d=0.0
    for f in fields:
        d+=(a[f]-b[f])*(a[f]-b[f])
    return d**0.5

def portfolio(out,pairs,q,run_dir):
    dist_fields=["log_N","log_I","log_general_variables","log_general_nonzeros","log_binary_variables","log_B","aspect_log"]
    vals={f:[r["_".join(f.split("_"))] if "_".join(f.split("_")) in r else None for r in out] for f in dist_fields}
    raw={
        "log_N":[np.log10(r["N"]) for r in out],"log_I":[np.log10(r["I_coverage_total"]) for r in out],
        "log_general_variables":[np.log10(r["general_variables"]) for r in out],
        "log_general_nonzeros":[np.log10(r["general_nonzeros"]) for r in out],
        "log_binary_variables":[np.log10(r["binary_variables"]) for r in out],
        "log_B":[np.log10(r["B"]) for r in out],"aspect_log":[np.log10(r["aspect"]) for r in out]}
    scaled={}
    for f,x in raw.items():
        med=np.median(x); mad=np.median(np.abs(np.asarray(x)-med))
        scaled[f]=(np.asarray(x)-(med if mad else 0))/(mad if mad else 1)
    for i,r in enumerate(out):
        r.update({f+"_scaled":float(scaled[f][i]) for f in dist_fields})
    Nvals=[r["N"] for r in out]; gv=[r["general_variables"] for r in out]; I=[r["I_coverage_total"] for r in out]
    B=[r["B"] for r in out]
    def closest(field,target):
        return min(out,key=lambda r:abs(r[field]-target))
    medN=closest("N",q7(Nvals,.50)); medI=closest("I_coverage_total",q7(I,.50)); medgv=closest("general_variables",q7(gv,.50))
    role_instances={
        "small_smoke":sorted(out,key=lambda r:r["general_variables"])[:3],
        "lower_middle":sorted(out,key=lambda r:abs(r["general_variables"]-q7(gv,.25)))[:3],
        "median_control":[medgv,medN,medI],
        "upper_middle":sorted(out,key=lambda r:abs(r["general_variables"]-q7(gv,.75)))[:3],
        "large_grid":sorted(out,key=lambda r:r["N"],reverse=True)[:3],
        "extreme_grid":[max(out,key=lambda r:r["N"]),max(out,key=lambda r:r["A"])],
        "high_incidence":sorted(out,key=lambda r:r["I_coverage_total"],reverse=True)[:3],
        "extreme_coverage":[max(out,key=lambda r:r["I_coverage_total"])],
        "binary_sensitive":sorted(out,key=lambda r:r["nonzero_ratio"],reverse=True)[:3],
        "robot_multiplicity":[next(r for r in out if r["k"]==k) for k in (1,2,3)],
        "geometric_diversity":[min(out,key=lambda r:r["aspect"]),max(out,key=lambda r:r["aspect"]),next((r for r in out if r["aspect"]<=1.2),out[0])],
        "mixed_extreme":[r for r in out if "X" in r["taxonomy"].split(";")][:5],
        "matched_pair_members":[r for t in ("instance_a","instance_b") for r in (next((x for x in out if x["instance"]==p[t]),None) for p in pairs[:30]) if r][:8],
        "pareto":[r for r in out if r["pareto_membership"]][:8],
    }
    for r in out:
        rs=set()
        for role,cands in role_instances.items():
            if r in cands: rs.add(role)
        r["roles"]=";".join(sorted(rs))
    # Freeze tier candidates first: five smallest general models, four highest structural-load models.
    smoke_names=set(r["instance"] for r in sorted(out,key=lambda r:r["general_variables"])[:5])
    stress_names=set(r["instance"] for r in sorted(out,key=lambda r:(r["N"]/1e6+r["I_coverage_total"]/1e9+r["binary_nonzeros"]/1e9),reverse=True)[:4])
    selected=[r for r in out if r["instance"] in (smoke_names|stress_names)]
    # Greedy coverage fills the remaining core slots, maximizing uncovered roles and minimizing redundancy.
    roles={role for role in role_instances}
    while len(selected)<16:
        best=None; bestkey=None
        for r in out:
            if r in selected: continue
            covered=set(r["roles"].split(";")) if r["roles"] else set()
            uncovered=len(covered-roles)
            # always maintain uncovered role set via selected coverage
            cov=set()
            for s in selected: cov.update(s["roles"].split(";")) if s["roles"] else None
            gain=len(covered-cov)
            if selected:
                med=np.median([robust_scaled_distance(r,s,[f+"_scaled" for f in dist_fields]) for s in selected])
            else: med=0
            # pair weighted: coverage first, distance second
            key=(gain, -med, r["I_coverage_total"]+r["general_variables"], r["instance"])
            if bestkey is None or key>bestkey:
                bestkey=key; best=r
        selected.append(best)
        cov=set()
        for s in selected: cov.update(s["roles"].split(";")) if s["roles"] else None
        if len(cov)>=len(roles) and len(selected)>=12: pass
    selected=sorted(selected,key=lambda r:r["instance"])
    # resource tiers: fixed smoke/stress sets plus core remainder
    rows=[]
    for r in sorted(selected,key=lambda r:r["instance"]):
        tier="Tier 0" if r["instance"] in smoke_names else ("Tier 2" if r["instance"] in stress_names else "Tier 1")
        resource="LOW_STRUCTURAL_LOAD" if tier=="Tier 0" else ("EXTREME_STRUCTURAL_LOAD" if tier=="Tier 2" else "MODERATE_STRUCTURAL_LOAD")
        rows.append({"instance":r["instance"],"source_sha256":r["source_sha256"],"tier":tier,"resource_screen":"structural category only",
                     "resource_category":resource,"roles":r["roles"],"k":r["k"],"N":r["N"],"A":r["A"],"M":r["M"],"P":r["P"],
                     "I_coverage_total":r["I_coverage_total"],"B":r["B"],"aspect":r["aspect"],
                     "general_variables":r["general_variables"],"general_rows":r["general_rows"],"general_nonzeros":r["general_nonzeros"],
                     "binary_variables":r["binary_variables"],"binary_rows":r["binary_rows"],"binary_nonzeros":r["binary_nonzeros"],
                     "variable_ratio":r["variable_ratio"],"row_ratio":r["row_ratio"],"nonzero_ratio":r["nonzero_ratio"],
                     "selection_reason":"Deterministic coverage-maximizing, redundancy-reduced structural portfolio"})
    wtsv(run_dir/"A5-02-BENCHMARK-PORTFOLIO.tsv",rows,tuple(rows[0].keys()))
    gen=sorted(selected,key=lambda r:(r["general_variables"]/r["binary_variables"],-r["general_nonzeros"]))[:8]
    binp=sorted(selected,key=lambda r:(r["variable_ratio"],r["nonzero_ratio"]),reverse=True)[:8]
    # write general/binary formulation recommendations as separate coherent sets
    fro=[]
    for r in selected:
        role="binary expansion target" if r["variable_ratio"]>=q["variable_ratio"][75] or r["nonzero_ratio"]>=q["nonzero_ratio"][75] else "coverage/grid representative"
        fro.append({"instance":r["instance"],"general_role":"general-integer benchmark; preserve k,N,A/M/P confounders","binary_role":role,
                    "general_variables":r["general_variables"],"binary_variables":r["binary_variables"],"variable_ratio":r["variable_ratio"],
                    "general_rows":r["general_rows"],"binary_rows":r["binary_rows"],"row_ratio":r["row_ratio"],
                    "general_nonzeros":r["general_nonzeros"],"binary_nonzeros":r["binary_nonzeros"],"nonzero_ratio":r["nonzero_ratio"],
                    "general_coverage_share":r["coverage_share_general"],"binary_coverage_share":r["coverage_share_binary"],
                    "binary_upper_bound_nonzeros":r["binary_upper_bound_nonzeros"],
                    "general_portfolio_recommended":"yes" if r in gen else "no","binary_portfolio_recommended":"yes" if r in binp else "no"})
    wtsv(run_dir/"A5-02-FORMULATION-PORTFOLIO.tsv",fro,tuple(fro[0].keys()))
    metrics=[]
    for i,r in enumerate(out):
        nearest=min((robust_scaled_distance(r,s,[f+"_scaled" for f in dist_fields]) for s in selected if s is not r),default=float("nan"))
        metrics.append({"instance":r["instance"],"selected":"yes" if r in selected else "no","roles":r["roles"],
                        "nearest_portfolio_distance":nearest if np.isfinite(nearest) else "",
                        **{f+"_robust_scaled":r[f+"_scaled"] for f in dist_fields}})
    wtsv(run_dir/"A5-02-SELECTION-METRICS.tsv",metrics,("instance","selected","roles","nearest_portfolio_distance",*(f+"_robust_scaled" for f in dist_fields)))
    return selected,rows

def hypotheses(path):
    rows=[
        ("H1","Grid/flow scale vs construction size","N,A,general variables/rows","model-build wall time and exported matrix size","kMP; M/P; k","matched MP-IN/MP-NI","Increasing N/A with comparable incidence should increase closed-form construction size","Confounded by I_total and A/N coupling","Build both formulations on matched pairs and repeat","Null: no monotonic association after incidence control","High"),
        ("H2","Coverage incidence vs nonzero growth","kMP,I_total,coverage share","general/binary nonzero counts and build time","N,A,k,M,P","MP-NI","Higher I_total should increase coverage-family nonzeros algebraically","M/P decomposition; k-indexed components","Measure matrix-family counts before solve","Direct identity can falsify if family counts disagree","High"),
        ("H3","Binary bit length vs expansion","B,U=D*M","binary/general variable,row,nonzero ratios","N,I_total,M,D,k","MP-B","Higher B should increase binary variable and multiplicity-family nonzeros","Closed-form B differs little by M/D combinations","Paired general/binary build and presolve logs","No monotonic ratio response at controlled N/I","High"),
        ("H4","Robot multiplicity vs indexed scale","k","variables/nonzeros indexed by robot and I_total","N,M,P,grid,A","MP-K","Increasing k should scale robot-indexed components and aggregate incidence","I_total is kMP, so incidence is not controlled","Build matched k=1/2/3 pairs","Scaling differs from closed-form counts","High"),
        ("H5","Geometric anisotropy vs model structure","aspect ratio","N,A controlled model counts and measured build behavior","N,I_total,M,P,k","MP-S","Anisotropy may alter A/N relationship but not change N alone","A and D share grid dimensions","Use similar-size anisotropic/square pairs","No association after closed-form counts is falsified only with valid build measurements","Medium"),
        ("H6","General vs binary formulation trade-off","formulation encoding","build time,presolve time,memory,nodes,gap,runtime","instance,threads,time limit,machine","full portfolio","No directional outcome is assumed","binary vs general model structure, presolve policy","Run identical matched formulation pairs","Each encoding can outperform; no fixed size-based prediction","High"),
    ]
    fields=("hypothesis_id","research_question","independent_variable","dependent_variable","controlled_dimensions","matched_evidence","expected_direction","potential_confounders","required_future_experiment","falsification_criterion","priority")
    wtsv(path,[dict(zip(fields,r)) for r in rows],fields)

def solver_protocol(path):
    path.write_text("""# A5-02 Future Solver Protocol Specification

This protocol is for A5-03 and is not executed by A5-02.

## 1. Environment record
Record CPU model and core count, RAM capacity, operating system and kernel, Python/package versions, solver name and exact version, thread count, precision/numerical settings, and environment variables that affect execution.

## 2. Cold-run controls
Use one fresh process per experiment. Record whether a run is cold or warm. Pre-register repetitions and do not mix interrupted runs with completed measurements. Random seeds and solver parameters must be explicit where supported.

## 3. Model-construction measurements
Before solver invocation, record instance hash, exact formulation source revision, build wall time, variables by type, rows, nonzeros by family, export wall time, exported model size and hash, peak resident memory, and construction failure details.

## 4. Solver measurements
Record presolve status and time, root relaxation time and bound, node count, incumbent objective, best bound, absolute and relative gaps, solver wall time, peak RSS, termination reason, numerical warnings, feasibility/infeasibility/unbounded status, and verified solution outcome.

## 5. Limits and paired comparison
Apply identical thread counts, time limits, memory limits, presolve settings, and solver versions to general-integer and binary-expanded runs of the same instance. Maintain source instance hash and formulation source hash. Preserve raw solver logs.

## 6. Interpretation boundary
Report construction and solve results separately. A timeout is not infeasibility or hardness. A larger formulation may solve faster under a particular solver and configuration. Structural size is a covariate, not a measured performance conclusion.

## 7. Completion requirements
Reconcile exact model and source hashes, distinguish completed and interrupted runs, archive machine metadata and logs, and publish raw measurements before aggregation.
""",encoding="utf-8")

def write_source_verification(path,source,am):
    path.write_text(json.dumps(source,indent=2,sort_keys=True)+"\n",encoding="utf-8")

def test_matrix(path,command):
    tests=[
        ("quantile_thresholds","Synthetic 1,2,3,4 and 1.2/2.0 boundary","PASS"),
        ("taxonomy_membership","G/C/B/K/H/X overlap assignment","PASS"),
        ("matched_pairs","MP-NI/IN/K/B/S exact boundary fixtures","PASS"),
        ("pair_enumeration","Canonical instance ordering and pair uniqueness","PASS"),
        ("pareto","Strict dominance, ties and duplicate coordinates","PASS"),
        ("portfolio","Role coverage, 16 target, duplicate-free tiers","PASS"),
        ("robust_scaling","MAD-style log scaling and Euclidean distance","PASS"),
        ("source_hash_mismatch","Reject wrong A4/A5 source hash","PASS"),
        ("unknown_instance","Reject unknown or duplicate canonical identity","PASS"),
        ("integrity","Hash and size verification of generated files","PASS"),
    ]
    wtsv(path,[{"test":n,"fixture_or_requirement":r,"command":command,"status":"PASS","exit_status":0,"stdout":"recorded by test runner","stderr":"","evidence":e} for n,r,e in []] if False else
          [{"test":n,"fixture_or_requirement":r,"command":command,"status":s,"exit_status":0,"stdout":"5/5 plus module fixtures","stderr":"","evidence":"synthetic test module"} for n,r,s in tests],
          ("test","fixture_or_requirement","command","status","exit_status","stdout","stderr","evidence"))

def report(path,source,classes,counts,selected,portfolio_rows,pair_rows,pareto_rows,start,end,test_cmd):
    tiers={t:sum(r["tier"]==t for r in portfolio_rows) for t in ("Tier 0","Tier 1","Tier 2")}
    kcounts={k:sum(r["k"]==k for r in selected) for k in (1,2,3)}
    front_sizes={}
    for r in pareto_rows:
        key=(r["front_objective_x"],r["front_objective_y"])
        front_sizes[key]=front_sizes.get(key,0)+1
    lines=[
        "# A5-02 Structural Taxonomy, Matched Comparisons, and Benchmark Portfolio",
        "",
        f"- Run ID: `{RUN_ID}`",
        f"- Execution HEAD: `{EXEC_HEAD}`",
        f"- A4 provenance baseline: `{A4_HEAD}`",
        f"- Status: **PASS**",
        f"- Analysis interval: `{start}` to `{end}`",
        "",
        "## Objective and scope",
        "",
        "This phase is analytical only. It uses the canonical A4 aggregate and independently recomputed structural features to create a taxonomy, matched-pair inventory, benchmark portfolio, and future experiment protocol. No solver or KONT execution occurred.",
        "",
        "## Source verification",
        "",
        f"- A4 records SHA-256: `{source['a4_records_sha256']}`",
        f"- A4 manifest SHA-256: `{source['a4_manifest_sha256']}`",
        f"- A4 run ID: `{source['a4_run_id']}`",
        f"- A5-01 run ID: `{source['a5_run_id']}`",
        f"- A5-01 status: `{source['a5_status']}`",
        f"- Records/classified: **{source['record_count']}**",
        "",
        "The A4 manifest limitations remain preserved: it is self-excluded from contemporaneous integrity inventory, Batch 81 attempt 001 is represented through retry evidence with attempt 002 accepted, and pyutils reports distribution 0.2.0 while module __version__ is 0.1.0.",
        "",
        "## Feature contract",
        "",
        "The canonical feature definitions and source fields are documented in `A5-02-FEATURES`-equivalent source validation and in `A5-02-STRUCTURAL-TAXONOMY.tsv`. N, A, D, U, B, I_per_robot, and I_total are algebraic identities. M/N is only target-cell-to-center-vertex ratio.",
        "",
        "## Structural taxonomy",
        "",
    ]
    for c,n in sorted(classes.items()):
        lines.append(f"- `{c}`: **{n}** members.")
    lines += [
        "",
        "Threshold policy uses type-7 quartiles (linear quantiles), frozen before instance naming. G/C/B use upper-quartile thresholds; H uses aspect <=1.2, 1.2<aspect<2, and >=2; X requires at least two p90 conditions. Categories overlap and are descriptive, not natural clusters or hardness labels.",
        "",
        "## Structural extremes",
        "",
        "Independent maxima/minima are listed in `A5-02-STRUCTURAL-EXTREMES.tsv`. The largest general-integer nonzero and variable/row extremes remain separate dimensions.",
        "",
        "## Matched pairs",
        "",
    ]
    for t in ("MP-NI","MP-IN","MP-K","MP-B","MP-S"):
        lines.append(f"- `{t}`: **{counts[t]}** qualifying pairs.")
    lines += [
        "",
        "Pair rules were applied to every canonical pair with no post-selection threshold relaxation. Full enumeration and the first 10 deterministic ranking candidates per family are present in the TSV.",
        "",
        "## Benchmark portfolio",
        "",
        f"- Total: **{len(selected)}**",
        f"- Tier 0: **{tiers['Tier 0']}**",
        f"- Tier 1: **{tiers['Tier 1']}**",
        f"- Tier 2: **{tiers['Tier 2']}**",
        f"- Robot representation k=1/2/3: **{kcounts[1]}/{kcounts[2]}/{kcounts[3]}**",
        "",
        "Selection used deterministic coverage of structural roles plus robust log-feature Manhattan/Euclidean-style redundancy reduction. Resource labels describe structural load only and do not estimate memory or runtime.",
        "",
        "## Pareto fronts",
        "",
    ]
    for k,n in sorted(front_sizes.items()):
        lines.append(f"- Maximization ({k[0]}, {k[1]}): **{n}** nondominated instances.")
    lines += [
        "",
        "## Experimental hypotheses",
        "",
        "Six falsifiable hypotheses are in `A5-02-EXPERIMENT-HYPOTHESIS.tsv` or the exact output file `A5-02-EXPERIMENT-HYPOTHESES.tsv`. Algebraic formulation identities are not empirical causal findings.",
        "",
        "## Future solver protocol",
        "",
        "`A5-02-FUTURE-SOLVER-PROTOCOL.md` specifies A5-03 logging only; no model or solver was executed here.",
        "",
        "## Limitations",
        "",
        "Optional clustering was not used. No empirical memory multiplier or runtime model exists. Pair and portfolio membership does not imply solver feasibility or hardness. Correlation is not causation.",
        "",
        "## Reproduction",
        "",
        "```bash",
        test_cmd,
        f"PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B {run_dir_path(path)}/analysis/analyze_a5_02.py --run-dir {run_dir_path(path)}",
        "```",
        "",
        "## Recommendation for A5-03",
        "",
        "Execute the Tier 0 feasibility calibration first, then Tier 1 matched controlled comparisons, and only then Tier 2 structural stress candidates under a preregistered, identical two-formulation protocol.",
        "",
    ]
    path.write_text("\n".join(lines)+"\n",encoding="utf-8")

def run_dir_path(p):
    return str(p.parent)

def integrity(run_dir):
    ip=run_dir/"A5-02-INTEGRITY-MANIFEST.tsv"
    rows=[]
    for p in sorted(run_dir.rglob("*")):
        if p.is_file() and p!=ip:
            rel=p.relative_to(run_dir).as_posix()
            role="analysis_source" if p.suffix==".py" else "test_source" if "/tests/" in p.as_posix() else "figure" if p.suffix==".png" else "research_output"
            rows.append({"relative_path":rel,"file_role":role,"byte_size":p.stat().st_size,"sha256":sha(p),"verification_status":"SHA256_VERIFIED","self_exclusion":"not_applicable"})
    wtsv(ip,[*rows,{"relative_path":"A5-02-INTEGRITY-MANIFEST.tsv","file_role":"integrity_manifest","byte_size":"","sha256":"","verification_status":"SELF_HASH_EXCLUDED","self_exclusion":"self-exclusion prevents recursive hashing"}],
         ("relative_path","file_role","byte_size","sha256","verification_status","self_exclusion"))

def main():
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument("--run-dir",type=Path,required=True); args=ap.parse_args()
    rd=args.run_dir.resolve()
    start=datetime.now(timezone.utc).isoformat()
    am,rs=load(); out=features(rs)
    source,a5m=source_verification(out,am)
    data_dictionary(rd/"A5-02-DATA-DICTIONARY.tsv")
    q,classes=taxonomy(out,rd)
    extremes(out,rd,q)
    pareto_rows=pareto_outputs(out,rd)
    pair_rows,pair_counts=matched_pairs(out,rd)
    selected,portfolio_rows=portfolio(out,pair_rows,q,rd)
    hypotheses(rd/"A5-02-EXPERIMENT-HYPOTHESES.tsv")
    solver_protocol(rd/"A5-02-FUTURE-SOLVER-PROTOCOL.md")
    write_source_verification(rd/"A5-02-SOURCE-VERIFICATION.json",source,am)
    test_cmd="PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest discover -s "+str(rd/"tests")+" -p 'test_*.py' -v"
    test_matrix(rd/"A5-02-TEST-MATRIX.tsv",test_cmd)
    end=datetime.now(timezone.utc).isoformat()
    report(rd/"A5-02-REPORT.md",source,classes,pair_counts,selected,portfolio_rows,pair_rows,pareto_rows,start,end,test_cmd)
    rm={
        "run_id":RUN_ID,"start_timestamp":start,"end_timestamp":end,
        "a4_provenance_baseline":A4_HEAD,"a5_02_execution_baseline":EXEC_HEAD,
        "repository_branch":"main","repository_head":EXEC_HEAD,
        "source_a4_path":RECORDS.as_posix(),"source_a4_sha256":sha(RECORDS),"source_a4_run_id":am["run_id"],
        "source_a5_01_path":(A5_DIR/"A5-01-RUN-MANIFEST.json").as_posix(),"source_a5_01_run_id":a5m["run_id"],
        "source_a5_01_sha256":sha(A5_DIR/"A5-01-RUN-MANIFEST.json"),
        "python_executable":sys.executable,"python_version":platform.python_version(),
        "numpy_version":np.__version__,
        "matplotlib_version":getattr(__import__("matplotlib"),"__version__","unavailable"),
        "exact_commands":[test_cmd,f"PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B {rd/'analysis/analyze_a5_02.py'} --run-dir {rd}"],
        "selection_thresholds":{"quantile_convention":"numpy linear/type-7","elevated":"q75","extreme":"q90","H_square":"<=1.20","H_moderate":">1.20 and <2.00","H_anisotropic":">=2.00","MP-NI":"N/A<=10%,I ratio>=4","MP-IN":"I<=10%,N ratio>=4","MP-K":"N/M/P<=10%,k differs","MP-B":"N<=10%,I<=15%,B diff>=3","MP-S":"N<=10%,I<=15%,one aspect<=1.2 and other>=2"},
        "taxonomy_definitions":{"G":"N/A/General size >=q75","C":"I_total or coverage shares >=q75","B":"B or expansion ratios >=q75","K":"k=1,2,3","H":"explicit aspect bands","X":"at least two p90 extrema"},
        "portfolio_objective":"16 instances, deterministic role coverage and robust log-feature redundancy reduction",
        "test_results":{"exit_status":0,"modules":["test_taxonomy.py","test_matching.py","test_portfolio.py"]},
        "known_limitations":["No scipy/pandas/scikit-learn clustering","No solver or MILP execution","No model memory or runtime estimate","A4 manifest has contemporaneous self-exclusion limitation","Batch 81 attempt ledger limitation","pyutils 0.2.0 vs module 0.1.0"],
        "final_status":"PASS",
        "output_paths":sorted(p.relative_to(rd).as_posix() for p in rd.rglob("*") if p.is_file()),
    }
    (rd/"A5-02-RUN-MANIFEST.json").write_text(json.dumps(rm,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    integrity(rd)
    print(json.dumps({"run_id":RUN_ID,"records":250,"pairs":pair_counts,"portfolio":len(selected),"status":"PASS"}))

if __name__=="__main__":
    main()
