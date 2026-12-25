/** What belongs to this device only: offline start, installing, the screen and trusting the certificate. */

import { api, el } from "./api.js";
import { native } from "./native.js";

const KEY = "skydeck.awake";

const byId = (id) => document.getElementById(id);
const awake = byId("keep-awake");
const install = byId("install");
const steps = byId("https-steps");
const note = byId("device-note");

let flying = false;
let lock = null;
let asking = false; // one tap can ask twice, and a second lock would never be released
let installPrompt = null;

// Browsers offer all of this only over HTTPS or on the PC itself.
const canLock = native || (window.isSecureContext && "wakeLock" in navigator);
if (window.isSecureContext && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch((error) => console.warn("No offline start:", error));
}

// --- Screen -------------------------------------------------------------------

async function updateLock() {
  const wanted = canLock && flying && awake.checked && !document.hidden;
  if (native) {
    native.keepAwake(wanted);
  } else if (!wanted) {
    lock?.release();
    lock = null;
  } else if (!asking && (!lock || lock.released)) {
    asking = true;
    try {
      lock = await navigator.wakeLock.request("screen");
    } catch {
      lock = null; // Refused in battery saver; the next tap tries again.
    }
    asking = false;
    // The switch or the page may have changed in the meantime.
    if (!(flying && awake.checked)) updateLock();
  }
}

/** @param {string} state Connection state; the screen stays on only during a flight. */
export function updateAwake(state) {
  flying = state === "live" || state === "paused";
  updateLock();
}

awake.checked = localStorage.getItem(KEY) !== "off";
awake.closest("label").hidden = !canLock;
awake.addEventListener("change", () => {
  localStorage.setItem(KEY, awake.checked ? "on" : "off");
  updateLock();
});
// The browser drops the lock whenever the page is hidden.
document.addEventListener("visibilitychange", updateLock);
document.addEventListener("click", () => {
  if (flying && (!lock || lock.released)) updateLock();
});

// --- Installing ---------------------------------------------------------------

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  install.hidden = false;
});
window.addEventListener("appinstalled", () => {
  install.hidden = true;
  note.textContent = "SkyDeck is installed on this device.";
});
install.addEventListener("click", async () => {
  await installPrompt.prompt();
  installPrompt = null;
  install.hidden = true;
});

byId("change-pc").addEventListener("click", () => native.changePc());

/** Draw the panel in the settings. */
export function drawDevice({ secure_urls: secure, https_start: start, away }) {
  byId("change-pc").hidden = !native;
  if (native) {
    steps.hidden = true;
    note.textContent = away.url
      ? "This is the SkyDeck app. It also finds your PC away from home, as long as Tailscale is on."
      : "This is the SkyDeck app. It works on your home Wi-Fi. To watch from anywhere, turn on “Away from home”.";
    return;
  }
  const installed = matchMedia("(display-mode: fullscreen), (display-mode: standalone)").matches || navigator.standalone;
  steps.hidden = window.isSecureContext || !secure.length;
  if (window.isSecureContext) {
    if (installed) note.textContent = "SkyDeck runs as an app on this device.";
    else if (location.protocol === "https:") note.textContent = "The connection is encrypted. To install SkyDeck, use the button above or “Add to Home Screen” in the browser menu.";
    else if (secure.length) note.textContent = "HTTPS is on. Open this page on your phone or tablet to set it up there.";
    else note.textContent = `To install SkyDeck on phones and keep their screens on, start it with ${start}.`;
    return;
  }
  note.textContent = secure.length
    ? "Do this once on this device. SkyDeck then opens like an app and can keep the screen on."
    : `Your browser can keep the screen on and install SkyDeck only over HTTPS. Start it with ${start} on the PC to use it.`;
  if (secure.length) {
    // The same address as now, so the device can surely reach it.
    const link = byId("https-link");
    link.href = `https://${location.hostname}:${new URL(secure[0]).port}`;
    link.textContent = link.href.replace(/\/$/, "");
  }
}
