# Validação estrutural e de integridade — execução local

Data: 16/12/2026. Ambiente informado e confirmado por capturas de tela do autor: PostgreSQL 19.0, Windows 64 bits, pgAdmin 4, banco cooperative_credit.

Scripts: sql/01_schema.sql (b76998d), sql/02_integrity.sql (e98db59), tests/01_integrity.sql (48ff4e2).

O autor confirmou a criação das sete tabelas e a instalação dos triggers. A captura de tela da aba Messages mostrou PASS 01 a PASS 11, SUCCESS e ROLLBACK. Resultado registrado a partir dessa evidência, não de execução independente pelo assistente.

| Teste | Resultado observado |
|---|---|
| 01 — Contrato válido e pagamento distribuído | PASS |
| 02 — Cronograma incompleto | PASS (rejeitado) |
| 03 — Principal inconsistente | PASS (rejeitado) |
| 04 — Soma das alocações incompatível | PASS (rejeitado) |
| 05 — Pagamento excessivo | PASS (rejeitado) |
| 06 — Vencimento inválido | PASS (rejeitado) |
| 07 — Data de pagamento inválida | PASS (rejeitado) |
| 08 — Titular incompatível | PASS (rejeitado) |
| 09 — Exclusão inválida | PASS (rejeitada) |
| 10 — Alteração de alocação inconsistente | PASS (rejeitada) |
| 11 — Estado original preservado após rejeições | PASS |

Tempo exibido pelo pgAdmin: 185 ms para o script; observação isolada, sem finalidade de benchmark. ROLLBACK confirmou a reversão da fixture; sequências de identidade podem ter avançado.

## Limitações e próximos passos

Os testes forçam as restrições adiadas com SET CONSTRAINTS ALL IMMEDIATE e verificam casos sequenciais e reversão de subtransações. Não demonstram ainda o comportamento de duas transações concorrentes nem a correção dos algoritmos SAC/Price. A validação integral continua pendente, inclusive testes de commit/rollback em conexões reais e análise de consultas. Não interpretar 11/11 como prova de ausência de falhas em todos os cenários.
