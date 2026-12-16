# Validação dos algoritmos financeiros

Em 16/12/2026, o autor informou que os testes de tests/test_amortization.py (commit 6d803e1) passaram localmente em Python 3.11.5. Não houve execução independente pelo assistente nem captura do resultado nesta etapa.

A suíte contém seis métodos de teste: SAC de referência, Price de referência, resíduo de arredondamento, taxa zero, matriz de 96 combinações e entradas inválidas. Verifica quantidade, sequência, amortização positiva, juros não negativos, soma exata do principal, saldo final zero e equivalência de valor presente.

A tolerância de valor presente decorre do arredondamento dos juros de cada período: até meio centavo por período descontado, com margem numérica relativa para a avaliação Decimal. A identidade resulta da recorrência do saldo contratual e do saldo final nulo. Não é uma tolerância regulatória.

Limitações: não prova correção para todos os valores possíveis; entradas que inviabilizam amortizações positivas em centavos são rejeitadas. Limite do gerador: 1200 parcelas. Cronogramas contratuais fixos, sem encargos de mora, renegociação ou recálculo por antecipação. Integração com o banco ainda a validar.
