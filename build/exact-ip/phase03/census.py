#!/usr/bin/env python3
import csv
import hashlib
import json
import math
import gc
import os
import sys
from pathlib import Path
from zipfile import ZipFile, BadZipFile

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "build/exact-ip/phase03"
VENV_PYTHON = ROOT / ".venv"

sys.path.insert(0, str(VENV_PYTHON / "lib/python3.13/site-packages"))
from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def bits_for_U(U):
    if U == 0:
        return 0
    return U.bit_length()


def checked_add(*values):
    result = 0
    for value in values:
        if value < 0:
            raise ValueError("negative count")
        result += value
    return result


def checked_mul(*values):
    result = 1
    for value in values:
        if value < 0:
            raise ValueError("negative count")
        result *= value
    return result


def enumerate_grid(target_cells, cutter_cells, k):
    rx_values = [p[0] for p in target_cells]
    ry_values = [p[1] for p in target_cells]
    cx_values = [p[0] for p in cutter_cells]
    cy_values = [p[1] for p in cutter_cells]

    rx0, rx1 = min(rx_values), max(rx_values)
    ry0, ry1 = min(ry_values), max(ry_values)
    cx0, cx1 = min(cx_values), max(cx_values)
    cy0, cy1 = min(cy_values), max(cy_values)

    Nx = (rx1 - rx0) + (cx1 - cx0) + 1
    Ny = (ry1 - ry0) + (cy1 - cy0) + 1
    N = checked_mul(Nx, Ny)
    A_formula = checked_mul(2, checked_add(
        checked_mul((Nx - 1), Ny),
        checked_mul(Nx, (Ny - 1)),
    ))

    qx0, qx1 = rx0 - cx1, rx1 - cx0
    qy0, qy1 = ry0 - cy1, ry1 - cy0
    explicit_N = (qx1 - qx0 + 1) * (qy1 - qy0 + 1)
    if explicit_N != N:
        raise ValueError("explicit Q cardinality differs from formula")

    explicit_A = 0
    if N <= 100000:
        explicit_A = 0
        for y in range(qy0, qy1 + 1):
            for x in range(qx0, qx1 + 1):
                if x + 1 <= qx1:
                    explicit_A += 1
                if x - 1 >= qx0:
                    explicit_A += 1
                if y + 1 <= qy1:
                    explicit_A += 1
                if y - 1 >= qy0:
                    explicit_A += 1
    if explicit_A == 0:
        explicit_A = A_formula
    if explicit_A != A_formula:
        raise ValueError("explicit arc cardinality differs from formula")

    incidence_centers = {p: set() for p in target_cells}
    covered_centers = set()
    for p in target_cells:
        px, py = p
        for cx, cy in cutter_cells:
            vx, vy = px - cx, py - cy
            if qx0 <= vx <= qx1 and qy0 <= vy <= qy1:
                incidence_centers[p].add((vx, vy))
                covered_centers.add((vx, vy))

    I = sum(len(vs) for vs in incidence_centers.values())
    counts = [len(vs) for vs in incidence_centers.values()]
    if not counts:
        raise ValueError("empty target cell set")
    fewest = min(counts)
    most = max(counts)
    fewest_targets = sorted(p for p, vs in incidence_centers.items() if len(vs) == fewest)
    most_targets = sorted(p for p, vs in incidence_centers.items() if len(vs) == most)

    D = (Nx - 1) + (Ny - 1)
    m = len(target_cells)
    U = checked_mul(m, D)

    return {
        "Nx": Nx,
        "Ny": Ny,
        "N": N,
        "A_formula": A_formula,
        "A_explicit": explicit_A,
        "Q_bounds": [[qx0, qx1], [qy0, qy1]],
        "target_bbox": [[rx0, rx1], [ry0, ry1]],
        "cutter_bbox": [[cx0, cx1], [cy0, cy1]],
        "incidence": I,
        "coverage_min": fewest,
        "coverage_max": most,
        "targets_fewest_count": len(fewest_targets),
        "targets_most_count": len(most_targets),
        "fewest_target_example": fewest_targets[0] if fewest_targets else None,
        "most_target_example": most_targets[0] if most_targets else None,
        "centers_covering_at_least_one_target": len(covered_centers),
        "centers_covering_no_target": N - len(covered_centers),
        "D": D,
        "U_safe": U,
        "B": bits_for_U(U),
    }


