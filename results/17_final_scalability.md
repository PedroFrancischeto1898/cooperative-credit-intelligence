# VAL-02 — Validação final em escala e análise de complexidade

17/12/2026. Fonte: relatório local fornecido pelo autor profile_load_100000_stream_1000_1_combined.json; comparação com profile_load_10000_stream_1000_1_combined.json (results/16_combined_validation.md). Mesmas configurações registradas, seed 42, lote 1000, combined, cinco índices candidatos. Não se controla toda a carga externa da máquina.

## Resultado
| Tabela | 10000 | 100000 |
|---|---:|---:|
| branches | 4 | 4 |
| members | 10000 | 100000 |
| credit_products | 4 | 4 |
| loans | 13278 | 133244 |
| installments | 199152 | 1997082 |
| payments | 156980 | 1579638 |
| payment_allocations | 158313 | 1593210 |
| Total | 537731 | 5403182 |

Auditoria integral aprovada, contagens correspondentes, observed_calls_match=true, functions=[] em ambas as cargas. Regressões D-013 aprovadas e registradas em results/16_combined_validation.md. O perfil grande verifica linhas, não executa novamente os indicadores independentes (já testados na integração).

| Métrica | 10000 | 100000 |
|---|---:|---:|
| Lotes | 10 | 100 |
| Geração (s) | 2.1736365 | 36.7971194 |
| Geração + inserção (s) | 16.7323601 | 269.6973779 |
| ANALYZE (s) | 0.9708050 | 1.2938659 |
| Validação (s) | 3.7454041 | 44.4949464 |
| Geração + carga até commit (s) | 21.4975438 | 315.5251274 |
| Auditoria (s) | 3.8914325 | 58.3081201 |
| Total geração/carga/auditoria (s) | 25.3889763 | 373.8332475 |
| Pico geração Python (bytes) | 12015284 | 12302036 |
| Pico auditoria Python (bytes) | 29174910 | 29918914 |

R2/R1=10.0481133; T2/T1=14.7242348; razão relativa de crescimento=1.4653731; throughput=21179.70 -> 14453.45 registros/s; eficiência relativa=0.6824201. Memória rastreada +2.3866% e +2.5502%. Critérios D-014 satisfeitos: ambos os picos <2x, crescimento temporal <1.5*10.0481133=15.0721699, sem erros reportados. Margem temporal pequena; não interpretar como prova de linearidade. A duração total do comando inclui EXPLAIN e passe adicional sob tracemalloc, excluídos do tempo agregado.

## Planos reproduzidos após commit
| Consulta | 10000 ms | 100000 ms | hits 100000 | reads 100000 |
|---|---:|---:|---:|---:|
| schedule/date | 330.960 | 4316.624 | 8 | 26138 |
| payment total | 542.780 | 6234.813 | 6 | 32200 |
| overpayment | 792.448 | 12706.497 | 4786533 | 36533 |
| borrower/date | 2300.190 | 18458.973 | 9854505 | 49741 |

Zero blocos temporários lidos/escritos nos quatro planos, zero linhas de violação. Cronograma e pagamentos preservam Merge Join/aggregate sorted. Overpayment muda de Merge Join para Nested Loop com 1593210 buscas em installments_pkey; incremental sort permanece. Borrower/date mantém três Nested Loops, 1593210 buscas em installments, 133219 em loans (Memoize 1459991 hits), 1593210 em payments. Leituras shared_reads passam de zero a valores positivos; não equivalem necessariamente a leituras físicas de disco. Planos reproduzidos não são necessariamente os planos internos do DO; tempos não representam parcelas exatas da validação integrada. Mudanças no plano e cache mostram dependência de escala; não isolam causalmente o aumento de tempo. Não foi medida memória RSS, nativa, do servidor, tamanho em disco/WAL ou custo total de IO. Um ensaio por escala.

