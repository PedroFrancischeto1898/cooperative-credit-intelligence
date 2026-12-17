# Decisões técnicas e plano de execução

Registro consolidado em 16/12/2026. Todas as decisões D-001 a D-007 foram aprovadas pelo autor durante o planejamento. Este é um registro histórico de decisões e estados em suas respectivas datas, não uma lista de pendências atual. Para o estado final, consulte a seção D-016, o [guia técnico](TECHNICAL_GUIDE.md) e o [índice de evidências](../results/README.md).

## D-001 — Problema de negócio
Analisar uma carteira de crédito de uma cooperativa fictícia, produzindo indicadores confiáveis para gestão de agências, modalidades e associados. Dados exclusivamente sintéticos, sem dados pessoais reais. Projeto independente inspirado em produtos financeiros publicamente documentados pelo Sicredi; não reproduz seus sistemas internos.

## D-002 — Requisitos e regras de negócio
- Representar agências, associados (PF/PJ), modalidades, contratos, parcelas, pagamentos e suas alocações.
- Contratos registram agência de origem, titular, modalidade, principal, prazo, sistema SAC ou Price, taxa efetiva mensal prefixada e data de contratação.
- Parcelas representam obrigações previstas; pagamentos representam eventos efetivos. Aceitar pagamentos antecipados, parciais e distribuídos entre parcelas.
- Principal, pagamentos e valor das prestações positivos; juros não negativos. Soma das amortizações igual ao principal; cronograma completo com quantidade de parcelas igual ao prazo e saldo previsto final zero.
- Vencimentos e pagamentos não podem anteceder a contratação aplicável. As datas de análise são explícitas; incluir pagamentos até a data de referência, inclusive, e considerar atraso somente após o vencimento. Excluir contratos ainda inexistentes naquela data.
- Consultar saldo das prestações em aberto, saldo vencido em aberto, comparação entre agências, ranking de associados, evolução mensal do crédito concedido e comparação por modalidade/sistema. Incluir faixas de atraso e comparar critérios de priorização (valor e antiguidade), sem inferir probabilidade de recuperação.
- Saldo de parcela = amortização + juros contratuais - alocações de pagamentos até a data de referência. Valor vencido em aberto = saldo de parcelas com vencimento anterior à referência. Proporção vencida em aberto = soma desses saldos / soma do valor original das parcelas vencidas; denominador zero produz NULL. Trata-se de indicador gerencial simplificado, não regulatório.
- SAC e Price obrigatórios, com equivalência financeira em regime composto. Verificar valor presente do cronograma com tolerância de arredondamento justificada.
- Cronograma fixo: atrasos ou antecipações não recalculam juros contratuais; não há juros moratórios, multas, tarifas, CET, taxas pós-fixadas, indexadores, estornos, renegociação ou concessão/predição de risco. Não inferir saldo efetivo do principal em pagamentos parciais sem uma regra de apropriação principal/juros.
- Requisitos não funcionais: integridade, correção, reprodução por parâmetros e semente, manutenibilidade, rastreabilidade, interoperabilidade, privacidade e avaliação empírica de desempenho.

## D-003 — SGBD
PostgreSQL local como solução principal (substitui as propostas anteriores de MySQL e SQLite). Ambiente do autor: Windows 64 bits, PostgreSQL 19.0 conforme SELECT version(), pgAdmin 4 e banco cooperative_credit criado. SQLite permanece contingência de planejamento, sem compromisso de implementar um segundo dialeto. Integração Python via Psycopg.

## D-004 — Modelagem relacional
1. Sete entidades: branches, members, credit_products, loans, installments, payments, payment_allocations. Uma agência atual por associado; um titular, modalidade e agência de origem por contrato; uma ou mais parcelas por contrato. A agência de origem é preservada para análises históricas.
2. SAC/PRICE como atributo de domínio controlado por CHECK, sem tabela de catálogo separada.
3. Pagamentos e parcelas relacionados N:N via payment_allocations; preservar a operação financeira original e exigir que a soma de alocações seja igual ao pagamento. Nenhuma parcela pode receber mais que seu valor contratual.
4. Persistir condições contratuais, amortização, juros e eventos de pagamento. Calcular prestação, saldos, status e indicadores dinamicamente.
5. BCNF como objetivo do modelo operacional, a confirmar pelas chaves candidatas e dependências funcionais efetivas das sete relações. Desnormalização analítica somente se justificada. Código em inglês, documentação em português.

