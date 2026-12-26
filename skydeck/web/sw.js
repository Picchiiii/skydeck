/**
 * Service worker: opens SkyDeck even while the PC is off. It keeps the page itself, never
 * flight data. tests/test_app.py fails if a file is missing in FILES.
 */

const CACHE = "skydeck";
const WAIT_MS = 3000; // A PC that is off does not answer at all.
const FILES = [
  "/",
  "/pair.html",
  "/manifest.webmanifest",
  "/css/app.css",
  "/fonts/mona-sans-latin.woff2",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/js/api.js",
  "/js/backup.js",
  "/js/briefing.js",
  "/js/career.js",
  "/js/checklist.js",
  "/js/connect.js",
  "/js/connection.js",
  "/js/controls.js",
  "/js/copilot.js",
  "/js/dashboard.js",
  "/js/device.js",
  "/js/format.js",
  "/js/logbook.js",
  "/js/main.js",
  "/js/map.js",
  "/js/native.js",
  "/js/pair.js",
  "/js/picture.js",
  "/js/replay.js",
  "/js/roster.js",
  "/js/settings.js",
  "/js/simtest.js",
  "/js/speech.js",
  "/js/tape.js",
  "/js/trends.js",
  "/js/units.js",
  "/js/update.js",
  "/js/voice.js",
  "/vendor/leaflet/leaflet.css",
  "/vendor/leaflet/leaflet.js",
];

// Whether the last page came from the cache. Its scripts must then come from there
// too: waiting for each would be slow, and versions could get mixed.
let offline = false;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    for (const request of await cache.keys()) {
      if (!FILES.includes(new URL(request.url).pathname)) await cache.delete(request);
    }
    await self.clients.claim();
  })());
});

async function fromNetwork(request, options) {
  const response = await fetch(request, options);
  if (response.ok) {
    const copy = response.clone();
    const cache = await caches.open(CACHE);
    await cache.put(new URL(request.url).pathname, copy);
  }
  return response;
}

async function answer(request) {
  const path = new URL(request.url).pathname;
  if (request.mode === "navigate") {
    try {
      const response = await fromNetwork(request, { signal: AbortSignal.timeout(WAIT_MS) });
      offline = false;
      return response;
    } catch (error) {
      offline = true;
      return (await caches.match(path)) ?? Promise.reject(error);
    }
  }
  if (offline) return (await caches.match(path)) ?? fetch(request);
  try {
    return await fromNetwork(request);
  } catch (error) {
    return (await caches.match(path)) ?? Promise.reject(error);
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin || !FILES.includes(url.pathname)) return;
  event.respondWith(answer(request));
});
