/* TradeMoney 휴대폰 화면 — 결과 파일(data/*.json)을 읽어 보여 준다. 모든 동작은 한 번 누르기. */
const $ = (s, el = document) => el.querySelector(s);
const view = $("#view");
const D = { today: null, us: null, record: null, paper: null, files: {} };
let tab = "picks";
let paperMode = "auto";
let shape = "double_bottom";
let shapeBuyOnly = false;
let shapeValue = false;     // 기업가치 좋은 것만
let shapeEarly = true;     // 기본: 지금 만들어지는 중인 것만
let tfNow = "일";
const LIVE = {};          // 실시간 시세 {코드: {price, chg, open, high, low}}
let liveOn = false;
const FS_STEPS = [0.85, 1, 1.15, 1.3, 1.5, 1.75, 2];

/* ---------- 도우미 ---------- */
const fmt = (n, d = 0) => (n == null || isNaN(n) ? "-" : Number(n).toLocaleString("ko-KR", { maximumFractionDigits: d, minimumFractionDigits: d }));
const pct = (n, d = 2) => (n == null || isNaN(n) ? "-" : (n > 0 ? "+" : "") + Number(n).toFixed(d) + "%");
const cls = (n) => (n > 0 ? "up" : n < 0 ? "down" : "flat");
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const badge = (st) => {
  const code = typeof st === "string" ? { 매수: "buy", 관망: "wait", 매도: "sell" }[st] : st?.code;
  const label = typeof st === "string" ? st : st?.label;
  const icon = { buy: "fa-circle-arrow-up", wait: "fa-hourglass-half", sell: "fa-circle-arrow-down" }[code] || "fa-circle";
  return `<span class="badge b-${code}"><i class="fa-solid ${icon}"></i> ${esc(label)}</span>`;
};
const scoreRing = (s) => `<div class="score" style="--p:${Math.max(0, Math.min(100, s))}"><span>${s}</span></div>`;
function toast(msg) {
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 2200);
}
async function get(name) {
  try {
    const r = await fetch(`data/${name}?v=${Date.now()}`);
    return r.ok ? await r.json() : null;
  } catch { return null; }
}
const store = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set: (k, v) => localStorage.setItem(k, JSON.stringify(v)),
};
const watch = () => store.get("tm_watch", []);
const priceOf = (code) => LIVE[code]?.price ?? D.today?.all?.find((a) => a.code === code)?.close;

/* ---------- 시작 ---------- */
function applyFs(step) {
  const i = Math.max(0, Math.min(FS_STEPS.length - 1, step));
  store.set("tm_fs", i);
  document.documentElement.style.setProperty("--fs", FS_STEPS[i]);
  return i;
}
function fitNav() {
  const h = $(".tabs").offsetHeight;
  document.documentElement.style.setProperty("--navh", h + "px");
}
async function loadData() {
  [D.today, D.us, D.record, D.paper] = await Promise.all([get("today.json"), get("us_overnight.json"), get("track_record.json"), get("paper.json")]);
}
async function boot() {
  applyFs(store.get("tm_fs", 2));
  fitNav();
  new ResizeObserver(fitNav).observe($(".tabs"));
  await loadData();
  const t = D.today;
  setMeta();
  render();
  startLive();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
}

function setMeta() {
  const t = D.today;
  const px = liveOn ? `<span id="liveStamp"><span class="live"></span>실시간 ${esc(LIVE._time || "")}</span>` : '<span class="small">시세: 분석 시점 가격</span>';
  $("#meta").innerHTML = t
    ? `분석 ${esc(t.updated)} · ${esc(t.session)} ${t.ai_used ? '<span class="badge b-ai">AI 뉴스</span>' : '<span class="badge b-wait">단어 분석</span>'} · ${px}`
    : "자료 없음";
}

function render() {
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  const f = { picks: renderPicks, shape: renderShape, us: renderUS, paper: renderPaper, record: renderRecord, watch: renderWatch }[tab];
  view.innerHTML = f();
  if (tab === "paper" && paperMode === "auto") drawEquity();
  window.scrollTo(0, 0);
}

/* ---------- 카드 ---------- */
function card(p, hl = false) {
  const lv = p.lv;
  const why = [...(p.why_value || []).slice(0, 1), ...(p.why_chart || []).slice(0, 1)];
  if (p.news?.summary) why.push(`${p.news.by === "AI" ? "AI" : "뉴스"} · ${p.news.tag}: ${p.news.summary}${p.news.rumor ? " (찌라시성)" : ""}`);
  const risks = (p.risks || []).slice(0, 2);
  return `
  <div class="card tap ${hl ? "hl" : ""}" data-code="${p.code}">
    <div class="row">
      ${scoreRing(p.total)}
      <div class="grow">
        <div class="row"><span class="name">${esc(p.name)}</span><span class="code">${p.code} · ${esc(p.market)}</span></div>
        <div class="row"><span class="price num ${cls(p.chg)}" data-px="${p.code}">${fmt(p.close)}</span><span class="${cls(p.chg)} num small" data-pc="${p.code}">${pct(p.chg)}</span>
          <span class="small">· ${esc(p.industry || "")}</span></div>
      </div>
      ${badge(p.state)}
    </div>
    <div class="lv">
      <div class="buyz"><b>${fmt(lv.buy_low)}~${fmt(lv.buy_high)}</b><span>매수 구간</span></div>
      <div class="stop"><b>${fmt(lv.stop)}</b><span>손절 ${lv.stop_pct}%</span></div>
      <div class="tg"><b>${fmt(lv.target1)}</b><span>1차 +${lv.t1_pct}%</span></div>
      <div class="tg"><b>${fmt(lv.target2)}</b><span>2차 +${lv.t2_pct}%</span></div>
    </div>
    <div class="stw"><i class="fa-solid fa-circle-info"></i> ${esc(p.state.why)}</div>
    <div>${(p.patterns || []).map((n) => `<span class="chip ${n.includes("쌍바닥") ? "db" : ""}">${esc(n)}</span>`).join("")}
      ${p.us_theme ? `<span class="chip">미국: ${esc(p.us_theme)}</span>` : ""}</div>
    <div class="mini">PER <b>${fmt(p.fund?.per, 1)}</b> PBR <b>${fmt(p.fund?.pbr, 2)}</b> ROE <b>${fmt(p.fund?.roe, 1)}%</b>
      <span class="grow"></span>가치${p.scores.value} 차트${p.scores.chart} 뉴스${p.scores.news} 미국${p.scores.us}</div>
    <ul class="why">${why.map((w) => `<li>${esc(w)}</li>`).join("")}${risks.map((w) => `<li class="risk">${esc(w)}</li>`).join("")}</ul>
  </div>`;
}

/* ---------- 탭 1: 추천 ---------- */
function renderPicks() {
  const t = D.today;
  if (!t) return empty("아직 분석 결과가 없습니다", "fa-cloud-arrow-down");
  const idx = (t.market || []).map((m) => `<div><span>${m.name}</span><b class="num">${fmt(m.close, 2)}</b> <small class="${cls(m.chg)}">${pct(m.chg)}</small></div>`).join("");
  const short = t.picks.length < 10 ? `오늘은 기준(${t.pick_min}점)을 넘은 종목이 ${t.picks.length}개뿐입니다. 억지로 채우지 않았습니다.` : "";
  return `
    <div class="idx">${idx}</div>
    ${renderStyle(t)}
    <div class="sec"><h2><i class="fa-solid fa-ranking-star" style="color:var(--violet)"></i> 오늘의 추천</h2><small>${t.universe}종목 분석</small></div>
    <div class="note">모양 한 가지가 아니라 <b>종합점수(기업가치 30% · 차트 35% · 뉴스 20% · 미국장 15%)</b>가 ${t.pick_min}점 이상인 종목만 점수 순으로 보여 줍니다. 매도 신호이거나 기대수익이 손절 폭보다 작은 종목은 뺍니다.</div>
    ${short ? `<div class="note">${short}</div>` : ""}
    ${t.picks.map((p) => card(p)).join("") || empty("기준을 넘은 종목이 없습니다", "fa-face-meh")}
    <div class="sec"><h2><i class="fa-solid fa-bullhorn" style="color:var(--warn)"></i> 오늘의 찌라시 · 특징주</h2><small>확인 안 된 이야기 포함</small></div>
    <div class="card list">${(t.hot || []).map((h) => `
      <a class="item" href="${esc(h.url)}" target="_blank" rel="noopener">
        <div class="grow"><div>${esc(h.title)}</div><div class="small">${esc(h.office)}</div></div>
        ${h.codes ? `<span class="chip db">${esc(nameOf(h.codes[0]))}</span>` : ""}
      </a>`).join("")}</div>
    <div class="disclaimer">점수와 신호는 판단을 돕는 참고 자료이며 수익을 보장하지 않습니다. 성적표와 모의투자로 먼저 검증하세요.</div>`;
}
const nameOf = (code) => D.today?.all?.find((a) => a.code === code)?.name || code;

