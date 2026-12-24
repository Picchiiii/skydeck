/** Entry point: connects the WebSocket and the tabs to the views. */

import { openBriefing, updateBriefing } from "./briefing.js";
import { openChecklist, updateChecklist } from "./checklist.js";
import { Connection } from "./connection.js";
import { showAlert, showLanding, updateCopilot } from "./copilot.js";
import { render } from "./dashboard.js";
import { openLogbook } from "./logbook.js";
import { openMap, reloadTrail, updatePosition, updateRoute } from "./map.js";
import { openSettings, updateAircraft } from "./settings.js";

const NOTICES = {
  offline: ["Can’t reach SkyDeck", "Check that SkyDeck is running on your PC and that this device is on the same Wi-Fi. Trying again…"],
  waiting: ["Waiting for MSFS…", "Start Microsoft Flight Simulator on your PC. This page connects by itself."],
  loading: ["Waiting for flight data…", "MSFS is running. Data appears when your flight has loaded."],
  menu: ["No flight active", "Start a flight in MSFS to see live data."],
  paused: ["Paused", ""],
  live: ["", ""],
};
const LINKS = { offline: "Not connected", waiting: "Waiting for MSFS", loading: "MSFS connected", menu: "MSFS connected", paused: "Paused", live: "Live" };

let mock = false;

function showState(state) {
  const [title, text] = NOTICES[state];
  document.body.dataset.state = state;
  document.getElementById("notice-title").textContent = title;
  document.getElementById("notice-text").textContent = text;
  document.getElementById("link").textContent = LINKS[state] + (mock && state !== "offline" ? " (mock flight)" : "");
  if (state === "offline" || state === "waiting") {
    render({});
    updateCopilot({});
  }
}

const handlers = {
  hello(data) {
    mock = data.mock;
    document.getElementById("version").textContent = data.version;
    reloadTrail();
  },
  status: (data) => showState(data.status),
  telemetry(data) {
    render(data);
    updatePosition(data);
    updateAircraft(data);
  },
  copilot(data) {
    updateCopilot(data);
    updateRoute(data);
    updateBriefing(data);
  },
  checklist: updateChecklist,
  alert: showAlert,
  landing(data) {
    showLanding(data);
    if (document.body.dataset.view === "logbook") openLogbook();
  },
};

const OPENED = { flight() {}, briefing: openBriefing, checklist: openChecklist, map: openMap, logbook: openLogbook, settings: openSettings };
const tabs = [...document.querySelectorAll("[data-open]")];

function openView(name) {
  document.body.dataset.view = name;
  for (const view of document.querySelectorAll(".view")) view.hidden = view.id !== `view-${name}`;
  for (const tab of tabs) {
    if (tab.dataset.open === name) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  OPENED[name]();
}

for (const tab of tabs) tab.addEventListener("click", () => openView(tab.dataset.open));

new Connection(
  // Unknown types are ignored so an older open page survives an update.
  (message) => handlers[message.type]?.(message.data),
  () => showState("offline"),
);
