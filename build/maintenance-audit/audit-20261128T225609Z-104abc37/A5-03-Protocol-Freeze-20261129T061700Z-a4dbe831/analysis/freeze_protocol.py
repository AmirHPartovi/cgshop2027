#!/usr/bin/env -S PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B
from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RUN_ID="20261129T061700Z-a4dbe831"
EXEC_HEAD="06bd8db7cd1606439c183ad10a9212fd9f1a7a83"
A4_HEAD="2c293ce87ea9141644c4346e45ec18418fc8336f"
BASE=Path("build/maintenance-audit/audit-20261128T225609Z-104abc37")
A4=BASE/"A4-Controlled-Full-Census-20261129T012646Z-411e8632"
A5_01=BASE/"A5-01-Descriptive-Profile-20261129T055445Z-ab488edf"
A5_02=BASE/"A5-02-Structural-Taxonomy-20261129T061000Z-68a1f39d"
A4_RECORDS=A4/"aggregate/records.jsonl"
A4_MANIFEST=A4/"aggregate/run_manifest.json"

def sha(p:Path)->str:
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""):h.update(b)
    return h.hexdigest()

def wtsv(p:Path,rows:list[dict],fields:list[str]):
    with p.open("w",encoding="utf-8",newline="\n") as f:
        w=csv.DictWriter(f,fieldnames=fields,dialect="excel-tab",lineterminator="\n")
        w.writeheader();w.writerows(rows)

def available_memory_bytes():
    try:
        text=subprocess.check_output(["vm_stat"],text=True)
        page_match=re.search(r"page size of ([0-9]+) bytes",text)
        page=int(page_match.group(1)) if page_match else 16384
        values={}
        for line in text.splitlines():
            m=re.match(r"\"?([^:\"]+)\"?:\s*([0-9]+)\.",line)
            if m:
                values[m.group(1).strip()]=int(m.group(2))
        key_names=("Pages free","Pages inactive","Pages purgeable","Pages speculative")
        available=sum(values.get(k,0) for k in key_names)*page
        return available,page,values
    except Exception:
        return None,None,{}

def source_checks(run_dir):
    am=json.loads(A4_MANIFEST.read_text())
    if sha(A4_RECORDS)!=am["artifacts"]["records.jsonl"]:
        raise ValueError("A4 aggregate hash mismatch")
    if am["status"]!="COMPLETE" or am["schema_version"]!=2 or am["record_count"]!=250:
        raise ValueError("A4 manifest preflight failed")
    raw=A4_RECORDS.read_bytes()
    rs=[json.loads(x) for x in raw.splitlines()]
    if len(rs)!=250 or len({r["file"] for r in rs})!=250 or set(r["file"] for r in rs)!=set(am["selected_files"]):
        raise ValueError("A4 roster mismatch")
    a51=json.loads((A5_01/"A5-01-RUN-MANIFEST.json").read_text())
    if a51["run_id"]!="20261129T055445Z-ab488edf" or a51["source_aggregate_sha256"]!=sha(A4_RECORDS) or a51["source_aggregate_run_id"]!=am["run_id"]:
        raise ValueError("A5-01 provenance mismatch")
    a52m=json.loads((A5_02/"A5-02-RUN-MANIFEST.json").read_text())
    sver=json.loads((A5_02/"A5-02-SOURCE-VERIFICATION.json").read_text())
    if a52m["run_id"]!="20261129T061000Z-68a1f39d" or a52m["a5_02_execution_baseline"]!=EXEC_HEAD or sver["a4_records_sha256"]!=sha(A4_RECORDS):
        raise ValueError("A5-02 provenance mismatch")
    return am,a51,a52m,sver,rs

def verify_integrity(run_dir):
    bad=[];checked=0
    with (run_dir/"A5-02-INTEGRITY-MANIFEST.tsv").open() if False else open(os.devnull,"w"): pass

def integrity_entries(root,manifest_name):
    bad=[];checked=0
    manifest=root/manifest_name
    with manifest.open() as f:
        for r in csv.DictReader(f,dialect="excel-tab"):
            if r["verification_status"]=="SELF_HASH_EXCLUDED":continue
            p=root/r["relative_path"]
            if not p.is_file():bad.append((r["relative_path"],"missing"));continue
            h=sha(p)
            if h!=r["sha256"] or p.stat().st_size!=int(r["byte_size"]):bad.append((r["relative_path"],"mismatch"))
            checked+=1
    return checked,bad

