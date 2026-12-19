# The Tick Size Changed. Which Orders Can We Accept?

I submitted the same synthetic spread price twice in the replay. At +1/256 point, it was invalid for the 30 October trade date and valid for 2 November. Then I left the local order validator on the old rule and repeated the second decision. This time the gate held the order, even though the reference side recognized its price as valid.

CME’s SER-9834 changed the minimum increment for CBOT’s U.S. Treasury Note Futures (6½ to 8-Year) calendar spread functionality on Globex. The Sunday 1 November change applied to Monday 2 November’s exchange trade date. I express the old 1/128 point increment as two integer units and the new 1/256 increment as one. The check is divisibility by the chosen increment. [CME SER-9834](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2026/10/ser-9834.pdf)

| Exchange trade date | Reference rule | Validator rule | +1 unit |
| --- | --- | --- | --- |
| 30 October | 2 units | Same | Reject |
| 2 November | 1 unit | Same | Accept |
| 2 November | 1 unit | Old revision | Hold |

I chose to hold fresh orders for the affected spread whenever the two rule IDs disagreed. A deployment timestamp tells me when software moved. The exchange trade date tells me which rule should apply. To resume, I want both the validator and reference source to identify the same pinned revision for that date. For an already working order, the demo records Review for a simulated operator. The notice changes the increment. My decision to review working orders is a separate local design choice.

I ran five reference decisions, including a later synthetic correction. Replaying the original inputs under the original cutoff reproduced all earlier digests after the correction was present. At the later synthetic cutoff, the new revision did change the result. Two additional checks exercised an unknown cutoff and a date outside scope. The existing TimeLeak suite also passed its 43 checks. This small exercise consumes a trusted exchange trade date and demonstrates version agreement. It has no exchange calendar integration, live order flow, or production rollout evidence.

The [demo and reproducible inputs](README.md) extend the [TimeLeak 1.1.0 public delivery](https://github.com/pouriajamali/point-in-time-reference-lab/tree/73b220e28b0c71be9b2ff5bd84ebca6103b1295e/docs/timeleak).
