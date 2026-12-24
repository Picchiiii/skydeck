/** The roster page: what to fly next, the list, and the roster maker. */

import { api, el, icon } from "./api.js";
import { distance, duration, number } from "./format.js";

const FORM_KEY = "skydeck-roster-maker";
const ICAO_TYPE = /^[A-Z][A-Z0-9]{2,3}$/;

const byId = (id) => document.getElementById(id);
const message = byId("roster-message");
const maker = byId("maker");
const adder = byId("duty-form");

let duties = [];
let progress; // text that changes when a landing ticks off a flight
let messageTimer;

const today = () => {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
};

function dayName(date) {
  if (date === today()) return "Today";
  return new Date(`${date}T00:00`).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
}

/** Show a message, with a button to undo the change if possible. */
function say(text, undo) {
  message.replaceChildren(el("span", { text }));
  if (undo) {
    const button = el("button", { type: "button", text: "Undo" });
    button.addEventListener("click", undo);
    message.append(button);
  }
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => message.replaceChildren(), undo ? 10000 : 5000);
}

/** Run a change, then reload the list. */
async function change(action, done, undo) {
  try {
    const result = await action();
    await openRoster();
    if (done) say(done(result), undo && (() => undo(result)));
  } catch (error) {
    say(error.message);
  }
}

const remove = (ids) => api("roster/remove", "POST", { ids });
const about = (duty) => [duty.callsign, `about ${duration(duty.minutes)}`, duty.aircraft].filter(Boolean).join(", ");

/** SimBrief's own page for a new plan, filled in as far as the roster knows. */
function simbriefLink(duty) {
  const query = new URLSearchParams({ orig: duty.origin, dest: duty.destination });
  const [, airline, flightNumber] = duty.callsign.match(/^([A-Z]{3})(\w+)$/) ?? [];
  if (airline ?? duty.virtual_airline) query.set("airline", airline ?? duty.virtual_airline);
  if (flightNumber) query.set("fltnum", flightNumber);
  const type = duty.aircraft.toUpperCase();
  if (ICAO_TYPE.test(type)) query.set("type", type);
  return `https://dispatch.simbrief.com/options/custom?${query}`;
}

function drawNext(duty) {
  const target = byId("next-duty");
  target.hidden = !duty;
  if (!duty) return;
  const plan = el("button", { type: "button", text: "Use as flight plan" });
  plan.addEventListener("click", () => change(
    () => api("plan", "PUT", { origin: duty.origin, destination: duty.destination, aircraft: duty.aircraft }),
    () => `Flight plan set: ${duty.origin} to ${duty.destination}`,
  ));
  target.replaceChildren(
    el("p", { class: "flight-no" }, el("b", { text: duty.virtual_airline_name }), `, ${duty.date === today() ? "today" : dayName(duty.date)}`),
    el("p", { class: "legs" },
      el("b", { text: duty.origin }),
      el("span", { class: "leg-line", "aria-hidden": "true" }, icon("plane")),
      el("b", { text: duty.destination })),
    el("p", { class: "leg-names" }, el("span", { text: duty.origin_city }), el("span", { text: duty.destination_city })),
    el("p", { class: "note", text: `${about(duty)}, ${distance(duty.distance_nm)}` }),
    el("div", { class: "fields" },
      el("a", { href: simbriefLink(duty), target: "_blank", rel: "noopener noreferrer", text: "Plan in SimBrief" }), plan),
  );
}

function drawDuty(duty) {
  const box = el("input", { type: "checkbox", "aria-label": `${duty.origin} to ${duty.destination} flown` });
  box.checked = duty.done;
  box.addEventListener("change", () => change(() => api(`roster/${duty.id}`, "PATCH", { done: box.checked })));
  const button = el("button", { type: "button", class: "round", "aria-label": `Remove ${duty.origin} to ${duty.destination}`, title: "Remove" }, icon("remove"));
  button.addEventListener("click", () => change(
    () => remove([duty.id]),
    () => `${duty.origin} to ${duty.destination} removed`,
    // A flown one keeps its place in the logbook, so only open ones can come back.
    duty.done ? undefined : () => change(() => api("roster", "POST", duty), () => "Flight is back on the roster"),
  ));
  return el("li", {},
    el("label", {}, box, el("span", {},
      el("b", { text: `${duty.origin} to ${duty.destination}` }),
      el("small", { text: `${duty.origin_city} to ${duty.destination_city}` }),
      el("small", { text: `${duty.virtual_airline_name}, ${about(duty)}` }))),
    button);
}

