"""Reproducible analysis for the FDS/IDS pediatric cardiac pathology assignment."""

from __future__ import annotations

import math
import os
import re
import tempfile
import unicodedata
import warnings
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "ucmf-matplotlib-cache"))

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import mutual_info_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    auc,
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
from sklearn.model_selection import StratifiedKFold, cross_validate, train_test_split
from sklearn.naive_bayes import GaussianNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)

RANDOM_STATE = 42
DATA = ROOT / "data"
RAW_XLSX = DATA / "UCMF_original.xlsx"
RAW_XLS = DATA / "UCMF_original.xls"
CLEANED_CSV = DATA / "UCMF_cleaned.csv"
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
TABLES = RESULTS / "tables"

for directory in [DATA, FIGURES, TABLES]:
    directory.mkdir(parents=True, exist_ok=True)


def slugify(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()
    return text


def strip_accents(value: object) -> object:
    if pd.isna(value):
        return np.nan
    text = str(value).strip()
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"\s+", " ", text)
    return text


def norm_category(value: object) -> str:
    if pd.isna(value):
        return "Missing"
    text = str(strip_accents(value)).strip()
    if not text:
        return "Missing"
    return text.title()


def load_raw() -> pd.DataFrame:
    source = RAW_XLSX if RAW_XLSX.exists() else RAW_XLS
    engine = "openpyxl" if source.suffix == ".xlsx" else "xlrd"
    df = pd.read_excel(source, sheet_name="UCMF_CORRIGIDO", engine=engine)
    df.columns = [slugify(c) for c in df.columns]
    return df


def parse_dates(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, dayfirst=True, errors="coerce")


def clean_target(value: object) -> object:
    if pd.isna(value):
        return np.nan
    text = str(strip_accents(value)).strip().lower()
    if text.startswith("normal"):
        return "Normal"
    if text.startswith("anormal"):
        return "Anormal"
    return np.nan


def clean_sex(value: object) -> str:
    if pd.isna(value):
        return "Missing"
    text = str(strip_accents(value)).strip().upper()
    if text in {"M", "MASC", "MASCULINO", "MALE"}:
        return "M"
    if text in {"F", "FEM", "FEMININO", "FEMALE"}:
        return "F"
    return "Other"


def group_low_frequency(series: pd.Series, min_count: int = 50, max_levels: int = 20) -> pd.Series:
    s = series.map(norm_category)
    counts = s.value_counts(dropna=False)
    keep = set(counts[counts >= min_count].head(max_levels).index)
    return s.where(s.isin(keep), "Other")


def age_band(age: object) -> str:
    if pd.isna(age):
        return "Missing"
    age = float(age)
    if age < 1:
        return "Infant_0_1"
    if age < 3:
        return "Toddler_1_2"
    if age < 6:
        return "Preschool_3_5"
    if age < 12:
        return "School_6_11"
    if age <= 19:
        return "Adolescent_12_19"
    return "Out_of_range"


def bmi_band(age: object, bmi: object) -> str:
    if pd.isna(age) or pd.isna(bmi):
        return "Missing"
    age = float(age)
    bmi = float(bmi)
    if age < 2:
        return "Under_2_not_classified"
    if age < 18:
        # Exact pediatric BMI percentile curves are graphical in the supplied reference.
        if bmi < 14:
            return "Very_low_bmi"
        if bmi < 18.5:
            return "Lower_mid_bmi"
        if bmi < 25:
            return "Higher_mid_bmi"
        if bmi < 30:
            return "High_bmi"
        return "Very_high_bmi"
    if bmi < 18.5:
        return "Underweight"
    if bmi < 25:
        return "Normal_range"
    if bmi < 30:
        return "Overweight"
    return "Obesity"


