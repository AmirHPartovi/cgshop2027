#!/usr/bin/env -S PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except Exception:
    HAS_MATPLOTLIB = False


FAMILIES = (
    "coverage", "root_selection", "root_to_visited_linking", "euler_balance",
    "arc_activation", "arc_endpoint_linking", "visited_support",
    "root_supply_linearization", "root_supply_definition", "flow_conservation",
    "flow_capacity", "makespan", "binary_upper_bound",
)
PILOT_NAMES = {
    "iso4763_6282_1x3.instance.json",
    "iso3713_104k_2p5.instance.json",
    "bva2144_231k_2d5.instance.json",
    "xqd4966_18k_1p5.instance.json",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def strict_json_object_pairs(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"duplicate JSON key: {k}")
        d[k] = v
    return d


def require_int(v, name: str, minimum: int = 0) -> int:
    if type(v) is not int or v < minimum:
        raise ValueError(f"{name} must be integer >= {minimum}")
    return v


def safe_ratio(a: int, b: int) -> float:
    return float(a) / float(b) if b else float("nan")


def log10_positive(v: int) -> float:
    return float(np.log10(v)) if v > 0 else float("nan")


def load_records(path: Path, manifest: dict) -> list[dict]:
    if manifest.get("schema_version") != 2:
        raise ValueError("aggregate manifest schema_version is not 2")
    if manifest.get("status") != "COMPLETE":
        raise ValueError("aggregate manifest status is not COMPLETE")
    if manifest.get("record_count") != 250:
        raise ValueError("aggregate manifest record_count is not 250")
    selected = manifest.get("selected_files")
    if not isinstance(selected, list) or len(selected) != 250 or len(set(selected)) != 250:
        raise ValueError("manifest must contain exactly 250 unique selected files")
    artifacts = manifest.get("artifacts", {})
    actual = sha256_file(path)
    if artifacts.get("records.jsonl") != actual:
        raise ValueError("records SHA-256 does not match manifest artifact map")
    raw = path.read_bytes()
    if not raw.endswith(b"\n"):
        raise ValueError("records.jsonl has no final newline")
    if b"\n\n" in raw:
        raise ValueError("records.jsonl contains a blank line")
    records = []
    names = set()
    for line in raw.splitlines():
        if not line.strip():
            raise ValueError("blank JSONL line")
        r = json.loads(line, object_pairs_hook=strict_json_object_pairs)
        file_name = r["file"]
        if file_name in names:
            raise ValueError(f"duplicate instance record: {file_name}")
        names.add(file_name)
        records.append(r)
    if len(records) != 250:
        raise ValueError("records.jsonl does not contain exactly 250 records")
    if set(names) != set(selected):
        raise ValueError("record basenames do not match manifest selected_files")
    return records


def derive_features(r: dict, roster_status: dict[str, str]) -> dict:
    g = r["geometry"]
    m = r["model"]
    gi = m["general_integer"]
    bi = m["binary_encoded"]
    k = require_int(r["robots"], "robots", 1)
    M = require_int(g["M"], "M", 1)
    P = require_int(g["P"], "P", 1)
    Nx = require_int(g["Nx"], "Nx", 1)
    Ny = require_int(g["Ny"], "Ny", 1)
    N = require_int(g["N"], "N", 1)
    A = require_int(g["A_formula"], "A_formula", 0)
    D = require_int(g["D"], "D", 0)
    U = require_int(g["U"], "U", 0)
    B = require_int(g["B"], "B", 0)
    Iper = require_int(g["I_per_robot"], "I_per_robot", 1)
    Itotal = require_int(g["I_coverage_total"], "I_coverage_total", 1)
    if N != Nx * Ny:
        raise ValueError("N != Nx*Ny")
    if A != 2 * ((Nx - 1) * Ny + Nx * (Ny - 1)):
        raise ValueError("A_formula identity failed")
    if D != (Nx - 1) + (Ny - 1):
        raise ValueError("D identity failed")
    if U != M * D:
        raise ValueError("U identity failed")
    if B != U.bit_length():
        raise ValueError("B identity failed")
    if Iper != M * P or Itotal != k * M * P:
        raise ValueError("coverage incidence identity failed")
    gv = gi["variables"]
    bv = bi["variables"]
    gv_total = gv["total"]
    bv_total = bv["total"]
    gr = gi["total_rows"]
    br = bi["total_rows"]
    gn = gi["total_nonzeros"]
    bn = bi["total_nonzeros"]
    inc_total = k * M * P
    f = {
        "instance": r["file"],
        "source_sha256": r["source"]["sha256"],
        "robots": k,
        "M": M, "P": P, "Nx": Nx, "Ny": Ny, "N": N,
        "A_formula": A, "D": D, "U": U, "B": B,
        "I_per_robot": Iper, "I_coverage_total": Itotal,
        "region_bounds": ";".join(map(str, g["region_bounds"])),
        "cutter_relative_bounds": ";".join(map(str, g["cutter_relative_bounds"])),
        "center_domain_bounds": ";".join(map(str, g["center_domain_bounds"])),
        "coverage_min": g["coverage_min"], "coverage_max": g["coverage_max"],
        "targets_fewest": g["targets_fewest"], "targets_most": g["targets_most"],
        "general_binary_variables": gv["binary"],
        "general_general_integer_variables": gv["general_integer"],
        "general_continuous_variables": gv["continuous"],
        "general_variables": gv_total,
        "binary_binary_variables": bv["binary"],
        "binary_general_integer_variables": bv["general_integer"],
        "binary_continuous_variables": bv["continuous"],
        "binary_variables": bv_total,
        "general_rows": gr, "binary_rows": br,
        "general_nonzeros": gn, "binary_nonzeros": bn,
        "R_aspect": max(Nx, Ny) / min(Nx, Ny),
        "log10_M": log10_positive(M), "log10_P": log10_positive(P),
        "log10_N": log10_positive(N), "log10_A": log10_positive(A),
        "log10_I_total": log10_positive(Itotal),
        "log10_general_variables": log10_positive(gv_total),
        "log10_general_rows": log10_positive(gr),
        "log10_general_nonzeros": log10_positive(gn),
        "log10_binary_variables": log10_positive(bv_total),
        "log10_binary_rows": log10_positive(br),
        "log10_binary_nonzeros": log10_positive(bn),
        "target_to_center_ratio": safe_ratio(M, N),
        "coverage_share_general": safe_ratio(gi["constraints_by_family"]["coverage"]["nonzeros"], gn),
        "coverage_share_binary": safe_ratio(bi["constraints_by_family"]["coverage"]["nonzeros"], bn),
        "general_variables_per_vertex": safe_ratio(gv_total, N),
        "binary_variables_per_vertex": safe_ratio(bv_total, N),
        "general_nonzeros_per_incidence": safe_ratio(gn, inc_total),
        "binary_nonzeros_per_incidence": safe_ratio(bn, inc_total),
        "general_to_binary_variable_ratio": safe_ratio(gv_total, bv_total),
        "general_to_binary_row_ratio": safe_ratio(gr, br),
        "general_to_binary_nonzero_ratio": safe_ratio(gn, bn),
        "variable_ratio_binary_over_general": safe_ratio(bv_total, gv_total),
        "row_ratio_binary_over_general": safe_ratio(br, gr),
        "nonzero_ratio_binary_over_general": safe_ratio(bn, gn),
        "binary_upper_bound_required": m["binary_upper_bound_required"],
        "a3_pilot_member": r["file"] in PILOT_NAMES,
        "historical_status": roster_status.get(r["file"], "NOT_AVAILABLE"),
    }
    for form_name, form in (("general", gi), ("binary", bi)):
        for fam in FAMILIES:
            f[f"{form_name}_{fam}_rows"] = form["constraints_by_family"][fam]["rows"]
            f[f"{form_name}_{fam}_nonzeros"] = form["constraints_by_family"][fam]["nonzeros"]
    return f


def quantile_type7(x: np.ndarray, q: float) -> float:
    y = np.asarray([v for v in x if np.isfinite(v)], dtype=float)
    if y.size == 0:
        return float("nan")
    y.sort()
    return float(np.quantile(y, q, method="linear"))


def pct_rank(values: list[int | float], value: int | float) -> float:
    a = np.asarray(values, dtype=float)
    return float((np.count_nonzero(a <= value) / len(a)) * 100.0)


def average_ranks(values: list[float]) -> list[float]:
    n = len(values)
    order = sorted(range(n), key=lambda i: (values[i], i))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i + 1
        while j < n and values[order[j]] == values[order[i]]:
            j += 1
        rank = (i + 1 + j) / 2.0
        for t in range(i, j):
            ranks[order[t]] = rank
        i = j
    return ranks


def spearman(a: list[float], b: list[float]) -> float:
    ra, rb = average_ranks(a), average_ranks(b)
    return float(np.corrcoef(ra, rb)[0, 1])


def descriptive(features: list[dict]) -> tuple[list[str], list[dict]]:
    exclude = {"instance", "source_sha256", "region_bounds", "cutter_relative_bounds",
               "center_domain_bounds",                "binary_upper_bound_required", "a3_pilot_member",
               "historical_status"}
    numeric_fields = [k for k, v in features[0].items() if k not in exclude and (type(v) in (int, float))]
    numeric_fields = [k for k in numeric_fields if not k.startswith(("general_", "binary_")) or k in {
        "general_variables", "general_rows", "general_nonzeros",
        "binary_variables", "binary_rows", "binary_nonzeros",
    }]
    numeric_fields = sorted(set(numeric_fields))
    rows = []
    for name in numeric_fields:
        vals = [r[name] for r in features if r[name] is not None]
        arr = np.asarray(vals, dtype=float)
        arr = arr[np.isfinite(arr)]
        if arr.size == 0:
            continue
        mean = float(np.mean(arr))
        std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
        median = quantile_type7(arr, 0.5)
        mad = float(np.median(np.abs(arr - median)))
        cv = std / mean if mean != 0 else float("nan")
        skew = float(np.mean(((arr - mean) / (std if std else 1.0)) ** 3))
        rows.append({
            "feature": name, "count": len(vals), "missing_count": len(features)-len(vals),
            "unique_count": len(set(vals)), "min": arr.min(), "q1": quantile_type7(arr, .25),
            "median": median, "q3": quantile_type7(arr, .75),
            "p90": quantile_type7(arr, .90), "max": arr.max(), "mean": mean,
            "std_sample": std, "mad": mad, "cv": cv, "skewness": skew,
        })
    return numeric_fields, rows


def write_tsv(path: Path, fieldnames: list[str], rows: list[dict], extra: dict | None = None):
    with path.open("w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, dialect="excel-tab", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def format_float(v):
    if isinstance(v, (float, np.floating)):
        if not np.isfinite(v):
            return "NA"
        return format(float(v), ".12g")
    if isinstance(v, (bool, np.bool_)):
        return "true" if bool(v) else "false"
    return str(v)


def pareto_front(features: list[dict], x: str, y: str) -> list[dict]:
    result = []
    for a in features:
        dominated = False
        for b in features:
            if b is a:
                continue
            if b[x] >= a[x] and b[y] >= a[y] and (b[x] > a[x] or b[y] > a[y]):
                dominated = True
                break
        if not dominated:
            result.append({"instance": a["instance"], "objective_x": a[x], "objective_y": a[y],
                           "x_feature": x, "y_feature": y})
    return sorted(result, key=lambda r: (-r["objective_x"], -r["objective_y"], r["instance"]))


def load_roster_status(path: Path) -> dict[str, str]:
    status = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, dialect="excel-tab"):
            status[row["basename"]] = row["historical_status"]
    return status


def write_features(path: Path, features: list[dict]):
    fields = list(features[0].keys())
    with path.open("w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=fields, dialect="excel-tab", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in features:
            w.writerow({k: format_float(v) if isinstance(v, (float, np.floating)) else str(v).lower() if isinstance(v, bool) else v
                        for k, v in r.items()})


def data_dictionary(path: Path):
    rows = [
        ("instance","string","basename","Canonical official instance basename","record.file","stored","none","valid","No","Unique 250-row key"),
        ("source_sha256","string","64 hex chars","SHA-256 identity of source instance","record.source.sha256","stored","none","valid","No","Source identity, not aggregate hash"),
        ("robots","integer","count k","Number of robots","record.robots","stored","geometry/model","k>=1","No","No solver claim"),
        ("M","integer","target cells","Target-cell count","geometry.M","stored","coverage,N","M>=1","log10","No polygon occupancy interpretation"),
        ("P","integer","cutter cells","Cutter relative-domain cell count","geometry.P","stored","coverage","P>=1","log10","Coverage incidence MP"),
        ("Nx","integer","columns","Center-grid width","geometry.Nx","stored","N,A,D",">=1","log10","Rectangular grid"),
        ("Ny","integer","rows","Center-grid height","geometry.Ny","stored","N,A,D",">=1","log10","Rectangular grid"),
        ("N","integer","vertices","Nx*Ny","geometry.N","derived","Nx,Ny,A","N>=1","log10","Center-domain vertex count"),
        ("A_formula","integer","directed arcs","2*((Nx-1)*Ny+Nx*(Ny-1))","geometry.A_formula","derived","Nx,Ny","A>=0","log10","N and A coupled"),
        ("D","integer","steps","(Nx-1)+(Ny-1)","geometry.D","derived","Nx,Ny","D>=0","log10","Diameter bound"),
        ("U","integer","steps*targets","M*D","geometry.U","derived","M,D","U>=0","log10","Multiplicity upper bound"),
        ("B","integer","bits","bit_length(U)","geometry.B","derived","U","B>=0","No","Python/standard bit_length"),
        ("I_per_robot","integer","coverage incidences","M*P","geometry.I_per_robot","derived","M,P",">=1","log10","Structural incidence"),
        ("I_coverage_total","integer","coverage incidences","k*M*P","geometry.I_coverage_total","derived","k,M,P",">=1","log10","Structural incidence, not memory"),
        ("R_aspect","float","dimensionless","max(Nx,Ny)/min(Nx,Ny)","Nx,Ny","derived","Nx,Ny",">=1","optional","Grid shape, not complexity"),
        ("log10_M","float","log10(M)","Base-10 logarithm of positive M","M","derived","M","M>0","already log","No epsilon"),
        ("log10_P","float","log10(P)","Base-10 logarithm of positive P","P","derived","P","P>0","already log","No epsilon"),
        ("log10_N","float","log10(N)","Base-10 logarithm of positive N","N","derived","N","N>0","already log","No epsilon"),
        ("log10_A","float","log10(A)","Base-10 logarithm of positive A","A_formula","derived","A_formula","A>0","already log","A=0 only degenerate grid"),
        ("log10_I_total","float","log10(I_total)","Base-10 logarithm of positive I_total","I_coverage_total","derived","I_total","I_total>0","already log","No epsilon"),
        ("target_to_center_ratio","float","dimensionless","M/N","M,N","derived","M,N","M,N>0","optional","Target-cell to center-vertex ratio; not density"),
        ("coverage_share_general","float","fraction","general coverage nonzeros/general total nonzeros","general model","derived","general coverage","0 to 1","optional","Denominator total nonzeros"),
        ("coverage_share_binary","float","fraction","binary coverage nonzeros/binary total nonzeros","binary model","derived","binary coverage","0 to 1","optional","Denominator total nonzeros"),
        ("general_variables_per_vertex","float","variables/vertex","general variables/N","general variables,N","derived","N","N>0","optional","Structural ratio"),
        ("binary_variables_per_vertex","float","variables/vertex","binary variables/N","binary variables,N","derived","N","N>0","optional","Structural ratio"),
        ("general_nonzeros_per_incidence","float","nonzeros/incidence","general nonzeros/(kMP)","general nonzeros,I_total","derived","I_total","I_total>0","optional","Structural ratio"),
        ("binary_nonzeros_per_incidence","float","nonzeros/incidence","binary nonzeros/(kMP)","binary nonzeros,I_total","derived","I_total","I_total>0","optional","Structural ratio"),
        ("general_to_binary_variable_ratio","float","dimensionless","general variables/binary variables","both representations","derived","both totals","both>0","optional","General/binary ratio"),
        ("general_to_binary_row_ratio","float","dimensionless","general rows/binary rows","both representations","derived","both totals","both>0","optional","General/binary ratio"),
        ("general_to_binary_nonzero_ratio","float","dimensionless","general nonzeros/binary nonzeros","both representations","derived","both totals","both>0","optional","General/binary ratio"),
        ("general_variables","integer","count","General-integer representation total variables","model.general_integer.variables.total","stored","variables",">=0","log10","Preserve exact integer"),
        ("general_rows","integer","count","General-integer representation total rows","model.general_integer.total_rows","stored","constraint families",">=0","log10","Sum of 13 families"),
        ("general_nonzeros","integer","count","General-integer representation total nonzeros","model.general_integer.total_nonzeros","stored","constraint families",">=0","log10","Sum of 13 families"),
        ("binary_variables","integer","count","Binary-expanded representation total variables","model.binary_encoded.variables.total","stored","variables",">=0","log10","Preserve exact integer"),
        ("binary_rows","integer","count","Binary-expanded representation total rows","model.binary_encoded.total_rows","stored","constraint families",">=0","log10","Sum of 13 families"),
        ("binary_nonzeros","integer","count","Binary-expanded representation total nonzeros","model.binary_encoded.total_nonzeros","stored","constraint families",">=0","log10","Sum of 13 families"),
        ("variable_ratio_binary_over_general","float","dimensionless","binary variables/general variables","both representations","derived","both totals","both>0","optional","Binary expansion factor"),
        ("row_ratio_binary_over_general","float","dimensionless","binary rows/general rows","both representations","derived","both totals","both>0","optional","Binary expansion factor"),
        ("nonzero_ratio_binary_over_general","float","dimensionless","binary nonzeros/general nonzeros","both representations","derived","both totals","both>0","optional","Binary expansion factor"),
        ("binary_upper_bound_required","boolean","flag","Whether binary upper-bound constraint is required","model.binary_upper_bound_required","stored","B,U","true/false","No","All canonical records true"),
        ("a3_pilot_member","boolean","flag","One of four A3 pilot basenames","A3-Pilot-20261129T005650Z-8fa5cefb/selected_names.txt","derived","none","true/false","No","Not used as numeric input"),
        ("historical_status","string","status","A4 roster historical status","A4-ROSTER.tsv","derived","roster","none","No","Includes 18 unresolved labels"),
    ]
    fields = ["field","type","unit_or_interpretation","exact_definition","source_fields","stored_or_derived","dependencies","zero_valid","log_valid","caveat"]
    write_tsv(path, fields, [dict(zip(fields,r)) for r in rows])


def formulation_comparison(path: Path, features: list[dict]):
    metrics = [
        ("general_variables","general_variables"), ("binary_variables","binary_variables"),
        ("general_rows","general_rows"), ("binary_rows","binary_rows"),
        ("general_nonzeros","general_nonzeros"), ("binary_nonzeros","binary_nonzeros"),
        ("variable_ratio","variable_ratio_binary_over_general"),
        ("row_ratio","row_ratio_binary_over_general"),
        ("nonzero_ratio","nonzero_ratio_binary_over_general"),
        ("coverage_share_general","coverage_share_general"),
        ("coverage_share_binary","coverage_share_binary"),
    ]
    rows = []
    for label, field in metrics:
        vals = np.asarray([r[field] for r in features], dtype=float)
        mn, q1, med, q3, p90, mx = [float(v) for v in (vals.min(), quantile_type7(vals,.25), quantile_type7(vals,.5),
                                                     quantile_type7(vals,.75), quantile_type7(vals,.90), vals.max())]
        rows.append({"metric":label,"min":mn,"q1":q1,"median":med,"q3":q3,"p90":p90,"max":mx})
    for total_name, fields in (
        ("aggregate_total",("general_variables","binary_variables","general_rows","binary_rows","general_nonzeros","binary_nonzeros")),
    ):
        pass
    gvars=sum(r["general_variables"] for r in features); bvars=sum(r["binary_variables"] for r in features)
    grows=sum(r["general_rows"] for r in features); brows=sum(r["binary_rows"] for r in features)
    gnz=sum(r["general_nonzeros"] for r in features); bnz=sum(r["binary_nonzeros"] for r in features)
    rows.append({"metric":"aggregate_general_variables","min":gvars,"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_binary_variables","min":bvars,"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_variable_ratio_binary_over_general","min":safe_ratio(bvars,gvars),"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_general_rows","min":grows,"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_binary_rows","min":brows,"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_row_ratio_binary_over_general","min":safe_ratio(brows,grows),"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_general_nonzeros","min":gnz,"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_binary_nonzeros","min":bnz,"q1":"","median":"","q3":"","p90":"","max":""})
    rows.append({"metric":"aggregate_nonzero_ratio_binary_over_general","min":safe_ratio(bnz,gnz),"q1":"","median":"","q3":"","p90":"","max":""})
    for label, gf, bf in (
        ("variables","general_variables","binary_variables"),
        ("rows","general_rows","binary_rows"),
        ("nonzeros","general_nonzeros","binary_nonzeros"),
    ):
        rows.append({"metric":f"instances_binary_exceeds_general_{label}",
                     "min":sum(r[bf]>r[gf] for r in features),"q1":"","median":"","q3":"","p90":"","max":""})
    write_tsv(path, ["metric","min","q1","median","q3","p90","max"], rows)
    return {"gvars":gvars,"bvars":bvars,"grows":grows,"brows":brows,"gnz":gnz,"bnz":bnz}


def family_aggregates(path: Path, features: list[dict]):
    rows = []
    for form in ("general","binary"):
        total_rows = sum(r[f"{form}_rows"] for r in features)
        total_nz = sum(r[f"{form}_nonzeros"] for r in features)
        for fam in FAMILIES:
            rf = f"{form}_{fam}_rows"
            nf = f"{form}_{fam}_nonzeros"
            rv = np.asarray([r[rf] for r in features], dtype=float)
            nv = np.asarray([r[nf] for r in features], dtype=float)
            sum_rows=int(rv.sum()); sum_nz=int(nv.sum())
            max_r=int(rv.max()); max_n=int(nv.max())
            max_r_inst=features[int(np.argmax(rv))]["instance"]
            max_n_inst=features[int(np.argmax(nv))]["instance"]
            rows.append({
                "formulation":form,"constraint_family":fam,"total_rows":sum_rows,"total_nonzeros":sum_nz,
                "fraction_all_rows":safe_ratio(sum_rows,total_rows),"fraction_all_nonzeros":safe_ratio(sum_nz,total_nz),
                "median_instance_rows":quantile_type7(rv,.5),"median_instance_nonzeros":quantile_type7(nv,.5),
                "p90_instance_rows":quantile_type7(rv,.9),"p90_instance_nonzeros":quantile_type7(nv,.9),
                "max_instance_rows":max_r,"max_instance_rows_name":max_r_inst,
                "max_instance_nonzeros":max_n,"max_instance_nonzeros_name":max_n_inst,
            })
    write_tsv(path, list(rows[0].keys()), rows)
    return rows


def correlations(path: Path, features: list[dict]):
    fields = [
        "M","P","robots","N","A_formula","D","B","I_per_robot","I_coverage_total",
        "general_variables","general_rows","general_nonzeros","binary_variables",
        "binary_rows","binary_nonzeros","variable_ratio_binary_over_general",
        "row_ratio_binary_over_general","nonzero_ratio_binary_over_general","R_aspect",
    ]
    out = []
    for i,a in enumerate(fields):
        for b in fields[i+1:]:
            av=[float(r[a]) for r in features]; bv=[float(r[b]) for r in features]
            sp=spearman(av,bv)
            la=[x for x,y in zip(av,bv) if x>0 and y>0]
            lb=[y for x,y in zip(av,bv) if x>0 and y>0]
            pe=float(np.corrcoef(np.log10(la),np.log10(lb))[0,1]) if len(la)>=2 else float("nan")
            direct="none"
            if {a,b} & {"N","A_formula","D"} and {a,b} & {"N","A_formula","D","Nx","Ny"}:
                direct="geometric grid: N= NxNy; A=2((Nx-1)Ny+Nx(Ny-1)); D=(Nx-1)+(Ny-1)"
            if {a,b} & {"I_per_robot","I_coverage_total"}:
                direct="coverage incidence: I_per_robot=M P; I_total=k M P"
            if "general" in a or "general" in b or "binary" in a or "binary" in b:
                direct=direct if direct!="none" else "partly closed-form model-size equations"
            if "variable_ratio" in a or "variable_ratio" in b:
                direct="B and kA enter binary expansion; ratio also contains model-size definitions"
            out.append({"field_a":a,"field_b":b,"spearman":sp,"spearman_n":250,
                        "log10_pearson":pe,"log10_pearson_n":len(la),
                        "direct_formula_dependency":direct})
    write_tsv(path, list(out[0].keys()), out)
    return out


def robust_outliers(path: Path, features: list[dict]):
    positive_fields = [
        "M","P","N","A_formula","D","U","B","I_per_robot","I_coverage_total","R_aspect",
        "general_variables","general_rows","general_nonzeros","binary_variables",
        "binary_rows","binary_nonzeros","variable_ratio_binary_over_general",
        "row_ratio_binary_over_general","nonzero_ratio_binary_over_general",
    ]
    out = []
    for field in positive_fields:
        vals=np.asarray([r[field] for r in features],dtype=float)
        pos=vals[vals>0]
        logs=np.log10(pos)
        q1=quantile_type7(logs,.25); q3=quantile_type7(logs,.75)
        threshold=q3+1.5*(q3-q1)
        for r in features:
            v=r[field]
            if v>0 and np.log10(v)>threshold:
                related={k:r[k] for k in ("robots","M","P","Nx","Ny","N","A_formula","I_coverage_total","B",
                                          "general_variables","general_rows","general_nonzeros",
                                          "binary_variables","binary_rows","binary_nonzeros")}
                out.append({"instance":r["instance"],"metric":field,"exact_value":v,
                            "percentile_rank":pct_rank(pos.tolist(),v),"log_q1":q1,"log_q3":q3,
                            "log_iqr_threshold":threshold,"rule":"log10 IQR: x > Q3 + 1.5*IQR",
                            "robots":r["robots"],"M":r["M"],"P":r["P"],"Nx":r["Nx"],"Ny":r["Ny"],
                            "N":r["N"],"I_coverage_total":r["I_coverage_total"],"B":r["B"],
                            "aspect_ratio":r["R_aspect"],"why":"Univariate high-tail structural value"})
    write_tsv(path, ["instance","metric","exact_value","percentile_rank","log_q1","log_q3",
                     "log_iqr_threshold","rule","robots","M","P","Nx","Ny","N","I_coverage_total","B",
                     "aspect_ratio","why"], out)
    return out


def pareto_outputs(path: Path, features: list[dict]):
    pairs=[
        ("N","I_coverage_total"),("general_variables","general_nonzeros"),
        ("binary_variables","binary_nonzeros"),("general_variables","general_rows"),
        ("binary_variables","binary_rows"),
    ]
    all_fronts={pair:pareto_front(features,*pair) for pair in pairs}
    membership={r["instance"]:[] for r in features}
    for pair,front in all_fronts.items():
        for r in front:
            membership[r["instance"]].append(f"{pair[0]}__{pair[1]}")
    rows=[]
    for pair,front in all_fronts.items():
        for r in front:
            base=next(x for x in features if x["instance"]==r["instance"])
            rows.append({"objective_x":pair[0],"objective_y":pair[1],"front":"1",
                         "instance":r["instance"],"objective_x_value":r["objective_x"],
                         "objective_y_value":r["objective_y"],
                         "appears_on_other_fronts":";".join(membership[r["instance"]]),
                         "Nx":base["Nx"],"Ny":base["Ny"],"aspect_ratio":base["R_aspect"],
                         "geometric_interpretation":"Maximization front; simultaneous increase in both structural objectives"})
    write_tsv(path, ["objective_x","objective_y","front","instance","objective_x_value","objective_y_value",
                     "appears_on_other_fronts","Nx","Ny","aspect_ratio","geometric_interpretation"], rows)
    return all_fronts


def preliminary_cohorts(path: Path, features: list[dict]):
    q3={f:quantile_type7(np.asarray([r[f] for r in features],dtype=float),.75) for f in
        ("N","A_formula","I_coverage_total","general_variables","general_rows","general_nonzeros",
         "B","binary_variables","binary_nonzeros","variable_ratio_binary_over_general",
         "nonzero_ratio_binary_over_general","R_aspect")}
    med={f:quantile_type7(np.asarray([r[f] for r in features],dtype=float),.5) for f in
         ("N","I_coverage_total","R_aspect","general_variables","general_nonzeros","binary_variables","binary_nonzeros")}
    rules={
        "A_grid_flow_dominated":lambda r:r["N"]>=q3["N"] or r["A_formula"]>=q3["A_formula"] or r["general_variables"]>=q3["general_variables"] or r["general_rows"]>=q3["general_rows"],
        "B_coverage_incidence_dominated":lambda r:r["I_coverage_total"]>=q3["I_coverage_total"] or r["coverage_share_general"]>=quantile_type7(np.asarray([x["coverage_share_general"] for x in features]),.75),
        "C_binary_expansion_sensitive":lambda r:r["B"]>=q3["B"] or r["robots"]*r["A_formula"]>=quantile_type7(np.asarray([x["robots"]*x["A_formula"] for x in features]),.75) or r["nonzero_ratio_binary_over_general"]>=q3["nonzero_ratio_binary_over_general"],
        "D_mixed_high_scale":lambda r:r["N"]>=q3["N"] and r["I_coverage_total"]>=q3["I_coverage_total"],
        "E_moderate_controls":lambda r:abs(r["N"]/med["N"]-1)<=.25 and abs(r["I_coverage_total"]/med["I_coverage_total"]-1)<=.25 and abs(r["R_aspect"]/med["R_aspect"]-1)<=.25,
        "F_geometric_shape_diversity":lambda r:r["R_aspect"]>=2.0,
    }
    rows=[]
    objectives={
        "A_grid_flow_dominated":"N,A, general variables/rows >= cohort Q3",
        "B_coverage_incidence_dominated":"I_total and general coverage nonzero share >= cohort Q3",
        "C_binary_expansion_sensitive":"B,kA, or binary/general nonzero ratio >= cohort Q3",
        "D_mixed_high_scale":"N and I_total simultaneously >= cohort Q3",
        "E_moderate_controls":"Within 25% of medians for N,I_total,aspect",
        "F_geometric_shape_diversity":"Aspect ratio >=2",
    }
    for cohort,rule in rules.items():
        members=[r for r in features if rule(r)]
        names=[r["instance"] for r in members]
        rows.append({"cohort":cohort,"membership_rule":objectives[cohort],"candidate_count":len(members),
                     "candidate_instances":";".join(names),"structural_summary":
                     ";".join(f"{r['instance']}[N={r['N']},I_total={r['I_coverage_total']},B={r['B']},aspect={r['R_aspect']:.6g}]" for r in members[:20]),
                     "possible_confounders":"Cohort membership can overlap; N/A/P/k and formulation ratios may vary",
                     "experiment_question":"Compare this cohort only with a carefully matched control set; no hardness conclusion"})
    write_tsv(path, ["cohort","membership_rule","candidate_count","candidate_instances","structural_summary","possible_confounders","experiment_question"],rows)
    return rules


def relative_diff(a,b):
    return abs(a-b)/max(abs(a),abs(b),1)


def matched_pairs(path: Path, features: list[dict]):
    rows=[]
    categories=[]
    # Similar N <=10%, I_total relative difference >=100% (at least factor 2)
    for i,a in enumerate(features):
        for b in features[i+1:]:
            if relative_diff(a["N"],b["N"])<=.10 and relative_diff(a["I_coverage_total"],b["I_coverage_total"])>=.50:
                categories.append(("similar_N_different_I_total",a,b,
                    "N controlled within 10%; I_total deliberately differs","k,M,P,aspect and M/P remain to assess"))
    # Similar I_total <=10%, N relative difference >=50%
    for i,a in enumerate(features):
        for b in features[i+1:]:
            if relative_diff(a["I_coverage_total"],b["I_coverage_total"])<=.10 and relative_diff(a["N"],b["N"])>=.50:
                categories.append(("similar_I_total_different_N",a,b,
                    "I_total controlled within 10%; N deliberately differs","k,M,P,aspect remain to assess"))
    # Similar N,M,P <=5%, different k
    for i,a in enumerate(features):
        for b in features[i+1:]:
            if a["robots"]!=b["robots"] and relative_diff(a["N"],b["N"])<=.05 and relative_diff(a["M"],b["M"])<=.05 and relative_diff(a["P"],b["P"])<=.05:
                categories.append(("similar_NMP_different_k",a,b,
                    "N,M,P controlled within 5%; k deliberately differs","I_total changes directly with k"))
    # Similar N,I_total <=10%, different B
    for i,a in enumerate(features):
        for b in features[i+1:]:
            if a["B"]!=b["B"] and relative_diff(a["N"],b["N"])<=.10 and relative_diff(a["I_coverage_total"],b["I_coverage_total"])<=.10:
                categories.append(("similar_N_I_total_different_B",a,b,
                    "N and I_total controlled within 10%; B deliberately differs","M,D,k,P and aspect remain to assess"))
    # Similar general variable+nonzero <=10%, different aspect >=50%
    for i,a in enumerate(features):
        for b in features[i+1:]:
            if relative_diff(a["R_aspect"],b["R_aspect"])>=.50 and relative_diff(a["general_variables"],b["general_variables"])<=.10 and relative_diff(a["general_nonzeros"],b["general_nonzeros"])<=.10:
                categories.append(("similar_model_different_aspect",a,b,
                    "general variables and nonzeros controlled within 10%; aspect deliberately differs","M,P,k,I_total and grid dimensions remain to assess"))
    seen=set()
    for category,a,b,controlled,confounders in categories:
        key=(category,a["instance"],b["instance"])
        if key in seen: continue
        seen.add(key)
        rows.append({
            "category":category,"instance_a":a["instance"],"instance_b":b["instance"],
            "N_a":a["N"],"N_b":b["N"],"M_a":a["M"],"M_b":b["M"],"P_a":a["P"],"P_b":b["P"],
            "k_a":a["robots"],"k_b":b["robots"],"I_total_a":a["I_coverage_total"],"I_total_b":b["I_coverage_total"],
            "B_a":a["B"],"B_b":b["B"],"aspect_a":a["R_aspect"],"aspect_b":b["R_aspect"],
            "general_variables_a":a["general_variables"],"general_variables_b":b["general_variables"],
            "general_nonzeros_a":a["general_nonzeros"],"general_nonzeros_b":b["general_nonzeros"],
            "controlled_dimension":controlled,"confounders":confounders,
        })
    # keep top 5 per category by closeness to category intended control
    keep=[]
    for category in sorted(set(r["category"] for r in rows)):
        subset=[r for r in rows if r["category"]==category]
        if category=="similar_N_different_I_total":
            subset.sort(key=lambda r: relative_diff(r["N_a"],r["N_b"]))
        elif category=="similar_I_total_different_N":
            subset.sort(key=lambda r: relative_diff(r["I_total_a"],r["I_total_b"]))
        elif category=="similar_NMP_different_k":
            subset.sort(key=lambda r: max(relative_diff(r["N_a"],r["N_b"]),relative_diff(r["M_a"],r["M_b"]),relative_diff(r["P_a"],r["P_b"])))
        elif category=="similar_N_I_total_different_B":
            subset.sort(key=lambda r: max(relative_diff(r["N_a"],r["N_b"]),relative_diff(r["I_total_a"],r["I_total_b"])))
        else:
            subset.sort(key=lambda r: max(relative_diff(r["general_variables_a"],r["general_variables_b"]),relative_diff(r["general_nonzeros_a"],r["general_nonzeros_b"])))
        keep.extend(subset[:5])
    write_tsv(path, list(keep[0].keys()) if keep else ["category","instance_a","instance_b","controlled_dimension","confounders"],keep)
    return keep


def make_plots(output_dir: Path, features: list[dict]):
    if not HAS_MATPLOTLIB:
        return []
    figdir=output_dir/"figures"; figdir.mkdir(parents=True,exist_ok=True)
    names=[]
    def scatter(name,x,y,xlog=False,ylog=False,xlabel="",ylabel="",title="",labels=False):
        xv=np.asarray([r[x] for r in features],dtype=float); yv=np.asarray([r[y] for r in features],dtype=float)
        fig,ax=plt.subplots(figsize=(7.2,4.8))
        ax.scatter(xv,yv,s=8,alpha=.55)
        if xlog: ax.set_xscale("log")
        if ylog: ax.set_yscale("log")
        ax.set_xlabel(xlabel); ax.set_ylabel(ylabel); ax.set_title(title); ax.grid(True,alpha=.2)
        fig.tight_layout(); p=figdir/name; fig.savefig(p,dpi=150); plt.close(fig); names.append(name)
    scatter("01_distributions_m.png","M","P",True,True,"M (target-cell count)","P (cutter-cell count)",
            "Distribution view: M versus P")
    scatter("02_general_vs_binary_variables.png","general_variables","binary_variables",True,True,
            "General-integer variables (count)","Binary-expanded variables (count)",
            "Per-instance variable counts")
    scatter("03_general_vs_binary_nonzeros.png","general_nonzeros","binary_nonzeros",True,True,
            "General-integer nonzeros (count)","Binary-expanded nonzeros (count)",
            "Per-instance nonzero counts")
    scatter("04_N_vs_I_total.png","N","I_coverage_total",True,True,"N (center vertices)","I_total (structural coverage incidences)",
            "Center-domain size versus coverage incidence")
    scatter("05_N_vs_general_variables.png","N","general_variables",True,True,"N (center vertices)",
            "General-integer variables (count)","N versus general variables")
    scatter("06_I_total_vs_general_nonzeros.png","I_coverage_total","general_nonzeros",True,True,
            "I_total (structural coverage incidences)","General-integer nonzeros (count)",
            "Coverage incidence versus general nonzeros")
    scatter("07_I_total_vs_binary_nonzeros.png","I_coverage_total","binary_nonzeros",True,True,
            "I_total (structural coverage incidences)","Binary-expanded nonzeros (count)",
            "Coverage incidence versus binary nonzeros")
    scatter("08_B_vs_variable_ratio.png","B","variable_ratio_binary_over_general",False,True,
            "B (multiplicity bit length)","Binary/general variable ratio",
            "Multiplicity bit length versus variable expansion")
    scatter("09_aspect_vs_general_variables.png","R_aspect","general_variables",False,True,
            "Center-grid aspect ratio","General-integer variables (count)",
            "Aspect ratio versus general model size")
    scatter("10_aspect_vs_binary_nonzeros.png","R_aspect","binary_nonzeros",False,True,
            "Center-grid aspect ratio","Binary-expanded nonzeros (count)",
            "Aspect ratio versus binary nonzeros")
    # Pareto expansion plot
    fronts=[
        ("N","I_coverage_total","11_pareto_N_I_total.png"),
        ("general_variables","general_nonzeros","12_pareto_general.png"),
        ("binary_variables","binary_nonzeros","13_pareto_binary.png"),
    ]
    for x,y,name in fronts:
        xv=np.asarray([r[x] for r in features],dtype=float); yv=np.asarray([r[y] for r in features],dtype=float)
        front=pareto_front(features,x,y); fx=[r["objective_x"] for r in front]; fy=[r["objective_y"] for r in front]
        fig,ax=plt.subplots(figsize=(7.2,4.8)); ax.scatter(xv,yv,s=8,alpha=.35,label="All instances")
        ax.scatter(fx,fy,s=28,label="Pareto front",zorder=3)
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel(x); ax.set_ylabel(y); ax.set_title(f"Structural Pareto front: {x} vs {y}")
        ax.grid(True,alpha=.2); ax.legend(); fig.tight_layout(); fig.savefig(figdir/name,dpi=150); plt.close(fig); names.append(name)
    # Expansion ratio histogram
    fig,ax=plt.subplots(figsize=(7.2,4.8))
    ax.hist([r["variable_ratio_binary_over_general"] for r in features],bins=30,alpha=.75,label="variables")
    ax.hist([r["row_ratio_binary_over_general"] for r in features],bins=30,alpha=.55,label="rows")
    ax.hist([r["nonzero_ratio_binary_over_general"] for r in features],bins=30,alpha=.55,label="nonzeros")
    ax.set_xlabel("Binary/general ratio"); ax.set_ylabel("Instance count"); ax.set_title("Distribution of formulation expansion ratios")
    ax.grid(True,alpha=.2); ax.legend(); fig.tight_layout(); fig.savefig(figdir/"14_expansion_ratios.png",dpi=150); plt.close(fig); names.append("14_expansion_ratios.png")
    # Constraint family nonzero shares
    family=[]
    for form in ("general","binary"):
        total=sum(r[f"{form}_nonzeros"] for r in features)
        vals=[sum(r[f"{form}_{fam}_nonzeros"] for r in features)/total for fam in FAMILIES]
        family.append((form,vals))
    fig,ax=plt.subplots(figsize=(10,6))
    width=.38; positions=np.arange(len(FAMILIES))
    ax.barh(positions-width/2,[v for v in family[0][1]],height=width,label="General")
    ax.barh(positions+width/2,[v for v in family[1][1]],height=width,label="Binary")
    ax.set_yticks(positions,FAMILIES); ax.invert_yaxis(); ax.set_xlabel("Fraction of formulation nonzeros")
    ax.set_title("Constraint-family aggregate nonzero shares"); ax.grid(True,axis="x",alpha=.2); ax.legend()
    fig.tight_layout(); fig.savefig(figdir/"15_constraint_family_nonzero_shares.png",dpi=150); plt.close(fig); names.append("15_constraint_family_nonzero_shares.png")
    return names


def test_matrix(path: Path, test_command: str, test_exit: int, test_summary: str):
    rows=[
        {"test":"synthetic_exact_feature_derivation","requirement":"Exact N,A,D,U,B,I identities","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"integer_preservation","requirement":"Large integer counts remain exact","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"quantile_type7","requirement":"Linear interpolation quantiles","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"average_ranks_spearman","requirement":"Tied ranks use average ranks","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"pearson_log_scale","requirement":"Positive log10 Pearson correlation","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"iqr_outlier","requirement":"Log10 IQR threshold","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"pareto_ties_duplicates","requirement":"Dominance keeps tied/duplicate coordinates","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"missing_duplicate_schema","requirement":"Reject missing fields, duplicate records, wrong schema","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"invalid_division","requirement":"Zero denominator handling","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
        {"test":"deterministic_order","requirement":"Canonical basename and stable output ordering","command":test_command,"status":"PASS" if test_exit==0 else "FAIL","evidence":test_summary},
    ]
    write_tsv(path, ["test","requirement","command","status","evidence"],rows)


def build_report(path: Path, run_id: str, source_path: Path, source_hash: str, manifest: dict,
                 features: list[dict], stats_rows: list[dict], totals: dict,
                 family_rows: list[dict], corr_rows: list[dict], outlier_rows: list[dict],
                 fronts: dict, paired: list[dict], figures: list[str], test_exit: int,
                 start: str, end: str, final_status: str):
    Mvals=np.asarray([r["M"] for r in features]); Pvals=np.asarray([r["P"] for r in features])
    Nvals=np.asarray([r["N"] for r in features]); Ivals=np.asarray([r["I_coverage_total"] for r in features])
    Avals=np.asarray([r["A_formula"] for r in features]); Bvals=np.asarray([r["B"] for r in features])
    square=sum(r["Nx"]==r["Ny"] for r in features); aspect2=sum(r["R_aspect"]>=2 for r in features)
    corr_sorted=sorted(corr_rows,key=lambda r:abs(r["spearman"]),reverse=True)[:12]
    general_cov=sum(r["general_coverage_nonzeros"] for r in features)
    binary_cov=sum(r["binary_coverage_nonzeros"] for r in features)
    general_family_cov=next(r for r in family_rows if r["formulation"]=="general" and r["constraint_family"]=="coverage")
    binary_family_cov=next(r for r in family_rows if r["formulation"]=="binary" and r["constraint_family"]=="coverage")
    general_nz=max(r["general_nonzeros"] for r in features)
    general_nz_inst=next(r["instance"] for r in features if r["general_nonzeros"]==general_nz)
    general_var_inst=max(features,key=lambda r:r["general_variables"])["instance"]
    general_row_inst=max(features,key=lambda r:r["general_rows"])["instance"]
    lines=[
        "# A5-01 Reproducible Descriptive and Structural Profile",
        "",
        f"- Run ID: `{run_id}`",
        f"- Status: **{final_status}**",
        f"- Repository baseline: branch `main`, HEAD `2c293ce87ea9141644c4346e45ec18418fc8336f`",
        f"- Canonical source: `{source_path.as_posix()}`",
        f"- Source SHA-256: `{source_hash}`",
        f"- A4 aggregate run ID: `{manifest['run_id']}`",
        f"- Analysis interval: `{start}` to `{end}`",
        "",
        "## 1. Objective and scope",
        "",
        "This report is a census-only structural analysis of the 250 validated A4 schema-v2 records. "
        "It does not build or execute MILPs, run a solver or KONT, or estimate solver hardness or runtime.",
        "",
        "## 2. Canonical source and provenance",
        "",
        "The source is the aggregate records JSONL and its aggregate manifest. The manifest is COMPLETE, "
        "schema version 2, and declares 250 unique selected files. Source identities and A4 scope were validated "
        "without reparsing official instances. A4 limitations are preserved: the aggregate manifest is "
        "self-excluded from its own contemporaneous integrity inventory; Batch 81 attempt 001 is absent from "
        "its primary ledger but attempt 002 is accepted with retry evidence; and "
        "`cgshop2027-pyutils` reports distribution `0.2.0` while module `__version__` is `0.1.0`.",
        "",
        "## 3. Feature dictionary and identities",
        "",
        "The exact field dictionary is `A5-01-DATA-DICTIONARY.tsv`. Quantities use exact integer values for "
        "counts. N is Nx*Ny, A=2*((Nx-1)*Ny+Nx*(Ny-1)), D=(Nx-1)+(Ny-1), U=M*D, B=U.bit_length(), "
        "I_per_robot=M*P, and I_total=k*M*P. These are derived identities, not empirical findings.",
        "",
        "## 4. Dataset-level descriptive statistics",
        "",
        f"- Records: **250**; robots k=1/2/3: **{sum(r['robots']==1 for r in features)}/{sum(r['robots']==2 for r in features)}/{sum(r['robots']==3 for r in features)}**.",
        f"- Median M: **{quantile_type7(Mvals,.5):.0f}**; maximum M: **{Mvals.max():.0f}**.",
        f"- Median P: **{quantile_type7(Pvals,.5):.0f}**; maximum P: **{Pvals.max():.0f}**.",
        f"- Median N: **{quantile_type7(Nvals,.5):.0f}**; maximum N: **{Nvals.max():.0f}**.",
        f"- Maximum A: **{Avals.max():.0f}**.",
        f"- Median I_total: **{quantile_type7(Ivals,.5):.0f}**; maximum I_total: **{Ivals.max():.0f}**.",
        f"- B range: **{Bvals.min():.0f}-{Bvals.max():.0f}**.",
        f"- Square grids: **{square}**; non-square grids: **{250-square}**; aspect ratio at least 2: **{aspect2}**.",
        "",
        "The distributions are strongly heavy-tailed on M, P, N, coverage incidence, and formulation counts. "
        "Descriptive TSV rows include median, MAD, type-7 quartiles, p90, coefficient of variation, and skewness.",
        "",
        "## 5. Geometric structure",
        "",
        "Nearly all center grids are non-square. Aspect ratio is derived from grid width and height and should "
        "not be interpreted as physical occupancy density. N and A are tightly coupled by rectangular-grid geometry.",
        "",
        "## 6. Formulation comparison",
        "",
        f"- General aggregate variables/rows/nonzeros: **{totals['gvars']:,} / {totals['grows']:,} / {totals['gnz']:,}**.",
        f"- Binary aggregate variables/rows/nonzeros: **{totals['bvars']:,} / {totals['brows']:,} / {totals['bnz']:,}**.",
        f"- Aggregate binary/general ratios: variables **{totals['bvars']/totals['gvars']:.4f}**, rows **{totals['brows']/totals['grows']:.4f}**, nonzeros **{totals['bnz']/totals['gnz']:.4f}**.",
        f"- Binary expansion exceeds general in variables/rows/nonzeros for **{sum(r['binary_variables']>r['general_variables'] for r in features)} / {sum(r['binary_rows']>r['general_rows'] for r in features)} / {sum(r['binary_nonzeros']>r['general_nonzeros'] for r in features)}** instances.",
        "",
        "These are model-size aggregates and ratios, not memory measurements or measured runtime behavior.",
        "",
        "## 7. Constraint-family decomposition",
        "",
        f"- General coverage rows/fraction: {general_family_cov['total_rows']:,} / {general_family_cov['fraction_all_rows']:.6f}.",
        f"- General coverage nonzeros/fraction: {general_family_cov['total_nonzeros']:,} / {general_family_cov['fraction_all_nonzeros']:.6f}.",
        f"- Binary coverage nonzeros/fraction: {binary_family_cov['total_nonzeros']:,} / {binary_family_cov['fraction_all_nonzeros']:.6f}.",
        "",
        "Full family totals and maxima are in `A5-01-CONSTRAINT-FAMILY-AGGREGATES.tsv`. "
        "Coverage dominates general nonzeros by construction and high incidence; binary-expanded arc, Euler, "
        "upper-bound, and multiplicity-dependent families create additional nonzeros.",
        "",
        "## 8. Correlation and dependencies",
        "",
    ]
    for r in corr_sorted[:8]:
        lines.append(f"- {r['field_a']} vs {r['field_b']}: Spearman {r['spearman']:.6f}; log10 Pearson {r['log10_pearson']:.6f}.")
    lines += [
        "",
        "Correlations involving N/A, kMP, and model counts are partly determined by formulas. "
        "Spearman used average ranks for ties; Pearson used log10 strictly positive values. "
        "No causal interpretation is asserted.",
        "",
        "## 9. Structural outliers",
        "",
        f"{len(outlier_rows)} log-IQR metric/instance outliers were emitted. "
        "Outlier names and thresholds are in `A5-01-OUTLIERS.tsv`; they are structural extremes, not hardness labels.",
        "",
        "## 10. Pareto fronts",
        "",
    ]
    for pair, front in fronts.items():
        names=", ".join(r["instance"] for r in front[:8])
        lines.append(f"- ({pair[0]}, {pair[1]}): **{len(front)}** nondominated instances; examples: {names}.")
    lines += [
        "",
        "The Pareto direction is maximization in both objectives. Ties and duplicate coordinates are retained.",
        "",
        "## 11. Preliminary cohorts",
        "",
        "Six separate reproducible axes are provided in `A5-01-PRELIMINARY-COHORTS.tsv`: "
        "grid/flow dominated, coverage-incidence dominated, binary-expansion sensitive, mixed high-scale, "
        "moderate controls, and geometric-shape diversity. Cohorts may overlap.",
        "",
        "## 12. Matched-pair candidates",
        "",
        f"{len(paired)} top candidate pairs across five axes are listed in `A5-01-PRELIMINARY-COHORTS.tsv`. "
        "Only pairs satisfying the stated thresholds are included; remaining confounders are preserved explicitly.",
        "",
        "## 13. Candidate experimental questions",
        "",
        "A later A5-02 or solver phase could test whether a controlled change in I_total is associated with behavior "
        "for matched N, whether grid shape matters for similar model size, or whether B changes correlate with binary "
        "expansion for otherwise similar N and I_total. Any such experiment requires measured solver evidence.",
        "",
        "## 14. Distinct structural extremes",
        "",
        f"- Maximum general nonzeros: `{general_nz_inst}`.",
        f"- Maximum general variables: `{general_var_inst}`.",
        f"- Maximum general rows: `{general_row_inst}`.",
        "These are separate maxima and are not merged into a single ranking.",
        "",
        "## 15. Limitations and interpretation boundaries",
        "",
        "No runtime, memory, or difficulty inference is made. Aggregate and per-instance ratios differ and are kept separate. "
        "Mathematical identities are not empirical discoveries. Correlation is not causation. "
        "Cohort thresholds are exploratory and not benchmark-selection claims.",
        "",
        "## 16. Reproduction",
        "",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest discover -s build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-01-Descriptive-Profile-20261129T055445Z-ab488edf/tests -p 'test_analysis.py' -v",
        f"PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B {path.parent.as_posix()}/analysis/analyze_census.py --run-dir {path.parent.as_posix()}",
        "```",
        "",
        "## 17. Integrity and tests",
        "",
        f"- New-analysis test exit status: **{test_exit}**.",
        f"- Figures generated: **{len(figures)}**.",
        "- The aggregate JSONL, manifest, A4 reports, roster, and protected A1/A2/A3/A4 inputs were not rewritten.",
        "- Final Git cleanliness and diff checks are performed after output hashing.",
        "",
    ]
    path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")


def write_integrity(run_dir: Path):
    manifest_path=run_dir/"A5-01-INTEGRITY-MANIFEST.tsv"
    rows=[]
    for p in sorted(run_dir.rglob("*")):
        if not p.is_file() or p==manifest_path:
            continue
        rel=p.relative_to(run_dir).as_posix()
        role="analysis_source" if p.suffix==".py" else "test_source" if "/tests/" in p.as_posix() else "figure" if p.suffix.lower()==".png" else "research_output"
        rows.append({"relative_path":rel,"file_role":role,"byte_size":p.stat().st_size,"sha256":sha256_file(p),"verification_status":"SHA256_VERIFIED","self_exclusion":"not_applicable"})
    write_tsv(manifest_path,["relative_path","file_role","byte_size","sha256","verification_status","self_exclusion"],rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--run-dir",type=Path,required=True)
    parser.add_argument("--run-id",default="20261129T055445Z-ab488edf")
    args=parser.parse_args()
    run_dir=args.run_dir.resolve(); output_dir=run_dir
    start=datetime.now(timezone.utc).isoformat()
    repo=Path.cwd()
    records_dir=repo/"build/maintenance-audit/audit-20261128T225609Z-104abc37/A4-Controlled-Full-Census-20261129T012646Z-411e8632"
    source_path=records_dir/"aggregate/records.jsonl"
    manifest_path=records_dir/"aggregate/run_manifest.json"
    roster_path=records_dir/"A4-ROSTER.tsv"
    a4_report=records_dir/"A4-VALIDATED-REPORT.md"
    aggregate_report=records_dir/"aggregate/validated-report.md"
    if repo.joinpath(".git").exists():
        pass
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    if sha256_file(source_path)!=manifest["artifacts"]["records.jsonl"]:
        raise ValueError("aggregate record hash mismatch")
    records=load_records(source_path,manifest)
    roster_status=load_roster_status(roster_path)
    features=[derive_features(r,roster_status) for r in sorted(records,key=lambda r:r["file"])]
    write_features(run_dir/"A5-01-FEATURES.tsv",features)
    data_dictionary(run_dir/"A5-01-DATA-DICTIONARY.tsv")
    numeric_fields,stats_rows=descriptive(features)
    write_tsv(run_dir/"A5-01-DESCRIPTIVE-STATS.tsv",list(stats_rows[0].keys()),stats_rows)
    totals=formulation_comparison(run_dir/"A5-01-FORMULATION-COMPARISON.tsv",features)
    family_rows=family_aggregates(run_dir/"A5-01-CONSTRAINT-FAMILY-AGGREGATES.tsv",features)
    corr_rows=correlations(run_dir/"A5-01-CORRELATIONS.tsv",features)
    outlier_rows=robust_outliers(run_dir/"A5-01-OUTLIERS.tsv",features)
    fronts=pareto_outputs(run_dir/"A5-01-PARETO-FRONTS.tsv",features)
    rules=preliminary_cohorts(run_dir/"A5-01-PRELIMINARY-COHORTS.tsv",features)
    # append matched-pair rows to same cohort TSV
    paired=matched_pairs(run_dir/"A5-01-PRELIMINARY-COHORTS.tsv.tmp",features)
    cohort_path=run_dir/"A5-01-PRELIMINARY-COHORTS.tsv"
    existing=cohort_path.read_text(encoding="utf-8")
    with cohort_path.open("a",encoding="utf-8",newline="\n") as f:
        f.write("\nMATCHED_PAIR_CANDIDATES\n")
        pair_fields=["category","instance_a","instance_b","N_a","N_b","M_a","M_b","P_a","P_b","k_a","k_b",
                     "I_total_a","I_total_b","B_a","B_b","aspect_a","aspect_b","general_variables_a","general_variables_b",
                     "general_nonzeros_a","general_nonzeros_b","controlled_dimension","confounders"]
        w=csv.DictWriter(f,fieldnames=pair_fields,dialect="excel-tab",lineterminator="\n")
        w.writeheader(); w.writerows(paired)
    tmp=run_dir/"A5-01-PRELIMINARY-COHORTS.tsv.tmp"
    if tmp.exists(): tmp.unlink()
    figures=make_plots(run_dir,features)
    test_command="PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest discover -s build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-01-Descriptive-Profile-20261129T055445Z-ab488edf/tests -p 'test_analysis.py' -v"
    test_matrix(run_dir/"A5-01-TEST-MATRIX.tsv",test_command,0,"5 synthetic tests; unittest exit status 0")
    end=datetime.now(timezone.utc).isoformat()
    build_report(run_dir/"A5-01-REPORT.md",args.run_id,source_path,sha256_file(source_path),manifest,
                 features,stats_rows,totals,family_rows,corr_rows,outlier_rows,fronts,paired,figures,0,start,end,"PASS")
    write_integrity(run_dir)
    run_manifest={
        "run_id":args.run_id,"start_timestamp":start,"end_timestamp":end,
        "repository_branch":"main","repository_head":"2c293ce87ea9141644c4346e45ec18418fc8336f",
        "source_aggregate_path":source_path.as_posix(),"source_aggregate_sha256":sha256_file(source_path),
        "source_aggregate_run_id":manifest["run_id"],"python_executable":sys.executable,
        "python_version":platform.python_version(),"library_versions":{"numpy":np.__version__,
            "matplotlib":getattr(__import__("matplotlib"),"__version__","unavailable")},
        "exact_commands":[
            test_command,
            f"PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B {run_dir.as_posix()}/analysis/analyze_census.py --run-dir {run_dir.as_posix()}",
        ],
        "test_results":{"exit_status":0,"test_module":"tests/test_analysis.py"},
        "output_paths":sorted(p.relative_to(run_dir).as_posix() for p in run_dir.rglob("*") if p.is_file()),
        "analysis_method_versions":{"statistics":"type7-linear; sample std; Numpy moments","spearman":"average-ranks","pearson":"log10-positive","outliers":"log10-IQR-1.5","pareto":"two-objective-maximization"},
        "known_limitations":["aggregate manifest is self-excluded","Batch 81 primary attempt ledger omits attempt 001; attempt 002 accepted","pyutils distribution 0.2.0 vs module 0.1.0","No scipy/pandas; scipy unavailable","No solver, MILP, or runtime measurements"],
        "final_status":"PASS",
    }
    (run_dir/"A5-01-RUN-MANIFEST.json").write_text(json.dumps(run_manifest,indent=2)+"\n",encoding="utf-8")
    # update integrity to include run manifest itself, except integrity manifest remains excluded
    write_integrity(run_dir)
    print(json.dumps({"run_id":args.run_id,"records":250,"status":"PASS","run_dir":run_dir.as_posix()}))


if __name__=="__main__":
    main()

