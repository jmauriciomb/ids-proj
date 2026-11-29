# Intervalos de referência pediátricos — pré-processamento

## Objetivo

Intervalos clínicos a usar no pré-processamento para transformar variáveis (faixas, classes por percentil). Não servem para detetar erros: um valor fora do intervalo normal é um doente real e mantém-se.

**População: 2 a 19 anos.** Por indicação da professora, as crianças com menos de 2 anos ficam fora da análise. Nos dados em bruto são 3 850 registos (21,5%), com idade calculada a partir das datas; são excluídos no pré-processamento, depois de reparar a idade. Todos os intervalos abaixo começam, por isso, nos 2 anos.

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



## Peso e altura — percentis de crescimento

Peso e altura isolados não precisam de classes próprias: o IMC já resume a relação entre os dois. A altura entra apenas como **percentil de estatura para a idade e o sexo**, que é uma das entradas da tabela de PA.

- **Fonte:** curvas de estatura do CDC 2000 (2–20 anos) e de comprimento (0–36 meses), as mesmas que a circular da DGS anexa.
- **Cálculo:** tabelas LMS do CDC, como no IMC, e arredondar ao percentil mais próximo da tabela de PA (5, 10, 25, 50, 75, 90, 95).
- **Opcional:** baixa estatura (< P5) e peso para a idade < P5 como indicadores de atraso de crescimento, que a circular liga a doença crónica.

## Intervalos plausíveis usados na raw data

Só servem para detetar erros de registo (`RANGES` em `src/preprocessing.py`). São escolhas nossas, deliberadamente largas; fora do intervalo → missing no pré-processamento.

| Variável | Mínimo | Máximo | Unidade |
| --- | --- | --- | --- |
| IDADE | 0 | 19 | anos |
| PA sistólica | 50 | 250 | mmHg |
| PA diastólica | 30 | 150 | mmHg |
| FC | 40 | 240 | bpm |

**Peso, altura e IMC** não têm intervalo fixo (um valor plausível depende da idade e do sexo): são verificados com o z-score modificado do CDC (`cdc_modified_z`), com os cortes de valores biologicamente implausíveis do CDC — peso −5 a +8, altura −5 a +4, IMC −4 a +8. Fora dos cortes → missing. (O notebook 01 ainda mostra intervalos fixos para estas três variáveis, só como primeira contagem exploratória.)

Regras entre variáveis: data de nascimento antes da consulta; PA diastólica ≤ sistólica. O limite de 0 anos na IDADE mantém-se: uma idade entre 0 e 2 não é um erro, é um registo fora da população, que se exclui num passo à parte.

## Referências

- [ICH E11 — Clinical Investigation of Medicinal Products in the Paediatric Population (CPMP/ICH/2711/99)](https://health.uct.ac.za/media/1584), 2001 — faixas etárias.
- Direção-Geral da Saúde, Circular Normativa n.º 05/DSMIA, *Actualização das curvas de crescimento*, 21/02/2006 (`imc_sandra.pdf`) — excesso de peso e obesidade.
- [CDC — BMI categories for children and teens](https://www.cdc.gov/bmi/child-teen-calculator/bmi-categories.html) — classes de IMC por percentil, 2–19 anos.
- [NHBPEP — The Fourth Report on the Diagnosis, Evaluation, and Treatment of High Blood Pressure in Children and Adolescents](https://www.nhlbi.nih.gov/health-topics/fourth-report-on-diagnosis-evaluation-treatment-high-blood-pressure-in-children-and-adolescents), 2004 (`blood_pressure_children.pdf`) — PPA.
- [Fleming S et al., *Normal ranges of heart rate and respiratory rate in children from birth to 18 years of age*, Lancet 2011;377:1011–18](https://pubmed.ncbi.nlm.nih.gov/21411136/) — FC; valores de [Kuan, Tabela 1-2](https://groups.csail.mit.edu/medg/ftp/kkuan/Kuan_Thesis.pdf).
