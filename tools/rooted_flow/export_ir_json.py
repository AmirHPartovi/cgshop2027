#!/usr/bin/env python3
"""Export a canonical solver-independent LinearModel to JSON."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.rooted_flow import build_binary_expanded, build_general_integer
from tools.rooted_flow.graph import RootedFlowInstance


def parse_cells(text):
    cells = []
    for item in text.split(";"):
        item = item.strip()
        if not item:
            continue
        x_text, y_text = item.split(",", 1)
        cells.append((int(x_text), int(y_text)))
    return frozenset(cells)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=("general_integer", "binary_expanded"))
    parser.add_argument("--instance-name", default="synthetic")
    parser.add_argument("--source-sha256", default="0" * 64)
    parser.add_argument("--robots", type=int, default=1)
    parser.add_argument("--targets", default="0,0")
    parser.add_argument("--cutters", default="0,0")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    instance = RootedFlowInstance(
        instance_identity=args.instance_name,
        source_sha256=args.source_sha256,
        robots=args.robots,
        target_cells=parse_cells(args.targets),
        cutter_offsets=parse_cells(args.cutters),
    )
    builder = (
        build_general_integer
        if args.model == "general_integer"
        else build_binary_expanded
    )
    model = builder(instance)
    Path(args.output).write_text(model.canonical_json() + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
