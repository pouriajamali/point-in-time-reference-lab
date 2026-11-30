"""Bounded comparison of supplied native CLI captures. Never executes a command.

Wire expectations come from the literal corpus and the pinned reference-v1
contract. Matching bytes cannot authenticate a producer or admit a native lane.
"""
from __future__ import annotations

from pathlib import Path

import tl_oracle
from tl_common import (BASE_COMMIT, JSON_CAP, canonical, digest, fields, fresh_output,
                       integer, need, normalize_time, parse_json, read_bytes,
                       recheck, sha, text, write_json)

HEAD_CONVENTION = "Committed local revision; observedAt is receipt metadata, never external publication/commit time."
FRAME_CAP = 32768
MAX_STEPS = 128


def _receipt(row: dict) -> dict:
    return {"operationId": row["operationId"], "knowledgeRevision": str(row["revision"]),
            "instrument": "SYNTH", "effectiveFrom": normalize_time(row["effectiveFrom"]),
            "effectiveTo": normalize_time(row["effectiveTo"]), "tickSizeMicros": str(row["tickSizeMicros"]),
            "contractMultiplierMicros": str(row["contractMultiplierMicros"]),
            "observedAt": normalize_time(row["observedAt"]), "sourceLabel": row["sourceLabel"]}


def plan(corpus: dict, corpus_sha256: str) -> dict:
    """Fresh isolated SYNTH store, sequential commits/replay, then immutable reads.

Existing corpus historyCases also contain fabricated malformed pages. They are
oracle controls, not actual CLI requests. This plan instead requests real pages
through its own committed head and compares every original receipt.
"""
    digest(corpus_sha256)
    need(tl_oracle.evaluate(corpus)["status"] == "PASS", "CORPUS_LITERAL_MISMATCH")
    rows = corpus["corrections"]
    need(len(rows) <= 32 and len(corpus["queries"]) <= 64, "CAPTURE_PLAN_BOUND")
    receipts = [_receipt(row) for row in rows]
    steps = []

    def add(step_id, command, arguments, expected, exit_code=0, body=None):
        request = {"command": command, "argumentsAfterUrl": arguments, "correctionInput": body}
        steps.append({"stepId": step_id, "request": request, "requestSha256": sha(canonical(request)),
                      "expectedExitCode": exit_code, "expectedStdout": expected})

    def head(revision):
        return {"instrument": "SYNTH", "headRevision": str(revision), "knowledgeConvention": HEAD_CONVENTION}

    add("head-empty", "head", [], head(0))
    wire = tl_oracle.native_contract_vectors(corpus)["corrections"]
    for row, body, receipt in zip(rows, wire, receipts):
        add("ingest-"+str(row["revision"]), "ingest", [],
            {"status": "CORRECTION_COMMITTED", "operationId": row["operationId"], "receipt": receipt}, body=body)
    add("replay-first", "ingest", [], {"status": "REPLAY", "operationId": rows[0]["operationId"], "receipt": receipts[0]}, body=wire[0])
    add("head-final", "head", [], head(len(rows)))
    by_id = {row["operationId"]: row for row in rows}
    for query in corpus["queries"]:
        expected = query["expected"]
        cutoff = query["knownThroughRevision"]
        at = normalize_time(query["effectiveAt"])
        if expected["status"] == "DENIED":
            local = not 1 <= cutoff <= 4096
            response = {"status": "FAILED_CLOSED" if local else "DENIED", "error": "ArgumentException"}
            add("query-"+query["caseId"], "query", [at, str(cutoff)], response, 2 if local else 3)
            continue
        value = None
        if expected["status"] == "KNOWN":
            origin = by_id[expected["operationId"]]
            value = {"tickSizeMicros": str(expected["tickSizeMicros"]),
                     "contractMultiplierMicros": str(origin["contractMultiplierMicros"]),
                     "valueOperationId": origin["operationId"], "originKnowledgeRevision": str(origin["revision"]),
                     "sourceLabel": origin["sourceLabel"], "originObservedAt": normalize_time(origin["observedAt"])}
        add("query-"+query["caseId"], "query", [at, str(cutoff)],
            {"status": expected["status"], "instrument": "SYNTH", "effectiveAt": at,
             "knownThroughRevision": str(cutoff), "value": value})
    # Include the empty-at-head page and a real second page for a >16-row corpus.
    for after in sorted(set([0, *range(16, len(rows), 16), len(rows)])):
        add("history-"+str(after), "history", [str(after)],
            {"headRevision": str(len(rows)), "entries": receipts[after:after+16]})
    add("history-future", "history", [str(len(rows)+1)], {"status": "DENIED", "error": "ArgumentException"}, 3)
    need(len(steps) <= MAX_STEPS, "CAPTURE_PLAN_BOUND")
    return {"schema": "timeleak.native-capture-plan/v1", "baselineCommit": BASE_COMMIT,
            "corpusSha256": corpus_sha256, "contract": "reference-v1", "steps": steps,
            "precondition": "Fresh isolated empty SYNTH store; sequential steps; no concurrent writers. Use only an admitted native lane.",
            "nativeExecution": "NOT_RUN", "publicationMetadata": [
                {"operationId": r["operationId"], "publicationAt": r["publicationAt"]} for r in rows]}


