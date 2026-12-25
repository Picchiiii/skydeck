/** Turns telemetry values into display text. Missing values become a dash. */

import { toUnit, unitName } from "./units.js";

export const EMPTY = "–";

const known = (value) => value !== null && value !== undefined;
const orEmpty = (value, format) => (known(value) ? format(value) : EMPTY);
const minus = (text) => text.replace("-", "−");
const pad = (value, length = 2) => String(value).padStart(length, "0");

const integer = (value) => minus(Math.round(value).toLocaleString("en-US"));
const signed = (value, digits) => (value > 0 ? "+" : "") + minus(value.toFixed(digits));

/** Compass directions run 001 to 360, never 000. */
const compass = (degrees) => pad(Math.round(degrees) % 360 || 360, 3);

const clock = (seconds) =>
  [seconds / 3600, (seconds / 60) % 60, seconds % 60].map((n) => pad(Math.floor(n))).join(":");

function gear(t) {
  if (t.gear_retractable === false) return "Fixed";
  if (!known(t.gear_pct)) return EMPTY;
  if (t.gear_pct >= 99) return "Down";
  return t.gear_pct <= 1 ? "Up" : "Moving";
}

function components(t) {
  if (!known(t.headwind_kt)) return EMPTY;
  const along = Math.round(Math.abs(t.headwind_kt));
  const across = Math.round(Math.abs(t.crosswind_kt));
  return `${t.headwind_kt < 0 ? "Tail" : "Head"} ${along}, ${t.crosswind_kt < 0 ? "left" : "right"} ${across} kt`;
}

const pair = (active, standby, digits) =>
  known(active) ? `${active.toFixed(digits)}, standby ${known(standby) ? standby.toFixed(digits) : EMPTY}` : EMPTY;

/** Formatters by data-field name. */
export const FIELDS = {
  com1: (t) => pair(t.com1_active_mhz, t.com1_standby_mhz, 3),
  com1_active: (t) => orEmpty(t.com1_active_mhz, (v) => v.toFixed(3)),
  com1_standby: (t) => orEmpty(t.com1_standby_mhz, (v) => v.toFixed(3)),
  nav1: (t) => pair(t.nav1_active_mhz, t.nav1_standby_mhz, 2),
  nav1_active: (t) => orEmpty(t.nav1_active_mhz, (v) => v.toFixed(2)),
  nav1_standby: (t) => orEmpty(t.nav1_standby_mhz, (v) => v.toFixed(2)),
  squawk: (t) => orEmpty(t.squawk, (v) => pad(v, 4)),
  aoa_deg: (t) => orEmpty(t.aoa_deg, (v) => `${signed(v, 1)}°`),
  afterburner: (t) => orEmpty(t.afterburner, (v) => (v ? "On" : "Off")),
  ias_kt: (t) => orEmpty(t.ias_kt, integer),
  gs_kt: (t) => orEmpty(t.gs_kt, integer),
  mach: (t) => orEmpty(t.mach, (v) => v.toFixed(2)),
  alt_msl_ft: (t) => orEmpty(t.alt_msl_ft, integer),
  alt_agl_ft: (t) => orEmpty(t.alt_agl_ft, integer),
  // Tens of feet per minute: single digits flicker too fast to read.
  vs_fpm: (t) => orEmpty(t.vs_fpm, (v) => signed(Math.round(v / 10) * 10 + 0, 0)),
  hdg_mag_deg: (t) => orEmpty(t.hdg_mag_deg, (v) => `${compass(v)}°`),
  pitch_deg: (t) => orEmpty(t.pitch_deg, (v) => `${signed(v, 1)}°`),
  bank_deg: (t) =>
    orEmpty(t.bank_deg, (v) => `${Math.abs(v).toFixed(0)}°${Math.abs(v) < 0.5 ? "" : v < 0 ? "L" : "R"}`),
  ap_speed_target_kt: (t) => orEmpty(t.ap_speed_target_kt, integer),
  ap_altitude_target_ft: (t) => orEmpty(t.ap_altitude_target_ft, integer),
  fuel_kg: (t) => orEmpty(t.fuel_kg, (v) => integer(toUnit("weight", v))),
  fuel_pct: (t) => orEmpty(t.fuel_pct, (v) => `${Math.round(v)}%`),
  wind: (t) =>
    known(t.wind_dir_deg) && known(t.wind_kt) ? `${compass(t.wind_dir_deg)}° ${Math.round(t.wind_kt)} kt` : EMPTY,
  wind_components: components,
  gear,
  flaps: (t) => (known(t.flaps_index) ? (t.flaps_index ? `${t.flaps_index} of ${t.flaps_max ?? "?"}` : "Up") : EMPTY),
  parking_brake: (t) => orEmpty(t.parking_brake, (v) => (v ? "Set" : "Released")),
  g_force: (t) => orEmpty(t.g_force, (v) => minus(v.toFixed(2))),
  oat_c: (t) => orEmpty(t.oat_c, (v) => `${integer(toUnit("temperature", v))} ${unitName("temperature")}`),
  sim_rate: (t) => orEmpty(t.sim_rate, (v) => `${v}×`),
  time_utc_s: (t) => orEmpty(t.time_utc_s, clock),
  time_local_s: (t) => orEmpty(t.time_local_s, clock),
};

