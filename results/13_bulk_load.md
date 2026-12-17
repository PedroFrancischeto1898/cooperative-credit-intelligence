# VAL-02 — Bulk load integration validation (in progress)

17/12/2026 — local execution reported by the author, commit `ddd991e4d7c429600c8c8d36ab5bee5a46451125`, run 1.

Seven invalid-load fixtures passed: incomplete schedule, principal mismatch, invalid numbering, invalid due date, wrong borrower, payment before contract, overpayment. Each confirmed empty tables and restored triggers after rejection.

Native CHECK correctly rejected a negative installment principal during COPY (SQLSTATE 23514, constraint installments_principal_amount_check). The test harness expected an English message; the server returned a Portuguese message, so the exception was re-raised before the rollback/state assertions for that case. Remaining tests were not reached. This is a test-harness localization defect, not evidence of a loader defect.

Correction: assert the structured diagnostic constraint_name rather than localized text for the native CHECK case. Keep the exception class and exact expected constraint. Custom financial errors use project-defined messages.

Next: rerun in a fresh isolated database with --run 2. No performance conclusion or merge approval yet.