# 50th-height-percentile pediatric BP cutoffs from the supplied table.
# Used as an auditable approximation when exact height percentiles cannot be derived.
BP_90_95_50H = {
    "M": {
        1: (99, 103, 52, 56), 2: (102, 106, 57, 61), 3: (105, 109, 61, 65),
        4: (107, 111, 65, 69), 5: (108, 112, 68, 72), 6: (110, 114, 70, 74),
        7: (111, 115, 72, 76), 8: (112, 116, 73, 78), 9: (114, 118, 75, 79),
        10: (115, 119, 75, 80), 11: (117, 121, 76, 80), 12: (120, 123, 76, 81),
        13: (122, 126, 77, 81), 14: (125, 128, 78, 82), 15: (127, 131, 79, 83),
        16: (130, 134, 80, 84), 17: (132, 136, 82, 87),
    },
    "F": {
        1: (100, 104, 54, 58), 2: (101, 105, 59, 63), 3: (103, 107, 63, 67),
        4: (104, 108, 66, 70), 5: (106, 110, 68, 72), 6: (108, 111, 70, 74),
        7: (109, 113, 71, 75), 8: (111, 115, 72, 76), 9: (113, 117, 73, 77),
        10: (115, 119, 74, 78), 11: (117, 121, 75, 79), 12: (119, 123, 76, 80),
        13: (121, 124, 77, 81), 14: (122, 126, 78, 82), 15: (123, 127, 79, 83),
        16: (124, 128, 80, 84), 17: (125, 129, 80, 84),
    },
}


def bp_category_50h(row: pd.Series) -> str:
    age, sex, sbp, dbp = row["age_years"], row["sex"], row["sbp"], row["dbp"]
    if pd.isna(age) or pd.isna(sbp) or pd.isna(dbp) or sex not in BP_90_95_50H:
        return "Missing"
    age_int = int(round(age))
    age_int = max(1, min(17, age_int))
    sbp90, sbp95, dbp90, dbp95 = BP_90_95_50H[sex][age_int]
    if sbp >= sbp95 or dbp >= dbp95:
        return "Hypertension_range"
    if sbp >= sbp90 or dbp >= dbp90:
        return "Elevated_range"
    return "Below_90th"


