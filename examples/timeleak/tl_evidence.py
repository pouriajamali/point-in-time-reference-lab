"""CMP-04 closed offline recipes, byte bindings and reproduction reports."""
from __future__ import annotations

import os
from pathlib import Path
import platform

import tl_oracle
import tl_pipeline
from tl_common import (BASE_COMMIT, HERE, JSON_CAP, Problem, asset, canonical, digest, fields,
                       fresh_output, integer, need, read_bytes, parse_json, recheck, sha, text, write_json, write_new)

CODE_FILES = ("timeleak.py", "tl_admission.py", "tl_common.py", "tl_compare.py", "tl_evidence.py", "tl_oracle.py", "tl_pipeline.py", "tl_triage.py")
RECIPE_FIELDS = "schema contract recipeId dataset config code temporal environment seed tolerances expectedOutputSha256 source"
MANIFEST_FIELDS = "schema contract complete recipeId recipeSha256 inputs source baselineCommit temporal environmentActual seed tolerances result nativeExecution"


def contract_reference(name: str, root: Path = HERE) -> dict:
    need(name in ("recipe", "manifest", "profile", "chain-row", "temporal-corpus", "pipeline-data", "pipeline-config", "admission-report", "native-capture"), "CONTRACT_UNKNOWN")
    path = asset(root, "schemas/"+name+".schema.json")
    body = read_bytes(path)
    schema = parse_json(body)
    need(schema.get("$id") == "urn:timeleak:"+name+":v1", "CONTRACT_VERSION")
    return {"id": schema["$id"], "sha256": sha(body)}


def code_inventory(root: Path = HERE) -> list[dict]:
    return [{"path": name, "sha256": sha(read_bytes(asset(root, name), 256*1024))} for name in CODE_FILES]


def validate_recipe(recipe: dict, root: Path = HERE) -> dict:
    fields(recipe, RECIPE_FIELDS)
    need(recipe["schema"] == "timeleak.recipe/v1" and recipe["recipeId"] in ("fixed-leakage-ols/v1", "temporal-corpus/v1"), "RECIPE_UNSUPPORTED")
    need(recipe["contract"] == contract_reference("recipe", root), "RECIPE_CONTRACT_DIGEST")
    for key in ("dataset", "config"):
        row = fields(recipe[key], "path sha256 schema")
        asset(root, row["path"])
        digest(row["sha256"])
        text(row["schema"])
    code = fields(recipe["code"], "baselineCommit files bundleSha256")
    need(code["baselineCommit"] == BASE_COMMIT, "BASELINE_REVISION_MISMATCH")
    need(type(code["files"]) is list and len(code["files"]) == len(CODE_FILES), "CODE_INVENTORY")
    for row in code["files"]:
        fields(row, "path sha256")
        digest(row["sha256"])
    need([r["path"] for r in code["files"]] == list(CODE_FILES), "CODE_INVENTORY")
    need(digest(code["bundleSha256"]) == sha(canonical(code["files"])), "CODE_BUNDLE_DIGEST")
    temporal = fields(recipe["temporal"], "convention maximumAdmittedRevision publicationAt")
    need(temporal["convention"] == "explicit-fixture-revisions-not-publication"
         and temporal["publicationAt"] is None, "TEMPORAL_CONVENTION")
    integer(temporal["maximumAdmittedRevision"], 1, 4096)
    environment = fields(recipe["environment"], "implementation pythonMajorMinor policy")
    need(environment["implementation"] == "CPython" and environment["policy"] == "exact-major-minor", "ENVIRONMENT_POLICY")
    need(environment["pythonMajorMinor"] in ("3.12", "3.13", "3.14"), "ENVIRONMENT_VERSION")
    integer(recipe["seed"], 0, 2**32-1)
    need(recipe["tolerances"] == {"kind": "rational-exact", "absolute": "0", "relative": "0"}, "TOLERANCE_UNSUPPORTED")
    fields(recipe["source"], "kind licenseStatement")
    need(recipe["source"] == {"kind": "synthetic", "licenseStatement": "CC0-1.0"}, "DATA_SOURCE_DECLARATION")
    digest(recipe["expectedOutputSha256"])
    return recipe