## D-005 — Representação numérica
- Valores monetários: NUMERIC(15,2); taxa efetiva mensal como fração NUMERIC(9,8) (2% = 0.02000000).
- Cálculos Python com Decimal, 28 algarismos significativos intermediários e ROUND_HALF_UP para valores monetários.
- Ajustar última amortização para eliminar resíduos e garantir soma exata do principal; no Price a última prestação pode variar. Testar limites de entrada e situações em que arredondamento poderia produzir cronogramas inválidos. A tolerância de valor presente implementada soma os limites de meio centavo de erro dos juros de cada período, descontados pela taxa contratual, mais uma pequena margem relativa de 10^-23 do principal para a aritmética Decimal. A recorrência do saldo com amortização total do principal permite obter esse limite por telescopagem. Ver src/amortization.py e results/03_amortization.md.
- Política didática, não política interna do Sicredi.

## D-006 — Integridade e transações
- Restrições nativas (PK, FK, UNIQUE, NOT NULL, CHECK) sempre que adequadas; triggers seletivos para invariantes críticos envolvendo múltiplos registros: soma de amortizações, soma de alocações por pagamento e limite de pagamentos por parcela. Verificações adiadas quando necessário para permitir estados intermediários válidos dentro da transação.
- Python responsável pelos algoritmos financeiros e orquestração. Testes matemáticos, estruturais, analíticos e transacionais.
- Contratação com todas as parcelas e pagamento com todas as alocações são unidades atômicas. Falhas devem provocar rollback.
- READ COMMITTED com bloqueios explícitos (SELECT FOR UPDATE), antes das validações, em ordem consistente para reduzir deadlocks. Implementação deve proteger todas as operações relevantes (INSERT/UPDATE/DELETE, inclusive alterações dos registros-pai) e testar concorrência real com duas conexões. Não presumir que triggers adiados isoladamente impedem condições de corrida.
- Os detalhes implementados estão em sql/02_integrity.sql; a evidência local inclui um cenário concorrente de duas alocações que, somadas, excederiam a prestação. Esse cenário não prova ausência de todas as condições de corrida ou deadlocks.

### Justificativa da fronteira Python–PostgreSQL

As restrições declarativas são a primeira opção; os triggers são usados para invariantes entre registros que PK/FK/UNIQUE/CHECK não expressam isoladamente. As validações adiadas permitem inserir um contrato com suas parcelas, ou um pagamento com suas alocações, em uma transação atômica. Bloqueios explícitos protegem as verificações agregadas contra escritas concorrentes nos cenários previstos. As verificações adicionais têm custo de escrita; o desempenho ainda deve ser medido.

Para a validade matemática do cronograma, a escolha é manter uma única implementação em Python, pura e testável, com política de arredondamento centralizada. Duplicar SAC/Price em PL/pgSQL exigiria manter duas implementações consistentes e aumentaria o custo de evolução e potencialmente o custo de escrita. Isso não implica que a validação redundante seja sempre inadequada: em um sistema transacional com múltiplos escritores independentes, a proteção da fronteira de confiança pode justificar controles adicionais.

O compromisso aceito é que a integridade matemática depende do fluxo de geração validado. Uma escrita direta pode inserir juros não negativos incompatíveis com a taxa pactuada ou alterar taxa e sistema sem regenerar as parcelas, mantendo os invariantes estruturais. O projeto não implementa controle de acesso que imponha esse fluxo nem imutabilidade dos contratos. Por exemplo, para SAC de R$ 3.000, três meses e taxa mensal de 2%, amortizações de R$ 1.000 e juros de R$ 60, R$ 40 e R$ 20 são coerentes; juros de R$ 90, R$ 80 e R$ 70 também poderiam passar nos triggers, apesar de incompatíveis com a matemática contratual.

Alternativas para outro escopo: limitar permissões e centralizar escritas em um fluxo validado; impedir alterações indevidas de contratos; ou transferir os cálculos para uma implementação única no banco e testá-la. A escolha dependeria dos requisitos de operação, segurança e auditoria. Não foram implementados esses controles porque o projeto é uma carteira sintética para BI, não um sistema bancário de produção. Não se deve interpretar o uso de DRY ou KISS como garantia de integridade universal.

## D-007 — Eficiência e interoperabilidade
- Começar com índices de PK/UNIQUE. Avaliar índices candidatos: loans(member_id), loans(originating_branch_id, contracted_at), installments(due_date), payments(paid_at), payment_allocations(installment_id).
- Comparar consultas com EXPLAIN (ANALYZE, BUFFERS) sob condições equivalentes, múltiplas execuções quando possível, considerar cache, tamanho da base, armazenamento e custo de escrita. Validar igualdade de resultados. Não prometer melhorias não medidas.
- Centralizar transformações analíticas em SQL e fornecer CSV reproduzível, com granularidade explícita, além de acesso direto via PostgreSQL ao Power BI. Conexão direta somente validada após teste efetivo. O projeto BI deve poder funcionar sem o servidor por meio dos CSVs.

