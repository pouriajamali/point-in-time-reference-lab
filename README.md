# Point-in-Time Instrument Reference Lab

[TimeLeak tick-rule cutoff comparison · timeleak-v1.1.0-tick-rule.2](https://github.com/pouriajamali/point-in-time-reference-lab/releases/tag/timeleak-v1.1.0-tick-rule.2) · Maintained by [Pouria Jamali](https://github.com/pouriajamali) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

Replay a synthetic instrument as it was known at a specific revision. This C#/.NET
API and CLI use PostgreSQL to keep two questions separate: **when does a value
apply?** and **which corrections could the query know?** A late correction can
change a newer answer while the earlier decision keeps its original input.

[Compare two tick-rule cutoffs](#quick-start-tick-rule-cutoff-comparison) · [Run TimeLeak 1.1.0 offline](#quick-start-timeleak-110-offline) · [Run the native PostgreSQL fixture](#run-the-preview) · [Report a bug or contribute](#feedback-and-contributions)

![TimeLeak synthetic fixture at January 15, 2024 UTC. Cutoff 1 returns the original tick size of 10,000 micros. Cutoff 2 includes the late correction and returns 5,000 micros.](docs/images/timeleak-knowledge-cutoff.png)

The offline demo uses synthetic data. The native lab runs on literal loopback.
`observedAt` records receipt metadata. It does not establish external publication
or database commit time.

**Author and maintainer:** Pouria Jamali · [MIT license for code](LICENSE) · [CC0-1.0 TimeLeak fixture declaration](https://github.com/pouriajamali/point-in-time-reference-lab/blob/73b220e28b0c71be9b2ff5bd84ebca6103b1295e/examples/timeleak/FIXTURES-LICENSE.txt)

## Quick start: tick-rule cutoff comparison

From a clone or the extracted source ZIP, use CPython 3.13 and run

```sh
cd examples/timeleak/tick-rule
python -B compare.py comparison-fixture.json --before 2 --after 3 > tick-rule-diff.json
python -B -m unittest -v test_compare.py
```

Two of six symbol–trade-date queries change from a two-unit tick to a one-unit
tick. The JSON identifies the selected rule and source receipt on each side.
Four rows stay out of the change list, including the correction's exclusive end
date. Replay at revision 2 using either the original or updated ledger and
compare the snapshot fingerprints to check for look-ahead.

[Input and output contract, replay and upgrade guide](examples/timeleak/tick-rule/README.md) · [Prior tick-rule release](https://github.com/pouriajamali/point-in-time-reference-lab/releases/tag/timeleak-v1.1.0-tick-rule.1)

## Quick start: TimeLeak 1.1.0 offline

[Download the TimeLeak 1.1.0 ZIP](https://raw.githubusercontent.com/pouriajamali/point-in-time-reference-lab/73b220e28b0c71be9b2ff5bd84ebca6103b1295e/releases/timeleak-1.1.0/timeleak-delivery-1.1.0.zip) · [Source and reproduction guide at the same commit](https://github.com/pouriajamali/point-in-time-reference-lab/tree/73b220e28b0c71be9b2ff5bd84ebca6103b1295e/docs/timeleak)

Use CPython **3.13** and save the ZIP as `timeleak-delivery-1.1.0.zip` in a fresh
folder. Run these commands from that folder. The optional browser view opens
locally. After the download, the example uses only the Python standard library.

```sh
python -I -c "import hashlib, pathlib, sys; sys.exit(0 if hashlib.sha256(pathlib.Path('timeleak-delivery-1.1.0.zip').read_bytes()).hexdigest() == '39e7f1ca59e6eb9fa722ae9bf2505615faee7310aaa62824a982ba4426a77076' else 'TimeLeak ZIP SHA-256 mismatch')"
python -I -m zipfile -e timeleak-delivery-1.1.0.zip .
cd timeleak-delivery-1.1.0/examples/timeleak
python -I -S -B timeleak.py demo --out quickstart
python -I -c "import json; from pathlib import Path; rows=json.loads(Path('quickstart/oracle-report.json').read_text(encoding='utf-8'))['points']; print(*((r['caseId'], r['actual']['tickSizeMicros']) for r in rows if r['caseId'] in ('old-cutoff', 'late-correction')), sep='\n')"
```

Expected output for the same effective instant, `2024-01-15T00:00:00Z`:

```text
('old-cutoff', 10000)
('late-correction', 5000)
```

At knowledge revision **1**, the earlier backtest sees the original tick size
of **10,000 micros**. The correction first becomes visible at revision **2**,
when the same effective instant returns **5,000 micros**. Keeping the earlier
cutoff therefore excludes the late correction from the earlier backtest.
Open `quickstart/index.html` or inspect `quickstart/oracle-report.json` for
the literal expectations and computed results.

This example runs the independent Python fixture oracle over synthetic data.
`PASS` exits with code `0` after the literal point and history expectations match.
The report marks native execution as `NOT_RUN`. For the C# API/CLI and real
PostgreSQL fixture, follow the [native preview instructions](#run-the-preview).

## Earlier native release: v0.1.0-preview.4

[Windows/Linux downloads](https://github.com/pouriajamali/point-in-time-reference-lab/releases/tag/v0.1.0-preview.4) · [Exact released source `625b133`](https://github.com/pouriajamali/point-in-time-reference-lab/tree/625b1335aaf76a28fc1e7416c0187d356eaa60d8) · [Verify provenance](PROVENANCE.md)

### Try the native history fixture

A valid JSON page can still omit committed corrections. With `headRevision=17`
and `afterRevision=16`, an empty tail must be rejected; the tail containing
revision17 is complete. This existing fixture exercises that decision in the
actual native CLI with seven owned loopback responses.

Verify the release signature/checksums using [PROVENANCE.md](PROVENANCE.md), then
extract the matching native package. From its root, with Python3.12+ installed:

Linux x64:

```sh
python3 tools/knowledge_boundary.py --wire-only --cli ./reference --out artifacts/quick-wire-history
```

Windows PowerShell:

```powershell
python tools/knowledge_boundary.py --wire-only --cli .\reference.exe --out artifacts/quick-wire-history
```

Expected fields in the printed result and `artifacts/quick-wire-history/receipt.json`
(the complete result also contains the cases, boundary and client OS):

```json
{"status":"PASS","mode":"wire-only","responseCount":7}
```

Five pages missing required revisions are rejected as `UNAVAILABLE`; the complete
first page and final one-revision tail are accepted. Choose a fresh output folder
for each run. This fixture needs no database, installed .NET SDK or POST; it
checks the CLI against owned responses. Use the [full database demo](#run-the-preview)
for the API/PostgreSQL correction and independent SQL/history oracles.

## Maintenance and evidence

The native preview.4 is a .NET11/C#15 maintenance release with unchanged features,
schema, temporal semantics and performance claims. [The maintenance record](docs/MAINTENANCE-HISTORY.md)
keeps the exact runtime/dependency pins, Windows support limitation, Linux/WSL
scope, local acceptance counts, historical CI attribution and immutable archive
snapshot explanation. No hosted CI or vendor certification is inferred for
preview.4; Actions was not run by owner instruction. [Notices](NOTICE.md) and
[provenance](PROVENANCE.md) remain part of the delivery.

## Decision and proof first

| Decision | Executable evidence |
| --- | --- |
| Knowledge follows committed revision, including equal observed times | Concurrent corrections receive unique serialized revisions; independent last-covering-correction oracle |
| Late information must not leak into old queries | Query the same effective instant at revision 1 and revision 2 after a correction |
| Correct both temporal dimensions | Actual PostgreSQL tstzrange + int8range exclusion; overlapping effective history is allowed across disjoint knowledge ranges |
| Preserve source and original corrections | Durable identity/digest/result, immutable receipt history and carried-value provenance |
| Uncertain commit is not a new correction | Kill an owned API before/after commit, then resolve with the same identity |
| A parsed response may still be wrong | Client validates returned intent, instrument, effective time, cutoff and origin revision |

## Connection ownership correction

This version closes a newly allocated connection if opening fails or is cancelled. [Read the ownership decision, executable counterexamples and evidence limits](docs/CONNECTION-OWNERSHIP.md).

## Run the preview

Preview version: [`v0.1.0-preview.4`](https://github.com/pouriajamali/point-in-time-reference-lab/releases/tag/v0.1.0-preview.4). Download **[Windows x64](https://github.com/pouriajamali/point-in-time-reference-lab/releases/download/v0.1.0-preview.4/point-in-time-reference-lab-v0.1.0-preview.4-win-x64.zip)**, **[Linux x64](https://github.com/pouriajamali/point-in-time-reference-lab/releases/download/v0.1.0-preview.4/point-in-time-reference-lab-v0.1.0-preview.4-linux-x64.tar.gz)** or [source](https://github.com/pouriajamali/point-in-time-reference-lab/releases/download/v0.1.0-preview.4/point-in-time-reference-lab-v0.1.0-preview.4-source.zip). Get the [checksums](https://github.com/pouriajamali/point-in-time-reference-lab/releases/download/v0.1.0-preview.4/SHA256SUMS.txt), [checksum signature](https://github.com/pouriajamali/point-in-time-reference-lab/releases/download/v0.1.0-preview.4/SHA256SUMS.txt.sig) and [public key](https://github.com/pouriajamali/point-in-time-reference-lab/releases/download/v0.1.0-preview.4/SIGNING-PUBLIC-KEY.pub); verify downloaded bytes with [PROVENANCE.md](PROVENANCE.md) before execution. The self-contained bundles require no installed .NET SDK. This release uses direct signed local delivery; Actions was not run.

Windows PowerShell, from the extracted package:

```powershell
.\reference.exe --help
python tools/fetch_services.py --out artifacts/upstream
if ($LASTEXITCODE -ne 0) { throw 'Fixture fetch failed' }
$linuxHere = (wsl -d Ubuntu-24.04 -- wslpath -a (Get-Location).Path).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Existing Ubuntu WSL required' }
wsl -d Ubuntu-24.04 -- python3 "$linuxHere/tools/prepare_linux.py" --archives "$linuxHere/artifacts/upstream" --out "$linuxHere/artifacts/services"
if ($LASTEXITCODE -ne 0) { throw 'Fixture preparation failed' }
python tools/integration.py --cli reference.exe --fixtures artifacts/services --out artifacts/demo
if ($LASTEXITCODE -ne 0) { throw 'Demo failed; retain its evidence' }
Get-Content artifacts/demo/receipt.json
```

Native Linux x64:

```sh
python3 tools/fetch_services.py --out artifacts/upstream &&
python3 tools/prepare_linux.py --archives artifacts/upstream --out artifacts/services &&
python3 tools/integration.py --cli ./reference --fixtures artifacts/services --out artifacts/demo &&
cat artifacts/demo/receipt.json
```

The self-contained API/CLI needs no installed SDK. The full demo needs Python 3.12+, existing Ubuntu24.04 x64 (Windows uses an existing Ubuntu-24.04 WSL distribution) and five separately fetched checksum-pinned PostgreSQL/support archives. Helpers only extract archives and own fresh processes/data; no package/system-service/OS-feature installation, cloud, paid account or extension is required. In particular, this single-instrument shape does not install btree_gist.

The automated demo launches the API/CLI natively on the calling OS and PostgreSQL in existing Linux/WSL. It checks fourteen cases with an independent SQL/history oracle, including 23 committed corrections and 1,866 point checks. This is correctness evidence, not a Windows/Linux speed comparison.

Keep the whole demo folder private: `connection.private.json` contains a fresh temporary lab password. The supervisor stops only its owned processes; scratch/logs remain for review. Use new output paths rather than overwriting evidence.

## Understand one correction

With an owned lab database/API running (see [runbook](docs/RUNBOOK.md)), the client itself needs no database password:

```powershell
.\reference.exe ingest http://127.0.0.1:8123 examples/first.json
.\reference.exe ingest http://127.0.0.1:8123 examples/late-correction.json
.\reference.exe query http://127.0.0.1:8123 2024-01-15T00:00:00Z 1
.\reference.exe query http://127.0.0.1:8123 2024-01-15T00:00:00Z 2
```

The first query retains the old `tickSizeMicros=10000`; the second sees `5000`. Both receipt inputs deliberately have the same observed time. A missing or future committed knowledge cutoff is rejected. No implicit latest/wall-clock-only query hides that decision.

Amounts are exact positive integer millionths: tick size in synthetic quote units, multiplier in synthetic quantity per contract. For example, 10,000 tick-size micros means 0.01 synthetic quote unit; 1,000,000 multiplier micros means a factor of 1. No floating-point value is admitted. Instants are UTC Z at whole-second or exactly six-digit microsecond precision, normalized to six digits. Effective intervals are half-open.

```mermaid
flowchart LR
  C[Native CLI / bounded HTTP input] --> A[Literal-loopback API]
  A --> R[One serialized instrument revision]
  R --> H[Receipt / original correction identity]
  R --> S[Effective and knowledge range history]
  Q[effectiveAt + knownThroughRevision] --> A
  O[Independent last-covering-correction oracle] --> S
```

## Build

Current preview.4 source: exact SDK11.0.100 / .NET11.0.0 / C#15 / Npgsql10.0.3. Use the SDK-generated locks with ordinary signature validation and audit-all enabled. Preview.3 historically used SDK10.0.404 / .NET10.0.15 / C#14:

```sh
dotnet restore PointInTimeReference.slnx --locked-mode
dotnet build PointInTimeReference.slnx -c Release --no-restore -m:1
dotnet run --project tests/Reference.Tests -c Release --no-build -- -result-xml artifacts/unit.xml
```

Historical .NET10 private preparation from the sealed local package source added `-p:DisableTransitiveFrameworkReferenceDownloads=true` to avoid prefetching framework families that no project directly references. Required Core/ASP.NET .15 packs, default signature validation and audit-all remain enabled. Hosted CI uses its ordinary online restore route.

See [temporal contract](docs/CONTRACT.md), [decisions](docs/ADR.md), [runbook](docs/RUNBOOK.md), [notices](NOTICE.md) and [provenance](PROVENANCE.md). Native local execution, local cross-builds, public CI and actual public downloads are separate evidence. Original code is MIT; private/shared assets and career materials remain outside scope.

[CI resource policy](docs/CI-POLICY.md): the workflow definition separates documentation checks from native validation. GitHub Actions is disabled. Release runtime/source assets stay pinned to their exact tag; a later documentation commit does not change or relabel them.

## Feedback and contributions

Use [GitHub Issues](https://github.com/pouriajamali/point-in-time-reference-lab/issues)
for usage questions and non-security bugs. Include the release or commit, OS,
command, and expected and actual results with a minimal synthetic fixture.
See [CONTRIBUTING.md](CONTRIBUTING.md) before proposing changes. Keep credentials
and private fixture connection logs out of public reports.

### Security reports

Use the [private reporting instructions](SECURITY.md) for security issues.
