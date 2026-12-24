/** The moving map and the destination search. */

/* global L */
import { api, el } from "./api.js";

const PLANE = '<svg viewBox="-12 -12 24 24"><path d="M0-11L1.8-4L11 2V4L1.8 2L1.2 7.5L4 9.5V11L0 10L-4 11V9.5L-1.2 7.5L-1.8 2L-11 4V2L-1.8-4Z" fill="#ffb938" stroke="#0b1728" stroke-width="1"/></svg>';
const LABEL_ZOOM = 8; // closer than this, waypoint names fit
const TRAIL_STEP = 0.0015; // degrees, about 0.1 NM

const followButton = document.getElementById("follow");
const routesButton = document.getElementById("routes");
const form = document.getElementById("destination-form");
const input = document.getElementById("destination-input");
const results = document.getElementById("destination-results");

let map;
let plane;
let trail;
let course;
let target;
let route;
let flown;
let plan = null;
let planId = null;
let position = null;
let heading = 0;
let destination = null;
let flightId;
let points = [];
let follow = true;

/** Create a map with the background tiles. */
export function baseMap(id, options) {
  const created = L.map(id, { zoomControl: false, ...options }).setView([47, 8], 9);
  L.control.zoom({ position: "topleft" }).addTo(created);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(created);
  return created;
}

/** The aircraft; turn it with `turnPlane`. */
export function planeMarker() {
  return L.marker([0, 0], {
    icon: L.divIcon({ html: `<div class="plane">${PLANE}</div>`, iconSize: [40, 40], className: "" }),
    interactive: false,
    zIndexOffset: 1000,
  });
}

/** Point a marker that is on a map in a direction. */
export function turnPlane(marker, degrees) {
  marker.getElement().firstElementChild.style.transform = `rotate(${degrees}deg)`;
}

function create() {
  map = baseMap("map", { worldCopyJump: true });
  route = L.layerGroup().addTo(map);
  map.on("zoomend", showNames);
  trail = L.polyline(points, { color: "#ffb938", weight: 3 }).addTo(map);
  course = L.polyline([], { color: "#5fd0ff", weight: 2, dashArray: "6 8" }).addTo(map);
  target = L.circleMarker([0, 0], { radius: 7, color: "#5fd0ff", fillColor: "#0b1728", fillOpacity: 1, weight: 3 });
  target.bindTooltip("", { permanent: true, direction: "right", offset: [8, 0] });
  plane = planeMarker();
  flown = L.layerGroup().addTo(map);
  map.on("dragstart", () => setFollow(false));
}

function drawPlan() {
  if (!map) return;
  route.clearLayers();
  if (!plan) return;
  // Keep going east or west across the date line instead of around the world.
  let last = plan.waypoints[0].lon;
  const line = plan.waypoints.map(({ lat, lon }) => {
    last = lon + 360 * Math.round((last - lon) / 360);
    return [lat, last];
  });
  L.polyline(line, { color: "#5fd0ff", weight: 3, opacity: 0.8 }).addTo(route);
  plan.waypoints.slice(0, -1).forEach((point, i) => {
    L.circleMarker(line[i], { radius: 4, color: "#5fd0ff", fillColor: "#0b1728", fillOpacity: 1, weight: 2 })
      .bindTooltip(el("span", { text: point.ident }), { permanent: true, direction: "right", offset: [5, 0], className: "waypoint" })
      .addTo(route);
  });
  showNames();
}

function showNames() {
  map.getContainer().classList.toggle("far", map.getZoom() < LABEL_ZOOM);
}

async function loadPlan(id) {
  planId = id;
  try {
    plan = id ? await api("plan") : null;
  } catch {
    planId = null; // Tried again with the next message.
    return;
  }
  drawPlan();
}

function setFollow(on) {
  follow = on;
  followButton.setAttribute("aria-pressed", String(on));
  followButton.querySelector("span").textContent = on ? "Following" : "Follow aircraft";
  if (on) draw();
}

function draw() {
  if (!map || document.body.dataset.view !== "map") return;
  if (destination) {
    target.setLatLng([destination.lat, destination.lon]).addTo(map);
    target.setTooltipContent(destination.icao);
  } else {
    target.remove();
  }
  course.setLatLngs(position && destination && destination.icao !== plan?.destination.icao ? [position, [destination.lat, destination.lon]] : []);
  if (!position) return;
  trail.setLatLngs([...points, position]);
  plane.setLatLng(position).addTo(map);
  turnPlane(plane, heading);
  if (follow) map.panTo(position, { animate: false });
}

