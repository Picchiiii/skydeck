/** Turns telemetry values into display text. Missing values become a dash. */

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

/** Formatters by data-field name. */
export const FIELDS = {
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
  fuel_kg: (t) => orEmpty(t.fuel_kg, integer),
  fuel_pct: (t) => orEmpty(t.fuel_pct, (v) => `${Math.round(v)}%`),
  wind: (t) =>
    known(t.wind_dir_deg) && known(t.wind_kt) ? `${compass(t.wind_dir_deg)}° ${Math.round(t.wind_kt)} kt` : EMPTY,
  wind_components: components,
  gear,
  flaps: (t) => (known(t.flaps_index) ? (t.flaps_index ? `${t.flaps_index} of ${t.flaps_max ?? "?"}` : "Up") : EMPTY),
  parking_brake: (t) => orEmpty(t.parking_brake, (v) => (v ? "Set" : "Released")),
  g_force: (t) => orEmpty(t.g_force, (v) => minus(v.toFixed(2))),
  oat_c: (t) => orEmpty(t.oat_c, (v) => `${integer(v)} °C`),
  sim_rate: (t) => orEmpty(t.sim_rate, (v) => `${v}×`),
  time_utc_s: (t) => orEmpty(t.time_utc_s, clock),
  time_local_s: (t) => orEmpty(t.time_local_s, clock),
};

/** Colour class by data-field name; fields not listed stay white. */
export const TONES = {
  gear: (t) => ({ Down: "engaged", Moving: "caution" })[gear(t)] ?? "",
  parking_brake: (t) => (t.parking_brake ? "caution" : ""),
  sim_rate: (t) => (known(t.sim_rate) && t.sim_rate !== 1 ? "caution" : ""),
};
