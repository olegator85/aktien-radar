// Tests für Kaufzonen, Zielboxen und Projektionen der Elliott-Wellen in engine.js. Start: node --test tests/engine_wellen.test.mjs
// Regel: Rückläufe (Kauf- und Verkaufszonen) und Ziele nach oben klassisch in Dollar, wie jedes Fibonacci-Werkzeug.
// Nur Ziele nach unten werden prozentual gemessen, weil ein Vielfaches in Dollar dort unter null fallen kann.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const WR = new Function(readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'engine.js'), 'utf8') + ';return WR')();
const gleich = (ist, soll, was) => assert.ok(Math.abs(ist - soll) <= 1e-9 * Math.abs(soll), `${was}: ${ist} statt ${soll}`);

test('Kaufzone ist der klassische Rücklauf 50–78,6 % in Dollar', () => {
  const b = WR.boxFor(2, [42.12, 61.44], 1, null);  // Rocket Lab, Stunde: Welle 1 von 42,12 auf 61,44
  assert.equal(b.name, 'Kaufzone');
  gleich(b.hi, 61.44 - 0.5 * 19.32, 'obere Kante, 50 %');
  gleich(b.lo, 61.44 - 0.786 * 19.32, 'untere Kante, 78,6 %');
});

test('Kaufzone deckt sich mit den Fibonacci-Linien derselben Welle', () => {
  const b = WR.boxFor(2, [42.12, 61.44], 1, null), f = WR.fib([{ p: 42.12 }, { p: 61.44 }]);
  gleich(b.hi, f.ret.find(r => r.f === 0.5).p, '50-%-Linie');
  gleich(b.lo, f.ret.find(r => r.f === 0.786).p, '78,6-%-Linie');
});

test('Verkaufszone nach einem Abwärtsimpuls ist klassisch: 38,2–50 % des ganzen Impulses', () => {
  const b = WR.boxFor(6, [31.55, 16.02, 22.0, 8.48, 11.79, 6.07], -1, null);  // D-Wave, Tag
  assert.equal(b.name, 'Verkaufszone');
  gleich(b.lo, 6.07 + 0.382 * 25.48, 'untere Kante');
  gleich(b.hi, 6.07 + 0.5 * 25.48, 'obere Kante');
});

test('Rücklauf von Welle 3 endet klassisch, höchstens knapp über dem Ende von Welle 1', () => {
  const b = WR.boxFor(4, [10, 20, 15, 40], 1, null);
  gleich(b.hi, 40 - 0.236 * 25, 'obere Kante');
  gleich(b.lo, 40 - 0.382 * 25, 'untere Kante');
  const k = WR.boxFor(4, [10, 20, 12, 22], 1, null);  // 38,2 % von Welle 3 läge unter dem Ende von Welle 1
  gleich(k.lo, 20 + 0.02 * 10, 'Grenze 2 % über Welle 1');
});

test('Zielbox nach oben ist das klassische Vielfache von Welle 1 in Dollar', () => {
  const b = WR.boxFor(3, [42.12, 61.44, 51.78], 1, null);
  gleich(b.lo, 51.78 + 1.618 * 19.32, 'untere Kante, 1,618 × Welle 1');
  gleich(b.hi, 51.78 + 2 * 19.32, 'obere Kante, 2 × Welle 1');
  assert.doesNotMatch(b.note, /prozentual/);
});

// Rocket Lab, Dezember 2026: Welle 1 fiel von 68,26 auf 42,12 (−38 %), Welle 2 erholte sich bis 61,44.
// In Dollar gerechnet lag die Zielbox der Welle 3 bei 9,16–19,15, also 70–85 % unter dem Kurs.
const W1 = Math.log(68.26 / 42.12);

test('Zielbox einer Abwärtswelle 3 misst Welle 1 prozentual und sagt das dazu', () => {
  const b = WR.boxFor(3, [68.26, 42.12, 61.44], -1, null);
  gleich(b.lo, 61.44 * Math.exp(-2 * W1), 'untere Kante, 2 × Welle 1');
  gleich(b.hi, 61.44 * Math.exp(-1.618 * W1), 'obere Kante, 1,618 × Welle 1');
  assert.match(b.note, /prozentual/);
});

test('Große Welle 1 abwärts: Zielbox bleibt über null statt zu verschwinden', () => {
  const b = WR.boxFor(3, [100, 40, 76], -1, null);  // −60 %, in Dollar läge 2 × Welle 1 bei −44
  assert.ok(b && b.lo > 0 && b.lo < b.hi);
  gleich(b.lo, 76 * 0.4 ** 2, 'untere Kante');
});

test('Welle C ist eine Kauf- oder Verkaufszone und bleibt in beide Richtungen klassisch', () => {
  const ab = [120, 70, 100, 40, 55, 25, 45, 35];  // Abwärtsimpuls, A von 25 auf 45, C steigt
  const c = WR.boxFor(8, ab, -1, null);
  gleich(c.lo, 35 + 20, 'C = A');
  gleich(c.hi, 35 + 1.618 * 20, 'C = 1,618 × A');
  const auf = [10, 30, 20, 60, 45, 80, 60, 70];  // Aufwärtsimpuls, A von 80 auf 60, C fällt
  const d = WR.boxFor(8, auf, 1, null);
  assert.equal(d.name, 'Kaufzone');
  gleich(d.hi, 70 - 20, 'C = A');
  gleich(d.lo, 70 - 1.618 * 20, 'C = 1,618 × A');
  assert.doesNotMatch(d.note, /prozentual/);
});

test('Projektionen folgen derselben Regel wie die Boxen', () => {
  const auf = { d: 1, n: 2, pts: [{ p: 42.12, i: 0, type: 'L' }, { p: 61.44, i: 10, type: 'H' }, { p: 55.83, i: 16, type: 'L', prov: true }] };
  const [w2, w3] = WR.proj(auf, 20, 55.83);
  gleich(w2.p, 61.44 - 0.618 * 19.32, 'Welle 2, 61,8 % Rücklauf');
  gleich(w3.p, w2.p + 1.618 * 19.32, 'Welle 3, 1,618 × Welle 1');
  const ab = { d: -1, n: 2, pts: [{ p: 68.26, i: 0, type: 'H' }, { p: 42.12, i: 10, type: 'L' }, { p: 61.44, i: 16, type: 'H', prov: true }] };
  const [v2, v3] = WR.proj(ab, 20, 55.92);
  assert.equal(v2.p, 61.44);
  gleich(v3.p, 61.44 * Math.exp(-1.618 * W1), 'Welle 3 abwärts, prozentual');
});