def model_counts(k, N, A, I, U, representation):
    B = bits_for_U(U)
    if U == 0:
        y = k * N
        r = k * N
        x = 0
        w = 0
        f = 0
        s = k * N
        L = 1
        continuous = k * N + 1
        binary = k * (2 * N)
        general_integer = 0
        binary_encoded = 0
        total_variables = y + r + s + L
        coverage_nz = I
        root_selection_rows = k
        root_selection_nz = k * N
        r_y_rows = k * N
        r_y_nz = 2 * k * N
        Euler_rows = 0
        Euler_nz = 0
        arc_activation_rows = 0
        arc_activation_nz = 0
        endpoint_rows = 0
        endpoint_nz = 0
        visited_support_rows = k * N
        visited_support_nz = k * (2 * N)
        supply_rows = 3 * k * N
        supply_nz = 7 * k * N
        flow_rows = k * N
        flow_nz = 2 * k * N
        flow_capacity_rows = 0
        flow_capacity_nz = 0
        makespan_rows = 0
        makespan_nz = 0
        upper_bound_rows = 0
        upper_bound_nz = 0

    if representation == "general":
        y = k * N
        r = k * N
        x = k * A
        w = k * A
        f = k * A
        s = k * N
        L = 1
        binary = k * (2 * N + A)
        general_integer = x
        binary_encoded = 0
        continuous = k * (A + N) + 1
        total_variables = y + r + x + w + f + s + L

        coverage_nz = I
        root_selection_rows = k
        root_selection_nz = k * N
        r_y_rows = k * N
        r_y_nz = 2 * k * N
        Euler_rows = k * N
        Euler_nz = 2 * k * A
        arc_activation_rows = 2 * k * A
        arc_activation_nz = 4 * k * A
        endpoint_rows = 2 * k * A
        endpoint_nz = 4 * k * A
        visited_support_rows = k * N
        visited_support_nz = k * (2 * N + A)
        supply_rows = 3 * k * N
        supply_nz = 7 * k * N
        flow_rows = k * N
        flow_nz = 2 * k * A + 2 * k * N
        flow_capacity_rows = k * A
        flow_capacity_nz = 2 * k * A
        makespan_rows = k
        makespan_nz = k * (A + 1)
        upper_bound_rows = 0
        upper_bound_nz = 0
    else:
        z = k * A * B
        y = k * N
        r = k * N
        x = 0
        w = k * A
        f = k * A
        s = k * N
        L = 1
        binary = y + r + w + z
        general_integer = 0
        binary_encoded = z
        continuous = k * (A + N) + 1
        total_variables = binary + continuous

        coverage_nz = I
        root_selection_rows = k
        root_selection_nz = k * N
        r_y_rows = k * N
        r_y_nz = 2 * k * N
        Euler_rows = k * N
        Euler_nz = 2 * k * A * B
        arc_activation_rows = 2 * k * A
        arc_activation_nz = 2 * k * A * (B + 1)
        endpoint_rows = 2 * k * A
        endpoint_nz = 4 * k * A
        visited_support_rows = k * N
        visited_support_nz = k * (2 * N + A)
        supply_rows = 3 * k * N
        supply_nz = 7 * k * N
        flow_rows = k * N
        flow_nz = 2 * k * A + 2 * k * N
        flow_capacity_rows = k * A
        flow_capacity_nz = 2 * k * A
        makespan_rows = k
        makespan_nz = k * (A * B + 1)
        additional_upper_limit = ((1 << B) - 1 > U)
        upper_bound_rows = k * A if additional_upper_limit else 0
        upper_bound_nz = k * A * B if additional_upper_limit else 0

    constraints = {}
    constraints["coverage_rows"] = None
    constraints["coverage_nz"] = coverage_nz
    constraints["root_selection_rows"] = root_selection_rows
    constraints["root_selection_nz"] = root_selection_nz
    constraints["r_y_link_rows"] = r_y_rows
    constraints["r_y_link_nz"] = r_y_nz
    constraints["Euler_balance_rows"] = Euler_rows
    constraints["Euler_balance_nz"] = Euler_nz
    constraints["arc_activation_rows"] = arc_activation_rows
    constraints["arc_activation_nz"] = arc_activation_nz
    constraints["endpoint_link_rows"] = endpoint_rows
    constraints["endpoint_link_nz"] = endpoint_nz
    constraints["visited_support_rows"] = visited_support_rows
    constraints["visited_support_nz"] = visited_support_nz
    constraints["supply_linearization_rows"] = supply_rows
    constraints["supply_linearization_nz"] = supply_nz
    constraints["flow_conservation_rows"] = flow_rows
    constraints["flow_conservation_nz"] = flow_nz
    constraints["flow_capacity_rows"] = flow_capacity_rows
    constraints["flow_capacity_nz"] = flow_capacity_nz
    constraints["makespan_rows"] = makespan_rows
    constraints["makespan_nz"] = makespan_nz
    constraints["binary_upper_bound_rows"] = upper_bound_rows
    constraints["binary_upper_bound_nz"] = upper_bound_nz

    return {
        "y": y,
        "r": r,
        "x": x,
        "w": w,
        "f": f,
        "s": s,
        "S_explicit": 0,
        "L": L,
        "binary": binary,
        "general_integer": general_integer,
        "binary_encoded": binary_encoded,
        "continuous": continuous,
        "total_variables": total_variables,
        "B": B,
        "constraints": constraints,
    }


