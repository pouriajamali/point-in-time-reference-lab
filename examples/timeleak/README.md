# TimeLeak offline examples

See how a late correction changes a later answer, bind an evaluation to its exact
inputs, and keep a synthetic dataset on HOLD when required evidence is unknown.

This is an example/tooling extension of the existing Point-in-Time Reference Lab.
The C#/.NET11/PostgreSQL temporal core is reused, unchanged. Python supplies an
**independent fixture oracle**, evidence recipes and a synthetic dataset profile;
it is not an alternative temporal database. The browser displays precomputed
oracle cases. **Native integration has not run and remains an open gate.**

Use CPython **3.13** for the supplied exact-environment recipes. The CLI and tests
need only the standard library: no installation, feed, key, database, account,
GPU, paid service, network or CI. Run commands from this directory, including
when it is extracted from the standalone source bundle. Every output path must
be fresh; retained failures are never silently overwritten.

```sh
python -I -S -B timeleak.py demo --out artifacts/demo-01
python -I -S -B timeleak.py run --recipe fixtures/pipeline.recipe.json --out artifacts/run-01
python -I -S -B timeleak.py verify --recipe fixtures/pipeline.recipe.json --run artifacts/run-01
python -I -S -B timeleak.py reproduce --recipe fixtures/pipeline.recipe.json --run artifacts/run-01 --out artifacts/reproduced-01
```

Open `artifacts/demo-01/index.html` directly in a browser. Expected oracle summary:
`PASS`, 13 point cases, 11 history cases, `nativeExecution: NOT_RUN`. A successful
evaluation/reproduction reports `MATCH`; the generated manifest includes the
schema version/digest, input/code/config/output bindings, cutoff convention,
environment, seed and tolerance. `MATCH` is a scoped reproduction result, not
proof of data truth, provenance, legal rights, causal validity or native execution.

The predeclared synthetic OLS experiment uses 8 train, 4 validation and 4 test
rows, exactly one fit per variant and no tuning. Literal expected test MSE is
100 for the honest available feature and 0 for the retrospectively corrected
feature. This illustrates artificially favorable evaluation with leakage;
it does not demonstrate trading performance or an AI improvement. A separate
null-effect control is tested and retained.

```sh
python -I -S -B timeleak.py run --recipe fixtures/pipeline-null.recipe.json --out artifacts/null-control-01
```

That predeclared unchanged-feature control expects zero test-error difference;
it is a retained result, not a retuned variant selected after the test outcome.

## Dataset admission (CMP-05)

```sh
python -I -S -B timeleak.py admit --dataset fixtures/admission/valid.jsonl --profile fixtures/admission/valid.profile.json --ack-declaration --out artifacts/valid-01
python -I -S -B timeleak.py admit --dataset fixtures/admission/unknown-rights.jsonl --profile fixtures/admission/unknown-rights.profile.json --ack-declaration --out artifacts/hold-01
```

The first case expects `ADMIT`/exit0; the second expects `HOLD`/exit2 despite valid
rows. Without explicit acknowledgment even an allow/allow declaration stays
UNKNOWN. Known mechanical failure or a wrong dataset binding yields `REJECT`/2;
unsupported/malformed input or resource/I/O failure is incomplete/1.

The profile separates row quality, declared height coverage, observed freshness
and head lag, provenance declaration and use-license declaration. All data is
independently authored synthetic data. Reported head, source label and owner
assertions do not prove real chain completeness, finality, identity or rights.
Unknown publication time stays null. Dataset `ingestRevision` is **not** the
native core's committed `knowledgeRevision` and is not publication time.

```sh
python -I -S -B timeleak.py export-adapters --dataset fixtures/admission/valid.jsonl --profile fixtures/admission/valid.profile.json --ack-declaration --out artifacts/adapters-01
```

This emits a hash-bound flat bundle for the audited Admission OHLC-CSV contract,
an A1 Integrity input/manifest and a lineage/mapping receipt. It launches neither
upstream. The units and freshness meanings differ and are documented in the
bridge; valid wire shape does not certify equivalent outcomes or actual
integration. See [integration](docs/INTEGRATION.md).

## Validate and consume (CMP-04)

```sh
python -I -S -B test_timeleak.py
python -I -S -B timeleak.py inspect-manifest --manifest artifacts/run-01/manifest.json
python -I -S -B timeleak.py triage
python -I -S -B timeleak.py migrate --kind profile --input fixtures/profile-v0.json --out artifacts/migrated-01
python -I -S -B timeleak.py bundle --out artifacts/bundle-01
```

`inspect-manifest` checks version/schema digest and structure only; `verify`
also checks actual recipe/input/code/output bytes. The triage command with no
prediction file explicitly reports `DEFERRED_NO_MODEL_PREDICTIONS`: no model is
called and no suggestion can change admission. Migration supports only the named
v0 metadata rename, with a migration receipt; it is not a native SQL migration.

The local source ZIP includes only this independently usable example kit and a
source inventory with digests. It is not a native package, GitHub release or CI
artifact. Python allocation/time measurements are scoped to the synthetic scan
and environment; they are not total RSS or production scale guarantees.

- [Contracts and trust boundaries](docs/CONTRACTS.md)
- [Validation, failure controls and reproducibility](docs/VALIDATION.md)
- [Complete P0–P6 gates and remaining work](docs/PHASES.md)
- [Add a useful fixture or adapter](docs/CONTRIBUTING.md)
- [Versioned schema digests](contracts.lock.json)
- [Exact upstream audit pins](upstreams.lock.json)

Software is MIT, preserving the repository license. The original synthetic
fixture bytes and literal expectations are CC0-1.0; see [fixture declaration](FIXTURES-LICENSE.txt).
No private handoff, employer data, financial ledger or real market data belongs
in this kit. No current-commit hosted CI, native release, external adoption or
actual AI evaluation is claimed.

## Version 1.1: capture comparison and failure precedence

`capture-plan` exports a 37-step native CLI comparison specification, including
seventeen commits and a second history page. `compare-native` checks supplied
raw CLI frames against literal values, complete receipts, origin/cutoff and
rejection expectations. See [the capture format and commands](docs/NATIVE-CAPTURE.md).
All local matching controls are explicitly synthetic; no native process ran.

A known adjacent-parent contradiction now returns coverage FAIL/REJECT even when
the expected height grid is unknown. A consistent unknown grid remains HOLD.
Paired fixtures preserve that distinction. Recipes now bind eight modules and
have new code/schema digests; retain older 1.0 bundles with their own recipes.
Schema URNs remain v1; consumers must pin the exact schema digest.
