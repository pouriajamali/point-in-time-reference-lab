"""Independent literal-event oracle for fixtures, NOT a temporal store/core."""
from __future__ import annotations

from tl_common import fields, identity, instant, integer, need, normalize_time


def validate_corpus(corpus: dict) -> dict:
    fields(corpus, "schema license source corrections queries historyCases")
    need(corpus["schema"] == "timeleak.temporal-corpus/v1" and corpus["source"] == "independently-authored-synthetic", "CORPUS_SCHEMA")
    need(corpus["license"] == "CC0-1.0", "CORPUS_LICENSE")
    need(type(corpus["corrections"]) is list and 1 <= len(corpus["corrections"]) <= 4096, "CORRECTION_COUNT")
    seen = set()
    for position, row in enumerate(corpus["corrections"], 1):
        fields(row, "revision operationId effectiveFrom effectiveTo tickSizeMicros contractMultiplierMicros observedAt publicationAt sourceLabel")
        need(integer(row["revision"], 1, 4096) == position, "FIXTURE_REVISION_SEQUENCE")
        need(identity(row["operationId"]) not in seen, "CORRECTION_ID_DUPLICATE")
        seen.add(row["operationId"])
        identity(row["sourceLabel"])
        need(instant(row["effectiveFrom"]) < instant(row["effectiveTo"]), "EFFECTIVE_INTERVAL")
        need(instant(row["effectiveFrom"]) < instant("2100-01-01T00:00:00Z")
             and instant(row["observedAt"]) < instant("2100-01-01T00:00:00Z"), "NATIVE_TIME_DOMAIN")
        integer(row["tickSizeMicros"], 1, 10**9)
        integer(row["contractMultiplierMicros"], 1, 10**9)
        instant(row["observedAt"])
        if row["publicationAt"] is not None:
            instant(row["publicationAt"])
    need(type(corpus["queries"]) is list and 1 <= len(corpus["queries"]) <= 4096, "QUERY_COUNT")
    ids = set()
    for query in corpus["queries"]:
        fields(query, "caseId effectiveAt knownThroughRevision expected")
        need(identity(query["caseId"]) not in ids, "CASE_ID_DUPLICATE")
        ids.add(query["caseId"])
        instant(query["effectiveAt"])
        need(instant(query["effectiveAt"]) < instant("2100-01-01T00:00:00Z"), "NATIVE_TIME_DOMAIN")
        integer(query["knownThroughRevision"], 0, 4097)
        fields(query["expected"], "status operationId tickSizeMicros publicationAt")
        expected = query["expected"]
        need(expected["status"] in ("KNOWN", "NOT_KNOWN", "DENIED"), "EXPECTED_STATUS")
        if expected["status"] == "KNOWN":
            identity(expected["operationId"])
            integer(expected["tickSizeMicros"], 1, 10**9)
            if expected["publicationAt"] is not None:
                instant(expected["publicationAt"])
        else:
            need(all(expected[key] is None for key in ("operationId", "tickSizeMicros", "publicationAt")), "EXPECTED_UNKNOWN_VALUE")
    need(type(corpus["historyCases"]) is list and len(corpus["historyCases"]) <= 128, "HISTORY_COUNT")
    for case in corpus["historyCases"]:
        fields(case, "caseId afterRevision headRevision returnedRevisions expected")
        identity(case["caseId"])
        need(case["expected"] in ("ACCEPT", "DENY"), "HISTORY_EXPECTATION")
        integer(case["afterRevision"], 0, 5000)
        integer(case["headRevision"], 0, 5000)
        need(type(case["returnedRevisions"]) is list and len(case["returnedRevisions"]) <= 18, "HISTORY_FIXTURE_COUNT")
        for revision in case["returnedRevisions"]:
            integer(revision, 0, 5000)
    return corpus


def point_from_events(corrections: list[dict], effective_at: str, cutoff: int) -> dict:
    """List/filter/max independent of the C# interval-splitting implementation."""
    if not 1 <= cutoff <= len(corrections):
        return {"status": "DENIED", "operationId": None, "tickSizeMicros": None, "publicationAt": None}
    at = instant(effective_at)
    candidates = [r for r in corrections if r["revision"] <= cutoff
                  and instant(r["effectiveFrom"]) <= at < instant(r["effectiveTo"])]
    if not candidates:
        return {"status": "NOT_KNOWN", "operationId": None, "tickSizeMicros": None, "publicationAt": None}
    latest = max(candidates, key=lambda row: row["revision"])
    return {"status": "KNOWN", "operationId": latest["operationId"],
            "tickSizeMicros": latest["tickSizeMicros"], "publicationAt": latest["publicationAt"]}


def history_expected(after: int, head: int) -> list[int] | None:
    # Derive the finite set of committed IDs required by the v1 page contract.
    if not 0 <= after <= head <= 4096:
        return None
    return list(range(after + 1, min(head, after + 16) + 1))


def evaluate(corpus: dict) -> dict:
    validate_corpus(corpus)
    points = []
    for query in corpus["queries"]:
        actual = point_from_events(corpus["corrections"], query["effectiveAt"], query["knownThroughRevision"])
        points.append({"caseId": query["caseId"], "expected": query["expected"], "actual": actual,
                       "matches": actual == query["expected"]})
    pages = []
    for case in corpus["historyCases"]:
        wanted = history_expected(case["afterRevision"], case["headRevision"])
        actual = "ACCEPT" if wanted is not None and case["returnedRevisions"] == wanted else "DENY"
        pages.append({"caseId": case["caseId"], "expected": case["expected"], "actual": actual,
                      "matches": actual == case["expected"]})
    return {"schema": "timeleak.oracle-report/v1", "source": "INDEPENDENT_FIXTURE_ORACLE",
            "nativeExecution": "NOT_RUN", "status": "PASS" if all(x["matches"] for x in points + pages) else "MISMATCH",
            "points": points, "history": pages,
            "scope": "Expected values from literal events; not C#/PostgreSQL execution or a replacement temporal core."}


def native_contract_vectors(corpus: dict) -> dict:
    """Prepare existing CLI input/expected output; no native process is launched."""
    validate_corpus(corpus)
    corrections = []
    for row in corpus["corrections"]:
        corrections.append({k: str(row[k]) if k in ("tickSizeMicros", "contractMultiplierMicros") else row[k]
                            for k in ("operationId", "effectiveFrom", "effectiveTo", "tickSizeMicros",
                                      "contractMultiplierMicros", "observedAt", "sourceLabel")})
    return {"schema": "timeleak.native-vectors/v1", "nativeExecution": "NOT_RUN",
            "contract": "reference-v1", "corrections": corrections,
            "queries": [{"argvAfterUrl": [normalize_time(q["effectiveAt"]), str(q["knownThroughRevision"])],
                         "expected": q["expected"]} for q in corpus["queries"]],
            "publicationMetadata": [{"operationId": r["operationId"], "publicationAt": r["publicationAt"]} for r in corpus["corrections"]],
            "boundary": "Publication metadata stays outside native v1 CorrectionInput; no unknown wire field injected."}
