// Guarda la app en el teléfono para que funcione sin internet.
const VERSION = "cav-v2";
const BASE = ["./", "./index.html", "./manifest.webmanifest", "./privacidad.html",
  "./icons/icon-192.png", "./icons/icon-512.png", "./icons/apple-touch-icon.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(BASE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((ks) => Promise.all(ks.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  const propio = url.origin === self.location.origin;
  // Páginas y datos: primero internet, y si no hay, lo guardado.
  if (propio && (req.mode === "navigate" || url.pathname.includes("/data/"))) {
    e.respondWith(fetch(req).then((r) => {
      if (r.ok) { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(req, copia)); }
      return r;
    }).catch(() => caches.match(req).then((r) => r || caches.match("./index.html"))));
    return;
  }
  // Íconos y letras: primero lo guardado.
  e.respondWith(caches.match(req).then((r) => r || fetch(req).then((res) => {
    if (res.ok || res.type === "opaque") { const copia = res.clone(); caches.open(VERSION).then((c) => c.put(req, copia)); }
    return res;
  })));
});
