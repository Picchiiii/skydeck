/** The checklist page. All devices share the same ticks. */

import { api, el, fillRing } from "./api.js";
import { read } from "./speech.js";

const parts = document.getElementById("checklist-parts");
const title = document.getElementById("checklist-title");
const items = document.getElementById("checklist-items");
const message = document.getElementById("checklist-message");
const next = document.getElementById("checklist-next");
const choice = document.getElementById("checklist-choice");
const reset = document.getElementById("checklist-reset");
const count = document.getElementById("checklist-count");
const ring = document.getElementById("checklist-ring");
const shortcutText = document.getElementById("next-check-text");
const shortcut = document.getElementById("next-check");

let state = null;
let spoken = "";

const visible = () => document.body.dataset.view === "checklist";

async function send(path, method, body) {
  message.textContent = "";
  try {
    updateChecklist(await api(path, method, body));
  } catch (error) {
    message.textContent = error.message;
    draw(); // Puts a tick back that was not accepted.
  }
}

const open = (number) => send("checklist/open", "PUT", { id: state.id, list: number });

function row(entry, number, isNext) {
  const box = el("input", { type: "checkbox", id: `check-${number}` });
  box.checked = entry.done;
  box.disabled = entry.auto;
  box.addEventListener("change", () =>
    send("checklist/item", "PUT", { id: state.id, list: state.current, item: number, done: box.checked }));
  const text = el("span", {}, el("span", { text: entry.item }), el("b", { text: entry.action }));
  if (entry.auto) text.append(el("small", { text: "Seen in the simulator" }));
  return el("li", isNext ? { class: "next" } : {}, el("label", {}, box, text));
}

function draw() {
  const list = state?.lists[state.current];
  shortcut.hidden = !list;
  for (const element of [next, reset, choice.parentElement]) element.hidden = !list;
  message.textContent = state?.errors.length ? `File not used: ${state.errors.join("; ")}` : "";
  if (!list) {
    parts.replaceChildren();
    title.textContent = "Checklist";
    count.textContent = "";
    fillRing(ring, 0);
    items.replaceChildren(el("li", { class: "empty", text: "Load an aircraft in MSFS to see its checklists." }));
    return;
  }
  const left = list.items.filter((entry) => !entry.done).length;
  shortcutText.replaceChildren(
    el("b", { text: list.title }), " ", el("small", { text: left ? `${left} to check` : "Complete" }));
  count.textContent = left ? `${list.items.length - left} of ${list.items.length} done` : "Complete";
  fillRing(ring, 1 - left / list.items.length);

  const focused = document.activeElement?.id;
  parts.replaceChildren(...state.lists.map((part, number) => {
    const button = el("button", { type: "button", id: `part-${number}`, text: part.title,
      ...(part.complete ? { class: "complete" } : {}), ...(number === state.current ? { "aria-current": "true" } : {}) });
    if (part.complete) button.append(el("span", { class: "sr", text: ", complete" }));
    button.addEventListener("click", () => open(number));
    return button;
  }));
  title.textContent = list.title;
  const upcoming = list.items.findIndex((entry) => !entry.done);
  items.replaceChildren(...list.items.map((entry, number) => row(entry, number, number === upcoming)));
  next.disabled = state.current + 1 >= state.lists.length;
  choice.replaceChildren(...state.available.map(({ id, name }) => el("option", { value: id, text: name })));
  choice.value = state.id;
  if (/^(check|part)-/.test(focused)) document.getElementById(focused)?.focus({ preventScroll: true });
}

/** Bring the open list into view in the row of lists. */
function showPart() {
  const button = parts.querySelector("[aria-current]");
  if (button) parts.scrollLeft = button.offsetLeft - parts.offsetLeft - 16;
}

/** Read the next open item, as a co-pilot would. */
function readNext(finished) {
  const list = state.lists[state.current];
  const entry = list?.items.find((candidate) => !candidate.done);
  const line = entry ? `${entry.item}. ${entry.action}` : "";
  const before = finished ? `${finished} checklist complete. ` : "";
  // Every change arrives twice: as the answer to a tap and over the WebSocket.
  if (line === spoken && !finished) return;
  spoken = line;
  const text = before + (finished && entry ? `${list.title} checklist. ` : "") + line;
  if (text) read(text);
}

/** @param {object} data Checklist message. */
export function updateChecklist(data) {
  const before = state;
  state = data;
  // The fighter panel follows the checklist, so choosing that one brings it to any aircraft.
  document.getElementById("fighter").hidden = data.id !== "fighter";
  draw();
  if (!visible() || !data.lists.length) return;
  const moved = before?.id !== data.id || before?.current !== data.current;
  if (moved) {
    showPart();
    document.getElementById("view-checklist").scrollTop = 0;
  }
  const last = before?.id === data.id ? before.current : null;
  const justDone = last !== null && !before.lists[last].complete && data.lists[last].complete;
  readNext(justDone ? data.lists[last].title : "");
}

/** Load the lists; this also picks up edited files. */
export async function openChecklist() {
  await send("checklist", "GET");
  showPart();
}

next.addEventListener("click", () => open(state.current + 1));
reset.addEventListener("click", () => send("checklist/reset", "POST"));
choice.addEventListener("change", async () => {
  try {
    await api("settings", "PATCH", { checklists: { [state.aircraft]: choice.value } });
    await send("checklist", "GET");
  } catch (error) {
    message.textContent = error.message;
  }
});
