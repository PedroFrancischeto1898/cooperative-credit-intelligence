# PERF-02 — Streaming integration and equivalence (in progress)

17/12/2026 — local execution reported by the author; implementation commit `37a963cd272267748166a05df2c7f76253fe033e`.

## Unit tests
Command: `python -m unittest discover -s tests -p test_stream_load.py -v`.
Three tests passed in 0.343 s: batch bound/tail, exact equivalence (three seeds x five batch sizes at 103 members), invalid batch size. These establish equality in tested fixtures, not a universal proof.

## Integration
Command: `python -m src.verify_stream_load --run 1`.
Database: cooperative_credit_stream_test_1.
- Invalid final batch (financial and native CHECK) and injected generation interruption: all previous batches rolled back, tables empty and triggers restored (assert_empty).
- Valid load (seed 42, 100 members, batch 17) after rollback-induced sequence advances. Original audit and streaming audit (batch 23) matched all 5,920 records: 4 branches, 100 members, 4 products, 140 loans, 2,190 installments, 1,735 payments, 1,747 allocations.
- Independent branch indicators and overdue ratios passed in original and streaming audits. BRL totals: principal 4360955.00; scheduled 5063467.62; paid 3730492.55; outstanding 1332975.07; matured 4386128.88; overdue 655636.33. Match prior reference.
- Nonempty database rejected.
- Existing SQL regression scripts 01_integrity.sql and 03_snapshot.sql through 10_contractual_receivables.sql completed successfully (nine scripts; individual SQL NOTICE output not supplied).
- Final trigger state check and streaming audit with batch 31 including independent indicators passed after SQL regressions.

## Pending
Concurrency regression on the stream database, mathematical unit tests, profiles for 1,000 and 10,000 members with fixed batch 1,000. Compare memory and end-to-end time against PERF-01; note timing variability, and tracemalloc scope. No performance or scalability conclusion yet. No SQL validation rewrite or main merge authorized.