/** Called when the map becomes visible; Leaflet cannot size a hidden map. */
export function openMap() {
  if (!map) {
    create();
    drawPlan();
  }
  map.invalidateSize();
  draw();
}

let lastDraw = 0;

/** @param {object} t Telemetry. */
export function updatePosition(t) {
  if (t.lat == null || t.lon == null) return;
  position = [t.lat, t.lon];
  heading = t.hdg_true_deg ?? 0;
  const last = points.at(-1);
  if (!last || Math.hypot(last[0] - t.lat, last[1] - t.lon) > TRAIL_STEP) points.push(position);
  // Twice a second looks smooth on a map and spares the phone's battery.
  const now = performance.now();
  if (now - lastDraw > 500) {
    lastDraw = now;
    draw();
  }
}

/** @param {object} data Co-pilot message. */
export async function updateRoute(data) {
  destination = data.destination ?? null;
  if ("plan_id" in data && data.plan_id !== planId) loadPlan(data.plan_id);
  if (document.activeElement !== input) input.value = destination ? `${destination.icao} ${destination.city}` : "";
  if (data.flight_id !== flightId) {
    flightId = data.flight_id;
    await reloadTrail();
  }
  draw();
}

/** Fetch the whole path, after connecting or when a new flight starts. */
export async function reloadTrail() {
  try {
    points = (await api("track")).points;
  } catch {
    points = []; // The trail grows again from live data.
  }
}

async function choose(icao) {
  results.replaceChildren();
  input.blur();
  try {
    await updateRoute(await api("destination", "PUT", { icao }));
  } catch (error) {
    results.replaceChildren(el("li", { class: "empty", text: error.message }));
  }
}

let searchTimer;
input.addEventListener("focus", () => input.select());
input.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(async () => {
    const text = input.value.trim();
    if (text.length < 2) return results.replaceChildren();
    try {
      const found = await api(`airports?q=${encodeURIComponent(text)}`);
      if (text !== input.value.trim()) return; // An older, slower answer.
      results.replaceChildren(
        ...(found.length
          ? found.map((a) => {
              const button = el("button", { type: "button" }, el("b", { text: a.icao }), a.name);
              button.addEventListener("click", () => choose(a.icao));
              return el("li", {}, button);
            })
          : [el("li", { class: "empty", text: "No airport found" })]),
      );
    } catch (error) {
      results.replaceChildren(el("li", { class: "empty", text: error.message }));
    }
  }, 200);
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = input.value.trim();
  const first = results.querySelector("button");
  if (!text) choose(null);
  else if (first) first.click();
  else choose(text);
});
// The clear button inside a search field.
input.addEventListener("search", () => input.value || choose(null));
followButton.addEventListener("click", () => setFollow(!follow));

/** Show or hide every route in the logbook. */
async function toggleRoutes() {
  const on = routesButton.getAttribute("aria-pressed") !== "true";
  flown.clearLayers();
  routesButton.setAttribute("aria-pressed", String(on));
  if (!on) return;
  let routes;
  try {
    routes = await api("routes");
  } catch {
    routes = [];
  }
  if (!routes.length) {
    routesButton.setAttribute("aria-pressed", "false");
    routesButton.querySelector("span").textContent = "No routes yet";
    setTimeout(() => (routesButton.querySelector("span").textContent = "My routes"), 3000);
    return;
  }
  const lines = L.featureGroup(routes.map(({ departure, arrival, flights, path: [from, to] }) => {
    // The shorter way around the world.
    const end = [to[0], to[1] + 360 * Math.round((from[1] - to[1]) / 360)];
    return L.polyline([from, end], { color: "#f3f8fd", weight: Math.min(6, 1.5 + flights), opacity: 0.75 })
      .bindTooltip(`${departure} to ${arrival}, ${flights === 1 ? "1 flight" : `${flights} flights`}`, { sticky: true });
  }));
  flown.addLayer(lines);
  setFollow(false);
  map.fitBounds(lines.getBounds(), { padding: [50, 80], maxZoom: 9 });
}
routesButton.addEventListener("click", toggleRoutes);
