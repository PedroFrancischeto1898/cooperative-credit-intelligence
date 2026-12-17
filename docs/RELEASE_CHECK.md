# Verificação de publicação

A revisão estática de 4dbbeaa identificou ajustes pontuais. O autor executou com sucesso o fluxo abaixo em 17/12/2026, sobre o commit ac9e2bd, em uma base independente. Ver [registro de reprodução](../results/21_final_reproduction.md). A execução foi local pelo autor, não pelo revisor. Este roteiro permanece disponível para novas reproduções.

## 1. Ambiente e base vazia

Em PowerShell, na raiz do repositório, com o ambiente virtual ativo e dependências instaladas, crie um banco novo (exemplo: cooperative_credit_release_test_1). Execute no psql ou no Query Tool conectado a postgres, fora de transação:

```sql
CREATE DATABASE cooperative_credit_release_test_1;
```

Conecte-se a essa nova base e execute, na ordem, sql/01_schema.sql até sql/10_contractual_receivables.sql. Opcionalmente execute sql/create_profile_indexes.sql. Use o proprietário das tabelas. Não reutilize banco existente nem apague dados para executar este roteiro.

## 2. Fluxo definitivo

```powershell
python -m unittest discover -s tests -v
python -m src.load_portfolio --database cooperative_credit_release_test_1 --seed 42 --members 100 --batch-size 1000
python -m src.audit_data --database cooperative_credit_release_test_1 --seed 42 --members 100
python -m src.export_bi --database cooperative_credit_release_test_1 --output exports/release_test_1
```

Resultado esperado e confirmado na execução de 17/12/2026: 14 testes unitários aprovados; 5.920 registros em sete tabelas; auditoria integral e indicadores por agência reconciliados; 13 CSVs e 2.935 linhas no total. Os valores de referência estão em [12](../results/12_reproducibility.md) e [18](../results/18_csv_export.md). Identidades e hashes podem variar entre bases.

## 3. Verificação Git e publicação

```powershell
git status --short
git log -1 --oneline
git ls-files
git status --ignored --short results
```

Confirmar que a branch está sincronizada, sem arquivos indesejados. A triagem heurística anterior está em [20](../results/20_release_review.md); se houver novos relatórios a publicar, revisar antes de adicioná-los. Não publicar credenciais nem dados reais. Não é necessário repetir o perfil de 100 mil associados. Após confirmar o fluxo e a revisão de segurança, o autor pode mudar a visibilidade no GitHub e registrar a publicação. Nenhuma verificação deve ser marcada como aprovada sem evidência.
