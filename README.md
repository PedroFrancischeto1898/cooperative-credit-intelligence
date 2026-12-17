# Cooperative Credit Intelligence

Projeto de portfólio em Ciência da Computação: inteligência de dados aplicada à carteira de crédito de uma cooperativa fictícia, com PostgreSQL e Python. Dados exclusivamente sintéticos; não representa sistemas internos, políticas ou resultados reais do Sicredi.

## Resultados em destaque

- 100.000 associados e 5.403.182 registros gerados, carregados e auditados em um experimento local.
- Integridade transacional com testes de rollback e concorrência; matemática SAC/Price com precisão decimal.
- Nove funções analíticas em oito scripts SQL, 13 CSVs reconciliados e teste de integração com Power BI.
- Comparação de estratégias de carga e análise de complexidade e memória, com hipóteses e limitações explícitas.

Para conhecer os principais resultados sem executar o banco, consulte [reprodutibilidade](results/12_reproducibility.md), [escalabilidade](results/17_final_scalability.md) e [interoperabilidade](results/19_power_bi_integration.md).

## Problema de negócio

Produzir indicadores confiáveis de concessão, recebimentos, saldo em aberto, atraso, comparação entre agências, modalidades e sistemas de amortização, e priorização de cobrança por valor ou antiguidade. O sistema não estima risco, recuperação ou lucro.

### Exemplo de resultado de negócio

Na carteira de referência (seed 42, 100 associados, 140 contratos, 01/12/2026):

| Indicador | Valor |
|---|---:|
| Principal contratado | R$ 4.360.955,00 |
| Prestações contratadas | R$ 5.063.467,62 |
| Recebido | R$ 3.730.492,55 |
| Saldo em aberto | R$ 1.332.975,07 |
| Vencido em aberto | R$ 655.636,33 |
| Proporção vencida em aberto | 14,95% |

A agência B04 possui o maior saldo vencido em aberto (R$ 199.141,25) e a maior proporção vencida (15,95%) nessa realização sintética. Isso permite selecionar uma prioridade de investigação, não inferir eficiência, risco real ou causas. Consulte [indicadores por agência](results/06_branch_indicators.md).

## Arquitetura

```mermaid
flowchart LR
    A["Python: SAC / Price"] --> B["Geração determinística em lotes"]
    B --> C["COPY em transação exclusiva"]
    C --> D["PostgreSQL: sete tabelas e validação em conjuntos"]
    D --> E["Funções SQL de BI"]
    D --> F["Auditoria em fluxo"]
```

- **Modelo relacional:** branches, members, credit_products, loans, installments, payments e payment_allocations. PK/FK/UNIQUE/CHECK; BCNF sob as dependências documentadas. Separação entre obrigações e eventos de pagamento, com alocações N:N.
- **Matemática financeira:** `src/amortization.py`, SAC e Price com Decimal, política explícita de arredondamento e testes.
- **Carga recomendada:** `src/load_portfolio.py` chama `src/stream_load.py` com o validador combinado testado; `src/generate_data.py` preserva referências históricas (INSERT e bulk integral) para comparação, não é a entrada recomendada para grandes volumes.
- **Integridade:** `sql/01_schema.sql`, `sql/02_integrity.sql`, `sql/validate_bulk_combined.sql`. Triggers operacionais com bloqueios e validações adiadas; na carga inicial exclusiva em banco vazio, COPY e validação global dos mesmos invariantes antes do commit. Restrições nativas mantidas, triggers restaurados e rollback integral em caso de falha (sequências podem avançar).
- **BI:** `sql/03_installment_snapshot.sql` até `sql/10_contractual_receivables.sql`. Granularidade e data de referência explícitas; funções SQL reutilizáveis.
- **Validação:** `tests/`, `src/verify_stream_load.py`, `src/profile_stream.py` e [registros experimentais](results/).

### Modelo entidade-relacionamento (cardinalidades)

