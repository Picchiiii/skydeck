/** Connects this device with the code from the PC's screen. */

import { api } from "./api.js";

const APP = "io.github.picchiiii.skydeck";
const byId = (id) => document.getElementById(id);
const key = location.hash.slice(1);

async function connect(code) {
  byId("state").textContent = "Connecting…";
  try {
    await api("pair", "POST", { key: code });
    location.replace("/");
  } catch (error) {
    byId("state").textContent = error.message;
    byId("choice").hidden = true;
    byId("type").hidden = false;
  }
}

byId("type").addEventListener("submit", (event) => {
  event.preventDefault();
  connect(byId("code").value);
});
byId("browser").addEventListener("click", () => connect(key));

history.replaceState(null, "", location.pathname); // A used code is of no use in the history.
if (!key) {
  byId("type").hidden = false;
} else if (/Android/.test(navigator.userAgent)) {
  const target = `u=${encodeURIComponent(location.origin)}&k=${encodeURIComponent(key)}`;
  const fallback = encodeURIComponent(byId("get").href);
  byId("app").href = `intent://pair?${target}#Intent;scheme=skydeck;package=${APP};S.browser_fallback_url=${fallback};end`;
  byId("choice").hidden = false;
} else {
  connect(key);
}
