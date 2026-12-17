# Script 08 — Q-06: comparação por modalidade de crédito

Implementação: `sql/08_product_indicators.sql` (a52248d).
Testes: `tests/08_product_indicators.sql` (c0dcbaf).
Resultado: 5/5 verificações aprovadas segundo confirmação do autor da execução local. Log integral não fornecido.

## Resultados do CSV — 01/12/2026

| Modalidade | Contratos | Principal | Juros contratuais | Vencido em aberto | Proporção vencida em aberto |
|---|---:|---:|---:|---:|---:|
| Housing | 47 | 1478267,00 | 208813,78 | 256869,10 | 17,10% |
| Rural | 32 | 1167612,00 | 216655,36 | 180222,38 | 15,28% |
| Business | 29 | 837951,00 | 121911,33 | 121279,21 | 14,90% |
| Personal | 32 | 877125,00 | 155132,15 | 97265,64 | 10,92% |
| Total | 140 | 4360955,00 | 702512,62 | 655636,33 | 14,95% |

Recebido: R$ 3.730.492,55; saldo em aberto: R$ 1.332.975,07. A modalidade habitacional lidera os dois critérios de atraso nesta carteira sintética, sem inferência causal ou generalização para dados reais. Juros contratuais não equivalem a lucro.

O autor aprovou manter o banco na comparação descritiva e reservar a comparação matemática controlada de SAC e Price para o projeto BI/Excel. A simulação contrafactual não integra o escopo SQL.
