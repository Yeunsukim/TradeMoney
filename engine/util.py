"""공통 도우미 — 인터넷 요청(재시도), 숫자 읽기, 한국시간, 파일 저장."""
import json
import math
import re
import time
from datetime import datetime, timedelta, timezone

import requests

from config import HTTP_HEADERS

KST = timezone(timedelta(hours=9))
_session = requests.Session()
_session.headers.update(HTTP_HEADERS)


def now_kst() -> datetime:
    return datetime.now(KST)


def get_json(url: str, tries: int = 3, timeout: int = 10):
    """인터넷에서 JSON을 받아온다. 실패하면 조금 쉬었다가 다시 시도, 끝내 안 되면 None."""
    for i in range(tries):
        try:
            r = _session.get(url, timeout=timeout)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(0.6 * (i + 1))
    return None


def num(text):
    """'1,082조 1,462억', '5.82배', '3.32%', '-' 같은 글자를 숫자로. 못 읽으면 None."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return None if (isinstance(text, float) and math.isnan(text)) else float(text)
    s = str(text).strip()
    if s in ("", "-", "N/A"):
        return None
    if "조" in s or "억" in s:
        total = 0.0
        m = re.search(r"([\d,\.]+)\s*조", s)
        if m:
            total += float(m.group(1).replace(",", "")) * 1e12
        m = re.search(r"([\d,\.]+)\s*억", s)
        if m:
            total += float(m.group(1).replace(",", "")) * 1e8
        return total
    m = re.search(r"-?[\d,]*\.?\d+", s)
    return float(m.group(0).replace(",", "")) if m else None


def clean(obj):
    """JSON으로 저장할 수 있게 NaN·numpy 숫자를 정리."""
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            obj = obj.item()
        except Exception:
            pass
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return round(obj, 4)
    return obj


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean(data), f, ensure_ascii=False, separators=(",", ":"))


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def won(x) -> int:
    """한국 주식 호가 단위에 맞춰 반올림."""
    if x is None:
        return None
    x = float(x)
    if x < 2000:
        t = 1
    elif x < 5000:
        t = 5
    elif x < 20000:
        t = 10
    elif x < 50000:
        t = 50
    elif x < 200000:
        t = 100
    elif x < 500000:
        t = 500
    else:
        t = 1000
    return int(round(x / t) * t)
