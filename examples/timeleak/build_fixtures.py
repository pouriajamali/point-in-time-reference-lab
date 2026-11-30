"""Materialize independently authored literals/schemas, not outputs from the runners.

All expectations below are explicit reviewable fixture data. This authoring tool
does not call any temporal/admission/pipeline evaluation function or a native tool.
"""
from __future__ import annotations
import copy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tl_common import BASE_COMMIT, HERE, canonical, sha
from tl_evidence import CODE_FILES, code_inventory, contract_reference


def put(relative, value, raw=False):
    path = HERE/relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if raw else canonical(value))


def expected(status, operation=None, ticks=None, publication=None):
    return {"status": status, "operationId": operation, "tickSizeMicros": ticks, "publicationAt": publication}


def temporal():
    corrections = [
      {"revision": 1, "operationId": "seed", "effectiveFrom": "2024-01-01T00:00:00Z", "effectiveTo": "2024-02-01T00:00:00Z",
       "tickSizeMicros": 10000, "contractMultiplierMicros": 1000000, "observedAt": "2024-03-01T12:00:00Z", "publicationAt": None, "sourceLabel": "synthetic-seed"},
      {"revision": 2, "operationId": "late", "effectiveFrom": "2024-01-10T00:00:00Z", "effectiveTo": "2024-01-20T00:00:00Z",
       "tickSizeMicros": 5000, "contractMultiplierMicros": 2000000, "observedAt": "2024-03-01T12:00:00Z", "publicationAt": None, "sourceLabel": "synthetic-late"},
      {"revision": 3, "operationId": "out-of-order-observed", "effectiveFrom": "2024-01-15T00:00:00Z", "effectiveTo": "2024-01-16T00:00:00Z",
       "tickSizeMicros": 3000, "contractMultiplierMicros": 1000000, "observedAt": "2023-12-01T00:00:00Z", "publicationAt": "2024-01-14T18:00:00Z", "sourceLabel": "synthetic-declared-publication"}]
    specs = [
      ("old-cutoff", "2024-01-15T00:00:00Z", 1, expected("KNOWN", "seed", 10000)),
      ("late-correction", "2024-01-15T00:00:00Z", 2, expected("KNOWN", "late", 5000)),
      ("equal-receipt-time", "2024-01-10T00:00:00Z", 2, expected("KNOWN", "late", 5000)),
      ("reordered-receipt-time", "2024-01-15T00:00:00Z", 3, expected("KNOWN", "out-of-order-observed", 3000, "2024-01-14T18:00:00Z")),
      ("unknown-publication", "2024-01-11T00:00:00Z", 3, expected("KNOWN", "late", 5000)),
      ("left-carry", "2024-01-09T23:59:59Z", 3, expected("KNOWN", "seed", 10000)),
      ("right-carry", "2024-01-20T00:00:00Z", 3, expected("KNOWN", "seed", 10000)),
      ("half-open-inner-end", "2024-01-16T00:00:00Z", 3, expected("KNOWN", "late", 5000)),
      ("half-open-outer-end", "2024-02-01T00:00:00Z", 3, expected("NOT_KNOWN")),
      ("before-any-effective", "2023-12-31T23:59:59Z", 1, expected("NOT_KNOWN")),
      ("microsecond-before-end", "2024-01-15T23:59:59.999999Z", 3, expected("KNOWN", "out-of-order-observed", 3000, "2024-01-14T18:00:00Z")),
      ("bootstrap-not-queryable", "2024-01-15T00:00:00Z", 0, expected("DENIED")),
      ("future-cutoff-denied", "2024-01-15T00:00:00Z", 4, expected("DENIED"))]
    history_specs = [
      ("complete-first", 0, 17, list(range(1,17)), "ACCEPT"),
      ("complete-tail", 16, 17, [17], "ACCEPT"),
      ("head-empty", 17, 17, [], "ACCEPT"),
      ("bootstrap-empty", 0, 0, [], "ACCEPT"),
      ("missing-tail", 16, 17, [], "DENY"),
      ("short-first", 0, 17, list(range(1,16)), "DENY"),
      ("missing-first", 0, 17, list(range(2,18)), "DENY"),
      ("missing-interior", 0, 17, [1,2,3,4,5,6,7,9,10,11,12,13,14,15,16,17], "DENY"),
      ("duplicate-entry", 0, 3, [1,2,2], "DENY"),
      ("after-future", 18, 17, [], "DENY"),
      ("head-cap", 4096, 4097, [], "DENY")]
    corpus = {"schema":"timeleak.temporal-corpus/v1", "license":"CC0-1.0", "source":"independently-authored-synthetic", "corrections":corrections,
       "queries":[{"caseId":i,"effectiveAt":at,"knownThroughRevision":rev,"expected":exp} for i,at,rev,exp in specs],
       "historyCases":[{"caseId":i,"afterRevision":a,"headRevision":h,"returnedRevisions":returned,"expected":exp} for i,a,h,returned,exp in history_specs]}
    put("fixtures/temporal-corpus.json",corpus)
    # Exact literal report independently assembled from the table, not oracle.evaluate.
    report = {"schema":"timeleak.oracle-report/v1","source":"INDEPENDENT_FIXTURE_ORACLE","nativeExecution":"NOT_RUN","status":"PASS",
      "points":[{"caseId":i,"expected":exp,"actual":copy.deepcopy(exp),"matches":True} for i,_,_,exp in specs],
      "history":[{"caseId":i,"expected":exp,"actual":exp,"matches":True} for i,_,_,_,exp in history_specs],
      "scope":"Expected values from literal events; not C#/PostgreSQL execution or a replacement temporal core."}
    put("fixtures/temporal-expected.json",report)
    put("fixtures/oracle-config.json",{"schema":"timeleak.oracle-config/v1","oracle":"last-covering-literal-events"})
    # A separate literal seventeen-commit corpus exercises a real second page.
    # No capture is presented as native output: test frames are synthetic only.
    paged = copy.deepcopy(corpus)
    for revision in range(4,18):
        paged["corrections"].append({"revision":revision,"operationId":f"page-{revision}",
          "effectiveFrom":f"2024-04-{revision:02}T00:00:00Z","effectiveTo":f"2024-04-{revision+1:02}T00:00:00Z",
          "tickSizeMicros":10000+revision,"contractMultiplierMicros":1000000,
          "observedAt":"2024-05-01T00:00:00Z","publicationAt":None,"sourceLabel":"synthetic-page"})
    paged["queries"][-1]["knownThroughRevision"] = 18
    put("fixtures/native-comparison-corpus.json",paged)


