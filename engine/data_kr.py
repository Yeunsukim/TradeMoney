"""한국 주식 자료 — 전 종목 목록, 종목 거르기, 일봉(하루 단위 주가) 받기."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import FinanceDataReader as fdr
import pandas as pd

from config import EXCLUDE_DEPT, HISTORY_DAYS, MIN_AMOUNT, MIN_MARCAP
from util import now_kst


def load_listing() -> pd.DataFrame:
    """코스피·코스닥 전 종목 목록 + 업종 정보."""
    df = fdr.StockListing("KRX")
    df = df[df["Market"].isin(["KOSPI", "KOSDAQ", "KOSDAQ GLOBAL"])].copy()
    df["Market"] = df["Market"].replace({"KOSDAQ GLOBAL": "KOSDAQ"})
    try:
        desc = fdr.StockListing("KRX-DESC")[["Code", "Industry", "Sector"]]
        df = df.merge(desc, on="Code", how="left")
    except Exception:
        df["Industry"] = None
        df["Sector"] = None
    df["Industry"] = df["Industry"].fillna(df["Sector"]).fillna("기타")
    return df.reset_index(drop=True)


def filter_universe(listing: pd.DataFrame) -> pd.DataFrame:
    """작은 회사·거래 적은 종목·관리종목·스팩·우선주를 뺀다."""
    df = listing.copy()
    dept = df["Dept"].fillna("")
    bad = dept.apply(lambda d: any(x in d for x in EXCLUDE_DEPT))
    df = df[~bad]
    df = df[df["Code"].str.endswith("0")]                 # 우선주 제외
    df = df[~df["Name"].str.contains("스팩|리츠|ETN", regex=True)]
    df = df[(df["Marcap"] >= MIN_MARCAP) & (df["Amount"] >= MIN_AMOUNT)]
    return df.reset_index(drop=True)


def _one_history(code: str, start: str):
    for _ in range(2):
        try:
            d = fdr.DataReader(code, start)
            if d is not None and len(d) > 0:
                d = d[["Open", "High", "Low", "Close", "Volume"]].astype(float)
                d = d[d["Close"] > 0]
                return code, d
        except Exception:
            pass
    return code, None


def load_histories(codes, days: int = HISTORY_DAYS, workers: int = 8) -> dict:
    """여러 종목의 일봉을 동시에 받아온다. {종목코드: 표}"""
    start = (now_kst() - timedelta(days=days)).strftime("%Y-%m-%d")
    out = {}
    with ThreadPoolExecutor(workers) as ex:
        for code, d in ex.map(lambda c: _one_history(c, start), codes):
            if d is not None and len(d) >= 60:
                out[code] = d
    return out


def load_index(symbol: str, days: int = HISTORY_DAYS):
    """코스피(KS11)·코스닥(KQ11) 지수."""
    start = (now_kst() - timedelta(days=days)).strftime("%Y-%m-%d")
    try:
        return fdr.DataReader(symbol, start)
    except Exception:
        return None
