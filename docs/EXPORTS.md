# IMP-02.2 — Contrato de exportação para BI

A exportação consome as funções existentes, sem duplicar regras financeiras. Fonte: banco cooperative_credit com dados exclusivamente sintéticos. A transação REPEATABLE READ READ ONLY garante um snapshot comum; COPY TO STDOUT escreve CSV UTF-8, vírgula como separador, ponto decimal, cabeçalho e datas ISO. NULL é campo vazio não delimitado; não converter automaticamente NULL de razões e médias em zero. Valores monetários BRL, taxas e proporções como frações, não porcentagens. A leitura de arquivos é em fluxo; não implica memória limitada no servidor.

```powershell
python -m src.export_bi
```

Datas padrão: início 2024-01-01, referência 2026-12-01 (inclusive para pagamentos). A primeira data restringe apenas os históricos mensais. Use --start, --as-of e --output se necessário. Diretório padrão exports/portfolio_2024-01-01_2026-12-01; não sobrescreve arquivos. Exportação local ignorada pelo Git; uma amostra sintética pode ser publicada após revisão. A pasta final aparece após todas as consultas terem terminado com sucesso. A rotina não modifica o banco nem solicita nova carga.

## Granularidade e chaves

| CSV (nome sem extensão) | Uma linha por | Chave no conjunto exportado |
|---|---|---|
| installment_snapshot | Parcela de contrato elegível na referência | installment_id |
| branch_indicators | Agência de origem | branch_id |
| branch_aging | Agência de origem e faixa de atraso | branch_id, aging_order |
| collection_priorities | Associado com atraso | member_id |
| monthly_originations | Mês e agência de origem | month_start, branch_id |
| product_indicators | Modalidade | product_id |
| amortization_indicators | Sistema de amortização | amortization_system |
| contractual_receivables | Agência e período contratual | branch_id, period_type, month_start (NULL para OVERDUE/DUE_TODAY) |
| monthly_receipts | Mês e agência de origem | month_start, branch_id |
| branches | Agência | branch_id |
| credit_products | Modalidade | product_id |
| members | Associado sintético, cadastro atual | member_id |
| loans | Contrato elegível na referência | loan_id |

Os nove primeiros arquivos são saídas analíticas; os quatro restantes permitem construir relações, filtros e medidas sobre a granularidade de parcela/contrato. Catálogos são atuais, não versionados. Use branch_id/originating_branch_id para origem do contrato; current_branch_id é a agência atual do associado. Não misturar as duas semânticas. Não relacionar diretamente várias tabelas de fatos por chaves repetidas; usar dimensões e filtros com cardinalidade e direção explícitas. Evitar somar snapshots ou agregações distintas da mesma carteira. Taxas consolidadas = soma do numerador / soma do denominador, e contagens distintas e médias devem respeitar granularidade e contexto. O histórico de recebimentos agregado por agência não permite análise retroativa por modalidade sem dados adicionais. Não interpretar fluxo contratual como previsão.

## Validação e importação no Power BI

Exportação validada: 13 CSVs, 2.935 linhas, igualdade dos pares SHA-256 e reconciliação financeira (results/18_csv_export.md). A conexão PostgreSQL em modo Importar e a importação CSV foram verificadas localmente para branch_indicators (results/19_power_bi_integration.md).

### PostgreSQL

No Power BI Desktop, Obter dados > Banco de dados PostgreSQL. Servidor localhost:5432, banco cooperative_credit, modo Importar e credenciais locais. Nas opções avançadas, usar a consulta:

```sql
SELECT * FROM public.branch_indicators(CAST('2026-12-01' AS DATE))
```

### CSV

1. Obter dados > Texto/CSV > branch_indicators.csv. Origem 65001 (UTF-8), delimitador vírgula, sem detecção automática de tipos.
2. Transformar Dados. Promover cabeçalhos se necessário; remover etapas automáticas que interpretem números com localidade incompatível antes da conversão explícita.
3. Sobre os valores textuais originais, converter contracted_principal, contracted_installment_amount, paid_amount, outstanding_amount, matured_amount e overdue_amount para Número decimal fixo, usando localidade Inglês (Estados Unidos). Converter overdue_ratio para Número decimal com a mesma localidade; reference_date para Data, branch_id, loan_count e borrower_count para inteiro; manter branch_code e branch_name como texto.
4. Conferir as quatro agências, os valores e proporções; Fechar e Aplicar. A localidade de conversão não altera moeda ou idioma de apresentação. Para outros CSVs, respeitar granularidade e tipos próprios de cada tabela.

A evidência cobre uma função e um CSV no Power BI Desktop, não DirectQuery, atualização agendada, importação de todos os CSVs ou validação de um modelo semântico final. Não foi confirmada a gravação do PBIX. Para Excel/Power Query, usar importação com localidade compatível, em vez de abrir CSV por duplo clique.


## Proveniência entre projetos

Ao transferir os CSVs para o projeto Excel/Power BI, preserve um registro junto ao conjunto exportado com: commit da geração/exportação (ou indicação de versão desconhecida), semente e quantidade de associados informadas pelo responsável pela carga, data de início e referência, data da exportação, contagem de linhas e SHA-256 de cada CSV. O exportador não persiste nem infere a semente; não declarar valores que não tenham sido confirmados. Os hashes da carteira de referência em results/18_csv_export.md dizem respeito aos arquivos efetivamente avaliados, não a qualquer reconstrução com IDs distintos. Não misturar arquivos de exportações diferentes. Para selecionar uma base isolada, use `python -m src.export_bi --database NOME --output CAMINHO`.
