const CACHE_NAME = "rn-ytprio-1797193772";
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(["./", "./dns-shield.html", "./privacy.html"])));
});
self.addEventListener("fetch", (e) => {
  if (e.request.url.includes("/api/") || e.request.url.includes("/v1/")) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