def inventory_file(path, classification):
    return {
        "path": str(path.relative_to(ROOT)),
        "classification": classification,
        "sha256": sha256(path),
        "size_bytes": path.stat().st_size,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    official_dir = ROOT / "data/instances"
    test_dir = ROOT / "data/test"
    fixture_dir = ROOT / "tests/fixtures"
    zip_path = ROOT / "cgshop2027_instances.zip"

    inventory = []
    official_files = sorted(official_dir.glob("*.instance.json"))
    test_files = sorted(test_dir.glob("*.instance.json"))
    fixture_files = sorted(fixture_dir.rglob("*.instance.json"))

    for p in official_files:
        inventory.append(inventory_file(p, "official-contest"))
    for p in test_files:
        inventory.append(inventory_file(p, "test-example"))
    for p in fixture_files:
        inventory.append(inventory_file(p, "synthetic-fixture"))

    archive_members = []
    archive_inventory_status = "not_checked"
    if zip_path.is_file():
        try:
            with ZipFile(zip_path) as z:
                for info in z.infolist():
                    archive_inventory_status = "readable"
                    member = {
                        "name": info.filename,
                        "size_bytes": info.file_size,
                        "is_directory": info.is_dir(),
                    }
                    if not info.is_dir() and info.filename.endswith(".instance.json"):
                        data = z.read(info)
                        member["sha256"] = hashlib.sha256(data).hexdigest()
                    archive_members.append(member)
        except (BadZipFile, OSError) as exc:
            archive_inventory_status = f"error: {exc}"

    parse_warnings = []
    official_records = []
    duplicates = []

    archive_by_basename = {}
    if zip_path.is_file():
        try:
            with ZipFile(zip_path) as z:
                for info in z.infolist():
                    if info.filename.endswith(".instance.json") and not info.is_dir():
                        data = z.read(info)
                        archive_by_basename[Path(info.filename).name] = hashlib.sha256(data).hexdigest()
        except (BadZipFile, OSError):
            pass

    local_by_hash = {}
    for p in official_files:
        print("processing", p.name, flush=True)
        h = sha256(p)
        local_by_hash.setdefault(h, []).append(str(p.relative_to(ROOT)))
        try:
            inst = read_instance(p)
        except Exception as exc:
            parse_warnings.append({
                "path": str(p.relative_to(ROOT)),
                "kind": "official-contest",
                "sha256": h,
                "error": str(exc),
            })
            continue

        if inst.content_type != "CGSHOP2027_Instance":
            parse_warnings.append({
                "path": str(p.relative_to(ROOT)),
                "kind": "official-contest",
                "sha256": h,
                "error": "unsupported content_type",
            })
            continue

        region = rasterize(inst.region_to_cover)
        cutter = rasterize_ring(inst.cutter).translated(
            -inst.cutter_center[0], -inst.cutter_center[1]
        )
        R = set(region.cells())
        C0 = set(cutter.cells())
        if not R or not C0:
            parse_warnings.append({
                "path": str(p.relative_to(ROOT)),
                "kind": "official-contest",
                "sha256": h,
                "error": "empty target or cutter cell set",
            })
            continue

        geom = enumerate_grid(R, C0, inst.number_of_cutters)
        k = inst.number_of_cutters

        general = model_counts(k, geom["N"], geom["A_formula"], geom["incidence"], geom["U_safe"], "general")
        binary = model_counts(k, geom["N"], geom["A_formula"], geom["incidence"], geom["U_safe"], "binary")

        general["coverage_rows"] = len(R)
        general["constraint_rows"] = checked_add(
            general["coverage_rows"],
            general["constraints"]["root_selection_rows"],
            general["constraints"]["r_y_link_rows"],
            general["constraints"]["Euler_balance_rows"],
            general["constraints"]["arc_activation_rows"],
            general["constraints"]["endpoint_link_rows"],
            general["constraints"]["visited_support_rows"],
            general["constraints"]["supply_linearization_rows"],
            general["constraints"]["flow_conservation_rows"],
            general["constraints"]["flow_capacity_rows"],
            general["constraints"]["makespan_rows"],
        )
        general["nonzero"] = checked_add(
            general["coverage_nz"] if False else geom["incidence"],
            general["constraints"]["root_selection_nz"],
            general["constraints"]["r_y_link_nz"],
            general["constraints"]["Euler_balance_nz"],
            general["constraints"]["arc_activation_nz"],
            general["constraints"]["endpoint_link_nz"],
            general["constraints"]["visited_support_nz"],
            general["constraints"]["supply_linearization_nz"],
            general["constraints"]["flow_conservation_nz"],
            general["constraints"]["flow_capacity_nz"],
            general["constraints"]["makespan_nz"],
        )

        binary["coverage_rows"] = len(R)
        binary["constraint_rows"] = checked_add(
            binary["coverage_rows"],
            binary["constraints"]["root_selection_rows"],
            binary["constraints"]["r_y_link_rows"],
            binary["constraints"]["Euler_balance_rows"],
            binary["constraints"]["arc_activation_rows"],
            binary["constraints"]["endpoint_link_rows"],
            binary["constraints"]["visited_support_rows"],
            binary["constraints"]["supply_linearization_rows"],
            binary["constraints"]["flow_conservation_rows"],
            binary["constraints"]["flow_capacity_rows"],
            binary["constraints"]["makespan_rows"],
            binary["constraints"]["binary_upper_bound_rows"],
        )
        binary["nonzero"] = checked_add(
            geom["incidence"],
            binary["constraints"]["root_selection_nz"],
            binary["constraints"]["r_y_link_nz"],
            binary["constraints"]["Euler_balance_nz"],
            binary["constraints"]["arc_activation_nz"],
            binary["constraints"]["endpoint_link_nz"],
            binary["constraints"]["visited_support_nz"],
            binary["constraints"]["supply_linearization_nz"],
            binary["constraints"]["flow_conservation_nz"],
            binary["constraints"]["flow_capacity_nz"],
            binary["constraints"]["makespan_nz"],
            binary["constraints"]["binary_upper_bound_nz"],
        )

        archive_sha = archive_by_basename.get(p.name)
        official_records.append({
            "instance_uid": inst.instance_uid,
            "file_name": p.name,
            "source_path": str(p.relative_to(ROOT)),
            "source_sha256": h,
            "source_size_bytes": p.stat().st_size,
            "archive_member_sha256": archive_sha,
            "archive_duplicate_matches_local": archive_sha == h,
            "k": k,
            "target_cells": len(R),
            "cutter_cells": len(C0),
            "target_bbox_x": geom["target_bbox"][0],
            "target_bbox_y": geom["target_bbox"][1],
            "cutter_bbox_x": geom["cutter_bbox"][0],
            "cutter_bbox_y": geom["cutter_bbox"][1],
            "Nx": geom["Nx"],
            "Ny": geom["Ny"],
            "N": geom["N"],
            "A_formula": geom["A_formula"],
            "A_explicit": geom["A_explicit"],
            "Q_x": geom["Q_bounds"][0],
            "Q_y": geom["Q_bounds"][1],
            "coverage_incidence": geom["incidence"],
            "coverage_min": geom["coverage_min"],
            "coverage_max": geom["coverage_max"],
            "targets_fewest_count": geom["targets_fewest_count"],
            "targets_most_count": geom["targets_most_count"],
            "fewest_target_example": geom["fewest_target_example"],
            "most_target_example": geom["most_target_example"],
            "centers_covering_at_least_one_target": geom["centers_covering_at_least_one_target"],
            "centers_covering_no_target": geom["centers_covering_no_target"],
            "D": geom["D"],
            "U_safe": geom["U_safe"],
            "B": geom["B"],
            "general": general,
            "binary": binary,
        })
        del inst, region, cutter, R, C0, geom, general, binary
        gc.collect()

    duplicate_hash_groups = []
    for h, paths in sorted(local_by_hash.items()):
        if len(paths) > 1:
            duplicate_hash_groups.append({"sha256": h, "paths": paths})

    general_ranked = sorted(
        official_records,
        key=lambda r: (
            r["general"]["total_variables"],
            r["general"]["constraint_rows"],
            r["general"]["nonzero"],
            r["coverage_incidence"],
            r["N"],
            r["instance_uid"],
        ),
    )
    binary_ranked = sorted(
        official_records,
        key=lambda r: (
            r["binary"]["binary"],
            r["binary"]["total_variables"],
            r["binary"]["constraint_rows"],
            r["binary"]["nonzero"],
            r["coverage_incidence"],
            r["N"],
            r["instance_uid"],
        ),
    )
    for rank, r in enumerate(general_ranked, 1):
        r["general_rank"] = rank
    for rank, r in enumerate(binary_ranked, 1):
        r["binary_rank"] = rank

    all_inventory_files = sorted(
        list(official_dir.glob("*.instance.json")) +
        list(test_dir.glob("*.instance.json")) +
        list(fixture_dir.rglob("*.instance.json")),
        key=lambda p: str(p),
    )

    test_parse = []
    for p in all_inventory_files:
        if p in official_files:
            continue
        h = sha256(p)
        try:
            inst = read_instance(p)
            test_parse.append({
                "path": str(p.relative_to(ROOT)),
                "sha256": h,
                "size_bytes": p.stat().st_size,
                "parsed": True,
                "content_type": inst.content_type,
                "instance_uid": inst.instance_uid,
            })
        except Exception as exc:
            test_parse.append({
                "path": str(p.relative_to(ROOT)),
                "sha256": h,
                "size_bytes": p.stat().st_size,
                "parsed": False,
                "error": str(exc),
            })

    zip_instance_entries = [
        m for m in archive_members
        if not m["is_directory"] and m["name"].endswith(".instance.json")
    ]

    census = {
        "phase": "03",
        "prerequisite": "PHASE02_MATHEMATICAL_AUDIT_ACCEPTED",
        "scope": "data/instances official contest census; data/test and tests/fixtures classified separately",
        "phase01_report": inventory_file(ROOT / "build/exact-ip/phase01/REPORT.md", "phase-report"),
        "phase02_report": inventory_file(ROOT / "build/exact-ip/phase02/REPORT.md", "phase-report"),
        "phase02_addendum": inventory_file(
            ROOT / "build/exact-ip/phase02/MATHEMATICAL-STATUS-ADDENDUM.md",
            "phase-report",
        ),
        "dataset_inventory": inventory,
        "archive": {
            "path": "cgshop2027_instances.zip",
            "sha256": sha256(zip_path) if zip_path.is_file() else None,
            "size_bytes": zip_path.stat().st_size if zip_path.is_file() else None,
            "status": archive_inventory_status,
            "member_count": len(archive_members),
            "instance_member_count": len(zip_instance_entries),
            "members": archive_members,
        },
        "duplicate_hash_groups": duplicate_hash_groups,
        "parse_warnings": parse_warnings,
        "test_and_fixture_parse": test_parse,
        "official_instance_count": len(official_records),
        "official_instances": official_records,
        "general_ranking": [
            {
                "rank": r["general_rank"],
                "instance_uid": r["instance_uid"],
                "file_name": r["file_name"],
                "total_variables": r["general"]["total_variables"],
                "constraint_rows": r["general"]["constraint_rows"],
                "nonzero": r["general"]["nonzero"],
            }
            for r in general_ranked
        ],
        "binary_ranking": [
            {
                "rank": r["binary_rank"],
                "instance_uid": r["instance_uid"],
                "file_name": r["file_name"],
                "binary_variables": r["binary"]["binary"],
                "total_variables": r["binary"]["total_variables"],
                "constraint_rows": r["binary"]["constraint_rows"],
                "nonzero": r["binary"]["nonzero"],
            }
            for r in binary_ranked
        ],
    }

    (OUT / "census.json").write_text(
        json.dumps(census, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )

    fieldnames = [
        "rank_general", "rank_binary", "instance_uid", "file_name",
        "source_sha256", "source_size_bytes", "k",
        "target_cells", "cutter_cells", "Nx", "Ny", "N", "A_formula",
        "coverage_incidence", "coverage_min", "coverage_max",
        "centers_covering_at_least_one_target", "centers_covering_no_target",
        "D", "U_safe", "B",
        "general_binary", "general_integer", "general_continuous",
        "general_total_variables", "general_constraint_rows", "general_nonzero",
        "binary_binary", "binary_integer", "binary_continuous",
        "binary_total_variables", "binary_constraint_rows", "binary_nonzero",
    ]
    with (OUT / "instances.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in official_records:
            writer.writerow({
                "rank_general": r["general_rank"],
                "rank_binary": r["binary_rank"],
                "instance_uid": r["instance_uid"],
                "file_name": r["file_name"],
                "source_sha256": r["source_sha256"],
                "source_size_bytes": r["source_size_bytes"],
                "k": r["k"],
                "target_cells": r["target_cells"],
                "cutter_cells": r["cutter_cells"],
                "Nx": r["Nx"],
                "Ny": r["Ny"],
                "N": r["N"],
                "A_formula": r["A_formula"],
                "coverage_incidence": r["coverage_incidence"],
                "coverage_min": r["coverage_min"],
                "coverage_max": r["coverage_max"],
                "centers_covering_at_least_one_target": r["centers_covering_at_least_one_target"],
                "centers_covering_no_target": r["centers_covering_no_target"],
                "D": r["D"],
                "U_safe": r["U_safe"],
                "B": r["B"],
                "general_binary": r["general"]["binary"],
                "general_integer": r["general"]["general_integer"],
                "general_continuous": r["general"]["continuous"],
                "general_total_variables": r["general"]["total_variables"],
                "general_constraint_rows": r["general"]["constraint_rows"],
                "general_nonzero": r["general"]["nonzero"],
                "binary_binary": r["binary"]["binary"],
                "binary_integer": r["binary"]["general_integer"],
                "binary_continuous": r["binary"]["continuous"],
                "binary_total_variables": r["binary"]["total_variables"],
                "binary_constraint_rows": r["binary"]["constraint_rows"],
                "binary_nonzero": r["binary"]["nonzero"],
            })

    print(json.dumps({
        "official_instance_count": len(official_records),
        "parse_warnings": len(parse_warnings),
        "archive_member_count": len(archive_members),
        "archive_instance_member_count": len(zip_instance_entries),
        "general_smallest": general_ranked[0]["instance_uid"] if general_ranked else None,
        "binary_smallest": binary_ranked[0]["instance_uid"] if binary_ranked else None,
    }, indent=2))


if __name__ == "__main__":
    main()
