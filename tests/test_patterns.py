"""차트 모양 찾기·매매 시점 자동 검사 — 일부러 만든 모양으로 맞게 잡는지 확인."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))

import patterns as pt  # noqa: E402
import signals as sg  # noqa: E402


def make(closes, vols=None):
    c = np.array(closes, dtype=float)
    idx = pd.bdate_range("2026-01-02", periods=len(c))
    v = np.array(vols if vols is not None else [1_000_000] * len(c), dtype=float)
    return pd.DataFrame({"Open": c * 0.995, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": v}, index=idx)


def seg(a, b, n):
    return list(np.linspace(a, b, n + 1))[1:]


def double_bottom_prices(end):
    p = [100.0] * 60
    p += seg(100, 70, 30)      # 하락
    p += seg(70, 80, 10)       # 첫 반등 (넥라인 ≈ 80)
    p += seg(80, 71, 10)       # 두 번째 바닥
    p += seg(71, end, 6)       # 반등
    return p


def test_double_bottom_forming():
    d = pt.add_indicators(make(double_bottom_prices(76)))
    db = pt.find_double_bottom(d)
    assert db is not None
    assert db["stage"] == "forming"
    assert 69 < db["bottom"] < 72


def test_double_bottom_breakout():
    p = double_bottom_prices(78) + seg(78, 83, 3)
    d = pt.add_indicators(make(p))
    db = pt.find_double_bottom(d)
    assert db is not None and db["stage"] == "breakout"


def test_no_double_bottom_when_second_low_breaks():
    p = double_bottom_prices(73) + seg(73, 64, 5)   # 두 번째 바닥을 깨고 더 내려감
    d = pt.add_indicators(make(p))
    db = pt.find_double_bottom(d)
    assert db is None or db["bottom"] < 66


def test_no_double_bottom_in_steady_uptrend():
    d = pt.add_indicators(make(list(np.linspace(50, 100, 150))))
    assert pt.find_double_bottom(d) is None


def test_pullback():
    p = list(np.linspace(50, 100, 120)) + seg(100, 94, 5)
    v = [1_000_000] * 120 + [500_000] * 5
    d = pt.add_indicators(make(p, v))
    d.iloc[-1, d.columns.get_loc("Open")] = d["Close"].iloc[-1] * 0.99   # 마지막 날 양봉
    pb = pt.find_pullback(d)
    assert pb is not None, (d["Close"].iloc[-1], d["ma20"].iloc[-1])


def test_double_bottom_scores_high():
    d = pt.add_indicators(make(double_bottom_prices(76)))
    ch = pt.analyze(d)
    assert ch["patterns"][0]["key"] == "double_bottom"
    assert ch["score"] >= 70


def test_levels_order():
    for prices in (double_bottom_prices(76), double_bottom_prices(78) + seg(78, 83, 3),
                   list(np.linspace(50, 100, 150)), list(np.linspace(100, 50, 150))):
        d = pt.add_indicators(make(prices))
        ch = pt.analyze(d)
        lv = sg.levels(d, ch)
        assert lv["stop"] < lv["buy_low"] <= lv["buy_high"] < lv["target1"] < lv["target2"], lv
        st = sg.state(d, ch, lv)
        assert st["code"] in ("buy", "wait", "sell")


def test_downtrend_is_not_buy():
    d = pt.add_indicators(make(list(np.linspace(100, 50, 150))))
    ch = pt.analyze(d)
    lv = sg.levels(d, ch)
    assert sg.state(d, ch, lv)["code"] != "buy"
    assert any(n["key"] == "reverse" for n in ch["negatives"])


def double_bottom_at(end_after_second_low):
    """두 번째 바닥을 찍고 end 가격까지만 올라온 모양 (end가 낮을수록 '지금 바닥 자리')."""
    p = [100.0] * 60
    p += seg(100, 70, 30)
    p += seg(70, 80, 10)
    p += seg(80, 71, 10)
    p += seg(71, end_after_second_low, 3)
    return p


def test_double_bottom_early_stage_is_detected_at_the_bottom():
    # 두 번째 바닥(71)에서 막 올라온 자리 → 아직 반등 초반 = 'early'
    d = pt.add_indicators(make(double_bottom_at(72.0), [1_000_000] * 60 + [1_300_000] * 30 + [900_000] * 23))
    db = pt.find_double_bottom(d)
    assert db is not None and db["stage"] == "early" and db["early"] is True
    assert db["progress"] < 25
    ch = pt.analyze(d)
    lv = sg.levels(d, ch)
    assert lv["basis"] == "쌍바닥 초기"
    assert lv["stop"] < lv["buy_low"] <= lv["buy_high"] < lv["target1"] < lv["target2"], lv


def test_double_bottom_midway_is_not_early():
    d = pt.add_indicators(make(double_bottom_at(78.0)))
    db = pt.find_double_bottom(d)
    assert db is not None and db["stage"] == "forming" and db["early"] is False


def test_early_stage_fails_when_bottom_breaks():
    p = double_bottom_at(72.0) + seg(72, 66, 4)     # 두 번째 바닥을 깨고 내려감
    d = pt.add_indicators(make(p))
    db = pt.find_double_bottom(d)
    assert db is None or db["bottom"] < 68          # 깨진 바닥을 '쌍바닥'으로 잡으면 안 됨



def test_aligned_just_switched_is_early():
    p = list(np.linspace(100, 60, 130)) + list(np.linspace(60, 140, 60))
    d = pt.add_indicators(make(p))
    a = ((d["ma5"] > d["ma20"]) & (d["ma20"] > d["ma60"]) & (d["ma60"] > d["ma120"])).to_numpy()
    first = int(np.argmax(a))                         # 처음 정배열이 된 날
    assert a[first] and not a[first - 1]
    early = pt.find_aligned(d.iloc[:first + 3])       # 전환 3일째
    assert early is not None and early["early"] is True
    late = pt.find_aligned(d)                         # 한참 뒤
    assert late is not None and late["early"] is False


def test_aligned_absent_in_downtrend():
    d = pt.add_indicators(make(list(np.linspace(100, 50, 150))))
    assert pt.find_aligned(d) is None
