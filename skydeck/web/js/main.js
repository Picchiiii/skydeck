/** Entry point: connects the WebSocket to the dashboard. */

import { Connection } from "./connection.js";
import { render } from "./dashboard.js";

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
  if (state === "offline" || state === "waiting") render({});
}

const handlers = {
  hello(data) {
    mock = data.mock;
    document.getElementById("version").textContent = data.version;
  },
  status: (data) => showState(data.status),
  telemetry: render,
};

new Connection(
  // Unknown types are ignored so an older open page survives an update.
  (message) => handlers[message.type]?.(message.data),
  () => showState("offline"),
);
