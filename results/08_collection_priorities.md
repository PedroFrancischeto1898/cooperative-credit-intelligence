# Q-04 — Priorização de cobrança por associado

Implementação: `sql/06_collection_priorities.sql` (635b8e2).
Testes: `tests/06_collection_priorities.sql` (0a540fa).
Autor confirmou 5/5 testes locais aprovados e versionamento das consultas; log completo não fornecido.

## Referência 01/12/2026
Exportação XML: 91 associados com atraso, 118 contratos com atraso, 259 parcelas em atraso e R$ 655.636,33 vencidos em aberto. Valores e contagens reconciliam com Q-02 e Q-03.

- Maior valor: associado 90, R$ 33.550,77.
- Maior antiguidade: associado 82, 1.024 dias.
- Maior contagem de parcelas: associado 71, 11.
- Maior contagem de contratos: 27 associados empatados com 2.
- Maior proporção vencida em aberto: associado 64, 38,67%.

## Decisão de negócio
Critérios independentes, todos os associados com saldo vencido positivo disponíveis à seleção; nenhum peso arbitrário ou corte top-N. RANK preserva empates; o identificador serve apenas à ordenação estável na consulta. Denominador inclui todo o valor original vencido do associado, inclusive parcelas quitadas. Agência atual identifica contexto operacional de contato, não origem histórica do crédito. Não inferir retorno econômico, lucro ou probabilidade de recuperação sem dados de custos, recuperação, prazos e demais condições. Futuro modelo de otimização econômica depende dessas evidências.
