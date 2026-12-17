# Reprodução ponta a ponta da versão definitiva

Data: 17/12/2026. Commit executado: ac9e2bd7bf693bbf5e7a2a43fe02907859fe3c9f. Evidência: saídas de terminal fornecidas pelo autor, execução local em Windows/PowerShell, ambiente virtual existente e PostgreSQL. Banco isolado: cooperative_credit_release_test_1. Semente 42, 100 associados, lote 1000, validador combined, referência 2026-12-01.

## Inicialização e carga

Após sincronizar main, o autor confirmou o banco correto e executou os dez arquivos SQL numerados na ordem, via Psycopg em conexão autocommit, com verificação prévia de ausência de tabelas públicas. Todos reportaram PASS. A tentativa anterior com esquema ainda não instalado falhou antes da carga; não houve registros inseridos nessa tentativa. O fluxo corrigido não requereu mudança de código.

```powershell
python -m src.load_portfolio --database cooperative_credit_release_test_1 --seed 42 --members 100 --batch-size 1000
python -m src.audit_data --database cooperative_credit_release_test_1 --seed 42 --members 100
python -m src.export_bi --database cooperative_credit_release_test_1 --output exports/release_test_1
python -m unittest discover -s tests -v
```

| Tabela | Carregados e auditados |
|---|---:|
| branches | 4 |
| members | 100 |
| credit_products | 4 |
| loans | 140 |
| installments | 2190 |
| payments | 1735 |
| payment_allocations | 1747 |
| Total | 5920 |

Carga: SUCCESS, All records committed. Auditoria: geração repetida idêntica, sete tabelas correspondentes, totais independentes de quatro agências e proporções vencidas aprovados. Nenhum dado modificado pela auditoria.

| Indicador (BRL) | Total obtido |
|---|---:|
| principal | 4360955.00 |
| scheduled | 5063467.62 |
| paid | 3730492.55 |
| outstanding | 1332975.07 |
| matured | 4386128.88 |
| overdue | 655636.33 |

Correspondência integral com os totais da carteira de referência em [12](12_reproducibility.md).

## Exportação

Período: 2024-01-01 a 2026-12-01. Saída SUCCESS: 13 CSV files.

| CSV | Linhas de dados |
|---|---:|
| installment_snapshot | 2190 |
| branch_indicators | 4 |
| branch_aging | 20 |
| collection_priorities | 91 |
| monthly_originations | 144 |
| product_indicators | 4 |
| amortization_indicators | 2 |
| contractual_receivables | 88 |
| monthly_receipts | 144 |
| branches | 4 |
| credit_products | 4 |
| members | 100 |
| loans | 140 |
| Total | 2935 |

Contagens iguais às de [18](18_csv_export.md). Os hashes dos novos arquivos não foram coletados nesta execução; não se afirma nova igualdade binária nem nova importação Power BI.

## Testes unitários

14/14 aprovados em 0,432 s: seis de amortização, três de seleção/equivalência estrutural dos validadores, dois de diagnóstico e três de geração em lotes. Resultado unittest: OK.

## Conclusão e limites

Reprodução local das interfaces de publicação aprovada. O resultado não substitui os testes de concorrência, regressões SQL e perfis grandes anteriormente registrados, que não foram repetidos nesta etapa. A verificação final não requer repetir a escala de 100 mil associados. Os CSVs e JSONs locais não foram adicionados ao Git; nenhum caminho pessoal ou senha foi reproduzido neste registro. Publicação posteriormente confirmada em 17/12/2026, conforme [registro de encerramento](20_release_review.md).
