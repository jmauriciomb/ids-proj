"""Estatística, clustering, modelos e avaliação (secções 3–4 do relatório)."""

from __future__ import annotations

import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import mutual_info_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    silhouette_score,
)
from sklearn.model_selection import StratifiedKFold, cross_validate
from sklearn.naive_bayes import GaussianNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from .preprocessing import CATEGORICAL_COLS, FIGURES, NUMERIC_COLS, RANDOM_STATE, TABLES


# ---------------------------------------------------------------------------
# Guardar resultados
# ---------------------------------------------------------------------------

def save_fig(fig: plt.Figure, name: str) -> None:
    """Grava em results/figures/<name>.png."""
    fig.savefig(FIGURES / f"{name}.png", dpi=180, bbox_inches="tight")


# ---------------------------------------------------------------------------
# Bivariate analysis
# ---------------------------------------------------------------------------
def cramers_v(x: pd.Series, y: pd.Series) -> float:
    table = pd.crosstab(x.fillna("Missing"), y.fillna("Missing"))
    if table.empty or min(table.shape) < 2:
        return np.nan
    chi2 = stats.chi2_contingency(table)[0]
    n = table.to_numpy().sum()
    r, k = table.shape
    return math.sqrt((chi2 / n) / max(1, min(k - 1, r - 1)))


def numeric_vs_target(df: pd.DataFrame, cols: list[str] = NUMERIC_COLS) -> pd.DataFrame:
    """Medianas/médias por classe, Mann-Whitney e Spearman com o alvo."""
    df = df.dropna(subset=["target_binary"])
    rows = []
    for col in cols:
        a = df.loc[df["target"] == "Anormal", col].dropna()
        n = df.loc[df["target"] == "Normal", col].dropna()
        stat, p = (np.nan, np.nan)
        if len(a) > 2 and len(n) > 2:
            stat, p = stats.mannwhitneyu(a, n, alternative="two-sided")
        rows.append({
            "variable": col,
            "normal_median": n.median(), "anormal_median": a.median(),
            "normal_mean": n.mean(), "anormal_mean": a.mean(),
            "mann_whitney_u": stat, "p_value": p,
            "spearman_with_target": df[[col, "target_binary"]].corr(method="spearman").iloc[0, 1],
        })
    return pd.DataFrame(rows)


