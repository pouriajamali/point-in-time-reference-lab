# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from compare import compare


HERE = Path(__file__).resolve().parent


def load(name):
    return json.loads((HERE / name).read_bytes())


def run(script, *args):
    return subprocess.run([sys.executable, "-B", str(HERE / script), *map(str, args)],
                          capture_output=True, check=False)


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.fixture = load("comparison-fixture.json")
        self.expected = load("comparison-expected.json")

    def test_literal_changes_and_independent_snapshot_hashes(self):
        report = compare(self.fixture, 2, 3)
        for key in ("queryCount", "unchangedCount", "changes"):
            self.assertEqual(report[key], self.expected[key])

        # The oracle uses a handwritten mapping for every query. It never
        # applies the implementation's date predicates or revision selection.
        rules = {rule["id"]: rule for rule in self.fixture["rules"]}
        for index, label in enumerate(("before", "after")):
            rows = []
            for query in sorted(self.fixture["queries"], key=lambda row: row["id"]):
                expected_id = self.expected["snapshotRuleByQuery"][query["id"]][index]
                rows.append(dict(query, rule=rules.get(expected_id)))
            expected_bytes = json.dumps({"rows": rows, "unitsPerPoint": 256},
                                        sort_keys=True, separators=(",", ":")).encode() + b"\n"
            self.assertEqual(report[label + "SnapshotSha256"], sha256(expected_bytes).hexdigest())

    def test_historical_replay_with_and_without_late_receipt(self):
        old_ledger = dict(self.fixture, rules=self.fixture["rules"][:2])
        self.assertEqual(compare(old_ledger, 2, 2), compare(self.fixture, 2, 2))
        report = compare(self.fixture, 2, 3)
        self.assertEqual(compare(old_ledger, 2, 2)["beforeSnapshotSha256"],
                         report["beforeSnapshotSha256"])
        self.assertNotEqual(report["beforeSnapshotSha256"], report["afterSnapshotSha256"])

    def test_empty_comparison_even_when_cutoffs_differ(self):
        fixture = dict(self.fixture, queries=[])
        report = compare(fixture, 2, 3)
        self.assertEqual((report["queryCount"], report["unchangedCount"], report["changes"]),
                         (0, 0, []))
        self.assertEqual(report["beforeSnapshotSha256"], report["afterSnapshotSha256"])

    def test_equal_cutoffs_and_queries_outside_correction(self):
        self.assertEqual(compare(self.fixture, 3, 3)["changes"], [])
        queries = [q for q in self.fixture["queries"] if q["id"] in
                   {"before-start", "no-rule", "on-end", "other-symbol"}]
        report = compare(dict(self.fixture, queries=queries), 2, 3)
        self.assertEqual((report["unchangedCount"], report["changes"]), (4, []))
        self.assertEqual(report["beforeSnapshotSha256"], report["afterSnapshotSha256"])

    def test_leftmost_cutoff_and_new_coverage(self):
        report = compare(self.fixture, 0, 1)
        self.assertEqual([r["id"] for r in report["changes"]],
                         ["before-start", "last-covered-day", "on-end", "on-start"])
        for row in report["changes"]:
            self.assertIsNone(row["before"])
            self.assertEqual((row["after"]["id"], row["after"]["tick"]), ("alpha-original", 2))

    def test_latest_correction_with_same_tick_changes_provenance(self):
        self.fixture["rules"].append({
            **self.fixture["rules"][-1], "id": "alpha-followup", "revision": 4,
            "corrects": "alpha-correction", "sourceReceipt": "synthetic-receipt-004",
        })
        report = compare(self.fixture, 3, 4)
        self.assertEqual([r["id"] for r in report["changes"]], ["last-covered-day", "on-start"])
        for row in report["changes"]:
            self.assertIs(row["tickChanged"], False)
            self.assertEqual(row["before"]["id"], "alpha-correction")
            self.assertEqual(row["after"]["corrects"], "alpha-correction")
            self.assertEqual(row["after"]["sourceReceipt"], "synthetic-receipt-004")

    def test_reverse_query_order_is_deterministic(self):
        reverse = dict(self.fixture, queries=list(reversed(self.fixture["queries"])))
        self.assertEqual(compare(reverse, 2, 3), compare(self.fixture, 2, 3))

    def test_invalid_cutoffs(self):
        for cutoffs in ((3, 2), (-1, 3), (2, 4), (True, 3), (2, 3.0)):
            with self.subTest(cutoffs=cutoffs), self.assertRaises(ValueError):
                compare(self.fixture, *cutoffs)

    def test_invalid_fixtures(self):
        for source, index, patch in (
            ("rules", 2, {"corrects": "beta-original"}),
            ("rules", 2, {"corrects": "missing"}),
            ("rules", 2, {"corrects": "alpha-correction"}),
            ("rules", 2, {"corrects": None}),
            ("rules", 2, {"start": "2023-12-31"}),
            ("rules", 2, {"end": "2024-01-15"}),
            ("rules", 2, {"id": "alpha-original"}),
            ("rules", 0, {"revision": True}),
            ("rules", 2, {"revision": 4}),
            ("rules", 2, {"tick": 0}),
            ("rules", 2, {"tick": 1.0}),
            ("rules", 2, {"sourceReceipt": "  "}),
            ("queries", 0, {"tradeDate": "2024-02-30"}),
            ("queries", 0, {"tradeDate": "20240120"}),
            ("queries", 0, {"tradeDate": True}),
            ("queries", 0, {"id": "on-start"}),
        ):
            with self.subTest(source=source, patch=patch), self.assertRaises(ValueError):
                fixture = deepcopy(self.fixture)
                fixture[source][index].update(patch)
                compare(fixture, 2, 3)

    def test_cli_json_and_bad_bytes(self):
        fixture = HERE / "comparison-fixture.json"
        first = run("compare.py", fixture, "--before", 2, "--after", 3)
        self.assertEqual((first.returncode, first.stderr), (0, b""))
        self.assertEqual(json.loads(first.stdout), compare(self.fixture, 2, 3))
        self.assertEqual(first.stdout, run("compare.py", fixture, "--before", 2, "--after", 3).stdout)
        with tempfile.TemporaryDirectory() as directory:
            invalid = Path(directory) / "invalid.json"
            for raw in (b'{"rules":[],"rules":[]}', b'\xff', b'NaN', b'{' * 1_048_577):
                with self.subTest(size=len(raw)):
                    invalid.write_bytes(raw)
                    result = run("compare.py", invalid, "--before", 2, "--after", 3)
                    self.assertEqual((result.returncode, result.stdout), (2, b""))
                    self.assertIn(b"Invalid comparison input", result.stderr)

    def test_legacy_t2_decisions(self):
        prior = run("replay.py", HERE / "fixture.json", "--expect", HERE / "expected.json")
        self.assertEqual((prior.returncode, prior.stderr), (0, b""))
        result = json.loads(prior.stdout)
        self.assertTrue(result["historicalReplayUnchanged"])
        self.assertEqual([[row[key] for key in ("id", "decision", "reason", "referenceRule")]
                          for row in result["decisions"]], load("expected.json"))


if __name__ == "__main__":
    unittest.main()
