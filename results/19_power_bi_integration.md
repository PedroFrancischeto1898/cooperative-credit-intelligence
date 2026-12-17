# IMP-02.2 — Interoperabilidade com Power BI Desktop

17/12/2026. Evidência: capturas de tela fornecidas pelo autor durante o teste local. Carteira de referência com 100 associados, data 2026-12-01.

## Teste 1 — PostgreSQL

Conexão localhost:5432, banco cooperative_credit, modo Importar, consulta:

```sql
SELECT * FROM public.branch_indicators(CAST('2026-12-01' AS DATE))
```

Prévia de quatro linhas (agências B01–B04), 140 contratos (36, 33, 37, 34). Valores conferidos com a carteira de referência.

## Teste 2 — CSV

Arquivo branch_indicators.csv, um dos 13 arquivos reconciliados em results/18_csv_export.md. A detecção automática de tipos interpretou o ponto decimal segundo a localidade brasileira (por exemplo, 876850.25 como 87685025), distorcendo também a proporção. Removidas as conversões incorretas, os valores textuais originais foram recuperados e convertidos com localidade en-US. Os seis valores monetários usam número decimal fixo; overdue_ratio usa número decimal. A conversão não altera a moeda ou a apresentação brasileira. UTF-8 e delimitador vírgula são o contrato do exportador.

Conferência visual dos quatro registros nas duas prévias:

| Agência | Recebido BRL | Saldo em aberto BRL | Original vencido BRL | Vencido em aberto BRL |
|---|---:|---:|---:|---:|
| B01 | 876850.25 | 308821.15 | 1017455.77 | 140605.52 |
| B02 | 856933.75 | 395320.38 | 1000571.44 | 143637.69 |
| B03 | 946954.45 | 302509.79 | 1119206.32 | 172251.87 |
| B04 | 1049754.10 | 326323.75 | 1248895.35 | 199141.25 |

Proporções exibidas coerentes nas duas prévias, considerando arredondamento visual. Captura final no Power BI Desktop mostra as tabelas Consulta1 (PostgreSQL) e branch_indicators (CSV) no painel Dados após Fechar e Aplicar.

## Conclusão e limites

Teste de interoperabilidade aprovado para uma função SQL e um CSV em modo de importação. Não houve validação automatizada do modelo Power BI, de DirectQuery, de atualização agendada, de todas as demais importações ou de dashboard. Gravação do PBIX não confirmada; arquivo e capturas não versionados. Nenhuma alteração no banco, exportador ou algoritmos. IMP-02.2 concluída; DOC-01 permanece pendente.
