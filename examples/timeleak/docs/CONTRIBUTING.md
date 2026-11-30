# A small useful contribution

Start with one independently authored synthetic counterexample and its correct
counterpart. State the exact input, decision cutoff, intended invariant and
literal expected result before changing the implementation. Useful cases include
equal timestamps with different committed revisions, a missing history interior,
late dataset revision, unknown rights despite valid rows or an unresolved parent
change. Do not use private data or assume publication from receipt time.

Run the offline tests and both supplied recipes in fresh output directories.
Keep positive and negative results. Include the exact schema version/digest,
module/input/config/output hashes, interpreter and a minimal reproduction command.
A native integration contribution must also include actual accepted-lane native
evidence; an offline fixture oracle cannot stand in for it.

## Reproduction issue template

```text
Scenario / consumer:
Schema URN and SHA256:
Baseline commit / extension code bundle digest:
Exact synthetic fixture and license:
Command, environment, seed, tolerances and explicit cutoff:
Expected / actual (include failure reason):
Reproducer artifact digests:
Native execution actually performed? If so, exact owned acceptance evidence:
Limits / unknowns:
```

## Dataset profile / adapter request

Describe one real consumer need, native source/time/unit/finality semantics,
declared rights and unknowns. Supply publishable bounded samples and independent
expected cases. Keep row quality, coverage, freshness, provenance and use rights
separate. A schema-compatible payload is not necessarily semantically compatible.
Every new profile needs a version, contract test and migration explanation.

These templates are local contribution guidance, not evidence that any external
user, issue, PR or requested adapter exists. No automatic network outreach, issue
creation or PR publication is performed by this kit.
