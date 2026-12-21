"""뉴스·찌라시 수집 — 네이버 종목 뉴스, 구글 뉴스 '특징주'(오늘 시장에서 떠도는 이야기)."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import quote

import feedparser

from util import KST, get_json, now_kst

NAVER_NEWS = "https://m.stock.naver.com/api/news/stock/{code}?pageSize=12&page=1"
GOOGLE_RSS = "https://news.google.com/rss/search?q={q}+when:1d&hl=ko&gl=KR&ceid=KR:ko"


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s or "")
    return (s.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<")
            .replace("&gt;", ">").replace("&#39;", "'").strip())


def stock_news(code: str, days: int = 4) -> list:
    j = get_json(NAVER_NEWS.format(code=code))
    out = []
    if not j:
        return out
    cutoff = now_kst() - timedelta(days=days)
    for group in j:
        for it in group.get("items", [])[:1]:        # 같은 기사 묶음에서 대표 1개만
            try:
                dt = datetime.strptime(it["datetime"], "%Y%m%d%H%M").replace(tzinfo=KST)
            except Exception:
                continue
            if dt < cutoff:
                continue
            out.append({
                "title": _clean(it.get("titleFull") or it.get("title")),
                "body": _clean(it.get("body"))[:160],
                "office": it.get("officeName"),
                "time": dt.strftime("%m-%d %H:%M"),
                "url": it.get("mobileNewsUrl"),
            })
    return out[:10]


def all_stock_news(codes, workers: int = 8) -> dict:
    with ThreadPoolExecutor(workers) as ex:
        return dict(zip(codes, ex.map(stock_news, codes)))


def hot_rumors(name_to_code: dict, queries=("특징주", "급등 테마주", "상한가")) -> dict:
    """오늘 '특징주'·'급등' 기사에 이름이 나온 종목 → 찌라시·테마 발굴용.

    반환: {"headlines": [...], "mentions": {종목코드: [제목, ...]}}
    """
    heads = []
    seen = set()
    for q in queries:
        try:
            f = feedparser.parse(GOOGLE_RSS.format(q=quote(q)))
        except Exception:
            continue
        for e in f.entries[:60]:
            t = _clean(e.title)
            key = t[:30]
            if key in seen:
                continue
            seen.add(key)
            src = t.rsplit(" - ", 1)
            heads.append({"title": src[0], "office": src[1] if len(src) > 1 else "", "url": e.link,
                          "time": getattr(e, "published", "")})
    # 이름이 짧은 종목(예: GS, LS)은 다른 단어에 섞여 잘못 잡히므로 3글자 이상만
    names = sorted((n for n in name_to_code if len(n) >= 3), key=len, reverse=True)
    mentions = {}
    for h in heads:
        for n in names:
            if n in h["title"]:
                mentions.setdefault(name_to_code[n], []).append(h["title"])
                h.setdefault("codes", []).append(name_to_code[n])
                break
    return {"headlines": heads[:40], "mentions": mentions}
