const isLocal = ["127.0.0.1", "localhost", "[::1]"].includes(self.location.hostname);
const unavailableMessage = isLocal
  ? "Jalal Tailors could not connect to the server on this computer. Run py server.py in the VS Code terminal, keep it open, then reload this page.\n\nجلال ٹیلرز کھولنے کے لیے VS Code کے ٹرمینل میں py server.py چلائیں، پھر یہ صفحہ دوبارہ کھولیں۔"
  : "Jalal Tailors is unavailable. Check your internet connection and try again. If the connection works, check that the website server is running.\n\nجلال ٹیلرز دستیاب نہیں ہے۔ انٹرنیٹ چیک کریں اور دوبارہ کوشش کریں۔";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", event => {
  if (event.request.mode === "navigate") {
    event.respondWith(fetch(event.request).catch(() => new Response(unavailableMessage, {
      status: 503,
      headers: {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"},
    })));
  }
});
