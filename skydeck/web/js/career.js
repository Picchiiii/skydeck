/** Rank, streak and achievements in the logbook. */

import { el, icon } from "./api.js";
import { duration, number } from "./format.js";
import { toUnit, unitName } from "./units.js";

const byId = (id) => document.getElementById(id);
const days = (count) => (count === 1 ? "1 day" : `${number(count)} days`);
const day = (iso) => new Date(`${iso}T12:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

const SHOWN = {
  h: (value, goal) => `${number(Math.floor(value))} of ${number(goal)} h`,
  nm: (value, goal) => `${number(toUnit("distance", value))} of ${number(toUnit("distance", goal))} ${unitName("distance")}`,
  kt: (value, goal) => `${number(Math.floor(value))} of ${number(goal)} kt`,
  "": (value, goal) => `${number(value)} of ${number(goal)}`,
};

function achievement({ title, text, value, goal, unit, earned_on: earned }) {
  const parts = [
    el("span", { class: "main" }, el("b", { text: title }), el("small", { text })),
    el("small", { class: "when", text: earned ? day(earned) : SHOWN[unit](value, goal) }),
  ];
  return el("li", earned ? { class: "earned" } : {}, icon(earned ? "medal" : "goal"), ...parts);
}

/** @param {object} career One entry of /api/career. */
export function drawCareer(career) {
  byId("career").hidden = !career?.flights;
  if (!career?.flights) return;
  const { hours, rank, rank_from_h: from, next_rank: next } = career;
  byId("rank").textContent = rank;
  byId("rank-next").textContent = next
    ? `${duration((next.hours - hours) * 60)} more in the air to ${next.title.toLowerCase()}`
    : "The highest rank";
  const bar = byId("rank-bar");
  const share = next ? (hours - from) / (next.hours - from) : 1;
  bar.style.setProperty("--share", share);
  bar.setAttribute("aria-valuenow", Math.round(share * 100));
  byId("streak").textContent = career.streak_days > 1
    ? `Flying ${days(career.streak_days)} in a row. Your best is ${days(career.best_streak_days)}.`
    : career.best_streak_days > 1
      ? `Your best run is ${days(career.best_streak_days)} in a row.`
      : "Fly on two days in a row to start a streak.";
  const earned = career.achievements.filter((a) => a.earned_on).sort((a, b) => b.earned_on.localeCompare(a.earned_on));
  const open = career.achievements.filter((a) => !a.earned_on).sort((a, b) => b.value / b.goal - a.value / a.goal);
  byId("achievements-count").textContent = `Achievements, ${earned.length} of ${career.achievements.length}`;
  byId("achievements").replaceChildren(...[...earned, ...open].map(achievement));
}
