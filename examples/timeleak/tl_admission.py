"""CMP-05 synthetic chain profile and offline adapters; no native gate execution."""
from __future__ import annotations

import hashlib
from pathlib import Path

from tl_common import (DATA_CAP, MAX_ROWS, ROW_CAP, Problem, asset, canonical, digest, fields,
                       fresh_output, identity, instant, integer, need, no_links, parse_json,
                       read_bytes, recheck, sha, text, write_json, write_new)

ROW_FIELDS = "recordId ingestRevision supersedes blockHeight blockHash parentHash effectiveAt observedAt publicationAt valueTicks volumeLots"
PROFILE_FIELDS = "schema profileId synthetic network policyVersion asOf maxAgeSeconds expectedHeights reportedHeadHeight maxLagBlocks cutoffIngestRevision declaration"


def validate_profile(profile: dict) -> dict:
    fields(profile, PROFILE_FIELDS)
    need(profile["schema"] == "timeleak.profile/v1" and profile["profileId"] == "synthetic-chain-ticks/v1"
         and profile["synthetic"] is True and profile["network"] == "synthetic-only"
         and profile["policyVersion"] == "1.0.0", "PROFILE_UNSUPPORTED")
    instant(profile["asOf"], whole_seconds=True)
    integer(profile["maxAgeSeconds"], 0, 604800)
    integer(profile["maxLagBlocks"], 0, 4096)
    integer(profile["cutoffIngestRevision"], 1, 4096)
    if profile["reportedHeadHeight"] is not None:
        integer(profile["reportedHeadHeight"], 0, 10**9)
    heights = profile["expectedHeights"]
    if heights is not None:
        need(type(heights) is list and 1 <= len(heights) <= 1000, "GRID_COUNT")
        for height in heights:
            integer(height, 0, 10**9)
        need(heights == sorted(set(heights)), "GRID_ORDER_DUPLICATE")
    declaration = profile["declaration"]
    if declaration is not None:
        fields(declaration, "datasetSha256 provenance useLicense licenseStatement ownerLabel")
        digest(declaration["datasetSha256"])
        identity(declaration["ownerLabel"])
        text(declaration["licenseStatement"])
        need(declaration["provenance"] in ("allow", "deny", "unknown")
             and declaration["useLicense"] in ("allow", "deny", "unknown"), "DECLARATION_VALUE")
    return profile


def _row(row: dict) -> dict:
    fields(row, ROW_FIELDS)
    identity(row["recordId"])
    integer(row["ingestRevision"], 1, 4096)
    if row["supersedes"] is not None:
        identity(row["supersedes"])
    integer(row["blockHeight"], 0, 10**9)
    digest(row["blockHash"])
    digest(row["parentHash"])
    instant(row["effectiveAt"], whole_seconds=True)
    instant(row["observedAt"], whole_seconds=True)
    if row["publicationAt"] is not None:
        instant(row["publicationAt"], whole_seconds=True)
    integer(row["valueTicks"], 1, 10**9)
    integer(row["volumeLots"], 0, 10**9)
    return row


