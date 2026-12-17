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
- Ajustar última amortização para eliminar resíduos e garantir soma exata do principal; no Price a última prestação pode variar. Testar limites de entrada e situações em que arredondamento poderia produzir cronogramas inválidos. Tolerância de valor presente ainda a fundamentar.
- Política didática, não política interna do Sicredi.

## D-006 — Integridade e transações
- Restrições nativas (PK, FK, UNIQUE, NOT NULL, CHECK) sempre que adequadas; triggers seletivos para invariantes críticos envolvendo múltiplos registros: soma de amortizações, soma de alocações por pagamento e limite de pagamentos por parcela. Verificações adiadas quando necessário para permitir estados intermediários válidos dentro da transação.
- Python responsável pelos algoritmos financeiros e orquestração. Testes matemáticos, estruturais, analíticos e transacionais.
- Contratação com todas as parcelas e pagamento com todas as alocações são unidades atômicas. Falhas devem provocar rollback.
- READ COMMITTED com bloqueios explícitos (SELECT FOR UPDATE), antes das validações, em ordem consistente para reduzir deadlocks. Implementação deve proteger todas as operações relevantes (INSERT/UPDATE/DELETE, inclusive alterações dos registros-pai) e testar concorrência real com duas conexões. Não presumir que triggers adiados isoladamente impedem condições de corrida.
- Detalhes de bloqueio, validação de datas e demais invariantes serão especificados na implementação e testados antes de declarar a integridade garantida.

## D-007 — Eficiência e interoperabilidade
- Começar com índices de PK/UNIQUE. Avaliar índices candidatos: loans(member_id), loans(originating_branch_id, contracted_at), installments(due_date), payments(paid_at), payment_allocations(installment_id).
- Comparar consultas com EXPLAIN (ANALYZE, BUFFERS) sob condições equivalentes, múltiplas execuções quando possível, considerar cache, tamanho da base, armazenamento e custo de escrita. Validar igualdade de resultados. Não prometer melhorias não medidas.
- Centralizar transformações analíticas em SQL e fornecer CSV reproduzível, com granularidade explícita, além de acesso direto via PostgreSQL ao Power BI. Conexão direta somente validada após teste efetivo. O projeto BI deve poder funcionar sem o servidor por meio dos CSVs.

## D-008 — Escopo analítico final

Consolidação das escolhas aprovadas durante a implementação: cinco faixas de atraso (1–30, 31–60, 61–90, 91–180, 181+ dias); rankings independentes por associado, sem pesos ou inferência de recuperação; projeção exclusivamente contratual dos recebimentos, separando vencidos, vencimento na referência e futuros, descontadas as alocações já realizadas; recebimentos históricos pela data efetiva do pagamento. Comparações por modalidade e sistema são descritivas. A simulação controlada SAC/Price fica no projeto BI/Excel. Nenhuma nova funcionalidade SQL está prevista.

Ordem dos scripts principais: 01 esquema, 02 integridade, 03 Q-01 posição por parcela, 04 Q-02 agência, 05 Q-03 aging, 06 Q-04 cobrança, 07 Q-05 concessões mensais, 08 Q-06 modalidades, 09 Q-07 sistemas, 10 Q-08 recebimentos. A criação inicial do banco é etapa 00.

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
- [x] IMP-01.5 — algoritmos SAC/Price e geração sintética implementados e executados localmente; auditoria independente de reprodutibilidade ainda pendente.
- [x] IMP-02.1 — oito consultas analíticas implementadas e validadas localmente.
- [ ] IMP-02.2 — exportações reproduzíveis e integração com Power BI.
- [x] VAL-01 — testes implementados de integridade, matemática, rollback, concorrência e indicadores (67/67 conforme confirmações locais; evidências em results/).
- [ ] VAL-01.1 — auditoria de reprodutibilidade da base sintética e reconciliação independente.
- [ ] VAL-02 — avaliação de desempenho.
- [ ] DOC-01 — documentação de execução, resultados, limitações, revisão de credenciais e publicação.

O repositório deve permanecer privado até revisão e validação final. Não armazenar senhas, tokens ou arquivos .env versionados. O prazo de candidatura é 18/12/2026; o orçamento inicial de 90 minutos é uma referência de escopo, não uma garantia. O TCC tem prioridade e a candidatura não depende da conclusão do projeto.
