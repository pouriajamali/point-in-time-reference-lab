"""Offline conformance/failure controls. Never invokes SDK, native gates or CI."""
from __future__ import annotations
import copy
import csv
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tl_admission as admission
import tl_compare as compare
import tl_evidence as evidence
import tl_oracle as oracle
import tl_pipeline as pipeline
import tl_triage as triage
from tl_common import (BASE_COMMIT, DATA_CAP, HERE, MAX_ROWS, Problem, asset, canonical,
                       migration, parse_json, read_bytes, read_json, sha)


class ScopedTemp(unittest.TestCase):
    def setUp(self):
        self.base = Path(os.environ.get("TIMELEAK_TEST_ROOT", str(HERE/"artifacts/test-tmp"))).absolute()
        self.base.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="timeleak-", dir=self.base)
        self.temp = Path(self.temporary.name).resolve()
        self.assertTrue(self.temp.is_relative_to(self.base.resolve()))

    def tearDown(self):
        # Verify the absolute recursive-cleanup target remains in the chosen test root.
        self.assertTrue(self.temp.is_relative_to(self.base.resolve()))
        self.temporary.cleanup()

    def kit(self):
        destination = self.temp/"kit"
        shutil.copytree(HERE, destination, ignore=shutil.ignore_patterns("artifacts", "__pycache__", "*.pyc"))
        return destination

    def put(self, path, value):
        Path(path).write_bytes(canonical(value))

    def cli(self, *args, expected=0, kit=HERE):
        result = subprocess.run([sys.executable, "-I", "-S", "-B", str(kit/"timeleak.py"), *map(str,args)],
                                capture_output=True, timeout=20, check=False)
        self.assertEqual(expected, result.returncode, result.stderr.decode(errors="replace")+result.stdout.decode(errors="replace"))
        return json.loads(result.stdout)


class TemporalTests(ScopedTemp):
    def test_literal_event_and_history_expectations(self):
        actual=oracle.evaluate(read_json(HERE/"fixtures/temporal-corpus.json"))
        self.assertEqual(read_bytes(HERE/"fixtures/temporal-expected.json"),canonical(actual))
        self.assertEqual((13,11), (len(actual["points"]),len(actual["history"])))
        self.assertEqual("NOT_RUN",actual["nativeExecution"])

    def test_unknown_publication_is_not_observation(self):
        corpus=read_json(HERE/"fixtures/temporal-corpus.json")
        result=oracle.point_from_events(corpus["corrections"],"2024-01-11T00:00:00Z",3)
        self.assertIsNone(result["publicationAt"])
        self.assertEqual("2024-03-01T12:00:00Z",corpus["corrections"][1]["observedAt"])

    def test_future_correction_does_not_change_old_oracle_cutoff(self):
        corpus=read_json(HERE/"fixtures/temporal-corpus.json")
        extra=dict(corpus["corrections"][1],revision=4,operationId="future-extra",tickSizeMicros=1)
        actual=oracle.point_from_events(corpus["corrections"]+[extra],"2024-01-15T00:00:00Z",1)
        self.assertEqual(10000,actual["tickSizeMicros"])
        self.assertEqual("seed",actual["operationId"])

    def test_native_vectors_preserve_existing_wire_fields(self):
        vectors=oracle.native_contract_vectors(read_json(HERE/"fixtures/temporal-corpus.json"))
        required={"operationId","effectiveFrom","effectiveTo","tickSizeMicros","contractMultiplierMicros","observedAt","sourceLabel"}
        self.assertTrue(all(set(row)==required for row in vectors["corrections"]))
        self.assertTrue(all(type(row["tickSizeMicros"]) is str for row in vectors["corrections"]))
        self.assertEqual("NOT_RUN",vectors["nativeExecution"])
        self.assertIsNone(vectors["publicationMetadata"][0]["publicationAt"])

    def test_page_oracle_is_not_only_a_count_check(self):
        self.assertEqual(list(range(1,17)),oracle.history_expected(0,17))
        self.assertEqual([17],oracle.history_expected(16,17))
        self.assertEqual([],oracle.history_expected(17,17))
        self.assertIsNone(oracle.history_expected(18,17))

    def test_demo_uses_embedded_snapshots_and_explicit_boundary(self):
        result=self.cli("demo","--out",self.temp/"demo")
        page=(self.temp/"demo/index.html").read_text()
        self.assertEqual("NOT_RUN",result["nativeExecution"])
        self.assertIn("Native C#/PostgreSQL comparison",page)
        self.assertIn("selects recorded oracle cases",page)
        self.assertNotIn("fetch(",page)
        self.assertNotIn("<script src=",page)


