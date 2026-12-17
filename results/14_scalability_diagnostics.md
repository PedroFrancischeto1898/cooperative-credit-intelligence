# PERF-01 — Diagnóstico de escalabilidade
17/12/2026. Referência: e191610e9b5befe62c05f658e3888343bf6ef3b4. Relatórios locais fornecidos pelo autor: profile_load_1000_bulk_1_diag.json e profile_load_10000_bulk_1_diag.json. Semente 42, mesmos índices candidatos e configurações reportadas. Ambos observaram zero chamadas das cinco funções financeiras por linha e auditoria integral aprovada.

| Métrica | 1.000 associados | 10.000 associados |
|---|---:|---:|
| Registros | 53427 | 537731 |
| Geração (s) | 0.1588781 | 1.4012273 |
| Inserção (s) | 0.8782997 | 11.1100679 |
| Reserva de IDs (s) | 0.1869527 | 2.0764740 |
| COPY total (s) | 0.6522931 | 8.9995513 |
| COPY parcelas (s) | 0.2278665 | 2.6559689 |
| COPY pagamentos (s) | 0.1920879 | 1.8354670 |
| COPY alocações (s) | 0.1899896 | 4.1999676 |
| ANALYZE (s) | 0.1159421 | 0.5657479 |
| Validação (s) | 0.1818946 | 3.8881324 |
| Carga até commit (s) | 1.1944103 | 15.6204209 |
| Auditoria (s) | 0.2238858 | 2.1300203 |
| Geração+carga+auditoria (s) | 1.5771742 | 19.1516685 |
| Pico geração (bytes) | 15307744 | 153374496 |
| Carteira retida (bytes) | 11540368 | 115359828 |
| Pico total auditoria (bytes) | 23324860 | 229960351 |
| Pico incremental auditoria (bytes) | 11784436 | 114600467 |

A carga de 10.000 variou de 26.7678 s no perfil anterior para 15.6204 s neste sem mudança de algoritmo. Não atribuir diferenças a uma causa específica. A memória rastreada pelo tracemalloc cresce aproximadamente proporcional ao volume; não mede RSS, memória nativa do driver ou do servidor. Prova estrutural de O(N) espaço no código atual; processamento por associado/lotes fixos é candidato para memória limitada. A etapa COPY concentra 81% da inserção; alocações são a tabela de maior custo. COPY inclui serialização, transferência, índices, FK e WAL, não isola esses fatores. Reserva de IDs representa 18,7% da inserção maior.

## Planos reproduzidos pós-commit

| Consulta | Execução 1000 (ms) | Execução 10000 (ms) | Shared hits 10000 |
|---|---:|---:|---:|
| loan_schedule | 10.578 | 327.017 | 2611 |
| due_date | 28.655 | 1049.495 | 400112 |
| payment_total | 16.351 | 548.928 | 3206 |
| installment_overpayment | 21.930 | 642.400 | 4819 |
| payment_borrower_date | 49.763 | 1859.572 | 923929 |

Todos os cinco planos de ambas as escalas registraram zero blocos temporários lidos/escritos e zero shared read blocks; isso não mede a carga em si. Não há evidência de spill nas consultas reproduzidas. due_date: Nested Loop com 199152 buscas no índice loans_pkey, Memoize com zero hits, 199152 misses, 94295 evictions na escala maior. Chave do cache (due_date, loan_id) não se repete nessa amostra. payment_borrower_date: cadeia Nested Loop, 138411 buscas em installments, 13272 em loans, 158313 em payments. As duas consultas somam ~65,7% do tempo dos cinco planos reproduzidos; não confundir com percentual da validação real. LIMIT 1 e estimativa de muitas violações podem favorecer baixo custo inicial, mas a base válida exige percorrer todos os candidatos; mecanismo documentado em https://www.postgresql.org/docs/current/using-explain.html. Não há comprovação de que alterar LIMIT mudará o plano de forma vantajosa.

## Próxima decisão (proposta original; fluxo aprovado posteriormente em D-011)
Priorizar reformulação em lotes por associado e auditoria em fluxo, preservando dados, sequência RNG, ordenação lógica, sequências de identidade, COPY, restrições e transação única. Medir memória e tempo comparáveis; preservar carregador bulk como referência. Considerar consolidar verificação de datas no agregado de cronograma (MIN(due_date) < contracted_at, com mesmas condições de integridade) e ensaio controlado de planos da consulta de compatibilidade depois, sem alterar parâmetros globais. Não aumentar work_mem sem evidência de benefício. Sem alterações no algoritmo neste registro. Relatórios brutos permanecem locais; resultados resumidos aqui. Main preservada.