```mermaid
erDiagram
    BRANCHES ||--o{ MEMBERS : current_branch
    BRANCHES ||--o{ LOANS : originating_branch
    MEMBERS ||--o{ LOANS : borrows
    CREDIT_PRODUCTS ||--o{ LOANS : classifies
    LOANS ||--|{ INSTALLMENTS : schedules
    MEMBERS ||--o{ PAYMENTS : makes
    PAYMENTS ||--|{ PAYMENT_ALLOCATIONS : distributes
    INSTALLMENTS ||--o{ PAYMENT_ALLOCATIONS : receives
```

As cardinalidades representam os estados válidos após a transação, não os estados intermediários permitidos pelas restrições adiadas. Esquema físico em [sql/01_schema.sql](sql/01_schema.sql); regras de integridade em [sql/02_integrity.sql](sql/02_integrity.sql).

## Execução

Execute os comandos Python a partir da raiz do repositório. Para os scripts SQL, use pgAdmin (Query Tool) ou psql; a criação do banco deve ser executada separadamente, fora de uma transação.

Ambiente testado: Windows, Python 3.11.5, PostgreSQL 19.0 (versão reportada pelo servidor local), Psycopg e pgAdmin 4.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

1. Crie o banco `cooperative_credit` com `sql/create_BD.sql` em conexão de manutenção.
2. Conecte-se ao banco criado e execute uma única vez os scripts numerados de `01_schema.sql` a `10_contractual_receivables.sql`, na ordem.
3. Para reproduzir os índices do experimento de escala, execute também `sql/create_profile_indexes.sql` uma vez, antes da carga. São cinco índices B-tree adicionais; não se afirma ganho individual em todas as consultas. A rotina de perfil cria os mesmos índices automaticamente em seu banco isolado.
4. Na raiz do repositório, carregue a carteira sintética (banco vazio, usuário proprietário das tabelas ou administrador; senha solicitada interativamente):

```powershell
python -m src.load_portfolio --seed 42 --members 100 --batch-size 1000
```

O carregador recusa um banco não vazio. As interfaces de carga, auditoria e exportação aceitam `--database NOME` para selecionar uma base isolada com o mesmo esquema; o padrão continua sendo `cooperative_credit`. Para verificar a carteira de referência depois da carga, execute `python -m src.audit_data` (parâmetros de referência: 100 associados, semente 42; veja [evidência](results/12_reproducibility.md)).

A interface suporta até 100.000 associados e lotes de até 10.000; a configuração de escala validada foi lote de 1.000. Não reexecute os scripts de criação em banco já instalado nem a carga em banco não vazio.

### Exemplos analíticos

```sql
SELECT * FROM public.branch_indicators(DATE '2026-12-01');
SELECT * FROM public.collection_priorities(DATE '2026-12-01');
SELECT * FROM public.installment_snapshot(DATE '2026-12-01');
```

O saldo em aberto inclui juros contratuais, não equivale ao saldo de principal. A proporção vencida em aberto é gerencial, não regulatória. A projeção contratual não é previsão de recebimento.

## Escalabilidade e evidências

A carga original por registro repetia validações e mantinha a carteira em memória. A solução em fluxo elimina materialização integral no Python, reduz trocas cliente-servidor por COPY e verifica invariantes em conjuntos, sem relaxar as regras financeiras no cenário definido.

| Indicador | 10.000 associados | 100.000 associados |
|---|---:|---:|
| Registros auditados | 537.731 | 5.403.182 |
| Pico Python: geração | 11,46 MiB | 11,73 MiB |
| Pico Python: auditoria | 27,82 MiB | 28,53 MiB |
| Geração + carga + auditoria | 25,389 s | 373,833 s |
| Auditoria integral | Aprovada | Aprovada |

