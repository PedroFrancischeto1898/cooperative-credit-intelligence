# Q-02 — Indicadores financeiros por agência

Data: 16/12/2026. Execução local confirmada pelo autor. Os três CSVs fornecidos pelo autor contêm os mesmos quatro registros, com diferentes ordenações.

Implementação: `sql/04_branch_indicators.sql` (a414e4a).
Consultas: `sql/branch_rankings.sql` (presença no main verificada).
Testes: `tests/04_branch_indicators.sql` (c53066d).

Resultado dos testes: 6/6 aprovados, conforme relato do autor. Não foi fornecido log completo nesta etapa.

## Resultados observados em 01/12/2026

| Agência | Contratos | Saldo das prestações em aberto | Vencido em aberto | Proporção vencida em aberto |
|---|---:|---:|---:|---:|
| B01 | 36 | 308821,15 | 140605,52 | 13,82% |
| B02 | 33 | 395320,38 | 143637,69 | 14,36% |
| B03 | 37 | 302509,79 | 172251,87 | 15,39% |
| B04 | 34 | 326323,75 | 199141,25 | 15,95% |

Totais reconciliados a partir dos CSVs com Decimal: 140 contratos, principal contratado R$ 4.360.955,00; prestações contratadas R$ 5.063.467,62; recebido R$ 3.730.492,55; saldo em aberto R$ 1.332.975,07; valor original vencido R$ 4.386.128,88; vencido em aberto R$ 655.636,33; proporção consolidada 14,9479495%.

O ranking por proporção e por valor vencido em aberto foi B04, B03, B02, B01; o ranking por saldo total em aberto foi B02, B04, B01, B03.

B04 é candidata a investigação por ambos os critérios de atraso, sem inferir causas, eficiência causal da cobrança ou probabilidade de recuperação. O indicador é gerencial, não regulatório. A proporção consolidada é razão de somas, não média simples das proporções. Contagens distintas de titulares por agência não são necessariamente aditivas entre agências. O catálogo não possui data de criação da agência; agências sem contratos na referência são mantidas com totais zero e proporção NULL.
