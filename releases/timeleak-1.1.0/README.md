# TimeLeak 1.1.0

Public delivery of the TimeLeak extension, including reproducible evaluation evidence (CMP-04) and synthetic on-chain dataset admission (CMP-05).

- [Download the portable delivery ZIP](timeleak-delivery-1.1.0.zip?raw=1)
- [Download the Git source bundle](timeleak-1.1.0-source.bundle?raw=1)
- [SHA-256 checksums](SHA256SUMS.txt)
- [Project overview](../../docs/timeleak/README.md)
- [Reproduction instructions](../../docs/timeleak/REPRODUCE.md)

The published source tree matches reviewed local delivery `6e34228acf7cca9ee4c189091d82f0badb4a0fef` (tree `84cabe784ccd732f07e96df00d8bb22120ac7c0f`). The existing C# temporal core remains at `72d1225c304fb2bd963a41364fbc90b06c90875a`.

Extract the ZIP into a fresh directory and run with CPython 3.13:

```sh
python -I -S -B docs/timeleak/reproduce_offline.py --kit timeleak-offline-1.1.0.zip --out replay
```

Expected: three reproduced recipe reports, four synthetic admission outcomes, and 37 recorded native frames match. This offline replay starts no native process. Fresh C#/PostgreSQL build and live-capture instructions are documented separately.

The validated local delivery passed 51 C# tests, 43 offline tests, and 14 PostgreSQL scenarios including 1,866 independent point queries. Required local G4/G5 consumer integration was accepted. These are scoped synthetic/local results; no outside third-party reproduction or production-use claim is made.

Software is [MIT](../../examples/timeleak/LICENSE); authored synthetic fixtures and literal expectations are [CC0-1.0](../../examples/timeleak/FIXTURES-LICENSE.txt). Native components retain their own notices.
