# Geração da carteira sintética

Data da execução local: 16/12/2026.
Script: src/generate_data.py (25fad4c).
Ambiente: Windows 64 bits, PostgreSQL 19.0, Python 3.11.5, Psycopg 3.3.10.

Parâmetros: seed=42, members=100, reference_date=2026-12-01.

## Resultado observado

A captura de tela apresentada pelo autor mostrou SUCCESS e All records committed, com as seguintes quantidades:

| Tabela | Registros |
|---|---:|
| branches | 4 |
| members | 100 |
| credit_products | 4 |
| loans | 140 |
| installments | 2190 |
| payments | 1735 |
| payment_allocations | 1747 |
| Total | 5920 |

O gerador confirmou a carga após a transação. A diferença positiva entre alocações e pagamentos é consistente com pagamentos distribuídos entre parcelas. A contagem exata desses pagamentos será apurada na auditoria.

Os valores são inteiramente sintéticos. As distribuições de taxas, contratos e pagamentos não estimam o comportamento real de associados ou do Sicredi. A reprodução dos valores de negócio depende da semente, dos parâmetros e da versão do código e ambiente; os identificadores físicos podem diferir devido ao avanço das sequências. A validação independente da base persistida e a reprodução experimental ainda estão pendentes.