## Modelo de complexidade
N = número total de registros gerados nas sete tabelas; M = associados; b = tamanho de lote em associados. Com catálogos fixos e 1–2 contratos, no máximo 24 parcelas por contrato e no máximo dois eventos por parcela, N=Theta(M), lote com O(b) registros. Precisão Decimal e largura dos registros fixas no modelo; operações de lista/dicionário usuais (hash esperado/amortizado), sem crescimento arbitrário de prazos ou de pagamentos. A materialização/auditoria integral tem limite inferior Omega(N) de trabalho e armazenamento de dados Theta(N).

- iter_batches: um RNG, percorre associados, contratos, parcelas, eventos; ordena por data apenas eventos de um associado (no máximo 96), e business_rows ordena alocações de um pagamento dentro de um associado (limite constante). Geração e preparação Theta(N), espaço auxiliar Theta(min(b,M)) para lote não vazio. Com b fixo, Theta(1) em N. Antes: coleções globais Theta(N), ordenação global com limite superior O(N log N), sem afirmar que esse limite era atingido.
- _reserve_ids: gera e recebe identificadores em lotes, sorted em até O(b log(b+1)) por lote, limite total O(N log(b+1)), espaço O(b). A ordem prática pode reduzir o custo (Timsort); não pressupor contiguidade ou início de sequência. COPY escreve cada linha, Theta(N) de preparação/envio Python, O(ceil(M/b)) chamadas de COPY/reserva com número de tabelas fixo; não elimina trabalho de restrições ou índices no servidor.
- audit_stream: sete cursores nomeados, fetchmany limitado pelo lote, comparações linha a linha e verificação de excedentes, regeneração determinística. Theta(N) de trabalho Python e Theta(b) de espaço para b<=M. ORDER BY pode exigir estratégia de acesso/ordenação no SGBD; uso de cursor não prova memória limitada no servidor. Indicadores independentes opcionais têm mapas locais ao lote e totais de catálogo fixo.
- PostgreSQL: modelo abstrato de operações em índices B-tree de altura O(log N), quantidade fixa de índices e FKs por linha: manutenção/verificação indexada O(N log N) sob essas hipóteses. Não é garantia de tempo real nem prova sobre internals, WAL, locks, cache, concorrência ou checkpoints. Merge Join de entradas já ordenadas, chave única em um lado e saída O(N), custo O(N) de junção + agregação ordenada. Nested Loop com busca de chave única indexada O(N log N), não automaticamente quadrático; Memoize pode reduzir buscas. Overpayment incremental sort O(N log N) como limite geral, O(N) sob grupos de tamanho limitado no modelo sintético. Auditoria SQL ordenada pode usar índice ou ordenação O(N log N) no modelo usual. Assim, para os planos observados e hipóteses descritas, limite superior de trabalho modelado O(N log N) com b fixo; limite inferior Omega(N); não demonstrada classe Theta do pipeline completo nem optimalidade global. O planejador pode escolher outros planos. ANALYZE, I/O, WAL, custos administrativos e memória interna não analisados formalmente; não confundir limite modelado com limite de todo PostgreSQL.
- Espaço persistente Theta(N) no modelo de registros de largura limitada, número fixo de índices e armazenamento sem acúmulo histórico ilimitado. Espaço auxiliar Python não é RSS ou memória do servidor. PostgreSQL documenta que a fila de eventos de FK pode consumir memória em cargas muito grandes; as FKs continuam ativas. Não removê-las para atingir metas de desempenho.

Referências técnicas: [Using EXPLAIN](https://www.postgresql.org/docs/19/using-explain.html), [Planner/Optimizer](https://www.postgresql.org/docs/current/planner-optimizer.html), [Populating a Database](https://www.postgresql.org/docs/current/populate.html).

## Encerramento
Critérios experimentais D-014 satisfeitos; resultados corroboram a análise espacial, não provam complexidade assintótica temporal. PERF-04 continua suspensa. Sem nova otimização. Prosseguir para revisão/consolidação do código, índices, documentação e instruções de uso; preservar referências experimentais e revisar segurança antes da publicação. Nenhuma alteração de algoritmo ou merge neste registro. A aprovação final de merge permanece necessária.
