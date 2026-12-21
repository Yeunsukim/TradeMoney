"""차트 모양 찾기 — 쌍바닥, 눌림목, 골든크로스, 박스권 돌파, 거래량 급증, RSI 반등, 정배열.

입력: 일봉 표 (Open, High, Low, Close, Volume), 오래된 날짜 → 최근 순서.
"""
import numpy as np
import pandas as pd

# 차트 점수에 반영하는 비중 (쌍바닥을 가장 크게 — 사용자 선호)
PATTERN_WEIGHT = {
    "double_bottom": 0.70,
    "pullback": 0.50,
    "box_breakout": 0.45,
    "golden_cross": 0.30,
    "rsi_rebound": 0.30,
    "volume_spike": 0.20,
    "aligned": 0.20,
}


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    c = d["Close"]
    for n in (5, 20, 60, 120):
        d[f"ma{n}"] = c.rolling(n).mean()
    d["vol_ma20"] = d["Volume"].rolling(20).mean()
    delta = c.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    d["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    prev = c.shift(1)
    tr = pd.concat([d["High"] - d["Low"], (d["High"] - prev).abs(), (d["Low"] - prev).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    return d


def _local_minima(low: np.ndarray, w: int = 5, right_min: int = 2) -> list:
    """주변 w일 중 가장 낮은 날(바닥 후보). 가장 최근 쪽은 오른쪽이 right_min일만 있어도 인정."""
    n = len(low)
    idx = []
    for i in range(w, n - right_min):
        lo, hi = max(0, i - w), min(n, i + w + 1)
        if low[i] == low[lo:hi].min():
            idx.append(i)
    return idx


def find_double_bottom(d: pd.DataFrame, lookback: int = 100) -> dict | None:
    """쌍바닥: 하락 → 첫 바닥 → 반등(넥라인) → 두 번째 바닥(비슷한 높이) → 반등.

    stage = 'forming'  : 두 번째 바닥에서 반등 중 (넥라인 아직 못 넘음) — 이른 매수 자리
    stage = 'breakout' : 넥라인을 넘음 — 확인된 매수 자리
    """
    d = d.iloc[-lookback:]
    n = len(d)
    if n < 40:
        return None
    low, high, close, vol = (d[k].to_numpy() for k in ("Low", "High", "Close", "Volume"))
    mins = _local_minima(low)
    best = None
    for j in reversed(mins):                       # 가장 최근 두 번째 바닥부터
        if j < n - 25:
            break
        for i in reversed(mins):
            if i >= j - 10 or i < 5:
                continue
            l1, l2 = low[i], low[j]
            if abs(l2 - l1) / l1 > 0.04:           # 두 바닥 높이 차이 4% 이내
                continue
            if l1 > low[max(0, i - 30):i + 1].min():   # 첫 바닥은 직전 30일 중 가장 낮아야 함
                continue
            base = min(l1, l2)
            between = slice(i + 1, j)
            neck_rel = int(np.argmax(high[between])) + i + 1
            neck = high[neck_rel]
            if neck < max(l1, l2) * 1.08:          # 가운데 반등이 8% 이상이어야 의미 있음
                continue
            if low[between].min() < base * 0.98:   # 사이에 더 깊은 바닥이 있으면 아님
                continue
            pre = high[max(0, i - 60):i]
            if len(pre) == 0 or pre.max() < l1 * 1.15:   # 첫 바닥 전에 15% 이상 하락이 있어야 '바닥'
                continue
            after_low = low[j + 1:]
            if len(after_low) and after_low.min() < l2 * 0.98:  # 두 번째 바닥이 깨졌으면 무효
                continue
            last = close[-1]
            if last < l2 * 1.01:                  # 아직 반등이 안 나옴
                continue
            # 넥라인을 넘었다가 3% 넘게 다시 밀리면 '돌파 실패' → 반등 중으로 본다
            broke = (close[j + 1:] > neck).any() and last >= neck * 0.97
            if broke and last > neck * 1.15:      # 이미 너무 많이 올라감
                continue
            if broke:
                stage, strength = "breakout", 85
                if vol[-1] > np.nanmean(vol[-21:-1]) * 1.5:
                    strength += 7
            else:
                stage, strength = "forming", 72
                if vol[j] < vol[i]:                # 두 번째 바닥 거래량이 더 적으면 전형적
                    strength += 6
                if last > d["ma5"].iloc[-1]:
                    strength += 5
                # 넥라인 가까이 올라왔을수록 가산
                prog = (last - l2) / (neck - l2)
                strength += int(max(0, min(1, prog)) * 8)
            dates = d.index
            best = {
                "key": "double_bottom",
                "stage": stage,
                "name": "쌍바닥 돌파" if stage == "breakout" else "쌍바닥(두 번째 바닥 반등 중)",
                "desc": (f"첫 바닥 {int(l1):,}원, 두 번째 바닥 {int(l2):,}원, 넥라인 {int(neck):,}원"
                         + (" — 넥라인을 넘었습니다" if stage == "breakout" else " — 넥라인을 넘으면 추세 전환 확인")),
                "strength": min(strength, 98),
                "points": {
                    "b1": [dates[i].strftime("%Y-%m-%d"), float(l1)],
                    "b2": [dates[j].strftime("%Y-%m-%d"), float(l2)],
                    "neck": [dates[neck_rel].strftime("%Y-%m-%d"), float(neck)],
                },
                "neck": float(neck),
                "bottom": float(min(l1, l2)),
            }
            return best
    return best


def find_pullback(d: pd.DataFrame) -> dict | None:
    """눌림목: 상승 추세(20일선 > 60일선) 중에 20일선 근처까지 쉬었다가, 거래량이 줄어든 상태."""
    r = d.iloc[-1]
    if np.isnan(r["ma60"]) or not (r["ma20"] > r["ma60"]):
        return None
    if not (d["ma20"].iloc[-1] > d["ma20"].iloc[-6]):
        return None
    recent_high = d["High"].iloc[-20:].max()
    drop = recent_high / r["Close"] - 1
    if not (0.05 <= drop <= 0.20):
        return None
    if not (r["Close"] >= r["ma20"] * 0.97 and d["Low"].iloc[-3:].min() <= r["ma20"] * 1.03):
        return None
    if not (d["Volume"].iloc[-3:].mean() < r["vol_ma20"] * 0.85):
        return None
    strength = 65 + (10 if r["Close"] > r["Open"] else 0) + (5 if d["ma60"].iloc[-1] > d["ma60"].iloc[-6] else 0)
    return {"key": "pullback", "name": "눌림목",
            "desc": f"상승 추세 중 고점 대비 {drop*100:.0f}% 쉬고 20일선({int(r['ma20']):,}원) 지지, 거래량 감소",
            "strength": strength}


def find_golden_cross(d: pd.DataFrame) -> dict | None:
    m5, m20, m60 = d["ma5"], d["ma20"], d["ma60"]
    up = (m5 > m20) & (m5.shift(1) <= m20.shift(1))
    if up.iloc[-3:].any():
        s = 55 + (10 if m20.iloc[-1] > m60.iloc[-1] else 0)
        return {"key": "golden_cross", "name": "골든크로스(5일↗20일)", "desc": "5일선이 20일선을 위로 뚫음", "strength": s}
    up2 = (m20 > m60) & (m20.shift(1) <= m60.shift(1))
    if up2.iloc[-5:].any():
        return {"key": "golden_cross", "name": "골든크로스(20일↗60일)", "desc": "20일선이 60일선을 위로 뚫음(중기 추세 전환)", "strength": 62}
    return None


def find_box_breakout(d: pd.DataFrame) -> dict | None:
    box = d.iloc[-45:-3]
    if len(box) < 30:
        return None
    hi, lo = box["High"].max(), box["Low"].min()
    if (hi - lo) / lo > 0.18:
        return None
    r = d.iloc[-1]
    if r["Close"] > hi and r["Volume"] > d["vol_ma20"].iloc[-2] * 1.5:
        return {"key": "box_breakout", "name": "박스권 돌파",
                "desc": f"두 달 가까이 {int(lo):,}~{int(hi):,}원 사이에 갇혀 있다가 거래량 실어 돌파", "strength": 75}
    return None


def find_volume_spike(d: pd.DataFrame) -> dict | None:
    r = d.iloc[-1]
    base = d["vol_ma20"].iloc[-2]
    if base and r["Volume"] > base * 2.5 and r["Close"] > r["Open"] and r["Close"] > d["Close"].iloc[-2]:
        return {"key": "volume_spike", "name": "거래량 급증",
                "desc": f"평소의 {r['Volume']/base:.1f}배 거래량으로 양봉", "strength": 55}
    return None


def find_rsi_rebound(d: pd.DataFrame) -> dict | None:
    rsi = d["rsi"]
    if rsi.iloc[-6:-1].min() < 30 and rsi.iloc[-1] > rsi.iloc[-2] and rsi.iloc[-1] > 30:
        return {"key": "rsi_rebound", "name": "과매도 반등", "desc": f"RSI가 30 아래(많이 빠짐)에서 {rsi.iloc[-1]:.0f}로 반등", "strength": 55}
    return None


def find_aligned(d: pd.DataFrame) -> dict | None:
    r = d.iloc[-1]
    if r["ma5"] > r["ma20"] > r["ma60"] > r["ma120"]:
        return {"key": "aligned", "name": "정배열", "desc": "5·20·60·120일선이 위에서부터 차례로(상승 추세)", "strength": 50}
    return None


def negatives(d: pd.DataFrame) -> list:
    r = d.iloc[-1]
    out = []
    if r["ma5"] < r["ma20"] < r["ma60"] < r["ma120"]:
        out.append({"key": "reverse", "name": "역배열(하락 추세)", "penalty": 15})
    m5, m20 = d["ma5"], d["ma20"]
    if ((m5 < m20) & (m5.shift(1) >= m20.shift(1))).iloc[-3:].any():
        out.append({"key": "dead_cross", "name": "데드크로스(5일↘20일)", "penalty": 10})
    if r["rsi"] > 75:
        out.append({"key": "overheat", "name": f"과열(RSI {r['rsi']:.0f})", "penalty": 10})
    return out


FINDERS = [find_double_bottom, find_pullback, find_golden_cross, find_box_breakout,
           find_volume_spike, find_rsi_rebound, find_aligned]


def analyze(df: pd.DataFrame) -> dict:
    """모든 모양을 찾아 차트 점수(0~100)를 매긴다."""
    d = df if "ma20" in df.columns else add_indicators(df)
    found = []
    for f in FINDERS:
        try:
            p = f(d)
        except Exception:
            p = None
        if p:
            found.append(p)
    neg = negatives(d)
    s = 30 + sum(p["strength"] * PATTERN_WEIGHT.get(p["key"], 0.2) for p in found) - sum(x["penalty"] for x in neg)
    found.sort(key=lambda p: -p["strength"] * PATTERN_WEIGHT.get(p["key"], 0.2))
    return {"score": max(0.0, min(100.0, s)), "patterns": found, "negatives": neg}


def history_markers(d: pd.DataFrame, days: int) -> list:
    """차트에 찍을 과거 매수▲·매도▼ 신호 (5일선·20일선 교차 + 과열 꺾임 기준)."""
    m5, m20, m60, rsi = d["ma5"], d["ma20"], d["ma60"], d["rsi"]
    buy = (m5 > m20) & (m5.shift(1) <= m20.shift(1)) & (d["Close"] > m60 * 0.98)
    sell = ((m5 < m20) & (m5.shift(1) >= m20.shift(1))) | ((rsi < 72) & (rsi.shift(1) >= 72))
    out = []
    tail = d.iloc[-days:]
    for t in tail.index:
        if buy.get(t, False):
            out.append({"time": t.strftime("%Y-%m-%d"), "type": "buy"})
        elif sell.get(t, False):
            out.append({"time": t.strftime("%Y-%m-%d"), "type": "sell"})
    return out
