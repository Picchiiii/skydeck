/** Remote controls. Every command needs the PIN once per device. */

import { api, el } from "./api.js";

const CONFIRM_MS = 3000;

const message = document.getElementById("controls-message");
const setup = document.getElementById("controls-setup");
const unlockForm = document.getElementById("unlock-form");
const panel = document.getElementById("controls-panel");
const pause = document.getElementById("pause");
const buttons = [...panel.querySelectorAll("[data-command]:not(form), [data-toggle]")];
const targets = [...panel.querySelectorAll("form.target")];
const radios = [...panel.querySelectorAll("form.radio")];

let telemetry = {};
let status = "offline";
let messageTimer;

function say(text) {
  message.textContent = text;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => (message.textContent = ""), 6000);
}

function draw(state) {
  setup.hidden = state.pin_set;
  unlockForm.hidden = !state.pin_set || state.unlocked;
  panel.hidden = !state.pin_set || !state.unlocked;
  document.getElementById("controls-setup-where").textContent = state.can_set_pin
    ? "Open Settings and look for Remote controls."
    : `Open ${state.pc_url} on the PC, then Settings, Remote controls.`;
}

/** Load whether this device is unlocked. */
export async function openControls() {
  try {
    draw(await api("controls"));
    updateControls(telemetry);
    for (const form of targets) fill(form);
  } catch (error) {
    say(error.message);
  }
}

async function send(button, command, value) {
  button.disabled = true;
  button.classList.add("busy");
  try {
    const { result } = await api("controls", "POST", { command, ...(value === undefined ? {} : { value }) });
    if (result === "unconfirmed") say("Sent, but the aircraft did not confirm it. Check the cockpit.");
    else message.textContent = "";
  } catch (error) {
    say(error.message);
    if (error.status === 401) openControls();
  } finally {
    button.disabled = false;
    button.classList.remove("busy");
    updateControls(telemetry);
  }
}

/** Ask for a second tap, because a stray touch must not move the gear. */
function confirmed(button) {
  if (button.dataset.waiting) {
    clearTimeout(Number(button.dataset.waiting));
    endWait(button);
    return true;
  }
  button.dataset.label = button.textContent;
  button.textContent = "Tap again";
  button.dataset.waiting = setTimeout(() => endWait(button), CONFIRM_MS);
  return false;
}

function endWait(button) {
  button.textContent = button.dataset.label;
  delete button.dataset.waiting;
}

const isOn = (button) => telemetry[button.dataset.fieldName ?? button.dataset.toggle];

for (const button of buttons) {
  button.addEventListener("click", () => {
    const { toggle, command } = button.dataset;
    const on = toggle && isOn(button);
    const careful = "confirm" in button.dataset || ("confirmOff" in button.dataset && on);
    if (careful && !confirmed(button)) return;
    send(button, toggle ? `${toggle}_${on ? "off" : "on"}` : command);
  });
}

/** Show the aircraft's selected value, unless the user is changing it. */
function fill(form) {
  const now = telemetry[form.dataset.target];
  if (form.dataset.edited || now == null) return;
  const text = String(Math.round(now));
  if (form.value.value !== text) form.value.value = text;
}

for (const form of targets) {
  const { step, turn, command } = form.dataset;
  const input = form.value;
  const change = (by) => {
    let next = (Number(input.value) || 0) + by;
    if (turn) next = ((next - 1 + Number(turn)) % Number(turn)) + 1;
    input.value = Math.min(Number(input.max), Math.max(Number(input.min), next));
    form.dataset.edited = "yes";
  };
  const button = (text, label, by) => {
    const element = el("button", { type: "button", "aria-label": label, text });
    element.addEventListener("click", () => change(by));
    return element;
  };
  const submit = el("button", { text: "Set" });
  form.append(button("−", `${step} less`, -Number(step)), button("+", `${step} more`, Number(step)), submit);
  input.addEventListener("input", () => (form.dataset.edited = "yes"));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    await send(submit, command, Number(input.value));
    delete form.dataset.edited;
  });
}

for (const form of radios) {
  const submit = form.querySelector("button:not([type])");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const { command, scale = 1 } = form.dataset;
    const value = Math.round(Number(form.value.value.replace(",", ".")) * scale);
    if (Number.isNaN(value)) return say("Enter a number.");
    await send(submit, command, value);
    form.reset();
  });
}

/** @param {object} t Telemetry. */
export function updateControls(t) {
  telemetry = t;
  if (document.body.dataset.view !== "controls" || panel.hidden) return;
  for (const button of buttons) {
    let on;
    if (button.dataset.toggle) on = isOn(button);
    else if (button.dataset.state) {
      const [field, wanted] = button.dataset.state.split(":");
      on = t[field] == null ? null : String(t[field]) === wanted;
    } else continue;
    const pressed = String(Boolean(on));
    if (button.getAttribute("aria-pressed") !== pressed) button.setAttribute("aria-pressed", pressed);
  }
  for (const form of targets) fill(form);
}

/** @param {string} state Connection state. */
export function updateStatus(state) {
  status = state;
  pause.textContent = state === "paused" ? "Continue" : "Pause";
  pause.setAttribute("aria-pressed", String(state === "paused"));
}

pause.addEventListener("click", () => send(pause, status === "paused" ? "resume" : "pause"));
document.getElementById("lock-controls").addEventListener("click", async () => {
  try {
    draw(await api("controls/lock", "POST"));
  } catch (error) {
    say(error.message);
  }
});
unlockForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    draw(await api("controls/unlock", "POST", { pin: unlockForm.pin.value }));
    message.textContent = "";
    updateControls(telemetry);
  } catch (error) {
    say(error.message);
  } finally {
    unlockForm.reset();
  }
});
