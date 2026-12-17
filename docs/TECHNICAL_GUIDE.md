# Guia técnico — Cooperative Credit Intelligence

Este guia explica o funcionamento e os compromissos da versão definitiva. Leia o [README](../README.md) para executar e [DECISIONS](DECISIONS.md) para a evolução histórica. A carteira é fictícia; não representa dados, sistemas ou políticas reais de uma instituição financeira.

## 1. Problema e modelo relacional

O objetivo é responder quanto foi concedido, recebido e permanece pendente, onde se concentram atrasos e como os indicadores variam entre grupos. O esquema em sql/01_schema.sql separa cadastro, contrato, obrigação e evento de pagamento.

| Relação | Chaves candidatas assumidas | Significado |
|---|---|---|
| branches | branch_id; branch_code | Agência |
| members | member_id | Associado e agência atual |
| credit_products | product_id; name | Modalidade |
| loans | loan_id | Condições pactuadas e agência de origem |
| installments | installment_id; (loan_id, installment_number) | Obrigação contratual |
| payments | payment_id | Evento de pagamento de um titular |
| payment_allocations | (payment_id, installment_id) | Valor destinado a uma obrigação |

Uma relação está em BCNF quando todo determinante de dependência funcional não trivial é superchave. Sob as dependências assumidas, as sete relações são compatíveis com BCNF. Não se presume que cidade determine estado ou que modalidade determine taxa. A associação N:N permite pagamentos distribuídos e parciais sem perder o evento original. A soma das alocações deve igualar o pagamento; a soma recebida por parcela não pode exceder sua prestação. A agência atual e a origem são fatos distintos. Saldos não são persistidos: são derivados em SQL, evitando manutenção de valores redundantes.

## 2. Matemática financeira

Para principal P, taxa efetiva mensal i, prazo n e saldo B anterior à parcela, os juros J = iB são arredondados ao centavo. No SAC, amortização de referência A = P/n; prestação C = A + J. No Price, C = Pi/(1 - (1+i)^(-n)) para i > 0 e C = P/n para taxa zero; amortização A = C - J. O saldo evolui por B_novo = B - A. A última amortização recebe o resíduo para que a soma seja exatamente P e o saldo final zero.

Exemplo SAC: P = R$ 12.000, i = 2%, n = 6; amortização de R$ 2.000 e prestações de R$ 2.240, 2.200, 2.160, 2.120, 2.080 e 2.040. O Price procura manter a prestação fixa, salvo ajuste final. A implementação usa Decimal com precisão intermediária 28 e ROUND_HALF_UP, rejeitando cronogramas inviáveis em centavos e prazos acima de 1.200 meses. O banco usa NUMERIC(15,2) e NUMERIC(9,8); taxa é fração, não percentual.

A igualdade do valor presente ao principal decorre da recorrência do saldo. Com arredondamento de juros, o erro é limitado pela soma de meio centavo por período descontado, mais uma pequena margem numérica usada nos testes (não um limite formal de aritmética finita para todo o domínio). Ver src/amortization.py e tests/test_amortization.py. Não há recalcular juros por atraso, antecipação, renegociação, CET ou apropriação de pagamentos entre principal e juros.

## 3. Geração sintética

A semente inicializa um único Random. Cada associado recebe 1 ou 2 contratos (sorteio em (1,1,2)); agência segue índice global módulo 4. PF/PJ, quatro modalidades e SAC/Price são sorteados. Principal inteiro de R$ 3.000 a R$ 60.000, taxa de 1%, 1,5%, 2%, 2,5% ou 3% ao mês e prazo de 6, 12, 18 ou 24 meses. Contratação parte de 01/01/2024 com deslocamento uniforme de 0 a 949 dias. Vencimentos seguem mês contratual, ajustando dias inexistentes ao último dia do mês.

