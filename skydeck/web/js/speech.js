/** Speaks alerts on this device. The choice is stored per device. */

import { native } from "./native.js";

const button = document.getElementById("voice");
const supported = "speechSynthesis" in window;
const KEY = "skydeck-voice";

let wanted = supported && localStorage.getItem(KEY) === "on";
// Browsers stay silent until the page has been touched once after loading.
let unlocked = Boolean(native);

function show() {
  button.hidden = !supported;
  button.setAttribute("aria-pressed", String(wanted && unlocked));
  button.textContent = !wanted ? "Voice off" : unlocked ? "Voice on" : "Tap for voice";
}

function utter(text) {
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-US";
  utterance.rate = 1.1;
  speechSynthesis.speak(utterance);
}

/** @param {{level: string, say: string}} alert */
export function speak(alert) {
  if (!wanted || !unlocked || !alert.say) return;
  if (reading) {
    speechSynthesis.cancel();
    reading = false;
  }
  if (["callout", "warning"].includes(alert.level)) {
    // "50" is worthless once the aircraft is at 20, so urgent words interrupt.
    if (speechSynthesis.speaking) speechSynthesis.cancel();
  } else if (speechSynthesis.pending) {
    return;
  }
  utter(alert.say);
}

let reading = false;
let listening = false;

/**
 * While the PC listens, the co-pilot reads the checklists there. Heard by the microphone,
 * "Landing gear. Down" from this page would be a command.
 */
export function setListening(on) {
  listening = on;
}

/** Read a checklist item. It replaces the previous item, but never an alert. */
export function read(text) {
  if (!wanted || !unlocked || listening || (speechSynthesis.speaking && !reading)) return;
  speechSynthesis.cancel();
  reading = true;
  utter(text);
}

/** Speak a sample, turning voice on if needed. */
export function testVoice() {
  if (!supported) return;
  wanted = unlocked = true;
  localStorage.setItem(KEY, "on");
  show();
  speechSynthesis.cancel();
  utter("SkyDeck voice is ready");
}

button.addEventListener("click", (event) => {
  event.stopPropagation();
  if (wanted && unlocked) {
    wanted = false;
    localStorage.setItem(KEY, "off");
    speechSynthesis.cancel();
    show();
  } else {
    testVoice();
  }
});

document.addEventListener("click", () => {
  if (!wanted || unlocked) return;
  unlocked = true;
  utter(" ");
  show();
});

show();
