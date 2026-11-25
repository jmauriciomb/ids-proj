# Intervalos de referência pediátricos — pré-processamento

## Objetivo

Intervalos clínicos a usar no pré-processamento para transformar variáveis (faixas, classes por percentil). Não servem para detetar erros: um valor fora do intervalo normal é um doente real e mantém-se.

**População: 2 a 19 anos.** Por indicação da professora, as crianças com menos de 2 anos ficam fora da análise. Nos dados em bruto são cerca de 3 990 registos (22%), com idade calculada a partir das datas; são excluídos no pré-processamento, depois de reparar a idade. Todos os intervalos abaixo começam, por isso, nos 2 anos.

| Tipo de intervalo | Pergunta | Fora do intervalo | Onde se usa |
| --- | --- | --- | --- |
| Plausível | O valor pode existir? | Erro de registo → missing | Raw data (1.3), `RANGES` |
| Normal / de referência | O valor é saudável para a idade e o sexo? | Doente real → manter e classificar | Pré-processamento (transformação) |

## IDADE — faixas etárias

Usar as faixas da [ICH E11](https://health.uct.ac.za/media/1584), a classificação pediátrica de referência, com a subdivisão habitual das crianças em pré-escolar e escolar, a partir dos 2 anos. Idade em anos, calculada a partir das datas (a IDADE registada usa anos de 352 dias).

| Faixa | Intervalo | Em anos (para o código) |
| --- | --- | --- |
| Pré-escolar | 2–5 anos | [2, 6) |
| Escolar | 6–11 anos | [6, 12) |
| Adolescente | 12–17 anos | [12, 18) |
| Adulto jovem | 18–19 anos | [18, 20) |

A ICH E11 termina a adolescência aos 16–18 anos. A última faixa é nossa, porque a população do estudo vai até aos 19.

## IMC — classes por percentil para a idade e o sexo

Classificar o IMC pelo percentil para a idade e o sexo, nunca com os cortes de adulto (18,5 / 25 / 30). As definições de excesso de peso e obesidade são as da Circular Normativa 05/DSMIA da DGS (2006), que adota as curvas do CDC; a classe "baixo peso" vem do [CDC](https://www.cdc.gov/bmi/child-teen-calculator/bmi-categories.html).

| Classe | Percentil de IMC (idade, sexo) | Fonte |
| --- | --- | --- |
| Baixo peso | < P5 | CDC |
| Peso normal | P5 a < P85 | CDC |
| Excesso de peso | P85 a < P95 | DGS 2006, CDC |
| Obesidade | ≥ P95 | DGS 2006, CDC |

- **Idade:** as curvas de IMC do CDC cobrem dos 2 aos 19 anos, exatamente a população do estudo, por isso todos os registos com IMC e idade válidos têm classe.
- **Como calcular o percentil:** com as tabelas LMS do CDC 2000 (L, M, S por sexo e mês de idade), z = ((IMC/M)^L − 1) / (L·S), e o percentil sai de z.
- **Pré-requisitos:** IMC recalculado a partir de peso e altura válidos, idade a partir das datas, sexo M/F.
- **Fonte escolhida:** DGS/CDC. Como os menores de 2 anos saíram, a vantagem da OMS (cobrir os 0–2 anos) desaparece; a OMS (referência 2007, 5–19 anos) fica como alternativa se se preferir a referência usada no Brasil.

## Pressão arterial — PPA

Recalcular o PPA com o [Fourth Report (NHBPEP, 2004)](https://www.nhlbi.nih.gov/health-topics/fourth-report-on-diagnosis-evaluation-treatment-high-blood-pressure-in-children-and-adolescents), as tabelas que o hospital usou: os nomes das classes coincidem e, nos dados, nunca há PPA calculado fora dos 1–17 anos nem sem altura. A classe é a pior das duas pressões (PAS **ou** PAD), o que explica o sufixo PAS/PAD.

| PPA | Critério (percentil de PAS ou PAD para sexo, idade e altura) |
| --- | --- |
| Normal | < P90 |
| Pré-hipertensão | P90 a < P95, ou ≥ 120/80 mmHg em adolescentes mesmo abaixo do P90 |
| HAS-1 | P95 a P99 + 5 mmHg |
| HAS-2 | > P99 + 5 mmHg |

- **Entradas da tabela:** sexo, idade em anos inteiros (a tabela vai de 1 a 17; no estudo usam-se 2–17) e percentil de altura (P5, P10, P25, P50, P75, P90, P95). O percentil de altura sai das curvas de estatura do CDC para a idade e o sexo.
- **Fora da tabela:** maiores de 17 anos (os menores de 2 já foram excluídos) → *Not applicable*.
- **Sem altura, sexo ou idade válidos** → missing (não há como classificar).
- **Ficheiro:** `blood_pressure_children.pdf` (tabelas de rapazes e raparigas, 4 páginas). Passar para CSV com as colunas sexo, idade, percentil de PA, percentil de altura, PAS, PAD.
- **Ganho esperado nos dados:** 2 158 registos dos 2–17 anos com PA, sexo e idade válidos e PPA em falta; 437 têm também altura e podem ser classificados de imediato.

## FC — frequência cardíaca por idade

Usar os percentis de Fleming et al. (Lancet, 2011), uma revisão sistemática com 143 346 crianças saudáveis. Proposta de classes: **bradicárdia** < P1, **normal** P1–P99, **taquicárdia** > P99 (P10 e P90 se se quiser um corte mais apertado). Valores em bpm, transcritos de [Kuan, Tabela 1-2](https://groups.csail.mit.edu/medg/ftp/kkuan/Kuan_Thesis.pdf), que reproduz a Web Table 5 do artigo.

| Idade | P1 | P10 | P25 | Mediana | P75 | P90 | P99 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2–3 anos | 76 | 92 | 100 | 110 | 119 | 128 | 142 |
| 3–4 anos | 70 | 86 | 94 | 104 | 113 | 123 | 136 |
| 4–6 anos | 65 | 81 | 89 | 98 | 108 | 117 | 131 |
| 6–8 anos | 59 | 74 | 82 | 91 | 101 | 111 | 123 |
| 8–12 anos | 52 | 67 | 75 | 84 | 93 | 103 | 115 |
| 12–15 anos | 47 | 62 | 69 | 78 | 87 | 96 | 108 |
| 15–18 anos | 43 | 58 | 65 | 73 | 83 | 92 | 104 |

Acima dos 18 anos não há percentis: usar a linha 15–18 anos e dizer isso no relatório.

## Peso e altura — percentis de crescimento

Peso e altura isolados não precisam de classes próprias: o IMC já resume a relação entre os dois. A altura entra apenas como **percentil de estatura para a idade e o sexo**, que é uma das entradas da tabela de PA.

- **Fonte:** curvas de estatura do CDC 2000 (2–20 anos) e de comprimento (0–36 meses), as mesmas que a circular da DGS anexa.
- **Cálculo:** tabelas LMS do CDC, como no IMC, e arredondar ao percentil mais próximo da tabela de PA (5, 10, 25, 50, 75, 90, 95).
- **Opcional:** baixa estatura (< P5) e peso para a idade < P5 como indicadores de atraso de crescimento, que a circular liga a doença crónica.

## Intervalos plausíveis usados na raw data

Só servem para detetar erros de registo e estão já no notebook 01 (`RANGES`). São escolhas nossas, deliberadamente largas; fora do intervalo → missing no pré-processamento.

| Variável | Mínimo | Máximo | Unidade |
| --- | --- | --- | --- |
| IDADE | 0 | 19 | anos |
| Peso | 0 | 150 | kg |
| Altura | 0 | 210 | cm |
| IMC | 5 | 80 | kg/m² |
| PA sistólica | 50 | 250 | mmHg |
| PA diastólica | 30 | 150 | mmHg |
| FC | 40 | 240 | bpm |

Regras entre variáveis: data de nascimento antes da consulta; PA diastólica ≤ sistólica. O limite de 0 anos na IDADE mantém-se: uma idade entre 0 e 2 não é um erro, é um registo fora da população, que se exclui num passo à parte.

## Referências

- [ICH E11 — Clinical Investigation of Medicinal Products in the Paediatric Population (CPMP/ICH/2711/99)](https://health.uct.ac.za/media/1584), 2001 — faixas etárias.
- Direção-Geral da Saúde, Circular Normativa n.º 05/DSMIA, *Actualização das curvas de crescimento*, 21/02/2006 (`imc_sandra.pdf`) — excesso de peso e obesidade.
- [CDC — BMI categories for children and teens](https://www.cdc.gov/bmi/child-teen-calculator/bmi-categories.html) — classes de IMC por percentil, 2–19 anos.
- [NHBPEP — The Fourth Report on the Diagnosis, Evaluation, and Treatment of High Blood Pressure in Children and Adolescents](https://www.nhlbi.nih.gov/health-topics/fourth-report-on-diagnosis-evaluation-treatment-high-blood-pressure-in-children-and-adolescents), 2004 (`blood_pressure_children.pdf`) — PPA.
- [Fleming S et al., *Normal ranges of heart rate and respiratory rate in children from birth to 18 years of age*, Lancet 2011;377:1011–18](https://pubmed.ncbi.nlm.nih.gov/21411136/) — FC; valores de [Kuan, Tabela 1-2](https://groups.csail.mit.edu/medg/ftp/kkuan/Kuan_Thesis.pdf).
