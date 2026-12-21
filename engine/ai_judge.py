"""AI 뉴스 판단 — Claude Pro 구독(Claude Code `claude -p`)으로 호재·악재를 비판적으로 판단.

Claude를 못 쓰면(열쇠 없음·한도 초과·시간 초과) 단어 점수 방식으로 자동 대체한다.
"""
import json
import os
import re
import shutil
import subprocess

from config import CLAUDE_MODEL, CLAUDE_TIMEOUT

POS = {"수주": 2, "공급계약": 2, "흑자전환": 3, "흑자 전환": 3, "최대 실적": 2, "사상 최대": 2, "어닝 서프라이즈": 3,
       "목표가 상향": 2, "자사주 매입": 2, "자사주 소각": 2, "배당 확대": 1, "인수": 1, "승인": 2, "허가": 2,
       "특허": 1, "기술이전": 2, "임상 성공": 3, "상향": 1, "호실적": 2, "급등": 1, "신고가": 1, "독점": 1, "계약 체결": 2}
NEG = {"유상증자": -3, "전환사채": -2, "CB 발행": -2, "소송": -2, "횡령": -4, "배임": -4, "적자전환": -3, "적자 전환": -3,
       "어닝 쇼크": -3, "목표가 하향": -2, "하향": -1, "감자": -3, "거래정지": -4, "상장폐지": -5, "불성실공시": -3,
       "리콜": -2, "임상 실패": -4, "급락": -1, "매도 의견": -2, "공매도": -1, "블록딜": -2, "오버행": -2, "보호예수 해제": -2}

PROMPT = """너는 한국 주식 뉴스를 판단하는 냉정하고 비판적인 애널리스트다. 듣기 좋은 말을 하지 마라.
아래 종목별 최근 뉴스 제목·요약만 보고 각 종목의 단기(1~4주) 주가에 대한 뉴스 영향을 판단하라.

판단 원칙:
- 이미 주가가 크게 오른 뒤의 호재(재료 소멸 가능성), 출처가 불분명한 찌라시·테마성 기사, 홍보성 보도자료는 점수를 깎고 그렇다고 적어라.
- 유상증자·전환사채·소송·실적 악화·오버행 같은 악재는 분명히 지적하라.
- 뉴스가 없거나 의미 없으면 0점, 중립.
- 모든 종목을 좋게 보지 마라. 평범하면 0, 나쁘면 음수.

출력: 다른 말 없이 JSON 배열만. 각 원소:
{{"code":"종목코드","score":-5~5 정수,"tag":"호재|악재|중립","summary":"핵심 한 줄(40자 이내)","risk":"사면 안 되는 이유 또는 의심할 점 한 줄(40자 이내)","rumor":true/false(확인 안 된 찌라시성이면 true)}}

종목별 뉴스:
{items}
"""


def keyword_judge(news: list) -> dict:
    s = 0
    hits = []
    for n in news:
        text = n["title"] + " " + n.get("body", "")
        for w, v in {**POS, **NEG}.items():
            if w in text:
                s += v
                hits.append(w)
    # 단어 방식은 확신이 낮으니 기사 수로 나누고 -3~+3까지만
    s = max(-3, min(3, round(s / max(1, len(news) / 3))))
    tag = "호재" if s >= 2 else "악재" if s <= -2 else "중립"
    summary = (news[0]["title"][:40] if news else "최근 뉴스 없음")
    uniq = list(dict.fromkeys(hits))[:4]
    risk = "단어 점수 방식(AI 미사용) — 내용 확인 필요" if news else "뉴스 재료 없음"
    return {"score": s, "tag": tag, "summary": summary, "risk": risk, "rumor": False, "keywords": uniq, "by": "단어"}


def _claude_bin():
    return shutil.which("claude") or shutil.which("claude.cmd")


def claude_judge(news_by_code: dict, names: dict) -> dict | None:
    exe = _claude_bin()
    if not exe:
        print("[AI] claude 명령이 없어 단어 점수로 대체")
        return None
    lines = []
    for code, news in news_by_code.items():
        if not news:
            continue
        lines.append(f"\n[{code}] {names.get(code, '')}")
        for n in news[:6]:
            lines.append(f"- ({n['time']}, {n.get('office') or ''}) {n['title']} :: {n.get('body', '')[:90]}")
    if not lines:
        return {}
    prompt = PROMPT.format(items="\n".join(lines))
    cmd = [exe, "-p", "--model", CLAUDE_MODEL, "--output-format", "text", "--no-session-persistence",
           "--tools", ""]
    try:
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           timeout=CLAUDE_TIMEOUT, env=os.environ.copy())
    except Exception as e:
        print(f"[AI] 실행 실패: {e}")
        return None
    out = p.stdout or ""
    m = re.search(r"\[.*\]", out, re.S)
    if p.returncode != 0 or not m:
        print(f"[AI] 응답을 못 읽음 (코드 {p.returncode}): {(p.stderr or out)[:300]}")
        return None
    try:
        arr = json.loads(m.group(0))
    except Exception as e:
        print(f"[AI] JSON 해석 실패: {e}")
        return None
    res = {}
    for a in arr:
        code = str(a.get("code", "")).zfill(6)
        try:
            sc = max(-5, min(5, int(a.get("score", 0))))
        except Exception:
            sc = 0
        res[code] = {"score": sc, "tag": a.get("tag", "중립"), "summary": a.get("summary", ""),
                     "risk": a.get("risk", ""), "rumor": bool(a.get("rumor")), "by": "AI"}
    print(f"[AI] Claude 판단 완료: {len(res)}종목")
    return res


def judge(news_by_code: dict, names: dict, use_ai: bool = True) -> tuple:
    """반환: ({종목코드: 판단}, AI를 썼는지)"""
    ai = claude_judge(news_by_code, names) if use_ai else None
    out = {}
    for code, news in news_by_code.items():
        if ai and code in ai:
            out[code] = ai[code]
        else:
            out[code] = keyword_judge(news)
    return out, bool(ai)
