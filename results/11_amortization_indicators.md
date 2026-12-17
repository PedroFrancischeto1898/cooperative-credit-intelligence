# Script 09 — Q-07: comparação descritiva SAC e Price

Implementação: `sql/09_amortization_indicators.sql` (011cddf).
Testes: `tests/09_amortization_indicators.sql` (1dcb70e).
Resultado: 5/5 verificações aprovadas conforme confirmação do autor da execução local. Log integral não fornecido.

## Resultados em 01/12/2026

| Indicador | SAC | PRICE |
|---|---:|---:|
| Contratos | 73 | 67 |
| Capital emprestado | 2309481,00 | 2051474,00 |
| Prazo médio (meses) | 16,85 | 14,33 |
| Taxa mensal média | 1,84% | 2,06% |
| Juros contratuais | 376499,63 | 326012,99 |
| Recebido | 1876157,22 | 1854335,33 |
| Saldo em aberto | 809823,41 | 523151,66 |
| Vencido em aberto | 355158,42 | 300477,91 |
| Proporção vencida em aberto | 15,92% | 13,94% |

CSV fornecido pelo autor; totais conferidos com Decimal e reconciliados com os CSVs de agência e modalidade. Total de 140 contratos, R$ 4.360.955,00 de principal, R$ 702.512,62 de juros contratuais, R$ 5.063.467,62 em prestações, R$ 3.730.492,55 recebidos, R$ 1.332.975,07 pendentes, R$ 4.386.128,88 originalmente vencidos e R$ 655.636,33 vencidos em aberto.

As médias são por contrato, sem ponderação pelo número de parcelas. Diferenças descritivas não identificam efeito causal do sistema de amortização. Simulação controlada SAC/Price reservada ao projeto BI/Excel.

## Encerramento funcional

Confirmações de execução local: integridade 11/11, concorrência 3/3, amortização 6/6 métodos de teste, Q-01 10/10, Q-02 6/6, Q-03 5/5, Q-04 5/5, Q-05 5/5, Q-06 5/5, Q-07 5/5 e Q-08 6/6. Total: 67/67 verificações relatadas, incluindo métodos de teste de granularidade distinta; não corresponde a cobertura de código nem prova de ausência de falhas. A auditoria de reprodutibilidade, desempenho, exportação e revisão final permanece pendente.
