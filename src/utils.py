"""Carregamento dos dados em bruto."""

import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_XLS = ROOT / "data" / "raw" / "UCMF_original.xls"
CDC_DIR = ROOT / "data" / "cdc"

# Intervalos plausíveis (min, max): fora -> erro de registo.
RANGES = {
    "pa_sistolica": (50, 250), "pa_diastolica": (30, 150), "fc": (40, 240),
}

# faixas etárias (ICH E11), em anos: [2, 6), [6, 12), [12, 18), [18, 20)
AGE_BINS = [2, 6, 12, 18, 20]
AGE_LABELS = ["pre-escolar", "escolar", "adolescente", "adulto jovem"]


# FC normal por idade (Nelson Textbook of Pediatrics, 20th ed., "Normal vital signs according to age")
HR_NORMAL = {      # idade mínima (anos): (FC mínima, FC máxima)
    1: (70, 110),
    3: (65, 110),
    6: (60, 95),
    12: (55, 85),
}

def slugify(name: str) -> str:
    """'PA SISTOLICA' -> 'pa_sistolica' (sem acentos, minúsculas, '_' entre palavras)."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()


def load_raw() -> pd.DataFrame:
    """Lê o ficheiro original .xls e normaliza os nomes das colunas."""
    df = pd.read_excel(RAW_XLS, sheet_name="UCMF_CORRIGIDO", engine="xlrd")
    df.columns = [slugify(c) for c in df.columns]
    return df


def parse_date(col):
    serial = pd.to_numeric(col, errors="coerce")   
    text = pd.to_datetime(col.where(serial.isna()), format="%d/%m/%y", errors="coerce")
    excel = pd.to_datetime(serial, unit="D", origin="1899-12-30")
    return text.fillna(excel)


def normalize_text(value: object) -> object:
    """Sem acentos, minúsculas, sem espaços a mais; vazio -> NaN."""
    if pd.isna(value):
        return np.nan
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text or np.nan



def load_lms(path):
    """Tabela LMS do CDC: uma linha por sexo e mês de idade (24 a 240 meses)."""
    lms = pd.read_csv(path)
    lms = lms.apply(pd.to_numeric, errors="coerce").dropna(subset=["Sex", "Agemos"])  # o bmiagerev.csv repete o cabeçalho a meio
    lms["Agemos"] = lms["Agemos"].round(1)
    return lms


def lms_params(age_years, sex, lms):
    """L, M, S de cada criança: sexo (1 = m, 2 = f) e mês de idade.

    O CDC usa o meio do mês: 24.5 = dos 24 aos 25 meses.
    """
    key = pd.DataFrame({
        "Sex": sex.map({"m": 1, "f": 2}).values,
        "Agemos": (np.floor(age_years * 12) + 0.5).round(1).values,
    })
    params = key.merge(lms, on=["Sex", "Agemos"], how="left")
    return params["L"].values, params["M"].values, params["S"].values


def cdc_modified_z(values, age_years, sex, lms):
    """Z-score modificado do CDC: distância à mediana para a idade e o sexo.

    values, age_years e sex são colunas do mesmo DataFrame; sex em "m"/"f".
    Sem sexo, idade ou valor -> NaN.
    """
    # 1. procurar o L, M, S de cada criança
    L, M, S = lms_params(age_years, sex, lms)

    # 2. distância da mediana (M) até +2 e -2 desvios-padrão, em kg / cm / IMC
    sd2_above = M * (1 + 2 * L * S) ** (1 / L) - M
    sd2_below = M - M * (1 - 2 * L * S) ** (1 / L)

    # 3. z = distância à mediana, medida em "meios" dessa distância
    x = values.values
    z = np.where(x > M, (x - M) / (sd2_above / 2), (x - M) / (sd2_below / 2))
    return pd.Series(z, index=values.index)

# ---------------------------------------------------------------------------
# Classes pediátricas: calculadas quando são precisas, não guardadas nos dados.
# Fontes: docs/intervalos_referencia.md
# ---------------------------------------------------------------------------


def age_band(age_years):
    """Faixa etária (ICH E11) de cada criança, como categoria ordenada."""
    return pd.cut(age_years, bins=AGE_BINS, right=False, labels=AGE_LABELS)


def bmi_class(bmi, age_years, sex):
    """Classe de IMC pelo percentil para a idade e o sexo (DGS 2006 / CDC).

    baixo peso < P5, normal P5-P85, excesso de peso P85-P95, obesidade >= P95.
    bmi, age_years e sex são colunas do mesmo DataFrame; sex em "m"/"f".
    """
    ref = load_lms(CDC_DIR / "bmiagerev.csv")[["Sex", "Agemos", "P5", "P85", "P95"]]
    key = pd.DataFrame({
        "Sex": sex.map({"m": 1, "f": 2}).values,
        "Agemos": (np.floor(age_years * 12) + 0.5).round(1).values,   # mês de idade, como na tabela
    })
    p = key.merge(ref, on=["Sex", "Agemos"], how="left")
    p.index = bmi.index

    # a primeira condição verdadeira dá a classe
    labels = ["baixo peso", "normal", "excesso de peso", "obesidade"]
    cls = np.select([bmi < p["P5"], bmi < p["P85"], bmi < p["P95"], bmi >= p["P95"]], labels, default=None)
    return pd.Series(pd.Categorical(cls, categories=labels, ordered=True), index=bmi.index)


def hr_class(hr, age_years):
    """FC baixa / normal / alta para a idade (Nelson)."""
    band = pd.cut(age_years, [1, 3, 6, 12, np.inf], right=False, labels=list(HR_NORMAL))
    low = band.map({a: lo for a, (lo, hi) in HR_NORMAL.items()}).astype(float)
    high = band.map({a: hi for a, (lo, hi) in HR_NORMAL.items()}).astype(float)
    cls = np.select([hr < low, hr > high], ["baixa", "alta"], "normal")
    return pd.Series(pd.Categorical(cls, categories=["baixa", "normal", "alta"], ordered=True), index=hr.index)
