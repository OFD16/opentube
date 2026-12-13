// Original 120 BPM electronic score, generated locally at 48 kHz.
const fs = require("node:fs");
const hz = 48000,
  length = 36,
  wave = new Float32Array(hz * length * 2);
const pi = Math.PI,
  sin = Math.sin;
let seed = 440;
function noise() {
  seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
  return seed / 2147483648 - 1;
}
function event(start, duration, gain, pan, fn) {
  const j = Math.round(start * hz);
  for (let k = 0; k < duration * hz && j + k < hz * length; k++) {
    const s = fn(k / hz) * gain;
    wave[2 * (j + k)] += s * (1 - pan * 0.55);
    wave[2 * (j + k) + 1] += s * (1 + pan * 0.55);
  }
}
const f = (n) => 440 * 2 ** ((n - 69) / 12);
const chords = [
  [50, 57, 61, 64, 66],
  [45, 52, 56, 59, 64],
  [40, 47, 52, 56, 61],
  [42, 49, 52, 57, 61],
];
for (let bar = 0; bar < 18; bar++) {
  let t = bar * 2,
    c = chords[bar % 4];
  if (bar === 17) c = [50, 57, 61, 64, 66];
  c.forEach((n, i) =>
    event(
      t,
      2.65,
      0.063,
      (i - 2) * 0.4,
      (x) =>
        (1 - Math.exp(-x * 7)) *
        Math.exp(-x * 0.71) *
        Math.min(1, (2.65 - x) * 2) *
        (0.72 + 0.28 * sin(x * 4 * pi - 1)) *
        (sin(2 * pi * f(n) * x) +
          0.39 * sin(2 * pi * f(n) * 1.003 * x) +
          0.17 * sin(4 * pi * f(n) * x)),
    ),
  );
  for (let b = 0; b < 4; b++) {
    const at = t + b * 0.5;
    if (bar < 17 && (bar > 0 || b === 0) && !(bar === 7 && b > 1)) {
      event(
        at,
        0.32,
        0.44,
        0,
        (x) =>
          sin(2 * pi * (47 * x + 2.9 * (1 - Math.exp(-x * 49)))) *
          Math.exp(-x * 14),
      );
      event(
        at + 0.06,
        0.38,
        0.2,
        0,
        (x) =>
          sin(2 * pi * f(c[0] - 12) * x) * Math.sin((pi * x) / 0.38) ** 0.65,
      );
      if (b % 2 === 1)
        event(
          at,
          0.17,
          0.14,
          0,
          (x) => (noise() + 0.45 * sin(2 * pi * x * 179)) * Math.exp(-x * 29),
        );
      if (bar > 1)
        event(
          at + 0.25,
          0.12,
          0.067,
          b % 2 ? 0.6 : -0.6,
          (x) => noise() * Math.exp(-x * 43),
        );
    }
  }
  const notes = bar % 2 === 0 ? [2, 4, 3, 1, 2, 4] : [3, 2, 4, 3, 1, 2];
  notes.forEach((j, i) => {
    if (bar === 17 && i > 0) return;
    const note = f(c[j] + (bar >= 4 && i === 1 ? 24 : 12));
    event(
      t + [0, 0.375, 0.75, 1, 1.375, 1.75][i],
      1.05,
      0.11 * (i % 2 ? 0.66 : 1),
      sin(i * 2) * 0.7,
      (x) =>
        (1 - Math.exp(-x * 230)) *
        Math.exp(-x * 5.4) *
        (sin(
          pi * 2 * x * note +
            0.7 * sin(2 * pi * x * note * 2) * Math.exp(-x * 12),
        ) +
          0.2 * sin(2 * pi * x * note * 2.003)),
    );
  });
}
for (let i = 1; i < 9; i++) {
  event(
    i * 4 - 0.35,
    0.5,
    0.047,
    i % 2 ? 0.4 : -0.4,
    (x) =>
      Math.sin(x * pi * 2) ** 3 *
      (noise() + 0.38 * sin(2 * pi * (290 * x + 470 * x * x))),
  );
  event(i * 4, 0.66, 0.1, 0, (x) => sin(x * pi * 2 * f(81)) * Math.exp(-x * 9));
}
for (let t of [6.65, 10.5, 13.25, 16.7, 18, 22.5, 27.4, 30.3]) {
  event(
    t,
    0.1,
    0.075,
    0,
    (x) => Math.exp(-x * 55) * (noise() + sin(2 * pi * 1080 * x)),
  );
}
let raw = Buffer.alloc(wave.length * 2);
for (let i = 0; i < wave.length; i++) {
  const sec = i / 2 / hz;
  let y = wave[i] + 0.2 * (wave[i - 36000] || 0) + 0.1 * (wave[i - 72000] || 0);
  raw.writeInt16LE(
    30000 * Math.tanh(1.38 * y) * Math.min(1, sec * 30, (length - sec) * 0.8),
    2 * i,
  );
}
fs.writeFileSync("data/score.pcm", raw);
