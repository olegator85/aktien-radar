// Tests für Zielboxen und Projektionen der Elliott-Wellen in engine.js. Start: node --test tests/engine_wellen.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const WR = new Function(readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'engine.js'), 'utf8') + ';return WR')();
const gleich = (ist, soll, was) => assert.ok(Math.abs(ist - soll) <= 1e-9 * Math.abs(soll), `${was}: ${ist} statt ${soll}`);

// Rocket Lab, Dezember 2026: Welle 1 fiel von 68,26 auf 42,12 (−38 %), Welle 2 erholte sich bis 61,44.
// In Dollar gerechnet lag die Zielbox der Welle 3 bei 9,16–19,15, also 70–85 % unter dem Kurs.
const W1 = Math.log(68.26 / 42.12);

test('Zielbox einer Abwärtswelle 3 misst Welle 1 prozentual', () => {
  const b = WR.boxFor(3, [68.26, 42.12, 61.44], -1, null);
  gleich(b.lo, 61.44 * Math.exp(-2 * W1), 'untere Kante, 2 × Welle 1');
  gleich(b.hi, 61.44 * Math.exp(-1.618 * W1), 'obere Kante, 1,618 × Welle 1');
});

test('Projektion der Welle 3 misst Welle 1 prozentual', () => {
  const c = { d: -1, n: 2, pts: [{ p: 68.26, i: 0, type: 'H' }, { p: 42.12, i: 10, type: 'L' }, { p: 61.44, i: 16, type: 'H', prov: true }] };
  const [w2, w3] = WR.proj(c, 20, 55.92);
  assert.equal(w2.p, 61.44);
  gleich(w3.p, 61.44 * Math.exp(-1.618 * W1), 'Welle 3');
});

test('Große Welle 1 abwärts: Zielbox bleibt über null statt zu verschwinden', () => {
  const b = WR.boxFor(3, [100, 40, 76], -1, null);  // −60 %, in Dollar läge 2 × Welle 1 bei −44
  assert.ok(b && b.lo > 0 && b.lo < b.hi);
  gleich(b.lo, 76 * 0.4 ** 2, 'untere Kante');
});

test('Auf- und Abwärtswellen sind spiegelbildlich (Kurs k ↔ K/k)', () => {
  const ab = [120, 70, 100, 40, 55, 25, 45, 35], K = 3000, auf = ab.map(p => K / p);
  for (let j = 2; j <= 8; j++) {
    const b = WR.boxFor(j, ab.slice(0, j), -1, null), s = WR.boxFor(j, auf.slice(0, j), 1, null);
    assert.ok(b && s, `Welle ${j}: Box fehlt`);
    gleich(s.lo, K / b.hi, `Welle ${j}, untere Kante`);
    gleich(s.hi, K / b.lo, `Welle ${j}, obere Kante`);
  }
});
