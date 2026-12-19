# CBOT ZN tick-rule replay

Pouria Jamali · Synthetic order evidence based on [SER-9834](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2026/10/ser-9834.pdf)

```text
exchange trade date + known-through revision → effective tick rule
                                             → compare validator revision
                                             → check price ticks or hold
```

From `examples/timeleak` with Python 3.13:

```pwsh
python -B tick-rule/replay.py tick-rule/fixture.json --expect tick-rule/expected.json
python -B -m unittest -q test_timeleak.py
```

A spread price of +1 unit, meaning 1/256 point, is off-grid under the old two-unit rule and on-grid under the new one-unit rule. The synthetic correction is visible only at a later cutoff. Status comes from the decision field. Exit 0 means the written expectation matched, while exit 1 means it did not. [ADR](ADR.md) · [Article](ARTICLE.md)
