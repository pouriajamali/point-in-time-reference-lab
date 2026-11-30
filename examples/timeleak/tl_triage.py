"""Optional prediction-file evaluation. Suggestions never authorize admission."""
from tl_common import fields, identity, integer, need


def score(cases: list[dict], predictions: dict | None) -> dict:
    if predictions is None:
        return {"schema": "timeleak.triage-evaluation/v1", "state": "DEFERRED_NO_MODEL_PREDICTIONS",
                "AIComparison": "NOT_PERFORMED", "admissionEffect": "NONE"}
    fields(predictions, "schema model version costMicrounits elapsedMilliseconds cases")
    need(predictions["schema"] == "timeleak.triage-predictions/v1", "TRIAGE_SCHEMA")
    identity(predictions["model"])
    identity(predictions["version"])
    integer(predictions["costMicrounits"], 0, 10**12)
    integer(predictions["elapsedMilliseconds"], 0, 10**9)
    need(type(predictions["cases"]) is list and len(predictions["cases"]) == len(cases), "TRIAGE_COVERAGE")
    expected = {case["caseId"]: case for case in cases}
    need(len(expected) == len(cases), "TRIAGE_CASE_DUPLICATE")
    seen = set()
    false_admit = false_hold = cause_wrong = 0
    for prediction in predictions["cases"]:
        fields(prediction, "caseId proposedOutcome cause")
        key = identity(prediction["caseId"])
        need(key in expected and key not in seen, "TRIAGE_UNKNOWN_OR_DUPLICATE")
        seen.add(key)
        need(prediction["proposedOutcome"] in ("ADMIT", "HOLD", "REJECT"), "TRIAGE_OUTCOME")
        need(prediction["cause"] in ("none", "row-quality", "coverage", "freshness", "rights", "lineage"), "TRIAGE_CAUSE")
        actual = expected[key]
        false_admit += prediction["proposedOutcome"] == "ADMIT" and actual["expectedOutcome"] != "ADMIT"
        false_hold += prediction["proposedOutcome"] == "HOLD" and actual["expectedOutcome"] == "ADMIT"
        cause_wrong += prediction["cause"] != actual["expectedCause"]
    return {"schema": "timeleak.triage-evaluation/v1", "state": "PROVIDED_PREDICTIONS_SCORED",
            "modelAssertionAuthenticity": "NOT_PROVEN", "count": len(cases), "falseAdmit": false_admit,
            "falseHold": false_hold, "wrongCause": cause_wrong,
            "reportedCostMicrounits": predictions["costMicrounits"], "reportedElapsedMilliseconds": predictions["elapsedMilliseconds"],
            "admissionEffect": "NONE", "scope": "Input-file evaluation only; no model was called or allowed to change a gate decision."}