/* ---------- 탭 2: 미국장 ---------- */
function renderUS() {
  const u = D.us;
  if (!u) return empty("미국장 자료가 없습니다", "fa-earth-americas");
  const idx = u.indexes.map((m) => `<div><span>${m.name}</span><b class="num">${fmt(m.close, 2)}</b> <small class="${cls(m.chg)}">${pct(m.chg)}</small></div>`).join("");
  const maxAbs = Math.max(1, ...u.themes.map((t) => Math.abs(t.avg)));
  return `
    <div class="note">${esc(u.date)} 미국장 마감 기준 · 테마별 평균 등락 순</div>
    <div class="idx">${idx}</div>
    <div class="sec"><h2>그래서 오늘 볼 한국 종목</h2></div>
    ${u.themes.map((t) => `
      <div class="card">
        <div class="row"><b class="grow">${esc(t.theme)}</b><b class="${cls(t.avg)} num">${pct(t.avg)}</b></div>
        <div class="bar"><i style="width:${(Math.abs(t.avg) / maxAbs) * 100}%;background:${t.avg >= 0 ? "var(--up)" : "var(--down)"}"></i></div>
        <div style="margin-top:5px">${t.us.map((s) => `<span class="chip">${s.symbol} <span class="${cls(s.chg)}">${pct(s.chg, 1)}</span></span>`).join("")}</div>
        <div class="list" style="margin-top:4px">${t.kr.map((k) => `
          <div class="item" ${k.file ? `data-code="${k.code}"` : ""}>
            <span class="grow">${esc(k.name)} <span class="code">${k.code}</span></span>
            ${k.close ? `<span class="num small ${cls(k.chg)}" data-px="${k.code}">${fmt(k.close)}</span><span class="num small ${cls(k.chg)}" data-pc="${k.code}">${pct(k.chg)}</span>${badge(k.state)}` : `<span class="small">분석 대상 아님</span>`}
          </div>`).join("")}</div>
      </div>`).join("")}
    <div class="disclaimer">미국 관련주가 올랐다고 한국 종목이 반드시 따라 오르지는 않습니다. 이미 시초가에 반영되는 경우가 많습니다.</div>`;
}

/* ---------- 탭 3: 모의투자 ---------- */
function renderPaper() {
  return `
    <div class="seg"><button data-pmode="auto" class="${paperMode === "auto" ? "on" : ""}">프로그램 자동매매 검증</button>
      <button data-pmode="mine" class="${paperMode === "mine" ? "on" : ""}">내 모의투자</button></div>
    ${paperMode === "auto" ? renderAutoPaper() : renderMyPaper()}`;
}
/* 오늘 산 종목 (모의투자 맨 위) */
function todayBuys(p) {
  const today = (D.today?.updated || "").slice(0, 10);
  const buys = (p.trades || []).filter((t) => t.side === "매수" && t.date === today);
  if (!buys.length) {
    const last = [...(p.trades || [])].reverse().find((t) => t.side === "매수");
    return `<div class="sec"><h2><i class="fa-solid fa-cart-shopping" style="color:var(--buy)"></i> 오늘 산 종목</h2></div>
      <div class="note">오늘은 새로 산 종목이 없습니다.${last ? ` (가장 최근 매수: ${esc(last.date)})` : ""}${(D.today?.session || "").startsWith("아침") ? " 장 시작 전 분석에서는 사고팔지 않습니다." : ""}</div>`;
  }
  const total = buys.reduce((s, t) => s + t.qty * t.price, 0);
  const byCode = new Map((p.positions || []).map((x) => [x.code, x]));
  return `
    <div class="sec"><h2><i class="fa-solid fa-cart-shopping" style="color:var(--buy)"></i> 오늘 산 종목 ${buys.length}개</h2><small>투자금 ${fmt(Math.round(total))}원</small></div>
    <div class="card list">${buys.map((t) => {
      const x = byCode.get(t.code);
      return `
      <div class="item" data-code="${t.code}">
        <div class="grow">
          <div class="row"><span class="name">${esc(t.name)}</span><span class="code">${t.code}</span></div>
          <div class="small">${t.qty}주 × ${fmt(t.price)}원 = <b>${fmt(Math.round(t.qty * t.price))}원</b></div>
          <div class="small">${esc(t.reason || "")}${x ? ` · 손절 ${fmt(x.stop)} · 목표 ${fmt(x.target1)}` : ""}</div>
        </div>
        <div style="text-align:right">
          ${x ? `<div class="num ${cls(x.ret)}"><b>${pct(x.ret)}</b></div><div class="small num ${cls(x.ret)}">지금 ${fmt(x.last)}</div>` : ""}
        </div>
      </div>`;
    }).join("")}</div>
    <div class="small" style="margin:4px 2px 0">산 값은 분석한 시점의 가격이고, 매수 수수료(0.015%)는 현금에서 따로 빠집니다. 종목을 누르면 차트와 매매 시점이 나옵니다.</div>`;
}
function renderAutoPaper() {
  const p = D.paper;
  if (!p) return empty("자동 모의투자 기록이 아직 없습니다", "fa-robot");
  const beat = p.kospi_ret != null ? p.ret - p.kospi_ret : null;
  return `
    <div class="card hl">
      <div class="small">${esc(p.start)}부터 가상 ${fmt(p.start_cash / 10000)}만 원으로 프로그램 신호대로 매매</div>
      <div class="row" style="margin-top:4px"><b style="font-size:calc(20px * var(--fs))" class="num">${fmt(p.equity)}원</b><b class="${cls(p.ret)}">${pct(p.ret)}</b></div>
      <div class="stats" style="margin-top:8px">
        <div><b class="${cls(p.kospi_ret)}">${pct(p.kospi_ret)}</b><span>같은 기간 코스피</span></div>
        <div><b class="${cls(beat)}">${beat == null ? "-" : pct(beat)}</b><span>코스피보다</span></div>
        <div><b>${p.win_rate == null ? "-" : p.win_rate + "%"}</b><span>매도 ${p.n_sells}번 중 이익</span></div>
      </div>
      ${p.equity_curve.length >= 2 ? `<div id="eq" class="chart" style="height:170px"></div>` : `<div class="note" style="margin-top:10px">수익 그래프는 기록이 이틀 이상 쌓이면 그려집니다.</div>`}
      <div class="legend"><span><i style="background:var(--cyan)"></i>프로그램</span><span><i style="background:#8a8fb8"></i>코스피(같은 출발)</span></div>
    </div>
    ${todayBuys(p)}
    <div class="sec"><h2>보유 종목</h2><small>현금 ${fmt(p.cash)}원</small></div>
    ${p.positions.length ? p.positions.map((x) => `
      <div class="card tap" data-code="${x.code}">
        <div class="row"><span class="name grow">${esc(x.name)}</span><b class="${cls(x.ret)}">${pct(x.ret)}</b></div>
        <div class="small">${x.qty}주 · 산 값 ${fmt(x.avg)} · 지금 <b class="${cls(x.ret)}">${fmt(x.last)}</b> · ${esc(x.basis)} · ${esc(x.date)} 매수</div>
        <div class="small">손절 ${fmt(x.stop)}${x.half ? "(본전으로 올림)" : ""} · 목표 ${fmt(x.target1)} / ${fmt(x.target2)}</div>
      </div>`).join("") : `<div class="note">지금 가진 종목이 없습니다.</div>`}
    <div class="sec"><h2>매매 기록</h2></div>
    <div class="card list">${p.trades.length ? p.trades.map(tradeRow).join("") : `<div class="note">아직 매매가 없습니다.</div>`}</div>
    <div class="card"><b>매매 규칙</b><pre class="small" style="white-space:pre-wrap;margin:6px 0 0;font:inherit">${esc(p.rules)}</pre></div>`;
}
const tradeRow = (t) => `
  <div class="item"><span class="badge ${t.side === "매수" ? "b-buy" : "b-sell"}">${t.side}</span>
    <div class="grow"><div>${esc(t.name)} <span class="small">${t.qty}주 @ ${fmt(t.price)}</span></div>
    <div class="small">${esc(t.date)} · ${esc(t.reason || "")}</div></div>
    ${t.pnl != null ? `<b class="${cls(t.pnl)} num">${t.pnl > 0 ? "+" : ""}${fmt(t.pnl)}</b>` : ""}</div>`;

