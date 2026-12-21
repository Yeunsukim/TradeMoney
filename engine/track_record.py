"""성적표 — 지난 추천이 실제로 어떻게 됐는지(5일·20일 뒤 수익률, 목표가 도달/손절) 기록·계산."""
from datetime import timedelta

import pandas as pd

from config import HISTORY_DIR
from util import load_json, now_kst, save_json

PATH = HISTORY_DIR / "picks.json"
KEEP_DAYS = 200


def record(picks: list, kind: str, today: str):
    """오늘 처음 나온 추천만 기록 (하루 3번 돌아도 한 번만)."""
    recs = load_json(PATH, [])
    have = {(r["date"], r["code"], r["kind"]) for r in recs}
    for p in picks:
        key = (today, p["code"], kind)
        if key in have:
            continue
        recs.append({"date": today, "bar_date": p["bar_date"], "code": p["code"], "name": p["name"], "kind": kind,
                     "entry": p["close"], "stop": p["lv"]["stop"], "target1": p["lv"]["target1"],
                     "target2": p["lv"]["target2"], "state": p["state"]["label"], "total": p["total"]})
    cutoff = (now_kst() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    recs = [r for r in recs if r["date"] >= cutoff]
    save_json(PATH, recs)
    return recs


def _evaluate(r: dict, d: pd.DataFrame, idx: pd.DataFrame | None) -> dict:
    after = d[d.index > pd.Timestamp(r["bar_date"])]
    out = dict(r)
    out["days"] = len(after)
    for n in (5, 20):
        out[f"ret{n}"] = (after["Close"].iloc[n - 1] / r["entry"] - 1) * 100 if len(after) >= n else None
    out["ret_now"] = (after["Close"].iloc[-1] / r["entry"] - 1) * 100 if len(after) else None
    outcome = "진행중"
    for _, b in after.iloc[:20].iterrows():
        if b["Low"] <= r["stop"]:
            outcome = "손절"
            break
        if b["High"] >= r["target1"]:
            outcome = "목표 달성"
            break
    else:
        if len(after) >= 20:
            outcome = "기간 만료"
    out["outcome"] = outcome
    if idx is not None and len(after) >= 5:
        ia = idx[idx.index > pd.Timestamp(r["bar_date"])]
        if len(ia) >= 5:
            base = idx[idx.index <= pd.Timestamp(r["bar_date"])]["Close"].iloc[-1]
            out["kospi5"] = (ia["Close"].iloc[4] / base - 1) * 100
    return out


def _summary(rows: list) -> dict:
    done5 = [r for r in rows if r.get("ret5") is not None]
    done20 = [r for r in rows if r.get("ret20") is not None]
    closed = [r for r in rows if r["outcome"] in ("목표 달성", "손절", "기간 만료")]
    k5 = [r["kospi5"] for r in done5 if r.get("kospi5") is not None]
    avg = lambda xs: sum(xs) / len(xs) if xs else None
    return {
        "count": len(rows),
        "n5": len(done5),
        "win5": (sum(r["ret5"] > 0 for r in done5) / len(done5) * 100) if done5 else None,
        "avg5": avg([r["ret5"] for r in done5]),
        "kospi5": avg(k5),
        "avg20": avg([r["ret20"] for r in done20]),
        "n_closed": len(closed),
        "hit": (sum(r["outcome"] == "목표 달성" for r in closed) / len(closed) * 100) if closed else None,
        "stopped": (sum(r["outcome"] == "손절" for r in closed) / len(closed) * 100) if closed else None,
    }


def build(histories: dict, loader, kospi: pd.DataFrame | None) -> dict:
    recs = load_json(PATH, [])
    rows = []
    for r in recs:
        d = histories.get(r["code"])
        if d is None:
            d = loader(r["code"])
            if d is not None:
                histories[r["code"]] = d
        if d is None:
            continue
        rows.append(_evaluate(r, d, kospi))
    rows.sort(key=lambda r: (r["date"], -r.get("total", 0)), reverse=True)
    return {
        "summary": {
            "all": _summary([r for r in rows if r["kind"] == "추천"]),
            "mystyle": _summary([r for r in rows if r["kind"] == "내스타일"]),
        },
        "recent": rows[:80],
    }
