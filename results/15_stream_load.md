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


## Concurrency and mathematical regression — passed

17/12/2026 — author local output: tests/02_concurrency.py --database cooperative_credit_stream_test_1, all three checks passed (concurrent write blocked, excess payment rejected at commit, only first payment persisted); fixture cleaned up. Six amortization unit tests passed in 0.021 s (invalid inputs, matrix, Price/SAC references, rounding residue, zero rate).

## Streaming profiles — fixed batch 1000

Source: profile_load_1000_stream_1000_1.json and profile_load_10000_stream_1000_1.json supplied by author; same reported environment as PERF-01. Seed 42; one and ten batches respectively; both full streaming audits (including traced pass) passed, zero recorded monitored financial trigger calls, counts equal earlier bulk profiles.

| Metric | 1000 members | 10000 members |
|---|---:|---:|
| Rows | 53427 | 537731 |
| Generation seconds | 0.1860456 | 1.5204202 |
| Generation + insertion seconds | 1.1377844 | 14.5090146 |
| ANALYZE seconds | 0.0755848 | 0.5396876 |
| Validation seconds | 0.1226065 | 3.9674513 |
| Generation + load through commit seconds | 1.3475780 | 19.0498039 |
| Audit seconds | 0.2872871 | 3.2553213 |
| Generation + load + audit seconds | 1.6348651 | 22.3051252 |
| Traced generation peak bytes | 11760704 | 12015284 |
| Traced audit total peak bytes | 28298200 | 29174910 |

Volume grew 10.0648x while traced generation peak grew 2.16% and audit peak 3.10%. At 10000 members, versus PERF-01, traced generation peak decreased 92.17%, audit peak 87.31%; at 1000 members audit peak increased 21.32%. The observed memory behavior supports the code-derived O(b) auxiliary structure bound for fixed batch size b under existing per-member bounds. These measurements exclude RSS/native driver/server memory and the load-phase peak; no constant total-system-memory claim. The streaming audit regenerates the portfolio; original audit reuses a retained expected dataset, so the end-to-end comparison includes that real cost. At 1000/10000 members end-to-end elapsed time increased descriptively 3.66%/16.47% relative to one PERF-01 run per scale (1.5771742/19.1516685 seconds). Timing variability precludes a controlled estimate of overhead; streaming time grew 13.64x for 10.06x more rows, so proportional time scaling not demonstrated.

Post-commit SELECT replay (ms):
| Check | 1000 | 10000 |
|---|---:|---:|
| loan_schedule | 12.137 | 301.772 |
| due_date | 40.402 | 1023.828 |
| payment_total | 16.125 | 563.154 |
| installment_overpayment | 19.861 | 659.848 |
| payment_borrower_date | 62.186 | 1934.610 |

All root plans recorded zero temporary blocks read/written. Due-date and borrower/date checks together represent 65.99% of the summed execution time of the five replayed plans at 10000. Due-date plan retained 199152 index searches and zero Memoize hits. The replay is not the actual nested PL/pgSQL execution. Raw JSON retained locally by author, not committed.

Conclusion: tested functional equivalence, concurrency and mathematical regressions passed; substantial spatial improvement for generation and audit at tested scale; time scaling still open. Proposed next intervention: combine due-date check with schedule aggregation using MIN(due_date) (equivalence given NOT NULL dates and existing missing-schedule checks); test invalid due dates, mixed violations and valid portfolios and benchmark against unchanged SQL on the same database, before adopting. Consider borrower/date join optimization separately. No algorithm change or merge in this record.