def scan(dataset: Path, profile: dict) -> dict:
    """Stream bounded physical records. Revisions are dataset metadata, not C# authority."""
    validate_profile(profile)
    dataset = Path(dataset).absolute()
    no_links(dataset)
    before = dataset.stat()
    need(dataset.is_file() and before.st_size <= DATA_CAP, "DATA_BYTES")
    seen = set()
    latest_all = {}
    selected = {}
    accepted = []
    quarantine = []
    offset = 0
    revision = 0
    hasher = hashlib.sha256()
    with dataset.open("rb") as stream:
        while True:
            raw = stream.readline(ROW_CAP + 2)
            if not raw:
                break
            line_number = len(accepted) + len(quarantine) + 1
            need(line_number <= MAX_ROWS, "DATA_ROWS")
            total = len(raw)
            terminated = raw.endswith(b"\n")
            row_hash = hashlib.sha256()
            row_hash.update(raw[:-1] if raw.endswith(b"\n") else raw)
            hasher.update(raw)
            oversized = len(raw[:-1] if raw.endswith(b"\n") else raw) > ROW_CAP
            if not raw.endswith(b"\n") and len(raw) == ROW_CAP + 2:
                oversized = True
                while True:
                    tail = stream.readline(ROW_CAP + 2)
                    if not tail:
                        break
                    hasher.update(tail)
                    total += len(tail)
                    need(offset + total <= DATA_CAP, "DATA_BYTES")
                    row_hash.update(tail[:-1] if tail.endswith(b"\n") else tail)
                    if tail.endswith(b"\n"):
                        terminated = True
                        break
            need(offset + total <= DATA_CAP, "DATA_BYTES")
            try:
                need(not oversized, "ROW_BYTES")
                row = _row(parse_json(raw[:-1] if raw.endswith(b"\n") else raw, ROW_CAP))
                need(row["recordId"] not in seen, "RECORD_ID_DUPLICATE")
                need(row["ingestRevision"] > revision, "INGEST_ORDER_OR_DUPLICATE")
                previous = latest_all.get(row["blockHeight"])
                need((previous is None and row["supersedes"] is None)
                     or (previous is not None and row["supersedes"] == previous["recordId"]), "LINEAGE_NOT_CURRENT_PARENT")
                seen.add(row["recordId"])
                revision = row["ingestRevision"]
                latest_all[row["blockHeight"]] = row
                accepted.append({"line": line_number, "recordId": row["recordId"], "sha256": row_hash.hexdigest()})
                if row["ingestRevision"] <= profile["cutoffIngestRevision"]:
                    selected[row["blockHeight"]] = row
            except Problem as exc:
                quarantine.append({"line": line_number, "offset": offset, "byteLength": total - int(terminated),
                                   "rawSha256": row_hash.hexdigest(), "reason": exc.code})
            offset += total
    after = dataset.stat()
    need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
         == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "INPUT_CHANGED")
    need(offset > 0, "EMPTY_DATASET")
    rows = sorted(selected.values(), key=lambda row: row["blockHeight"])
    return {"dataSha256": hasher.hexdigest(), "bytes": offset, "acceptedVersions": accepted,
            "quarantine": quarantine, "selectedRows": rows,
            "selectedRevisionCount": len(rows), "totalPhysicalRows": len(accepted) + len(quarantine)}


def _axis(status: str, basis: str, reason: str) -> dict:
    return {"status": status, "basis": basis, "reason": reason}


