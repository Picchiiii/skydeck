/** Talking to the co-pilot. The PC listens and answers; this shows what was said. */

import { api } from "./api.js";
import { showAlert } from "./copilot.js";
import { setListening } from "./speech.js";

const talk = document.getElementById("talk");
const microphone = document.getElementById("microphone");
const note = document.getElementById("talk-state");
const LABELS = { off: "Talk", starting: "Starting…", listening: "Listening" };

let state = { state: "off", turn: 0 };
let first = true;

function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

/** @param {object} data Voice message. */
export function updateVoice(data) {
  const isNew = !first && data.turn !== state.turn && data.reply;
  const failed = !first && data.error && data.error !== state.error;
  first = false;
  state = data;
  const on = data.state !== "off";
  setListening(on);
  for (const button of [talk, microphone]) button.setAttribute("aria-pressed", String(on));
  setText(document.getElementById("talk-text"), LABELS[data.state]);
  setText(note, data.error ?? (data.state === "starting" ? "Starting…" : ""));
  document.getElementById("talk-turn").hidden = !on || !data.reply;
  setText(document.getElementById("talk-heard"), data.heard ?? "–");
  setText(document.getElementById("talk-reply"), data.reply ?? "");
  // The PC has already said it, so the strip only shows it.
  if (isNew) showAlert({ level: "info", text: data.reply, say: "" });
  if (failed) showAlert({ level: "caution", text: data.error, say: "" });
}

async function toggle() {
  for (const button of [talk, microphone]) button.disabled = true;
  try {
    updateVoice(await api("controls/voice", "PUT", { on: state.state === "off" }));
  } catch (error) {
    if (error.status === 401) {
      // Without the PIN, the Controls page asks for it or explains how to set one.
      document.dispatchEvent(new CustomEvent("open-view", { detail: "controls" }));
    } else {
      setText(note, error.message);
      showAlert({ level: "caution", text: error.message, say: "" });
    }
  } finally {
    for (const button of [talk, microphone]) button.disabled = false;
  }
}

talk.addEventListener("click", toggle);
microphone.addEventListener("click", toggle);
