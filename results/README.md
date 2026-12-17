# Índice de evidências e reprodução

Os registros numerados são históricos: descrevem resultados e pendências na data da etapa, sem reescrever aprovações anteriores. O estado atual está em [D-016](../docs/DECISIONS.md) e [verificação final](../docs/RELEASE_CHECK.md). As execuções são locais, relatadas pelo autor; não equivalem a uma reprodução independente de todos os testes.

| Registro | Evidência / objetivo | Estado da etapa |
|---|---|---|
| [01](01_integrity.md) | Invariantes, rollback | Aprovado nos casos testados |
| [02](02_concurrency.md) | Uma disputa concorrente, três verificações | Aprovado |
| [03](03_amortization.md) | SAC/Price, valor presente e arredondamento | Aprovado |
| [04](04_generation.md) | Carteira de referência | Carga concluída |
| [05](05_snapshot.md) | Snapshot por parcela | Aprovado |
| [06](06_branch_indicators.md) | Indicadores por agência | Aprovado |
| [07](07_branch_aging.md) | Faixas de atraso | Aprovado |
| [08](08_collection_priorities.md) | Rankings e reconciliação | Aprovado |
| [09](09_monthly_and_receivables.md) | Concessão, recebimentos e fluxo contratual | Aprovado |
| [10](10_product_indicators.md) | Indicadores por modalidade | Aprovado |
| [11](11_amortization_indicators.md) | Indicadores por sistema | Aprovado |
| [12](12_reproducibility.md) | Auditoria de referência | Aprovado |
| [13](13_bulk_load.md) | Carga em massa, regressão e perfil | Concluído; referência histórica |
| [14](14_scalability_diagnostics.md) | Diagnóstico de gargalos | Concluído |
| [15](15_stream_load.md) | Geração e auditoria em lotes | Concluído |
| [16](16_combined_validation.md) | Equivalência, perfil pareado e regressão final | Concluído |
| [17](17_final_scalability.md) | 100 mil associados, análise assintótica | Concluído; otimização encerrada |
| [18](18_csv_export.md) | 13 CSVs, hashes e reconciliação | Concluído |
| [19](19_power_bi_integration.md) | Um CSV e uma função no Power BI | Concluído no escopo |
| [20](20_release_review.md) | Revisão e triagem de segurança | Revisão concluída; publicação pendente |
| [21](21_final_reproduction.md) | Reprodução da instalação, carga, auditoria, CSV e testes unitários | Aprovada |

## Reproduzir experimentos

Execute a partir da raiz, em ambiente local PostgreSQL com permissão para criar bases experimentais. Cada novo perfil ou teste cria um banco isolado; escolha identificadores ainda não usados. Os perfis grandes exigem espaço de dados/WAL e recursos adequados.

```powershell
python -m unittest discover -s tests -v
python -m src.verify_stream_load --run 2
python tests/02_concurrency.py --database cooperative_credit_stream_test_2
python -m src.profile_stream --members 10000 --batch-size 1000 --run 1 --validator reference
python -m src.compare_validation --run 1 --profile-database cooperative_credit_profile_10000_stream_1000_1_reference
python -m src.profile_stream --members 10000 --batch-size 1000 --run 1 --validator combined
python -m src.profile_stream --members 100000 --batch-size 1000 --run 1 --validator combined
```

A comparação dos validadores usa um novo banco de fixtures e um perfil de 10 mil associados já existente, somente leitura. A convenção histórica sem sufixo de validador também pode ser selecionada explicitamente se esse banco existir. O benchmark de índices é separado: `python -m src.benchmark --members 100 --prepare`. Os tempos, planos e hashes podem variar com ambiente, estado de cache e identidades. Não é necessário repetir todos os perfis para usar a carteira.

## Política de evidências brutas

Os JSONs produzidos automaticamente ficam locais e são ignorados pelos padrões específicos em .gitignore. Não confundir a exclusão Git com remoção dos arquivos. Antes de divulgar cópias selecionadas, revisar credenciais, caminhos, dados pessoais e metadados. Preservar os originais; documentar eventuais redações. O diretório results/evidence/ é reservado a cópias revisadas, não a relatórios adicionados indiscriminadamente. As sínteses acima são versionadas; não se afirma que os JSONs originais estejam disponíveis neste repositório.
