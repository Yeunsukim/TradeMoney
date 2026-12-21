// TradeMoney 실시간 시세 중계기 (Cloudflare Workers, 무료)
// 휴대폰 화면이 네이버 시세를 직접 부르면 막혀서, 이 중계기가 대신 받아 전달합니다.
// 사용: GET https://<주소>/?codes=005930,000660  (종목 번호 6자리, 최대 40개)

const ALLOWED_ORIGINS = ["https://yeunsukim.github.io", "http://localhost:8765", "http://127.0.0.1:8765"];
const NAVER = "https://polling.finance.naver.com/api/realtime?query=SERVICE_ITEM:";

export default {
  async fetch(request) {
    const origin = request.headers.get("Origin") || "";
    const cors = {
      "Access-Control-Allow-Origin": ALLOWED_ORIGINS.includes(origin) ? origin : ALLOWED_ORIGINS[0],
      "Access-Control-Allow-Methods": "GET, OPTIONS",
      "Vary": "Origin",
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });

    const codes = (new URL(request.url).searchParams.get("codes") || "")
      .split(",").map((c) => c.trim()).filter((c) => /^\d{6}$/.test(c)).slice(0, 40);
    if (!codes.length) return new Response('{"error":"codes 필요"}', { status: 400, headers: { ...cors, "Content-Type": "application/json" } });

    const r = await fetch(NAVER + codes.join(","), {
      headers: { "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36" },
      cf: { cacheTtl: 3, cacheEverything: true },     // 같은 요청은 3초 동안 한 번만 네이버에 묻기
    });
    return new Response(r.body, { status: r.status, headers: { ...cors, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=3" } });
  },
};
