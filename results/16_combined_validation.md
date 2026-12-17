# PERF-03 — Consolidated schedule and due-date validation

17/12/2026. Implementation: 18d000b1859db776058a5475a7a93d06d7b357d4. Local command reported by author: python -m src.compare_validation --run 1. Source: compare_validation_1.json (raw report retained locally).

## Equivalence
All 14 scenarios agree on acceptance/rejection: 3 accepted (empty, valid, due date equal to contract), 11 rejected with SQLSTATE 23514 (due before contract, due violation at installment number 2, missing installment, empty schedule, principal mismatch, numbering, mixed schedule/due, payment total mismatch, overpayment, wrong borrower, payment before contract). The combined message differs for schedule/due cases as specified in D-012. The fixture audit and trigger-state verification passed. Standalone test_combined_validation.py output not supplied; the comparison integration ran successfully. No actual load using the candidate yet.

## Paired benchmark
Same read-only snapshot of cooperative_credit_profile_10000_stream_1000_1, 537731 rows, reported configuration unchanged. One warm-up per variant and four alternating timed pairs of complete DO blocks.

| Pair | Order | Reference (s) | Combined (s) | Reduction (%) |
|---|---|---:|---:|---:|
| 1 | A B | 1.8244381 | 1.0321390 | 43.43 |
| 2 | B A | 3.9953012 | 1.2808454 | 67.94 |
| 3 | A B | 4.1474050 | 3.3305844 | 19.69 |
| 4 | B A | 3.9694329 | 3.0097648 | 24.18 |
| Median | | 3.9823670 | 2.1453051 | 46.13 (ratio of medians) |

Median paired speedup 1.5432399x; all four pairs favor candidate, with appreciable variability. Ratio of medians is a different statistic. These measurements are descriptive, not a statistical guarantee or total pipeline speedup.

## Plans (separate SELECT replays)
| Check | Reference ms | Combined ms | Reference shared hits | Combined shared hits |
|---|---:|---:|---:|---:|
| Schedule | 340.364 | | 2611 | |
| Due date | 1018.466 | | 400112 | |
| Schedule + due date | | 345.668 | | 2611 |
| Payment total | 562.977 | 615.045 | 3206 | 3206 |
| Overpayment | 698.844 | 714.942 | 4819 | 4819 |
| Borrower/date | 1949.903 | 1996.049 | 923929 | 923929 |

Schedule plus due date: separate execution sum 1358.830 ms vs 345.668 ms combined (~74.56% reduction); root shared hits 402723 vs 2611 (~99.35% reduction; counts are accesses, not distinct pages). Combined plan retains sorted aggregation and Merge Join, each index scan reports one search; the separate due-date plan had 199152 index searches on loans_pkey, zero Memoize hits. All replay root plans show zero temp read/write blocks and zero shared read blocks. Other checks retain the same root shared hits; their observed elapsed time varies. Borrower/date remains the largest candidate plan (1996.049 ms), with 138411 installment, 13272 loan, and 158313 payment index searches. Replays are not nested plans actually executed during DO; do not equate their sum with timed DO performance.

## Conclusion / next decision
Candidate meets tested acceptance/rejection equivalence and shows a consistent directional gain across the four measured pairs, with work reduction supported by plans. Recommend adopting it experimentally within the atomic stream loader, preserving the reference SQL and operational triggers; rerun rollback, integrity, equivalence and profile with the candidate in the actual transaction before concluding. Keep optimization of borrower/date joins separate. No loader change or main merge in this record; adoption pending author approval.

### Adoção experimental aprovada
D-013 registra a aprovação de integração no carregador stream; a validação transacional e o perfil integrado continuam pendentes. O validador de referência permanece selecionável.


## D-013 — Integrated streaming profiles (17/12/2026)
Source: profile_load_10000_stream_1000_1_reference.json and profile_load_10000_stream_1000_1_combined.json, supplied by author. Both report identical settings, seed 42, batch size 1000, ten batches, identical 537731 rows, full row audit passed, observed_calls_match true and functions empty. The new unit/integration/concurrency console outputs were not supplied; do not treat those regressions as completed.