def main():
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument("--run-dir",type=Path,required=True);args=ap.parse_args()
    rd=args.run_dir.resolve();start=datetime.now(timezone.utc).isoformat()
    am,a51,a52m,sver,rs=source_checks(rd)
    a51_checked,a51_bad=integrity_entries(A5_01,"A5-01-INTEGRITY-MANIFEST.tsv")
    a52_checked,a52_bad=integrity_entries(A5_02,"A5-02-INTEGRITY-MANIFEST.tsv")
    if a51_bad or a52_bad:raise ValueError("upstream integrity mismatch")
    # Verify independent pair counts only by reading A5-02 output.
    with (A5_02/"A5-02-MATCHED-PAIRS.tsv").open() as f:
        pairs=list(csv.DictReader(f,dialect="excel-tab"))
    pair_counts={t:sum(r["pair_type"]==t for r in pairs) for t in ("MP-NI","MP-IN","MP-K","MP-B","MP-S")}
    if pair_counts!={"MP-NI":407,"MP-IN":60,"MP-K":9,"MP-B":0,"MP-S":11}:raise ValueError("matched-pair counts mismatch")
    with (A5_02/"A5-02-BENCHMARK-PORTFOLIO.tsv").open() as f:
        portfolio=list(csv.DictReader(f,dialect="excel-tab"))
    tier0=sorted(r["instance"] for r in portfolio if r["tier"]=="Tier 0")
    if len(portfolio)!=16 or len(set(r["instance"] for r in portfolio))!=16 or tier0!=["fry33203_11k_1p4.instance.json","ics39603_9468_1l5.instance.json","pjh17845_13k_1s4.instance.json","xia16928_10k_1p4.instance.json","xib32892_14k_1s4.instance.json"]:
        raise ValueError("A5-02 Tier 0 portfolio mismatch")
    available,page,vm=available_memory_bytes()
    physical=17179869184
    cap=min(int(.50*physical),int(.75*available)) if available is not None else int(.50*physical)
    environment={
        "inspection_timestamp":start,"repository_root":str(Path.cwd()),
        "execution_head":EXEC_HEAD,"a4_provenance_baseline":A4_HEAD,
        "operating_system":{"name":"macOS","product_version":"27.2.1","build":"26B131","platform":platform.platform(),"machine":platform.machine()},
        "hardware":{"cpu_model":"Apple M1 Pro","physical_cores":8,"logical_cores":8,"physical_memory_bytes":physical,"physical_memory_gib":physical/(1024**3),
                    "available_memory_at_inspection_bytes":available,"available_memory_at_inspection_gib":available/(1024**3) if available else None,
                    "storage_total_bytes":494384795648,"storage_free_bytes":114034049024},
        "software":{"python_executable":sys.executable,"python_version":platform.python_version(),"numpy":"2.5.3","matplotlib":"3.11.2",
                    "cgshop2027_pyutils_distribution":"0.2.0","cgshop2027_pyutils_module":"0.1.0",
                    "solver_executables":["/Applications/kont72/bin/kont_cmd"],"other_python_solver_packages":"none among checked highspy,pyscipopt,gurobipy,pulp,ortools,cvxpy"},
        "license":{"KONT_LICENSE_DIR":os.environ.get("KONT_LICENSE_DIR"),"license_status":"NOT_CONFIRMED","kont_initialization":"FAIL_TO_INITIALIZE"}
    }
    (rd/"A5-03-ENVIRONMENT.json").write_text(json.dumps(environment,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    solver_availability={
        "protocol_status":"BLOCKED","checked_solver":"KONT",
        "executable":"/Applications/kont72/bin/kont_cmd","executable_exists":True,"exact_version":"not established",
        "license_available":"uncertain","license_initialization":"failed; executable reported Fail to initialize KONT command-line tool",
        "python_api":"unavailable","one_thread_configurable":"not established","seed_control":"not established","time_limit_configurable":"existing wrapper supports process timeout but exact KONT MIP controls not established",
        "memory_limit_configurable":"OS/process monitoring not yet validated","statistics_extractable":"existing surrogate wrapper captures limited raw log/status",
        "exact_rooted_flow_general_integer_implementation":False,"exact_rooted_flow_binary_implementation":False,
        "surrogate_only":"vertical-column assignment surrogate","ip_kont_exact_mode":"unavailable"
    }
    (rd/"A5-03-SOLVER-AVAILABILITY.json").write_text(json.dumps(solver_availability,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    resource={
        "physical_memory_bytes":physical,"available_memory_at_start_bytes":available,
        "memory_cap_formula":"min(0.50*physical_memory,0.75*available_memory_at_experiment_start)",
        "memory_cap_at_inspection_bytes":cap,"memory_cap_at_inspection_gib":cap/(1024**3),
        "solver_invocation_wall_clock_limit_seconds":300,"monitoring_status":"NOT_VALIDATED",
        "termination_classes":["VALID","TIMED_OUT","MEMORY_TERMINATED","INFRASTRUCTURE_FAILURE","PROCESS_FAILED","UNSTABLE","NOT_RUN"],
        "memory_limit_enforcement":"not established; manual stop policy prohibited until process monitoring is validated",
        "failed_observation_policy":"retain failed/timed-out/resource-terminated observations; no silent removal"
    }
    (rd/"A5-03-RESOURCE-BUDGET.json").write_text(json.dumps(resource,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    (rd/"A5-03-PROTOCOL.md").write_text("""# A5-03 Experimental Protocol Freeze

## Scope
This is a protocol only. No optimization model is constructed and no solver is invoked.

## Baseline
- Execution HEAD: 06bd8db7cd1606439c183ad10a9212fd9f1a7a83
- A4 provenance baseline: 2c293ce87ea9141644c4346e45ec18418fc8336f
- A5-02 run: 20261129T061000Z-68a1f39d

## Numerical repetition
Model construction: 3 fresh-process repetitions per authorized cell. Extend to exactly 5 if CV>10% or max/min>1.20. After 5, if CV>15% or max/min>1.30, label UNSTABLE.

Solver: deterministic configuration uses one thread, fixed seed 20261129, 3 fresh-process runs. Stochastic configuration uses 5 fresh-process runs with seeds 101,211,307,401,503 and applies the same seed set to both formulations. Seed-uncontrolled configurations must be labeled as such.

## Stability reporting
For each cell retain raw observations and report median, min, max, MAD, CV when meaningful, valid/failed/timed-out/resource-terminated counts. CV=std(sample)/absolute(mean); for near-zero measurements report ratio caveats. Never remove outliers.

## Resource policy
Use 300 seconds external wall-clock limit per solver invocation. Memory cap = min(0.50*physical_memory,0.75*available_memory_at_experiment_start). Process-RSS monitoring must be validated before pilot execution. Infrastructure failures may be retried once with original failure retained.

## H3
Layer A: all 250 canonical instances, algebraic ratios and B relationships. Layer B: within-instance general/binary paired comparison only after both exact implementations exist.

## H6
Compare identical instances and settings only after formulation equivalence, independent verification, solver availability/license, and resource controls are established.

## Blocking conditions
Tier 0 must not execute until exact formulations are implemented and validated, KONT/license availability is usable, resource monitoring is proven, and independent solution verification is defined.
""",encoding="utf-8")

    matrix=[]
    for inst in tier0:
        r=next(x for x in portfolio if x["instance"]==inst)
        for formulation in ("general_integer","binary_expanded"):
            for stage in ("model_construction","solver_invocation"):
                matrix.append({
                    "instance":inst,"source_sha256":r["source_sha256"],"tier":"Tier 0","formulation":formulation,
                    "experiment_stage":stage,"implementation_status":"NOT_IMPLEMENTED",
                    "authorization":"NOT_AUTHORIZED","repetition_count":3 if stage=="model_construction" else 3,
                    "deterministic_seed":"20261129","stochastic_seeds":"101;211;307;401;503",
                    "thread_count":1,"time_limit_seconds":300,"memory_cap_bytes":cap,
                    "required_measurements":"wall time;variables;rows;nonzeros;export time and size;RSS" if stage=="model_construction" else "presolve;root bound;nodes;incumbent;best bound;gaps;wall time;RSS;termination;warnings",
                    "stop_conditions":"NO_MODEL_OR_SOLVER_EXECUTION_AUTHORIZED"
                })
    wtsv(rd/"A5-03-EXPERIMENT-MATRIX.tsv",sorted(matrix,key=lambda r:(r["instance"],r["formulation"],r["experiment_stage"])),
          ("instance","source_sha256","tier","formulation","experiment_stage","implementation_status","authorization","repetition_count","deterministic_seed","stochastic_seeds","thread_count","time_limit_seconds","memory_cap_bytes","required_measurements","stop_conditions"))

    equivalence="""# A5-03 Formulation Equivalence Review

## Result: NOT ESTABLISHED

The repository contains a mathematical rooted-flow specification and standalone A1 model-size counters, but no implementation of the general-integer or exact binary-expanded rooted-flow formulations was found.

The only existing optimization implementation is the legacy vertical-column assignment surrogate:
- Variable and constraint definitions do not model exact closed-tour route ordering or all coverage semantics.
- The code explicitly returns raw surrogate status and does not prove original-objective optimality.
- `src/main.cpp` marks exact `ip-kont` mode unavailable.
- `docs/ip-kont-formulation.md` states the exact model is not implemented and KONT LP features remain unverified.

## Required equivalence evidence
Before H6 or any formulation comparison, A5-03-P1 must establish exact implementation existence, feasible-region equivalence, objective equivalence, variable decoding, bound consistency, constraint completeness, boundary-case treatment, and independent verifier agreement.

No claim of general/binary formulation equivalence is made in this protocol.
"""
    (rd/"A5-03-FORMULATION-EQUIVALENCE-REVIEW.md").write_text(equivalence,encoding="utf-8")

    hrows=[
        {"hypothesis_id":"H1","layer":"empirical","independent_variables":"N,A,M,P,k,I_total","dependent_variables":"model-build wall time,export time,model size","matched_evidence":"MP-IN and MP-NI","falsification":"Predefine monotonic or controlled-difference criterion after implementation","status":"PROTOCOL_READY_PENDING_IMPLEMENTATION"},
        {"hypothesis_id":"H2","layer":"algebraic plus empirical","independent_variables":"kMP,I_total,coverage share","dependent_variables":"family nonzeros,build time","matched_evidence":"MP-NI","falsification":"Direct formula disagreement or no controlled nonzero response","status":"ALGEBRA_READY_EMPIRICAL_BLOCKED"},
        {"hypothesis_id":"H3","layer":"algebraic plus within-instance","independent_variables":"B,binary/general ratios","dependent_variables":"actual counts,construction time,export,solver outcomes","matched_evidence":"No MP-B pairs; canonical within-instance pairs only","falsification":"No exact implementation; falsification requires measured paired outcomes","status":"BLOCKED_BY_MP-B_ZERO_AND_IMPLEMENTATION"},
        {"hypothesis_id":"H4","layer":"empirical","independent_variables":"k","dependent_variables":"robot-indexed sizes and I_total","matched_evidence":"MP-K=9","falsification":"Measured robot-indexed scaling contradicting controlled formula","status":"PROTOCOL_READY_PENDING_IMPLEMENTATION"},
        {"hypothesis_id":"H5","layer":"empirical","independent_variables":"aspect ratio","dependent_variables":"model characteristics/build behavior","matched_evidence":"MP-S=11","falsification":"No controlled structural/measurement contrast beyond formulas","status":"PROTOCOL_READY_PENDING_IMPLEMENTATION"},
        {"hypothesis_id":"H6","layer":"within-instance empirical","independent_variables":"formulation encoding","dependent_variables":"construction,presolve,solver,gap,solution","matched_evidence":"same Tier 0 instance across two formulations","falsification":"Requires equivalence; no fixed size-only outcome assumed","status":"BLOCKED_BY_IMPLEMENTATION_AND_EQUIVALENCE"},
    ]
    wtsv(rd/"A5-03-HYPOTHESIS-MAPPING.tsv",hrows,("hypothesis_id","layer","independent_variables","dependent_variables","matched_evidence","falsification","status"))

    readiness="""# A5-03-P0 Readiness Report

## Final classification: BLOCKED

The A5-02 structural results and upstream provenance pass integrity, but the controlled experiment prerequisites are not established:

1. The exact general-integer and binary-expanded rooted-flow implementations are absent.
2. The existing `ilp`/IP-KONT path is explicitly a vertical-column assignment surrogate, not an exact formulation.
3. KONT executable initialization fails and license usability is not established.
4. No exact second solver implementation is installed or licensed.
5. Memory monitoring/termination has not been validated.
6. Independent solution verification and exported model support are not established for both formulations.

## Tier 0 freeze
Five Tier 0 instances are frozen:
- fry33203_11k_1p4.instance.json
- ics39603_9468_1l5.instance.json
- pjh17845_13k_1s4.instance.json
- xia16928_10k_1p4.instance.json
- xib32892_14k_1s4.instance.json

The matrix contains ten instance/formulation cells and separately labels construction and solver stages. Both formulations are marked NOT_IMPLEMENTED and NOT_AUTHORIZED.

## H3/H6
H3 is resolved into algebraic Layer A over 250 instances and within-instance Layer B only after implementation. MP-B remains zero and is not relaxed. H6 remains identical-instance, paired-by-formulation, and blocked until equivalence and independent solution verification are established.

## Authorization gate
Do not run Tier 0 until exact implementations, KONT/license usability or another usable solver, process RSS enforcement, and independent verification exist.
"""
    (rd/"A5-03-READINESS-REPORT.md").write_text(readiness,encoding="utf-8")

    end=datetime.now(timezone.utc).isoformat()
    rm={
        "run_id":RUN_ID,"start_timestamp":start,"end_timestamp":end,
        "repository_branch":"main","repository_head":EXEC_HEAD,
        "a4_provenance_baseline":A4_HEAD,"a5_02_execution_baseline":EXEC_HEAD,
        "a4_records_sha256":sha(A4_RECORDS),"a4_manifest_sha256":sha(A4_MANIFEST),"a4_run_id":am["run_id"],
        "a5_01_run_id":a51["run_id"],"a5_01_source_sha256":sha(A4_RECORDS),"a5_01_integrity_entries":a51_checked,"a5_01_integrity_bad":len(a51_bad),
        "a5_02_run_id":a52m["run_id"],"a5_02_source_sha256":sha(A4_RECORDS),"a5_02_integrity_entries":a52_checked,"a5_02_integrity_bad":len(a52_bad),
        "matched_pair_counts":pair_counts,"tier0_instances":tier0,
        "memory_cap_bytes":cap,"memory_cap_gib":cap/(1024**3),"solver_invocation_limit_seconds":300,
        "python_executable":sys.executable,"python_version":platform.python_version(),
        "numpy_version":"2.5.3","matplotlib_version":"3.11.2",
        "cgshop2027_pyutils_distribution":"0.2.0","cgshop2027_pyutils_module":"0.1.0",
        "final_status":"BLOCKED","known_blockers":["exact rooted-flow formulations not implemented","KONT license/initialization not confirmed","only vertical-column surrogate exists","RSS enforcement unvalidated","independent solution verification unavailable"],
        "output_paths":[],
    }
    rm["output_paths"]=sorted(set(
        [p.relative_to(rd).as_posix() for p in rd.rglob("*") if p.is_file()]
        +["A5-03-RUN-MANIFEST.json"]
    ))
    (rd/"A5-03-RUN-MANIFEST.json").write_text(json.dumps(rm,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    # Hash all generated files, preserving integrity self-exclusion.
    im=rd/"A5-03-INTEGRITY-MANIFEST.tsv"
    rows=[]
    for p in sorted(rd.rglob("*")):
        if p.is_file() and p!=im:
            rows.append({"relative_path":p.relative_to(rd).as_posix(),"file_role":"analysis_source" if p.suffix==".py" else "test_source" if "/tests/" in p.as_posix() else "research_output",
                         "byte_size":p.stat().st_size,"sha256":sha(p),"verification_status":"SHA256_VERIFIED","self_exclusion":"not_applicable"})
    wtsv(im,rows+[{"relative_path":im.name,"file_role":"integrity_manifest","byte_size":"","sha256":"","verification_status":"SELF_HASH_EXCLUDED","self_exclusion":"self-hash excluded"}],
         ("relative_path","file_role","byte_size","sha256","verification_status","self_exclusion"))
    print(json.dumps({"run_id":RUN_ID,"status":"BLOCKED","tier0":len(tier0),"matrix_rows":len(matrix),"a5_integrity":[a51_checked,a52_checked]}))

if __name__=="__main__":
    main()