class NativeCaptureTests(ScopedTemp):
    def setUp(self):
        super().setUp()
        self.corpus_path=HERE/"fixtures/native-comparison-corpus.json"
        self.corpus=read_json(self.corpus_path)
        self.corpus_hash=sha(read_bytes(self.corpus_path))
        self.plan=compare.plan(self.corpus,self.corpus_hash)

    def control(self):
        # Independently assemble synthetic wire frames from literal input/expectation
        # tables. Never copy expectedStdout or call the comparator's wire helpers.
        def stamp(s):return s if len(s)==27 else s[:-1]+".000000Z"
        receipts=[]
        for row in self.corpus["corrections"]:
            receipts.append({"operationId":row["operationId"],"knowledgeRevision":str(row["revision"]),"instrument":"SYNTH",
                "effectiveFrom":stamp(row["effectiveFrom"]),"effectiveTo":stamp(row["effectiveTo"]),
                "tickSizeMicros":str(row["tickSizeMicros"]),"contractMultiplierMicros":str(row["contractMultiplierMicros"]),
                "observedAt":stamp(row["observedAt"]),"sourceLabel":row["sourceLabel"]})
        queries={"query-"+q["caseId"]:q for q in self.corpus["queries"]}
        frames=[]
        for step in self.plan["steps"]:
            sid=step["stepId"];exit_code=0
            if sid.startswith("head-"):
                response={"instrument":"SYNTH","headRevision":"0" if sid=="head-empty" else "17",
                          "knowledgeConvention":"Committed local revision; observedAt is receipt metadata, never external publication/commit time."}
            elif sid.startswith("ingest-") or sid=="replay-first":
                receipt=receipts[0 if sid=="replay-first" else int(sid.split("-")[1])-1]
                response={"status":"REPLAY" if sid=="replay-first" else "CORRECTION_COMMITTED","operationId":receipt["operationId"],"receipt":receipt}
            elif sid.startswith("query-"):
                q=queries[sid];exp=q["expected"]
                if exp["status"]=="DENIED":
                    local=q["knownThroughRevision"]==0
                    response={"status":"FAILED_CLOSED" if local else "DENIED","error":"ArgumentException"};exit_code=2 if local else 3
                else:
                    value=None
                    if exp["status"]=="KNOWN":
                        origin=next(r for r in receipts if r["operationId"]==exp["operationId"])
                        value={"tickSizeMicros":str(exp["tickSizeMicros"]),"contractMultiplierMicros":origin["contractMultiplierMicros"],
                               "valueOperationId":origin["operationId"],"originKnowledgeRevision":origin["knowledgeRevision"],
                               "sourceLabel":origin["sourceLabel"],"originObservedAt":origin["observedAt"]}
                    response={"status":exp["status"],"instrument":"SYNTH","effectiveAt":stamp(q["effectiveAt"]),
                              "knownThroughRevision":str(q["knownThroughRevision"]),"value":value}
            elif sid=="history-future":
                response={"status":"DENIED","error":"ArgumentException"};exit_code=3
            else:
                after=int(sid.split("-")[1]);response={"headRevision":"17","entries":receipts[after:after+16]}
            frames.append({"stepId":sid,"requestSha256":step["requestSha256"],"exitCode":exit_code,
                           "stdout":canonical(response).decode(),"stderr":""})
        return {"schema":"timeleak.native-capture/v1","baselineCommit":BASE_COMMIT,"planSha256":sha(canonical(self.plan)),
                "producer":{"kind":"SYNTHETIC_CONTROL","label":"self-authored-wire-control-not-native"},"steps":frames}

    def changed_frame(self,capture,step_id,edit):
        row=next(r for r in capture["steps"] if r["stepId"]==step_id)
        value=json.loads(row["stdout"]);edit(value);row["stdout"]=canonical(value).decode()

    def test_literal_control_checks_seventeen_receipts_and_second_history_page(self):
        result=compare.compare(self.corpus,self.corpus_hash,self.control())
        self.assertEqual(("MATCH",37),(result["status"],result["stepCount"]))
        self.assertEqual("UNVERIFIED",result["producerAuthentication"])
        self.assertEqual("NOT_SATISFIED_BY_CAPTURE_COMPARISON",result["nativeGate"])
        tail=next(s for s in self.plan["steps"] if s["stepId"]=="history-16")["expectedStdout"]
        self.assertEqual(["17"],[r["knowledgeRevision"] for r in tail["entries"]])
        self.assertEqual("out-of-order-observed",next(s for s in self.plan["steps"] if s["stepId"]=="query-reordered-receipt-time")["expectedStdout"]["value"]["valueOperationId"])

    def test_wrong_cutoff_value_origin_metadata_and_intent_are_detected(self):
        mutations=[("query-old-cutoff",lambda r:r.update(knownThroughRevision="17"),"$.knownThroughRevision"),
          ("query-old-cutoff",lambda r:r["value"].update(tickSizeMicros="5000"),"$.value.tickSizeMicros"),
          ("query-old-cutoff",lambda r:r["value"].update(contractMultiplierMicros="2000000"),"$.value.contractMultiplierMicros"),
          ("query-old-cutoff",lambda r:r["value"].update(originKnowledgeRevision="2"),"$.value.originKnowledgeRevision"),
          ("query-old-cutoff",lambda r:r["value"].update(originObservedAt="2024-01-01T00:00:00.000000Z"),"$.value.originObservedAt"),
          ("query-old-cutoff",lambda r:r["value"].update(sourceLabel="invented-source"),"$.value.sourceLabel"),
          ("ingest-2",lambda r:r["receipt"].update(effectiveTo="2024-01-21T00:00:00.000000Z"),"$.receipt.effectiveTo"),
          ("replay-first",lambda r:r.update(status="CORRECTION_COMMITTED"),"$.status"),
          ("query-half-open-outer-end",lambda r:r.update(value={}),"$.value")]
        for sid,edit,path in mutations:
            with self.subTest(step=sid,path=path):
                capture=self.control();self.changed_frame(capture,sid,edit)
                result=compare.compare(self.corpus,self.corpus_hash,capture)
                self.assertEqual("MISMATCH",result["status"])
                self.assertIn(path,next(r for r in result["results"] if r["stepId"]==sid)["differencePaths"])

    def test_history_missing_duplicate_reordered_or_rewritten_receipt_is_mismatch(self):
        for edit in (lambda r:r["entries"].pop(),lambda r:r["entries"].__setitem__(1,r["entries"][0]),
                     lambda r:r["entries"].reverse(),lambda r:r["entries"][0].update(sourceLabel="rewritten")):
            capture=self.control();self.changed_frame(capture,"history-0",edit)
            self.assertEqual("MISMATCH",compare.compare(self.corpus,self.corpus_hash,capture)["status"])
        capture=self.control();self.changed_frame(capture,"history-16",lambda r:r.update(entries=[]))
        self.assertEqual("MISMATCH",compare.compare(self.corpus,self.corpus_hash,capture)["status"])

    def test_missing_duplicate_reordered_steps_and_wrong_bindings_are_incomplete(self):
        mutations=[(lambda c:c["steps"].pop(),"CAPTURE_STEP_SEQUENCE"),
          (lambda c:c["steps"].__setitem__(1,c["steps"][0]),"CAPTURE_STEP_SEQUENCE"),
          (lambda c:c["steps"].reverse(),"CAPTURE_STEP_SEQUENCE"),
          (lambda c:c.update(planSha256="0"*64),"CAPTURE_PLAN_DIGEST"),
          (lambda c:c.update(baselineCommit="0"*40),"CAPTURE_BASELINE"),
          (lambda c:c["steps"][0].update(requestSha256="0"*64),"CAPTURE_REQUEST_BINDING")]
        for edit,reason in mutations:
            with self.subTest(reason=reason):
                capture=self.control();edit(capture)
                with self.assertRaisesRegex(Problem,reason):compare.compare(self.corpus,self.corpus_hash,capture)

    def test_unavailable_failed_denial_and_nonempty_stderr_never_match(self):
        for sid in ("query-old-cutoff","query-bootstrap-not-queryable","query-future-cutoff-denied","history-future"):
            capture=self.control();row=next(r for r in capture["steps"] if r["stepId"]==sid)
            row.update(exitCode=4,stdout='{"status":"UNAVAILABLE"}',stderr="diagnostic")
            self.assertEqual("MISMATCH",compare.compare(self.corpus,self.corpus_hash,capture)["status"])

    def test_strict_wire_json_types_duplicates_and_limits(self):
        for stdout in ('{"status":"KNOWN","status":"NOT_KNOWN"}',"NaN","{}\n{}","[]"):
            capture=self.control();capture["steps"][0]["stdout"]=stdout
            self.assertEqual("MISMATCH",compare.compare(self.corpus,self.corpus_hash,capture)["status"])
        capture=self.control();self.changed_frame(capture,"query-old-cutoff",lambda r:r.update(knownThroughRevision=1))
        self.assertEqual("MISMATCH",compare.compare(self.corpus,self.corpus_hash,capture)["status"])
        for edit,reason in [(lambda c:c["steps"][0].update(exitCode=True),"INTEGER_INVALID"),
                            (lambda c:c["steps"][0].update(stdout="x"*32769),"CAPTURE_FRAME_CAP"),
                            (lambda c:c["steps"][0].update(stdout="\u00e9"*20000),"CAPTURE_FRAME_CAP"),
                            (lambda c:c.update(extra="ignored"),"FIELDS_INVALID")]:
            capture=self.control();edit(capture)
            with self.assertRaisesRegex(Problem,reason):compare.compare(self.corpus,self.corpus_hash,capture)

    def test_producer_claim_does_not_authenticate_or_pass_native_gate(self):
        capture=self.control();capture["producer"]={"kind":"EXTERNAL_CAPTURE","label":"unverified-claim"}
        result=compare.compare(self.corpus,self.corpus_hash,capture)
        self.assertEqual("MATCH",result["status"])
        self.assertEqual("UNVERIFIED",result["producerAuthentication"])
        self.assertEqual("NOT_RUN_BY_THIS_TOOL",result["nativeExecution"])
        self.assertEqual("NOT_SATISFIED_BY_CAPTURE_COMPARISON",result["nativeGate"])

    def test_untrusted_field_names_cannot_expand_comparison_diagnostics(self):
        capture=self.control()
        capture["steps"][0]["stdout"]=canonical({"x"*30000:"unexpected"}).decode()
        result=compare.compare(self.corpus,self.corpus_hash,capture)
        self.assertEqual("MISMATCH",result["status"])
        self.assertTrue(all(len(p)<=80 for p in result["results"][0]["differencePaths"]))

    def test_cli_plan_match_mismatch_and_incomplete_have_distinct_exit_codes(self):
        planned=self.cli("capture-plan","--out",self.temp/"plan")
        self.assertEqual(sha(canonical(self.plan)),planned["planSha256"])
        capture=self.control();path=self.temp/"capture.json";self.put(path,capture)
        matched=self.cli("compare-native","--capture",path,"--out",self.temp/"match")
        self.assertEqual("MATCH",matched["status"])
        directory=os.environ.get("TIMELEAK_EVIDENCE_DIR")
        if directory:
            self.put(Path(directory)/"synthetic-capture-control.json",capture)
            self.put(Path(directory)/"synthetic-capture-match.json",matched)
        self.changed_frame(capture,"query-old-cutoff",lambda r:r["value"].update(tickSizeMicros="5000"));self.put(path,capture)
        self.assertEqual("MISMATCH",self.cli("compare-native","--capture",path,"--out",self.temp/"mismatch",expected=2)["status"])
        capture["planSha256"]="0"*64;self.put(path,capture)
        self.cli("compare-native","--capture",path,"--out",self.temp/"incomplete",expected=1)
        self.assertFalse((self.temp/"incomplete").exists())

    def test_changed_input_cannot_finalize_comparison(self):
        path=self.temp/"capture.json";self.put(path,self.control())
        with patch.object(compare,"recheck",side_effect=Problem("INPUT_CHANGED")):
            with self.assertRaisesRegex(Problem,"INPUT_CHANGED"):
                compare.compare_files(self.corpus_path,path,self.temp/"interrupted")
        self.assertFalse((self.temp/"interrupted/comparison.json").exists())


