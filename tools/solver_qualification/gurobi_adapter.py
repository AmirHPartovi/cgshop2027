"""Gurobi CLI adapter for synthetic IR/LP qualification only."""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from tools.rooted_flow.ir import LinearModel


@dataclass(frozen=True)
class ProbeResult:
    synthetic_model_identity: str
    ir_hash: str
    backend: str
    backend_version: str
    objective: int | float | None
    status: str
    terminated_by_watchdog: bool
    wall_seconds: float
    peak_rss_bytes: int | None
    log_path: str
    result_path: str


class GurobiCliAdapter:
    def __init__(self, executable: str = "/usr/local/bin/gurobi_cl"):
        if not os.path.isfile(executable):
            raise FileNotFoundError(executable)
        self.executable = executable
        self._version_text: str | None = None

    def version(self) -> str:
        if self._version_text is not None:
            return self._version_text
        result = subprocess.run(
            [self.executable, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=10,
            check=False,
        )
        first = result.stdout.strip().splitlines()
        if not first:
            raise RuntimeError("Gurobi CLI returned no version")
        self._version_text = first[0]
        return self._version_text

    def translate_ir_to_lp(self, model: LinearModel) -> str:
        lines = ["Minimize" if model.objective.sense == "minimize" else "Maximize"]
        objective_terms = [
            f"{coefficient:+d} {variable_id}"
            for variable_id, coefficient in sorted(model.objective.coefficients.items())
        ]
        lines.append(" obj: " + " ".join(objective_terms).lstrip("+"))
        lines.append("Subject To")
        for constraint_id in sorted(model.constraints):
            constraint = model.constraints[constraint_id]
            terms = " ".join(
                f"{coefficient:+d} {variable_id}"
                for variable_id, coefficient in sorted(constraint.coefficients.items())
            ).lstrip("+")
            sense = {"=": "=", "<=": "<=", ">=": ">="}[constraint.sense]
            lines.append(f" {constraint_id}: {terms} {sense} {constraint.rhs}")
        binary = sorted(
            variable.identifier
            for variable in model.variables.values()
            if variable.domain == "binary"
        )
        integers = sorted(
            variable.identifier
            for variable in model.variables.values()
            if variable.domain == "general_integer"
        )
        bounds = [
            variable
            for variable in model.variables.values()
            if variable.domain == "continuous"
        ]
        lines.append("Bounds")
        for variable in sorted(model.variables.values(), key=lambda v: v.identifier):
            if variable.domain == "continuous":
                upper = "" if variable.upper_bound is None else f" <= {variable.upper_bound}"
                lines.append(f" {variable.lower_bound} <= {variable.identifier}{upper}")
            elif variable.domain == "binary":
                lines.append(f" 0 <= {variable.identifier} <= 1")
        if integers:
            lines.append("General")
            lines.extend(f" {variable_id}" for variable_id in integers)
        if binary:
            lines.append("Binary")
            lines.extend(f" {variable_id}" for variable_id in binary)
        lines.append("End")
        return "\n".join(lines) + "\n"

    def run_lp(
        self,
        lp_path: Path,
        output_dir: Path,
        synthetic_model_identity: str,
        ir_hash: str,
        timeout_seconds: float = 300.0,
        threads: int = 1,
        seed: int = 20261129,
    ) -> ProbeResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        log_path = output_dir / f"{synthetic_model_identity}.log"
        result_path = output_dir / f"{synthetic_model_identity}.sol"
        command = [
            self.executable,
            f"Threads={threads}",
            f"Seed={seed}",
            f"TimeLimit={timeout_seconds}",
            f"LogFile={log_path}",
            f"ResultFile={result_path}",
            str(lp_path),
        ]
        start = time.monotonic()
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        terminated = False
        try:
            process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            terminated = True
            try:
                os.killpg(process.pid, 15)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, 9)
                except (ProcessLookupError, PermissionError):
                    pass
                process.wait()
        elapsed = time.monotonic() - start
        log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        status = "UNKNOWN"
        lower = log.lower()
        if "optimal solution found" in lower:
            status = "OPTIMAL"
        elif "model is infeasible" in lower:
            status = "INFEASIBLE"
        elif "time limit" in lower:
            status = "TIME_LIMIT"
        objective: int | float | None = None
        if result_path.exists():
            for line in result_path.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.strip().startswith("# Objective"):
                    try:
                        objective = float(line.split()[-1])
                    except Exception:
                        pass
        return ProbeResult(
            synthetic_model_identity=synthetic_model_identity,
            ir_hash=ir_hash,
            backend="Gurobi",
            backend_version=self.version(),
            objective=objective,
            status="TIME_LIMIT" if terminated else status,
            terminated_by_watchdog=terminated,
            wall_seconds=elapsed,
            peak_rss_bytes=None,
            log_path=str(log_path),
            result_path=str(result_path),
        )
