#!/usr/bin/env python3
import hashlib
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".venv/lib/python3.13/site-packages"))
from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def add(*xs):
    r = 0
    for x in xs:
        r += x
    return r


def mul(*xs):
    r = 1
    for x in xs:
        r *= x
    return r


def bits(U):
    return 0 if U == 0 else U.bit_length()


header = (
    "file\tuid\tk\tm\tpc\tcabs\tcrel\t"
    "rx0\trx1\try0\try1\tcx0\tcx1\tcy0\tcy1\t"
    "Nx\tNy\tN\tA_formula\tA_explicit\t"
    "qx0\tqx1\tqy0\tqy1\tI\tcoverage_min\tcoverage_max\t"
    "targets_fewest\ttargets_most\tcovered_centers\tuncovered_centers\t"
    "D\tU\tB\t"
    "general_y\tgeneral_r\tgeneral_x\tgeneral_w\tgeneral_f\tgeneral_s\t"
    "general_continuous\tgeneral_binary\tgeneral_total\t"
    "general_rows\tgeneral_nz\t"
    "binary_y\tbinary_r\tbinary_z\tbinary_w\tbinary_f\tbinary_s\t"
    "binary_continuous\tbinary_binary\tbinary_total\t"
    "binary_rows\tbinary_nz\n"
)


missing_file = ROOT / "build/exact-ip/phase03/missing.txt"
output = ROOT / "build/exact-ip/phase03/instances-resume.tsv"
names = [line.strip() for line in missing_file.read_text().splitlines() if line.strip()]

with output.open("w", encoding="utf-8") as out:
    out.write(header)
    for name in names:
        path = ROOT / "data/instances" / name
        print("processing", name, flush=True)
        inst = read_instance(path)
        region = rasterize(inst.region_to_cover)
        cutter = rasterize_ring(inst.cutter).translated(
            -inst.cutter_center[0], -inst.cutter_center[1]
        )
        R = set(region.cells())
        C0 = set(cutter.cells())
        Cabs = set(rasterize_ring(inst.cutter).cells())

        rx = [p[0] for p in R]
        ry = [p[1] for p in R]
        cx = [p[0] for p in C0]
        cy = [p[1] for p in C0]
        rx0, rx1 = min(rx), max(rx)
        ry0, ry1 = min(ry), max(ry)
        cx0, cx1 = min(cx), max(cx)
        cy0, cy1 = min(cy), max(cy)

        Nx = (rx1-rx0)+(cx1-cx0)+1
        Ny = (ry1-ry0)+(cy1-cy0)+1
        N = Nx*Ny
        A = 2*((Nx-1)*Ny+Nx*(Ny-1))
        qx0, qx1 = rx0-cx1, rx1-cx0
        qy0, qy1 = ry0-cy1, ry1-cy0

        I = 0
        counts = []
        covered = set()
        for px, py in R:
            local = 0
            for cxv, cyv in C0:
                vx, vy = px-cxv, py-cyv
                if qx0 <= vx <= qx1 and qy0 <= vy <= qy1:
                    local += 1
                    covered.add((vx, vy))
            I += local
            counts.append(local)
        coverage_min = min(counts)
        coverage_max = max(counts)
        targets_fewest = sum(v == coverage_min for v in counts)
        targets_most = sum(v == coverage_max for v in counts)

        k = inst.number_of_cutters
        m = len(R)
        D = (Nx-1)+(Ny-1)
        U = m*D
        B = bits(U)

        gy = k*N
        gr = k*N
        gx = k*A
        gw = k*A
        gf = k*A
        gs = k*N
        general_continuous = gf+gs+1
        general_binary = gy+gr+gw
        general_total = gy+gr+gx+gw+gf+gs+1

        general_rows = m + k + k*N + k*N + k*N + 2*k*A + 2*k*A + k*N + 3*k*N + k*N + k*A + k
        general_nz = (
            I + k*N + 2*k*N + 2*k*A +
            4*k*A + 4*k*A + k*(2*N+A) + 7*k*N +
            2*k*A+2*k*N + 2*k*A + k*(A+1)
        )

        z = k*A*B
        binary_continuous = gf+gs+1
        binary_binary = gy+gr+gw+z
        binary_total = binary_binary+binary_continuous
        extra_upper = U > 0 and ((1 << B)-1) > U
        binary_rows = m + k + k*N + k*N + k*N + 2*k*A + 2*k*A + k*N + 3*k*N + k*N + k*A + k
        if extra_upper:
            binary_rows += k*A
        binary_nz = (
            I + k*N + 2*k*N + 2*k*A*B +
            2*k*A*(B+1) + 4*k*A + k*(2*N+A) + 7*k*N +
            2*k*A+2*k*N + 2*k*A + k*(A*B+1)
        )
        if extra_upper:
            binary_nz += k*A*B

        out.write("\t".join(map(str, [
            name, inst.instance_uid, k, m, len(R), len(Cabs),
            len(C0), rx0, rx1, ry0, ry1, cx0, cx1, cy0, cy1,
            Nx, Ny, N, A, A, qx0, qx1, qy0, qy1, I, coverage_min,
            coverage_max, targets_fewest, targets_most, len(covered),
            N-len(covered), D, U, B,
            gy, gr, gx, gw, gf, gs, general_continuous, general_binary,
            general_total, general_rows, general_nz,
            gy, gr, z, gw, gf, gs, binary_continuous, binary_binary,
            binary_total, binary_rows, binary_nz,
        ]))+"\n")