## D-008 — Escopo analítico final

Consolidação das escolhas aprovadas durante a implementação: cinco faixas de atraso (1–30, 31–60, 61–90, 91–180, 181+ dias); rankings independentes por associado, sem pesos ou inferência de recuperação; projeção exclusivamente contratual dos recebimentos, separando vencidos, vencimento na referência e futuros, descontadas as alocações já realizadas; recebimentos históricos pela data efetiva do pagamento. Comparações por modalidade e sistema são descritivas. A simulação controlada SAC/Price fica no projeto BI/Excel. Nenhuma nova funcionalidade SQL está prevista.

Ordem dos scripts principais: 01 esquema, 02 integridade, 03 Q-01 posição por parcela, 04 Q-02 agência, 05 Q-03 aging, 06 Q-04 cobrança, 07 Q-05 concessões mensais, 08 Q-06 modalidades, 09 Q-07 sistemas, 10 Q-08 recebimentos. A criação inicial do banco é etapa 00.

### Justificativas analíticas

- O snapshot por parcela centraliza as regras de saldo e vencimento. Agregações por agência e modalidade reutilizam essa base; as médias de prazo e taxa em SAC/Price são calculadas por contrato, evitando ponderação involuntária pelo número de parcelas. A concessão mensal usa diretamente a granularidade do contrato e os recebimentos históricos seguem a granularidade das alocações, respeitando o evento de pagamento.
- A proporção vencida em aberto mede a fração do valor original das prestações já vencidas que continua pendente. Não mede a proporção de contratos inadimplentes, risco de crédito ou inadimplência regulatória. Denominador zero significa indicador indefinido. O saldo em aberto inclui juros contratuais e não equivale ao saldo do principal.
- Em SAC e Price, as comparações observadas não isolam o efeito do sistema, porque principal, taxa e prazo diferem. Uma comparação matemática mantendo essas condições constantes pertence ao projeto BI/Excel; ainda não foi implementada.
- O fluxo futuro contratual é uma descrição das obrigações remanescentes, não uma previsão de entradas efetivas ou de rentabilidade. Os rankings por valor e antiguidade identificam prioridades para investigação; sem custos e probabilidades de recuperação não sustentam uma política ótima de cobrança.

## Limites de implementação e interpretação

- O modelo operacional é compatível com BCNF sob as dependências funcionais assumidas: branch_id e branch_code identificam uma agência; member_id identifica um associado; product_id e name identificam uma modalidade; loan_id identifica um contrato; installment_id e (loan_id, installment_number) identificam uma parcela; payment_id identifica um pagamento; (payment_id, installment_id) identifica uma alocação. Não se pressupõem outras dependências entre atributos não-chave.
- A geração matemática do cronograma é responsabilidade de src/amortization.py. Os triggers verificam invariantes estruturais e financeiros (quantidade e numeração de parcelas, soma do principal, compatibilidade de datas e titularidade, soma das alocações e limite por parcela); não recalculam juros SAC/Price, não verificam mensalidade exata de todos os vencimentos nem impedem alterações contratuais que preservem esses invariantes. A carteira sintética é criada pelo gerador; modificações manuais fora desse fluxo podem produzir cronogramas incompatíveis com as condições contratuais.
- As consultas com data de referência filtram contratos e pagamentos por suas datas registradas, mas utilizam as condições contratuais e os cadastros atualmente armazenados. Não há versionamento temporal, histórico de alterações ou reconstrução de estados anteriores após edições retroativas. A análise pressupõe cronograma fixo e agência de origem preservada. Catálogos podem aparecer em períodos anteriores com valores zero. A agência atual do associado tem finalidade operacional.
- A geração agrupa eventos por associado e data; pagamentos com múltiplas alocações são possíveis, não garantidos para toda semente ou tamanho de carteira. A referência sintética encerra o histórico observado; datas posteriores não representam pagamentos observados adicionais.
- Na camada BI, somar valores monetários aditivos apenas entre grupos disjuntos na mesma referência. Recalcular a proporção vencida em aberto como razão entre somas do numerador e do denominador; não somar nem tirar média simples das proporções. Contagens distintas de associados não são aditivas entre modalidades, sistemas ou meses. Médias por contrato devem usar seus denominadores adequados.
- As validações locais confirmadas não constituem cobertura exaustiva nem garantia de desempenho em outros ambientes. Evidências de reprodução, escala e interoperabilidade estão registradas em results/. Mantêm-se as etapas pendentes abaixo.