def validate_capture(capture: dict) -> dict:
    fields(capture, "schema baselineCommit planSha256 producer steps")
    need(capture["schema"] == "timeleak.native-capture/v1", "CAPTURE_VERSION")
    need(capture["baselineCommit"] == BASE_COMMIT, "CAPTURE_BASELINE")
    digest(capture["planSha256"])
    producer = fields(capture["producer"], "kind label")
    need(producer["kind"] in ("SYNTHETIC_CONTROL", "EXTERNAL_CAPTURE"), "CAPTURE_PRODUCER_KIND")
    text(producer["label"], 128)
    need(type(capture["steps"]) is list and 1 <= len(capture["steps"]) <= MAX_STEPS, "CAPTURE_STEP_BOUND")
    for step in capture["steps"]:
        fields(step, "stepId requestSha256 exitCode stdout stderr")
        text(step["stepId"], 96)
        digest(step["requestSha256"])
        integer(step["exitCode"], 0, 255)
        for key in ("stdout", "stderr"):
            value = step[key]
            need(type(value) is str, "CAPTURE_FRAME_TYPE")
            # parse_json rejects lone surrogates before this for file input.
            need(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), "CAPTURE_FRAME_SURROGATE")
            need(len(value.encode("utf-8")) <= FRAME_CAP, "CAPTURE_FRAME_CAP")
    return capture


def _differences(expected, actual, path="$") -> list[str]:
    """Only bounded field paths, never duplicate an untrusted stdout in a report."""
    if type(expected) is not type(actual):
        return [path]
    if type(expected) is dict:
        result = [path+"."+key[:64]+("..." if len(key) > 64 else "")
                  for key in sorted(set(expected) ^ set(actual))[:32]]
        for key in sorted(set(expected) & set(actual)):
            if len(result) >= 32:
                break
            result.extend(_differences(expected[key], actual[key], path+"."+key))
        return result[:32]
    if type(expected) is list:
        if len(expected) != len(actual):
            return [path+".length"]
        result = []
        for index, (left, right) in enumerate(zip(expected, actual)):
            result.extend(_differences(left, right, path+"["+str(index)+"]"))
            if len(result) >= 32:
                break
        return result[:32]
    return [] if expected == actual else [path]


def compare(corpus: dict, corpus_sha256: str, capture: dict) -> dict:
    expected = plan(corpus, corpus_sha256)
    validate_capture(capture)
    plan_hash = sha(canonical(expected))
    need(capture["planSha256"] == plan_hash, "CAPTURE_PLAN_DIGEST")
    steps = expected["steps"]
    need([s["stepId"] for s in capture["steps"]] == [s["stepId"] for s in steps], "CAPTURE_STEP_SEQUENCE")
    results = []
    for wanted, actual in zip(steps, capture["steps"]):
        need(wanted["requestSha256"] == actual["requestSha256"], "CAPTURE_REQUEST_BINDING")
        differences = []
        if wanted["expectedExitCode"] != actual["exitCode"]:
            differences.append("exitCode")
        if actual["stderr"] != "":
            differences.append("stderr")
        try:
            response = parse_json(actual["stdout"].encode("utf-8"), FRAME_CAP)
            differences.extend(_differences(wanted["expectedStdout"], response))
        except ValueError:
            differences.append("stdout.invalidJson")
        results.append({"stepId": wanted["stepId"], "status": "MISMATCH" if differences else "MATCH",
                        "differencePaths": differences[:32]})
    return {"schema": "timeleak.native-comparison/v1", "status": "MATCH" if all(r["status"] == "MATCH" for r in results) else "MISMATCH",
            "baselineCommit": BASE_COMMIT, "corpusSha256": corpus_sha256, "planSha256": plan_hash,
            "producerAssertion": capture["producer"], "producerAuthentication": "UNVERIFIED",
            "nativeExecution": "NOT_RUN_BY_THIS_TOOL", "nativeGate": "NOT_SATISFIED_BY_CAPTURE_COMPARISON",
            "stepCount": len(results), "results": results,
            "scope": "Supplied CLI frames compared with literal expectations; no native process, host admission, concurrency, crash/retry or real source-publication proof."}


def export_plan(corpus_path: Path, out: Path) -> dict:
    raw = read_bytes(corpus_path)
    value = plan(parse_json(raw), sha(raw))
    out = fresh_output(out, (corpus_path,))
    recheck(corpus_path, sha(raw))
    write_json(out/"capture-plan.json", value)
    return {"status": "PLAN_EXPORTED", "planSha256": sha(canonical(value)), "stepCount": len(value["steps"]),
            "nativeExecution": "NOT_RUN", "out": str(out)}


def compare_files(corpus_path: Path, capture_path: Path, out: Path) -> dict:
    from tl_common import HERE
    from tl_evidence import code_inventory
    inventory = code_inventory()
    raw = read_bytes(corpus_path)
    capture_raw = read_bytes(capture_path, JSON_CAP)
    result = compare(parse_json(raw), sha(raw), parse_json(capture_raw))
    result["captureSha256"] = sha(capture_raw)
    result["comparisonCode"] = {"files": inventory, "bundleSha256": sha(canonical(inventory))}
    out = fresh_output(out, (corpus_path, capture_path))
    recheck(corpus_path, sha(raw))
    recheck(capture_path, sha(capture_raw))
    for item in inventory:
        recheck(HERE/item["path"], item["sha256"], 256*1024)
    write_json(out/"comparison.json", result)
    return result
