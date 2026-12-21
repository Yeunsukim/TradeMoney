"""설정 모음 — 점수 비중, 종목 거르는 기준, 저장 위치."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "data"          # 휴대폰 화면이 읽는 결과 파일
STOCK_DIR = OUT_DIR / "stocks"
HISTORY_DIR = ROOT / "data" / "history"   # 성적표용 추천 기록(저장소에 보관)

# 종합점수 비중 (합 = 1.0). 사용자 스타일: 기업가치 + 쌍바닥 중시
WEIGHTS = {"value": 0.30, "chart": 0.35, "news": 0.20, "us": 0.15}

# 종목 거르기
MIN_MARCAP = 1000e8        # 시가총액 1,000억 이상
MIN_AMOUNT = 10e8          # 하루 거래대금 10억 이상
EXCLUDE_DEPT = ("관리종목", "SPAC", "투자주의환기", "외국기업")

HISTORY_DAYS = 400         # 일봉을 며칠치 받을지 (달력 기준)
CHART_DAYS = 160           # 휴대폰 차트에 보여 줄 거래일 수
N_NEWS_CANDIDATES = 60     # AI 뉴스 판단할 후보 수
N_PICKS = 10               # 오늘의 추천 개수
N_MYSTYLE = 8              # 내 스타일(쌍바닥+저평가) 개수
N_STOCK_FILES = 300        # 상세 화면 파일을 만들 종목 수

CLAUDE_MODEL = "sonnet"    # Pro 구독에서 쓸 모델
CLAUDE_TIMEOUT = 420       # 초

HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"}
