/** Converts to the chosen units. Everything arrives in kg, NM, °C, ft and kt; ft and kt are never converted. */

const KINDS = {
  weight: { kg: ["kg", (v) => v], lb: ["lb", (v) => v * 2.2046226] },
  distance: { nm: ["NM", (v) => v], km: ["km", (v) => v * 1.852] },
  temperature: { c: ["°C", (v) => v], f: ["°F", (v) => (v * 9) / 5 + 32] },
};

let chosen = { weight: "kg", distance: "nm", temperature: "c", pressure: "hpa" };

/**
 * Use other units and relabel the page.
 * @param {object} next The units message.
 * @returns {boolean} Whether anything changed.
 */
export function setUnits(next) {
  const changed = Object.keys(next).some((kind) => next[kind] !== chosen[kind]);
  chosen = { ...chosen, ...next };
  if (changed) {
    for (const element of document.querySelectorAll("[data-unit]")) element.textContent = unitName(element.dataset.unit);
  }
  return changed;
}

/** @param {"weight" | "distance" | "temperature"} kind */
export const unitName = (kind) => KINDS[kind][chosen[kind]][0];

/** Convert for display. */
export const toUnit = (kind, value) => KINDS[kind][chosen[kind]][1](value);

/** Convert a typed weight back to kg. */
export const toKg = (value) => value / toUnit("weight", 1);
