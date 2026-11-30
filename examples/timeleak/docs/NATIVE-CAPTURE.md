# Compare a supplied native CLI capture

`capture-plan` and `compare-native` prepare and compare **supplied frames**.
Neither command executes .NET, PostgreSQL, a shell, a network request or CI.
Matching bytes do not authenticate a producer or satisfy native host admission.
The native integration gate remains open.

```sh
python -I -S -B timeleak.py capture-plan --out artifacts/plan-01
python -I -S -B timeleak.py compare-native --capture captured.json --out artifacts/comparison-01
```

The default `fixtures/native-comparison-corpus.json` contains seventeen original
synthetic corrections and thirteen literal point cases. Its first three
corrections preserve the demo's late/equal/reordered receipt cases. Fourteen
disjoint later intervals exercise an actual second history page. Publication
metadata stays separate. This is a specification, not captured native execution.

The plan has 37 ordered steps: an empty head, seventeen sequential commits,
an identical first-operation replay, the unchanged final head, thirteen point
queries, history pages after 0/16/17 and a future-history denial. It requires a
fresh isolated empty SYNTH store, sequential steps and no concurrent writers.
Only an independently admitted lane may execute it. Native concurrency,
crash/retry, SQL constraints and full baseline tests remain separate work.

Each step has a structured `request` with `command`, `argumentsAfterUrl` and
`correctionInput`. An ingest requires a local JSON file with exactly that input;
the plan supplies no executable shell text or URL. `requestSha256` hashes
canonical TimeLeak JSON bytes (ASCII, sorted keys, compact separators, terminal
LF). `planSha256` hashes the complete canonical plan, including expectations and
the exact raw corpus hash. Pass the same `--corpus` to both commands to select
another corpus. Plans support at most 32 corrections, 64 queries and 128 steps.

The capture is one UTF-8 JSON file with this structure:

```json
{
  "schema": "timeleak.native-capture/v1",
  "baselineCommit": "72d1225c304fb2bd963a41364fbc90b06c90875a",
  "planSha256": "<SHA256 of capture-plan.json>",
  "producer": {"kind": "EXTERNAL_CAPTURE", "label": "operator-assertion"},
  "steps": [
    {
      "stepId": "<exact plan stepId>",
      "requestSha256": "<exact plan requestSha256>",
      "exitCode": 0,
      "stdout": "<original CLI stdout as a JSON string>",
      "stderr": ""
    }
  ]
}
```

These placeholders are not valid input. Supply every step once and in order.
`SYNTHETIC_CONTROL` is the other producer kind; local tests use it exclusively.
Both kinds remain **UNVERIFIED assertions**. No capture label becomes admitted
execution evidence through this tool.

The comparator checks every response field against the pinned C# contract:
string-valued Int64s, canonical six-fraction UTC times, correction intent,
original receipt revision/source, point cutoff/effective time/value/origin,
KNOWN versus NOT_KNOWN/null, replay identity and full ordered history receipts.
It checks CLI exit codes: local invalid cutoff 2, server denial 3, success 0.
UNAVAILABLE, invented values, missing pages, rewritten receipts and wrong exit
codes cannot match. Publication never enters native v1 frames.

MATCH exits 0. A complete comparison with mismatches exits 2 and lists field
paths. Invalid structure/version/binding/step sequence or I/O failure is
INCOMPLETE/1 and cannot produce a completed comparison. Duplicate JSON keys,
BOMs, nonfinite numbers and trailing JSON are rejected. File cap: 1 MiB;
stdout/stderr frame cap: 32 KiB UTF-8 each; step cap: 128. The schema counts
characters; the runtime also enforces the stricter UTF-8 byte cap and semantic
ordering/bindings.

`comparison.json` is written last after corpus, capture and comparison-code
rechecks. It binds original input hashes, plan, baseline and the eight-module
code inventory. Even MATCH retains authentication UNVERIFIED and native gate
NOT_SATISFIED_BY_CAPTURE_COMPARISON. Actual lane qualification and execution
provenance must be retained separately; this tool cannot supply them.
