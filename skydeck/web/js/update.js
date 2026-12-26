/**
 * Updates. On the PC, SkyDeck downloads its new .exe itself; this page shows the offer and the
 * settings. In the Android app, the app checks for its own updates, see Updates.java.
 */

import { api } from "./api.js";
import { native } from "./native.js";

const byId = (id) => document.getElementById(id);
const card = byId("update-card");
const status = byId("update-status");
const download = byId("update-download");
const restart = byId("update-restart");
const folder = byId("update-folder");
const later = byId("update-later");
const autoSwitch = byId("auto-update");
const checkButton = byId("check-update");
const note = byId("update-note");
const message = byId("update-message");
const POLL_MS = 1000;
const RETRY_MS = 10000;
const FLIGHT_MS = 60000; // An offer waits until the flight is over.

let polling = null;
let waiting = null;

const megabytes = (bytes) => `${Math.round(bytes / 1_000_000)} MB`;

/** Show the offer of a new version. @param {object} state Answer of GET /api/update. */
function offer(state) {
  const { latest } = state;
  byId("update-title").textContent = `SkyDeck ${latest.version} is out`;
  byId("update-notes").textContent = latest.notes || `You have ${state.installed}.`;
  drawDownload(state);
  card.hidden = false;
}

function drawDownload(state) {
  const { state: now, received, error } = state.download;
  const size = state.latest?.size ?? 0;
  download.hidden = !["idle", "failed"].includes(now);
  download.disabled = false;
  download.textContent = now === "failed" ? "Try again" : `Download, ${megabytes(size)}`;
  restart.hidden = now !== "ready" || !state.can_restart;
  folder.hidden = now !== "ready";
  later.textContent = now === "ready" ? "Not now" : "Later";
  status.textContent = {
    idle: "",
    downloading: `Downloading… ${size ? Math.min(99, Math.floor((100 * received) / size)) : 0}%`,
    ready: state.can_restart
      ? "Downloaded and checked. Restarting takes a few seconds; this page reconnects by itself."
      : "Downloaded and checked. Start the new file in place of this one.",
    failed: error ?? "The download did not work. Try again later.",
  }[now];
  if (now === "downloading") pollSoon();
}

function pollSoon() {
  clearTimeout(polling);
  polling = setTimeout(async () => {
    const state = await api("update").catch(() => null);
    if (state && !card.hidden) drawDownload(state);
  }, POLL_MS);
}

/**
 * Offer a new version on the PC when automatic updates are on. Quiet if anything fails.
 * @param {number} [tries] The PC checks shortly after its start, so look again a few times.
 */
export async function lookForUpdate(tries = 3) {
  if (native) return; // The app has its own updates and dialog.
  const state = await api("update").catch(() => null);
  if (!state?.can_download || !state.auto) return;
  if (!state.checked && !state.error && tries > 1) {
    setTimeout(() => lookForUpdate(tries - 1), RETRY_MS);
    return;
  }
  if (!state.newer || state.dismissed || !card.hidden) return;
  clearTimeout(waiting);
  if (state.in_flight) waiting = setTimeout(() => lookForUpdate(1), FLIGHT_MS);
  else offer(state);
}

download.addEventListener("click", async () => {
  download.disabled = true;
  status.textContent = "Downloading…";
  pollSoon();
  try {
    drawDownload(await api("update/download", "POST"));
  } catch (error) {
    status.textContent = error.message;
    download.disabled = false;
  }
});

restart.addEventListener("click", async () => {
  restart.disabled = true;
  try {
    await api("update/restart", "POST");
    status.textContent = "Restarting SkyDeck…";
    waitForNewVersion(byId("version").textContent);
  } catch (error) {
    status.textContent = error.message;
  } finally {
    restart.disabled = false;
  }
});

/** Reload once the new SkyDeck answers, so that its own page shows. */
function waitForNewVersion(before) {
  const started = Date.now();
  const look = async () => {
    const answer = await fetch("/api/version", { cache: "no-store" }).then((r) => r.json()).catch(() => null);
    if (answer && answer.version !== before) return location.reload();
    if (Date.now() - started < 90_000) setTimeout(look, 2000);
    else status.textContent = "SkyDeck did not start again. Start it yourself; the new file is in its folder.";
  };
  setTimeout(look, 3000);
}

folder.addEventListener("click", () => api("update/folder", "POST").catch((error) => (status.textContent = error.message)));

later.addEventListener("click", () => {
  card.hidden = true;
  api("update/later", "POST").catch(() => {}); // Not offered again until SkyDeck restarts.
});

/** Draw the Updates panel of the settings page. */
export async function openUpdates() {
  message.textContent = "";
  if (native) {
    byId("auto-update-row").hidden = checkButton.hidden = false;
    autoSwitch.checked = native.updatesAuto();
    note.textContent = `This app is version ${native.appVersion()}. With automatic updates on, it looks for a new version each time it opens. SkyDeck on your PC looks for its own.`;
    return;
  }
  const state = await api("update").catch(() => null);
  byId("updates").hidden = !state;
  if (!state) return;
  const here = state.can_download;
  byId("auto-update-row").hidden = checkButton.hidden = !here;
  autoSwitch.checked = state.auto;
  note.textContent = here
    ? `You have SkyDeck ${state.installed}. With automatic updates on, it looks for a new version at each start and asks before downloading.`
    : `SkyDeck ${state.installed}. Updates are offered on the PC that runs SkyDeck.`;
}

autoSwitch.addEventListener("change", async () => {
  const on = autoSwitch.checked;
  if (native) {
    native.setUpdatesAuto(on);
  } else {
    try {
      await api("settings", "PATCH", { auto_update: on });
    } catch (error) {
      autoSwitch.checked = !on;
      message.textContent = error.message;
      return;
    }
  }
  message.textContent = `Automatic updates: ${on ? "on" : "off"}`;
});

checkButton.addEventListener("click", async () => {
  if (native) {
    native.checkForUpdates(); // The app answers with its own dialog.
    return;
  }
  checkButton.disabled = true;
  message.textContent = "Checking…";
  try {
    const state = await api("update/check", "POST");
    if (state.error) message.textContent = state.error;
    else if (state.newer) {
      message.textContent = `SkyDeck ${state.latest.version} is out.`;
      offer(state);
    } else message.textContent = `You have the latest version, ${state.installed}.`;
  } catch (error) {
    message.textContent = error.message;
  } finally {
    checkButton.disabled = false;
  }
});
