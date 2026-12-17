# VAL-02 — Bulk load integration validation (in progress)

17/12/2026 — local execution reported by the author, commit `ddd991e4d7c429600c8c8d36ab5bee5a46451125`, run 1.

Seven invalid-load fixtures passed: incomplete schedule, principal mismatch, invalid numbering, invalid due date, wrong borrower, payment before contract, overpayment. Each confirmed empty tables and restored triggers after rejection.

Native CHECK correctly rejected a negative installment principal during COPY (SQLSTATE 23514, constraint installments_principal_amount_check). The test harness expected an English message; the server returned a Portuguese message, so the exception was re-raised before the rollback/state assertions for that case. Remaining tests were not reached. This is a test-harness localization defect, not evidence of a loader defect.

Correction: assert the structured diagnostic constraint_name rather than localized text for the native CHECK case. Keep the exception class and exact expected constraint. Custom financial errors use project-defined messages.

Next: rerun in a fresh isolated database with --run 2. No performance conclusion or merge approval yet.


## Run 2 — integration checks passed

17/12/2026 — local terminal output reported by the author; corrected test at commit `cb886ebd1b45fcd81f4107cf055176fcd98fa6eb`; isolated database `cooperative_credit_bulk_test_2`.

All eight invalid-load fixtures passed, including native CHECK. Each confirmed no persisted rows and restored triggers. A valid load with seed 42 and 100 members matched all seven tables (4 branches, 100 members, 4 products, 140 loans, 2,190 installments, 1,735 payments, 1,747 allocations; total 5,920 rows). Independent branch totals and overdue ratios passed. Nonempty database protection and independent payment-total violation detection passed. The script completed the existing operational integrity SQL and subsequent table audit, returning SUCCESS; individual SQL NOTICE messages were not printed in the supplied terminal output.

Portfolio totals (BRL): principal 4360955.00; scheduled 5063467.62; paid 3730492.55; outstanding 1332975.07; matured 4386128.88; overdue 655636.33. These match VAL-01.1 (results/12_reproducibility.md).

Conclusion: integration checks passed for the evaluated cases. This is local execution evidence, not an exhaustive correctness proof. Concurrency, remaining regression checks and performance measurements remain pending. No merge authorized.

Next: `python tests/02_concurrency.py --database cooperative_credit_bulk_test_2`.

## Operational concurrency regression — passed

17/12/2026 — local terminal output reported by the author for `python tests/02_concurrency.py --database cooperative_credit_bulk_test_2`.

- PASS 01: concurrent write blocked by first transaction.
- PASS 02: excess concurrent payment rejected at commit.
- PASS 03: only first payment persisted; failed transaction rolled back.
- SUCCESS: 3 concurrency checks passed; fixture cleaned up.

The optimized database retained the original operational concurrency protection in the tested scenario. This does not establish correctness for every concurrent interleaving. Remaining analytic/mathematical regression and performance measurements are pending; main remains unchanged.