/** Colour class by data-field name; fields not listed stay white. */
export const TONES = {
  afterburner: (t) => (t.afterburner ? "engaged" : ""),
  gear: (t) => ({ Down: "engaged", Moving: "caution" })[gear(t)] ?? "",
  parking_brake: (t) => (t.parking_brake ? "caution" : ""),
  sim_rate: (t) => (known(t.sim_rate) && t.sim_rate !== 1 ? "caution" : ""),
};

/** Minutes as "1 h 05" or "12 min". */
export function duration(minutes) {
  const whole = Math.round(minutes);
  return whole < 60 ? `${whole} min` : `${Math.floor(whole / 60)} h ${pad(whole % 60)}`;
}

/** Whole numbers with thousands separators. */
export const number = (value) => orEmpty(value, integer);

/** A weight in kg, in the chosen unit. */
export const weight = (kg) => orEmpty(kg, (v) => `${integer(toUnit("weight", v))} ${unitName("weight")}`);

/** A distance in NM, in the chosen unit. */
export const distance = (nm) => orEmpty(nm, (v) => `${integer(toUnit("distance", v))} ${unitName("distance")}`);

/** A distance with a decimal when it is short. */
function shortDistance(nm) {
  const value = toUnit("distance", nm);
  return `${value < 10 ? value.toFixed(1) : integer(value)} ${unitName("distance")}`;
}

function descentPath(c) {
  if (!known(c.path_deviation_ft) || c.phase !== "descent") return EMPTY;
  const feet = Math.round(Math.abs(c.path_deviation_ft) / 100) * 100;
  if (feet < 200) return "On path";
  if (c.path_deviation_ft < -4000) return "Too early";
  return `${integer(feet)} ft ${c.path_deviation_ft > 0 ? "high" : "low"}`;
}

/** Formatters by data-trip name, for the co-pilot message. */
export const TRIP = {
  route: (c) => (c.departure || c.destination ? `${c.departure ?? "…"} to ${c.destination?.icao ?? "…"}` : EMPTY),
  operation: (c) => (c.operation && (c.departure || c.destination)
    ? `${c.operation.name}${c.operation.rostered ? ", on your roster" : ""}` : ""),
  from: (c) => c.departure ?? EMPTY,
  to: (c) => c.destination?.icao ?? EMPTY,
  distance: (c) => orEmpty(c.distance_nm, shortDistance),
  next: (c) => (c.next_fix ? `${c.next_fix} ${shortDistance(c.next_fix_nm)}` : EMPTY),
  ete: (c) => orEmpty(c.ete_min, duration),
  tod: (c) => orEmpty(c.tod_min, (v) => (v >= 0.5 ? duration(v) : "Now")),
  path: descentPath,
  burn: (c) => orEmpty(c.burn_kgh, (v) => `${weight(v)}/h`),
  arrival_fuel: (c) => orEmpty(c.fuel_at_destination_kg, (v) => weight(Math.max(0, v))),
  g_max: (c) => orEmpty(c.g_max, (v) => minus(v.toFixed(1))),
  g_min: (c) => orEmpty(c.g_min, (v) => minus(v.toFixed(1))),
  endurance: (c) => orEmpty(c.endurance_min, duration),
};
