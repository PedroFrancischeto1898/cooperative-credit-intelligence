# Validação de concorrência — execução local

Data: 16/12/2026. Ambiente: Windows 64 bits, PostgreSQL 19.0, Python 3.11.5 e Psycopg 3.3.10, conforme verificações e informações do autor.

Script: tests/02_concurrency.py (ce1cb40).

## Cenário experimental

Uma parcela de R$ 500 recebe duas tentativas de pagamento de R$ 400 em conexões independentes, com isolamento READ COMMITTED. A primeira transação mantém o bloqueio enquanto a segunda tenta efetuar a alocação. Uma terceira conexão observa a espera por meio de pg_blocking_pids. Após a confirmação da primeira transação, a segunda deve ser rejeitada pelo trigger de integridade no commit.

## Resultados observados

A captura de tela apresentada pelo autor mostra:

| Verificação | Resultado |
|---|---|
| 01 — Escrita concorrente bloqueada pela primeira transação | PASS |
| 02 — Pagamento concorrente excessivo rejeitado no commit | PASS |
| 03 — Apenas o primeiro pagamento persistiu; segunda transação revertida | PASS |

Resultado final: SUCCESS: 3 concurrency checks passed; fixture cleaned up.

O valor persistido verificado pelo script foi R$ 400, correspondendo a saldo residual de R$ 100. O script confirmou a limpeza da fixture. Sequências de identidade podem ter avançado.

## Interpretação e limitações

O resultado evidencia o funcionamento da estratégia de bloqueio e validação adiada no cenário específico executado. Em conjunto com results/01_integrity.md, foram aprovadas 11 verificações sequenciais e 3 verificações de concorrência.

Não constitui prova geral de ausência de condições de corrida, deadlocks ou falhas em todas as combinações de operações. Outros cenários, incluindo alterações concorrentes em registros-pai, múltiplas parcelas e ordens distintas de aquisição de bloqueios, não foram cobertos por este experimento. Os resultados foram registrados a partir da execução local do autor, e não de execução independente pelo assistente.

Próxima etapa: implementar e validar algoritmos financeiros SAC/Price e geração sintética reproduzível.
