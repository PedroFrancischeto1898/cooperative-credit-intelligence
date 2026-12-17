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

## Validação pendente

Executar no ambiente do autor; comparar as contagens, chaves, totais monetários e proporções com results/12_reproducibility.md; repetir exportação para outro diretório e conferir igualdade dos CSVs na mesma base e parâmetros. Importação CSV no BI e conexão PostgreSQL direta são etapas distintas e permanecem pendentes até teste efetivo. Para Excel/Power Query, importar com localidade compatível com ponto decimal e datas ISO, em vez de abrir por duplo clique.
