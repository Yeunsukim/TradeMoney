"""자동 모의투자 — 프로그램이 자기 신호대로 가상의 1,000만 원을 굴려 실제로 돈을 버는지 검증.

규칙 (사람이 그대로 따라 할 수 있는 단순한 규칙):
- 사기: '오늘의 추천' 중 상태가 '매수'인 종목, 한 종목당 자산의 10%, 최대 10종목
- 팔기: 손절가 닿으면 전량 / 1차 목표가 닿으면 절반 팔고 남은 손절가를 산 값으로 올림
        / 2차 목표가 닿으면 나머지 / 상태가 '매도'로 바뀌면 전량 / 30거래일 지나면 전량
- 수수료·세금: 살 때 0.015%, 팔 때 0.2% (증권거래세 포함 대략치)
- 아침(장 시작 전) 실행에는 사고팔지 않음 (새 가격이 없으므로)
"""
import pandas as pd

from config import HISTORY_DIR
from util import load_json, save_json

PATH = HISTORY_DIR / "paper.json"
START_CASH = 10_000_000
SLOT = 0.10
MAX_POS = 10
BUY_FEE, SELL_FEE = 0.00015, 0.002
MAX_HOLD = 30


def _new():
    return {"cash": START_CASH, "positions": {}, "trades": [], "equity": [], "start": None}


def _sell(acct, code, qty, price, date, reason):
    p = acct["positions"][code]
    qty = min(qty, p["qty"])
    if qty <= 0:
        return
    amt = qty * price * (1 - SELL_FEE)
    acct["cash"] += amt
    pnl = (price * (1 - SELL_FEE) - p["avg"] * (1 + BUY_FEE)) * qty
    acct["trades"].append({"date": date, "code": code, "name": p["name"], "side": "매도", "qty": qty,
                           "price": price, "pnl": round(pnl), "ret": round((price / p["avg"] - 1) * 100, 2),
                           "reason": reason})
    p["qty"] -= qty
    if p["qty"] <= 0:
        del acct["positions"][code]


def step(today: str, session: str, rows: dict, picks: list, loader, kospi: pd.DataFrame | None) -> dict:
    acct = load_json(PATH) or _new()
    if acct["start"] is None:
        acct["start"] = today
    trade_now = not session.startswith("아침")

    if trade_now:
        # 1) 가지고 있는 종목 팔기 점검
        for code in list(acct["positions"]):
            p = acct["positions"][code]
            d = rows[code]["d"] if code in rows else loader(code)
            if d is None or len(d) == 0:
                continue
            bar = d.iloc[-1]
            bar_date = d.index[-1].strftime("%Y-%m-%d")
            if bar_date <= p["bought_bar"]:
                continue                      # 산 날 봉으로는 판단하지 않음
            lo, hi, op, cl = float(bar["Low"]), float(bar["High"]), float(bar["Open"]), float(bar["Close"])
            held = len(d[d.index > pd.Timestamp(p["bought_bar"])])
            if lo <= p["stop"]:
                _sell(acct, code, p["qty"], min(op, p["stop"]), today, "손절가 이탈" if not p["half"] else "본전 손절")
                continue
            if hi >= p["target2"]:
                _sell(acct, code, p["qty"], max(op, p["target2"]), today, "2차 목표가 도달")
                continue
            if hi >= p["target1"] and not p["half"]:
                _sell(acct, code, p["qty"] // 2, max(op, p["target1"]), today, "1차 목표가 도달(절반)")
                if code in acct["positions"]:
                    acct["positions"][code]["half"] = True
                    acct["positions"][code]["stop"] = p["avg"]
                continue
            st = rows.get(code, {}).get("state", {}).get("code")
            if st == "sell":
                _sell(acct, code, p["qty"], cl, today, "매도 신호")
                continue
            if held >= MAX_HOLD:
                _sell(acct, code, p["qty"], cl, today, f"{MAX_HOLD}거래일 보유 만료")
                continue
            p["last"] = cl

        # 2) 새로 사기
        equity = acct["cash"] + sum(p["qty"] * p.get("last", p["avg"]) for p in acct["positions"].values())
        for r in picks:
            if r["state"]["code"] != "buy" or r["code"] in acct["positions"] or len(acct["positions"]) >= MAX_POS:
                continue
            if any(t["code"] == r["code"] and t["date"] == today for t in acct["trades"]):
                continue                      # 오늘 판 종목은 다시 사지 않음
            price = r["close"]
            budget = min(acct["cash"], equity * SLOT)
            qty = int(budget // (price * (1 + BUY_FEE)))
            if qty <= 0:
                continue
            acct["cash"] -= qty * price * (1 + BUY_FEE)
            acct["positions"][r["code"]] = {"name": r["name"], "qty": qty, "avg": price, "last": price,
                                           "stop": r["lv"]["stop"], "target1": r["lv"]["target1"],
                                           "target2": r["lv"]["target2"], "half": False, "date": today,
                                           "bought_bar": r["bar_date"], "basis": r["lv"]["basis"]}
            acct["trades"].append({"date": today, "code": r["code"], "name": r["name"], "side": "매수", "qty": qty,
                                   "price": price, "reason": r["lv"]["basis"]})

    # 3) 평가
    for code, p in acct["positions"].items():
        if code in rows:
            p["last"] = rows[code]["close"]
    stock_val = sum(p["qty"] * p.get("last", p["avg"]) for p in acct["positions"].values())
    equity = acct["cash"] + stock_val
    kclose = float(kospi["Close"].iloc[-1]) if kospi is not None and len(kospi) else None
    acct["equity"] = [e for e in acct["equity"] if e["date"] != today] + [
        {"date": today, "equity": round(equity), "kospi": kclose}]
    save_json(PATH, acct)

    sells = [t for t in acct["trades"] if t["side"] == "매도"]
    wins = [t for t in sells if t["pnl"] > 0]
    k0 = next((e["kospi"] for e in acct["equity"] if e.get("kospi")), None)
    return {
        "start": acct["start"], "start_cash": START_CASH, "cash": round(acct["cash"]),
        "equity": round(equity), "ret": round((equity / START_CASH - 1) * 100, 2),
        "kospi_ret": round((kclose / k0 - 1) * 100, 2) if (k0 and kclose) else None,
        "n_sells": len(sells), "win_rate": round(len(wins) / len(sells) * 100, 1) if sells else None,
        "realized": round(sum(t["pnl"] for t in sells)),
        "positions": [{"code": c, **p, "eval": round(p["qty"] * p.get("last", p["avg"])),
                       "ret": round((p.get("last", p["avg"]) / p["avg"] - 1) * 100, 2)}
                      for c, p in acct["positions"].items()],
        "trades": acct["trades"][-60:][::-1],
        "equity_curve": acct["equity"][-250:],
        "rules": __doc__.split("규칙", 1)[1].strip(),
    }