def prepare_data(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = raw.copy()
    df["target"] = df["normal_x_anormal"].map(clean_target)
    df["target_binary"] = df["target"].map({"Normal": 0, "Anormal": 1})
    df["visit_date"] = parse_dates(df["atendimento"])
    df["birth_date"] = parse_dates(df["dn"])
    df["reported_age"] = pd.to_numeric(df["idade"], errors="coerce")
    df["computed_age"] = (df["visit_date"] - df["birth_date"]).dt.days / 365.25
    computed_ok = df["computed_age"].between(0, 19, inclusive="both")
    reported_ok = df["reported_age"].between(0, 19, inclusive="both")
    df["age_years"] = np.where(computed_ok, df["computed_age"], np.where(reported_ok, df["reported_age"], np.nan))
    df["age_months"] = df["age_years"] * 12

    df["weight_kg"] = pd.to_numeric(df["peso"], errors="coerce")
    df["height_cm"] = pd.to_numeric(df["altura"], errors="coerce")
    df["height_m"] = df["height_cm"] / 100
    df.loc[df["weight_kg"] <= 0, "weight_kg"] = np.nan
    df.loc[df["height_cm"] <= 0, "height_cm"] = np.nan
    df.loc[df["height_m"] <= 0, "height_m"] = np.nan
    df["bmi_original"] = pd.to_numeric(df["imc"], errors="coerce")
    df["bmi_calc"] = df["weight_kg"] / (df["height_m"] ** 2)
    df.loc[~df["bmi_calc"].between(5, 80), "bmi_calc"] = np.nan

    df["sbp"] = pd.to_numeric(df["pa_sistolica"], errors="coerce")
    df["dbp"] = pd.to_numeric(df["pa_diastolica"], errors="coerce")
    df.loc[~df["sbp"].between(50, 250), "sbp"] = np.nan
    df.loc[~df["dbp"].between(30, 150), "dbp"] = np.nan
    df["pulse_pressure"] = df["sbp"] - df["dbp"]
    df.loc[~df["pulse_pressure"].between(5, 140), "pulse_pressure"] = np.nan
    df["fc_num"] = pd.to_numeric(df["fc"], errors="coerce")
    df.loc[~df["fc_num"].between(40, 240), "fc_num"] = np.nan

    df["sex"] = df["sexo"].map(clean_sex)
    df["pulses"] = df["pulsos"].map(norm_category)
    df["ppa_clean"] = df["ppa"].map(norm_category)
    df["b2_clean"] = df["b2"].map(norm_category)
    df["murmur"] = df["sopro"].map(norm_category)
    df["hda1_clean"] = df["hda_1"].map(norm_category)
    df["hda2_clean"] = df["hda2"].map(norm_category)
    df["reason1"] = df["motivo1"].map(norm_category)
    df["reason2"] = df["motivo2"].map(norm_category)
    df["insurance_group"] = group_low_frequency(df["convenio"], min_count=75, max_levels=20)
    df["age_band"] = df["age_years"].map(age_band)
    df["bmi_band"] = [bmi_band(a, b) for a, b in zip(df["age_years"], df["bmi_calc"])]
    df["bp_category_50h"] = df.apply(bp_category_50h, axis=1)

    df["missing_bp"] = df[["sbp", "dbp"]].isna().any(axis=1)
    df["date_age_mismatch"] = (df["computed_age"] - df["reported_age"]).abs() > 0.25
    df["bmi_original_mismatch"] = (df["bmi_original"] - df["bmi_calc"]).abs() > 2

    issue_rows = [
        ("Missing target", raw["normal_x_anormal"].isna().sum()),
        (
            "Nonstandard target labels needing normalization",
            (~raw["normal_x_anormal"].isna() & ~raw["normal_x_anormal"].astype("string").isin(["Normal", "Anormal"])).sum(),
        ),
        ("Target labels not mappable to Normal/Anormal", df["target"].isna().sum() - raw["normal_x_anormal"].isna().sum()),
        ("Missing visit date", raw["atendimento"].isna().sum()),
        ("Missing birth date", raw["dn"].isna().sum()),
        ("Invalid or missing age after repair", df["age_years"].isna().sum()),
        ("Negative reported age", (pd.to_numeric(raw["idade"], errors="coerce") < 0).sum()),
        ("Zero or negative raw weight", (pd.to_numeric(raw["peso"], errors="coerce") <= 0).sum()),
        ("Zero or negative raw height", (pd.to_numeric(raw["altura"], errors="coerce") <= 0).sum()),
        ("Invalid cleaned BMI", df["bmi_calc"].isna().sum()),
        ("Missing or invalid systolic BP", df["sbp"].isna().sum()),
        ("Missing or invalid diastolic BP", df["dbp"].isna().sum()),
        ("Missing or invalid heart rate", df["fc_num"].isna().sum()),
        ("Rows with date/reported-age mismatch > 0.25 years", df["date_age_mismatch"].sum()),
        ("Rows with original BMI differing from recalculated BMI by > 2", df["bmi_original_mismatch"].sum()),
        ("Exact duplicate rows", raw.duplicated().sum()),
        ("Duplicate IDs", raw["id"].duplicated().sum()),
    ]
    issues = pd.DataFrame(issue_rows, columns=["problem", "count"])
    issues["percent_of_rows"] = issues["count"] / len(raw)
    return df, issues


def write_core_tables(raw: pd.DataFrame, clean: pd.DataFrame, issues: pd.DataFrame) -> None:
    variable_types = [
        ("ID", "Identifier", "Remove from predictive modelling."),
        ("Peso", "Ratio numeric", "Weight in kg; zero/negative values invalid."),
        ("Altura", "Ratio numeric", "Height in cm; zero values invalid."),
        ("IMC", "Ratio numeric / derived", "Original BMI, recalculated from weight and height for analysis."),
        ("Atendimento", "Date", "Visit date; used to repair age with DN."),
        ("DN", "Date", "Birth date; used to repair age."),
        ("IDADE", "Ratio numeric", "Age in years; repaired from dates when possible."),
        ("Convenio", "Nominal categorical", "Insurance/provider; grouped for modelling because of high cardinality."),
        ("PULSOS", "Nominal categorical", "Pulse examination."),
        ("PA SISTOLICA", "Ratio numeric", "Systolic blood pressure."),
        ("PA DIASTOLICA", "Ratio numeric", "Diastolic blood pressure."),
        ("PPA", "Ordinal categorical", "Blood pressure percentile/category from clinical table."),
        ("NORMAL X ANORMAL", "Binary categorical", "Target: absence/presence of cardiac pathology."),
        ("B2", "Nominal categorical", "Second heart sound."),
        ("SOPRO", "Nominal categorical", "Murmur type."),
        ("FC", "Ratio numeric", "Heart rate."),
        ("HDA 1", "Nominal categorical", "History/symptom 1."),
        ("HDA2", "Nominal categorical", "History/symptom 2; too sparse for primary model."),
        ("SEXO", "Binary categorical", "Sex."),
        ("MOTIVO1", "Nominal categorical", "First reason for referral."),
        ("MOTIVO2", "Nominal categorical", "Second reason for referral."),
    ]
    pd.DataFrame(variable_types, columns=["variable", "type", "analysis_decision"]).to_csv(
        TABLES / "data_dictionary_variable_types.csv", index=False
    )

    missing = raw.isna().sum().rename("missing_count").to_frame()
    missing["missing_percent"] = missing["missing_count"] / len(raw)
    missing.sort_values("missing_percent", ascending=False).to_csv(TABLES / "raw_missingness.csv")
    raw.describe(include="all").T.to_csv(TABLES / "raw_descriptive_summary.csv")
    clean.describe(include="all").T.to_csv(TABLES / "preprocessed_descriptive_summary.csv")
    issues.to_csv(TABLES / "raw_data_quality_problems.csv", index=False)
    clean["target"].value_counts(dropna=False).rename_axis("target").reset_index(name="count").to_csv(
        TABLES / "target_balance.csv", index=False
    )

    decisions = [
        ("ID", "Removed from models because it is an anonymized identifier."),
        ("Target", "Standardized Normal/Normais to Normal and Anormal/anormal to Anormal; missing target rows excluded from supervised evaluation."),
        ("Dates and age", "Parsed day-first visit and birth dates; used valid computed age 0-19 first, otherwise valid reported age."),
        ("Height and weight", "Converted to numeric; zero or negative values treated as missing; retained plausible high values as potential outliers."),
        ("BMI", "Recomputed as weight_kg / height_m^2; values outside 5-80 treated as invalid; original BMI retained for audit only."),
        ("Blood pressure", "Values outside broad physiologic ranges treated as invalid; pulse pressure and approximate pediatric BP category constructed."),
        ("Heart rate", "Converted to numeric; values outside 40-240 bpm treated as invalid."),
        ("Categoricals", "Whitespace/accent/case cleaned; missing encoded as Missing; insurance grouped to frequent categories plus Other."),
        ("Sparse variables", "HDA2 excluded from primary predictive features because >70% missing, but retained in cleaned dataset."),
        ("Preprocessing for models", "Imputation, scaling, and one-hot encoding are fitted inside cross-validation/training pipelines to avoid leakage."),
    ]
    pd.DataFrame(decisions, columns=["item", "decision"]).to_csv(TABLES / "preprocessing_decisions.csv", index=False)


def save_plots(raw: pd.DataFrame, clean: pd.DataFrame) -> None:
    sns.set_theme(style="whitegrid", context="notebook")
    plt.figure(figsize=(8, 5))
    (raw.isna().mean().sort_values(ascending=True) * 100).plot(kind="barh", color="#52796f")
    plt.xlabel("Missing values (%)")
    plt.title("Raw missingness by variable")
    plt.tight_layout()
    plt.savefig(FIGURES / "raw_missingness.png", dpi=180)
    plt.close()

    plt.figure(figsize=(5, 4))
    sns.countplot(data=clean, x="target", order=["Normal", "Anormal"], palette=["#84a98c", "#bc4749"])
    plt.title("Target balance after label standardization")
    plt.xlabel("")
    plt.ylabel("Rows")
    plt.tight_layout()
    plt.savefig(FIGURES / "target_balance.png", dpi=180)
    plt.close()

    numeric_cols = ["age_years", "weight_kg", "height_cm", "bmi_calc", "sbp", "dbp", "fc_num"]
    fig, axes = plt.subplots(3, 3, figsize=(13, 10))
    axes = axes.ravel()
    for ax, col in zip(axes, numeric_cols):
        sns.histplot(clean[col], kde=True, ax=ax, color="#457b9d", bins=30)
        ax.set_title(col)
    for ax in axes[len(numeric_cols):]:
        ax.axis("off")
    fig.suptitle("Preprocessed numeric distributions", y=1.01)
    plt.tight_layout()
    plt.savefig(FIGURES / "preprocessed_numeric_distributions.png", dpi=180)
    plt.close()

    fig, axes = plt.subplots(3, 3, figsize=(13, 10))
    axes = axes.ravel()
    for ax, col in zip(axes, numeric_cols):
        sns.boxplot(data=clean, x="target", y=col, ax=ax, palette=["#84a98c", "#bc4749"])
        ax.set_title(col)
    for ax in axes[len(numeric_cols):]:
        ax.axis("off")
    fig.suptitle("Numeric variables by target", y=1.01)
    plt.tight_layout()
    plt.savefig(FIGURES / "numeric_boxplots_by_target.png", dpi=180)
    plt.close()

    corr = clean[numeric_cols + ["target_binary"]].corr(method="spearman")
    plt.figure(figsize=(9, 7))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="vlag", center=0, square=True)
    plt.title("Spearman correlations")
    plt.tight_layout()
    plt.savefig(FIGURES / "spearman_correlation_heatmap.png", dpi=180)
    plt.close()