def assess(dataset: Path, profile: dict, ack: bool = False) -> dict:
    data = scan(dataset, profile)
    rows = data["selectedRows"]
    quality = _axis("FAIL" if data["quarantine"] else "PASS", "SYNTHETIC_PROFILE_ROW_CHECKS",
                    "QUARANTINED_ROWS" if data["quarantine"] else "ROWS_VALID")
    expected = profile["expectedHeights"]
    heights = [row["blockHeight"] for row in rows]
    chain_bad = any(right["blockHeight"] == left["blockHeight"] + 1 and right["parentHash"] != left["blockHash"]
                    for left, right in zip(rows, rows[1:]))
    # An absent declaration cannot erase a contradiction in the selected rows.
    if chain_bad:
        coverage = _axis("FAIL", "DECLARED_HEIGHTS_ONLY", "REORG_OR_PARENT_MISMATCH")
    elif expected is None:
        coverage = _axis("UNKNOWN", "DECLARED_HEIGHTS_ONLY", "EXPECTED_HEIGHTS_UNKNOWN")
    elif heights != expected:
        coverage = _axis("FAIL", "DECLARED_HEIGHTS_ONLY", "HEIGHT_GRID_MISMATCH")
    else:
        coverage = _axis("PASS", "DECLARED_HEIGHTS_ONLY", "HEIGHT_GRID_AND_PARENT_MATCH")
    latest = max((row["observedAt"] for row in rows), default=None)
    age = None if latest is None else int((instant(profile["asOf"]) - instant(latest)).total_seconds())
    reported = profile["reportedHeadHeight"]
    lag = None if reported is None or not heights else reported - max(heights)
    if age is not None and (age < 0 or age > profile["maxAgeSeconds"]):
        freshness = _axis("FAIL", "DECLARED_ASOF_AND_HEAD_ONLY", "FUTURE_OBSERVATION" if age < 0 else "STALE_OBSERVATION")
    elif lag is not None and (lag < 0 or lag > profile["maxLagBlocks"]):
        freshness = _axis("FAIL", "DECLARED_ASOF_AND_HEAD_ONLY", "HEAD_BEHIND_DATA" if lag < 0 else "INDEXER_LAG")
    elif age is None or lag is None:
        freshness = _axis("UNKNOWN", "DECLARED_ASOF_AND_HEAD_ONLY", "OBSERVATION_OR_HEAD_UNKNOWN")
    else:
        freshness = _axis("PASS", "DECLARED_ASOF_AND_HEAD_ONLY", "WITHIN_DECLARED_LIMITS")
    declaration = profile["declaration"]
    binding = None if declaration is None else declaration["datasetSha256"] == data["dataSha256"]
    def declared(key):
        if declaration is None:
            return _axis("UNKNOWN", "NO_DECLARATION", "DECLARATION_ABSENT")
        if not binding:
            return _axis("UNKNOWN", "BINDING_MISMATCH", "DATASET_DIGEST_MISMATCH")
        if not ack:
            return _axis("UNKNOWN", "UNACKNOWLEDGED_OWNER_ASSERTION", "EXPLICIT_ACK_REQUIRED")
        value = declaration[key]
        return _axis({"allow": "PASS", "deny": "FAIL", "unknown": "UNKNOWN"}[value],
                     "OWNER_ASSERTION_ONLY", "OWNER_ASSERTION_" + value.upper())
    axes = {"rowQuality": quality, "coverage": coverage, "freshness": freshness,
            "provenance": declared("provenance"), "useLicense": declared("useLicense")}
    outcome = "REJECT" if binding is False or any(a["status"] == "FAIL" for a in axes.values()) else (
        "HOLD" if any(a["status"] == "UNKNOWN" for a in axes.values()) else "ADMIT")
    return {"schema": "timeleak.admission-report/v1", "profileVersion": "1.0.0", "outcome": outcome,
            "complete": True, "axes": axes, "dataSha256": data["dataSha256"], "profileSha256": sha(canonical(profile)),
            "declarationBinding": binding, "acknowledged": ack, "cutoffIngestRevision": profile["cutoffIngestRevision"],
            "freshnessContext": {"asOf": profile["asOf"], "latestObservedAt": latest, "ageSeconds": age,
                                 "reportedHeadHeight": reported, "lagBlocks": lag},
            "coverageContext": {"expectedHeights": expected, "selectedHeights": heights, "parentMismatch": chain_bad},
            "counts": {"physicalRows": data["totalPhysicalRows"], "acceptedVersions": len(data["acceptedVersions"]),
                       "quarantined": len(data["quarantine"]), "selected": len(rows)},
            "selectedRows": rows, "quarantine": data["quarantine"],
            "publicationUnknownCount": sum(row["publicationAt"] is None for row in rows),
            "unproven": ["legal-rights", "identity", "authenticity", "external-chain-completeness", "finality", "actual-source-freshness"],
            "nativeExecution": "NOT_RUN", "scope": "Synthetic offline policy; ingestRevision is not the native committed revision or publication time."}