def capture(recipe_path: Path, root: Path = HERE, check_environment: bool = True) -> tuple[dict, dict, dict, dict]:
    raw = read_bytes(recipe_path)
    recipe = validate_recipe(parse_json(raw), root)
    observed = {"recipe": {"path": Path(recipe_path), "sha256": sha(raw)}}
    for kind in ("recipe", "manifest"):
        path = asset(root, "schemas/"+kind+".schema.json")
        observed["schema:"+kind] = {"path": path, "sha256": sha(read_bytes(path))}
    inputs = {}
    for key in ("dataset", "config"):
        descriptor = recipe[key]
        path = asset(root, descriptor["path"])
        body = read_bytes(path)
        need(sha(body) == descriptor["sha256"], "INPUT_DIGEST_MISMATCH_"+key.upper())
        obj = parse_json(body)
        need(type(obj) is dict and obj.get("schema") == descriptor["schema"], "INPUT_SCHEMA_MISMATCH")
        inputs[key] = obj
        observed[key] = {"path": path, "sha256": sha(body)}
    current = code_inventory(root)
    need(current == recipe["code"]["files"], "CODE_DIGEST_MISMATCH")
    for row in current:
        observed["code:"+row["path"]] = {"path": asset(root, row["path"]), "sha256": row["sha256"]}
    if check_environment:
        need(platform.python_implementation() == recipe["environment"]["implementation"]
             and ".".join(platform.python_version_tuple()[:2]) == recipe["environment"]["pythonMajorMinor"], "ENVIRONMENT_MISMATCH")
    return recipe, inputs["dataset"], inputs["config"], observed


def _evaluate(recipe: dict, dataset: dict, config: dict) -> dict:
    if recipe["recipeId"] == "fixed-leakage-ols/v1":
        need(config.get("seed") == recipe["seed"], "SEED_BINDING_MISMATCH")
        need(max(row["cutoffIngestRevision"] for row in dataset.get("samples", []))
             == recipe["temporal"]["maximumAdmittedRevision"], "CUTOFF_BINDING_MISMATCH")
        return tl_pipeline.evaluate(dataset, config)
    fields(config, "schema oracle")
    need(config == {"schema": "timeleak.oracle-config/v1", "oracle": "last-covering-literal-events"}, "ORACLE_CONFIG")
    need(len(dataset.get("corrections", [])) == recipe["temporal"]["maximumAdmittedRevision"], "CUTOFF_BINDING_MISMATCH")
    return tl_oracle.evaluate(dataset)


def run(recipe_path: Path, out: Path, root: Path = HERE, before_finalize=None) -> dict:
    recipe, dataset, config, observed = capture(recipe_path, root)
    result = _evaluate(recipe, dataset, config)
    result_raw = canonical(result)
    actual = sha(result_raw)
    status = "MATCH" if actual == recipe["expectedOutputSha256"] else "MISMATCH"
    out = fresh_output(out, tuple(row["path"] for row in observed.values()))
    write_new(out/"result.json.pending", result_raw)
    manifest = {"schema": "timeleak.manifest/v1", "contract": contract_reference("manifest", root), "complete": True, "recipeId": recipe["recipeId"],
        "recipeSha256": observed["recipe"]["sha256"], "inputs": {"datasetSha256": observed["dataset"]["sha256"],
        "configSha256": observed["config"]["sha256"], "codeBundleSha256": recipe["code"]["bundleSha256"]},
        "source": recipe["source"], "baselineCommit": BASE_COMMIT, "temporal": recipe["temporal"],
        "environmentActual": {"implementation": platform.python_implementation(), "pythonVersion": platform.python_version(),
                              "system": platform.system(), "machine": platform.machine()},
        "seed": recipe["seed"], "tolerances": recipe["tolerances"],
        "result": {"file": "result.json", "sha256": actual, "expectedSha256": recipe["expectedOutputSha256"], "status": status},
        "nativeExecution": "NOT_RUN"}
    write_json(out/"manifest.json.pending", manifest)
    if before_finalize is not None:
        before_finalize()
    for row in observed.values():
        recheck(row["path"], row["sha256"])
    need(read_bytes(out/"result.json.pending") == result_raw
         and read_bytes(out/"manifest.json.pending") == canonical(manifest), "OUTPUT_CHANGED_BEFORE_FINALIZE")
    os.replace(out/"result.json.pending", out/"result.json")
    os.replace(out/"manifest.json.pending", out/"manifest.json")
    return manifest


