"""Strict validation tests for version-2 census records."""

import copy
import unittest

from tools.instance_census.geometry import derive_geometry
from tools.instance_census.records import (
    RecordError,
    build_record,
    dumps_jsonl,
    loads_jsonl,
    validate_record,
)


def _record():
    geometry = derive_geometry(
        {(0, 0), (1, 0)},
        {(0, 0), (1, 0)},
    )
    return build_record(
        file_name="synthetic.instance.json",
        instance_uid="synthetic",
        source_sha256="a" * 64,
        source_size_bytes=128,
        robots=2,
        geometry=geometry,
    )


class InstanceCensusRecordTests(unittest.TestCase):
    def test_valid_record_round_trip(self):
        record = _record()
        encoded = dumps_jsonl([record])
        decoded = loads_jsonl(encoded)
        self.assertEqual(decoded, [record])
        self.assertTrue(encoded.endswith("\n"))
        self.assertEqual(record["schema_version"], 2)
        self.assertEqual(record["geometry"]["I_per_robot"], 4)
        self.assertEqual(record["geometry"]["I_coverage_total"], 8)
        self.assertEqual(
            record["model"]["general_integer"]["constraints_by_family"][
                "root_supply_definition"
            ],
            {"rows": 2, "nonzeros": 8},
        )

    def test_schema_version_missing_and_unknown_fields_are_rejected(self):
        record = _record()
        unsupported = copy.deepcopy(record)
        unsupported["schema_version"] = 3
        with self.assertRaisesRegex(RecordError, "unsupported schema_version"):
            validate_record(unsupported)

        missing = copy.deepcopy(record)
        del missing["instance_uid"]
        with self.assertRaisesRegex(RecordError, "missing=.*instance_uid"):
            validate_record(missing)

        unknown = copy.deepcopy(record)
        unknown["unexpected"] = 1
        with self.assertRaisesRegex(RecordError, "unknown=.*unexpected"):
            validate_record(unknown)

    def test_strict_integer_domains_reject_booleans_floats_and_negatives(self):
        for field, value in (
            ("robots", True),
            ("robots", 1.0),
            ("robots", 0),
            ("source_size", -1),
            ("model_count", True),
        ):
            record = copy.deepcopy(_record())
            if field == "source_size":
                record["source"]["size_bytes"] = value
            elif field == "model_count":
                record["model"]["general_integer"]["variables"]["binary"] = value
            else:
                record["robots"] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises(RecordError):
                    validate_record(record)

    def test_bad_source_hash_and_path_are_rejected(self):
        record = copy.deepcopy(_record())
        record["source"]["sha256"] = "g" * 64
        with self.assertRaisesRegex(RecordError, "sha256"):
            validate_record(record)

        record = copy.deepcopy(_record())
        record["source"]["relative_path"] = "../synthetic.instance.json"
        with self.assertRaisesRegex(RecordError, "relative_path"):
            validate_record(record)

    def test_geometry_and_model_count_mismatches_are_rejected(self):
        record = copy.deepcopy(_record())
        record["geometry"]["Nx"] += 1
        with self.assertRaisesRegex(RecordError, "Nx"):
            validate_record(record)

        record = copy.deepcopy(_record())
        record["model"]["binary_encoded"]["total_nonzeros"] += 1
        with self.assertRaisesRegex(RecordError, "fresh A1 calculation"):
            validate_record(record)

        record = copy.deepcopy(_record())
        record["model"]["general_integer"]["constraints_by_family"][
            "root_selection"
        ]["rows"] = True
        with self.assertRaisesRegex(RecordError, "must be an integer"):
            validate_record(record)

    def test_jsonl_rejects_malformed_blank_duplicate_and_empty_records(self):
        valid_line = dumps_jsonl([_record()])
        with self.assertRaisesRegex(RecordError, "malformed|Expecting"):
            loads_jsonl("{bad json}\n")
        with self.assertRaisesRegex(RecordError, "blank JSONL"):
            loads_jsonl(valid_line + "\n")
        with self.assertRaisesRegex(RecordError, "duplicate instance filenames"):
            dumps_jsonl([_record(), _record()])
        with self.assertRaisesRegex(RecordError, "empty record set"):
            dumps_jsonl([])
        with self.assertRaisesRegex(RecordError, "duplicate JSON object key"):
            from tools.instance_census.records import parse_json

            parse_json('{"x":1,"x":2}', "test")


if __name__ == "__main__":
    unittest.main()
