"""기업가치 지표 — 네이버 금융에서 PER·PBR·ROE·EPS·BPS·배당·부채비율·이익 증가율을 받아 점수로."""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from util import get_json, num

BASE = "https://m.stock.naver.com/api/stock/{code}/"


def _latest(columns: dict, keys: list, prefer_actual=True):
    """연도별 값 중 가장 최근 실적값."""
    vals = [(k, num(columns.get(k, {}).get("value"))) for k in keys]
    vals = [(k, v) for k, v in vals if v is not None]
    return vals[-1][1] if vals else None


def fetch_one(code: str) -> dict:
    f = {"code": code}
    j = get_json(BASE.format(code=code) + "integration")
    if j:
        info = {t.get("code"): t.get("value") for t in j.get("totalInfos", [])}
        f["per"] = num(info.get("per"))
        f["pbr"] = num(info.get("pbr"))
        f["eps"] = num(info.get("eps"))
        f["bps"] = num(info.get("bps"))
        f["fwd_per"] = num(info.get("cnsPer"))
        f["div_yield"] = num(info.get("dividendYieldRatio"))
        f["foreign_rate"] = num(info.get("foreignRate"))
        f["high52"] = num(info.get("highPriceOf52Weeks"))
        f["low52"] = num(info.get("lowPriceOf52Weeks"))
        # 네이버 'N/A'·적자 표시는 숫자가 안 나와서 None
    a = get_json(BASE.format(code=code) + "finance/annual")
    if a:
        fi = a.get("financeInfo") or {}
        titles = fi.get("trTitleList") or []
        actual = [t["key"] for t in titles if t.get("isConsensus") == "N"]
        cons = [t["key"] for t in titles if t.get("isConsensus") == "Y"]
        rows = {r.get("title"): r.get("columns", {}) for r in fi.get("rowList", [])}

        def series(name, keys):
            c = rows.get(name, {})
            return [num(c.get(k, {}).get("value")) for k in keys]

        f["roe"] = _latest(rows.get("ROE", {}), actual)
        f["debt_ratio"] = _latest(rows.get("부채비율", {}), actual)
        f["op_margin"] = _latest(rows.get("영업이익률", {}), actual)
        op = series("영업이익", actual)
        sales = series("매출액", actual)
        f["op_growth"] = _growth(op)
        f["sales_growth"] = _growth(sales)
        if cons:
            op_c = series("영업이익", actual[-1:] + cons[:1])
            f["op_growth_fwd"] = _growth(op_c)
        f["op_profit"] = op[-1] if op else None
        f["years"] = [t.get("title") for t in titles]
    return f


def _growth(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 2 or v[-2] == 0:
        return None
    if v[-2] < 0 < v[-1]:
        return 100.0            # 흑자 전환은 크게 좋게
    if v[-2] < 0:
        return None
    return (v[-1] / v[-2] - 1) * 100


def fetch_all(codes, workers: int = 8) -> dict:
    with ThreadPoolExecutor(workers) as ex:
        return {f["code"]: f for f in ex.map(fetch_one, codes)}


def industry_medians(funds: dict, listing: pd.DataFrame) -> dict:
    """업종별 PER·PBR 중간값 (흑자 기업만). 업종에 3개 미만이면 시장 전체 중간값."""
    ind = dict(zip(listing["Code"], listing["Industry"]))
    rows = [(ind.get(c, "기타"), f.get("per"), f.get("pbr")) for c, f in funds.items()]
    df = pd.DataFrame(rows, columns=["ind", "per", "pbr"])
    df = df[(df["per"] > 0) & (df["per"] < 300)]
    market = {"per": df["per"].median(), "pbr": df["pbr"].median()}
    out = {}
    for name, g in df.groupby("ind"):
        if len(g) >= 3:
            out[name] = {"per": g["per"].median(), "pbr": g["pbr"].median(), "n": len(g)}
    out["_market"] = market
    return out


def score(f: dict, ind_avg: dict) -> tuple:
    """기업가치 점수 0~100과 이유 목록."""
    s = 50.0
    why = []
    per, pbr, roe = f.get("per"), f.get("pbr"), f.get("roe")
    iper = (ind_avg or {}).get("per")
    if per is None or per <= 0:
        s -= 15
        why.append("적자(PER 없음)")
    else:
        if iper and per < iper * 0.7:
            s += 14
            why.append(f"PER {per:.1f}배, 업종({iper:.1f}배)보다 많이 쌈")
        elif iper and per < iper:
            s += 7
            why.append(f"PER {per:.1f}배, 업종보다 쌈")
        elif per > 100 or (iper and per > iper * 3):
            s -= 14
            why.append(f"PER {per:.0f}배로 매우 비쌈")
        elif per > 50:
            s -= 8
            why.append(f"PER {per:.0f}배로 비쌈")
    if pbr is not None:
        if pbr < 1:
            s += 10
            why.append(f"PBR {pbr:.2f}배(자산가치보다 쌈)")
        elif pbr < 1.5:
            s += 5
        elif pbr > 5:
            s -= 8
            why.append(f"PBR {pbr:.1f}배로 비쌈")
    if roe is not None:
        if roe >= 15:
            s += 12
            why.append(f"ROE {roe:.1f}%(돈 잘 범)")
        elif roe >= 10:
            s += 7
            why.append(f"ROE {roe:.1f}%")
        elif roe < 0:
            s -= 10
    dr = f.get("debt_ratio")
    if dr is not None:
        if dr > 200:
            s -= 10
            why.append(f"부채비율 {dr:.0f}%로 높음")
        elif dr < 100:
            s += 4
    fwd = f.get("op_growth_fwd") is not None
    g = f["op_growth_fwd"] if fwd else f.get("op_growth")
    when = "올해 예상 " if fwd else "작년 "
    if g is not None:
        if g >= 100:
            s += 12
            why.append(f"{when}영업이익 급증/흑자전환")
        elif g > 20:
            s += 10
            why.append(f"{when}영업이익 {g:.0f}% 증가")
        elif g > 0:
            s += 4
        else:
            s -= 6
            why.append(f"{when}영업이익 {g:.0f}% 감소")
    dy = f.get("div_yield")
    if dy is not None and dy >= 3:
        s += 5
        why.append(f"배당 {dy:.1f}%")
    return max(0.0, min(100.0, s)), why


def is_good_value(f: dict, ind_avg: dict) -> bool:
    """'기업가치 좋음' 판정 — 내 스타일 목록용."""
    per, pbr, roe = f.get("per"), f.get("pbr"), f.get("roe")
    iper = (ind_avg or {}).get("per") or 15
    if per is None or per <= 0:
        return False
    cheap = per < iper or (pbr is not None and pbr < 1.2)
    healthy = (roe is None or roe >= 5) and (f.get("debt_ratio") is None or f["debt_ratio"] < 200)
    return cheap and healthy
