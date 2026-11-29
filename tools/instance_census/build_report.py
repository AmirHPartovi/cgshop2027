"""Build deterministic rankings from a strictly reconciled census run."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from tools.instance_census.reconcile import (
    ReconciledRun,
    ReconciliationError,
    reconcile_run,
)


class ReportError(ValueError):
    """Raised when a report cannot be safely rendered or written."""


def _rankings(run: ReconciledRun) -> tuple[list[dict], list[dict]]:
    general = sorted(
        run.records,
        key=lambda record: (
            record["model"]["general_integer"]["variables"]["total"],
            record["model"]["general_integer"]["total_rows"],
            record["model"]["general_integer"]["total_nonzeros"],
            record["geometry"]["I_coverage_total"],
            record["geometry"]["N"],
            record["instance_uid"],
            record["file"],
        ),
    )
    binary = sorted(
        run.records,
        key=lambda record: (
            record["model"]["binary_encoded"]["variables"]["binary"],
            record["model"]["binary_encoded"]["variables"]["total"],
            record["model"]["binary_encoded"]["total_rows"],
            record["model"]["binary_encoded"]["total_nonzeros"],
            record["geometry"]["I_coverage_total"],
            record["geometry"]["N"],
            record["instance_uid"],
            record["file"],
        ),
    )
    return general, binary


def render_report(run: ReconciledRun) -> str:
    """Render a stable Markdown summary from a reconciliation result only."""
    if not isinstance(run, ReconciledRun):
        raise ReportError("report input must be a ReconciledRun")
    if run.manifest.get("status") != "COMPLETE":
        raise ReportError("cannot rank an incomplete census run")
    if len(run.records) != run.manifest.get("record_count"):
        raise ReportError("reconciled record count changed before report generation")

    general, binary = _rankings(run)
    lines = [
        "# Instance census report",
        "",
        f"- Run ID: `{run.manifest['run_id']}`",
        f"- Schema version: `{run.manifest['schema_version']}`",
        f"- Source manifest: `run_manifest.json`",
        f"- Reconciliation: **passed**",
        f"- Selected and validated records: **{len(run.records)}**",
        "",
        "This report contains only records from the reconciled run above. It does "
        "not include historical Phase-03 counts.",
        "",
        "## General-integer ranking",
        "",
        "Sort key: total variables, total rows, total nonzeros, total coverage "
        "incidences, `N`, instance UID, then filename.",
        "",
        "| Rank | Instance | Total variables | Rows | Nonzeros |",
        "|---:|---|---:|---:|---:|",
    ]
    for rank, record in enumerate(general, start=1):
        counts = record["model"]["general_integer"]
        lines.append(
            f"| {rank} | `{record['file']}` | {counts['variables']['total']} | "
            f"{counts['total_rows']} | {counts['total_nonzeros']} |"
        )
    lines.extend([
        "",
        "## Binary-expanded ranking",
        "",
        "Sort key: binary variables, total variables, total rows, total nonzeros, "
        "total coverage incidences, `N`, instance UID, then filename.",
        "",
        "| Rank | Instance | Binary variables | Total variables | Rows | Nonzeros |",
        "|---:|---|---:|---:|---:|---:|",
    ])
    for rank, record in enumerate(binary, start=1):
        counts = record["model"]["binary_encoded"]
        lines.append(
            f"| {rank} | `{record['file']}` | {counts['variables']['binary']} | "
            f"{counts['variables']['total']} | {counts['total_rows']} | "
            f"{counts['total_nonzeros']} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_report(run: ReconciledRun, output_path: Path) -> Path:
    """Write a report to a new file without replacing an existing path."""
    output = Path(output_path).expanduser()
    if output.exists() or output.is_symlink():
        raise ReportError(f"report output exists; refusing to overwrite: {output}")
    content = render_report(run)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as error:
        raise ReportError(f"report output appeared during write: {output}") from error
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "instances")
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run = reconcile_run(args.run_dir, args.data_dir)
        path = write_report(run, args.output)
    except (OSError, ReconciliationError, ReportError) as error:
        print(f"report generation failed: {error}", file=sys.stderr)
        return 1
    print(f"wrote reconciled report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
