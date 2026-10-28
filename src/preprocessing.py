"""Carregamento, limpeza e construção de features (secções 1–2 do relatório)."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# paths and constants
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW_XLSX = DATA / "UCMF_original.xlsx"
RAW_XLS = DATA / "UCMF_original.xls"
CLEANED_PKL = DATA / "UCMF_cleaned.pkl"  # usado pelos notebooks (preserva tipos)
CLEANED_CSV = DATA / "UCMF_cleaned.csv"  # cópia legível
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
TABLES = RESULTS / "tables"

RANDOM_STATE = 42

# Limites de plausibilidade usados na limpeza: fora do intervalo -> missing.
# Não são intervalos clínicos de normalidade nem vêm de uma referência publicada;
# são escolhas nossas, deliberadamente largas, para apanhar só erros de registo
# ou de unidades sem cortar valores extremos reais (que ficam como outliers).
AGE_RANGE = (0, 19)              # anos; população do estudo definida no enunciado (0–19)
BMI_RANGE = (5, 80)              # kg/m²
SBP_RANGE = (50, 250)            # mmHg, PA sistólica
DBP_RANGE = (30, 150)            # mmHg, PA diastólica
PULSE_PRESSURE_RANGE = (5, 140)  # mmHg, sistólica − diastólica
HR_RANGE = (40, 240)             # bpm, frequência cardíaca

# Tolerâncias das verificações de consistência do quality_report (também escolhas nossas).
AGE_MISMATCH_TOLERANCE = 0.25    # anos (3 meses) entre IDADE e Atendimento − DN
BMI_MISMATCH_TOLERANCE = 2       # kg/m² entre IMC original e IMC recalculado

for _d in (DATA, FIGURES, TABLES):
    _d.mkdir(parents=True, exist_ok=True)

# Colunas usadas ao longo da análise
NUMERIC_COLS = ["age_years", "weight_kg", "height_cm", "bmi_calc", "sbp", "dbp", "pulse_pressure", "fc_num"]
CATEGORICAL_COLS = [
    "sex", "pulses", "ppa_clean", "b2_clean", "murmur", "hda1_clean",
    "reason1", "reason2", "insurance", "age_band", "bmi_band",
]


# ---------------------------------------------------------------------------
# Text Helpers
# ---------------------------------------------------------------------------
def slugify(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()


def strip_accents(value: object) -> object:
    if pd.isna(value):
        return np.nan
    text = str(value).strip()
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text)


def norm_category(value: object) -> str:
    """Normaliza uma categoria; vazio/NaN passa a 'Missing' (o missing pode ter significado)."""
    if pd.isna(value):
        return "Missing"
    text = str(strip_accents(value)).strip()
    return text.title() if text else "Missing"


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def load_raw() -> pd.DataFrame:
    """Lê o Excel original (folha UCMF_CORRIGIDO)."""
    source = RAW_XLSX if RAW_XLSX.exists() else RAW_XLS
    engine = "openpyxl" if source.suffix == ".xlsx" else "xlrd"
    df = pd.read_excel(source, sheet_name="UCMF_CORRIGIDO", engine=engine)
    df.columns = [slugify(c) for c in df.columns]
    return df


def save_clean(df: pd.DataFrame) -> None:
    """Grava o dataset limpo (pickle para os notebooks, CSV para consulta)."""
    df.to_pickle(CLEANED_PKL)
    df.to_csv(CLEANED_CSV, index=False)


def load_clean() -> pd.DataFrame:
    """Lê o dataset limpo gravado pelo notebook 02."""
    return pd.read_pickle(CLEANED_PKL)


def parse_dates(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, dayfirst=True, errors="coerce")


def to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def positive(series: pd.Series) -> pd.Series:
    """Valores <= 0 -> missing."""
    return series.where(series > 0)


def age_from_dates(df: pd.DataFrame) -> pd.Series:
    """Idade em anos calculada como Atendimento − DN."""
    return (parse_dates(df["atendimento"]) - parse_dates(df["dn"])).dt.days / 365.25


def compute_bmi(weight_kg: pd.Series, height_cm: pd.Series) -> pd.Series:
    """IMC = peso / altura²; fora de BMI_RANGE -> missing."""
    bmi = weight_kg / (height_cm / 100) ** 2
    return bmi.where(bmi.between(*BMI_RANGE))


# ---------------------------------------------------------------------------
# Cleaning of individual values
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Features derivadas (intervalos pediátricos)
# ---------------------------------------------------------------------------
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
    # TODO: substituir por percentis/z-scores da OMS por idade e sexo (exigido no enunciado).
    if pd.isna(age) or pd.isna(bmi):
        return "Missing"
    age, bmi = float(age), float(bmi)
    if age < 2:
        return "Under_2_not_classified"
    if age < 18:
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


# Percentis 90/95 de PA (sist90, sist95, diast90, diast95) para o percentil 50 de altura,
# da tabela de referência fornecida (os valores coincidem com o Fourth Report, NHBPEP 2004 — confirmar).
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
    """Categoria de PA aproximada (assume altura no percentil 50); serve para validar a PPA, não é feature."""
    age, sex, sbp, dbp = row["age_years"], row["sex"], row["sbp"], row["dbp"]
    if pd.isna(age) or pd.isna(sbp) or pd.isna(dbp) or sex not in BP_90_95_50H:
        return "Missing"
    age_int = max(1, min(17, int(round(age))))
    sbp90, sbp95, dbp90, dbp95 = BP_90_95_50H[sex][age_int]
    if sbp >= sbp95 or dbp >= dbp95:
        return "Hypertension_range"
    if sbp >= sbp90 or dbp >= dbp90:
        return "Elevated_range"
    return "Below_90th"


# ---------------------------------------------------------------------------
# Cleaning steps
# ---------------------------------------------------------------------------
def clean_target_column(df: pd.DataFrame) -> pd.DataFrame:
    df["target"] = df["normal_x_anormal"].map(clean_target)
    df["target_binary"] = df["target"].map({"Normal": 0, "Anormal": 1})
    return df


def repair_age(df: pd.DataFrame) -> pd.DataFrame:
    """Idade a partir de DN/Atendimento; se inválida, usa IDADE registada (0–19)."""
    df["visit_date"] = parse_dates(df["atendimento"])
    df["birth_date"] = parse_dates(df["dn"])
    df["reported_age"] = to_numeric(df["idade"])
    df["computed_age"] = age_from_dates(df)
    computed_ok = df["computed_age"].between(*AGE_RANGE)
    reported_ok = df["reported_age"].between(*AGE_RANGE)
    df["age_years"] = np.where(computed_ok, df["computed_age"], np.where(reported_ok, df["reported_age"], np.nan))
    return df


def clean_anthropometry(df: pd.DataFrame) -> pd.DataFrame:
    """Peso/altura <= 0 -> missing; IMC recalculado; IMC fora de BMI_RANGE -> missing."""
    df["weight_kg"] = positive(to_numeric(df["peso"]))
    df["height_cm"] = positive(to_numeric(df["altura"]))
    df["bmi_original"] = to_numeric(df["imc"])
    df["bmi_calc"] = compute_bmi(df["weight_kg"], df["height_cm"])
    return df


def clean_vitals(df: pd.DataFrame) -> pd.DataFrame:
    """PA e FC fora de intervalos fisiológicos -> missing; cria pressão de pulso."""
    sbp, dbp = to_numeric(df["pa_sistolica"]), to_numeric(df["pa_diastolica"])
    df["sbp"] = sbp.where(sbp.between(*SBP_RANGE))
    df["dbp"] = dbp.where(dbp.between(*DBP_RANGE))
    pulse_pressure = df["sbp"] - df["dbp"]
    df["pulse_pressure"] = pulse_pressure.where(pulse_pressure.between(*PULSE_PRESSURE_RANGE))
    fc = to_numeric(df["fc"])
    df["fc_num"] = fc.where(fc.between(*HR_RANGE))
    return df


def clean_categoricals(df: pd.DataFrame) -> pd.DataFrame:
    df["sex"] = df["sexo"].map(clean_sex)
    df["pulses"] = df["pulsos"].map(norm_category)
    df["ppa_clean"] = df["ppa"].map(norm_category)
    df["b2_clean"] = df["b2"].map(norm_category)
    df["murmur"] = df["sopro"].map(norm_category)
    df["hda1_clean"] = df["hda_1"].map(norm_category)
    df["reason1"] = df["motivo1"].map(norm_category)
    df["reason2"] = df["motivo2"].map(norm_category)
    # Categorias raras agrupadas só no OneHotEncoder (min_frequency), dentro do pipeline.
    df["insurance"] = df["convenio"].map(norm_category)
    return df


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    df["age_band"] = df["age_years"].map(age_band)
    df["bmi_band"] = [bmi_band(a, b) for a, b in zip(df["age_years"], df["bmi_calc"])]
    return df


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    """Aplica todos os passos de limpeza por ordem."""
    df = raw.copy()
    for step in (clean_target_column, repair_age, clean_anthropometry, clean_vitals,
                 clean_categoricals, add_derived_features):
        df = step(df)
    return df


# ---------------------------------------------------------------------------
# Relatórios de qualidade (tabelas para o relatório)
# ---------------------------------------------------------------------------
def quality_report(raw: pd.DataFrame) -> pd.DataFrame:
    """Lista de problemas encontrados nos dados brutos, com contagens (sem correr a limpeza)."""
    target = raw["normal_x_anormal"]
    reported_age, computed_age = to_numeric(raw["idade"]), age_from_dates(raw)
    weight, height = to_numeric(raw["peso"]), to_numeric(raw["altura"])
    bmi_calc = compute_bmi(positive(weight), positive(height))
    rows = [
        ("Missing target", target.isna().sum()),
        ("Target labels not mappable to Normal/Anormal", (target.notna() & target.map(clean_target).isna()).sum()),
        ("Nonstandard target labels needing normalization",
         (target.notna() & ~target.astype("string").isin(["Normal", "Anormal"])).sum()),
        
        ("Missing visit date", raw["atendimento"].isna().sum()),
        ("Missing birth date", raw["dn"].isna().sum()),
        ("Birth date after visit date", (computed_age < 0).sum()),
        ("Negative reported age", (reported_age < 0).sum()),
        ("Reported age > 19", (reported_age > AGE_RANGE[1]).sum()),
        ("Non-numeric reported age (e.g. #VALUE!)", (raw["idade"].notna() & reported_age.isna()).sum()),
        ("Unparseable visit or birth date",
                 (raw["atendimento"].notna() & raw["dn"].notna() & computed_age.isna()).sum()),
        
        ("Height between 0 and 3 (likely in metres)", height.between(0, 3, inclusive="neither").sum()),
        ("Zero or negative raw weight", (weight <= 0).sum()),
        ("Zero or negative raw height", (height <= 0).sum()),
        ("Invalid cleaned BMI", bmi_calc.isna().sum()),
        (f"Rows with original BMI differing from recalculated BMI by > {BMI_MISMATCH_TOLERANCE}",
                 ((to_numeric(raw["imc"]) - bmi_calc).abs() > BMI_MISMATCH_TOLERANCE).sum()),
        
        ("Missing or invalid systolic BP", (~to_numeric(raw["pa_sistolica"]).between(*SBP_RANGE)).sum()),
        ("Missing or invalid diastolic BP", (~to_numeric(raw["pa_diastolica"]).between(*DBP_RANGE)).sum()),
        ("Diastolic BP > systolic BP", (to_numeric(raw["pa_diastolica"]) > to_numeric(raw["pa_sistolica"])).sum()),
        ("Missing or invalid heart rate", (~to_numeric(raw["fc"]).between(*HR_RANGE)).sum()),
        ("Non-numeric heart rate", (raw["fc"].notna() & to_numeric(raw["fc"]).isna()).sum()),
                ("PPA 'Não Calculado' or '#VALUE!'", raw["ppa"].isin(["Não Calculado", "#VALUE!"]).sum()),
       
        ("Exact duplicate rows", raw.duplicated().sum()),
        ("Duplicate IDs", raw["id"].duplicated().sum()),
    ]
    issues = pd.DataFrame(rows, columns=["problem", "count"])
    issues["percent_of_rows"] = issues["count"] * 100 / len(raw)
    return issues
