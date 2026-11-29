#!/usr/bin/env -B
"""Synthetic-only process spawn and RSS supervision tests."""

import sys
import unittest

sys.path.insert(0, ".")
from tools.solver_qualification.posix_spawn_supervisor import run_isolated


class PosixSpawnSupervisorTests(unittest.TestCase):
    def test_normal_completion(self):
        result = run_isolated([sys.executable, "-c", "print('ok')"], timeout_seconds=2)
        self.assertEqual(result.exit_status, 0)
        self.assertEqual(result.stdout.strip(), "ok")
        self.assertFalse(result.terminated_by_watchdog)

    def test_external_timeout(self):
        result = run_isolated([sys.executable, "-c", "import time; time.sleep(2)"], timeout_seconds=.1)
        self.assertTrue(result.terminated_by_watchdog)

    def test_small_rss_violation(self):
        result = run_isolated(
            [sys.executable, "-c", "import time; x=bytearray(4*1024*1024); time.sleep(.2)"],
            timeout_seconds=2,
            rss_cap_bytes=1 * 1024 * 1024,
        )
        self.assertTrue(result.memory_terminated)


if __name__ == "__main__":
    unittest.main()