def cramers_v(x: pd.Series, y: pd.Series) -> float:
    table = pd.crosstab(x.fillna("Missing"), y.fillna("Missing"))
    if table.empty or min(table.shape) < 2:
        return np.nan
    chi2 = stats.chi2_contingency(table)[0]
    n = table.to_numpy().sum()
    phi2 = chi2 / n
    r, k = table.shape
    return math.sqrt(phi2 / max(1, min(k - 1, r - 1)))


def bivariate_tables(clean: pd.DataFrame) -> None:
    model_df = clean.dropna(subset=["target_binary"]).copy()
    numeric_cols = ["age_years", "weight_kg", "height_cm", "bmi_calc", "sbp", "dbp", "pulse_pressure", "fc_num"]
    rows = []
    for col in numeric_cols:
        a = model_df.loc[model_df["target"] == "Anormal", col].dropna()
        n = model_df.loc[model_df["target"] == "Normal", col].dropna()
        stat, p = (np.nan, np.nan)
        if len(a) > 2 and len(n) > 2:
            stat, p = stats.mannwhitneyu(a, n, alternative="two-sided")
        rows.append({
            "variable": col,
            "normal_median": n.median(),
            "anormal_median": a.median(),
            "normal_mean": n.mean(),
            "anormal_mean": a.mean(),
            "mann_whitney_u": stat,
            "p_value": p,
            "spearman_with_target": model_df[[col, "target_binary"]].corr(method="spearman").iloc[0, 1],
        })
    pd.DataFrame(rows).to_csv(TABLES / "bivariate_numeric_vs_target.csv", index=False)

    cat_cols = ["sex", "pulses", "ppa_clean", "b2_clean", "murmur", "hda1_clean", "reason1", "reason2", "age_band", "bmi_band", "bp_category_50h"]
    cat_rows = []
    for col in cat_cols:
        table = pd.crosstab(model_df[col], model_df["target"])
        chi2, p, _, _ = stats.chi2_contingency(table)
        cat_rows.append({"variable": col, "chi_square": chi2, "p_value": p, "cramers_v": cramers_v(model_df[col], model_df["target"])})
    pd.DataFrame(cat_rows).sort_values("cramers_v", ascending=False).to_csv(TABLES / "bivariate_categorical_vs_target.csv", index=False)

    corr = model_df[numeric_cols].corr(method="spearman")
    corr.to_csv(TABLES / "spearman_correlations_numeric.csv")
    redundant = []
    for i, a in enumerate(numeric_cols):
        for b in numeric_cols[i + 1:]:
            val = corr.loc[a, b]
            if abs(val) >= 0.70:
                redundant.append({"variable_1": a, "variable_2": b, "spearman_abs": abs(val), "spearman": val})
    pd.DataFrame(redundant).sort_values("spearman_abs", ascending=False).to_csv(TABLES / "redundant_numeric_pairs.csv", index=False)


