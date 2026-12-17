# IMP-02.2 — Validação da exportação CSV

Exportador: commit 533534fdb1d29d178625689c5ae8449222be300c.
Execução local pelo autor; duas pastas exportadas com início 2024-01-01 e referência 2026-12-01, fornecidas em validation.zip. Verificação independente em Python, com Decimal, sobre os arquivos recebidos.

## Evidências

| Arquivo | Linhas | SHA-256 (igual nas duas exportações) |
|---|---:|---|
| amortization_indicators.csv | 2 | 19d618baf633875b6b3ff6f25929e52e7ffc09ad9fc4871fe7fbdb5ea85f63dc |
| branch_aging.csv | 20 | 558c95675d387d362604f515aee1ec9b5bf03b590442f61bc870dea4043c1e30 |
| branch_indicators.csv | 4 | 405b1aac742f34733ab3295a0547a28f9014bfcfd0479c308db778e5f65094b9 |
| branches.csv | 4 | a97fb7c185c2292522a0fc4eab8519778fe23f3177a2a544915cd48d7b12cbd3 |
| collection_priorities.csv | 91 | d288a4cb5e93368a2b11f283cf863a7cc9ce0d90b37c931b06d505325a34a94f |
| contractual_receivables.csv | 88 | 0244d77914d2009874e07d0050072d26bed7285f34e795af8e3ce270a99e3a00 |
| credit_products.csv | 4 | 0a40dc94a83486ed700000dab7a0e262127c443d6987182266cc67d98d872fe2 |
| installment_snapshot.csv | 2190 | 32eaf351d47bd55e22e5012072f050614096ced0026e0874133a4e8007f5e5db |
| loans.csv | 140 | 000e3b1e5758879b55e05d544ca5682584478d78e26fe0c24fac4f0b903b68b3 |
| members.csv | 100 | 27e9d9ac0815fec33ff4dc126d6b2b0f08603c4b397382e57966fbc6289522fd |
| monthly_originations.csv | 144 | 62950e47766ebc9dca38109d6c76c7fb58d158e53a9d96feb78bbb2f17d1429e |
| monthly_receipts.csv | 144 | 5b6a96404471a4c88844eb01e9f8d5543f5aaabba05efbaae9c91ead8a0d5970 |
| product_indicators.csv | 4 | 29e42a575be0b53f097b4f2a67659e7b27e0d62d7113f515e82f8eb1b7b9b00a |

Total: 2935 linhas por exportação. Chaves declaradas em docs/EXPORTS.md únicas; referências temporais coerentes. Relações associado-agência, contrato-associado/agência/modalidade e parcela-contrato conferidas. Todas as parcelas verificadas quanto a identidade prestação=principal+juros, saldo=prestação-pagamento, atraso, dias e status; 140 cronogramas conferidos quanto a numeração e soma de amortizações.

Agregações por agência, modalidade e sistema reconciliadas com snapshot e contratos; faixas de aging, prioridades e ranks conferidos; concessões por mês/agência e recebíveis por período reconciliados; recebimentos mensais reconciliados por total de agência (sem eventos individuais não é possível refazer a distribuição por mês). Valores monetários somados comparados exatamente; razões e médias comparadas com tolerância absoluta de 1e-15, médias monetárias 1e-10, devido à precisão da divisão SQL.

| Total BRL | Valor |
|---|---:|
| Principal | 4360955.00 |
| Prestações | 5063467.62 |
| Recebido | 3730492.55 |
| Em aberto | 1332975.07 |
| Original vencido | 4386128.88 |
| Vencido em aberto | 655636.33 |

Correspondência com results/12_reproducibility.md. A igualdade SHA-256 é específica aos dois conjuntos exportados; não implica que IDs físicos sejam iguais em bancos reconstruídos. Não se trata de nova auditoria SAC/Price ou prova para todos os recortes temporais. Importação CSV no Power BI e conexão direta ao PostgreSQL ainda pendentes. Nenhuma mudança de implementação; arquivos locais não publicados.
