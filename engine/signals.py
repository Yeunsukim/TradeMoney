"""매매 시점 — 매수 구간, 손절가, 1·2차 목표가, 지금 상태(매수/관망/매도)와 매도 규칙."""
import numpy as np
import pandas as pd

from util import won


def _swing_highs(d: pd.DataFrame, above: float, bars: int = 160, w: int = 5) -> list:
    """현재가보다 위에 있는 과거 고점들(저항선), 가까운 순."""
    h = d["High"].to_numpy()[-bars:]
    n = len(h)
    out = []
    for i in range(w, n - w):
        if h[i] == h[i - w:i + w + 1].max() and h[i] > above:
            out.append(float(h[i]))
    out = sorted(set(out))
    merged = []
    for x in out:                       # 3% 안쪽으로 붙은 고점은 하나로
        if not merged or x > merged[-1] * 1.03:
            merged.append(x)
    return merged


def levels(d: pd.DataFrame, chart: dict) -> dict:
    r = d.iloc[-1]
    close, atr = float(r["Close"]), float(r["atr"])
    ma20 = float(r["ma20"])
    db = next((p for p in chart["patterns"] if p["key"] == "double_bottom"), None)
    pb = next((p for p in chart["patterns"] if p["key"] == "pullback"), None)
    basis = "일반"

    if db and db["stage"] in ("early", "forming"):
        basis = "쌍바닥 초기" if db["stage"] == "early" else "쌍바닥(반등 중)"
        bottom, neck = db["bottom"], db["neck"]
        # 매수 구간 = 두 번째 바닥 근처 (바닥~넥라인 사이 아래쪽 35%까지)
        buy_low, buy_high = min(bottom * 1.01, close), bottom + (neck - bottom) * 0.35
        stop = bottom * 0.97
        target1, target2 = neck, neck + (neck - bottom)
    elif db and db["stage"] == "breakout":
        basis = "쌍바닥(돌파)"
        bottom, neck = db["bottom"], db["neck"]
        buy_low, buy_high = min(neck * 0.99, close), neck * 1.02   # 넥라인 근처 되돌림에서 사기
        stop = max(bottom * 0.98, neck * 0.94)
        height = neck - bottom
        # 교과서 목표: 넥라인 + 바닥 깊이, 2차는 그 1.6배
        target1, target2 = neck + height, neck + height * 1.6
    else:
        if pb:
            basis = "눌림목"
            buy_low, buy_high = ma20 * 0.99, min(ma20 * 1.03, close * 1.01)
        else:
            buy_low = max(close - atr, float(d["Low"].iloc[-5:].min()))
            buy_high = close
        low20 = float(d["Low"].iloc[-20:].min())
        stop = max(low20 * 0.98, close - 2.5 * atr)
        res = _swing_highs(d, close * 1.02)
        risk = max(close - stop, atr)
        target1 = res[0] if res else close + 2 * risk
        target2 = res[1] if len(res) > 1 else max(target1 * 1.05, close + 3 * risk)

    # 순서 바로잡기: 손절 < 매수하단 ≤ 매수상단 < 1차 < 2차
    buy_high = max(buy_high, buy_low)
    if stop >= buy_low:
        stop = buy_low - atr
    if target1 <= buy_high * 1.02:
        target1 = buy_high + 2 * (buy_high - stop)
    if target2 <= target1 * 1.02:
        target2 = target1 + (target1 - stop) * 0.5
    entry = min(close, buy_high)
    rr = (target1 - entry) / max(entry - stop, 1e-9)
    # %는 '실제로 살 가격'(지금가와 매수 상단 중 낮은 값) 기준
    return {
        "basis": basis,
        "buy_low": won(buy_low), "buy_high": won(buy_high), "stop": won(stop),
        "target1": won(target1), "target2": won(target2), "rr": round(rr, 2),
        "entry": won(entry),
        "stop_pct": round((stop / entry - 1) * 100, 1),
        "t1_pct": round((target1 / entry - 1) * 100, 1),
        "t2_pct": round((target2 / entry - 1) * 100, 1),
        "neck": won(db["neck"]) if db else None,
    }