def export_adapters(dataset: Path, profile: dict, out: Path, ack: bool) -> dict:
    report = assess(dataset, profile, ack)
    need(report["outcome"] == "ADMIT", "ADAPTER_REQUIRES_LOCAL_ADMIT")
    rows = report["selectedRows"]
    need(1 <= len(rows) <= 1000, "ADAPTER_ROW_BOUND")
    stamps = [row["effectiveAt"] for row in rows]
    need(stamps == sorted(set(stamps)), "ADAPTER_TIME_GRID_NOT_ONE_TO_ONE")
    def price(ticks):
        return f"{ticks // 100}.{ticks % 100:02}"
    csv = ("timestamp,open,high,low,close,volume\n" + "".join(
        f"{r['effectiveAt']},{price(r['valueTicks'])},{price(r['valueTicks'])},{price(r['valueTicks'])},{price(r['valueTicks'])},{r['volumeLots']}\n" for r in rows)).encode("ascii")
    policy = {"schema": "data-admission-policy-v1", "profile": "admission-ohlc-csv-v1", "purpose": "offline-analysis",
              "asOf": profile["asOf"], "maxAgeSeconds": profile["maxAgeSeconds"], "expectedTimestamps": stamps}
    # Upstream uses exact raw-byte hashes, not the semantic profile digest.
    policy_raw = canonical(policy)
    declaration = profile["declaration"]
    owner = {"schema": "owner-decision-v1", "datasetSha256": sha(csv), "policySha256": sha(policy_raw),
             "purpose": "offline-analysis", "ownerLabel": declaration["ownerLabel"], "evidenceRefs": ["SYNTHETIC_ONLY"],
             "provenance": declaration["provenance"], "useLicense": declaration["useLicense"]}
    integrity_rows = [{"source": "timeleak", "instrument": "SYNTH1", "epoch": "synthetic-v1",
                       "sequence": r["blockHeight"]+1, "timestamp": r["effectiveAt"],
                       "open": r["valueTicks"], "high": r["valueTicks"], "low": r["valueTicks"],
                       "close": r["valueTicks"], "volume": r["volumeLots"]} for r in rows]
    jsonl = b"".join(canonical(row) for row in integrity_rows)
    manifest = {"formatVersion": 1, "datasetId": "timeleak-synthetic-v1", "synthetic": True,
                "maxRecordBytes": 4096, "maxStreams": 1, "inputSha256": sha(jsonl)}
    bridge = {"schema": "timeleak.upstream-bridge/v1", "nativeExecution": "NOT_RUN", "inputSha256": report["dataSha256"],
              "profileSha256": report["profileSha256"], "localOutcome": report["outcome"],
              "admissionRepository": "pouriajamali/data-admission-gate", "admissionCommit": "f22412f75b6562b8054fe972c8a4e98f1864a299",
              "integrityRepository": "pouriajamali/market-data-integrity-lab", "integrityCommit": "94a3e6f5c58e1229245c589128c8dbd24f626633",
              "unitMapping": "Synthetic integer quote ticks with scale100 -> CSV two-decimal price; volume lots scale1. A1 retains integer ticks. No real asset convention implied.",
              "semanticBoundary": "CMP05 freshness uses observed receipt time and declared head lag. Admission CSV freshness uses effective timestamps; outcomes must not be equated. Neither adapter proves chain finality or rights.",
              "lineage": [{k: r[k] for k in ("recordId", "ingestRevision", "supersedes", "blockHeight", "blockHash", "publicationAt")} for r in rows],
              "artifacts": {"input.csv": sha(csv), "policy.json": sha(policy_raw), "owner-decision.json": sha(canonical(owner)),
                            "integrity-input.jsonl": sha(jsonl), "integrity-manifest.json": sha(canonical(manifest))}}
    out = fresh_output(out, (dataset,))
    native = out/"admission-bundle"
    native.mkdir()
    write_new(native/"input.csv", csv)
    write_new(native/"policy.json", policy_raw)
    write_json(native/"owner-decision.json", owner)
    write_new(out/"integrity-input.jsonl", jsonl)
    write_json(out/"integrity-manifest.json", manifest)
    recheck(dataset, report["dataSha256"], DATA_CAP)
    write_json(out/"bridge.json", bridge)
    return bridge