class EvidenceTests(ScopedTemp):
    def test_runner_and_reproduction_byte_bindings(self):
        recipe=HERE/"fixtures/pipeline.recipe.json"
        first=evidence.run(recipe,self.temp/"first")
        checked=evidence.verify(recipe,self.temp/"first")
        repeated=evidence.reproduce(recipe,self.temp/"first",self.temp/"second")
        self.assertEqual("MATCH",first["result"]["status"])
        self.assertEqual(checked["outputSha256"],repeated["outputSha256"])
        self.assertEqual(read_bytes(HERE/"fixtures/pipeline-expected.json"),read_bytes(self.temp/"first/result.json"))
        self.assertEqual(BASE_COMMIT,first["baselineCommit"])

    def test_changed_input_or_config_is_rejected_before_execution(self):
        for filename in ("pipeline-data.json","pipeline-config.json"):
            with self.subTest(filename=filename):
                kit=self.kit() if not (self.temp/"kit").exists() else self.temp/"kit"
                path=kit/"fixtures"/filename
                previous=path.read_bytes();path.write_bytes(previous+b" ")
                with self.assertRaisesRegex(Problem,"INPUT_DIGEST_MISMATCH"):
                    evidence.run(kit/"fixtures/pipeline.recipe.json",self.temp/(filename+"-out"),kit)
                path.write_bytes(previous)

    def test_changed_code_is_rejected_without_loading_it(self):
        kit=self.kit()
        with (kit/"tl_pipeline.py").open("ab") as stream:stream.write(b"\nraise RuntimeError('must-not-execute')\n")
        with self.assertRaisesRegex(Problem,"CODE_DIGEST_MISMATCH"):
            evidence.run(kit/"fixtures/pipeline.recipe.json",self.temp/"run",kit)

    def test_environment_seed_and_cutoff_are_bound(self):
        kit=self.kit();path=kit/"fixtures/pipeline.recipe.json";original=read_json(path)
        for field,edit,reason in [
          ("environment",lambda r:r["environment"].update(pythonMajorMinor="3.14" if sys.version_info[:2]!=(3,14) else "3.12"),"ENVIRONMENT_MISMATCH"),
          ("seed",lambda r:r.update(seed=1),"SEED_BINDING_MISMATCH"),
          ("cutoff",lambda r:r["temporal"].update(maximumAdmittedRevision=15),"CUTOFF_BINDING_MISMATCH")]:
            with self.subTest(field=field):
                recipe=copy.deepcopy(original);edit(recipe);self.put(path,recipe)
                with self.assertRaisesRegex(Problem,reason):evidence.run(path,self.temp/field,kit)

    def test_changed_output_or_recipe_does_not_verify(self):
        kit=self.kit();path=kit/"fixtures/pipeline.recipe.json"
        evidence.run(path,self.temp/"run",kit)
        result=self.temp/"run/result.json";old=result.read_bytes();result.write_bytes(old+b" ")
        with self.assertRaisesRegex(Problem,"OUTPUT_DIGEST_MISMATCH"):evidence.verify(path,self.temp/"run",kit)
        result.write_bytes(old)
        recipe=read_json(path);recipe["seed"]=1;self.put(path,recipe)
        with self.assertRaisesRegex(Problem,"RECIPE_BINDING_MISMATCH"):evidence.verify(path,self.temp/"run",kit)

    def test_expected_mismatch_has_named_result_and_cannot_verify(self):
        kit=self.kit();path=kit/"fixtures/pipeline.recipe.json";recipe=read_json(path)
        recipe["expectedOutputSha256"]="0"*64;self.put(path,recipe)
        manifest=evidence.run(path,self.temp/"mismatch",kit)
        self.assertEqual("MISMATCH",manifest["result"]["status"])
        with self.assertRaisesRegex(Problem,"RESULT_MISMATCH"):evidence.verify(path,self.temp/"mismatch",kit)

    def test_partial_artifact_or_extra_member_is_not_a_completed_run(self):
        recipe=HERE/"fixtures/pipeline.recipe.json";out=self.temp/"run"
        evidence.run(recipe,out)
        (out/"stray.txt").write_text("extra")
        with self.assertRaisesRegex(Problem,"INCOMPLETE_OR_EXTRA_ARTIFACTS"):evidence.verify(recipe,out)
        (out/"stray.txt").unlink();(out/"manifest.json").rename(out/"manifest.json.pending")
        with self.assertRaisesRegex(Problem,"INCOMPLETE_OR_EXTRA_ARTIFACTS"):evidence.verify(recipe,out)

    def test_input_change_before_finalize_leaves_no_completion_marker(self):
        kit=self.kit();data=kit/"fixtures/pipeline-data.json"
        with self.assertRaisesRegex(Problem,"INPUT_CHANGED"):
            evidence.run(kit/"fixtures/pipeline.recipe.json",self.temp/"run",kit,
                         before_finalize=lambda:data.write_bytes(data.read_bytes()+b" "))
        self.assertFalse((self.temp/"run/manifest.json").exists())
        self.assertTrue((self.temp/"run/manifest.json.pending").exists())

    def test_pending_output_change_before_finalize_is_not_certified(self):
        out=self.temp/"run"
        with self.assertRaisesRegex(Problem,"OUTPUT_CHANGED_BEFORE_FINALIZE"):
            evidence.run(HERE/"fixtures/pipeline.recipe.json",out,
                         before_finalize=lambda:(out/"result.json.pending").write_bytes(b'{}\n'))
        self.assertFalse((out/"manifest.json").exists())

    def test_manifest_schema_digest_and_native_claim_fail_closed(self):
        out=self.temp/"run";evidence.run(HERE/"fixtures/pipeline.recipe.json",out)
        manifest=read_json(out/"manifest.json")
        false=copy.deepcopy(manifest);false["nativeExecution"]="PASS"
        with self.assertRaisesRegex(Problem,"MANIFEST_SCHEMA_OR_CLAIM"):evidence.validate_manifest(false)
        false=copy.deepcopy(manifest);false["contract"]["sha256"]="0"*64
        with self.assertRaisesRegex(Problem,"MANIFEST_CONTRACT_DIGEST"):evidence.validate_manifest(false)

    def test_path_traversal_duplicate_json_and_output_reuse_are_rejected(self):
        for name in ("../secret","C:/absolute","x\\y","x/../y","x//y"):
            with self.subTest(name=name),self.assertRaises(Problem):asset(HERE,name)
        with self.assertRaisesRegex(Problem,"DUPLICATE_KEY"):parse_json(b'{"a":1,"a":2}')
        with self.assertRaises(Problem):parse_json(b'{"v":NaN}')
        recipe=HERE/"fixtures/pipeline.recipe.json";evidence.run(recipe,self.temp/"run")
        with self.assertRaisesRegex(Problem,"OUTPUT_ALREADY_EXISTS"):evidence.run(recipe,self.temp/"run")

    def test_separate_consumer_process_checks_version_digest_and_full_run(self):
        recipe=HERE/"fixtures/pipeline.recipe.json";out=self.temp/"run";evidence.run(recipe,out)
        inspection=self.cli("inspect-manifest","--manifest",out/"manifest.json")
        checked=self.cli("verify","--recipe",recipe,"--run",out)
        self.assertEqual("STRUCTURAL_ONLY",inspection["validation"])
        self.assertEqual("MATCH",checked["status"])
        self.assertEqual(inspection["outputSha256"],checked["outputSha256"])


