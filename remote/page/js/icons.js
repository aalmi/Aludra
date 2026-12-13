// The line drawings of the page: own drawings on 24 x 24
// unless a view box is named. Colour, stroke width and size come from the style sheets.
import { h } from "./render.js";

const circle = (cx, cy, r) => h("circle", { cx, cy, r });
const rect = (x, y, width, height, rx) => h("rect", { x, y, width, height, rx });
const path = d => h("path", { d });

const SHAPES = {
  photos: () => [rect(3.5, 5, 17, 14, 3), circle(9, 10, 1.5), path("M4 17l5-4.5 3.5 3 3-2.5 4.5 4")],
  slideshow: () => [rect(3.5, 5, 17, 14, 3), path("M10.4 9.3v5.4l4.6-2.7z")],
  display: () => [circle(12, 12, 3.6), path("M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6L18 18M6 18l1.4-1.4M16.6 7.4L18 6")],
  widgets: () => [rect(4, 4, 7, 7, 2), rect(13, 4, 7, 7, 2), rect(4, 13, 7, 7, 2), rect(13, 13, 7, 7, 2)],
  wifi: () => [
    path("M3.5 9.6a12.5 12.5 0 0 1 17 0M6.6 13a8 8 0 0 1 10.8 0M9.6 16.3a3.8 3.8 0 0 1 4.8 0"),
    h("path", { d: "M12 19.4h.01", "stroke-width": 2.6 }),
  ],
  general: () => [path("M4 7h10M18 7h2M4 17h2M10 17h10"), circle(16, 7, 2), circle(8, 17, 2)],
  neutral: () => [h("path", { d: "M8 8h.01M16 8h.01M8 16h.01M16 16h.01", "stroke-width": 2.6 })],
  search: () => [circle(10.5, 10.5, 6.5), path("M15.5 15.5L21 21")],
  lock: () => [rect(5.5, 10.5, 13, 9.5, 2.2), path("M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5")],
  sunSmall: () => [circle(12, 12, 4), path("M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8")],
  sunLarge: () => [circle(12, 12, 4.4), path("M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1")],
};

const BOXED = {
  back: ["0 0 11 19", "M9 2L2 9.5 9 17"],
  chevron: ["0 0 8 14", "M1.5 1.5L7 7l-5.5 5.5"],
  check: ["0 0 20 20", "M4 10.5l4 4 8-9"],
  photoCheck: ["0 0 20 20", "M5.5 10.5l3 3 6-7"],
};

const attributes = (viewBox, className) => ({ viewBox, class: className, "aria-hidden": "true", focusable: "false" });

// A drawing by name. `className` decides how it is drawn.
export function icon(name, className) {
  if (BOXED[name]) return h("svg", attributes(BOXED[name][0], className), path(BOXED[name][1]));
  return h("svg", attributes("0 0 24 24", className), SHAPES[name]());
}

// The drawing of a plugin from its description: a path on 24 x 24.
export function drawing(d) {
  return h("svg", attributes("0 0 24 24"), path(d));
}

const SPINNER_STROKES = 8;

// The waiting sign: eight strokes around the centre, growing in strength (11.2).
export function spinner() {
  const strokes = [];
  for (let number = 0; number < SPINNER_STROKES; number += 1) {
    const turn = `rotate(${(360 / SPINNER_STROKES) * number} 12 12)`;
    const opacity = 0.2 + (0.8 * number) / (SPINNER_STROKES - 1);
    strokes.push(h("path", { d: "M12 3.5v4", transform: turn, opacity }));
  }
  return h("svg", attributes("0 0 24 24", "spinner"), strokes);
}