@dataclass
class ModelResult:
    name: str
    estimator: Pipeline


def get_features(clean: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, list[str], list[str]]:
    supervised = clean.dropna(subset=["target_binary"]).copy()
    numeric_features = ["age_years", "weight_kg", "height_cm", "bmi_calc", "sbp", "dbp", "pulse_pressure", "fc_num"]
    categorical_features = [
        "sex", "pulses", "ppa_clean", "b2_clean", "murmur", "hda1_clean",
        "reason1", "reason2", "insurance_group", "age_band", "bmi_band", "bp_category_50h",
    ]
    X = supervised[numeric_features + categorical_features].copy()
    y = supervised["target_binary"].astype(int)
    return X, y, numeric_features, categorical_features


def make_preprocessor(numeric_features: list[str], categorical_features: list[str], dense: bool = False) -> ColumnTransformer:
    cat_encoder = OneHotEncoder(handle_unknown="ignore", min_frequency=20, sparse_output=not dense)
    return ColumnTransformer(
        transformers=[
            ("num", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), numeric_features),
            ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")), ("onehot", cat_encoder)]), categorical_features),
        ],
        remainder="drop",
        sparse_threshold=0.0 if dense else 0.3,
    )


def specificity_score(y_true, y_pred) -> float:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return tn / (tn + fp) if (tn + fp) else np.nan


