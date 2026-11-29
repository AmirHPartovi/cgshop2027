import unittest
from pathlib import Path
import importlib.util

SCRIPT=Path(__file__).resolve().parents[1]/"analysis/analyze_a5_02.py"
spec=importlib.util.spec_from_file_location("a5_02_matching",SCRIPT); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class MatchingTests(unittest.TestCase):
    def fixture(self,N,I,B,aspect,k=1,M=10,P=10,A=None):
        return {"instance":str(N)+"-"+str(I),"source_sha256":"0"*64,"N":N,"A":A or N,"I_coverage_total":I,"B":B,"aspect":aspect,"k":k,"M":M,"P":P}
    def test_relative_boundaries(self):
        self.assertLessEqual(mod.rel(100,110),.10)
        self.assertGreater(mod.rel(100,150),.30)
    def test_pair_constraints_documented(self):
        a=self.fixture(100,100,20,1.0,k=1)
        b=self.fixture(109,400,24,3.0,k=2)
        self.assertLessEqual(mod.rel(a["N"],b["N"]),.10)
        self.assertGreaterEqual(max(a["I_coverage_total"],b["I_coverage_total"])/min(a["I_coverage_total"],b["I_coverage_total"]),4)
        self.assertEqual(abs(a["B"]-b["B"]),4)

if __name__=="__main__":
    unittest.main()
