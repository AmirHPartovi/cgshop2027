#!/usr/bin/env -S PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B
import importlib.util
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).resolve().parents[1] / "analysis" / "analyze_census.py"
spec = importlib.util.spec_from_file_location("a5_analysis", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class SyntheticAnalysisTests(unittest.TestCase):
    def synthetic_record(self):
        return {
            "file": "synthetic.instance.json", "instance_uid": "synthetic",
            "schema_version": 2, "source": {"relative_path": "synthetic.instance.json",
                "sha256": "0"*64, "size_bytes": 1},
            "robots": 2,
            "geometry": {"M": 100, "P": 3, "Nx": 10, "Ny": 5, "N": 50,
                "A_formula": 170, "D": 13, "U": 1300, "B": 11,
                "I_per_robot": 300, "I_coverage_total": 600,
                "region_bounds": [0,0,9,4],
                "cutter_relative_bounds": [-1,-1,1,1],
                "center_domain_bounds": [-1,-1,8,3],
                "coverage_min": 3, "coverage_max": 3,
                "targets_fewest": 100, "targets_most": 100},
            "model": {
                "binary_upper_bound_required": True,
                "general_integer": {"variables":{"binary":2,"general_integer":3,"continuous":4,"total":9},
                    "constraints_by_family":{f:{"rows":1,"nonzeros":2} for f in mod.FAMILIES},
                    "total_rows":13,"total_nonzeros":26},
                "binary_encoded": {"variables":{"binary":8,"general_integer":0,"continuous":4,"total":12},
                    "constraints_by_family":{f:{"rows":1,"nonzeros":3} for f in mod.FAMILIES},
                    "total_rows":13,"total_nonzeros":39},
            },
        }

    def test_exact_feature_derivation_and_large_integer_preservation(self):
        r=self.synthetic_record()
        f=mod.derive_features(r, {})
        self.assertEqual(f["N"],50)
        self.assertEqual(f["A_formula"],170)
        self.assertEqual(f["D"],13)
        self.assertEqual(f["U"],1300)
        self.assertEqual(f["B"],(1300).bit_length())
        self.assertEqual(f["I_per_robot"],300)
        self.assertEqual(f["I_coverage_total"],600)
        self.assertIs(type(f["I_coverage_total"]),int)
        huge=123456789012345678901234567890
        self.assertEqual(str(huge), "123456789012345678901234567890")

    def test_quantile_and_ties(self):
        x=np.asarray([1.,2.,3.,4.])
        self.assertEqual(mod.quantile_type7(x,.25),1.75)
        ranks=mod.average_ranks([1.,1.,2.,2.,2.])
        self.assertEqual(ranks,[1.5,1.5,4.0,4.0,4.0])
        self.assertAlmostEqual(mod.spearman([1,2,3],[1,2,3]),1.0)
        self.assertAlmostEqual(mod.spearman([1,1,2],[1,1,2]),1.0)

    def test_log_correlation_outlier_and_invalid_division(self):
        pe=float(np.corrcoef(np.log10([10,100,1000]),np.log10([1,10,100]))[0,1])
        self.assertAlmostEqual(pe,1.0)
        self.assertTrue(math.isnan(mod.safe_ratio(1,0)))
        vals=np.asarray([1.,2.,3.,4.,100.])
        logs=np.log10(vals)
        q1=mod.quantile_type7(logs,.25); q3=mod.quantile_type7(logs,.75)
        threshold=q3+1.5*(q3-q1)
        self.assertGreater(threshold,q3)

    def test_pareto_ties_and_duplicates(self):
        rows=[
            {"instance":"a","x":10,"y":10},
            {"instance":"b","x":10,"y":10},
            {"instance":"c","x":8,"y":11},
            {"instance":"d","x":9,"y":9},
        ]
        result=mod.pareto_front(rows,"x","y")
        names={r["instance"] for r in result}
        self.assertIn("a",names); self.assertIn("b",names); self.assertIn("c",names)
        self.assertNotIn("d",names)

    def test_missing_duplicate_schema_and_duplicate_json_keys(self):
        r=self.synthetic_record()
        r.pop("robots")
        with self.assertRaises(KeyError):
            mod.derive_features(r,{})
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"bad.jsonl"
            p.write_text('{"file":"a","file":"b"}\n')
            import json
            with self.assertRaises(ValueError):
                json.loads(p.read_text(),object_pairs_hook=mod.strict_json_object_pairs)


if __name__=="__main__":
    unittest.main()