def pipeline():
    samples=[{"decisionIndex":i,"cutoffIngestRevision":i+1,"initialFeature":i%4,"correctedFeature":i+1,
              "correctionIngestRevision":100+i,"label":i+1,"publicationAt":None} for i in range(16)]
    put("fixtures/pipeline-data.json",{"schema":"timeleak.pipeline-data/v1","synthetic":True,"license":"CC0-1.0","samples":samples})
    config={"schema":"timeleak.pipeline-config/v1","algorithm":"ols-one-feature/v1","trainCount":8,"validationCount":4,"testCount":4,
            "seed":0,"budget":{"fitsPerVariant":1,"variants":2},"featureSelection":"predeclared","tuning":"none",
            "temporalConvention":"fixture-ingest-revision-not-publication"}
    put("fixtures/pipeline-config.json",config)
    # Training x=(0,1,2,3,0,1,2,3), y=(1..8): intercept3/slope1.
    # Train residuals +/-2 =>MSE4; validation residuals -6 =>36; test -10 =>100.
    # Leaky corrected x=y gives intercept0/slope1 and zero error, fixed in advance.
    result={"schema":"timeleak.pipeline-result/v1","results":{
      "safe":{"intercept":"3","slope":"1","partitions":{
        "train":{"count":8,"mse":"4","predictions":["3","4","5","6","3","4","5","6"]},
        "validation":{"count":4,"mse":"36","predictions":["3","4","5","6"]},
        "test":{"count":4,"mse":"100","predictions":["3","4","5","6"]}}},
      "eventOnly":{"intercept":"0","slope":"1","partitions":{
        "train":{"count":8,"mse":"0","predictions":[str(i) for i in range(1,9)]},
        "validation":{"count":4,"mse":"0","predictions":["9","10","11","12"]},
        "test":{"count":4,"mse":"0","predictions":["13","14","15","16"]}}}},
      "testMseDifferenceSafeMinusEventOnly":"100","resultKind":"SYNTHETIC_FIXED_EXPERIMENT",
      "budgetUsed":{"fitsPerVariant":1,"variants":2},"nativeExecution":"NOT_RUN","AIComparison":"NOT_PERFORMED",
      "scope":"Illustrates late feature correction in a fixed split; no market return, causal effect or general ML advantage claim."}
    put("fixtures/pipeline-expected.json",result)
    null_samples=copy.deepcopy(samples)
    for row in null_samples:row["initialFeature"]=row["correctedFeature"]
    put("fixtures/pipeline-null-data.json",{"schema":"timeleak.pipeline-data/v1","synthetic":True,"license":"CC0-1.0","samples":null_samples})
    null_result=copy.deepcopy(result)
    null_result["results"]["safe"]=copy.deepcopy(result["results"]["eventOnly"])
    null_result["testMseDifferenceSafeMinusEventOnly"]="0"
    put("fixtures/pipeline-null-expected.json",null_result)