## Plano e estado
- [x] PLAN-01 — requisitos e regras de negócio.
- [x] PLAN-02 — modelagem e integridade.
- [x] IMP-01.1 — verificação do ambiente (relato e consulta local do autor).
- [x] IMP-01.2 — banco cooperative_credit criado (confirmado pelo autor).
- [x] IMP-01.3 — estruturação inicial do repositório; diretórios de exportação final ainda sujeitos à etapa IMP-02.
- [x] IMP-01.4 — esquema das sete tabelas, restrições, triggers e transações; testes locais aprovados.
- [x] IMP-01.5 — algoritmos SAC/Price e geração sintética implementados e executados localmente; auditoria de reprodutibilidade aprovada para os parâmetros originais (VAL-01.1).
- [x] IMP-02.1 — nove funções analíticas em oito scripts implementadas e validadas localmente.
- [x] IMP-02.2 — exportação reproduzível dos 13 CSVs e interoperabilidade Power BI validada em modo Importar (PostgreSQL e CSV para branch_indicators); evidências em results/18_csv_export.md e results/19_power_bi_integration.md.
- [x] VAL-01 — testes implementados de integridade, matemática, rollback, concorrência e indicadores (67/67 conforme confirmações locais; evidências em results/).
- [x] VAL-01.1 — auditoria de reprodutibilidade: duas gerações iguais, 5.920 registros correspondentes nas sete tabelas e indicadores por agência reconciliados independentemente em Python; evidência local em results/12_reproducibility.md.
- [x] VAL-02 — avaliação de desempenho e escala, concluída em results/17_final_scalability.md.
- [x] DOC-01 — documentação final revisada, triagem direcionada do histórico Git sem ocorrências e publicação pública confirmada em 17/12/2026 (results/20_release_review.md).

O repositório deve permanecer privado até revisão e validação final. Não armazenar senhas, tokens ou arquivos .env versionados. A publicação depende da revisão de segurança e da verificação final de reprodução.


## D-009 — Carga inicial em massa e validação em conjuntos

Aprovada pelo autor em 17/12/2026 para implementação exclusiva em `perf/val-02`, com merge condicionado à validação dos resultados. Referência experimental anterior: `955a63758a9dda2fdfe3f6e9bcecb6f29c659c81`. VAL-02 permanece pendente até execução e análise dos testes.

**Diagnóstico:** o carregador original executa INSERT/RETURNING por registro e a validação adiada por linha repete agregações sobre o mesmo estado final. Em 10.000 associados foram observados 537.731 registros, 527.723 chamadas de bloqueio financeiro e 885.188 chamadas de verificação. Após ANALYZE, inserção/validação foram 303,90/36,80 s e 439,94/123,66 s em condições não equivalentes; não estabelecem efeito causal.

**Decisão:** usar COPY FROM STDIN nas sete tabelas e validar a carteira completa em conjuntos antes do commit, com SUM, COUNT, MIN/MAX e JOIN. A geração, a modelagem, os invariantes e os triggers operacionais de D-006 não mudam. O algoritmo original permanece em load_original e nos modos baseline/analyze do perfil. O modo bulk é novo. O algoritmo elimina chamadas por linha dos triggers financeiros na inicialização; não promete tempo nem complexidade global linear.

**Fronteira de segurança:** manter a instalação atual, READ COMMITTED, session_replication_role=origin, banco vazio e bloqueios ACCESS EXCLUSIVE. Dentro da mesma transação (ou savepoint quando chamado em uma transação), suspender nominalmente somente financial_lock e financial_validate nas quatro tabelas financeiras, manter financial_no_truncate e triggers internos ativos, executar COPY, SET CONSTRAINTS ALL IMMEDIATE, ANALYZE e sql/validate_bulk.sql. Restaurar e verificar o estado dos triggers antes de sair com sucesso; em caso de falha, reverter dados e DDL. Sem commits intermediários. Requer proprietário das tabelas/administrador; não é uma rotina para cargas concorrentes ou bases existentes. Pressupõe o esquema original íntegro, sem DDL administrativo arbitrário. IDs são reservados nas sequências existentes em lote, sem presumir início em 1; sequências podem avançar após rollback, como no original.

**Manutenção:** a validação global e os triggers operacionais expressam os mesmos invariantes em granularidades diferentes. Mudanças em D-006 exigem revisar ambas e repetir os testes de equivalência. Não se verificam novos invariantes matemáticos de SAC/Price além da fronteira já documentada.

