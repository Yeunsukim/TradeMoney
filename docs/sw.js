// 오프라인 저장 — 화면 파일은 저장해 두고, 분석 결과(data/)는 항상 새로 받되 인터넷이 없으면 마지막 것을 보여 준다.
const CACHE = "tm-v1";
const SHELL = ["./", "index.html", "app.css", "app.js", "manifest.json", "icon.svg"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET") return;
  // 같은 사이트 파일은 '새로 받기 → 실패하면 저장본'
  if (url.origin === location.origin) {
    const key = url.pathname.includes("/data/") ? new Request(url.origin + url.pathname) : e.request;
    e.respondWith(
      fetch(e.request).then((r) => {
        const copy = r.clone();
        caches.open(CACHE).then((c) => c.put(key, copy));
        return r;
      }).catch(() => caches.match(key))
    );
  }
});
