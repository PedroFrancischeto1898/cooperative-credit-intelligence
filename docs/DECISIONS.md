# Decisões técnicas e plano de execução

Registro consolidado em 16/12/2026. Todas as decisões D-001 a D-007 foram aprovadas pelo autor durante o planejamento. O estado da implementação e das validações está atualizado no plano abaixo; evidências em results/.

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
- As validações locais confirmadas não constituem cobertura exaustiva, auditoria independente de reprodutibilidade ou medição de desempenho. Mantêm-se as etapas pendentes abaixo.

## Plano e estado
- [x] PLAN-01 — requisitos e regras de negócio.
- [x] PLAN-02 — modelagem e integridade.
- [x] IMP-01.1 — verificação do ambiente (relato e consulta local do autor).
- [x] IMP-01.2 — banco cooperative_credit criado (confirmado pelo autor).
- [x] IMP-01.3 — estruturação inicial do repositório; diretórios de exportação final ainda sujeitos à etapa IMP-02.
- [x] IMP-01.4 — esquema das sete tabelas, restrições, triggers e transações; testes locais aprovados.
- [x] IMP-01.5 — algoritmos SAC/Price e geração sintética implementados e executados localmente; auditoria de reprodutibilidade aprovada para os parâmetros originais (VAL-01.1).
- [x] IMP-02.1 — oito consultas analíticas implementadas e validadas localmente.
- [ ] IMP-02.2 — exportações reproduzíveis e integração com Power BI.
- [x] VAL-01 — testes implementados de integridade, matemática, rollback, concorrência e indicadores (67/67 conforme confirmações locais; evidências em results/).
- [x] VAL-01.1 — auditoria de reprodutibilidade: duas gerações iguais, 5.920 registros correspondentes nas sete tabelas e indicadores por agência reconciliados independentemente em Python; evidência local em results/12_reproducibility.md.
- [ ] VAL-02 — avaliação de desempenho.
- [ ] DOC-01 — documentação de execução, resultados, limitações, revisão de credenciais e publicação.

O repositório deve permanecer privado até revisão e validação final. Não armazenar senhas, tokens ou arquivos .env versionados. O prazo de candidatura é 18/12/2026; o orçamento inicial de 90 minutos é uma referência de escopo, não uma garantia. O TCC tem prioridade e a candidatura não depende da conclusão do projeto.