Para parcelas vencíveis até 01/12/2026, um sorteio uniforme define: abaixo de 0,12, sem pagamento; de 0,12 a 0,25, pagamento de 40% no vencimento e restante 45 dias depois; de 0,25 a 0,35, pagamento cinco dias antes; de 0,35 a 0,75, no vencimento; a partir de 0,75, atraso sorteado de 1 a 99 dias. Eventos posteriores ao corte são descartados. Esses intervalos descrevem o gerador, não frequências finais observadas; agrupamento por associado e data pode produzir múltiplas alocações. Todos os contratos sintéticos usam a agência atual como origem, embora o modelo e testes permitam a distinção.

Não existe calibração empírica, comportamento causal por agência/modalidade nem previsão de risco. O corte pode censurar pagamentos tardios. Os geradores históricos permanecem referências congeladas para comparação; preservar a ordem do RNG e a equivalência antes de qualquer evolução.

## 4. Integridade e concorrência

PK, FK, UNIQUE, NOT NULL e CHECK protegem domínios e relacionamentos. Triggers operacionais em sql/02_integrity.sql verificam invariantes entre registros. Restrições adiadas permitem inserir um contrato seguido de parcelas ou um pagamento seguido de alocações; o estado final da transação precisa ser válido. Bloqueios FOR UPDATE sobre pagamentos, parcelas e contratos serializam escritas conflitantes sob READ COMMITTED. Deadlocks ainda são possíveis; PostgreSQL pode abortar uma transação. O teste concorrente demonstra uma disputa por uma parcela, não todos os interleavings.

Na carga inicial, bloquear exclusivamente as sete tabelas, exigir base vazia e triggers esperados, suspender somente os dois triggers financeiros nomeados, usar COPY mantendo restrições nativas, forçar restrições, executar ANALYZE e validação global, restaurar triggers e confirmar. Erros revertem registros e alterações transacionais, mas sequências podem avançar. Não usar em banco operacional concorrente. Os dois validadores em massa e triggers expressam os mesmos invariantes documentados sob o esquema original. A fusão de vencimento e cronograma é válida porque existe data anterior à contratação se e somente se a menor data for anterior; cronograma vazio já é rejeitado pela contagem.

A matemática do cronograma é implementada em Python, não recalculada no banco. Escritas diretas podem preservar os invariantes estruturais e ainda violar juros SAC/Price. Em produção, privilégios, imutabilidade, auditoria temporal e outros controles seriam necessários. Não confundir atomicidade com prova universal de correção.

## 5. Evolução dos algoritmos e complexidade

| Estratégia | Operação | Memória Python |
|---|---|---|
| Original | INSERT por registro, validações repetidas por trigger | Proporcional ao volume |
| Bulk | COPY e validação global, carteira materializada | Proporcional ao volume |
| Stream (definitiva) | COPY por lote, validação global em uma transação | Proporcional ao lote |

Cada associado é gerado integralmente em um lote; IDs lógicos locais são transformados em IDs reservados nas sequências. Nenhum pressuposto de sequência iniciando em 1. O carregador não acumula mapas globais. A auditoria utiliza cursores nomeados ordenados e fetchmany, regenera o lote, confere campos e referências e rejeita sobras ou faltas. A auditoria usa parte do mesmo código do carregador; a comparação com o gerador anterior e os indicadores independentes em Python complementam essa verificação.

Se M é o número de associados, N o total de registros e b o lote, os limites de contratos/parcelas/eventos implicam N = Theta(M). Geração, preparação e comparação têm trabalho Theta(N) sob operações usuais de lista/dicionário e largura limitada; espaço auxiliar Theta(min(b,M)). A reserva ordena IDs de cada lote, limite superior O(N log(b+1)). Ordenação de eventos por associado tem limite constante no modelo. O armazenamento e o trabalho de materialização têm limites inferiores proporcionais a N.

Índices B-tree têm altura logarítmica no modelo usual. Nested Loop com busca indexada por chave única pode custar O(N log N), não necessariamente O(N²). Merge Join com entradas ordenadas e saída linear pode custar O(N). Os planos observados sustentam um limite modelado O(N log N) para essas operações com lote fixo, não uma prova global sobre PostgreSQL. ANALYZE, IO, WAL, cache, locks, memória nativa e do servidor não foram integralmente modelados.

