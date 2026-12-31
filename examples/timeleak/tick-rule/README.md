# TimeLeak trade-date tick-rule cutoff comparison

TimeLeak v1.1.0 tick-rule.2 · [Pouria Jamali](https://github.com/pouriajamali) ·
[MIT code](../../../LICENSE) · [CC0-1.0 synthetic fixtures](../FIXTURES-LICENSE.txt)

Use the offline comparison to explain which symbol–trade-date lookups change
when a synthetic correction becomes known and to reproduce the older result.

```text
Same queries: symbol + trade date       Synthetic append-only rule ledger
                      |                             |
                 cutoff 2                     cutoff 3 sees receipt 003
                      |                             |
                old snapshot                  new snapshot
                      +----------- compare ---------+
                                   |
                  changed lookups with both rules and their receipts
```

## Run the examples

Use CPython 3.13. The comparison and the tests use the standard library. For
the release ZIP, compare its SHA-256 with `SHA256SUMS.txt` before extracting.
From `examples/timeleak/tick-rule` in the checkout or extracted ZIP, run

```sh
python -B compare.py comparison-fixture.json --before 2 --after 3 > tick-rule-diff.json
python -B compare.py comparison-fixture.json --before 2 --after 2
python -B -m unittest -v test_compare.py
```

The first report lists `last-covered-day` and `on-start`. Both are for
`SYN-ALPHA`, both change from two units to one, and both identify correction
`alpha-correction` from `synthetic-receipt-003`. `SYN-BETA`, the day before
the start date, the exact end date and a symbol with no rule are unchanged.
The second command yields an empty change list and the same old snapshot hash.
The test also supplies only the first two revisions to prove that retaining the
late receipt in the ledger does not change the result of the older cutoff.
[Written expectations](comparison-expected.json) cover all six queried keys.

Exit code 0 means a valid comparison, including an empty result. Exit code 2
means invalid input or usage, with diagnostics on stderr and no JSON report.

## Compare rules at two revisions

- The input uses schema `timeleak.tick-rule-comparison-input/v1`. Declare one
  positive integer `unitsPerPoint` for the whole ledger. Ticks are positive
  integers in that scale. Each rule has a unique `id`, a case-sensitive
  `symbol`, and a `sourceReceipt` identifier.
- List revisions in order starting at 1, without gaps. Each cutoff is
  inclusive, with 0 representing no known rules. Supply
  `0 <= before <= after <= head`. A rule covers `start <= tradeDate < end`,
  using calendar dates in `YYYY-MM-DD`. Among covering rules for the same
  symbol that are visible at the cutoff, the highest revision wins.
- A correction references an earlier rule of the same symbol via `corrects`.
  Its effective interval must fit within the referenced rule. A baseline
  uses `null` and does not overlap earlier rules for that symbol. The input
  may contain a chain of corrections. `corrects` is the immediate
  source-declared relationship, and the caller can follow it in the input ledger.
- Supply one query per stable `id`, with `symbol` and `tradeDate`. A
  lookup with no applicable rule resolves to `null`. Empty query and rule
  arrays are valid. The CLI reads at most 1 MiB of UTF-8 JSON and accepts up
  to 1,000 rules and 1,000 queries.

The report uses schema `timeleak.tick-rule-comparison/v1`. `changes` contains
only queries whose selected rule differs, in query ID order. Each row includes
the before and after rule records with their effective interval, revision,
receipt and any immediate correction reference. A newly covered query has
`before: null` and `tickChanged: true`. If a new version has the same tick,
it appears with `tickChanged: false` to expose the changed provenance.

Snapshot hashes fingerprint the full lookup result at each cutoff, including
unchanged and uncovered rows. Each hashes the compact JSON object containing
`unitsPerPoint` and `rows`, with keys sorted, query rows ordered by ID, and a
final LF. The cutoff itself is outside the fingerprint so equal results have
equal hashes. A fingerprint helps compare local replays. Receipt labels come
from the input fixture.

## Upgrade from tick-rule.1

Keep the old order fixture and command. The comparison takes a separate input
contract without order fields, so there is no fixture or database migration.
To replay the earlier sample from this ZIP, run

```sh
python -B replay.py fixture.json --expect expected.json
```

The regression exercises the original five outcomes, validator version
agreement and historical replay. [The original release](https://github.com/pouriajamali/point-in-time-reference-lab/releases/tag/timeleak-v1.1.0-tick-rule.1)
remains available with the full TimeLeak 1.1.0 distribution.

The comparison covers synthetic rule selection and source attribution in a
local Python example. The existing order gate governs the legacy replay.
The release comparison does not exercise the C# API, PostgreSQL, exchange
calendars, data feeds or execution. Its results apply to the supplied fixture
and declared ledger semantics.