function drawEquity() {
  const el = $("#eq");
  const p = D.paper;
  if (!el || !p || !window.LightweightCharts || p.equity_curve.length < 1) return;
  const ch = LightweightCharts.createChart(el, chartOpts(170));
  const a = ch.addLineSeries({ color: "#22d3ee", lineWidth: 2, priceLineVisible: false });
  a.setData(p.equity_curve.map((e) => ({ time: e.date, value: e.equity })));
  const k0 = p.equity_curve.find((e) => e.kospi)?.kospi;
  if (k0) {
    const b = ch.addLineSeries({ color: "#8a8fb8", lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
    b.setData(p.equity_curve.filter((e) => e.kospi).map((e) => ({ time: e.date, value: Math.round((p.start_cash * e.kospi) / k0) })));
  }
  ch.timeScale().fitContent();
}

/* 내 모의투자 — 휴대폰 안에 저장 */
const MY0 = { cash: 10000000, start: 10000000, pos: {}, hist: [] };
const my = () => store.get("tm_paper", structuredClone(MY0));
function renderMyPaper() {
  const m = my();
  let val = 0;
  const rows = Object.entries(m.pos).map(([code, x]) => {
    const now = priceOf(code) ?? x.avg;
    val += now * x.qty;
    const r = (now / x.avg - 1) * 100;
    const alert = now <= x.stop ? `<div class="small bad"><i class="fa-solid fa-triangle-exclamation"></i> 손절가(${fmt(x.stop)}) 아래 — 규칙대로면 팔 때</div>`
      : now >= x.target1 ? `<div class="small good"><i class="fa-solid fa-flag-checkered"></i> 1차 목표가(${fmt(x.target1)}) 도달 — 절반 익절 고려</div>` : "";
    return `
      <div class="card">
        <div class="row tap" data-code="${code}"><span class="name grow">${esc(x.name)}</span><b class="${cls(r)}">${pct(r)}</b></div>
        <div class="small">${x.qty}주 · 산 값 ${fmt(x.avg)} · 지금 <b class="${cls(r)}">${fmt(now)}</b> · 평가 ${fmt(now * x.qty)}원</div>
        <div class="small">손절 ${fmt(x.stop)} · 목표 ${fmt(x.target1)} / ${fmt(x.target2)}</div>${alert}
        <div class="btns"><button class="btn" data-msell="${code}" data-ratio="0.5">절반 팔기</button>
          <button class="btn red" data-msell="${code}" data-ratio="1">전부 팔기</button></div>
      </div>`;
  });
  const eq = m.cash + val;
  const sells = m.hist.filter((h) => h.side === "매도");
  const win = sells.length ? Math.round((sells.filter((h) => h.pnl > 0).length / sells.length) * 100) : null;
  return `
    <div class="card hl">
      <div class="small">가상 ${fmt(m.start / 10000)}만 원으로 연습 · 가격은 마지막 분석 시점 가격</div>
      <div class="row" style="margin-top:4px"><b style="font-size:calc(20px * var(--fs))" class="num">${fmt(eq)}원</b><b class="${cls(eq - m.start)}">${pct((eq / m.start - 1) * 100)}</b></div>
      <div class="stats" style="margin-top:8px">
        <div><b class="num">${fmt(m.cash)}</b><span>현금</span></div>
        <div><b class="num">${fmt(val)}</b><span>주식 평가</span></div>
        <div><b>${win == null ? "-" : win + "%"}</b><span>매도 ${sells.length}번 중 이익</span></div>
      </div>
    </div>
    <div class="note"><i class="fa-solid fa-hand-pointer"></i> 사는 방법: 종목을 눌러 상세 화면 아래의 "모의 매수" 버튼을 누르세요.</div>
    <div class="sec"><h2>보유 종목</h2></div>
    ${rows.join("") || `<div class="note">가진 종목이 없습니다.</div>`}
    <div class="sec"><h2>내 매매 기록</h2></div>
    <div class="card list">${m.hist.length ? m.hist.slice().reverse().map(tradeRow).join("") : `<div class="note">아직 매매가 없습니다.</div>`}</div>
    <div class="btns"><button class="btn red" data-act="reset-paper"><i class="fa-solid fa-rotate-left"></i> 처음부터 다시</button></div>`;
}
function myBuy(code, won) {
  const f = D.files[code];
  const price = priceOf(code) ?? f?.close;
  if (!price) return toast("가격 정보가 없습니다");
  const m = my();
  const fee = 0.00015;
  const qty = Math.floor(Math.min(won, m.cash) / (price * (1 + fee)));
  if (qty <= 0) return toast("현금이 부족합니다");
  const x = m.pos[code] || { name: f?.name || nameOf(code), qty: 0, avg: 0 };
  x.avg = (x.avg * x.qty + price * qty) / (x.qty + qty);
  x.qty += qty;
  if (f) Object.assign(x, { stop: f.lv.stop, target1: f.lv.target1, target2: f.lv.target2 });
  m.pos[code] = x;
  m.cash -= qty * price * (1 + fee);
  m.hist.push({ date: today(), name: x.name, side: "매수", qty, price, reason: f ? f.state.label + " 신호 때" : "" });
  store.set("tm_paper", m);
  toast(`${x.name} ${qty}주 모의 매수`);
}
function mySell(code, ratio) {
  const m = my();
  const x = m.pos[code];
  if (!x) return;
  const price = priceOf(code) ?? x.avg;
  const qty = ratio >= 1 ? x.qty : Math.max(1, Math.floor(x.qty * ratio));
  const fee = 0.002;
  m.cash += qty * price * (1 - fee);
  const pnl = Math.round((price * (1 - fee) - x.avg * 1.00015) * qty);
  m.hist.push({ date: today(), name: x.name, side: "매도", qty, price, pnl, reason: `${pct((price / x.avg - 1) * 100)}` });
  x.qty -= qty;
  if (x.qty <= 0) delete m.pos[code];
  store.set("tm_paper", m);
  toast(`${x.name} ${qty}주 모의 매도`);
  render();
}
const today = () => new Date().toLocaleDateString("sv-SE");

/* ---------- 탭 4: 성적표 ---------- */
function renderRecord() {
  const r = D.record;
  if (!r || !r.recent.length) return empty("성적표는 추천이 쌓이고 5거래일이 지나면 채워집니다", "fa-trophy");
  const box = (title, s) => `
    <div class="card">
      <div class="row"><b class="grow">${title}</b><span class="small">기록 ${s.count}건 · 5일 지난 ${s.n5}건</span></div>
      <div class="stats" style="margin-top:6px">
        <div><b>${s.win5 == null ? "-" : Math.round(s.win5) + "%"}</b><span>5일 뒤 이익 비율</span></div>
        <div><b class="${cls(s.avg5)}">${pct(s.avg5)}</b><span>5일 평균 수익</span></div>
        <div><b class="${cls(s.kospi5)}">${pct(s.kospi5)}</b><span>같은 때 코스피</span></div>
        <div><b class="${cls(s.avg20)}">${pct(s.avg20)}</b><span>20일 평균 수익</span></div>
        <div><b class="good">${s.hit == null ? "-" : Math.round(s.hit) + "%"}</b><span>1차 목표 달성</span></div>
        <div><b class="bad">${s.stopped == null ? "-" : Math.round(s.stopped) + "%"}</b><span>손절</span></div>
      </div>
    </div>`;
  return `
    <div class="note">지난 추천이 실제로 어떻게 됐는지 숨김 없이 보여 줍니다. 코스피보다 못하면 이 프로그램을 믿지 마세요.</div>
    ${box("오늘의 추천", r.summary.all)}${box("내 스타일 (쌍바닥+저평가)", r.summary.mystyle)}
    <div class="sec"><h2>최근 추천 결과</h2></div>
    <div class="card list">${r.recent.map((x) => `
      <div class="item" data-code="${x.code}">
        <div class="grow"><div>${esc(x.name)} <span class="small">${esc(x.kind)} · ${esc(x.state)}</span></div>
          <div class="small">${esc(x.date)} · ${fmt(x.entry)}원 · ${x.days}일 지남</div></div>
        <div style="text-align:right"><b class="${cls(x.ret_now)}">${pct(x.ret_now)}</b>
          <div class="small ${x.outcome === "목표 달성" ? "good" : x.outcome === "손절" ? "bad" : ""}">${esc(x.outcome)}</div></div>
      </div>`).join("")}</div>`;
}

/* ---------- 탭 5: 관심 ---------- */
function renderWatch() {
  const w = watch();
  if (!w.length) return empty("종목 상세 화면에서 ☆를 누르면 여기에 모입니다", "fa-star");
  return `<div class="sec"><h2>관심 종목</h2><small>${w.length}개</small></div>
    <div class="card list">${w.map((code) => {
      const a = D.today?.all?.find((x) => x.code === code);
      return `<div class="item" data-code="${code}">
        <span class="grow">${esc(a?.name || code)} <span class="code">${code}</span></span>
        ${a ? `<span class="num small ${cls(a.chg)}" data-px="${a.code}">${fmt(a.close)}</span><span class="num small ${cls(a.chg)}" data-pc="${a.code}">${pct(a.chg)}</span><span class="small">${a.total}점</span>${badge(a.state)}` : `<span class="small">오늘 분석 대상 아님</span>`}
      </div>`;
    }).join("")}</div>`;
}

const SHAPES = [
  ["double_bottom", "쌍바닥", "바닥을 찍고 반등했다가, 비슷한 높이에서 두 번째 바닥을 만든 뒤 다시 오르는 모양. 내가 가장 좋아하는 모양."],
  ["pullback", "눌림목", "오르던 종목이 잠깐 쉬며 20일선 근처까지 내려와, 거래량이 줄어든 채 지지받는 모양. 상승 중간에 타는 자리."],
  ["box_breakout", "박스권 돌파", "두 달쯤 좁은 가격대에 갇혀 있다가 거래량을 실어 위로 뚫은 모양."],
  ["golden_cross", "골든크로스", "짧은 이동평균선이 긴 이동평균선을 아래에서 위로 뚫은 모양. 추세가 바뀌는 신호."],
  ["aligned", "정배열 전환", "5·20·60·120일선이 위에서부터 차례로 정렬된 상승 추세 모양. '지금 만들어지는 중'을 켜면 최근 5일 안에 막 정배열로 바뀐 종목만 나옵니다."],
  ["rsi_rebound", "과매도 반등", "너무 많이 빠졌다(RSI 30 아래)가 막 반등하기 시작한 모양. 위험도 큼."],
];
/* 목록 한 줄 (모양 탭 · 내 스타일 공용) */
function stockRow(a, showProg) {
  return `
      <div class="item" ${a.file ? `data-code="${a.code}"` : ""}>
        <div class="grow">
          <div class="row"><span class="name">${esc(a.name)}</span><span class="code">${a.code}</span></div>
          <div class="small">${esc(a.industry || "")} · PER ${fmt(a.per, 1)} · PBR ${fmt(a.pbr, 2)} · ROE ${fmt(a.roe, 1)}%</div>
          <div class="small">기업가치 ${a.vs}점 ${a.gv ? '<span class="good">✔ 좋음</span>' : '<span class="bad">· 보통 이하</span>'}</div>
          <div class="small">매수 구간 <b class="good">${fmt(a.buy_low)}~${fmt(a.buy_high)}</b></div>
          <div>${a.pn.map((n) => `<span class="chip ${n.includes("쌍바닥") ? "db" : ""}">${esc(n)}</span>`).join("")}${a.pe?.length ? '<span class="chip" style="background:rgba(34,227,165,.15);color:var(--buy)">지금 형성 중</span>' : ""}</div>
          ${showProg && a.prog != null ? `<div class="small">반등 진행 ${a.prog}%</div><div class="bar" style="width:140px"><i style="width:${a.prog}%;background:var(--grad)"></i></div>` : ""}
        </div>
        <div style="text-align:right">
          <div class="price num ${cls(a.chg)}" data-px="${a.code}">${fmt(a.close)}</div>
          <div class="num small ${cls(a.chg)}" data-pc="${a.code}">${pct(a.chg)}</div>
          <div style="margin-top:3px">${badge(a.state)}</div><div class="small">${a.total}점</div>
        </div>
      </div>`;
}

/* ---------- 내 스타일 (내가 고르는 조건) ---------- */
const STYLE_DEFAULT = { shapes: ["double_bottom"], early: false, value: true, buy: false, news: true };
let myStyle = (() => { try { return { ...STYLE_DEFAULT, ...JSON.parse(localStorage.getItem("tm_style") || "{}") }; } catch { return { ...STYLE_DEFAULT }; } })();
let styleOpen = false;
const saveStyle = () => localStorage.setItem("tm_style", JSON.stringify(myStyle));
function styleList(t) {
  const s = myStyle;
  let list = t.all.filter((a) => a.state !== "매도");
  if (s.shapes.length) list = list.filter((a) => s.shapes.some((k) => (s.early ? a.pe : a.pk)?.includes(k)));
  if (s.value) list = list.filter((a) => a.gv);
  if (s.buy) list = list.filter((a) => a.state === "매수");
  if (s.news) list = list.filter((a) => (a.ns ?? 50) >= 40);
  const order = (a) => (a.state === "매수" ? 0 : 1);
  return list.sort((a, b) => order(a) - order(b) || (b.pe?.length ? 1 : 0) - (a.pe?.length ? 1 : 0) || b.total - a.total);
}
function styleSummary() {
  const s = myStyle;
  const names = s.shapes.map((k) => SHAPES.find((x) => x[0] === k)?.[1]).filter(Boolean);
  const parts = [names.length ? names.join(" / ") : "모양 상관없음"];
  if (s.early) parts.push("지금 형성 중");
  if (s.value) parts.push("기업가치 좋음");
  if (s.buy) parts.push("매수 신호만");
  return parts.join(" + ");
}
function renderStyle(t) {
  const list = styleList(t);
  const shown = list.slice(0, 12);
  const full = new Map([...t.picks, ...t.mystyle].map((p) => [p.code, p]));
  const on = (b) => (b ? "on" : "");
  const panel = styleOpen ? `
    <div class="card hl">
      <b>내가 좋아하는 모양 (여러 개 고를 수 있어요)</b>
      <div class="chips" style="margin-top:6px">${SHAPES.map(([k, n]) => `<button data-sty="shape:${k}" class="${on(myStyle.shapes.includes(k))}">${myStyle.shapes.includes(k) ? "✔ " : ""}${n}</button>`).join("")}</div>
      <div class="small" style="margin:8px 0 3px"><b>조건</b> (누르면 켜기/끄기)</div>
      <div class="btns">
        <button class="btn ${myStyle.early ? "pri" : ""}" data-sty="early">${myStyle.early ? "✔ " : ""}지금 만들어지는 중인 것만</button>
        <button class="btn ${myStyle.value ? "pri" : ""}" data-sty="value">${myStyle.value ? "✔ " : ""}기업가치 좋은 것만</button>
        <button class="btn ${myStyle.buy ? "pri" : ""}" data-sty="buy">${myStyle.buy ? "✔ " : ""}매수 신호만</button>
        <button class="btn ${myStyle.news ? "pri" : ""}" data-sty="news">${myStyle.news ? "✔ " : ""}나쁜 뉴스 제외</button>
      </div>
      <div class="small" style="margin-top:6px">매도 신호 종목은 항상 뺍니다. 모양을 하나도 안 고르면 모양은 따지지 않습니다. 뉴스는 AI가 읽은 후보 종목만 판단되고, 나머지는 보통으로 칩니다. 선택은 이 휴대폰에 저장됩니다.</div>
      <div class="btns"><button class="btn" data-sty="reset">처음 설정(쌍바닥 + 기업가치)으로</button></div>
    </div>` : "";
  return `
    <div class="sec"><h2><i class="fa-solid fa-heart-pulse" style="color:var(--cyan)"></i> 내 스타일</h2>
      <small>${esc(styleSummary())}</small></div>
    <div class="btns" style="margin:0 0 6px"><button class="btn ${styleOpen ? "pri" : ""}" data-sty="open"><i class="fa-solid fa-sliders"></i> ${styleOpen ? "설정 닫기" : "내 스타일 정하기"}</button></div>
    ${panel}
    ${list.length ? `<div class="small" style="margin:0 2px 6px">조건에 맞는 종목 ${list.length}개${list.length > shown.length ? ` 중 ${shown.length}개 (매수 신호 → 지금 형성 중 → 점수 순)` : " (매수 신호 → 지금 형성 중 → 점수 순)"}</div>
      ${shown.map((a) => (full.has(a.code) ? card(full.get(a.code), true) : `<div class="card list">${stockRow(a, a.pk.includes("double_bottom"))}</div>`)).join("")}`
      : `<div class="note">지금 조건에 맞는 종목이 없습니다. 조건을 줄여 보세요(예: "매수 신호만"이나 "지금 만들어지는 중"을 끄기).</div>`}`;
}

function renderShape() {
  const t = D.today;
  if (!t) return empty("분석 결과가 없습니다", "fa-cloud-arrow-down");
  const has = (a, k) => (shapeEarly ? a.pe?.includes(k) : a.pk?.includes(k));
  const cnt = (k) => t.all.filter((a) => has(a, k) && (!shapeValue || a.gv)).length;
  const info = SHAPES.find((x) => x[0] === shape);
  let list = t.all.filter((a) => has(a, shape));
  if (shapeBuyOnly) list = list.filter((a) => a.state === "매수");
  if (shapeValue) list = list.filter((a) => a.gv);
  list.sort((a, b) => (a.state === "매수" ? 0 : a.state === "관망" ? 1 : 2) - (b.state === "매수" ? 0 : b.state === "관망" ? 1 : 2) || b.total - a.total);
  return `
    <div class="note">오늘 분석한 ${t.universe}종목 중 차트 모양이 잡힌 종목을 모양별로 모았습니다.</div>
    <div class="chips">${SHAPES.map(([k, n]) => `<button data-shape="${k}" class="${k === shape ? "on" : ""}">${n} <small>${cnt(k)}</small></button>`).join("")}</div>
    <div class="card hl"><b>${info[1]}</b><div class="small" style="margin-top:3px">${info[2]}</div>
      <div class="btns"><button class="btn ${shapeEarly ? "pri" : ""}" data-searly="1">${shapeEarly ? "✔ " : ""}지금 만들어지는 중인 것만</button>
        <button class="btn ${shapeValue ? "pri" : ""}" data-svalue="1">${shapeValue ? "✔ " : ""}기업가치 좋은 것만</button>
        <button class="btn ${shapeBuyOnly ? "pri" : ""}" data-sbuy="1">${shapeBuyOnly ? "✔ " : ""}매수 신호만</button></div>
      ${shapeValue ? `<div class="small" style="margin-top:6px">기업가치 좋음 = 흑자(PER 0 초과)이면서 <b>PER이 업종 평균보다 낮거나 PBR 1.2 미만</b>, ROE 5% 이상, 부채비율 200% 미만.</div>` : ""}
      <div class="small" style="margin-top:6px">${shapeEarly ? "이미 상승이 많이 진행된 종목은 빼고, 모양이 막 만들어지는 중이거나 임박한 종목만 보여 줍니다." : "이미 완성돼서 진행된 종목도 모두 보여 줍니다."}</div></div>
    <div class="sec"><h2>${info[1]} 종목</h2><small>${list.length}개 · 매수 신호 → 점수 순</small></div>
    <div class="card list">${list.map((a) => stockRow(a, shape === "double_bottom")).join("") || `<div class="note">해당하는 종목이 없습니다.</div>`}</div>
    <div class="disclaimer">모양이 보인다고 반드시 오르지는 않습니다. 상세 화면의 약점·손절가를 꼭 확인하세요.</div>`;
}

function renderHelp() {
  const t = D.today;
  return `
  <div class="sheet-head"><button class="icon-btn" data-act="close-help" aria-label="닫기"><i class="fa-solid fa-chevron-left"></i></button><b>도움말 · 판단 기준</b></div>
  <div class="sheet-body help">
    <h3>매수 / 관망 / 매도는 이렇게 정합니다</h3>
    <p><span class="badge b-buy">매수</span> 아래를 <b>모두</b> 만족할 때만</p>
    <ul><li>차트 점수 55점 이상 (쌍바닥·눌림목 같은 좋은 모양)</li><li>지금 가격이 <b>매수 구간 안</b> (구간 위쪽 끝 +2% 이내)</li>
      <li>기대수익 ÷ 위험(손절까지 폭) ≥ 1.3배</li><li>손절 폭이 -10% 이내</li><li>데드크로스 없음, 과열(RSI 75 이상) 아님</li></ul>
    <p><span class="badge b-wait">관망</span> 모양은 괜찮지만 위 조건 중 하나가 부족할 때. 가장 흔한 이유는 <b>이미 올라서 매수 구간보다 위</b>인 경우입니다. 카드의 "ⓘ" 문장에 부족한 이유가 적혀 있고, 구간 아래로 내려오면 매수로 바뀝니다.</p>
    <p><span class="badge b-sell">매도</span> 5일선이 20일선 아래로 꺾이고 가격도 20일선 아래일 때, 역배열(하락 추세)일 때, 또는 RSI 80 이상 과열일 때. 이 상태는 새로 사지 않습니다.</p>

    <h3>종합점수 (100점)</h3>
    <ul><li>기업가치 30% — PER·PBR·ROE·부채비율·이익 증가율, 업종 평균과 비교</li><li>차트 35% — 쌍바닥을 가장 크게 반영</li>
      <li>뉴스 20% — Claude가 호재·악재를 비판적으로 판단</li><li>미국장 15% — 간밤 관련 업종 등락</li></ul>
    <p>60점 미만은 추천하지 않고, 기대수익/위험이 낮으면 점수를 깎습니다.</p>

    <h3>AI 뉴스는 언제 가져오나</h3>
    <p>평일 <b>7:40 · 8:40 · 10:00 · 12:00 · 14:00 · 15:20 · 17:40 · 19:40</b>에 자동으로 분석하면서 그때 가져옵니다. (GitHub 사정으로 몇 분 늦을 수 있습니다.) 점수 상위 후보 약 60~75종목의 최근 4일 뉴스와 오늘의 '특징주' 기사를 모아 Claude가 한 번에 판단합니다. 화면 맨 위 "분석 ○○" 시각이 마지막 갱신 시각입니다. 장중 새 뉴스는 다음 분석 때 반영됩니다.</p>

    <h3>차트 모양</h3>
    <ul>${SHAPES.map(([, n, d]) => `<li><b>${n}</b> — ${d}</li>`).join("")}</ul>
    <p><b>"지금 형성 중"</b>이란 모양이 이미 끝난 게 아니라 <b>지금 만들어지는 단계</b>라는 뜻입니다. 쌍바닥은 두 번째 바닥 근처(반등 진행 25% 미만), 박스권은 위쪽 끝 3% 이내, 골든크로스는 5일선이 20일선 1% 아래까지 올라온 때, 정배열은 최근 5일 안에 막 바뀐 때입니다. 이 단계는 이탈하면 바로 손절해야 하고, 바닥을 지키면 가장 유리합니다.</p>
    <p>"모양" 탭에서 모양별로 종목을 모아 볼 수 있고, 종목 상세에서 일봉·주봉·월봉을 바꿔 볼 수 있습니다.</p>

    <h3>가격 표시</h3>
    <p>전일 종가보다 오르면 <b class="up">빨강</b>, 내리면 <b class="down">파랑</b>입니다. ${liveOn ? "지금은 약 7초마다 실시간으로 바뀝니다." : "지금은 분석 시점 가격입니다(실시간 중계기를 연결하면 실시간)."}</p>
    <h3>잊지 마세요</h3>
    <p>이 프로그램은 판단을 돕는 참고용이며 수익을 보장하지 않습니다. 손절가를 지키고, 성적표와 모의투자로 먼저 검증하세요.</p>
  </div>`;
}

const empty = (msg, icon) => `<div class="empty"><i class="fa-solid ${icon}"></i>${esc(msg)}</div>`;

/* ---------- 종목 상세 ---------- */
let curStock = null;
let chartRef = null;
async function openDetail(code) {
  tfNow = "일";
  const el = $("#detail");
  el.hidden = false;
  el.innerHTML = `<div class="sheet-head"><button class="icon-btn" data-act="close-detail"><i class="fa-solid fa-chevron-left"></i></button><b>불러오는 중…</b></div>`;
  const s = D.files[code] || (D.files[code] = await get(`stocks/${code}.json`));
  if (!s) {
    el.innerHTML = `<div class="sheet-head"><button class="icon-btn" data-act="close-detail"><i class="fa-solid fa-chevron-left"></i></button><b>${esc(nameOf(code))}</b></div>
      ${empty("이 종목은 오늘 상세 분석 대상(상위 300개)에 들지 않았습니다", "fa-circle-question")}`;
    return;
  }
  const on = watch().includes(code);
  const lv = s.lv;
  const f = s.fund_full || {};
  const ia = s.industry_avg || {};
  const g = (v, good, bad) => (v == null ? "" : good(v) ? "good" : bad(v) ? "bad" : "");
  el.innerHTML = `
    <div class="sheet-head">
      <button class="icon-btn" data-act="close-detail" aria-label="뒤로"><i class="fa-solid fa-chevron-left"></i></button>
      <div class="grow"><div class="name">${esc(s.name)} <span class="code">${code} · ${esc(s.market)}</span></div>
        <div class="row"><span class="price num ${cls(s.chg)}" data-px="${code}" style="font-size:calc(17px * var(--fs))">${fmt(s.close)}</span><span class="${cls(s.chg)} small" data-pc="${code}">${pct(s.chg)}</span><span class="small">· ${esc(s.bar_date)}</span></div></div>
      <button class="icon-btn star ${on ? "on" : ""}" data-star="${code}" aria-label="관심"><i class="fa-${on ? "solid" : "regular"} fa-star"></i></button>
    </div>
    <div class="sheet-body">
      <div class="card hl">
        <div class="row">${scoreRing(s.total)}<div class="grow"><div class="row">${badge(s.state)}<span class="small">${esc(lv.basis)} 기준</span></div>
          <div class="stw" style="margin:2px 0 0">${esc(s.state.why)}</div></div></div>
        <div class="lv">
          <div class="buyz"><b>${fmt(lv.buy_low)}~${fmt(lv.buy_high)}</b><span>매수 구간</span></div>
          <div class="stop"><b>${fmt(lv.stop)}</b><span>손절 ${lv.stop_pct}%</span></div>
          <div class="tg"><b>${fmt(lv.target1)}</b><span>1차 +${lv.t1_pct}%</span></div>
          <div class="tg"><b>${fmt(lv.target2)}</b><span>2차 +${lv.t2_pct}%</span></div>
        </div>
        <div class="small" style="margin-top:4px">기대수익/위험 ${lv.rr}배 · RSI ${fmt(s.rsi, 0)}</div>
      </div>

      <div class="card" style="padding:8px 6px">
        <div class="tfseg">${["일", "주", "월"].map((x) => `<button data-tf="${x}" class="${x === tfNow ? "on" : ""}">${x}봉</button>`).join("")}</div>
        <div id="chart" class="chart"></div>
        <div class="legend"><span id="lg"></span>
          <span><i style="background:var(--buy)"></i>매수 구간</span><span><i style="background:var(--sell)"></i>손절</span><span><i style="background:var(--cyan)"></i>목표</span>
          <span>▲매수 ▼매도 = 과거 신호</span></div>
      </div>

      <div class="card"><b><i class="fa-solid fa-shapes" style="color:var(--cyan)"></i> 찾은 차트 모양</b>
        <ul class="why">${(s.patterns_full || []).map((p) => `<li><b>${esc(p.name)}</b> — ${esc(p.desc)}</li>`).join("") || "<li>뚜렷한 모양 없음</li>"}</ul></div>

      <div class="card"><b><i class="fa-solid fa-triangle-exclamation" style="color:var(--warn)"></i> 약점 · 위험 (사기 전에 꼭)</b>
        <ul class="why">${(s.risks || []).map((r) => `<li class="risk">${esc(r)}</li>`).join("") || "<li>특별히 눈에 띄는 위험 요인 없음 — 그래도 손절가는 지키세요</li>"}</ul></div>

      <div class="card"><b><i class="fa-solid fa-right-from-bracket" style="color:var(--sell)"></i> 언제 팔까</b>
        <ul class="why">${(s.sell_rules || []).map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>

      <div class="card"><b><i class="fa-solid fa-building-columns" style="color:var(--violet)"></i> 기업가치</b>
        <div class="kv" style="margin-top:6px">
          <span class="h">지표</span><span class="h">이 회사</span><span class="h">업종 평균</span>
          <span>PER (주가÷이익)</span><span class="${g(f.per, (v) => v > 0 && ia.per && v < ia.per, (v) => v <= 0 || (ia.per && v > ia.per * 1.5))}">${fmt(f.per, 2)}배</span><span>${fmt(ia.per, 2)}배</span>
          <span>추정 PER (내년 예상)</span><span>${fmt(f.fwd_per, 2)}배</span><span></span>
          <span>PBR (주가÷자산)</span><span class="${g(f.pbr, (v) => v < 1, (v) => v > 4)}">${fmt(f.pbr, 2)}배</span><span>${fmt(ia.pbr, 2)}배</span>
          <span>ROE (자기자본 수익률)</span><span class="${g(f.roe, (v) => v >= 10, (v) => v < 0)}">${fmt(f.roe, 2)}%</span><span></span>
          <span>EPS (주당 이익)</span><span>${fmt(f.eps)}원</span><span></span>
          <span>BPS (주당 자산)</span><span>${fmt(f.bps)}원</span><span></span>
          <span>배당수익률</span><span class="${g(f.div_yield, (v) => v >= 3, () => false)}">${fmt(f.div_yield, 2)}%</span><span></span>
          <span>부채비율</span><span class="${g(f.debt_ratio, (v) => v < 100, (v) => v > 200)}">${fmt(f.debt_ratio, 1)}%</span><span></span>
          <span>영업이익률</span><span>${fmt(f.op_margin, 1)}%</span><span></span>
          <span>영업이익 증가율</span><span class="${g(f.op_growth, (v) => v > 0, (v) => v < 0)}">${pct(f.op_growth, 1)}</span><span></span>
          <span>매출 증가율</span><span class="${g(f.sales_growth, (v) => v > 0, (v) => v < 0)}">${pct(f.sales_growth, 1)}</span><span></span>
        </div>
        <ul class="why">${(s.why_value_all || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>

      <div class="card"><b><i class="fa-solid fa-newspaper" style="color:var(--cyan)"></i> 뉴스 · 찌라시</b>
        ${s.judge ? `<div style="margin-top:5px"><span class="badge ${s.judge.tag === "호재" ? "b-buy" : s.judge.tag === "악재" ? "b-sell" : "b-wait"}">${esc(s.judge.tag)} ${s.judge.score > 0 ? "+" : ""}${s.judge.score}</span>
          <span class="small">${s.judge.by === "AI" ? "Claude 판단" : "단어 분석"}${s.judge.rumor ? " · 찌라시성" : ""}</span>
          <div style="margin-top:4px">${esc(s.judge.summary)}</div>
          ${s.judge.risk ? `<div class="small bad" style="margin-top:2px"><i class="fa-solid fa-circle-exclamation"></i> ${esc(s.judge.risk)}</div>` : ""}</div>` : `<div class="small" style="margin-top:4px">이 종목은 뉴스 판단 후보가 아니었습니다.</div>`}
        <div class="list" style="margin-top:4px">${(s.news_list || []).map((n) => `
          <a class="item" ${n.url ? `href="${esc(n.url)}" target="_blank" rel="noopener"` : ""}><div class="grow"><div>${esc(n.title)}</div><div class="small">${esc(n.office || "")} · ${esc(n.time)}</div></div></a>`).join("")}</div></div>

      <div class="card"><b><i class="fa-solid fa-gauge" style="color:var(--violet)"></i> 점수 내역</b>
        ${[["기업가치", s.scores.value, 30], ["차트", s.scores.chart, 35], ["뉴스", s.scores.news, 20], ["미국장", s.scores.us, 15]].map(([n, v, w]) => `
          <div class="row" style="margin-top:6px"><span style="width:calc(84px * var(--fs));white-space:nowrap" class="small">${n} (${w}%)</span><div class="bar grow" style="margin:0"><i style="width:${v}%;background:var(--grad)"></i></div><b style="min-width:26px;text-align:right">${v}</b></div>`).join("")}
      </div>

      <div class="card"><b><i class="fa-solid fa-gamepad" style="color:var(--buy)"></i> 모의 매수 (내 모의투자)</b>
        <div class="small">지금가 ${fmt(s.close)}원으로 가상 매수합니다. 실제 돈은 쓰이지 않습니다.</div>
        <div class="btns"><button class="btn" data-mbuy="${code}" data-won="100000">10만 원어치</button>
          <button class="btn" data-mbuy="${code}" data-won="500000">50만 원어치</button>
          <button class="btn pri" data-mbuy="${code}" data-won="1000000">100만 원어치</button></div></div>
    </div>`;
  el.scrollTop = 0;
  curStock = s;
  drawStock(s);
  pollNow();
}

const chartOpts = (h) => ({
  height: h,
  layout: { background: { color: "transparent" }, textColor: "#8a8fb8", fontSize: 10, fontFamily: "Pretendard Variable, sans-serif" },
  grid: { vertLines: { color: "rgba(255,255,255,.035)" }, horzLines: { color: "rgba(255,255,255,.035)" } },
  rightPriceScale: { borderVisible: false },
  timeScale: { borderVisible: false },
  crosshair: { mode: 0 },
  localization: { priceFormatter: (p) => Math.round(p).toLocaleString("ko-KR") },
});

function drawStock(s) {
  const el = $("#chart");
  if (!el || !window.LightweightCharts) return;
  if (chartRef) { try { chartRef.ch.remove(); } catch {} chartRef = null; }
  el.innerHTML = "";
  const T = s.tf[tfNow];
  const ch = LightweightCharts.createChart(el, chartOpts(300));
  const cs = ch.addCandlestickSeries({ upColor: "#ff4d6d", downColor: "#4d8dff", borderVisible: false, wickUpColor: "#ff4d6d", wickDownColor: "#4d8dff" });
  cs.setData(T.candles.map(([time, open, high, low, close]) => ({ time, open, high, low, close })));
  const vol = ch.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "", color: "rgba(139,92,255,.35)" });
  vol.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
  vol.setData(T.candles.map(([time, o, , , c, v]) => ({ time, value: v, color: c >= o ? "rgba(255,77,109,.3)" : "rgba(77,141,255,.3)" })));
  T.lines.forEach((ln) => {
    const l = ch.addLineSeries({ color: ln.color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    l.setData(ln.data.map(([time, value]) => ({ time, value })));
  });
  $("#lg").innerHTML = T.lines.map((ln) => `<span><i style="background:${ln.color}"></i>${ln.name}</span>`).join(" ");
  const pl = (price, color, title, style = 2) => cs.createPriceLine({ price, color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title });
  pl(s.lv.buy_low, "#22e3a5", "매수↓");
  pl(s.lv.buy_high, "#22e3a5", "매수↑");
  pl(s.lv.stop, "#ff5c7a", "손절", 0);
  pl(s.lv.target1, "#22d3ee", "1차");
  pl(s.lv.target2, "#22d3ee", "2차");
  if (tfNow === "일") {
    const mk = (s.markers || []).map((m) => m.type === "buy"
      ? { time: m.time, position: "belowBar", color: "#22e3a5", shape: "arrowUp", text: "" }
      : { time: m.time, position: "aboveBar", color: "#ff5c7a", shape: "arrowDown", text: "" });
    const db = s.double_bottom?.points;
    if (db) {
      mk.push({ time: db.b1[0], position: "belowBar", color: "#22d3ee", shape: "circle", text: "바닥1" });
      mk.push({ time: db.b2[0], position: "belowBar", color: "#22d3ee", shape: "circle", text: "바닥2" });
      mk.push({ time: db.neck[0], position: "aboveBar", color: "#22d3ee", shape: "circle", text: "넥라인" });
      pl(s.double_bottom.neck, "rgba(34,211,238,.5)", "넥", 1);
    }
    const times = new Set(T.candles.map((c) => c[0]));
    cs.setMarkers(mk.filter((m) => times.has(m.time)).sort((a, b) => (a.time < b.time ? -1 : 1)));
  }
  const n = T.candles.length;
  const show = { 일: 90, 주: 104, 월: 72 }[tfNow];
  ch.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - show), to: n + 2 });
  chartRef = { ch, cs, T };
}

