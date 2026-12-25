/** Draws a flight as one picture to save or share. Nothing leaves the browser unless the user shares it. */

import { distance, duration, number, weight } from "./format.js";
import { day } from "./trends.js";

const [WIDTH, HEIGHT, EDGE] = [1080, 1350, 72];
const MAP = { x: EDGE, y: 330, width: WIDTH - 2 * EDGE, height: 430 };
const PROFILE = { x: EDGE, y: 790, width: WIDTH - 2 * EDGE, height: 120 };

const colour = (name) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();

/** Write text, smaller if it would be too wide. */
function write(c, text, x, y, { size, weight: bold = 500, fill = "ink", width = WIDTH - 2 * EDGE, align = "left" }) {
  c.textAlign = align;
  c.fillStyle = colour(fill);
  let now = size;
  do c.font = `${bold} ${now}px "Mona Sans", system-ui, sans-serif`;
  while (c.measureText(text).width > width && --now > 16);
  c.fillText(text, x, y, width);
}

function line(c, points, stroke, width) {
  c.beginPath();
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  Object.assign(c, { strokeStyle: colour(stroke), lineWidth: width, lineJoin: "round", lineCap: "round" });
  c.stroke();
}

/** Points of the path in a box, north up, with equal scales in both directions. */
function project({ lat, lon }, box) {
  const [south, north] = [Math.min(...lat), Math.max(...lat)];
  const [west, east] = [Math.min(...lon), Math.max(...lon)];
  const squeeze = Math.cos((((south + north) / 2) * Math.PI) / 180);
  const scale = Math.min(box.width / Math.max((east - west) * squeeze, 0.01), box.height / Math.max(north - south, 0.01));
  return lat.map((value, i) => [
    box.x + box.width / 2 + (lon[i] - (west + east) / 2) * squeeze * scale,
    box.y + box.height / 2 - (value - (south + north) / 2) * scale,
  ]);
}

function drawPath(c, flight, samples) {
  const inner = { x: MAP.x + 60, y: MAP.y + 60, width: MAP.width - 120, height: MAP.height - 120 };
  const points = project(samples, inner);
  line(c, points, "caution", 7);
  const ends = [[points[0], flight.departure], [points.at(-1), flight.arrival]];
  const close = Math.hypot(points[0][0] - points.at(-1)[0], points[0][1] - points.at(-1)[1]) < 90;
  for (const [i, [[x, y], name]] of ends.entries()) {
    c.beginPath();
    c.arc(x, y, 12, 0, 7);
    Object.assign(c, { fillStyle: colour("ink"), strokeStyle: colour("panel"), lineWidth: 5 });
    c.fill();
    c.stroke();
    if (!name || (close && i)) continue; // A flight back to the start needs one name.
    // On the side away from the other end, so that the route does not cross it.
    const above = y < ends[1 - i][0][1];
    write(c, name, Math.min(MAP.x + MAP.width - 70, Math.max(MAP.x + 70, x)), above ? y - 26 : y + 48, { size: 32, weight: 650, align: "center" });
  }
}

function drawProfile(c, { t, alt_msl_ft: altitude }) {
  const top = Math.max(...altitude, 1000);
  const low = Math.min(...altitude, 0);
  const points = t.map((at, i) => [
    PROFILE.x + (at / t.at(-1)) * PROFILE.width,
    PROFILE.y + PROFILE.height * (1 - (altitude[i] - low) / (top - low)),
  ]);
  c.beginPath();
  c.moveTo(PROFILE.x, PROFILE.y + PROFILE.height);
  for (const [x, y] of points) c.lineTo(x, y);
  c.lineTo(PROFILE.x + PROFILE.width, PROFILE.y + PROFILE.height);
  c.fillStyle = colour("raised");
  c.fill();
  line(c, points, "selected", 4);
}

/**
 * Draw a flight.
 * @param {object} flight From /api/flights/{id}.
 * @param {object | null} samples Its recording; without one, the picture has no route.
 * @returns {Promise<Blob>} A PNG.
 */
export async function drawPicture(flight, samples) {
  await Promise.all([500, 650, 750].map((bold) => document.fonts.load(`${bold} 32px "Mona Sans"`)));
  const canvas = document.createElement("canvas");
  Object.assign(canvas, { width: WIDTH, height: HEIGHT });
  const c = canvas.getContext("2d");
  c.fillStyle = colour("base");
  c.fillRect(0, 0, WIDTH, HEIGHT);

  const right = WIDTH - EDGE;
  write(c, [flight.callsign, flight.operation_name].filter(Boolean).join(", "), EDGE, 100, { size: 34, weight: 650, width: 600 });
  write(c, day(flight.started_at), right, 100, { size: 34, fill: "dim", align: "right", width: 320 });
  const half = (WIDTH - 2 * EDGE) / 2 - 70;
  write(c, flight.departure ?? "–", EDGE, 230, { size: 130, weight: 750, width: half });
  write(c, flight.arrival ?? "–", right, 230, { size: 130, weight: 750, width: half, align: "right" });
  line(c, [[WIDTH / 2 - 44, 186], [WIDTH / 2 + 40, 186]], "dim", 5);
  line(c, [[WIDTH / 2 + 20, 166], [WIDTH / 2 + 42, 186], [WIDTH / 2 + 20, 206]], "dim", 5);
  write(c, flight.departure_city ?? "", EDGE, 282, { size: 34, fill: "dim", width: half + 50 });
  write(c, flight.arrival_city ?? "", right, 282, { size: 34, fill: "dim", width: half + 50, align: "right" });

  c.fillStyle = colour("panel");
  c.beginPath();
  c.roundRect(MAP.x, MAP.y, MAP.width, MAP.height, 36);
  c.fill();
  if (samples) {
    drawPath(c, flight, samples);
    drawProfile(c, samples);
  } else {
    write(c, "Flown without a recording", WIDTH / 2, MAP.y + MAP.height / 2, { size: 34, fill: "dim", align: "center" });
  }

  const landed = flight.landing_fpm !== null;
  const facts = [
    ["Air time", duration(flight.air_s / 60)],
    ["Distance", distance(flight.distance_nm)],
    ["Fuel used", weight(flight.fuel_used_kg)],
    ["Block time", duration(flight.block_s / 60)],
    ["Highest altitude", `${number(flight.max_alt_ft)} ft`],
    ["Touchdown", landed ? `${number(flight.landing_fpm)} ft/min` : "–"],
  ];
  const column = (WIDTH - 2 * EDGE) / 3;
  facts.forEach(([name, value], i) => {
    const [x, y] = [EDGE + column * (i % 3), 975 + 110 * Math.floor(i / 3)];
    write(c, name, x, y, { size: 28, fill: "dim", width: column - 24 });
    write(c, value, x, y + 48, { size: 44, weight: 650, width: column - 24 });
  });

  line(c, [[EDGE, 1180], [right, 1180]], "line", 2);
  write(c, flight.aircraft ?? "", EDGE, 1240, { size: 32, weight: 650, width: 560 });
  write(c, "SkyDeck, Microsoft Flight Simulator", EDGE, 1284, { size: 26, fill: "dim", width: 560 });
  if (landed) {
    write(c, `${flight.landing_score}`, right, 1262, { size: 84, weight: 750, fill: "engaged", align: "right", width: 200 });
    write(c, `${flight.landing_label} landing, score of 100`, right, 1300, { size: 26, fill: "dim", align: "right", width: 340 });
  }
  return new Promise((done, fail) => canvas.toBlob((blob) => (blob ? done(blob) : fail(new Error("This browser could not make the picture."))), "image/png"));
}
