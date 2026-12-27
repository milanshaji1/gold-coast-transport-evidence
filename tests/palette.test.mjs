import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

const css = await readFile(new URL("../site/style.css", import.meta.url), "utf8");
const colour = (name) => css.match(new RegExp(`--${name}: (#[0-9a-f]{6});`))[1];
const opacity = Number(css.match(/\.square \{[^}]*fill-opacity: ([\d.]+);/)[1]);
const outline = css.match(/\.square \{[^}]*stroke: var\(--([\w-]+)\);/)[1];
const GROUND = { land: "#f2efe9", housing: "#e0dfdf", water: "#aad3df", park: "#c8facc" };

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
const linear = (c) => c.map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
const times = (matrix, v) => matrix.map((row) => row.reduce((sum, x, i) => sum + x * v[i], 0));
const over = (top, ground) => top.map((v, i) => v * opacity + ground[i] * (1 - opacity));

// Full red-green colour blindness, from Machado, Oliveira and Fernandes (2009).
const VISION = {
  "full colour": [
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
  ],
  protanopia: [
    [0.152286, 1.052583, -0.204868],
    [0.114503, 0.786281, 0.099216],
    [-0.003882, -0.048116, 1.051998],
  ],
  deuteranopia: [
    [0.367322, 0.860646, -0.227968],
    [0.280085, 0.672501, 0.047413],
    [-0.01182, 0.04294, 0.968881],
  ],
};
// The OKLab colour space, where equal distances look about equally different.
function oklab(c) {
  const cones = times(
    [
      [0.4122214708, 0.5363325363, 0.0514459929],
      [0.2119034982, 0.6806995451, 0.1073969566],
      [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    c,
  ).map(Math.cbrt);
  return times(
    [
      [0.2104542553, 0.793617785, -0.0040720468],
      [1.9779984951, -2.428592205, 0.4505937099],
      [0.0259040371, 0.7827717662, -0.808675766],
    ],
    cones,
  );
}
const difference = (a, b) => {
  const [p, q] = [oklab(a), oklab(b)];
  return 100 * Math.hypot(...p.map((v, i) => v - q[i]));
};
const light = (c) => times([[0.2126, 0.7152, 0.0722]], linear(c))[0];

test("the colour maths matches the published values for white and red", () => {
  const rounded = (hex) => oklab(linear(rgb(hex))).map((v) => Math.abs(v).toFixed(3));
  assert.deepEqual(rounded("#ffffff"), ["1.000", "0.000", "0.000"]);
  assert.deepEqual(rounded("#ff0000"), ["0.628", "0.225", "0.126"]);
});

test("the three kinds of square look different with red-green colour blindness", () => {
  for (const [ground, hex] of Object.entries(GROUND))
    for (const [vision, matrix] of Object.entries(VISION))
      for (const [a, b] of [
        ["state", "council"],
        ["council", "mixed"],
        ["state", "mixed"],
      ]) {
        const [p, q] = [a, b].map((name) =>
          times(matrix, linear(over(rgb(colour(name)), rgb(hex)))),
        );
        const gap = difference(p, q);
        assert.ok(gap >= 10, `${a} and ${b} on ${ground}, ${vision}: ${gap.toFixed(1)}`);
      }
});

test("the squares' outline stands out from the street map", () => {
  for (const [ground, hex] of Object.entries(GROUND)) {
    const [dark, pale] = [light(rgb(colour(outline))), light(rgb(hex))].sort((a, b) => a - b);
    assert.ok((pale + 0.05) / (dark + 0.05) >= 3, ground);
  }
});
