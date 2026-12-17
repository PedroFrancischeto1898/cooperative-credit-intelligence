# Cooperative Credit Intelligence

Projeto de portfólio em Ciência da Computação: análise de uma carteira de crédito de uma cooperativa fictícia, usando PostgreSQL, Python, modelagem relacional e matemática financeira. Dados exclusivamente sintéticos; não representa sistemas internos, políticas ou resultados reais do Sicredi.

## Objetivo

Produzir indicadores financeiros consistentes para compreender concessões, recebimentos, saldos e atrasos, comparar agências, modalidades e sistemas de amortização e apoiar a priorização de cobrança. Não estima risco, recuperação ou lucro.

## Arquitetura

- `src/amortization.py`: cronogramas SAC e Price com Decimal, independentes da persistência.
- `src/generate_data.py`: geração parametrizada e carga inicial atômica com COPY; carregador original preservado para VAL-02.
- `sql/validate_bulk.sql`: auditoria financeira em conjuntos, executada dentro da carga inicial.
- `sql/01_schema.sql` e `sql/02_integrity.sql`: sete tabelas normalizadas, restrições e triggers transacionais.
- `sql/03_installment_snapshot.sql`: posição por parcela na data de referência, base para os demais indicadores financeiros.
- `sql/04_*` a `sql/10_*`: funções analíticas de agência, aging, cobrança, evolução mensal, modalidade, sistema e recebimentos.
- `tests/`: testes matemáticos, de integridade, concorrência e consultas.
- [Decisões técnicas e limitações](docs/DECISIONS.md) e [resultados das validações](results/).

## Execução inicial

Ambiente utilizado pelo autor: Windows, Python 3.11.5, PostgreSQL e pgAdmin 4. Instale as dependências em ambiente virtual:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

1. Em uma conexão de manutenção do PostgreSQL, execute `sql/create_BD.sql` para criar o banco `cooperative_credit`, caso ainda não exista.
2. Conecte-se ao banco criado e execute, uma única vez, os scripts principais de `01_schema.sql` a `10_contractual_receivables.sql`, em ordem numérica.
3. Com o banco vazio e os triggers instalados, execute `python -m src.generate_data --seed 42 --members 100` na raiz do repositório. A senha é solicitada interativamente.
4. Consulte, por exemplo:

```sql
SELECT * FROM public.branch_indicators(DATE '2026-12-01');
```

Não execute novamente scripts de criação de objetos já instalados. O gerador recusa sobrescrever uma base não vazia. A carga inicial otimizada requer o proprietário das tabelas (ou administrador); suspende somente os triggers financeiros personalizados sob bloqueio exclusivo, verifica todos os invariantes e os restaura antes do commit. As restrições nativas permanecem ativas. Implementação experimental VAL-02: veja [decisão D-009](docs/DECISIONS.md#d-009--carga-inicial-em-massa-e-validação-em-conjuntos).

## Validação e estado

Os 67 itens de verificação implementados foram aprovados conforme confirmações de execução local do autor (incluem métodos de teste Python e verificações SQL de granularidade diferente). Consulte os registros em `results/`. Isso não equivale a cobertura de código nem prova exaustiva.

Implementação funcional concluída. Auditoria independente de reprodução, análise empírica de índices, exportação CSV, teste de integração Power BI e documentação final ainda pendentes. Os indicadores são descritivos e condicionados às premissas de cronograma fixo e dados sintéticos.

## Licença

Consulte [LICENSE](LICENSE).
