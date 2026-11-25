"""Carregamento dos dados em bruto."""

import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_XLS = ROOT / "data" / "raw" / "UCMF_original.xls"


def slugify(name: str) -> str:
    """'PA SISTOLICA' -> 'pa_sistolica' (sem acentos, minúsculas, '_' entre palavras)."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()


def load_raw() -> pd.DataFrame:
    """Lê o ficheiro original .xls e normaliza os nomes das colunas."""
    df = pd.read_excel(RAW_XLS, sheet_name="UCMF_CORRIGIDO", engine="xlrd")
    df.columns = [slugify(c) for c in df.columns]
    return df
