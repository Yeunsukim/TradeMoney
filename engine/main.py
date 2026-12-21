"""TradeMoney 분석 본체 — 자료 수집 → 점수 → 추천·매매 시점 → 휴대폰 화면용 결과 파일.

사용법:
  python engine/main.py            # 평일·장 열리는 날만 실행
  python engine/main.py --force    # 휴일에도 실행
  python engine/main.py --no-ai    # Claude 없이 단어 점수로만
  python engine/main.py --limit 80 # 빨리 시험할 때 종목 수 줄이기
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import holidays  # noqa: E402

import ai_judge  # noqa: E402
import data_kr  # noqa: E402
import data_us  # noqa: E402
import fundamentals as fm  # noqa: E402
import news as nw  # noqa: E402
import paper  # noqa: E402
import patterns as pt  # noqa: E402
import signals as sg  # noqa: E402
import track_record as tr  # noqa: E402
from config import (CHART_DAYS, N_MYSTYLE, N_NEWS_CANDIDATES, N_PICKS, N_STOCK_FILES,  # noqa: E402
                    OUT_DIR, STOCK_DIR, WEIGHTS)
from util import now_kst, save_json  # noqa: E402

PICK_MIN_TOTAL = 60   # 이 점수 미만이면 추천하지 않음 (억지로 채우지 않기)
SHAPE_KEYS = {"double_bottom", "pullback", "box_breakout", "golden_cross", "rsi_rebound", "aligned"}   # '모양별 보기'에 쓰는 모양


def is_trading_day(dt) -> bool:
    if dt.weekday() >= 5:
        return False
    if dt.date() in holidays.KR(years=dt.year):
        return False
    if dt.month == 12 and dt.day == 31:
        return False
    return True


def session_name(dt) -> str:
    h = dt.hour + dt.minute / 60
    if h < 9:
        return "아침(장 시작 전)"
    if h < 15.5:
        return "장중"
    return "장 마감 후"


def log(msg, t0=[time.time()]):
    print(f"[{time.time() - t0[0]:6.1f}초] {msg}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-ai", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    now = now_kst()
    if not args.force and not is_trading_day(now):
        print("오늘은 장이 쉬는 날이라 분석을 건너뜁니다.")
        return
    today = now.strftime("%Y-%m-%d")

    # 1) 종목 목록과 거르기
    listing = data_kr.load_listing()
    name_to_code = dict(zip(listing["Name"], listing["Code"]))
    uni = data_kr.filter_universe(listing)
    if args.limit:
        uni = uni.sort_values("Marcap", ascending=False).head(args.limit)
    meta = uni.set_index("Code").to_dict("index")
    log(f"전체 {len(listing)}종목 → 거른 뒤 {len(uni)}종목")

    # 2) 간밤 미국장, 오늘의 찌라시(특징주)
    ov = data_us.overnight(name_to_code)
    us = data_us.us_scores(ov)
    hot = nw.hot_rumors(name_to_code)
    log(f"미국장 테마 {len(ov['themes'])}개, 특징주 기사 {len(hot['headlines'])}개")

    # 3) 일봉 + 기업가치
    codes = list(uni["Code"])
    hist = data_kr.load_histories(codes)
    log(f"일봉 {len(hist)}종목")
    funds = fm.fetch_all(list(hist))
    ind_med = fm.industry_medians(funds, listing)
    log(f"기업가치 {len(funds)}종목")

    # 4) 종목마다 차트·매매 시점·점수
    rows = {}
    for code, raw in hist.items():
        try:
            d = pt.add_indicators(raw)
            if d["ma60"].isna().iloc[-1]:
                continue
            chart = pt.analyze(d)
            lv = sg.levels(d, chart)
            st = sg.state(d, chart, lv)
            f = funds.get(code, {})
            m = meta[code]
            ia = ind_med.get(m.get("Industry"), ind_med["_market"])
            vscore, vwhy = fm.score(f, ia)
            usc = us["by_code"].get(code)
            uscore = usc[0] if usc else us["base"]
            pre = (WEIGHTS["value"] * vscore + WEIGHTS["chart"] * chart["score"] + WEIGHTS["us"] * uscore) / (
                1 - WEIGHTS["news"])
            rows[code] = {"code": code, "name": m["Name"], "market": m["Market"], "industry": m.get("Industry"),
                          "d": d, "chart": chart, "lv": lv, "state": st, "fund": f, "ind": ia,
                          "vscore": vscore, "vwhy": vwhy, "uscore": uscore, "us_theme": usc, "pre": pre,
                          "close": float(d["Close"].iloc[-1]),
                          "chg": float((d["Close"].iloc[-1] / d["Close"].iloc[-2] - 1) * 100),
                          "bar_date": d.index[-1].strftime("%Y-%m-%d"),
                          "good_value": fm.is_good_value(f, ia)}
        except Exception as e:
            print(f"  {code} 분석 실패: {e}")
    log(f"분석 {len(rows)}종목")

    # 5) 뉴스 판단 후보: 점수 상위 + 찌라시에 이름 나온 종목 + 내 스타일(쌍바닥+저평가)
    ranked = sorted(rows.values(), key=lambda r: -r["pre"])
    cand = [r["code"] for r in ranked[:N_NEWS_CANDIDATES]]
    for code in hot["mentions"]:
        if code in rows and code not in cand and len(cand) < N_NEWS_CANDIDATES + 15:
            cand.append(code)
    mystyle_pool = [r for r in ranked if r["good_value"] and any(p["key"] == "double_bottom" for p in r["chart"]["patterns"])]
    mystyle_pool.sort(key=lambda r: not any(p["key"] == "double_bottom" and p.get("early") for p in r["chart"]["patterns"]))   # 지금 바닥 자리 먼저
    for r in mystyle_pool[:20]:
        if r["code"] not in cand:
            cand.append(r["code"])
    news_by = nw.all_stock_news(cand)
    for code, titles in hot["mentions"].items():
        if code in news_by:
            news_by[code] = [{"title": t, "body": "", "office": "특징주", "time": "오늘", "url": None} for t in titles[:2]] + news_by[code]
    judged, ai_used = ai_judge.judge(news_by, {c: rows[c]["name"] for c in cand}, use_ai=not args.no_ai)
    log(f"뉴스 판단 {len(judged)}종목 (AI 사용: {ai_used})")

    # 6) 종합점수
    for code, r in rows.items():
        j = judged.get(code)
        r["news"] = news_by.get(code, [])
        r["judge"] = j
        r["nscore"] = 50 + j["score"] * 10 if j else 50
        if j and j.get("rumor"):
            r["nscore"] -= 5                       # 확인 안 된 찌라시는 조금 깎음
        r["total"] = (WEIGHTS["value"] * r["vscore"] + WEIGHTS["chart"] * r["chart"]["score"]
                      + WEIGHTS["news"] * r["nscore"] + WEIGHTS["us"] * r["uscore"])
        if r["lv"]["rr"] < 1.2:                     # 먹을 폭보다 잃을 폭이 크면 감점
            r["total"] -= min(10, (1.2 - r["lv"]["rr"]) * 10)
        r["risks"] = sg.risks(r["d"], r["chart"], r["lv"], r["fund"], r["ind"])
        if j and j.get("risk"):
            r["risks"].append(("뉴스: " if j["by"] == "AI" else "") + j["risk"])
        if j and j.get("tag") == "악재":
            r["risks"].insert(0, f"악재 뉴스: {j['summary']}")

    judged_rows = [rows[c] for c in cand if c in rows]
    picks = sorted([r for r in judged_rows if r["state"]["code"] != "sell" and r["total"] >= PICK_MIN_TOTAL
                    and r["lv"]["rr"] >= 1.0],
                   key=lambda r: (r["state"]["code"] != "buy", -r["total"]))[:N_PICKS]
    mystyle = sorted([r for r in judged_rows
                      if r["good_value"] and r["state"]["code"] != "sell" and r["nscore"] >= 40
                      and any(p["key"] == "double_bottom" for p in r["chart"]["patterns"])],
                     key=lambda r: (not next(p for p in r["chart"]["patterns"] if p["key"] == "double_bottom").get("early"),
                                    -(next(p["strength"] for p in r["chart"]["patterns"] if p["key"] == "double_bottom")
                                      + r["vscore"])))[:N_MYSTYLE]
    log(f"추천 {len(picks)}개, 내 스타일 {len(mystyle)}개")

    # 7) 결과 파일
    for old in STOCK_DIR.glob("*.json"):
        old.unlink()
    file_codes = {r["code"] for r in sorted(rows.values(), key=lambda r: -r["total"])[:N_STOCK_FILES]}
    file_codes |= {r["code"] for r in picks + mystyle} | set(cand)
    # 차트 모양이 잡힌 종목은 모두 상세 화면을 만든다 (모양별 목록에서 눌러 볼 수 있게)
    file_codes |= {c for c, r in rows.items() if any(p["key"] in SHAPE_KEYS for p in r["chart"]["patterns"])}
    long_hist = data_kr.load_histories(list(file_codes), days=1900)       # 주·월 차트용 5년치
    log(f"상세 화면 {len(file_codes)}종목 (5년치 일봉 {len(long_hist)}종목)")
    for code in file_codes:
        save_json(STOCK_DIR / f"{code}.json", stock_detail(rows[code], long_hist.get(code)))

    kospi = data_kr.load_index("KS11")
    kosdaq = data_kr.load_index("KQ11")

    def idx_info(df, name):
        if df is None or len(df) < 2:
            return None
        return {"name": name, "close": float(df["Close"].iloc[-1]),
                "chg": float((df["Close"].iloc[-1] / df["Close"].iloc[-2] - 1) * 100)}

    save_json(OUT_DIR / "today.json", {
        "updated": now.strftime("%Y-%m-%d %H:%M"),
        "session": session_name(now),
        "ai_used": ai_used,
        "weights": WEIGHTS,
        "pick_min": PICK_MIN_TOTAL,
        "universe": len(rows),
        "market": [x for x in (idx_info(kospi, "코스피"), idx_info(kosdaq, "코스닥")) if x],
        "mystyle": [card(r) for r in mystyle],
        "picks": [card(r) for r in picks],
        "hot": [h for h in hot["headlines"] if h.get("codes")][:15] + [h for h in hot["headlines"] if not h.get("codes")][:10],
        "all": [{"code": r["code"], "name": r["name"], "total": round(r["total"]), "state": r["state"]["label"],
                 "close": r["close"], "chg": r["chg"], "file": r["code"] in file_codes,
                 "pk": [p["key"] for p in r["chart"]["patterns"] if p["key"] in SHAPE_KEYS],
                 "pn": [p["name"] for p in r["chart"]["patterns"] if p["key"] in SHAPE_KEYS],
                 "pe": [p["key"] for p in r["chart"]["patterns"] if p["key"] in SHAPE_KEYS and p.get("early")],
                 "prog": next((p.get("progress") for p in r["chart"]["patterns"] if p["key"] == "double_bottom"), None),
                 "gv": r["good_value"], "vs": round(r["vscore"]), "ns": round(r["nscore"]), "roe": r["fund"].get("roe"),
                 "industry": r["industry"], "per": r["fund"].get("per"), "pbr": r["fund"].get("pbr"),
                 "buy_low": r["lv"]["buy_low"], "buy_high": r["lv"]["buy_high"]}
                for r in sorted(rows.values(), key=lambda r: -r["total"])],
    })
    us_out = dict(ov)
    for t in us_out["themes"]:
        for k in t["kr"]:
            r = rows.get(k["code"])
            if r:
                k.update({"close": r["close"], "chg": r["chg"], "state": r["state"]["label"], "total": round(r["total"]),
                          "file": k["code"] in file_codes})
    save_json(OUT_DIR / "us_overnight.json", us_out)

    # 8) 성적표
    tr.record(picks, "추천", today)
    tr.record(mystyle, "내스타일", today)
    loader = lambda c: (data_kr.load_histories([c]) or {}).get(c)
    raw_hist = {c: r["d"] for c, r in rows.items()}
    save_json(OUT_DIR / "track_record.json", tr.build(raw_hist, loader, kospi))

    # 9) 자동 모의투자
    save_json(OUT_DIR / "paper.json", paper.step(today, session_name(now), rows, picks, loader, kospi))
    log("완료")


def card(r: dict) -> dict:
    """추천 화면 카드 한 장."""
    j = r.get("judge") or {}
    f = r["fund"]
    return {
        "code": r["code"], "name": r["name"], "market": r["market"], "industry": r["industry"],
        "close": r["close"], "chg": r["chg"], "total": round(r["total"]),
        "scores": {"value": round(r["vscore"]), "chart": round(r["chart"]["score"]),
                   "news": round(r["nscore"]), "us": round(r["uscore"])},
        "state": r["state"], "lv": r["lv"],
        "patterns": [p["name"] for p in r["chart"]["patterns"][:3]],
        "early": [p["name"] for p in r["chart"]["patterns"][:3] if p.get("early")],
        "fund": {"per": f.get("per"), "pbr": f.get("pbr"), "roe": f.get("roe")},
        "why_value": r["vwhy"][:2],
        "why_chart": [p["desc"] for p in r["chart"]["patterns"][:1]],
        "news": {"tag": j.get("tag"), "summary": j.get("summary"), "rumor": j.get("rumor"), "by": j.get("by")},
        "us_theme": r["us_theme"][1] if r["us_theme"] else None,
        "risks": r["risks"][:4],
    }


def _frame(d, key, n, mas):
    """일봉 표를 주봉·월봉으로 묶고 이동평균선을 붙인다. key: 'W-FRI' 또는 'M'."""
    import pandas as pd
    period = d.index.to_period(key)
    g = d.groupby(period)
    o = g.agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    o.index = d.index.to_series().groupby(period).last().values
    return _pack(o, n, mas)


def _pack(o, n, mas):
    lines = []
    for win, name, color in mas:
        s = o["Close"].rolling(win).mean().iloc[-n:]
        lines.append({"name": name, "color": color,
                      "data": [[o.index[-n:][i].strftime("%Y-%m-%d"), round(float(v), 1)] for i, v in enumerate(s) if v == v]})
    t = o.iloc[-n:]
    return {"candles": [[x.strftime("%Y-%m-%d"), float(a), float(b), float(c), float(e), float(f)]
                        for x, (a, b, c, e, f) in zip(t.index, t[["Open", "High", "Low", "Close", "Volume"]].itertuples(index=False))],
            "lines": lines}


def stock_detail(r: dict, long=None) -> dict:
    d = r["d"].iloc[-CHART_DAYS:]
    t = [x.strftime("%Y-%m-%d") for x in d.index]
    db = next((p for p in r["chart"]["patterns"] if p["key"] == "double_bottom"), None)
    base = long if long is not None and len(long) > 200 else r["d"][["Open", "High", "Low", "Close", "Volume"]]
    tf = {
        "일": {**_pack(r["d"], CHART_DAYS, [(20, "20일선", "#ffc94d"), (60, "60일선", "#8b5cff"), (120, "120일선", "#8a8fb8")])},
        "주": _frame(base, "W-FRI", 260, [(20, "20주선", "#ffc94d"), (60, "60주선", "#8b5cff")]),
        "월": _frame(base, "M", 72, [(12, "12개월선", "#ffc94d"), (24, "24개월선", "#8b5cff")]),
    }

    return {
        **card(r),
        "tf": tf,
        "markers": pt.history_markers(r["d"], CHART_DAYS),
        "double_bottom": db,
        "patterns_full": r["chart"]["patterns"],
        "negatives": r["chart"]["negatives"],
        "risks": r["risks"],
        "sell_rules": sg.sell_rules(r["lv"]),
        "fund_full": r["fund"],
        "industry_avg": {"per": r["ind"].get("per"), "pbr": r["ind"].get("pbr")},
        "why_value_all": r["vwhy"],
        "news_list": r.get("news", [])[:8],
        "judge": r.get("judge"),
        "rsi": float(r["d"]["rsi"].iloc[-1]),
        "bar_date": r["bar_date"],
    }


if __name__ == "__main__":
    main()
