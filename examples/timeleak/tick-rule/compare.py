# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
"""Compare effective tick rules over one synthetic, append-only ledger."""

from argparse import ArgumentParser
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from replay import select_tick_rule


INPUT_SCHEMA = "timeleak.tick-rule-comparison-input/v1"
REPORT_SCHEMA = "timeleak.tick-rule-comparison/v1"
MAX_BYTES = 1_048_576
MAX_ROWS = 1_000
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(row, names, label):
    require(isinstance(row, dict) and row.keys() == set(names.split()),
            f"{label} fields are invalid")


def integer(value, low, high, label):
    require(type(value) is int and low <= value <= high, f"{label} is out of range")


def identifier(value, label):
    require(isinstance(value, str) and IDENTIFIER.fullmatch(value), f"{label} is invalid")


def trade_date(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value),
            "Trade dates require YYYY-MM-DD")
    return date.fromisoformat(value)


def unique_pairs(pairs):
    row = {}
    for name, value in pairs:
        require(name not in row, "Duplicate JSON field")
        row[name] = value
    return row


def reject_constant(_):
    raise ValueError("Non-finite JSON number")


def read_fixture(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "Input exceeds 1 MiB")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs,
                      parse_constant=reject_constant)


def validate_fixture(fixture):
    fields(fixture, "schema unitsPerPoint rules queries", "Input")
    require(fixture["schema"] == INPUT_SCHEMA, "Unsupported input schema")
    integer(fixture["unitsPerPoint"], 1, 2**31 - 1, "unitsPerPoint")
    for key in ("rules", "queries"):
        require(isinstance(fixture[key], list) and len(fixture[key]) <= MAX_ROWS,
                f"{key} requires an array of at most {MAX_ROWS} rows")

    by_symbol = defaultdict(list)
    by_id = {}
    for revision, rule in enumerate(fixture["rules"], 1):
        fields(rule, "id revision symbol start end tick sourceReceipt corrects", "Rule")
        for key in ("id", "symbol", "sourceReceipt"):
            identifier(rule[key], key)
        integer(rule["revision"], revision, revision, "Revision")
        integer(rule["tick"], 1, 2**31 - 1, "Tick")
        require(rule["id"] not in by_id, "Duplicate rule id")
        start, end = trade_date(rule["start"]), trade_date(rule["end"])
        require(start < end, "Rule interval must be nonempty")
        corrects = rule["corrects"]
        if corrects is not None:
            identifier(corrects, "Corrected rule id")
            prior = by_id.get(corrects)
            require(prior is not None and prior["symbol"] == rule["symbol"]
                    and prior["start"] <= start < end <= prior["end"],
                    "Correction must reference an earlier covering rule for this symbol")
        else:
            require(not any(start < prior["end"] and prior["start"] < end
                            for prior in by_symbol[rule["symbol"]]),
                    "An overlapping rule needs an explicit correction reference")
        normalized = {**rule, "start": start, "end": end}
        by_id[rule["id"]] = normalized
        by_symbol[rule["symbol"]].append(normalized)

    query_ids = set()
    for query in fixture["queries"]:
        fields(query, "id symbol tradeDate", "Query")
        identifier(query["id"], "Query id")
        identifier(query["symbol"], "Query symbol")
        trade_date(query["tradeDate"])
        require(query["id"] not in query_ids, "Duplicate query id")
        query_ids.add(query["id"])
    return by_symbol


def snapshot(queries, by_symbol, cutoff, head_revision):
    rows = []
    for query in queries:
        selected = select_tick_rule(by_symbol.get(query["symbol"], ()),
                                    trade_date(query["tradeDate"]), cutoff,
                                    head_revision=head_revision)
        rule = None
        if selected is not None:
            rule = {**selected, "start": selected["start"].isoformat(),
                    "end": selected["end"].isoformat()}
        rows.append({**query, "rule": rule})
    return rows


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("ascii")


def snapshot_hash(units_per_point, rows):
    return sha256(canonical({"unitsPerPoint": units_per_point, "rows": rows})).hexdigest()


def compare(fixture, before_cutoff, after_cutoff):
    by_symbol = validate_fixture(fixture)
    head = len(fixture["rules"])
    integer(before_cutoff, 0, head, "Before cutoff")
    integer(after_cutoff, before_cutoff, head, "After cutoff")
    queries = sorted(fixture["queries"], key=lambda query: query["id"])
    before = snapshot(queries, by_symbol, before_cutoff, head)
    after = snapshot(queries, by_symbol, after_cutoff, head)
    changes = []
    for old, new in zip(before, after, strict=True):
        old_rule, new_rule = old["rule"], new["rule"]
        if old_rule == new_rule:
            continue
        changes.append({
            "id": new["id"], "symbol": new["symbol"], "tradeDate": new["tradeDate"],
            "before": old_rule, "after": new_rule,
            "tickChanged": old_rule is None or new_rule["tick"] != old_rule["tick"],
        })
    units = fixture["unitsPerPoint"]
    return {
        "schema": REPORT_SCHEMA, "unitsPerPoint": units,
        "beforeCutoff": before_cutoff, "afterCutoff": after_cutoff,
        "beforeSnapshotSha256": snapshot_hash(units, before),
        "afterSnapshotSha256": snapshot_hash(units, after),
        "queryCount": len(queries), "unchangedCount": len(queries) - len(changes),
        "changes": changes,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--before", required=True, type=int, help="old inclusive knowledge revision")
    parser.add_argument("--after", required=True, type=int, help="new inclusive knowledge revision")
    args = parser.parse_args()
    try:
        report = compare(read_fixture(args.fixture), args.before, args.after)
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(2, f"Invalid comparison input: {error}\n")
    sys.stdout.buffer.write(canonical(report))


if __name__ == "__main__":
    main()
