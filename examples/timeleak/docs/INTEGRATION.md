# Audited integration boundaries

This extension neither vendors nor modifies another lab. `upstreams.lock.json`
records exactly which public source/contract files and commits were read. MIT
licenses were checked. Current API/build/release behavior is not inferred from a
README or another host's historical tests.

## Point-in-Time Reference Lab

Baseline source commit `72d1225c304fb2bd963a41364fbc90b06c90875a`, existing
`reference-v1` contract. The fixture exporter prepares the seven existing
CorrectionInput fields only. Publication metadata remains outside that wire
input. Explicit knowledge cutoff is the committed native revision, never a
dataset ingest revision, receipt timestamp or an inferred publication timestamp.

An actual admitted baseline lane must ingest those corrections, capture native
CLI/API answers at the exact effective instants/revisions, and compare values,
origin/intent and rejection behavior against the independent literals. Existing
history, SQL constraints, concurrency and crash/retry tests remain required.
The offline oracle, browser, vector file or a structurally correct capture does
not complete that test. This kit includes no native launcher or admission bypass.

The [capture comparison workflow](NATIVE-CAPTURE.md) exports a bounded ordered
plan and compares supplied raw CLI frames, original receipts and real page
boundaries. Synthetic controls test the comparator only. External capture claims
remain unauthenticated; matching does not pass P0/P2/P3/P5 native execution gates.

## Admission Gate adapter (CMP-05)

Audited commit `f22412f75b6562b8054fe972c8a4e98f1864a299`.
The emitted `admission-bundle` is flat and contains exactly:

- `input.csv`: timestamp/open/high/low/close/volume, two-decimal prices and integer volume.
- `policy.json`: data-admission-policy-v1, admission-ohlc-csv-v1, offline-analysis,
  explicit asOf/maxAgeSeconds and an exact ascending grid of timestamps.
- `owner-decision.json`: owner-decision-v1, raw CSV/policy SHA256, purpose,
  owner/evidence labels and separate provenance/useLicense assertions.

Only a local synthetic ADMIT can be exported; unknown rights do not produce an
admitted bundle. There is no inferred native invocation acknowledgment: the
upstream's own explicit per-invocation acknowledgment remains necessary and
does not authenticate rights. The upstream must still perform its actual pinned
vendor validation, byte/member rechecks and completed report protocol.

Mapping is deliberate: integer valueTicks/100 becomes an exact two-decimal quote;
all OHLC fields use the same synthetic point and volume is integer lots. This
does not turn arbitrary chain data into market candles or preserve market
semantics. One unique ascending effective timestamp per selected block is required.

The time meanings are different: this chain profile measures observed receipt
age and reported head lag; Admission Gate's CSV profile measures the latest
accepted **effective timestamp** against declared asOf. The bridge records that
their outcomes must not be equated. Parent hashes, ingest lineage and unknown
publication are retained in the bridge rather than injected as unknown CSV fields.

**Actual native Admission Gate execution is NOT_RUN**. The emitted bundle and
offline conformance tests cover shape, scaling and hashes only; native P2 remains
open until that exact input is consumed by the actual audited validator.

## Integrity A1 adapter

Audited commit `94a3e6f5c58e1229245c589128c8dbd24f626633`.
The A1 JSONL records use exactly source/instrument/epoch/sequence/timestamp/OHLC/
volume. All prices stay integer quote ticks; maxStreams1/maxRecordBytes4096 and
synthetic=true are explicit. The inputSha256 binds exact emitted JSONL bytes.

A1 does not interpret sequence to prove coverage and it does not authenticate
data. Admission Gate's vendored OHLC-CSV validator is a separate public surface;
these two adapters do not imply the A1 CLI and CSV validator are interchangeable.
No upstream process was run by the exporter.

## G4/G5 and optional G2 consumers

Consumers can pin the URN/version/schema digest, inspect a manifest in a separate
process and verify its complete recipe/input/code/output closure without a live
G1 service. The same bundle works from a fresh extracted directory. Self-authored
consumer conformance is not real G4/G5 integration or independent outside use.

CMP-01 remains an optional future evidence source owned by G2. No live RPC,
global finality rule, endpoint ranking or parallel G2 implementation is required
by this synthetic dataset example.