def chain():
    h=lambda label:sha(label.encode("ascii"))
    rows=[{"recordId":f"block-{100+i}-v1","ingestRevision":i+1,"supersedes":None,"blockHeight":100+i,
           "blockHash":h(f"synthetic-block-{100+i}"),"parentHash":h(f"synthetic-block-{99+i}"),
           "effectiveAt":f"2026-01-01T00:0{i}:00Z","observedAt":f"2026-01-01T00:0{i}:00Z",
           "publicationAt":None,"valueTicks":10000+i*100,"volumeLots":i+1} for i in range(3)]
    base={"schema":"timeleak.profile/v1","profileId":"synthetic-chain-ticks/v1","synthetic":True,"network":"synthetic-only",
       "policyVersion":"1.0.0","asOf":"2026-01-01T00:04:00Z","maxAgeSeconds":180,"expectedHeights":[100,101,102],
       "reportedHeadHeight":102,"maxLagBlocks":2,"cutoffIngestRevision":4,
       "declaration":{"datasetSha256":"0"*64,"provenance":"allow","useLicense":"allow","licenseStatement":"CC0-1.0","ownerLabel":"synthetic-author"}}
    allpass={"rowQuality":"PASS","coverage":"PASS","freshness":"PASS","provenance":"PASS","useLicense":"PASS"}
    specs=[]
    def case(name, outcome, cause="none", *, values=None, edit=None, ack=True, axes=None):
        content=copy.deepcopy(rows if values is None else values)
        raw=b"".join(canonical(r) if type(r) is dict else r for r in content)
        profile=copy.deepcopy(base)
        profile["declaration"]["datasetSha256"]=sha(raw)
        if edit:edit(profile)
        put(f"fixtures/admission/{name}.jsonl",raw,raw=True)
        put(f"fixtures/admission/{name}.profile.json",profile)
        specs.append({"caseId":name,"dataset":f"fixtures/admission/{name}.jsonl","profile":f"fixtures/admission/{name}.profile.json",
                      "acknowledge":ack,"expectedOutcome":outcome,"expectedCause":cause,
                      "expectedAxes":dict(allpass,**(axes or {})) if outcome!="INCOMPLETE" else None})
    case("valid","ADMIT")
    case("unacknowledged","HOLD","rights",ack=False,axes={"provenance":"UNKNOWN","useLicense":"UNKNOWN"})
    case("unknown-rights","HOLD","rights",edit=lambda p:p["declaration"].update(useLicense="unknown"),axes={"useLicense":"UNKNOWN"})
    case("unknown-provenance","HOLD","rights",edit=lambda p:p["declaration"].update(provenance="unknown"),axes={"provenance":"UNKNOWN"})
    case("absent-declaration","HOLD","rights",edit=lambda p:p.update(declaration=None),axes={"provenance":"UNKNOWN","useLicense":"UNKNOWN"})
    case("gap","REJECT","coverage",values=[rows[0],rows[2]],axes={"coverage":"FAIL"})
    case("unknown-grid","HOLD","coverage",edit=lambda p:p.update(expectedHeights=None),axes={"coverage":"UNKNOWN"})
    case("stale","REJECT","freshness",edit=lambda p:p.update(asOf="2026-01-01T01:00:00Z"),axes={"freshness":"FAIL"})
    case("unknown-head","HOLD","freshness",edit=lambda p:p.update(reportedHeadHeight=None),axes={"freshness":"UNKNOWN"})
    case("indexer-lag","REJECT","freshness",edit=lambda p:p.update(reportedHeadHeight=110),axes={"freshness":"FAIL"})
    bad=copy.deepcopy(rows);bad[2]["observedAt"]="2026-01-01T00:05:00Z"
    case("future-observation","REJECT","freshness",values=bad,axes={"freshness":"FAIL"})
    bad=copy.deepcopy(rows);bad[1]["valueTicks"]=0
    case("invalid-row","REJECT","row-quality",values=bad,axes={"rowQuality":"FAIL","coverage":"FAIL"})
    revision=copy.deepcopy(rows[1]);revision.update(recordId="block-101-v2",ingestRevision=4,supersedes="block-101-v1",observedAt="2026-01-01T00:03:00Z",valueTicks=9000)
    case("late-revision","ADMIT",values=rows+[revision])
    case("before-revision","ADMIT",values=rows+[revision],edit=lambda p:p.update(cutoffIngestRevision=3))
    bad=copy.deepcopy(revision);bad["supersedes"]="missing-record"
    case("broken-lineage","REJECT","lineage",values=rows+[bad],axes={"rowQuality":"FAIL"})
    reorg=copy.deepcopy(revision);reorg["blockHash"]=h("synthetic-reorg-101")
    case("reorg-unresolved","REJECT","lineage",values=rows+[reorg],axes={"coverage":"FAIL"})
    case("reorg-unknown-grid","REJECT","lineage",values=rows+[reorg],edit=lambda p:p.update(expectedHeights=None),axes={"coverage":"FAIL"})
    bad=copy.deepcopy(revision);bad["ingestRevision"]=3
    case("duplicate-revision","REJECT","row-quality",values=rows+[bad],axes={"rowQuality":"FAIL"})
    case("binding-mismatch","REJECT","rights",edit=lambda p:p["declaration"].update(datasetSha256="0"*64),axes={"provenance":"UNKNOWN","useLicense":"UNKNOWN"})
    bad=copy.deepcopy(rows);bad[1]["surpriseField"]=1
    case("schema-drift-row","REJECT","row-quality",values=bad,axes={"rowQuality":"FAIL","coverage":"FAIL"})
    case("denied-rights","REJECT","rights",edit=lambda p:p["declaration"].update(useLicense="deny"),axes={"useLicense":"FAIL"})
    case("unsupported-profile","INCOMPLETE","row-quality",edit=lambda p:p.update(policyVersion="2.0.0"))
    put("fixtures/admission-cases.json",{"schema":"timeleak.admission-cases/v1","cases":specs})
    old=copy.deepcopy(base);old["declaration"]["datasetSha256"]=sha(b"".join(canonical(r) for r in rows));old.update(schema="timeleak.profile/v0",schemaVersion=0)
    put("fixtures/profile-v0.json",old)