def evaluate_models(clean: pd.DataFrame) -> None:
    X, y, numeric_features, categorical_features = get_features(clean)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, stratify=y, random_state=RANDOM_STATE
    )

    sparse_pre = make_preprocessor(numeric_features, categorical_features, dense=False)
    dense_pre = make_preprocessor(numeric_features, categorical_features, dense=True)

    models = [
        ModelResult("Decision Tree", Pipeline([("preprocess", sparse_pre), ("model", DecisionTreeClassifier(max_depth=6, min_samples_leaf=40, class_weight="balanced", random_state=RANDOM_STATE))])),
        ModelResult("Support Vector Machine", Pipeline([("preprocess", sparse_pre), ("model", SVC(C=1.0, kernel="rbf", class_weight="balanced", probability=True, random_state=RANDOM_STATE))])),
        ModelResult("Gaussian Naive Bayes", Pipeline([("preprocess", dense_pre), ("model", GaussianNB())])),
        ModelResult("Logistic Regression", Pipeline([("preprocess", sparse_pre), ("model", LogisticRegression(max_iter=2000, class_weight="balanced", solver="liblinear", random_state=RANDOM_STATE))])),
        ModelResult("Random Forest", Pipeline([("preprocess", sparse_pre), ("model", RandomForestClassifier(n_estimators=300, max_depth=None, min_samples_leaf=20, class_weight="balanced_subsample", n_jobs=-1, random_state=RANDOM_STATE))])),
    ]

    scoring = {
        "balanced_accuracy": "balanced_accuracy",
        "precision": "precision",
        "recall_sensitivity": "recall",
        "roc_auc": "roc_auc",
        "average_precision": "average_precision",
    }
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    cv_rows = []
    test_rows = []
    confusion_rows = []
    roc_data = {}
    pr_data = {}

    for result in models:
        cv_res = cross_validate(result.estimator, X_train, y_train, cv=cv, scoring=scoring, n_jobs=-1)
        cv_rows.append({
            "model": result.name,
            **{f"cv_{k}_mean": np.mean(v) for k, v in cv_res.items() if k.startswith("test_")},
            **{f"cv_{k}_std": np.std(v) for k, v in cv_res.items() if k.startswith("test_")},
        })
        estimator = clone(result.estimator)
        estimator.fit(X_train, y_train)
        pred = estimator.predict(X_test)
        proba = estimator.predict_proba(X_test)[:, 1]
        tn, fp, fn, tp = confusion_matrix(y_test, pred, labels=[0, 1]).ravel()
        test_rows.append({
            "model": result.name,
            "test_balanced_accuracy": balanced_accuracy_score(y_test, pred),
            "test_sensitivity_recall": recall_score(y_test, pred),
            "test_specificity": specificity_score(y_test, pred),
            "test_precision": precision_score(y_test, pred, zero_division=0),
            "test_f1": f1_score(y_test, pred),
            "test_roc_auc": roc_auc_score(y_test, proba),
            "test_pr_auc_average_precision": average_precision_score(y_test, proba),
            "tn": tn, "fp": fp, "fn": fn, "tp": tp,
        })
        confusion_rows.extend([
            {"model": result.name, "actual": "Normal", "predicted": "Normal", "count": tn},
            {"model": result.name, "actual": "Normal", "predicted": "Anormal", "count": fp},
            {"model": result.name, "actual": "Anormal", "predicted": "Normal", "count": fn},
            {"model": result.name, "actual": "Anormal", "predicted": "Anormal", "count": tp},
        ])
        fpr, tpr, _ = roc_curve(y_test, proba)
        precision, recall, _ = precision_recall_curve(y_test, proba)
        roc_data[result.name] = (fpr, tpr, roc_auc_score(y_test, proba))
        pr_data[result.name] = (recall, precision, average_precision_score(y_test, proba))

        if result.name == "Random Forest":
            feature_names = estimator.named_steps["preprocess"].get_feature_names_out()
            importances = estimator.named_steps["model"].feature_importances_
            pd.DataFrame({"feature": feature_names, "importance": importances}).sort_values(
                "importance", ascending=False
            ).to_csv(TABLES / "random_forest_feature_importance.csv", index=False)
        if result.name == "Logistic Regression":
            feature_names = estimator.named_steps["preprocess"].get_feature_names_out()
            coefs = estimator.named_steps["model"].coef_[0]
            pd.DataFrame({"feature": feature_names, "coefficient": coefs, "abs_coefficient": np.abs(coefs)}).sort_values(
                "abs_coefficient", ascending=False
            ).to_csv(TABLES / "logistic_regression_coefficients.csv", index=False)

    pd.DataFrame(cv_rows).to_csv(TABLES / "model_cross_validation_results.csv", index=False)
    pd.DataFrame(test_rows).sort_values("test_roc_auc", ascending=False).to_csv(TABLES / "model_test_results.csv", index=False)
    pd.DataFrame(confusion_rows).to_csv(TABLES / "confusion_matrices.csv", index=False)

    plt.figure(figsize=(7, 6))
    for name, (fpr, tpr, score) in roc_data.items():
        plt.plot(fpr, tpr, label=f"{name} AUC={score:.3f}")
    plt.plot([0, 1], [0, 1], "--", color="gray")
    plt.xlabel("False positive rate")
    plt.ylabel("True positive rate / sensitivity")
    plt.title("ROC curves on holdout test set")
    plt.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURES / "roc_curves.png", dpi=180)
    plt.close()

    plt.figure(figsize=(7, 6))
    for name, (recall, precision, score) in pr_data.items():
        plt.plot(recall, precision, label=f"{name} AP={score:.3f}")
    plt.xlabel("Recall / sensitivity")
    plt.ylabel("Precision")
    plt.title("Precision-recall curves on holdout test set")
    plt.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURES / "precision_recall_curves.png", dpi=180)
    plt.close()

    best_name = pd.DataFrame(test_rows).sort_values("test_roc_auc", ascending=False).iloc[0]["model"]
    best_estimator = clone(next(m.estimator for m in models if m.name == best_name))
    best_estimator.fit(X_train, y_train)
    pred = best_estimator.predict(X_test)
    disp = ConfusionMatrixDisplay.from_predictions(y_test, pred, display_labels=["Normal", "Anormal"], cmap="Blues")
    disp.ax_.set_title(f"Best test ROC-AUC model: {best_name}")
    plt.tight_layout()
    plt.savefig(FIGURES / "best_model_confusion_matrix.png", dpi=180)
    plt.close()


