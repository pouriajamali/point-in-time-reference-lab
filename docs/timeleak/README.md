# TimeLeak 1.1.0

TimeLeak extends the Point-in-Time Reference Lab with a Python oracle for late
corrections, reproducible evaluation evidence (CMP-04), and synthetic on-chain
dataset admission (CMP-05). The C# and PostgreSQL core is unchanged.

Start with [clean-room reproduction](REPRODUCE.md) or the [offline example
kit](../../examples/timeleak/README.md). The accepted TimeLeak source ZIP is
retained byte-for-byte. Its original documents describe the status at the time
the kit was sealed. The results below describe the subsequent validation.

| Scope | Observed on the validated local delivery |
| --- | --- |
| Reference core | Exact baseline `72d1225c304fb2bd963a41364fbc90b06c90875a`, .NET SDK 11.0.100, PostgreSQL 18.6, Ubuntu 24.04 x64 under WSL2. Three locked restores, 51 C# tests, 8 package checks and 7 wire cases passed. |
| TimeLeak | 43 Python tests passed. The fresh native build passed 14 PostgreSQL scenarios with 23 committed corrections and 1,866 independent point queries. All 37 captured CLI frames matched the separate synthetic oracle. |
| CMP-04 | The temporal, fixed leakage and null-control recipes reproduced their expected reports byte-for-byte. A local consumer validated the evidence before replaying a separately bound book trace. |
| CMP-05 | The four reference admission outcomes were `ADMIT`, `HOLD`, `HOLD`, and `REJECT`. The local quote-validation consumer verified CMP-04 and CMP-05 and still required its own rights declaration. |

The fixed leakage example uses one synthetic OLS fit per variant. Its honest and
retrospectively corrected features yield test MSEs of 100 and 0 respectively.
The null control expects no difference. Dataset ingest revisions and the core's
committed knowledge revisions are distinct. Local consumer validation covers
the pinned synthetic cases. The delivery has no independent outside reproduction
receipt.

Software is [MIT](../../examples/timeleak/LICENSE). The authored synthetic
fixture data and literal expectations are [CC0-1.0](../../examples/timeleak/FIXTURES-LICENSE.txt).
Native runtime components retain their own licenses and notices in the native
package. See the [contracts](../../examples/timeleak/docs/CONTRACTS.md) and
[upstream adapter boundaries](../../examples/timeleak/docs/INTEGRATION.md).
