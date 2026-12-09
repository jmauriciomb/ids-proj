# Predicting Cardiac Diseases in Children — FDS/IDS

Projeto de Introduction to Data Science (Mestrado em IA, FCUP). Apresentação: 16 de dezembro de 2026.

**Objetivo principal:** aplicar métodos de *feature importance* para ordenar as variáveis mais preditivas de patologia
cardíaca (`NORMAL X ANORMAL`) em crianças e jovens (dados do Real Hospital Português, Brasil).

## Estrutura

| Pasta / ficheiro | Conteúdo |
|---|---|
| `notebooks/01_raw_data.ipynb` | Dados em bruto: tipos das variáveis, análise preliminar, lista de alterações |
| `notebooks/02_preprocessing.ipynb` | Limpeza, missing values e transformações; grava os dados limpos |
| `notebooks/03_description.ipynb` | Descrição dos dados limpos (sumários, histogramas, boxplots, categóricas) |
| `notebooks/04_analysis.ipynb` | Análise bivariada e multivariada, modelos preditivos, comparação e conclusões |
| `src/utils.py` | Funções comuns: leitura dos dados, datas, texto, z-score do CDC, faixa etária e classe de IMC |
| `data/raw/` | Ficheiro original (`UCMF_original.xls`) |
| `data/cdc/` | Tabelas LMS do CDC (peso, altura e IMC para a idade) |
| `data/processed/` | Dados limpos (`clean.pkl`, `clean.csv`), gerados pelo 02 |
| `results/figures/` | Figuras gravadas pelos notebooks |
| `docs/` | Fontes dos intervalos pediátricos e documentos de apoio |

Cada notebook começa com uma célula **Report** com todo o texto (organizado pelos pontos do enunciado); as restantes
células têm só o título e o código.

## Como correr

```bash
pip install -r requirements.txt
```

Correr os notebooks por ordem: **01 → 02 → 03 → 04**. O 02 grava `data/processed/clean.pkl`, que o 03 e o 04 leem.

## Principais decisões

**Pré-processamento (02)** — de 17 873 para **6 861** registos:
- removidos: registos sem alvo, fora dos 2–19 anos, duplicados e sem sexo;
- valores impossíveis -> missing (texto, zeros, BP e FC fora de intervalos plausíveis, peso/altura/IMC impossíveis
  para a idade e sexo pelo z-score do CDC);
- **missing values:** decide-se se têm significado pela forma como a variável é registada (porque pode estar vazia).
  - sem significado (peso, altura, PA, FC, pulsos, B2, sopro): o registo é removido. **Nada é imputado**, para não
    inventar dados clínicos;
  - com significado: HDA1 -> indicador `hda_nao_registado`; HDA2 -> indicadores de sintomas a 0; MOTIVO1 ->
    `nao_registado`; MOTIVO2 -> `nao_especificado`;
- faixa etária e classe de IMC (intervalos pediátricos) não são guardadas: são calculadas com `age_band` e
  `bmi_class` onde são precisas.

**Análise (04):**
- bivariada: correlações de Spearman, regressão linear simples (peso ~ altura), V de Cramér;
- multivariada: informação mútua, regressão logística múltipla, clustering (Gower + Ward, k = 3 pelo elbow);
- pré-seleção: IMC e idade em vez de peso e altura; saem PPA, sexo e MOTIVO2;
- modelos: árvore de decisão, SVM e Naive Bayes, com parâmetros escolhidos por validação cruzada no treino;
- dois setups: **A** (todas as variáveis) e **B** (sem sopro e MOTIVO1, possível *data leakage*);
- comparação no teste: accuracy, sensibilidade, especificidade, AUC e curvas ROC;
- importância das variáveis: *permutation importance* por variável original;
- ranking consolidado: rank de cada variável em cada método (MI, regressão logística, permutação) e ordenação pela mediana.

**Resultado principal:** o sopro é de longe a variável mais importante (AUC ≈ 0.93 no setup A). Sem sopro e MOTIVO1
a AUC cai para ≈ 0.67, e a FC e o B2 passam a ser as variáveis mais úteis.

## Checklist (enunciado)

- [x] 1. Raw data: tipos das variáveis, análise preliminar, lista de alterações
- [x] 2. Preprocessed data: limpeza, missing values, outliers, transformação, intervalos pediátricos
- [x] 3. Basic description: sumários, histogramas, boxplots, densidade
- [x] 4. Analysis: bivariada, multivariada, modelos preditivos, comparação
- [x] 4. Analysis: cluster analysis
- [x] Ranking consolidado das variáveis (objetivo principal)
- [x] 5. Discussion and main conclusions
- [ ] Correr todos os notebooks e confirmar que os números do report batem com os outputs