class AdmissionTests(ScopedTemp):
    def test_all_authored_outcomes_and_each_axis(self):
        index=read_json(HERE/"fixtures/admission-cases.json")
        self.assertEqual(22,len(index["cases"]))
        for case in index["cases"]:
            with self.subTest(case=case["caseId"]):
                dataset=asset(HERE,case["dataset"]);profile=read_json(asset(HERE,case["profile"]))
                if case["expectedOutcome"]=="INCOMPLETE":
                    with self.assertRaisesRegex(Problem,"PROFILE_UNSUPPORTED"):admission.assess(dataset,profile,case["acknowledge"])
                else:
                    actual=admission.assess(dataset,profile,case["acknowledge"])
                    self.assertEqual(case["expectedOutcome"],actual["outcome"])
                    self.assertEqual(case["expectedAxes"],{k:v["status"] for k,v in actual["axes"].items()})
                    self.assertEqual("NOT_RUN",actual["nativeExecution"])
                    self.assertIn("legal-rights",actual["unproven"])

    def test_late_revision_changes_view_but_preserves_lineage_and_unknown_publication(self):
        before=admission.assess(HERE/"fixtures/admission/before-revision.jsonl",read_json(HERE/"fixtures/admission/before-revision.profile.json"),True)
        after=admission.assess(HERE/"fixtures/admission/late-revision.jsonl",read_json(HERE/"fixtures/admission/late-revision.profile.json"),True)
        self.assertEqual((10100,9000),(before["selectedRows"][1]["valueTicks"],after["selectedRows"][1]["valueTicks"]))
        self.assertEqual("block-101-v1",after["selectedRows"][1]["supersedes"])
        self.assertIsNone(after["selectedRows"][1]["publicationAt"])

    def test_oversized_line_is_quarantined_and_next_records_recover(self):
        body=b"x"*5000+b"\n"+read_bytes(HERE/"fixtures/admission/valid.jsonl")
        path=self.temp/"rows.jsonl";path.write_bytes(body)
        profile=read_json(HERE/"fixtures/admission/valid.profile.json");profile["declaration"]["datasetSha256"]=sha(body)
        actual=admission.assess(path,profile,True)
        self.assertEqual(("REJECT",3,1),(actual["outcome"],actual["counts"]["selected"],actual["counts"]["quarantined"]))
        row=actual["quarantine"][0]
        self.assertEqual((5000,sha(b"x"*5000),"ROW_BYTES"),(row["byteLength"],row["rawSha256"],row["reason"]))

    def test_invalid_unicode_duplicate_properties_bool_and_float_quarantine(self):
        valid=read_bytes(HERE/"fixtures/admission/valid.jsonl").splitlines()[0]
        probes=[(b"\xff", "JSON_INVALID"),(b'{"recordId":"a","recordId":"b"}',"DUPLICATE_KEY"),
                (valid.replace(b'"valueTicks":10000',b'"valueTicks":true'),"INTEGER_INVALID"),
                (valid.replace(b'"valueTicks":10000',b'"valueTicks":10000.0'),"INTEGER_INVALID")]
        for index,(body,reason) in enumerate(probes):
            with self.subTest(reason=reason):
                path=self.temp/f"rows-{index}.jsonl";path.write_bytes(body+b"\n")
                profile=read_json(HERE/"fixtures/admission/valid.profile.json")
                result=admission.assess(path,profile)
                self.assertEqual(reason,result["quarantine"][0]["reason"])
                self.assertEqual("REJECT",result["outcome"])

    def test_empty_or_oversized_dataset_is_incomplete(self):
        profile=read_json(HERE/"fixtures/admission/valid.profile.json")
        for name,body,reason in (("empty",b"","EMPTY_DATASET"),("oversized",b"x"*(DATA_CAP+1),"DATA_BYTES")):
            path=self.temp/name;path.write_bytes(body)
            with self.assertRaisesRegex(Problem,reason):admission.assess(path,profile)

    def test_source_change_during_stream_is_incomplete(self):
        path=self.temp/"source.jsonl"
        path.write_bytes(read_bytes(HERE/"fixtures/admission/valid.jsonl"))
        profile=read_json(HERE/"fixtures/admission/valid.profile.json")
        original_open=Path.open
        class ChangeAtEof:
            def __init__(self, stream):self.stream=stream;self.changed=False
            def __enter__(self):return self
            def __exit__(self,*args):self.stream.close()
            def readline(self,*args):
                value=self.stream.readline(*args)
                if not value and not self.changed:
                    self.changed=True
                    with original_open(path,"ab") as writer:writer.write(b" ")
                return value
        def selected_open(current,*args,**kwargs):
            stream=original_open(current,*args,**kwargs)
            return ChangeAtEof(stream) if Path(current)==path and args and args[0]=="rb" else stream
        with patch.object(Path,"open",selected_open):
            with self.assertRaisesRegex(Problem,"INPUT_CHANGED"):admission.assess(path,profile)

    def test_upstream_bundles_use_audited_flat_contract_and_exact_units(self):
        dataset=HERE/"fixtures/admission/valid.jsonl";profile=read_json(HERE/"fixtures/admission/valid.profile.json")
        bridge=admission.export_adapters(dataset,profile,self.temp/"adapter",True)
        bundle=self.temp/"adapter/admission-bundle"
        self.assertEqual({"input.csv","policy.json","owner-decision.json"},{p.name for p in bundle.iterdir()})
        policy=read_json(bundle/"policy.json");decision=read_json(bundle/"owner-decision.json")
        self.assertEqual("admission-ohlc-csv-v1",policy["profile"])
        self.assertEqual(sha(read_bytes(bundle/"input.csv")),decision["datasetSha256"])
        self.assertEqual(sha(read_bytes(bundle/"policy.json")),decision["policySha256"])
        rows=list(csv.DictReader(io.StringIO(read_bytes(bundle/"input.csv").decode("ascii"))))
        self.assertEqual(("100.00","101.00","102.00"),tuple(r["close"] for r in rows))
        self.assertEqual("NOT_RUN",bridge["nativeExecution"])
        self.assertIn("must not be equated",bridge["semanticBoundary"])
        integrity=read_json(self.temp/"adapter/integrity-manifest.json")
        self.assertEqual(sha(read_bytes(self.temp/"adapter/integrity-input.jsonl")),integrity["inputSha256"])

    def test_unknown_rights_cannot_export_an_admitted_adapter(self):
        with self.assertRaisesRegex(Problem,"ADAPTER_REQUIRES_LOCAL_ADMIT"):
            admission.export_adapters(HERE/"fixtures/admission/unknown-rights.jsonl",read_json(HERE/"fixtures/admission/unknown-rights.profile.json"),self.temp/"adapter",True)
        self.assertFalse((self.temp/"adapter").exists())

    def test_profile_migration_preserves_policy_without_native_schema_claim(self):
        old=read_json(HERE/"fixtures/profile-v0.json");new,receipt=migration(old,"profile")
        admission.validate_profile(new)
        self.assertEqual(old["declaration"],new["declaration"])
        self.assertFalse(receipt["policyChanged"])
        self.assertEqual("NOT_PERFORMED",receipt["nativeSchemaMigration"])
        with self.assertRaisesRegex(Problem,"MIGRATION_SOURCE_UNSUPPORTED"):migration(dict(new,schema="timeleak.profile/v7"),"profile")

    def test_maximum_rows_have_measured_python_allocation_and_wall_bounds(self):
        original=read_json(HERE/"fixtures/admission/valid.profile.json")
        path=self.temp/"large.jsonl"
        with path.open("wb") as stream:
            for i in range(MAX_ROWS):
                stream.write(canonical({"recordId":f"row-{i}","ingestRevision":i+1,"supersedes":None,"blockHeight":i,
                  "blockHash":sha(f"block-{i}".encode()),"parentHash":sha(f"block-{i-1}".encode()),
                  "effectiveAt":"2026-01-01T00:00:00Z","observedAt":"2026-01-01T00:00:00Z","publicationAt":None,"valueTicks":10000,"volumeLots":1}))
        original["cutoffIngestRevision"]=4096
        tracemalloc.start();start=time.perf_counter()
        result=admission.scan(path,original)
        seconds=time.perf_counter()-start;_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        self.assertEqual(4096,result["totalPhysicalRows"])
        self.assertLessEqual(peak,32*1024*1024)
        self.assertLess(seconds,15)
        directory=os.environ.get("TIMELEAK_EVIDENCE_DIR")
        if directory:
            target=Path(directory)/"resource-observation.json"
            self.put(target,{"rows":4096,"inputBytes":path.stat().st_size,"pythonTrackedPeakBytes":peak,"seconds":seconds,
                             "thresholds":{"pythonTrackedPeakBytes":32*1024*1024,"seconds":15},
                             "python":platform.python_version(),"system":platform.system(),"machine":platform.machine(),
                             "scope":"Observed Python allocations/wall time for this synthetic scan; not total RSS, kernel caps or native/PostgreSQL scale."})


