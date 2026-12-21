"""간밤 미국장 — 지수·종목 등락을 받고, 연결표로 한국 관련주에 미치는 영향 점수를 낸다."""
import json
from pathlib import Path

import pandas as pd
import yfinance as yf

INDEXES = {"^IXIC": "나스닥", "^GSPC": "S&P500", "^DJI": "다우", "^SOX": "필라델피아 반도체", "KRW=X": "원/달러 환율"}
MAP_PATH = Path(__file__).with_name("us_kr_map.json")


def load_map() -> list:
    return json.loads(MAP_PATH.read_text(encoding="utf-8"))


def _changes(tickers: list) -> dict:
    """{티커: (마지막 종가, 전일 대비 %, 날짜)}"""
    out = {}
    for attempt in range(3):
        need = [t for t in tickers if t not in out]
        if not need:
            break
        try:
            df = yf.download(need, period="7d", progress=False, auto_adjust=True, threads=False)["Close"]
            if isinstance(df, pd.Series):
                df = df.to_frame(need[0])
        except Exception:
            continue
        for t in need:
            if t in df.columns:
                s = df[t].dropna()
                if len(s) >= 2:
                    out[t] = (float(s.iloc[-1]), (s.iloc[-1] / s.iloc[-2] - 1) * 100, s.index[-1].strftime("%Y-%m-%d"))
    return out


def overnight(name_to_code: dict) -> dict:
    groups = load_map()
    tickers = sorted({t for g in groups for t in g["us"]} | set(INDEXES))
    ch = _changes(tickers)
    idx = [{"symbol": s, "name": n, "close": ch[s][0], "chg": ch[s][1]} for s, n in INDEXES.items() if s in ch]
    themes = []
    for g in groups:
        stocks = [{"symbol": t, "close": ch[t][0], "chg": ch[t][1]} for t in g["us"] if t in ch]
        if not stocks:
            continue
        avg = sum(s["chg"] for s in stocks) / len(stocks)
        kr = [{"name": n, "code": name_to_code[n]} for n in g["kr"] if n in name_to_code]
        themes.append({"theme": g["theme"], "avg": avg, "us": stocks, "kr": kr})
    themes.sort(key=lambda t: -t["avg"])
    date = next(iter(ch.values()))[2] if ch else None
    return {"date": date, "indexes": idx, "themes": themes}


def us_scores(ov: dict) -> dict:
    """한국 종목별 미국장 영향 점수 0~100 (관련 없으면 50 근처, 나스닥 흐름만 조금)."""
    nas = next((i["chg"] for i in ov["indexes"] if i["symbol"] == "^IXIC"), 0.0)
    base = 50 + max(-5, min(5, nas * 1.5))
    out = {}
    themes_of = {}
    for t in ov["themes"]:
        for k in t["kr"]:
            themes_of.setdefault(k["code"], []).append(t)
    for code, ts in themes_of.items():
        strongest = max(ts, key=lambda t: abs(t["avg"]))
        out[code] = (max(0, min(100, 50 + strongest["avg"] * 8)), strongest["theme"], strongest["avg"])
    return {"base": base, "by_code": out}
