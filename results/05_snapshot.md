# Q-01 — Validação da posição financeira por parcela

Data: 16/12/2026. Execução local pelo usuário no PostgreSQL, com saída textual fornecida no chat.

Implementação: `sql/03_installment_snapshot.sql` (0b83013).
Testes: `tests/03_snapshot.sql` (4fff39c).

A inspeção inicial de 10 linhas (referência 2026-12-01) apresentou oito parcelas quitadas e duas vencidas em aberto, com saldo de R$ 6.096,35. A amostra não é representativa da carteira.

```text
PASS 01 - Dataset grain and total payments reconciled
PASS - 2026-02-01: installment 2194, DUE_TODAY
PASS - 2026-02-05: installment 2194, OVERDUE
PASS - 2026-02-05: installment 2195, NOT_DUE
PASS - 2026-02-05: installment 2196, NOT_DUE
PASS - 2026-02-10: installment 2194, PAID
PASS - 2026-03-01: installment 2195, DUE_TODAY
PASS - 2026-03-10: installment 2195, PAID
PASS - 2026-04-02: installment 2196, OVERDUE
PASS - Contract date boundary
SUCCESS: 10 snapshot checks passed. Rolling back fixture.
ROLLBACK
Query returned successfully in 571 msec.
```

Resultado: 10/10 verificações aprovadas. O teste reconciliou a granularidade e a soma dos pagamentos da base existente, além de verificar os resultados esperados em uma fixture isolada. O rollback exclui os registros temporários; sequências de identidade podem avançar.

Limitações: não constitui benchmark da função, prova exaustiva de correção ou auditoria independente de reprodutibilidade da geração. A posição histórica é reconstruída a partir do estado atual dos contratos e das alocações, não de um histórico de versões dessas entidades. Não interpretar datas posteriores ao corte da geração como observações reais.

Verificação adicional relatada pelo usuário na base gerada: `sql/distributed_payments.sql` retornou 12 pagamentos com mais de uma alocação entre 1.735 pagamentos; 1.747 alocações no total. Pelas restrições de integridade, os demais 1.723 pagamentos possuem uma alocação e os 12 distribuídos possuem duas.
