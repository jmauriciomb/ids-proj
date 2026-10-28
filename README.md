# Predicting Cardiac Diseases in Children — FDS/IDS

Projeto de Introduction to Data Science (Mestrado em IA, FCUP).

**Objetivo principal:** aplicar métodos de *feature importance* para ordenar as variáveis mais preditivas de patologia cardíaca (`NORMAL X ANORMAL`) em crianças e jovens dos 0 aos 19 anos (dados do Real Hospital Português, Brasil).


**Entregável**: Relatório com 5 secções: 
- Raw data
- Preprocessed data
- Basic description
- Analysis 
- Discussion and Main Conclusions 




# Checklist do projeto

## 1. Raw data 

### 1.1 Classificar as variáveis por tipo
Usar os termos do enunciado: **interval-scaled, binary, nominal, ordinal, ratio-scaled**.

- [ ] Tabela de tipos confirmada com os valores reais

### 1.2 Análise preliminar dos dados **em bruto**
- [ ] Sumários das numéricas: média, mediana, desvio-padrão, min/max, percentis, IQR
- [ ] Histogramas + densidade das numéricas
- [ ] Boxplots das numéricas
- [ ] Frequências + gráficos de barras das categóricas
- [ ] % de missing por variável
- [ ] Procurar categorias equivalentes escritas de forma diferente (`M`/`Masculino`, acentos, maiúsculas)
- [ ] Procurar valores impossíveis: idades < 0 ou > 19, DN > Atendimento, peso/altura = 0, diastólica > sistólica, FC absurda
- [ ] Verificar consistência: IDADE vs (Atendimento − DN), IMC vs Peso/Altura², PPA vs PA + sexo + idade
- [ ] Verificar unidades da altura (cm vs m)
- [ ] Contar linhas duplicadas e IDs repetidos
- [ ] Procurar colunas constantes
- [ ] Identificar outliers (e se parecem erro ou valor real)

### 1.3 Lista de alterações necessárias
- [ ] Tabela final: problema · n.º de linhas afetadas · decisão tomada

---

## 2. Preprocessed data

### 2.1 Limpeza
- [ ] Uniformizar categorias com o mesmo significado
- [ ] Corrigir valores espúrios quando possível (idade pelas datas, metros → cm); caso contrário → missing
- [ ] Remover duplicados
- [ ] Decidir, variável a variável, se o missing **tem significado** (ex.: `SOPRO` vazio = "sem sopro"?) — se sim, manter como categoria
- [ ] Remover linhas/colunas com > 50% de missing **sem** significado
- [ ] Imputar o restante missing (mediana/moda) e justificar
- [ ] Remover colunas constantes
- [ ] Remover o `ID`

### 2.2 Outliers
- [ ] Separar ruído/impossíveis (corrigir ou remover) de valores reais extremos (manter)
- [ ] Se forem muitos: preferir standardização ou método IQR
- [ ] Justificar cada decisão no relatório

### 2.3 Transformação
- [ ] Discretização / generalização (ex.: idade em faixas)
- [ ] Escolher normalização `(x − min)/(max − min)` **ou** standardização `(x − μ)/σ` e justificar
- [ ] Construção de features (IMC recalculado, idade calculada, pressão de pulso, …)

### 2.4 Pesquisa de intervalos pediátricos (obrigatório)
- [ ] **IDADE** em faixas pediátricas (recém-nascido · lactente · 1.ª infância · pré-escolar · escolar · adolescente), com fonte
- [ ] **IMC** por percentil / z-score para idade e sexo — **não** usar cortes de adulto (18.5/25/30)
  - OMS: padrões 0–5 anos + referência 2007 (5–19 anos)
  - ou CDC (2–19 anos): < p5 · p5–p85 · p85–p95 · ≥ p95
- [ ] Citar as fontes no relatório
- [ ] (Opcional) Intervalos normais de FC e PA por idade

---

## 3. Descrição básica dos dados limpos

- [ ] Sumários, histogramas, boxplots, dispersão e densidade dos dados pré-processados
- [ ] Distribuição do alvo (Normal vs Anormal) — as classes estão desequilibradas?
- [ ] Comparação antes/depois da limpeza

---

## 4. Análise 

### 4.1 Bivariada
Escolher o método conforme o tipo do par:

| Par | Métodos |
| --- | --- |
| Numérica × numérica | Pearson, Spearman, Kendall, regressão linear simples |
| Numérica × categórica | Point-biserial, Mann-Whitney / t-test, ANOVA / Kruskal-Wallis |
| Categórica × categórica | Qui-quadrado, V de Cramér |
| Qualquer × alvo | Regressão logística simples |

- [ ] Correlações **Pearson**, **Spearman** e **Kendall** entre numéricas
- [ ] Associação de cada variável com o alvo
- [ ] Regressão bivariada
- [ ] Identificar pares redundantes e decidir qual manter (ex.: só IMC em vez de peso + altura)
- [ ] Notar que IMC/peso/altura não são linearmente relacionados → usar MI (4.2)

### 4.2 Multivariada
- [ ] Regressão múltipla (logística) + interpretação dos coeficientes / odds ratios
- [ ] Informação mútua de cada variável com o alvo (categóricas tratadas como discretas)
- [ ] MI múltipla para seleção de features relevantes e não redundantes (mRMR / JMI)
- [ ] Clustering com dissimilaridade para dados mistos (**Gower** + hierárquico/PAM, ou **k-prototypes**)
- [ ] Escolher n.º de clusters (silhouette / dendrograma)
- [ ] Descrever cada grupo de pacientes (idade, IMC, PA, sopro, % Anormal, …)
- [ ] (Opcional) PCA / análise fatorial
- [ ] Pré-seleção final de features para os modelos, justificada

### 4.3 Modelos preditivos
- [ ] **Árvore de Decisão** (+ visualização da árvore)
- [ ] **SVM**
- [ ] **Rede Bayesiana** (a sério, não só Naive Bayes; variáveis discretizadas)
- [ ] (Opcional) Random Forest, ensembles, redes neuronais
- [ ] Mesmo protocolo para todos (mesmo split / mesma CV estratificada)
- [ ] Pré-processamento dentro da CV (sem leakage)
- [ ] Tuning de parâmetros com CV e justificação das escolhas

### 4.4 Comparação dos modelos
- [ ] Métricas: sensibilidade, especificidade, precisão, balanced accuracy, ROC-AUC, Precision-Recall
- [ ] Curvas ROC e PR de todos os modelos
- [ ] Matrizes de confusão
- [ ] Justificar a métrica principal pelo domínio (falso negativo = doente não detetado)
- [ ] Responder: **porque é que a taxa de erro não serve com classes desequilibradas?**

### 4.5 Feature importance — objetivo principal
- [ ] Importância por vários métodos: árvore / RF, **permutation importance**, coeficientes da logística, MI / mRMR, Markov blanket da Rede Bayesiana, (opcional) SHAP
- [ ] Agregar por variável original (não por coluna one-hot)
- [ ] Sem versões redundantes da mesma informação nos modelos
- [ ] Ranking final consolidado (ex.: média dos ranks)
- [ ] Testar modelos com e sem variáveis próximas do diagnóstico (`SOPRO`, `B2`, `MOTIVO`) para avaliar leakage

---

## 5. Discussão e conclusões  
- [ ] Variáveis mais preditivas e se fazem sentido clínico
- [ ] Melhor modelo e porquê
- [ ] Grupos de pacientes encontrados
- [ ] Limitações: qualidade dos dados, missing, leakage, desequilíbrio de classes