**Fundamentação:** PostgreSQL, [Populating a Database](https://www.postgresql.org/docs/current/populate.html), [COPY](https://www.postgresql.org/docs/current/sql-copy.html), [ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html); Psycopg, [Using COPY TO and COPY FROM](https://www.psycopg.org/psycopg3/docs/basic/copy.html). Processamento em conjuntos evita recomputar o mesmo agregado, e COPY reduz comandos e trocas cliente-servidor.

**Validação antes de merge:**

1. `python -m src.verify_bulk_load --run 1`: base isolada nova, cargas inválidas, rollback, restauração dos triggers, igualdade dos registros/indicadores, teste operacional existente e recusa de sobrescrita. Usar outro run se o banco já existir.
2. `python tests/02_concurrency.py --database cooperative_credit_bulk_test_1`: repetir teste concorrente na base otimizada; reexecutar testes SQL analíticos e matemáticos antes da integração.
3. `python -m src.profile_load --members 100 --mode bulk --run 1`, depois 1000 e 10000. Comparar com modo analyze usando os mesmos parâmetros e condições, sem sobrescrever relatórios. Os novos perfis registram tempo até commit; modo bulk também audita os registros após a medição. Espera-se zero chamadas dos cinco mecanismos financeiros por linha durante a carga bulk. Registrar tempos e comportamento de escala, sem inferir ganhos antes dos testes. Repetir nas escalas relevantes se a variabilidade impedir conclusão.
4. Merge somente após análise dos resultados e aprovação explícita do autor. Branch main e evidências anteriores preservadas.

Estado: implementação experimental; execução PostgreSQL local pendente.


## D-010 — Escalabilidade e diagnóstico direcionado (PERF-01)

Aprovada em 17/12/2026 a análise e instrumentação, sem aprovação antecipada de uma nova arquitetura. Referência bulk funcional: `1d675e3ffcd7ee893661125299b646444f143d00`; resultados em results/13_bulk_load.md.

**Análise:** N associados, L contratos, I parcelas, P pagamentos, A alocações. Com os limites do gerador atual L<=2N, I<=48N e P<=A<=96N, o total R=Theta(N). A geração materializa toda a carteira (Theta(N) espaço); ordenação global de pagamentos tem limite superior genérico O(P log P), sem inferir custo efetivo do Timsort em dados parcialmente ordenados. A ordenação por associado permite preservar a ordem (associado,data), com custo linear sob os limites atuais, e a geração em lotes fixos pode limitar a memória auxiliar do Python a O(b), sem estruturas globais. A reserva de IDs, auditoria fetchall e mapas de identidades também materializam estruturas globais. O custo da validação SQL depende dos planos e recursos do SGBD. A matemática SAC/Price tem trabalho proporcional às parcelas e não é alvo de mudança.

**Decisão experimental:** instrumentar a implementação atual, sem mudar regras, SQL de validação, índices, configurações ou algoritmos de geração/carga/auditoria. Medir geração, reserva de IDs por tabela, COPY por tabela, preparação e força de restrições, tempo até commit e auditoria. COPY inclui adaptação Python, transferência e trabalho do servidor (índices, FK, WAL); os tempos não isolam causalmente cada custo interno. Medir alocações Python com tracemalloc em passagem separada de geração/auditoria, para não contaminar os tempos de referência. Não mede RSS total, memória nativa do driver nem do servidor; auditoria reporta pico total incluindo carteira retida e incremento em relação ao início da auditoria. Não mede pico de memória da etapa COPY nesta passagem. O tempo agregado geração+carga+auditoria exclui setup de banco/índices e diagnósticos. Registrar EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) dos cinco SELECTs de validação em transação somente leitura após a carga; planos reexecutados não são necessariamente idênticos aos planos internos do DO durante a carga. Usar arquivo SQL existente como fonte; falhar se o layout esperado mudar. Nenhum índice/configuração é alterado.

**Protocolo:** `python -m src.profile_load --members 1000 --mode bulk --run 1 --diagnostics`, depois 10000, sequencialmente. Novos bancos e relatórios têm sufixo _diag, preservando todos os anteriores. Manter semente, índices e condições equivalentes; coletar os JSON completos. Comparar o trabalho observado e selecionar uma intervenção fundamentada, sem afirmar escalabilidade linear com uma medição por escala. A arquitetura em fluxo/lotes é candidata para reduzir a complexidade espacial, não uma alteração aprovada nesta decisão. Merge continua condicionado às validações finais e aprovação do autor.