class ExperimentAndTriageTests(ScopedTemp):
    def test_fixed_pipeline_matches_predeclared_arithmetic(self):
        result=pipeline.evaluate(read_json(HERE/"fixtures/pipeline-data.json"),read_json(HERE/"fixtures/pipeline-config.json"))
        self.assertEqual(read_bytes(HERE/"fixtures/pipeline-expected.json"),canonical(result))
        self.assertEqual("100",result["results"]["safe"]["partitions"]["test"]["mse"])
        self.assertEqual("0",result["results"]["eventOnly"]["partitions"]["test"]["mse"])
        self.assertEqual({"fitsPerVariant":1,"variants":2},result["budgetUsed"])

    def test_null_effect_control_is_reported_without_retuning(self):
        dataset=read_json(HERE/"fixtures/pipeline-null-data.json")
        result=pipeline.evaluate(dataset,read_json(HERE/"fixtures/pipeline-config.json"))
        self.assertEqual("0",result["testMseDifferenceSafeMinusEventOnly"])
        self.assertEqual(read_bytes(HERE/"fixtures/pipeline-null-expected.json"),canonical(result))

    def test_singular_training_has_no_best_test_rescue(self):
        dataset=read_json(HERE/"fixtures/pipeline-data.json")
        for row in dataset["samples"]:row["initialFeature"]=1
        with self.assertRaisesRegex(Problem,"OLS_SINGULAR_TRAINING"):
            pipeline.evaluate(dataset,read_json(HERE/"fixtures/pipeline-config.json"))

    def test_missing_ai_predictions_remain_deferred(self):
        result=triage.score(read_json(HERE/"fixtures/admission-cases.json")["cases"],None)
        self.assertEqual("DEFERRED_NO_MODEL_PREDICTIONS",result["state"])
        self.assertEqual("NONE",result["admissionEffect"])

    def test_supplied_synthetic_predictions_score_false_admit_without_changing_gate(self):
        cases=read_json(HERE/"fixtures/admission-cases.json")["cases"]
        rows=[{"caseId":c["caseId"],"proposedOutcome":c["expectedOutcome"] if c["expectedOutcome"]!="INCOMPLETE" else "REJECT","cause":c["expectedCause"]} for c in cases]
        rows[2]["proposedOutcome"]="ADMIT";rows[0]["proposedOutcome"]="HOLD"
        predictions={"schema":"timeleak.triage-predictions/v1","model":"synthetic-test-only","version":"fixture-v1","costMicrounits":0,"elapsedMilliseconds":0,"cases":rows}
        result=triage.score(cases,predictions)
        self.assertEqual((1,1),(result["falseAdmit"],result["falseHold"]))
        self.assertEqual("NONE",result["admissionEffect"])


if __name__=="__main__":
    unittest.main(verbosity=2)
