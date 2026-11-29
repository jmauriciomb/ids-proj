"""Carregamento dos dados em bruto."""

import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_XLS = ROOT / "data" / "raw" / "UCMF_original.xls"

# Intervalos plausíveis (min, max): fora -> erro de registo.
RANGES = {
    "pa_sistolica": (50, 250), "pa_diastolica": (30, 150), "fc": (40, 240),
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