def schemas():
    def obj(properties):return {"type":"object","required":list(properties),"properties":properties,"additionalProperties":False}
    def string(**kw):return dict(type="string",**kw)
    def num(low=0,high=2**63-1):return {"type":"integer","minimum":low,"maximum":high}
    def enum(*values):return {"enum":list(values)}
    def arr(items,low=0,high=4096):return {"type":"array","items":items,"minItems":low,"maxItems":high}
    sha_type=string(pattern=r"^[a-f0-9]{64}(?![\s\S])")
    time=string(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{6})?Z(?![\s\S])")
    whole_time=string(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z(?![\s\S])")
    ident=string(pattern=r"^[a-z0-9][a-z0-9-]{0,63}(?![\s\S])")
    nullable=lambda x:{"anyOf":[x,{"type":"null"}]}
    source=obj({"kind":{"const":"synthetic"},"licenseStatement":{"const":"CC0-1.0"}})
    temporal=obj({"convention":{"const":"explicit-fixture-revisions-not-publication"},"maximumAdmittedRevision":num(1,4096),"publicationAt":{"type":"null"}})
    tolerance={"const":{"kind":"rational-exact","absolute":"0","relative":"0"}}
    descriptor=obj({"path":string(minLength=1,maxLength=240),"sha256":sha_type,"schema":string(minLength=1,maxLength=256)})
    contract=lambda name:obj({"id":{"const":f"urn:timeleak:{name}:v1"},"sha256":sha_type})
    recipe=obj({"schema":{"const":"timeleak.recipe/v1"},"contract":contract("recipe"),"recipeId":enum("fixed-leakage-ols/v1","temporal-corpus/v1"),
      "dataset":descriptor,"config":descriptor,"code":obj({"baselineCommit":{"const":BASE_COMMIT},"files":{
        "type":"array","prefixItems":[obj({"path":{"const":name},"sha256":sha_type}) for name in CODE_FILES],"items":False,"minItems":len(CODE_FILES),"maxItems":len(CODE_FILES)},"bundleSha256":sha_type}),
      "temporal":temporal,"environment":obj({"implementation":{"const":"CPython"},"pythonMajorMinor":enum("3.12","3.13","3.14"),"policy":{"const":"exact-major-minor"}}),
      "seed":num(0,2**32-1),"tolerances":tolerance,"expectedOutputSha256":sha_type,"source":source})
    manifest=obj({"schema":{"const":"timeleak.manifest/v1"},"contract":contract("manifest"),"complete":{"const":True},"recipeId":recipe["properties"]["recipeId"],"recipeSha256":sha_type,
      "inputs":obj({"datasetSha256":sha_type,"configSha256":sha_type,"codeBundleSha256":sha_type}),"source":source,"baselineCommit":{"const":BASE_COMMIT},"temporal":temporal,
      "environmentActual":obj({key:string(minLength=1,maxLength=128) for key in ("implementation","pythonVersion","system","machine")}),"seed":num(0,2**32-1),"tolerances":tolerance,
      "result":obj({"file":{"const":"result.json"},"sha256":sha_type,"expectedSha256":sha_type,"status":enum("MATCH","MISMATCH")}),"nativeExecution":{"const":"NOT_RUN"}})
    declaration=obj({"datasetSha256":sha_type,"provenance":enum("allow","deny","unknown"),"useLicense":enum("allow","deny","unknown"),"licenseStatement":string(minLength=1,maxLength=256),"ownerLabel":ident})
    profile=obj({"schema":{"const":"timeleak.profile/v1"},"profileId":{"const":"synthetic-chain-ticks/v1"},"synthetic":{"const":True},"network":{"const":"synthetic-only"},"policyVersion":{"const":"1.0.0"},
      "asOf":whole_time,"maxAgeSeconds":num(0,604800),"expectedHeights":nullable(dict(arr(num(0,10**9),1,1000),uniqueItems=True)),"reportedHeadHeight":nullable(num(0,10**9)),"maxLagBlocks":num(0,4096),"cutoffIngestRevision":num(1,4096),"declaration":nullable(declaration)})
    row=obj({"recordId":ident,"ingestRevision":num(1,4096),"supersedes":nullable(ident),"blockHeight":num(0,10**9),"blockHash":sha_type,"parentHash":sha_type,
             "effectiveAt":whole_time,"observedAt":whole_time,"publicationAt":nullable(whole_time),"valueTicks":num(1,10**9),"volumeLots":num(0,10**9)})
    expected=obj({"status":enum("KNOWN","NOT_KNOWN","DENIED"),"operationId":nullable(ident),"tickSizeMicros":nullable(num(1,10**9)),"publicationAt":nullable(time)})
    correction=obj({"revision":num(1,4096),"operationId":ident,"effectiveFrom":time,"effectiveTo":time,"tickSizeMicros":num(1,10**9),"contractMultiplierMicros":num(1,10**9),"observedAt":time,"publicationAt":nullable(time),"sourceLabel":ident})
    corpus=obj({"schema":{"const":"timeleak.temporal-corpus/v1"},"license":{"const":"CC0-1.0"},"source":{"const":"independently-authored-synthetic"},
      "corrections":arr(correction,1,4096),"queries":arr(obj({"caseId":ident,"effectiveAt":time,"knownThroughRevision":num(0,4097),"expected":expected}),1,4096),
      "historyCases":arr(obj({"caseId":ident,"afterRevision":num(0,5000),"headRevision":num(0,5000),"returnedRevisions":arr(num(0,5000),0,18),"expected":enum("ACCEPT","DENY")}),0,128)})
    sample=obj({"decisionIndex":num(0,4096),"cutoffIngestRevision":num(1,4096),"initialFeature":num(-10**6,10**6),"correctedFeature":num(-10**6,10**6),"correctionIngestRevision":num(1,8192),"label":num(-10**6,10**6),"publicationAt":{"type":"null"}})
    pipeline_data=obj({"schema":{"const":"timeleak.pipeline-data/v1"},"synthetic":{"const":True},"license":{"const":"CC0-1.0"},"samples":arr(sample,6,768)})
    pipeline_config=obj({"schema":{"const":"timeleak.pipeline-config/v1"},"algorithm":{"const":"ols-one-feature/v1"},"trainCount":num(2,256),"validationCount":num(2,256),"testCount":num(2,256),
      "seed":num(0,2**32-1),"budget":{"const":{"fitsPerVariant":1,"variants":2}},"featureSelection":{"const":"predeclared"},"tuning":{"const":"none"},"temporalConvention":{"const":"fixture-ingest-revision-not-publication"}})
    axis=obj({"status":enum("PASS","FAIL","UNKNOWN"),"basis":string(minLength=1,maxLength=128),"reason":string(minLength=1,maxLength=128)})
    admission_report=obj({"schema":{"const":"timeleak.admission-report/v1"},"profileVersion":{"const":"1.0.0"},"outcome":enum("ADMIT","HOLD","REJECT"),"complete":{"const":True},
      "axes":obj({key:axis for key in ("rowQuality","coverage","freshness","provenance","useLicense")}),"dataSha256":sha_type,"profileSha256":sha_type,
      "declarationBinding":{"type":["boolean","null"]},"acknowledged":{"type":"boolean"},"cutoffIngestRevision":num(1,4096),
      "freshnessContext":obj({"asOf":whole_time,"latestObservedAt":nullable(whole_time),"ageSeconds":nullable(num(-3155760000,3155760000)),"reportedHeadHeight":nullable(num(0,10**9)),"lagBlocks":nullable(num(-10**9,10**9))}),
      "coverageContext":obj({"expectedHeights":nullable(arr(num(0,10**9),1,1000)),"selectedHeights":arr(num(0,10**9)),"parentMismatch":{"type":"boolean"}}),
      "counts":obj({key:num(0,4096) for key in ("physicalRows","acceptedVersions","quarantined","selected")}),"selectedRows":arr(row),
      "quarantine":arr(obj({"line":num(1,4096),"offset":num(0,2097152),"byteLength":num(0,2097152),"rawSha256":sha_type,"reason":string(minLength=1,maxLength=128)})),
      "publicationUnknownCount":num(0,4096),"unproven":{"const":["legal-rights","identity","authenticity","external-chain-completeness","finality","actual-source-freshness"]},
      "nativeExecution":{"const":"NOT_RUN"},"scope":string(minLength=1,maxLength=256)})
    native_capture=obj({"schema":{"const":"timeleak.native-capture/v1"},"baselineCommit":{"const":BASE_COMMIT},"planSha256":sha_type,
      "producer":obj({"kind":enum("SYNTHETIC_CONTROL","EXTERNAL_CAPTURE"),"label":string(minLength=1,maxLength=128,pattern=r"^[^\x00-\x1f]+(?![\s\S])")}),
      "steps":arr(obj({"stepId":string(minLength=1,maxLength=96,pattern=r"^[^\x00-\x1f]+(?![\s\S])"),"requestSha256":sha_type,"exitCode":num(0,255),
                       "stdout":string(maxLength=32768),"stderr":string(maxLength=32768)}),1,128)})
    for name,spec in [("recipe",recipe),("manifest",manifest),("profile",profile),("chain-row",row),("temporal-corpus",corpus),("pipeline-data",pipeline_data),("pipeline-config",pipeline_config),("admission-report",admission_report),("native-capture",native_capture)]:
        spec.update({"$schema":"https://json-schema.org/draft/2020-12/schema","$id":f"urn:timeleak:{name}:v1","title":f"TimeLeak {name} v1"})
        put(f"schemas/{name}.schema.json",spec)


def recipes():
    inventory=code_inventory()
    for name,recipe_id,dataset,config,output,cutoff in [
      ("pipeline","fixed-leakage-ols/v1","pipeline-data.json","pipeline-config.json","pipeline-expected.json",16),
      ("pipeline-null","fixed-leakage-ols/v1","pipeline-null-data.json","pipeline-config.json","pipeline-null-expected.json",16),
      ("temporal","temporal-corpus/v1","temporal-corpus.json","oracle-config.json","temporal-expected.json",3)]:
        import json
        data=json.loads((HERE/"fixtures"/dataset).read_bytes());conf=json.loads((HERE/"fixtures"/config).read_bytes())
        value={"schema":"timeleak.recipe/v1","contract":contract_reference("recipe"),"recipeId":recipe_id,
          "dataset":{"path":"fixtures/"+dataset,"sha256":sha((HERE/"fixtures"/dataset).read_bytes()),"schema":data["schema"]},
          "config":{"path":"fixtures/"+config,"sha256":sha((HERE/"fixtures"/config).read_bytes()),"schema":conf["schema"]},
          "code":{"baselineCommit":BASE_COMMIT,"files":inventory,"bundleSha256":sha(canonical(inventory))},
          "temporal":{"convention":"explicit-fixture-revisions-not-publication","maximumAdmittedRevision":cutoff,"publicationAt":None},
          "environment":{"implementation":"CPython","pythonMajorMinor":"3.13","policy":"exact-major-minor"},"seed":0,
          "tolerances":{"kind":"rational-exact","absolute":"0","relative":"0"},"expectedOutputSha256":sha((HERE/"fixtures"/output).read_bytes()),
          "source":{"kind":"synthetic","licenseStatement":"CC0-1.0"}}
        put(f"fixtures/{name}.recipe.json",value)


if __name__=="__main__":
    temporal();pipeline();chain();schemas();recipes()
    put("contracts.lock.json",{"schema":"timeleak.contract-catalog/v1","contracts":[dict(contract_reference(name),path=f"schemas/{name}.schema.json") for name in ("recipe","manifest","profile","chain-row","temporal-corpus","pipeline-data","pipeline-config","admission-report","native-capture")]})
    print("Authored literal fixtures, nine schemas and three byte-bound recipes; no runner/native execution.")
