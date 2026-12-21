# TradeMoney — 나만의 코스피·코스닥 종목 발굴

기업가치(PER·PBR·ROE 등), 뉴스·찌라시(Claude 판단), 차트 모양(쌍바닥·눌림목 등), 간밤 미국장 영향을 합쳐
종목을 고르고 **매수 구간·손절가·목표가**까지 보여 주는 휴대폰 웹앱입니다.

> 점수와 신호는 판단을 돕는 참고 자료이며 수익을 보장하지 않습니다. **성적표**와 **모의투자**로 먼저 검증하세요.

## 화면
- **추천**: 내 스타일(쌍바닥 + 기업가치 좋음), 오늘의 추천(60점 이상만, 억지로 채우지 않음), 오늘의 찌라시·특징주
- **미국장**: 간밤 미국 지수·테마 등락과 영향받을 한국 종목
- **모의투자**: 프로그램 자동매매 검증(가상 1,000만 원, 코스피와 비교) / 내 모의투자(휴대폰에 저장)
- **성적표**: 지난 추천의 5일·20일 뒤 수익률, 목표 달성·손절 비율
- **관심**: ☆ 누른 종목

## 구조
| 위치 | 하는 일 |
|---|---|
| `engine/main.py` | 전체 분석 실행 |
| `engine/patterns.py` | 차트 모양 찾기 (쌍바닥 반등 중/돌파 구분) |
| `engine/signals.py` | 매수 구간·손절·목표가·매수/관망/매도·약점 |
| `engine/fundamentals.py` | 기업가치 지표와 점수 (네이버 금융) |
| `engine/ai_judge.py` | 뉴스 호재·악재 판단 (Claude Pro 구독, 안 되면 단어 점수) |
| `engine/data_us.py`, `engine/us_kr_map.json` | 미국장 → 한국 관련주 연결 |
| `engine/paper.py` | 자동 모의투자 |
| `engine/track_record.py` | 성적표 |
| `engine/config.py` | 점수 비중·거르는 기준 (여기서 조정) |
| `docs/` | 휴대폰 화면 |
| `.github/workflows/update.yml` | 평일 07:40 · 08:40 · 10:00 · 12:00 · 14:00 · 15:20 · 17:40 · 19:40 자동 실행 |
| `worker/price-proxy.js` | 실시간 시세 중계기 (Cloudflare Workers, 무료) |

## 내 컴퓨터에서 돌리기
```
pip install -r requirements.txt
python engine/main.py --force
python -m http.server 8765 --directory docs
```

## 자동 실행에 필요한 것
- GitHub 저장소 설정 → Secrets and variables → Actions 에 `CLAUDE_CODE_OAUTH_TOKEN`
  (터미널에서 `claude setup-token` 으로 발급한 Pro 구독 열쇠). 없으면 단어 점수 방식으로 돌아갑니다.
- 저장소 설정 → Pages → Source 를 **GitHub Actions** 로.
