# Local validation and evidence limits

Run `python -I -S -B test_timeleak.py`. The tests exercise literal temporal and
history expectations, all authored admission cases and axes, byte/intent and
schema-version mismatches, incomplete and changed artifacts, old/new revision
views, lineage/reorg, drift and migration, exact adapter units/hashes and separate
consumer processes. The original C#/PostgreSQL tests are not called.

Version 1.1 adds synthetic capture controls for a seventeen-correction native
comparison plan: exact values, intent, origin, replay, two history pages,
denial/exit behavior, strict JSON/string types and capture/request/step bindings.
Producer claims cannot pass a native gate. Source/input changes cannot finalize
a comparison. These tests never execute a native process.

Paired admission fixtures also retain known parent failure with an unknown grid
as REJECT, alongside the consistent unknown-grid HOLD control.

The fixture expectations are explicit data. The pipeline's hand-checkable OLS
solution is intercept3/slope1 for safe training, and intercept0/slope1 for the
leaky corrected feature. Tests retain the zero-effect control and reject singular
training instead of searching for a more favorable test outcome. An intentionally
wrong synthetic prediction file tests false-admit/hold scoring; it is not a model
experiment. An absent prediction file stays deferred.

## Failure and resource boundaries

| Boundary | Current limit / behavior |
| --- | --- |
| JSON metadata | 1MiB, depth12, strict UTF-8, no BOM/duplicate key/nonfinite value |
| Dataset | 2MiB, at most4096 physical JSONL records |
| Row | 4096 bytes excluding LF; oversize record hashed/quarantined and following record recovered |
| Report | Bounded by CLI byte caps; resource/I/O failure is incomplete and not ADMIT |
| Native adapters | At most1000 selected rows; exact unique ascending effective timestamp grid |
| Output | Fresh directory; input recheck; completion marker last; partial/extra artifacts fail verification |
| Source ZIP | Allowlisted relative paths only, no links, at most128 files and16MiB input bytes |
| Stress control | 4096-row scan: Python tracked allocations <=32MiB and observed wall time <15s |

The resource control records interpreter/platform, input size, Python allocation
peak and elapsed wall time. Tracemalloc is **not total RSS**, and a wall threshold
is not a kernel-enforced CPU/memory guarantee or a throughput/scale promise.
Native pagination, concurrent writes, database crash/retry and SQL migration are
separate unmet tests, not replaced by this bounded scan.

Output finalization is a cooperative local consistency protocol; hostile
change-and-restore, arbitrary filesystem atomicity and power-loss durability are
outside its proof. Missing/pending manifests cannot be accepted merely because
some result bytes exist. Repeated runs must use new output paths and retain their
actual failure reason. No automatic retry-to-PASS loop exists.

The shipped runtime is dependency-free. An independent optional JSON Schema
validator may be used for additional QA; it is not required by the application,
not placed in the source ZIP and not a change to baseline dependencies. Semantic
relations such as exact byte digests, ordered revision lineage and outcome
combiners always require the runtime validators in addition to schema shape checks.

## Version and delivery

Recipes pin actual module bytes, code/config/input/output and CPython major/minor.
Do not edit a recipe's digest merely to make an unexplained mismatch disappear.
A deliberate source/fixture update requires reviewed expectations and a new
recipe binding. The example schema v1 does not promise compatibility with unknown
future policy versions. The migration receipt explains its narrow change.

Local source ZIP and browser screenshots are inspectable local artifacts. They
do not establish native execution, hosted CI, a public release, source authenticity,
real data rights, community adoption, stars, revenue or financial performance.
Native integration, real AI comparison and outside use remain separately gated.