Lote fixo 1.000, semente 42, validador combined, mesmas configurações registradas. A escala cresce 10,05x e os picos rastreados menos de 3%. O tempo cresce 14,72x (throughput cai 31,76%); não há prova de tempo linear. Cada escala é uma observação local, sem garantia de desempenho em outro ambiente.

Sob o modelo sintético de cardinalidades limitadas, geração/preparação/auditoria Python têm trabalho linear no número de registros N, espaço auxiliar proporcional ao lote b; reserva/ordenação de IDs tem limite O(N log(b+1)). A materialização exige ao menos trabalho Omega(N). Para o modelo de índices B-tree e planos SQL observados, operações indexadas podem custar O(N log N); não há demonstração de complexidade global do SGBD. Memória rastreada não representa RSS, memória do servidor ou WAL. [Análise formal e resultados completos](results/17_final_scalability.md).

## Testes e reprodução

```powershell
python -m unittest discover -s tests -v
python -m src.verify_stream_load --run 1
python tests/02_concurrency.py --database cooperative_credit_stream_test_1
```

Use um identificador de execução ainda não existente; o teste cria um banco novo e requer permissão CREATEDB ou equivalente. O teste concorrente exige indicação explícita de um banco de teste, não a carteira principal. 14 testes unitários, 9 regressões SQL e 3 verificações concorrentes aprovadas na regressão D-013, além de rollback, auditorias e reconciliação independente de indicadores. A versão definitiva das interfaces de carga, auditoria e exportação foi validada em 17/12/2026 em banco isolado recém-inicializado: 5.920 registros conferidos, indicadores independentes reconciliados, 13 CSVs (2.935 linhas de dados) e 14 testes unitários aprovados. Consulte a [evidência final](results/21_final_reproduction.md) e o [roteiro de reprodução](docs/RELEASE_CHECK.md).

Para reproduzir o benchmark (banco isolado novo; confirme recursos disponíveis):

```powershell
python -m src.profile_stream --members 100000 --batch-size 1000 --run 1 --validator combined
```

O comando inclui passes de diagnóstico além do tempo do pipeline informado. Não execute novamente em banco de perfil existente; escolha outro run.

## Exportação e integração BI

```powershell
python -m src.export_bi
```

A exportação usa o banco existente, transação somente leitura com snapshot comum, CSV UTF-8 e valores decimais com ponto. Não sobrescreve o diretório de destino. No Power Query, desative a detecção automática de tipos e converta os valores monetários para número decimal fixo e proporções para número decimal, usando a localidade Inglês (Estados Unidos) para interpretar o ponto decimal. A apresentação pode permanecer em português do Brasil.

- [Contrato de exportação e instruções Power BI](docs/EXPORTS.md)
- [Validação dos 13 CSVs](results/18_csv_export.md)
- [Teste de interoperabilidade](results/19_power_bi_integration.md)

## Estado e limites

Núcleo SQL/Python, avaliação de escala, exportação CSV e teste de interoperabilidade com Power BI concluídos. A exportação de 13 arquivos foi validada por reprodução e reconciliação financeira; a função branch_indicators foi carregada no Power BI por conexão PostgreSQL (modo Importar) e por CSV com tipagem explícita. Não foram testados DirectQuery, atualização agendada nem a importação de todos os arquivos no Power BI. O dashboard é objeto de projeto separado. Sem dados reais, risco preditivo, juros moratórios, renegociação ou histórico de edições retroativas. A matemática SAC/Price é garantida pelo gerador testado, não recalculada pelos triggers; escritas diretas fora do fluxo podem violar a coerência matemática. O projeto não é um sistema bancário de produção. A carga em massa não se aplica a banco operacional concorrente.

[Guia técnico e fundamentos](docs/TECHNICAL_GUIDE.md) · [Decisões e limitações](docs/DECISIONS.md) · [Índice de evidências e reprodução](results/README.md) · [Verificação de publicação](docs/RELEASE_CHECK.md) · [Licença](LICENSE)
