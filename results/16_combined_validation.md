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