| Metric | Reference | Combined |
|---|---:|---:|
| Generation (s) | 2.3262721 | 2.1736365 |
| Generation + insertion (s) | 17.2128001 | 16.7323601 |
| ANALYZE (s) | 0.5506002 | 0.9708050 |
| Validation (s) | 4.0124016 | 3.7454041 |
| Generation + load through commit (s) | 21.8099242 | 21.4975438 |
| Audit (s) | 3.4108013 | 3.8914325 |
| Generation + load + audit (s) | 25.2207255 | 25.3889763 |
| Traced generation peak (bytes) | 12015284 | 12015284 |
| Traced audit peak (bytes) | 29174910 | 29174910 |

Descriptive changes: validation -6.65%, generation+load -1.43%, total +0.67%. ANALYZE +76.32%, audit +14.09% despite unchanged code. Single separate loads do not isolate causal effects; 46.13% from previous paired post-commit validation experiment is not reproduced as integrated gain. Traced generation/audit memory unchanged, not a measurement of server or load-phase memory.

Replayed plans (ms, root shared hits):
| Check | Reference ms | Combined ms | Reference hits | Combined hits |
|---|---:|---:|---:|---:|
| Schedule | 332.368 | | 2611 | |
| Due date | 1018.800 | | 400112 | |
| Schedule + due date | | 330.960 | | 2611 |
| Payment total | 543.249 | 542.780 | 3206 | 3206 |
| Overpayment | 656.824 | 792.448 | 4819 | 4819 |
| Borrower/date | 1888.586 | 2300.190 | 923929 | 923929 |
| Sum | 4439.827 | 3966.378 | 1334677 | 934565 |

All root plans have zero temp read/write blocks and shared reads. Schedule/date operations: 1351.168 ms vs 330.960 ms; same reduction in root block hits (402723 -> 2611) and removal of 199152 separate loan index searches. Other unchanged plans vary in runtime; sum of replayed times is not actual DO timing. Borrower/date is 58.0% of combined replay times, still has 923929 shared hits. Retain combined as experimental default on strength of mathematical equivalence, paired test and reduced work, not on claim of improved end-to-end timing. Pending unit/integration/concurrency regression evidence after D-013. Proposed next experiment (not implemented or approved): compare existing borrower/date LIMIT 1 query to exhaustive aggregate COUNT(*) plus MIN(payment_id) (only need reject if count>0, preserve witness via minimum; exact predicates unchanged), and optionally a transaction-local planner experiment with enable_nestloop off solely to understand alternative plans. No global planner tuning or change to operational triggers. Measure on same valid snapshot and test invalid cases before adoption; evaluate overhead on invalid inputs. No main merge.


## D-013 — Final regression evidence (17/12/2026)

Local console output supplied by the author after D-014:
- python -m unittest discover -s tests -v: 14 tests passed in 0.405 s (6 amortization, 3 combined validation, 2 profile diagnostics, 3 streaming generator).
- python -m src.verify_stream_load --run 2: success on cooperative_credit_stream_test_2. Invalid final batch schedule, due_date and native CHECK, plus injected generator interruption, all rolled back previous batches; empty tables and restored triggers checked. Original and streaming audits matched all 5920 rows (4 branches, 100 members, 4 products, 140 loans, 2190 installments, 1735 payments, 1747 allocations). Independent branch indicators and overdue ratios passed; portfolio totals in BRL: principal 4360955.00, scheduled 5063467.62, paid 3730492.55, outstanding 1332975.07, matured 4386128.88, overdue 655636.33. Nonempty database protected. Nine SQL regressions completed successfully (01_integrity.sql, 03_snapshot.sql through 10_contractual_receivables.sql); final streaming audit and branch indicators passed.
- python tests/02_concurrency.py --database cooperative_credit_stream_test_2: all three checks passed, fixture cleaned up. Concurrent write blocked, excess payment rejected at commit, first payment persisted and failed transaction rolled back.

D-013 regression evidence complete. Combined remains the experimental default. Next gate D-014: 100000-member profile with fixed batch 1000, subject to available local resources. PERF-04 suspended; no additional algorithm changes or merge in this record.
