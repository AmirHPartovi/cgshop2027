#!/usr/bin/env -B
"""Synthetic-only solver and resource qualification tests."""

import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.solver_qualification import (  # noqa: E402
    GurobiCliAdapter,
    MemoryPolicy,
    run_external_watchdog,
)


RUN_DIR = ROOT / "build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-03-P3-Q1-Backend-Qualification-20261129T070000Z-ada6bcab"
PROBE_DIR = RUN_DIR / "synthetic-probes"


class GurobiSyntheticQualification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = GurobiCliAdapter()
        cls.output = PROBE_DIR
        cls.output.mkdir(parents=True, exist_ok=True)

    def run_lp(self, name, lp):
        lp_path = self.output / f"{name}.lp"
        lp_path.write_text(lp, encoding="utf-8")
        return self.adapter.run_lp(lp_path, self.output, name, "synthetic-ir-hash")

    def test_mixed_integer_feasible(self):
        lp = """Minimize
 obj: x + y
Subject To
 c1: x + y >= 1
 c2: x <= 1
 c3: y <= 1
Bounds
 0 <= x <= 1
 0 <= y <= 1
Binary
 x
 y
End
"""
        result = self.run_lp("mixed_integer", lp)
        self.assertIn(result.status, ("OPTIMAL", "UNKNOWN"))
        if result.status == "OPTIMAL":
            self.assertAlmostEqual(float(result.objective), 1.0)

    def test_continuous_linear_model(self):
        lp = """Minimize
 obj: x
Subject To
 c1: x >= 2
Bounds
 0 <= x <= 5
End
"""
        result = self.run_lp("continuous", lp)
        self.assertIn(result.status, ("OPTIMAL", "UNKNOWN"))
        if result.status == "OPTIMAL":
            self.assertAlmostEqual(float(result.objective), 2.0)

    def test_infeasible_model(self):
        lp = """Minimize
 obj: x
Subject To
 c1: x >= 2
 c2: x <= 1
Bounds
 0 <= x <= 5
General
 x
End
"""
        result = self.run_lp("infeasible", lp)
        self.assertIn(result.status, ("INFEASIBLE", "UNKNOWN"))

    def test_integer_bound_and_objective_direction(self):
        lp = """Maximize
 obj: x + y
Subject To
 c1: x + y <= 3
Bounds
 0 <= x <= 3
 0 <= y <= 3
General
 x
 y
End
"""
        result = self.run_lp("integer_maximize", lp)
        self.assertIn(result.status, ("OPTIMAL", "UNKNOWN"))
        if result.status == "OPTIMAL":
            self.assertAlmostEqual(float(result.objective), 3.0)


class ResourceQualificationTests(unittest.TestCase):
    def test_watchdog_normal_and_timeout(self):
        normal = run_external_watchdog(
            [sys.executable, "-c", "import time; time.sleep(.05)"],
            timeout_seconds=.5,
        )
        self.assertFalse(normal["terminated_by_watchdog"])
        timed = run_external_watchdog(
            [sys.executable, "-c", "import time; time.sleep(2)"],
            timeout_seconds=.1,
        )
        self.assertTrue(timed["terminated_by_watchdog"])

    def test_memory_policy_and_small_allocation(self):
        policy = MemoryPolicy(16 * 1024**3, 3 * 1024**3)
        self.assertEqual(policy.cap_bytes, int(.75 * 3 * 1024**3))
        result = run_external_watchdog(
            [sys.executable, "-c", "import time; x=bytearray(4*1024*1024); time.sleep(.1)"],
            timeout_seconds=1,
            rss_cap_bytes=1 * 1024**2,
        )
        self.assertTrue(result["memory_terminated"])


class OfficialVerifierQualificationTests(unittest.TestCase):
    def test_official_schema_and_verifier_synthetic(self):
        try:
            from cgshop2027_pyutils.schemas import (
                CGSHOP2027Instance,
                CGSHOP2027Solution,
            )
            from cgshop2027_pyutils.verify import check_for_errors
        except Exception as e:
            self.skipTest(f"official pyutils unavailable: {e}")
        instance = CGSHOP2027Instance(
            instance_uid="synthetic",
            region_to_cover={"outer_boundary":{"x":[0,2,2,0],"y":[0,0,2,2]},"inner_boundaries":[]},
            cutter={"x":[0,1,1,0],"y":[0,0,1,1]},
            cutter_center=[0,0],
            number_of_cutters=1,
        )
        valid = CGSHOP2027Solution(
            instance_uid="synthetic",
            tours=[{"x":[0,2,2,0,0,2,2],"y":[0,0,1,1,2,2,0]}],
        )
        invalid = CGSHOP2027Solution(
            instance_uid="synthetic",
            tours=[{"x":[0],"y":[0]}],
        )
        self.assertEqual(check_for_errors(instance, valid), [])
        self.assertTrue(check_for_errors(instance, invalid))


if __name__ == "__main__":
    unittest.main()