def state(d: pd.DataFrame, chart: dict, lv: dict) -> dict:
    """지금 사야 하나, 기다려야 하나, 팔아야 하나."""
    r = d.iloc[-1]
    close = float(r["Close"])
    neg = {x["key"] for x in chart["negatives"]}
    rsi = float(r["rsi"]) if not np.isnan(r["rsi"]) else 50
    below20 = close < r["ma20"]
    # 쌍바닥 초기(두 번째 바닥 확인 중)는 원래 하락 추세 안쪽이라 '역배열·데드크로스'로 매도 처리하지 않는다.
    early_db = any(p["key"] == "double_bottom" and p.get("stage") == "early" for p in chart["patterns"])

    if rsi > 80:
        return {"code": "sell", "label": "매도", "why": "과열이라 차익 실현 구간"}
    if not early_db and (("dead_cross" in neg and below20) or ("reverse" in neg and below20)):
        return {"code": "sell", "label": "매도", "why": "단기 추세가 꺾여 20일선 아래"}
    in_zone = close <= lv["buy_high"] * 1.02
    ok_cross = early_db or "dead_cross" not in neg
    if chart["score"] >= 55 and ok_cross and rsi < 75 and lv["rr"] >= 1.3:
        if in_zone and lv["stop_pct"] >= -10:
            why = (f"쌍바닥 두 번째 바닥 자리 — 바닥({lv['stop']:,}원 위)을 지키면 반등, 이탈하면 손절 (기대수익/위험 {lv['rr']:.1f}배)"
                   if early_db else f"{lv['basis']} 매수 구간 안 (기대수익/위험 {lv['rr']:.1f}배)")
            return {"code": "buy", "label": "매수", "why": why}
        if in_zone:
            return {"code": "wait", "label": "관망", "why": f"손절 폭이 {lv['stop_pct']}%로 커서 비중을 줄이거나 기다리기"}
        if lv.get("neck") and lv["basis"].startswith(("쌍바닥(반등", "쌍바닥 초기")):
            return {"code": "wait", "label": "관망",
                    "why": f"두 번째 바닥에서 이미 올라옴 — {lv['buy_high']:,}원 아래로 눌리거나 넥라인 {lv['neck']:,}원 돌파 확인 시 매수"}
        return {"code": "wait", "label": "관망",
                "why": f"모양은 좋지만 지금가가 매수 구간보다 위 — {lv['buy_high']:,}원 아래로 내려오면 매수"}
    if lv["rr"] < 1.3:
        return {"code": "wait", "label": "관망", "why": "목표가까지 남은 폭이 손절 폭에 비해 작음"}
    return {"code": "wait", "label": "관망", "why": "뚜렷한 매수 신호가 아직 없음"}


def risks(d: pd.DataFrame, chart: dict, lv: dict, fund: dict, ind_avg: dict) -> list:
    """약점·위험 요인 — 좋은 점만 말하지 않기 위해 항상 같이 보여 준다."""
    r = d.iloc[-1]
    close = float(r["Close"])
    out = [x["name"] for x in chart["negatives"]]
    db = next((p for p in chart["patterns"] if p["key"] == "double_bottom"), None)
    if db and db["stage"] in ("early", "forming"):
        out.append(f"넥라인 {int(db['neck']):,}원을 아직 못 넘음 — 다시 바닥을 깨면 쌍바닥 실패")
    chg20 = close / float(d["Close"].iloc[-21]) - 1 if len(d) > 21 else 0
    if chg20 > 0.30:
        out.append(f"최근 20일 {chg20*100:.0f}% 급등 — 뒤늦게 따라 사는 자리일 수 있음")
    # 장중에는 오늘 거래량이 덜 쌓였으므로 최근 3일 평균으로 판단
    vol3 = float(d["Volume"].iloc[-3:].mean())
    if close > float(d["Close"].iloc[-4]) and vol3 < float(d["vol_ma20"].iloc[-4]) * 0.7:
        out.append("거래량 없는 반등 — 힘이 약할 수 있음")
    if lv["rr"] < 1.5:
        out.append(f"기대수익/위험 비율 {lv['rr']:.1f}배로 낮음")
    if lv["stop_pct"] < -10:
        out.append(f"손절 폭이 {lv['stop_pct']}%로 큼")
    per, pbr = fund.get("per"), fund.get("pbr")
    iper = (ind_avg or {}).get("per")
    if per is None or per <= 0:
        out.append("적자 기업 — 기업가치로 받쳐 주지 못함")
    elif iper and per > iper * 1.5:
        out.append(f"PER {per:.1f}배로 업종 평균({iper:.1f}배)보다 비쌈")
    if pbr and pbr > 4:
        out.append(f"PBR {pbr:.1f}배 — 자산 대비 고평가")
    if fund.get("debt_ratio") and fund["debt_ratio"] > 200:
        out.append(f"부채비율 {fund['debt_ratio']:.0f}%")
    g = fund.get("op_growth")
    if g is not None and g < -20:
        out.append(f"작년 영업이익 {g:.0f}% 감소")
    if fund.get("high52") and close > fund["high52"] * 0.97:
        out.append("52주 최고가 근처 — 매물 부담")
    amount = float((d["Close"].iloc[-6:-1] * d["Volume"].iloc[-6:-1]).mean())   # 직전 5일 평균 거래대금
    if amount < 30e8:
        out.append("거래대금이 적어 사고팔기 불리할 수 있음")
    return out


def sell_rules(lv: dict) -> list:
    """'매수가 기준' 매도 규칙 (%는 매수 상단·지금가 중 낮은 가격에서 샀다고 볼 때)."""
    return [
        f"{lv['target1']:,}원(+{lv['t1_pct']}%) 도달하면 절반 팔기 (1차 익절)",
        f"{lv['target2']:,}원(+{lv['t2_pct']}%) 도달하면 나머지 팔기 (2차 익절)",
        f"종가가 {lv['stop']:,}원({lv['stop_pct']}%) 아래로 끝나면 모두 팔기 (손절)",
        "5일선이 20일선 아래로 꺾이면(데드크로스) 비중 줄이기",
    ]
