"""A fixed synthetic OLS experiment; no native store, trading or AI claim."""
from fractions import Fraction

from tl_common import fields, integer, need


def _ratio(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _ols(xs: list[Fraction], ys: list[Fraction]) -> tuple[Fraction, Fraction]:
    count = len(xs)
    sx, sy = sum(xs), sum(ys)
    denominator = count * sum(x*x for x in xs) - sx*sx
    need(denominator != 0, "OLS_SINGULAR_TRAINING")
    slope = (count*sum(x*y for x, y in zip(xs, ys)) - sx*sy) / denominator
    return (sy-slope*sx)/count, slope


def evaluate(dataset: dict, config: dict) -> dict:
    fields(dataset, "schema synthetic license samples")
    need(dataset["schema"] == "timeleak.pipeline-data/v1" and dataset["synthetic"] is True
         and dataset["license"] == "CC0-1.0", "PIPELINE_DATA_SCHEMA")
    fields(config, "schema algorithm trainCount validationCount testCount seed budget featureSelection tuning temporalConvention")
    need(config["schema"] == "timeleak.pipeline-config/v1" and config["algorithm"] == "ols-one-feature/v1"
         and config["budget"] == {"fitsPerVariant": 1, "variants": 2}
         and config["featureSelection"] == "predeclared" and config["tuning"] == "none"
         and config["temporalConvention"] == "fixture-ingest-revision-not-publication", "PIPELINE_CONFIG")
    fields(config["budget"], "fitsPerVariant variants")
    integer(config["budget"]["fitsPerVariant"], 1, 1)
    integer(config["budget"]["variants"], 2, 2)
    integer(config["seed"], 0, 2**32-1)
    train, valid, test = (integer(config[k], 2, 256) for k in ("trainCount", "validationCount", "testCount"))
    samples = dataset["samples"]
    need(type(samples) is list and len(samples) == train + valid + test, "PIPELINE_SPLIT")
    for index, row in enumerate(samples):
        fields(row, "decisionIndex cutoffIngestRevision initialFeature correctedFeature correctionIngestRevision label publicationAt")
        need(integer(row["decisionIndex"], 0, 4096) == index, "PIPELINE_TIME_ORDER")
        integer(row["cutoffIngestRevision"], 1, 4096)
        integer(row["correctionIngestRevision"], 1, 8192)
        need(row["correctionIngestRevision"] > row["cutoffIngestRevision"], "PIPELINE_CORRECTION_NOT_LATE")
        for key in ("initialFeature", "correctedFeature", "label"):
            integer(row[key], -10**6, 10**6)
        need(row["publicationAt"] is None, "PIPELINE_UNKNOWN_PUBLICATION_NOT_PRESERVED")
    results = {}
    for name, feature in (("safe", "initialFeature"), ("eventOnly", "correctedFeature")):
        xs = [Fraction(row[feature]) for row in samples]
        ys = [Fraction(row["label"]) for row in samples]
        intercept, slope = _ols(xs[:train], ys[:train])
        partitions = {}
        for partition, begin, end in (("train", 0, train), ("validation", train, train+valid), ("test", train+valid, len(samples))):
            residuals = [intercept+slope*xs[i]-ys[i] for i in range(begin, end)]
            partitions[partition] = {"count": end-begin,
                "mse": _ratio(sum(e*e for e in residuals)/(end-begin)),
                "predictions": [_ratio(intercept+slope*xs[i]) for i in range(begin, end)]}
        results[name] = {"intercept": _ratio(intercept), "slope": _ratio(slope), "partitions": partitions}
    delta = Fraction(results["safe"]["partitions"]["test"]["mse"]) - Fraction(results["eventOnly"]["partitions"]["test"]["mse"])
    return {"schema": "timeleak.pipeline-result/v1", "results": results, "testMseDifferenceSafeMinusEventOnly": _ratio(delta),
            "resultKind": "SYNTHETIC_FIXED_EXPERIMENT", "budgetUsed": {"fitsPerVariant": 1, "variants": 2},
            "nativeExecution": "NOT_RUN", "AIComparison": "NOT_PERFORMED",
            "scope": "Illustrates late feature correction in a fixed split; no market return, causal effect or general ML advantage claim."}