def mutual_information_and_clustering(clean: pd.DataFrame) -> None:
    X, y, numeric_features, categorical_features = get_features(clean)
    dense_pre = make_preprocessor(numeric_features, categorical_features, dense=True)
    X_encoded = dense_pre.fit_transform(X)
    feature_names = dense_pre.get_feature_names_out()
    mi = mutual_info_classif(X_encoded, y, random_state=RANDOM_STATE, discrete_features=False)
    pd.DataFrame({"feature": feature_names, "mutual_information": mi}).sort_values(
        "mutual_information", ascending=False
    ).to_csv(TABLES / "mutual_information_feature_ranking.csv", index=False)

    top_mi = pd.read_csv(TABLES / "mutual_information_feature_ranking.csv").head(20)
    plt.figure(figsize=(9, 7))
    sns.barplot(data=top_mi, y="feature", x="mutual_information", color="#52796f")
    plt.title("Top 20 features by mutual information")
    plt.tight_layout()
    plt.savefig(FIGURES / "mutual_information_top20.png", dpi=180)
    plt.close()

    sample_n = min(7000, X_encoded.shape[0])
    rng = np.random.default_rng(RANDOM_STATE)
    idx = rng.choice(X_encoded.shape[0], size=sample_n, replace=False)
    cluster_rows = []
    for k in range(2, 7):
        km = KMeans(n_clusters=k, n_init=20, random_state=RANDOM_STATE)
        labels = km.fit_predict(X_encoded[idx])
        sil = silhouette_score(X_encoded[idx], labels)
        cluster_rows.append({"k": k, "silhouette": sil})
    clusters = pd.DataFrame(cluster_rows)
    clusters.to_csv(TABLES / "clustering_silhouette_scores.csv", index=False)

    best_k = int(clusters.sort_values("silhouette", ascending=False).iloc[0]["k"])
    km = KMeans(n_clusters=best_k, n_init=20, random_state=RANDOM_STATE)
    labels_all = km.fit_predict(X_encoded)
    cluster_profile = pd.crosstab(labels_all, y, normalize="index")
    cluster_profile.columns = ["normal_rate", "anormal_rate"]
    cluster_profile["count"] = pd.Series(labels_all).value_counts().sort_index().values
    cluster_profile.to_csv(TABLES / "cluster_profiles_vs_target.csv")

    plt.figure(figsize=(6, 4))
    sns.lineplot(data=clusters, x="k", y="silhouette", marker="o")
    plt.title("K-means silhouette by number of clusters")
    plt.tight_layout()
    plt.savefig(FIGURES / "clustering_silhouette.png", dpi=180)
    plt.close()


def main() -> None:
    raw = load_raw()
    clean, issues = prepare_data(raw)
    write_core_tables(raw, clean, issues)
    save_plots(raw, clean)
    bivariate_tables(clean)
    mutual_information_and_clustering(clean)
    evaluate_models(clean)
    clean.to_csv(CLEANED_CSV, index=False)


if __name__ == "__main__":
    main()
