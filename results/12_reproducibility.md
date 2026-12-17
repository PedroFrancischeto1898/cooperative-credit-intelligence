# VAL-01.1 — Auditoria de reprodutibilidade

Script: `src/audit_data.py` (68e612e).
Parâmetros: seed=42, members=100, reference_date=2026-12-01.
Evidência: saída do terminal fornecida pelo autor após execução local.

## Resultados

```text
PASS - repeated generation with identical parameters
PASS - branches: 4 rows match
PASS - members: 100 rows match
PASS - credit_products: 4 rows match
PASS - loans: 140 rows match
PASS - installments: 2190 rows match
PASS - payments: 1735 rows match
PASS - payment_allocations: 1747 rows match
PASS - independent branch totals: 4 rows match
PASS - independent branch overdue ratios
Portfolio totals (BRL):
  principal: 4360955.00
  scheduled: 5063467.62
  paid: 3730492.55
  outstanding: 1332975.07
  matured: 4386128.88
  overdue: 655636.33
SUCCESS: seed=42; members=100; reference_date=2026-12-01
All seven tables and independent branch indicators match. No data modified.
```

As sete tabelas totalizam 5.920 registros. Foram comparados os atributos de negócio e os relacionamentos, mapeando as identidades físicas pela ordem de inserção do carregador original. Os indicadores por agência foram recalculados independentemente em Python a partir da carteira regenerada; montantes comparados exatamente, proporções com tolerância absoluta de 10^-15 e tratamento de denominador zero.

A transação REPEATABLE READ READ ONLY preserva uma visão consistente e não permite modificações de dados persistentes da carteira. Não houve nova carga nem alteração das tabelas. As dez verificações relatadas nesta auditoria são adicionais às 67 verificações funcionais registradas anteriormente.

## Limites

A evidência é específica à semente, parâmetros, código e ambiente utilizados. Não estabelece reprodução idêntica em qualquer versão de Python nem para qualquer ordenação alternativa dos identificadores. A regeneração utiliza o mesmo gerador; a independência refere-se ao cálculo Python dos indicadores em contraste com SQL, não a uma segunda implementação completa do gerador. A auditoria não reexecuta todas as consultas analíticas nem mede desempenho. As etapas de indexação, exportação, integração e revisão final permanecem pendentes.