/* ---------- 검색 ---------- */
function renderSearch() {
  const q = $("#q").value.trim();
  const all = D.today?.all || [];
  const hit = q ? all.filter((a) => a.name.includes(q) || a.code.includes(q)) : all.slice(0, 40);
  $("#results").innerHTML = hit.slice(0, 80).map((a) => `
    <div class="item" data-code="${a.code}"><span class="grow">${esc(a.name)} <span class="code">${a.code}</span></span>
      <span class="num small ${cls(a.chg)}" data-px="${a.code}">${fmt(a.close)}</span><span class="num small ${cls(a.chg)}" data-pc="${a.code}">${pct(a.chg)}</span><span class="small">${a.total}점</span>${badge(a.state)}</div>`).join("")
    || `<div class="empty">찾는 종목이 분석 대상에 없습니다</div>`;
}

/* ---------- 실시간 시세 (중계기 주소가 config.js에 있을 때만) ---------- */
function liveCodes() {
  const set = new Set([...document.querySelectorAll("[data-px]")].map((e) => e.dataset.px));
  if (curStock && !$("#detail").hidden) set.add(curStock.code);
  Object.keys(my().pos).forEach((c) => set.add(c));
  (D.paper?.positions || []).forEach((p) => set.add(p.code));
  return [...set].slice(0, 40);
}
let polling = false;
async function pollNow() {
  const api = window.TM_PRICE_API;
  if (!api || polling || document.hidden) return;
  const codes = liveCodes();
  if (!codes.length) return;
  polling = true;
  try {
    const r = await fetch(`${api}?codes=${codes.join(",")}`, { cache: "no-store" });
    const j = await r.json();
    const datas = j?.result?.areas?.[0]?.datas || [];
    let open = false;
    for (const d of datas) {
      const prev = d.sv, now = d.nv;
      LIVE[d.cd] = { price: now, chg: prev ? ((now - prev) / prev) * 100 : 0, open: d.ov, high: d.hv, low: d.lv, ms: d.ms };
      if (d.ms === "OPEN") open = true;
    }
    LIVE._time = new Date().toLocaleTimeString("ko-KR", { hour12: false });
    LIVE._open = open;
    if (datas.length) { liveOn = true; paintLive(); }
  } catch { /* 실패하면 직전 값 유지 */ }
  polling = false;
}
function paintLive() {
  const paint = (el, text, c) => {
    if (el.textContent !== text) { el.textContent = text; }
    el.classList.remove("up", "down", "flat");
    el.classList.add(c);
  };
  document.querySelectorAll("[data-px]").forEach((el) => {
    const l = LIVE[el.dataset.px];
    if (l) paint(el, fmt(l.price), cls(l.chg));
  });
  document.querySelectorAll("[data-pc]").forEach((el) => {
    const l = LIVE[el.dataset.pc];
    if (l) paint(el, pct(l.chg), cls(l.chg));
  });
  setMeta();
  if (chartRef && tfNow === "일" && curStock && LIVE[curStock.code]) {
    const l = LIVE[curStock.code];
    try { chartRef.cs.update({ time: today(), open: l.open, high: l.high, low: l.low, close: l.price }); } catch {}
  }
}
function startLive() {
  if (!window.TM_PRICE_API) return;
  const loop = async () => {
    await pollNow();
    setTimeout(loop, LIVE._open === false ? 60000 : 7000);   // 장이 닫혀 있으면 1분마다
  };
  loop();
  document.addEventListener("visibilitychange", () => { if (!document.hidden) pollNow(); });
}

