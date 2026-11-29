import csv
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class ProtocolTests(unittest.TestCase):
    def load_matrix(self):
        with (ROOT/"A5-03-EXPERIMENT-MATRIX.tsv").open() as f:
            return list(csv.DictReader(f,dialect="excel-tab"))
    def test_tier0_exact(self):
        expected={
            "fry33203_11k_1p4.instance.json","ics39603_9468_1l5.instance.json",
            "pjh17845_13k_1s4.instance.json","xia16928_10k_1p4.instance.json",
            "xib32892_14k_1s4.instance.json"}
        matrix=self.load_matrix()
        self.assertEqual({r["instance"] for r in matrix},expected)
        self.assertEqual(len(matrix),20)
    def test_no_duplicate_cells(self):
        matrix=self.load_matrix()
        keys={(r["instance"],r["formulation"],r["experiment_stage"]) for r in matrix}
        self.assertEqual(len(keys),len(matrix))
    def test_repetition_and_seeds(self):
        matrix=self.load_matrix()
        for r in matrix:
            self.assertEqual(r["thread_count"],"1")
            self.assertEqual(r["time_limit_seconds"],"300")
            self.assertEqual(r["deterministic_seed"],"20261129")
            self.assertEqual(r["stochastic_seeds"],"101;211;307;401;503")
    def test_memory_cap_formula(self):
        budget=json.loads((ROOT/"A5-03-RESOURCE-BUDGET.json").read_text())
        physical=17179869184
        available=budget["available_memory_at_start_bytes"]
        expected=min(int(.50*physical),int(.75*available))
        self.assertEqual(budget["memory_cap_at_inspection_bytes"],expected)
    def test_h3_h6_separation(self):
        h=json.loads((ROOT/"A5-03-RUN-MANIFEST.json").read_text())
        self.assertEqual(h["matched_pair_counts"]["MP-B"],0)
        text=(ROOT/"A5-03-FORMULATION-EQUIVALENCE-REVIEW.md").read_text()
        self.assertIn("NOT ESTABLISHED",text)
    def test_source_hashes(self):
        source=__import__("hashlib").sha256
        rm=json.loads((ROOT/"A5-03-RUN-MANIFEST.json").read_text())
        self.assertEqual(len(rm["a4_records_sha256"]),64)
        self.assertEqual(len(rm["a4_manifest_sha256"]),64)

if __name__=="__main__":
    unittest.main()