def categorical_vs_target(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Qui-quadrado e V de Cramér de cada categórica com o alvo."""
    df = df.dropna(subset=["target_binary"])
    rows = []
    for col in cols:
        chi2, p, _, _ = stats.chi2_contingency(pd.crosstab(df[col], df["target"]))
        rows.append({"variable": col, "chi_square": chi2, "p_value": p, "cramers_v": cramers_v(df[col], df["target"])})
    return pd.DataFrame(rows).sort_values("cramers_v", ascending=False)


def redundant_pairs(corr: pd.DataFrame, threshold: float = 0.70) -> pd.DataFrame:
    """Pares de variáveis com |correlação| >= threshold."""
    cols = list(corr.columns)
    rows = [
        {"variable_1": a, "variable_2": b, "spearman_abs": abs(corr.loc[a, b]), "spearman": corr.loc[a, b]}
        for i, a in enumerate(cols) for b in cols[i + 1:] if abs(corr.loc[a, b]) >= threshold
    ]
    return pd.DataFrame(rows, columns=["variable_1", "variable_2", "spearman_abs", "spearman"]).sort_values(
        "spearman_abs", ascending=False
    )


# ---------------------------------------------------------------------------
# Preparação para modelos
# ---------------------------------------------------------------------------
def get_features(clean: pd.DataFrame, numeric: list[str] = NUMERIC_COLS, categorical: list[str] = CATEGORICAL_COLS):
    """X, y (só linhas com alvo) e listas de features."""
    supervised = clean.dropna(subset=["target_binary"])
    X = supervised[numeric + categorical].copy()
    y = supervised["target_binary"].astype(int)
    return X, y, numeric, categorical


def make_preprocessor(numeric: list[str], categorical: list[str], dense: bool = False) -> ColumnTransformer:
    """Numéricas: mediana + z-score. Categóricas: one-hot (raras agrupadas)."""
    # Único agrupamento de categorias raras (< 20 casos no treino -> 'infrequent').
    # Sem imputação nas categóricas: não têm NaN, norm_category já os codifica como 'Missing'.
    encoder = OneHotEncoder(handle_unknown="ignore", min_frequency=20, sparse_output=not dense)
    return ColumnTransformer(
        transformers=[
            ("num", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), numeric),
            ("cat", encoder, categorical),
        ],
        remainder="drop",
        sparse_threshold=0.0 if dense else 0.3,
    )


def build_models(numeric: list[str], categorical: list[str]) -> dict[str, Pipeline]:
    """Modelos a comparar, cada um com o pré-processamento dentro do pipeline (sem leakage)."""
    sparse = make_preprocessor(numeric, categorical, dense=False)
    dense = make_preprocessor(numeric, categorical, dense=True)
    return {
        "Decision Tree": Pipeline([("preprocess", sparse), ("model", DecisionTreeClassifier(
            max_depth=6, min_samples_leaf=40, class_weight="balanced", random_state=RANDOM_STATE))]),
        "Support Vector Machine": Pipeline([("preprocess", sparse), ("model", SVC(
            C=1.0, kernel="rbf", class_weight="balanced", probability=True, random_state=RANDOM_STATE))]),
        # TODO: o enunciado pede Redes Bayesianas — isto é só Naive Bayes.
        "Gaussian Naive Bayes": Pipeline([("preprocess", dense), ("model", GaussianNB())]),
        "Logistic Regression": Pipeline([("preprocess", sparse), ("model", LogisticRegression(
            max_iter=2000, class_weight="balanced", solver="liblinear", random_state=RANDOM_STATE))]),
        "Random Forest": Pipeline([("preprocess", sparse), ("model", RandomForestClassifier(
            n_estimators=300, max_depth=None, min_samples_leaf=20, class_weight="balanced_subsample",
            n_jobs=-1, random_state=RANDOM_STATE))]),
    }


# ---------------------------------------------------------------------------
# Avaliação
# ---------------------------------------------------------------------------
SCORING = {
    "balanced_accuracy": "balanced_accuracy",
    "precision": "precision",
    "recall_sensitivity": "recall",
    "roc_auc": "roc_auc",
    "average_precision": "average_precision",
}


def specificity_score(y_true, y_pred) -> float:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return tn / (tn + fp) if (tn + fp) else np.nan


def cross_validate_models(models: dict[str, Pipeline], X, y, n_splits: int = 5) -> pd.DataFrame:
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE)
    rows = []
    for name, est in models.items():
        res = cross_validate(est, X, y, cv=cv, scoring=SCORING, n_jobs=-1)
        rows.append({
            "model": name,
            **{f"cv_{k}_mean": np.mean(v) for k, v in res.items() if k.startswith("test_")},
            **{f"cv_{k}_std": np.std(v) for k, v in res.items() if k.startswith("test_")},
        })
    return pd.DataFrame(rows)


def evaluate_on_test(models: dict[str, Pipeline], X_train, X_test, y_train, y_test):
    """Treina cada modelo no treino e avalia no teste.

    Devolve (tabela de métricas, modelos treinados, curvas ROC/PR).
    """
    rows, fitted, curves = [], {}, {}
    for name, est in models.items():
        est = clone(est).fit(X_train, y_train)
        pred = est.predict(X_test)
        proba = est.predict_proba(X_test)[:, 1]
        tn, fp, fn, tp = confusion_matrix(y_test, pred, labels=[0, 1]).ravel()
        rows.append({
            "model": name,
            "test_balanced_accuracy": balanced_accuracy_score(y_test, pred),
            "test_sensitivity_recall": recall_score(y_test, pred),
            "test_specificity": specificity_score(y_test, pred),
            "test_precision": precision_score(y_test, pred, zero_division=0),
            "test_f1": f1_score(y_test, pred),
            "test_roc_auc": roc_auc_score(y_test, proba),
            "test_pr_auc_average_precision": average_precision_score(y_test, proba),
            "tn": tn, "fp": fp, "fn": fn, "tp": tp,
        })
        fitted[name] = est
        fpr, tpr, _ = roc_curve(y_test, proba)
        prec, rec, _ = precision_recall_curve(y_test, proba)
        curves[name] = {"fpr": fpr, "tpr": tpr, "roc_auc": roc_auc_score(y_test, proba),
                        "precision": prec, "recall": rec, "ap": average_precision_score(y_test, proba)}
    results = pd.DataFrame(rows).sort_values("test_roc_auc", ascending=False)
    return results, fitted, curves


def confusion_long(results: pd.DataFrame) -> pd.DataFrame:
    """Matrizes de confusão em formato longo (uma linha por célula)."""
    cells = [("Normal", "Normal", "tn"), ("Normal", "Anormal", "fp"), ("Anormal", "Normal", "fn"), ("Anormal", "Anormal", "tp")]
    rows = [{"model": r["model"], "actual": a, "predicted": p, "count": r[c]}
            for _, r in results.iterrows() for a, p, c in cells]
    return pd.DataFrame(rows)


def plot_roc(curves: dict) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(7, 6))
    for name, c in curves.items():
        ax.plot(c["fpr"], c["tpr"], label=f"{name} AUC={c['roc_auc']:.3f}")
    ax.plot([0, 1], [0, 1], "--", color="gray")
    ax.set(xlabel="False positive rate", ylabel="True positive rate / sensitivity", title="ROC curves on holdout test set")
    ax.legend(fontsize=8)
    return fig


def plot_pr(curves: dict) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(7, 6))
    for name, c in curves.items():
        ax.plot(c["recall"], c["precision"], label=f"{name} AP={c['ap']:.3f}")
    ax.set(xlabel="Recall / sensitivity", ylabel="Precision", title="Precision-recall curves on holdout test set")
    ax.legend(fontsize=8)
    return fig


# ---------------------------------------------------------------------------
# Feature importance
# ---------------------------------------------------------------------------
def rf_importance(fitted_rf: Pipeline) -> pd.DataFrame:
    # TODO: importância por impureza, por coluna one-hot — agregar por variável e juntar permutation importance.
    names = fitted_rf.named_steps["preprocess"].get_feature_names_out()
    imp = fitted_rf.named_steps["model"].feature_importances_
    return pd.DataFrame({"feature": names, "importance": imp}).sort_values("importance", ascending=False)


def logreg_coefficients(fitted_lr: Pipeline) -> pd.DataFrame:
    names = fitted_lr.named_steps["preprocess"].get_feature_names_out()
    coefs = fitted_lr.named_steps["model"].coef_[0]
    return pd.DataFrame({"feature": names, "coefficient": coefs, "abs_coefficient": np.abs(coefs)}).sort_values(
        "abs_coefficient", ascending=False
    )


def mutual_information(X_encoded, y, feature_names) -> pd.DataFrame:
    # TODO: as colunas one-hot deviam ser tratadas como discretas (discrete_features).
    mi = mutual_info_classif(X_encoded, y, random_state=RANDOM_STATE, discrete_features=False)
    return pd.DataFrame({"feature": feature_names, "mutual_information": mi}).sort_values(
        "mutual_information", ascending=False
    )


# ---------------------------------------------------------------------------
# Clustering
# ---------------------------------------------------------------------------
def kmeans_silhouette(X_encoded, ks=range(2, 7), sample_n: int = 7000) -> pd.DataFrame:
    # TODO: K-means sobre one-hot não é adequado a dados mistos — usar Gower ou k-prototypes.
    n = min(sample_n, X_encoded.shape[0])
    idx = np.random.default_rng(RANDOM_STATE).choice(X_encoded.shape[0], size=n, replace=False)
    rows = []
    for k in ks:
        labels = KMeans(n_clusters=k, n_init=20, random_state=RANDOM_STATE).fit_predict(X_encoded[idx])
        rows.append({"k": k, "silhouette": silhouette_score(X_encoded[idx], labels)})
    return pd.DataFrame(rows)


def cluster_profile(labels, y) -> pd.DataFrame:
    """% Normal/Anormal e tamanho de cada cluster."""
    prof = pd.crosstab(labels, y, normalize="index")
    prof.columns = ["normal_rate", "anormal_rate"]
    prof["count"] = pd.Series(labels).value_counts().sort_index().values
    return prof