def validate_manifest(manifest: dict, root: Path = HERE) -> dict:
    fields(manifest, MANIFEST_FIELDS)
    need(manifest["schema"] == "timeleak.manifest/v1" and manifest["complete"] is True
         and manifest["nativeExecution"] == "NOT_RUN" and manifest["baselineCommit"] == BASE_COMMIT, "MANIFEST_SCHEMA_OR_CLAIM")
    need(manifest["recipeId"] in ("fixed-leakage-ols/v1", "temporal-corpus/v1"), "MANIFEST_RECIPE")
    need(manifest["contract"] == contract_reference("manifest", root), "MANIFEST_CONTRACT_DIGEST")
    digest(manifest["recipeSha256"])
    inputs = fields(manifest["inputs"], "datasetSha256 configSha256 codeBundleSha256")
    for value in inputs.values():
        digest(value)
    result = fields(manifest["result"], "file sha256 expectedSha256 status")
    need(result["file"] == "result.json" and result["status"] in ("MATCH", "MISMATCH"), "MANIFEST_RESULT")
    digest(result["sha256"])
    digest(result["expectedSha256"])
    need((result["sha256"] == result["expectedSha256"]) == (result["status"] == "MATCH"), "MANIFEST_RESULT_INCONSISTENT")
    need(manifest["source"] == {"kind": "synthetic", "licenseStatement": "CC0-1.0"}, "MANIFEST_SOURCE")
    temporal = fields(manifest["temporal"], "convention maximumAdmittedRevision publicationAt")
    need(temporal["convention"] == "explicit-fixture-revisions-not-publication" and temporal["publicationAt"] is None, "MANIFEST_TIME")
    integer(temporal["maximumAdmittedRevision"], 1, 4096)
    fields(manifest["environmentActual"], "implementation pythonVersion system machine")
    for value in manifest["environmentActual"].values():
        text(value, 128)
    integer(manifest["seed"], 0, 2**32-1)
    need(manifest["tolerances"] == {"kind": "rational-exact", "absolute": "0", "relative": "0"}, "MANIFEST_TOLERANCE")
    return manifest


def verify(recipe_path: Path, directory: Path, root: Path = HERE) -> dict:
    recipe, _, _, observed = capture(recipe_path, root)
    directory = Path(directory)
    need(directory.is_dir(), "RUN_MISSING")
    need({path.name for path in directory.iterdir()} == {"result.json", "manifest.json"}, "INCOMPLETE_OR_EXTRA_ARTIFACTS")
    manifest = validate_manifest(parse_json(read_bytes(directory/"manifest.json")), root)
    raw = read_bytes(directory/"result.json")
    need(manifest["recipeSha256"] == observed["recipe"]["sha256"] and manifest["recipeId"] == recipe["recipeId"], "RECIPE_BINDING_MISMATCH")
    need(manifest["inputs"] == {"datasetSha256": recipe["dataset"]["sha256"], "configSha256": recipe["config"]["sha256"],
                               "codeBundleSha256": recipe["code"]["bundleSha256"]}, "MANIFEST_INPUT_BINDING")
    need(manifest["temporal"] == recipe["temporal"] and manifest["seed"] == recipe["seed"]
         and manifest["tolerances"] == recipe["tolerances"], "MANIFEST_INTENT_BINDING")
    actual_environment = manifest["environmentActual"]
    need(actual_environment["implementation"] == recipe["environment"]["implementation"]
         and actual_environment["pythonVersion"].split(".")[:2] == recipe["environment"]["pythonMajorMinor"].split("."), "MANIFEST_ENVIRONMENT_BINDING")
    need(manifest["result"]["sha256"] == sha(raw), "OUTPUT_DIGEST_MISMATCH")
    need(manifest["result"]["expectedSha256"] == recipe["expectedOutputSha256"], "EXPECTED_DIGEST_BINDING")
    parse_json(raw)
    need(manifest["result"]["status"] == "MATCH", "RESULT_MISMATCH")
    return {"schema": "timeleak.verification/v1", "status": "MATCH", "manifestSha256": sha(read_bytes(directory/"manifest.json")),
            "outputSha256": sha(raw), "scope": "Recipe/artifact byte and intent bindings; not authenticity, native execution or data correctness proof."}


def reproduce(recipe_path: Path, previous: Path, out: Path, root: Path = HERE) -> dict:
    old = verify(recipe_path, previous, root)
    current = run(recipe_path, out, root)
    need(current["result"]["sha256"] == old["outputSha256"], "REPRODUCTION_MISMATCH")
    return {"schema": "timeleak.reproduction/v1", "status": "MATCH", "outputSha256": old["outputSha256"],
            "nativeExecution": "NOT_RUN", "scope": "Observed same-environment deterministic synthetic result; no universal hardware bit-identity promise."}