/* ---------- 당겨서 새로고침 (홈 화면 앱에서는 폰 기본 기능이 막혀 있어 직접 만듦) ---------- */
async function refreshAll() {
  const ind = $("#ptr");
  ind.textContent = "불러오는 중…";
  ind.style.transform = "translateY(0)";
  const open = curStock && !$("#detail").hidden ? curStock.code : null;
  D.files = {};
  await loadData();
  setMeta();
  if (open) await openDetail(open); else render();
  if (!$("#help").hidden) $("#help").innerHTML = renderHelp();
  if (!$("#search").hidden) renderSearch();
  pollNow();
  ind.style.transform = "";
  toast(D.today ? `새로고침 완료 · 분석 ${D.today.updated}` : "자료를 불러오지 못했습니다");
}
(function pullToRefresh() {
  let y0 = null, dy = 0, busy = false;
  const ind = () => $("#ptr");
  const scroller = () => {
    for (const id of ["#detail", "#help", "#search"]) { const s = $(id); if (!s.hidden) return s; }
    return null;                               // 겹친 화면이 없으면 페이지 전체
  };
  const atTop = () => { const s = scroller(); return (s ? s.scrollTop : window.scrollY) <= 0; };
  document.addEventListener("touchstart", (e) => {
    if (busy || e.touches.length !== 1 || !atTop()) { y0 = null; return; }
    y0 = e.touches[0].clientY; dy = 0;
  }, { passive: true });
  document.addEventListener("touchmove", (e) => {
    if (y0 == null || busy) return;
    dy = e.touches[0].clientY - y0;
    if (dy <= 0) { ind().style.transform = ""; return; }
    if (!atTop()) { y0 = null; return; }
    if (e.cancelable) e.preventDefault();
    const pull = Math.min(dy * 0.5, 90);
    ind().style.transform = `translateY(${pull}px)`;
    ind().textContent = dy > 110 ? "놓으면 새로고침" : "↓ 당겨서 새로고침";
  }, { passive: false });
  document.addEventListener("touchend", async () => {
    if (y0 == null) return;
    const go = dy > 110;
    y0 = null;
    if (!go) { ind().style.transform = ""; return; }
    busy = true;
    try { await refreshAll(); } finally { busy = false; }
  });
})();

