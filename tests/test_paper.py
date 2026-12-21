"""자동 모의투자 검사 — 사고, 목표가 절반 익절, 손절이 규칙대로 되는지."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))

import paper  # noqa: E402


def bars(rows):
    idx = pd.to_datetime([r[0] for r in rows])
    return pd.DataFrame([r[1:] for r in rows], index=idx, columns=["Open", "High", "Low", "Close", "Volume"])


def pick(close, bar_date):
    return {"code": "000001", "name": "시험", "close": close, "bar_date": bar_date,
            "state": {"code": "buy", "label": "매수"},
            "lv": {"stop": 90, "target1": 120, "target2": 140, "basis": "시험"}}


def test_buy_half_then_breakeven_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "PATH", tmp_path / "paper.json")
    d1 = bars([("2026-12-01", 100, 101, 99, 100, 1)])
    out = paper.step("2026-12-01", "장 마감 후", {"000001": {"d": d1, "close": 100, "state": {"code": "buy"}}},
                     [pick(100, "2026-12-01")], lambda c: None, None)
    assert len(out["positions"]) == 1
    qty = out["positions"][0]["qty"]
    assert qty == 9998   # 1,000만 원의 10% ÷ (100원 + 수수료 0.015%) = 9,998.5 → 9,998주

    # 다음 날 1차 목표가(120) 닿음 → 절반 팔고 손절을 산 값(100)으로
    d2 = bars([("2026-12-01", 100, 101, 99, 100, 1), ("2026-12-02", 110, 121, 109, 118, 1)])
    out = paper.step("2026-12-02", "장 마감 후", {"000001": {"d": d2, "close": 118, "state": {"code": "wait"}}},
                     [], lambda c: None, None)
    pos = out["positions"][0]
    assert pos["qty"] == qty - qty // 2 and pos["half"] and pos["stop"] == 100

    # 그다음 날 산 값 아래로 → 본전 손절로 전부 정리
    d3 = bars(list(d2.reset_index().itertuples(index=False, name=None)) + [("2026-12-03", 105, 106, 98, 99, 1)])
    out = paper.step("2026-12-03", "장 마감 후", {"000001": {"d": d3, "close": 99, "state": {"code": "wait"}}},
                     [], lambda c: None, None)
    assert out["positions"] == []
    assert out["n_sells"] == 2 and out["realized"] > 0


def test_no_trading_in_morning(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "PATH", tmp_path / "paper.json")
    d1 = bars([("2026-12-01", 100, 101, 99, 100, 1)])
    out = paper.step("2026-12-02", "아침(장 시작 전)", {"000001": {"d": d1, "close": 100, "state": {"code": "buy"}}},
                     [pick(100, "2026-12-01")], lambda c: None, None)
    assert out["positions"] == []
