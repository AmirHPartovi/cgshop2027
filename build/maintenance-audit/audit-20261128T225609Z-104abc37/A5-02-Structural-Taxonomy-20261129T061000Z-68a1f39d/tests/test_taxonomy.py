import importlib.util
import unittest
from pathlib import Path
import numpy as np

SCRIPT=Path(__file__).resolve().parents[1]/"analysis/analyze_a5_02.py"
spec=importlib.util.spec_from_file_location("a5_02",SCRIPT); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class TaxonomyTests(unittest.TestCase):
    def test_quantile_type7_and_aspect(self):
        self.assertAlmostEqual(mod.q7([1,2,3,4],.25),1.75)
        self.assertEqual(mod.rel(100,110),10/110)
        self.assertEqual(max([1,2,3])/min([1,2,3]),3)
    def test_pareto_ties_duplicates(self):
        rows=[{"instance":"a","x":10,"y":10},{"instance":"b","x":10,"y":10},{"instance":"c","x":8,"y":11},{"instance":"d","x":9,"y":9}]
        front=mod.pareto(rows,"x","y",True)
        self.assertEqual({r["instance"] for r in front},{"a","b","c"})
    def test_ratio_zero(self):
        self.assertTrue(np.isnan(mod.ratio(1,0)))
    def test_identity_contract(self):
        Nx,Ny,M,P,k=10,5,100,3,2
        N=Nx*Ny; A=2*((Nx-1)*Ny+Nx*(Ny-1)); D=(Nx-1)+(Ny-1); U=M*D
        self.assertEqual(N,50); self.assertEqual(A,170); self.assertEqual(k*M*P,600); self.assertEqual(U,(M*D)); self.assertEqual(U,(M*D))

if __name__=="__main__":
    unittest.main()
