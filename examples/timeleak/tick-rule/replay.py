# Copyright (c) 2026 Pouria Jamali. SPDX-License-Identifier: MIT
from argparse import ArgumentParser
from datetime import date
from hashlib import sha256
import json
from pathlib import Path



def select_tick_rule(rules, day, cutoff, *, head_revision=None):
    # Trading-date intervals use TimeLeak's revision cutoff convention. Keep
    # fractional point units and the released micro-unit evidence separate.
    if head_revision is None:
        head_revision = len(rules)
    if not 1 <= cutoff <= head_revision:
        return None
    candidates = (rule for rule in rules if rule["revision"] <= cutoff
                  and rule["start"] <= day < rule["end"])
    return max(candidates, key=lambda rule: rule["revision"], default=None)


def evaluate(order, rules):
    if type(order["cutoff"]) is not int or type(order["price"]) is not int:
        raise ValueError("Cutoff and price require integer values")
    day = date.fromisoformat(order["tradeDate"])
    decision = "REVIEW" if order["working"] else "HOLD"
    selected = select_tick_rule(rules, day, order["cutoff"])
    if selected is None:
        reason = "REFERENCE_UNKNOWN"
    elif order["validatorRule"] != selected["id"]:
        reason = "RULE_VERSION_MISMATCH"
    elif order["working"]:
        reason = "WORKING_ORDER_REVIEW"
    else:
        on_tick = order["price"] % selected["tick"] == 0
        decision, reason = ("ACCEPT", "ON_TICK") if on_tick else ("REJECT", "OFF_TICK")
    digest = sha256(json.dumps({"order": order, "rule": selected},
                              sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return {"id": order["id"], "decision": decision, "reason": reason,
            "referenceRule": selected["id"] if selected else None,
            "tradeDate": day.isoformat(), "validatorRule": order["validatorRule"],
            "cutoff": order["cutoff"], "evidenceSha256": digest}


def main():
    parser = ArgumentParser(description="Offline SER-9834 order-grid replay")
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--expect", type=Path)
    args = parser.parse_args()
    data = json.loads(args.fixture.read_bytes())
    if data["product"] != "CBOT ZN calendar spread" or data["unitsPerPoint"] != 256:
        raise ValueError("Unsupported product or scale")
    rules = [{**rule, "start": date.fromisoformat(rule["start"]),
              "end": date.fromisoformat(rule["end"])} for rule in data["rules"]]
    if ([r["revision"] for r in rules] != list(range(1, len(rules) + 1))
        or len({r["id"] for r in rules}) != len(rules)
        or any(type(r["tick"]) is not int or r["tick"] < 1
               or r["start"] >= r["end"] for r in rules)):
        raise ValueError("Invalid rule revisions, tick or interval")
    history = [evaluate(order, rules) for order in data["orders"]]
    historical_orders = [order for order in data["orders"] if order["cutoff"] <= 2]
    before = [evaluate(order, rules[:2]) for order in historical_orders]
    after = [evaluate(order, rules) for order in historical_orders]
    stable = before == after
    if args.expect:
        observed = [[r[k] for k in ("id", "decision", "reason", "referenceRule")] for r in history]
        if not stable or observed != json.loads(args.expect.read_bytes()):
            parser.exit(1, "Replay did not meet the written expectations.\n")
        unknown = evaluate({**historical_orders[0], "cutoff": 0}, rules)
        assert unknown["decision"] == "HOLD" and unknown["reason"] == "REFERENCE_UNKNOWN"
        misdated = evaluate({**historical_orders[0], "tradeDate": "2027-01-01"}, rules)
        assert misdated["decision"] == "HOLD" and misdated["reason"] == "REFERENCE_UNKNOWN"
    print(json.dumps({"product": data["product"], "unitsPerPoint": 256,
                      "decisions": history, "historicalReplayUnchanged": stable}, indent=2))


if __name__ == "__main__":
    main()