function drawList(target, entries, empty) {
  const items = [];
  let date;
  for (const duty of entries) {
    if (duty.date !== date) items.push(el("li", { class: "day", text: dayName(duty.date) }));
    date = duty.date;
    items.push(drawDuty(duty));
  }
  target.replaceChildren(...(items.length ? items : [el("li", { class: "empty", text: empty })]));
}

function drawChoices(airlines) {
  for (const form of [maker, adder]) {
    const select = form.virtual_airline;
    const before = select.options.length ? select.value : (saved().virtual_airline ?? Object.keys(airlines)[0] ?? "");
    select.replaceChildren(
      ...Object.entries(airlines).map(([code, name]) => el("option", { value: code, text: name })),
      el("option", { value: "", text: "Personal" }),
    );
    select.value = before in airlines ? before : "";
  }
}

function saved() {
  try {
    return JSON.parse(localStorage.getItem(FORM_KEY)) ?? {};
  } catch {
    return {};
  }
}

/** Load and draw the roster. */
export async function openRoster() {
  try {
    const data = await api("roster");
    duties = data.duties;
    drawChoices(data.virtual_airlines);
  } catch (error) {
    say(error.message);
    return;
  }
  const open = duties.filter((duty) => !duty.done);
  const flown = duties.filter((duty) => duty.done).reverse();
  drawNext(open[0]);
  drawList(byId("duties"), open, "Nothing to fly. Make a roster or add a flight.");
  byId("flown").hidden = !flown.length;
  byId("flown-title").textContent = flown.length === 1 ? "1 flight flown" : `${flown.length} flights flown`;
  drawList(byId("flown-duties"), flown, "");
}

/** @param {object} data Co-pilot message; reloads when a landing ticked off a flight. */
export function updateRoster(data) {
  const now = `${data.flight_id}${data.phase === "landed"}`;
  if (now === progress) return;
  progress = now;
  if (document.body.dataset.view === "roster") openRoster();
}

maker.addEventListener("submit", (event) => {
  event.preventDefault();
  const values = {
    ...Object.fromEntries(new FormData(maker)),
    days: Number(maker.days.value), flights_per_day: Number(maker.flights_per_day.value),
    max_minutes: Number(maker.max_minutes.value), international: maker.international.checked,
  };
  localStorage.setItem(FORM_KEY, JSON.stringify(values));
  change(() => api("roster/make", "POST", values),
    (made) => (made.duties.length === 1 ? "1 flight added" : `${made.duties.length} flights added`),
    (made) => change(() => remove(made.duties.map((duty) => duty.id)), () => "Roster removed"));
});
adder.addEventListener("submit", (event) => {
  event.preventDefault();
  change(async () => {
    const added = await api("roster", "POST", Object.fromEntries(new FormData(adder)));
    for (const name of ["origin", "destination", "callsign"]) adder[name].value = "";
    return added;
  }, ({ duties: [duty] }) => `${duty.origin} to ${duty.destination} added`);
});
byId("clear-flown").addEventListener("click", () => change(
  () => remove(duties.filter((duty) => duty.done).map((duty) => duty.id)),
  () => "Flown flights removed. They stay in the logbook.",
));

for (const [name, value] of Object.entries(saved())) {
  if (name === "international") maker.international.checked = value;
  else if (name in maker.elements && !["start", "virtual_airline"].includes(name)) maker.elements[name].value = value;
}
maker.start.value = adder.date.value = today();
