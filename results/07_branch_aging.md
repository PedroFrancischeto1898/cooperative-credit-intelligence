# Q-03 — Antiguidade dos atrasos por agência

Data: 16/12/2026. Implementação: `sql/05_branch_aging.sql` (54b9b67). Testes: `tests/05_branch_aging.sql` (6ec5953).

Faixas gerenciais aprovadas pelo autor: 1–30, 31–60, 61–90, 91–180 e 181+ dias. Granularidade: agência de origem × faixa. O produto cartesiano preserva faixas vazias; a função de janela calcula a participação no saldo vencido da agência. Se o saldo vencido total é zero, a participação é NULL.

## Resultados da exportação XML em 01/12/2026

| Agência | Parcelas em atraso | Saldo vencido | Saldo 181+ | Participação 181+ |
|---|---:|---:|---:|---:|
| B01 | 58 | 140605,52 | 90560,16 | 64,41% |
| B02 | 69 | 143637,69 | 85903,14 | 59,81% |
| B03 | 57 | 172251,87 | 144156,53 | 83,69% |
| B04 | 75 | 199141,25 | 156207,10 | 78,44% |
| Total | 259 | 655636,33 | 476826,93 | 72,73% |

Os 20 registros reconciliam com os saldos da Q-02. A B03 apresenta a maior participação relativa de atrasos superiores a 180 dias; a B04 apresenta o maior montante nessa faixa. Não inferir causalidade, risco regulatório ou recuperabilidade.

## Validação

Autor confirmou 5/5 testes locais aprovados, sem log completo nesta etapa. Testes cobrem granularidade, reconciliação de valores e contagens, participações, fronteiras das faixas, pagamento parcial, exclusão de parcelas quitadas/futuras/no vencimento e agência vazia. Fixture revertida por rollback; sequências podem avançar.

O autor informou ter salvo a consulta de exploração como aging_ranking.sql; sincronização remota não verificada nesta etapa.
