"""TimeLeak offline example CLI. Never launches native code, CI or a network call."""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import sys
import zipfile

# Support isolated (-I -S) execution of this self-contained, adjacent-module kit.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tl_admission
import tl_compare
import tl_evidence
import tl_oracle
import tl_triage
from tl_common import (DATA_CAP, HERE, VERSION, Problem, asset, canonical, fresh_output, migration,
                       need, read_bytes, read_json, recheck, sha, write_json, write_new)


def _page(corpus: dict, report: dict) -> str:
    # The browser selects precomputed oracle rows. It implements no temporal query.
    data = json.dumps({"corpus": corpus, "report": report}, ensure_ascii=True).replace("<", "\\u003c")
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TimeLeak · what could this decision know?</title><style>
:root{color-scheme:light;font-family:system-ui,sans-serif;background:#f4f1e9;color:#162d39}*{box-sizing:border-box}
body{margin:0}main{max-width:1050px;margin:auto;padding:40px 24px}header{border-top:5px solid #e4ab45;padding-top:24px}
.eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:2px;color:#526568}h1{max-width:770px;font-size:clamp(32px,5vw,58px);line-height:1.08;letter-spacing:-2px;margin:18px 0}
p{line-height:1.6}.boundary{border:1px solid #b87927;background:#fff6df;border-radius:8px;padding:12px 16px;font-size:14px}.grid{display:grid;grid-template-columns:1.2fr 1fr;gap:24px;margin:28px 0}
section{background:#fff;border:1px solid #d7dedb;padding:24px;border-radius:12px}h2{font-size:20px;margin:0 0 18px}label{display:block;font-weight:600;margin-bottom:12px}select,input{width:100%;padding:12px;font:inherit}
input{padding:0;accent-color:#076d68;margin:16px 0}.number{font-size:52px;letter-spacing:-2px;color:#076d68}.muted{color:#526568;font-size:14px}.kv{display:grid;grid-template-columns:130px 1fr;gap:10px;padding:12px 0;border-top:1px solid #e7ece9;overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;border-bottom:1px solid #e7ece9;padding:10px 8px}.scroll{overflow:auto}.pill{font-size:12px;font-weight:700;color:#076d68}footer{font-size:13px;color:#526568;padding:20px 0}code{font-size:12px;overflow-wrap:anywhere}
@media(max-width:700px){main{padding:24px 14px}.grid{grid-template-columns:1fr;gap:14px}section{padding:18px}.kv{grid-template-columns:110px 1fr}th,td{padding:8px 5px}}
</style><main><header><div class="eyebrow">TimeLeak / an offline reference example</div><h1>What could this decision know?</h1>
<p>Move between explicit committed-revision fixture cutoffs. A later correction can change a newer answer while the earlier answer keeps its original provenance.</p>
<div class="boundary"><strong>Independent fixture oracle.</strong> Native C#/PostgreSQL comparison: <strong>NOT RUN</strong>. These are synthetic expected values, not a new temporal core, real market data or proof of source publication.</div></header>
<div class="grid"><section><h2>Choose a decision</h2><label for="case">Fixture case</label><select id="case"></select><input aria-label="Fixture case position" id="slider" type="range" min="0" step="1">
<div id="context"></div><p class="muted">The slider selects recorded oracle cases; it does not issue a query or run the native core.</p></section>
<section><div class="eyebrow">Expected visible tick size · integer micros</div><div id="value" class="number"></div><div id="status" class="pill"></div><div id="details"></div>
<p class="muted">UNKNOWN publication stays UNKNOWN. Receipt <code>observedAt</code> never becomes publication time.</p></section></div>
<section><h2>Literal corrections</h2><div class="scroll"><table><thead><tr><th>Revision</th><th>Operation</th><th>Effective from</th><th>Observed receipt</th><th>Publication</th></tr></thead><tbody id="events"></tbody></table></div></section>
<footer>Corpus and oracle report are embedded, with no network, feed, key or hosted service. Same input is exported as native v1 vectors; actual native integration remains open.</footer></main>
<script id="fixture" type="application/json">__DATA__</script><script>
const {corpus,report}=JSON.parse(document.getElementById('fixture').textContent);
const select=document.getElementById('case'),slider=document.getElementById('slider');slider.max=corpus.queries.length-1;
function kv(parent,key,value){const row=document.createElement('div');row.className='kv';for(const s of[key,String(value)]){const cell=document.createElement('span');cell.textContent=s;row.appendChild(cell)}parent.appendChild(row)}
corpus.queries.forEach((q,i)=>{const option=document.createElement('option');option.value=i;option.textContent=q.caseId;select.appendChild(option)});
for(const r of corpus.corrections){const tr=document.createElement('tr');for(const value of[r.revision,r.operationId,r.effectiveFrom,r.observedAt,r.publicationAt??'UNKNOWN']){const td=document.createElement('td');td.textContent=value;tr.appendChild(td)}document.getElementById('events').appendChild(tr)}
function show(i){select.value=i;slider.value=i;const q=corpus.queries[i],r=report.points[i].actual,c=document.getElementById('context'),d=document.getElementById('details');c.replaceChildren();d.replaceChildren();kv(c,'Effective instant',q.effectiveAt);kv(c,'Known through',q.knownThroughRevision);document.getElementById('value').textContent=r.tickSizeMicros??'—';document.getElementById('status').textContent=r.status;kv(d,'Origin operation',r.operationId??'NONE');kv(d,'Publication',r.publicationAt??'UNKNOWN');kv(d,'Oracle / literal',report.points[i].matches?'MATCH':'MISMATCH')}
select.addEventListener('change',()=>show(Number(select.value)));slider.addEventListener('input',()=>show(Number(slider.value)));show(0);
</script></html>""".replace("__DATA__", data)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("corpus", "demo"):
        p = sub.add_parser(name)
        p.add_argument("--corpus", type=Path, default=HERE/"fixtures/temporal-corpus.json")
        p.add_argument("--out", type=Path, required=True)
    for name in ("admit", "export-adapters"):
        p = sub.add_parser(name)
        p.add_argument("--dataset", type=Path, required=True)
        p.add_argument("--profile", type=Path, required=True)
        p.add_argument("--ack-declaration", action="store_true")
        p.add_argument("--out", type=Path, required=True)
    for name in ("run", "verify", "reproduce"):
        p = sub.add_parser(name)
        p.add_argument("--recipe", type=Path, required=True)
        if name in ("verify", "reproduce"):
            p.add_argument("--run", type=Path, required=True)
        if name in ("run", "reproduce"):
            p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("inspect-manifest")
    p.add_argument("--manifest", type=Path, required=True)
    p = sub.add_parser("migrate")
    p.add_argument("--kind", choices=("recipe", "profile"), required=True)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("triage")
    p.add_argument("--cases", type=Path, default=HERE/"fixtures/admission-cases.json")
    p.add_argument("--predictions", type=Path)
    p = sub.add_parser("bundle")
    p.add_argument("--out", type=Path, required=True)
    for name in ("capture-plan", "compare-native"):
        p = sub.add_parser(name)
        p.add_argument("--corpus", type=Path, default=HERE/"fixtures/native-comparison-corpus.json")
        p.add_argument("--out", type=Path, required=True)
        if name == "compare-native":
            p.add_argument("--capture", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        code = 0
        if args.command == "capture-plan":
            result = tl_compare.export_plan(args.corpus, args.out)
        elif args.command == "compare-native":
            result = tl_compare.compare_files(args.corpus, args.capture, args.out)
            code = 0 if result["status"] == "MATCH" else 2
        elif args.command in ("corpus", "demo"):
            raw = read_bytes(args.corpus)
            corpus = read_json(args.corpus)
            report = tl_oracle.evaluate(corpus)
            out = fresh_output(args.out, (args.corpus,))
            write_json(out/"native-vectors.json", tl_oracle.native_contract_vectors(corpus))
            if args.command == "demo":
                write_new(out/"index.html", _page(corpus, report).encode("utf-8"), DATA_CAP)
            recheck(args.corpus, sha(raw))
            write_json(out/"oracle-report.json", dict(report, corpusSha256=sha(raw)))
            result = {"status": report["status"], "nativeExecution": "NOT_RUN", "points": len(report["points"]),
                      "historyCases": len(report["history"]), "out": str(out)}
            code = 0 if report["status"] == "PASS" else 2
        elif args.command == "admit":
            profile_raw = read_bytes(args.profile)
            report = tl_admission.assess(args.dataset, read_json(args.profile), args.ack_declaration)
            out = fresh_output(args.out, (args.dataset, args.profile))
            write_json(out/"quarantine.json", report["quarantine"], DATA_CAP)
            recheck(args.profile, sha(profile_raw))
            recheck(args.dataset, report["dataSha256"], DATA_CAP)
            write_json(out/"assessment.json", report, 4*DATA_CAP)
            result = {"outcome": report["outcome"], "nativeExecution": "NOT_RUN", "dataSha256": report["dataSha256"], "out": str(out)}
            code = 0 if report["outcome"] == "ADMIT" else 2
        elif args.command == "export-adapters":
            result = tl_admission.export_adapters(args.dataset, read_json(args.profile), args.out, args.ack_declaration)
        elif args.command == "run":
            result = tl_evidence.run(args.recipe, args.out)
            code = 0 if result["result"]["status"] == "MATCH" else 2
        elif args.command == "verify":
            result = tl_evidence.verify(args.recipe, args.run)
        elif args.command == "reproduce":
            result = tl_evidence.reproduce(args.recipe, args.run, args.out)
        elif args.command == "inspect-manifest":
            manifest = tl_evidence.validate_manifest(read_json(args.manifest))
            result = {"schema": "timeleak.consumer-inspection/v1", "validation": "STRUCTURAL_ONLY", "manifestSha256": sha(read_bytes(args.manifest)),
                      "recipeId": manifest["recipeId"], "outputSha256": manifest["result"]["sha256"], "nativeExecution": "NOT_RUN",
                      "scope": "Version/structure/digest syntax only; use verify for actual recipe and output byte bindings."}
        elif args.command == "migrate":
            value, receipt = migration(read_json(args.input), args.kind)
            if args.kind == "profile":
                tl_admission.validate_profile(value)
            else:
                tl_evidence.validate_recipe(value)
            out = fresh_output(args.out, (args.input,))
            write_json(out/(args.kind+".json"), value)
            write_json(out/"migration.json", receipt)
            result = receipt
        elif args.command == "triage":
            index = read_json(args.cases)
            result = tl_triage.score(index["cases"], None if args.predictions is None else read_json(args.predictions))
        elif args.command == "bundle":
            inventory = read_json(HERE/"distribution-files.json")
            need(inventory.get("schema") == "timeleak.distribution/v1" and type(inventory.get("files")) is list
                 and 1 <= len(inventory["files"]) <= 128, "DISTRIBUTION_INVENTORY")
            paths = inventory["files"]
            need(len(paths) == len(set(paths)), "DISTRIBUTION_DUPLICATE")
            bodies = {name: read_bytes(asset(HERE, name), DATA_CAP) for name in paths}
            need(sum(map(len, bodies.values())) <= 8*DATA_CAP, "DISTRIBUTION_BYTES")
            out = fresh_output(args.out, tuple(asset(HERE, name) for name in paths))
            manifest = {"schema": "timeleak.source-bundle/v1", "version": VERSION, "nativeCodeIncluded": False,
                        "files": [{"path": name, "sha256": sha(body), "bytes": len(body)} for name, body in sorted(bodies.items())]}
            archive_path = out/("timeleak-offline-"+VERSION+".zip")
            with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
                for name, body in sorted(bodies.items()):
                    entry = zipfile.ZipInfo("timeleak/"+name, date_time=(2026, 11, 23, 0, 0, 0))
                    entry.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(entry, body)
                archive.writestr("timeleak/SOURCES.json", canonical(manifest))
            for name, body in bodies.items():
                recheck(asset(HERE, name), sha(body), DATA_CAP)
            result = dict(manifest, archiveSha256=sha(read_bytes(archive_path, 8*DATA_CAP)))
            write_json(out/"bundle-manifest.json", result)
        else:
            raise Problem("COMMAND_UNSUPPORTED")
        print(json.dumps(result, sort_keys=True, ensure_ascii=True, allow_nan=False))
        return code
    except (Problem, OSError, ValueError, KeyError, TypeError) as exc:
        reason = exc.code if isinstance(exc, Problem) else type(exc).__name__.upper()
        print(json.dumps({"schema": "timeleak.error/v1", "status": "INCOMPLETE", "reason": reason,
                          "nativeExecution": "NOT_RUN"}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
