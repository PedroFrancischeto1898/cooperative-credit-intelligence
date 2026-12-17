# Validação dos scripts 07 e 10

## Script 07 — Q-05: evolução mensal do crédito concedido

- Implementação: `sql/07_monthly_originations.sql` (0b7523d).
- Teste: `tests/07_monthly_originations.sql` (fba5a0b).
- Resultado: 5/5 verificações aprovadas, conforme relato do autor da execução local.
- Cobertura: granularidade agência × mês, reconciliação do principal e da quantidade de contratos, médias, meses vazios, limites inclusivos e meses incompletos.

## Script 10 — Q-08: recebimentos contratuais e históricos

- Implementação: `sql/10_contractual_receivables.sql` (27362da).
- Teste: `tests/10_contractual_receivables.sql` (c23046a).
- Resultado: 6/6 verificações aprovadas, conforme relato do autor da execução local.
- Cobertura: reconciliação de saldos, granularidade, data efetiva de pagamentos, distribuição por agência de origem, antecipações, vencimento na referência e exclusão de contratos posteriores.

As duas suítes passaram segundo confirmação do autor no chat; o log integral e os resultados numéricos das consultas não foram fornecidos nesta etapa. Não se trata de execução remota pelo assistente, benchmark ou prova exaustiva. Os testes usam transações revertidas; sequências de identidade podem avançar.

Cabeçalhos dos scripts padronizados no commit c483990, sem alterações às instruções executáveis. A ordem de construção (07 e 10) é distinta da identificação das consultas (Q-05 e Q-08).

Projeção exclusivamente contratual, não probabilística: parcelas vencidas não possuem data estimada de recuperação; juros contratuais originais não equivalem a lucro ou juros pendentes efetivos.

Escopo funcional fechado: faltam implementar e validar os scripts 08 (Q-06, modalidades) e 09 (Q-07, SAC e Price). Permanecem as etapas transversais de reprodução, desempenho, exportação, integração e documentação final.
