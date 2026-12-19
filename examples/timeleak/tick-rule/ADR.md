# Use the exchange trade date and the observed rule revision

**Decision.** Consider wall-clock switching, allowing either grid during rollout, or require both sides to name the same rule for the same exchange trade date. Choose the last option. Integer units of 1/256 point express both tick sizes exactly. A replay binds the input, rule revision and evidence digest.

**Stop and resume.** An unknown or mismatched revision holds new orders in this spread. A working order goes to review. The gate resumes for fresh orders when the validator and reference source select the same pinned rule ID for the supplied trade date. Historical queries retain the original knowledge cutoff.

**Ownership.** The Tech Lead owns the version agreement and rollout. In this simulated setup the reference-data owner confirms the exchange date mapping, and Trading Operations reviews working orders outside the gate. The demo assumes callers supply the exchange trade date and does not compute an exchange session calendar.
