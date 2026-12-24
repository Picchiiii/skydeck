/** Moving scales for speed, altitude and heading. */

/**
 * A scale that slides behind a fixed readout.
 *
 * Marks are reused: each one keeps its place on the scale until it is far out
 * of view, so only the scale as a whole moves and the browser does no layout.
 */
export class Tape {
  /**
   * @param {HTMLElement} box Visible window.
   * @param {object} options
   * @param {number} options.step Distance between labels.
   * @param {number} options.pixels Pixels per unit.
   * @param {(value: number) => string} options.label Text of a mark; empty for none.
   * @param {boolean} [options.across] Whether it runs left to right.
   */
  constructor(box, { step, pixels, label, across = false }) {
    Object.assign(this, { box, step, pixels, label, across, value: null, marks: [] });
    this.strip = document.createElement("div");
    this.strip.className = "strip";
    box.append(this.strip);
    new ResizeObserver(() => this.build()).observe(box);
  }

  build() {
    this.size = this.across ? this.box.clientWidth : this.box.clientHeight;
    const count = Math.ceil(this.size / (this.step * this.pixels)) + 3;
    if (count === this.marks.length) return;
    this.marks = Array.from({ length: count }, () => {
      const element = document.createElement("i");
      element.style.setProperty("--length", `${this.step * this.pixels}px`);
      return { element, at: null };
    });
    this.strip.replaceChildren(...this.marks.map((mark) => mark.element));
    this.draw();
  }

  /** @param {?number} value Value in the middle; null hides the scale. */
  show(value) {
    if (value === this.value) return;
    this.value = value;
    this.draw();
  }

  draw() {
    this.strip.hidden = this.value === null;
    if (this.value === null || !this.marks.length) return;
    const move = this.value * this.pixels;
    this.strip.style.transform = this.across ? `translateX(${-move}px)` : `translateY(${move}px)`;
    const first = Math.floor(this.value / this.step - this.marks.length / 2);
    for (let n = first; n < first + this.marks.length; n++) {
      const mark = this.marks[((n % this.marks.length) + this.marks.length) % this.marks.length];
      if (mark.at === n) continue;
      mark.at = n;
      const place = n * this.step * this.pixels;
      mark.element.style.transform = this.across ? `translateX(${place}px)` : `translateY(${-place}px)`;
      const text = this.label(n * this.step);
      mark.element.textContent = text;
      mark.element.classList.toggle("off", text === "");
    }
  }
}