Fundamentação: [PostgreSQL EXPLAIN](https://www.postgresql.org/docs/current/sql-explain.html), [Python tracemalloc](https://docs.python.org/3.11/library/tracemalloc.html).


## D-011 — Processamento em lotes e auditoria em fluxo (PERF-02)

Aprovada em 17/12/2026 a implementação experimental do pipeline por lotes na branch perf/val-02, mantendo o bulk anterior como referência. Diagnóstico em results/14_scalability_diagnostics.md; geração e auditoria rastreadas cresceram aproximadamente 10 vezes para 10 vezes mais associados. A meta é limitar a memória auxiliar Python, não prometer crescimento temporal linear do SGBD.

**Algoritmo:** um único RNG com mesma semente e ordem de chamadas do original; associado completo como unidade; índices lógicos locais por lote, agência definida pelo índice global, pagamentos agrupados e ordenados por data dentro do associado. Catálogos persistidos uma vez. Reservar IDs via sequências para cada lote; COPY na ordem das dependências, sem acumular mapas globais. Contadores e catálogos de tamanho constante. Uma transação global com bloqueio exclusivo, restrições nativas ativas, suspensão nominal dos triggers financeiros, ANALYZE e a mesma validação global de D-009, restaurar triggers antes do commit. Nenhum commit intermediário. O limite de memória O(b) vale para estruturas Python do gerador, carregador e auditoria sob limites atuais de registros por associado; não para PostgreSQL, WAL, armazenamento, buffers nativos ou transação global.

**Auditoria:** cursores nomeados no servidor, ordenados pelas identidades, comparações completas por lote e rejeição de linhas ausentes/extras. Reconstituir relações usando mapas locais. Indicadores por agência acumulados por lote (associados não cruzam fronteiras dos lotes), com comparação independente. O gerador e mapeamento originais permanecem temporariamente separados como oráculo de regressão; a duplicação experimental deve ser reconciliada após aprovação, sem alterar regras financeiras. Nenhuma mudança nas cinco consultas SQL, configuração ou índices nesta fase.

**Protocolo:** testes unitários (sementes e tamanhos de lote distintos, igualdade exata ao gerador original); integração em base isolada (falhas no último lote, CHECK, interrupção, rollback e restauração, IDs com lacunas, auditoria original e streaming, regressões analíticas); concorrência e matemática. Perfil separado com lote fixo de 1000 nas escalas 1000 e 10000, eventualmente 100000 após aprovação e disponibilidade de recursos. Medir tempo geração+carga+auditoria e picos de alocação Python em passagem separada para geração e auditoria; não medir RSS nem memória do servidor. Geração agora ocorre dentro da transação, portanto comparar tempo agregado, não carga isolada. Não modificar os planos SQL antes de avaliar essa alteração. Main preservada e merge condicionado à validação final.


## D-012 — Consolidação de validações de cronograma e vencimento (PERF-03)

Aprovada em 17/12/2026 a experimentação, após resultados de D-011 em results/15_stream_load.md. A memória rastreada de geração/auditoria permaneceu aproximadamente estável com lote fixo e 10x mais associados; os testes funcionais, concorrentes e matemáticos passaram. O custo temporal permanece aberto. Na reprodução dos planos em 10 mil associados, due_date executou 199.152 buscas indexadas e zero acertos de Memoize. Esta decisão não aprova alteração de parâmetros globais ou adoção antecipada do candidato.

**Equivalência:** para datas não nulas e cronograma não vazio, existe parcela com due_date < contracted_at se e somente se MIN(due_date) < contracted_at. O LEFT JOIN sem parcelas produz MIN nulo, mas a verificação de contagem/numeração já rejeita cronogramas vazios (term_months > 0). As restrições nativas garantem datas não nulas e finitas e vínculo válido. Acrescentar MIN(due_date) e agrupar também por contracted_at; remover consulta separada. As três verificações restantes permanecem literalmente iguais. A mensagem do candidato é combinada (cronograma ou vencimento), SQLSTATE 23514 preservado; ordem/identidade da primeira violação pode diferir em casos mistos, sem alterar aceitação/rejeição. Não mudar triggers operacionais.

**Experimento:** candidato isolado em sql/validate_bulk_combined.sql. Os carregadores continuam usando sql/validate_bulk.sql. Comparar os dois validadores completos em base pequena nova, com estados inválidos construídos em transações revertidas, restrições nativas ativas, e testes de fronteira/cronograma vazio/violação mista e demais invariantes. Validar também carteira vazia e igualdade de vencimento com data contratual. Depois, na base já existente cooperative_credit_profile_10000_stream_1000_1, usar snapshot único REPEATABLE READ READ ONLY e mesmos índices/configurações; executar ambos os DO uma vez para aquecimento, quatro pares cronometrados com ordem alternada, reportar amostras/medianas/razões pareadas, e coletar EXPLAIN ANALYZE BUFFERS JSON separadamente. Não criar nova carteira grande nem alterar o banco de perfil. Os tempos referem-se ao validador após commit, não à carga inteira. Repetição em cache quente e numa única máquina não representa todos os cenários. Adoção depende de correção e evidência de ganho; então testar dentro da carga transacional. Não mesclar main sem aprovação.

Comandos: `python -m unittest discover -s tests -p test_combined_validation.py -v`; `python -m src.compare_validation --run 1`. Arquivo de resultados compare_validation_1.json. Nenhum teste PostgreSQL executado pelo assistente.


## D-013 — Integração experimental do validador consolidado

Aprovada em 17/12/2026, com base em D-012 e results/16_combined_validation.md: 14 cenários equivalentes, quatro pares favoráveis, redução descritiva de 46,13% entre medianas do validador isolado. Aprovação para integrar na branch experimental, não para merge.

**Decisão:** load_stream e _load_batches usam por padrão combined; referência continua selecionável por nome fixo. Validação executada depois de COPY, SET CONSTRAINTS ALL IMMEDIATE e ANALYZE, dentro do mesmo savepoint/transação e antes de restaurar triggers. O bulk original, SQL original e triggers operacionais não mudam. Nenhum SQL fornecido externamente; somente variantes fixas. O perfil grava o nome do validador e reproduz os planos da variante realmente usada; nomes de banco/relatório com sufixo da variante, sem sobrescrever perfis anteriores. Nenhuma mudança de geração, índices, configuração, auditoria ou outra consulta.

**Verificação:** testes unitários de equivalência estrutural, dispatch e rejeição de variante desconhecida; integração com falha de principal, vencimento e CHECK no último lote, interrupção, rollback, restauração, auditoria completa e regressões SQL; concorrência no novo banco. Perfil de 10 mil associados, lote 1000, referência e combined sequencialmente nas mesmas condições; comparar validation_seconds e generation_load_audit_seconds, memória e contagens. Estes dois perfis são observações de cargas distintas, não o ensaio pareado do validador isolado; não atribuir causalmente toda diferença ao SQL. Se necessário repetir para caracterizar variabilidade. Sem otimizar borrower/date ou executar 100 mil associados antes de analisar os resultados. Main preservada.


## D-014 — Critério de encerramento e validação em escala

Aprovada em 17/12/2026 a suspensão da PERF-04 (junção borrower/date), priorizando conclusão do portfólio. Não perseguir ganhos marginais sem problema relevante demonstrado. No último perfil combined, 3,7454 s de validação em 25,3890 s totais (~14,75%); pela lei de Amdahl, mesmo eliminar toda a validação não reduziria mais que essa fração, mantendo as demais etapas constantes. A fusão de cronograma/vencimento fica como padrão experimental por equivalência e redução de trabalho, não por ganho global comprovado.

**Plano:** (1) concluir regressões pendentes D-013, sem repetir testes já documentados se houver saída local da execução correspondente; (2) verificar espaço livre no volume de dados/WAL do PostgreSQL e recursos locais antes de criar novo banco; (3) executar perfil combined com 100000 associados, seed 42, lote fixo 1000, run 1, mesmos índices e configurações; estimativa de ~5,4 milhões de linhas, contagem real a medir; (4) comparar ao perfil combined de 10000 (25,3889763 s geração+carga+auditoria, 12015284 bytes pico geração e 29174910 bytes pico auditoria). O script existente suporta esta escala; nenhum código precisa mudar. A execução de diagnóstico inclui geração/auditoria adicional sob tracemalloc e EXPLAIN fora do tempo agregado; não confundir tempo do comando com tempo medido do pipeline.

**Critérios:** integridade, auditoria completa, contagens, ausência de chamadas financeiras monitoradas, rollback/regressões aprovados são obrigatórios. Avaliar razão real de linhas R2/R1, razão de tempos T2/T1, throughput R/T e eficiência relativa (R2/R1)/(T2/T1), além dos picos Python e planos (blocos temporários, leituras e algoritmos). Como critérios de triagem propostos nesta execução, não requisitos universais: aumento de pico rastreado maior que 2x com lote fixo ou razão temporal maior que 1,5 vezes a razão de linhas justificam investigar a causa; não provam falha assintótica nem autorizam otimização automaticamente. Erros de recursos, auditoria ou integridade exigem investigação antes de consolidar. Registrar limitações de uma execução por escala, hardware, memória nativa/servidor e custo do WAL/armazenamento não medidos. Sem extrapolar garantia de linearidade. Se não surgir problema estrutural relevante, encerrar otimização e consolidar implementação, documentação e testes, com aprovação explícita antes de merge em main. PERF-04 fica suspensa, não executada.

**Comandos:** python -m unittest discover -s tests -v; python -m src.verify_stream_load --run 2; python tests/02_concurrency.py --database cooperative_credit_stream_test_2; após aprovação dos testes e disponibilidade de recursos, python -m src.profile_stream --members 100000 --batch-size 1000 --run 1 --validator combined. Se o banco de teste run 2 já existir, usar saída anterior ou novo run disponível, sem apagar dados. Relatório profile_load_100000_stream_1000_1_combined.json.


### Evidência final da D-014
Experimento de 100000 associados concluído: 5403182 registros, 100 lotes, auditoria aprovada e ausência das chamadas financeiras monitoradas. Picos Python +2,39%/+2,55%, razão temporal 14,7242 para razão de volume 10,0481; critérios de triagem satisfeitos. Análise matemática e limitações registradas em results/17_final_scalability.md. Encerrar experimentos de otimização e iniciar consolidação; VAL-02 experimental concluída, revisão final e merge pendentes. Não declarar complexidade global linear ou espaço constante no PostgreSQL.


## D-015 — Consolidação do núcleo SQL/Python (17/12/2026)
Encerrada a otimização conforme D-014, com autorização do autor para concluir e integrar a branch. A entrada recomendada src/load_portfolio.py chama o carregador stream/combined já testado, preservando as rotinas anteriores para reprodução e auditoria independente; nenhum algoritmo financeiro, invariante, consulta analítica ou mecanismo de concorrência alterado. Os cinco índices do perfil ficam em script opcional sql/create_profile_indexes.sql para reproduzir o ambiente experimental; não afirmar benefício individual sem ensaio específico. README atualizado com instalação, execução, resultados, hipóteses e limitações. A regressão D-013 e o perfil de 100000 foram executados pelo autor antes desta consolidação; a nova interface CLI ainda não foi executada localmente. Exportação CSV, integração Power BI, e revisão de publicação pública permanecem fora desta consolidação; repositório continua privado. Preservar histórico da branch, sem force-push ou remoção de dados.


## Registro de encerramento da IMP-02.2 (17/12/2026)

Exportador src/export_bi.py executado pelo autor na carteira de referência: 13 CSVs, duas exportações iguais por SHA-256 e reconciliação registrada em results/18_csv_export.md. Teste local de interoperabilidade confirmado por capturas de tela: branch_indicators via PostgreSQL no modo Importar e via CSV com conversão explícita de tipos e localidade. Ambas as tabelas carregadas no modelo Power BI Desktop. Ver results/19_power_bi_integration.md e docs/EXPORTS.md. Não altera regras de negócio, não valida DirectQuery nem modelo BI final. DOC-01 permanece pendente.


## D-016 — Revisão independente e preparação da publicação

Base da revisão estática: 4dbbeaa0bb519ee4a33a1e45dbed4e0af7585f26. Núcleo financeiro, esquema, triggers, consultas, geração e auditoria em lotes preservados. Os geradores e validadores de referência permanecem congelados como comparadores experimentais; mudanças futuras nas regras exigiriam nova validação cruzada. Não se recomenda nova otimização ou refatoração abrangente nesta versão.

Corrigida a seleção do banco de perfil em compare_validation.py, a descrição da carga em benchmark.py e a seleção explícita do banco no teste concorrente. Interfaces de carga, auditoria de referência e exportação permitem indicar base isolada para reprodução. Relatórios brutos locais têm padrões de exclusão Git específicos; cópias selecionadas e revisadas podem ser preservadas em results/evidence/. A documentação distingue solução atual, evidência histórica, interpretação e limites.

Estado atual após validação de 17/12/2026: implementação, experimentos anteriores, revisão estática e reprodução ponta a ponta das interfaces finais concluídos segundo registros 01–21. A base isolada foi inicializada com os dez scripts; carga, auditoria de referência, exportação e 14 testes unitários passaram. Ver results/21_final_reproduction.md. Não foram repetidos os experimentos de escala. Os relatórios JSON brutos continuam locais; sua publicação seletiva é opcional e condicionada à revisão dos arquivos. DOC-01 concluída em 17/12/2026: publicação confirmada pelo autor e visibilidade public verificada no GitHub. Projeto encerrado no escopo SQL/Python; dashboard permanece projeto independente.
