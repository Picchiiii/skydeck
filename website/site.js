/** Scrolling flies the aircraft: the sky, the horizon and the instruments follow the page. */

const byId = (id) => document.getElementById(id);
const legs = [...document.querySelectorAll("[data-alt]")];
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const world = byId("world");
const STEP = { speed: [10, 44], altitude: [1000, 84] }; // units and pixels between two marks

function buildTape(name, highest) {
  const [unit, pixels] = STEP[name];
  for (let value = 0; value <= highest; value += unit) {
    const mark = document.createElement("i");
    mark.style.top = `${(-value / unit) * pixels}px`;
    if (name === "altitude" || value % 20 === 0) mark.textContent = value.toLocaleString("en");
    byId(`${name}-strip`).append(mark);
  }
}

const moveTape = (name, value) => {
  const [unit, pixels] = STEP[name];
  byId(`${name}-strip`).style.transform = `translateY(${(value / unit) * pixels}px)`;
};

let middles = [];
function measure() {
  middles = legs.map((leg) => {
    const box = leg.getBoundingClientRect();
    return box.top + scrollY + box.height / 2;
  });
  fly();
}

const between = (a, b, share) => a + (b - a) * share;
const ease = (share) => share * share * (3 - 2 * share);
const text = (element, value) => {
  if (element.textContent !== value) element.textContent = value;
};

function fly() {
  waiting = false;
  const eye = scrollY + innerHeight / 2;
  let i = middles.findLastIndex((middle) => middle <= eye);
  i = Math.max(0, i);
  const next = Math.min(i + 1, legs.length - 1);
  const share = next === i ? 0 : ease(Math.min(1, Math.max(0, (eye - middles[i]) / (middles[next] - middles[i]))));
  const now = (name) => between(Number(legs[i].dataset[name]), Number(legs[next].dataset[name]), share);

  const nearest = legs[share < 0.5 ? i : next].dataset;
  document.body.dataset.sky = nearest.sky;
  text(byId("phase"), nearest.phase);
  text(byId("line"), nearest.line);
  const altitude = now("alt");
  // The last digits would only flicker.
  text(byId("height"), (altitude > 2000 ? Math.round(altitude / 100) * 100 : Math.round(altitude)).toLocaleString("en"));
  text(byId("altitude"), byId("height").textContent);
  text(byId("speed"), String(Math.round(now("speed"))));
  moveTape("speed", now("speed"));
  moveTape("altitude", altitude);
  if (!calm.matches) world.style.transform = `rotate(${now("bank").toFixed(2)}deg) translateY(${(18 + now("pitch") * 1.6).toFixed(2)}vh)`;
}

let waiting = false;
function request() {
  if (waiting) return;
  waiting = true;
  requestAnimationFrame(fly);
}

buildTape("speed", 340);
buildTape("altitude", 40000);
addEventListener("scroll", request, { passive: true });
new ResizeObserver(measure).observe(document.querySelector("main"));
addEventListener("resize", measure);
measure();

// --- The co-pilot answers ------------------------------------------------------

const aloud = byId("aloud");
const canSpeak = "speechSynthesis" in window;
byId("aloud-label").hidden = !canSpeak;

for (const button of byId("phrases").children) {
  button.addEventListener("click", () => {
    const { reply, spoken = reply, set } = button.dataset;
    for (const other of byId("phrases").children) other.removeAttribute("aria-pressed");
    button.setAttribute("aria-pressed", "true");
    byId("reply").textContent = reply;
    for (const old of document.querySelectorAll(".states .new")) old.classList.remove("new");
    if (set) {
      const [id, value] = set.split("=");
      byId(id).textContent = value;
      byId(id).classList.add("new");
    }
    if (canSpeak && aloud.checked) {
      speechSynthesis.cancel();
      const words = new SpeechSynthesisUtterance(spoken);
      words.lang = "en-US";
      speechSynthesis.speak(words);
    }
  });
}
aloud.addEventListener("change", () => {
  if (canSpeak && !aloud.checked) speechSynthesis.cancel();
});
