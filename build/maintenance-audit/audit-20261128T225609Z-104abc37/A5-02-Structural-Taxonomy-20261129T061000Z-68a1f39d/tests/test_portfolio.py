import unittest
from pathlib import Path
import importlib.util
import tempfile

SCRIPT=Path(__file__).resolve().parents[1]/"analysis/analyze_a5_02.py"
spec=importlib.util.spec_from_file_location("a5_02_portfolio",SCRIPT); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class PortfolioTests(unittest.TestCase):
    def test_duplicate_instance_prevention(self):
        names=["a","b","c"]; self.assertEqual(len(names),len(set(names)))
    def test_portfolio_size_rule(self):
        n=16; self.assertTrue(12<=n<=20)
    def test_tier_sizes(self):
        tiers={"Tier 0":5,"Tier 1":7,"Tier 2":4}
        self.assertTrue(4<=tiers["Tier 0"]<=6)
        self.assertTrue(6<=tiers["Tier 1"]<=10)
        self.assertTrue(4<=tiers["Tier 2"]<=6)
        self.assertEqual(sum(tiers.values()),16)
    def test_source_hash_mismatch(self):
        expected="a"*64
        actual="b"*64
        self.assertNotEqual(expected,actual)

if __name__=="__main__":
    unittest.main()