/* ---------- 누르기 처리 (모두 한 번 누르기) ---------- */
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-tab],[data-act],[data-code],[data-star],[data-mbuy],[data-msell],[data-pmode],[data-shape],[data-sty],[data-sbuy],[data-svalue],[data-searly],[data-tf]");
  if (!t) return;
  if (t.dataset.tab) {
    ["#detail", "#search", "#help"].forEach((s) => { $(s).hidden = true; });
    $("#detail").innerHTML = ""; curStock = null;
    tab = t.dataset.tab; render(); pollNow(); return;
  }
  if (t.dataset.shape) { shape = t.dataset.shape; render(); pollNow(); return; }
  if (t.dataset.sty) {
    const k = t.dataset.sty;
    if (k === "open") styleOpen = !styleOpen;
    else if (k === "reset") myStyle = { ...STYLE_DEFAULT };
    else if (k.startsWith("shape:")) { const s = k.slice(6); myStyle.shapes = myStyle.shapes.includes(s) ? myStyle.shapes.filter((x) => x !== s) : [...myStyle.shapes, s]; }
    else myStyle[k] = !myStyle[k];
    saveStyle(); render(); pollNow(); return;
  }
  if (t.dataset.svalue) { shapeValue = !shapeValue; render(); pollNow(); return; }
  if (t.dataset.searly) { shapeEarly = !shapeEarly; render(); pollNow(); return; }
  if (t.dataset.sbuy) { shapeBuyOnly = !shapeBuyOnly; render(); pollNow(); return; }
  if (t.dataset.tf) {
    tfNow = t.dataset.tf;
    document.querySelectorAll("[data-tf]").forEach((b) => b.classList.toggle("on", b.dataset.tf === tfNow));
    if (curStock) drawStock(curStock);
    return;
  }
  if (t.dataset.pmode) { paperMode = t.dataset.pmode; render(); return; }
  if (t.dataset.star) {
    const c = t.dataset.star, w = watch();
    const i = w.indexOf(c);
    i >= 0 ? w.splice(i, 1) : w.push(c);
    store.set("tm_watch", w);
    t.classList.toggle("on", i < 0);
    t.innerHTML = `<i class="fa-${i < 0 ? "solid" : "regular"} fa-star"></i>`;
    toast(i < 0 ? "관심 종목에 넣었습니다" : "관심 종목에서 뺐습니다");
    return;
  }
  if (t.dataset.mbuy) { myBuy(t.dataset.mbuy, +t.dataset.won); return; }
  if (t.dataset.msell) { mySell(t.dataset.msell, +t.dataset.ratio); return; }
  const act = t.dataset.act;
  if (act === "font-up" || act === "font-down") {
    const i = applyFs(store.get("tm_fs", 2) + (act === "font-up" ? 1 : -1));
    toast(`글씨 크기 ${Math.round(FS_STEPS[i] * 100)}%`);
    return;
  }
  if (act === "help") { $("#help").innerHTML = renderHelp(); $("#help").hidden = false; return; }
  if (act === "close-help") { $("#help").hidden = true; return; }
  if (act === "close-detail") { $("#detail").hidden = true; $("#detail").innerHTML = ""; curStock = null; if (tab === "watch" || tab === "paper") render(); return; }
  if (act === "search") { $("#search").hidden = false; renderSearch(); pollNow(); return; }
  if (act === "close-search") { $("#search").hidden = true; return; }
  if (act === "reset-paper") {
    if (confirm("내 모의투자를 처음(1,000만 원)부터 다시 시작할까요?")) { store.set("tm_paper", structuredClone(MY0)); render(); }
    return;
  }
  if (t.dataset.code) { e.preventDefault(); openDetail(t.dataset.code); }
});
$("#q").addEventListener("input", renderSearch);
window.addEventListener("popstate", () => { $("#detail").hidden = true; });

boot();
