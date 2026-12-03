self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", event => {
  if (event.request.mode === "navigate") {
    event.respondWith(fetch(event.request).catch(() => new Response(
      "Connect to the internet to open Jalal Tailors. جلال ٹیلرز کھولنے کے لیے انٹرنیٹ سے جڑیں۔",
      {headers: {"Content-Type": "text/plain; charset=utf-8"}}
    )));
  }
});