Com lote 1.000, 537.731 e 5.403.182 registros foram auditados nos perfis de 10 mil e 100 mil associados. Picos Python rastreados de geração 11,46/11,73 MiB e auditoria 27,82/28,53 MiB; tempo agregado 25,389/373,833 s. Crescimento 10,05x em registros, 14,72x em tempo. Uma observação por escala, sem prova de tempo linear. Tracemalloc mede alocações Python, não RSS nem memória PostgreSQL. Ver results/17_final_scalability.md.

## 6. Indicadores e granularidade

installment_snapshot é a fonte comum de saldos: prestação = amortização + juros; saldo = prestação - alocações até a referência (inclusive); atraso somente se vencimento anterior à referência e saldo positivo. Contratos posteriores são excluídos. As funções por agência, modalidade e sistema agregam o snapshot; as médias de prazo/taxa são por contrato, não parcela. Concessão mensal usa contratos; recebimentos mensais seguem data efetiva e valor da alocação por agência de origem. Projeção contratual separa vencidos, hoje e futuros, sem estimar recuperação.

Proporção vencida em aberto = soma dos saldos vencidos / soma das prestações originalmente vencidas. Denominador zero resulta em NULL. Não é taxa regulatória de inadimplência, nem proporção de contratos. Valores monetários aditivos em grupos disjuntos e mesma referência; médias e razões devem ser recalculadas com denominadores corretos; contagens distintas não são automaticamente aditivas. O saldo inclui juros contratuais, não equivale ao principal remanescente. Rankings por montante e antiguidade são independentes e preservam empates. Não inferir causalidade ou rentabilidade.

## 7. Testes, reprodução e engenharia

Os testes matemáticos verificam exemplos, recorrência, arredondamento e valor presente; as fixtures SQL verificam limites temporais, granularidade e reconciliação; a integração testa rollback de lote inválido, interrupção, base não vazia e restauração de triggers. Os testes de equivalência preservam referências históricas. A auditoria de grande escala confere linhas, não reexecuta todos os indicadores. O perfil isolado usa uma transação global, registra planos reproduzidos depois do commit, não os planos internos exatos do DO durante carga. Os 13 CSVs foram reconciliados, mas apenas branch_indicators foi testado no Power BI por CSV e conexão direta no modo Importar.

O projeto evita dependências desnecessárias (apenas Psycopg além da biblioteca padrão). A duplicação experimental é intencional para comparar versões; não se recomenda refatoração ampla após regressões aprovadas. Para futuras mudanças, atualizar invariantes em ambos os caminhos, validar equivalência e registrar hipóteses e evidências. A documentação distingue resultados, modelos teóricos e possibilidades futuras.

## 8. Perguntas de entrevista

**Por que usar SQL em vez de calcular tudo no Python?** Os dados relacionais já estão no banco; consultas em conjuntos centralizam regras e reduzem transferência desnecessária. Python fica responsável pela geração e orquestração.

**Por que COPY com triggers suspensos não sacrifica os invariantes?** O escopo é uma carga exclusiva em base vazia, com restrições nativas ativas e validação em conjuntos antes do commit. Falhas revertem dados e estado dos triggers; a garantia não inclui matemática arbitrária de escritas externas.

**Por que processamento em lotes?** Limita estruturas auxiliares Python mantendo uma transação e o mesmo fluxo pseudoaleatório; não implica memória constante do banco.

**Por que não afirmar escalabilidade linear?** Dois pontos medidos não identificam complexidade temporal; planos, cache e operações do SGBD influenciam o tempo. O limite espacial vem da estrutura do algoritmo.

**Por que não somar proporções de atraso?** A razão consolidada deve usar somas dos numeradores e denominadores, não a média simples de grupos de tamanhos distintos.

**O que mudaria em produção?** Controle de acesso, versionamento temporal, políticas financeiras reais, monitoramento, cenários de concorrência e recuperação, requisitos de segurança e desempenho específicos. Essas necessidades não justificam implementá-las indiscriminadamente no portfólio.
