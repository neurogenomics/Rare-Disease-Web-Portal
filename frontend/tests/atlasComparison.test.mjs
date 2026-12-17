import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CW, coverage, rankedRows, matches } from '../src/lib/atlasComparison.js';
const data = name => JSON.parse(readFileSync(new URL('../public/data/evidence/'+name+'.json', import.meta.url)));

test('new coverage and previous zero positives remain separate', () => {
  const old = {testedRows: 10, positiveSignificant: 0, negativeSignificant: 1};
  const atlases = {[CW]: {positiveSignificant: 1}};
  assert.equal(coverage({atlases}), 'new_coverage');
  atlases.HumanCellLandscape = old;
  assert.equal(coverage({atlases}), 'previously_tested');
  old.positiveSignificant = 1;
  assert.equal(coverage({atlases}), '');
  assert.equal(coverage(undefined), '');
});

test('only strictly significant signed results are ranked within an exact atlas', () => {
  const rows = [null,0,.04,.05,-1].flatMap(q => [1,-1].map(estimate => ({atlas:CW, q, estimate})));
  for (const sign of [1,-1]) {
    assert.deepEqual(rankedRows(rows, CW, sign).map(r => r.q), [0,.04]);
    assert.equal(rankedRows(rows,'Other',sign).length,0);
  }
});

test('search favours exact matches and accepts lowercase HPO IDs', () => {
  const items = [{id:'HP:0000001',label:'Seizure subtype'},{id:'HP:0001250',label:'Seizure'}];
  for (const key of ['seizure',' hp:0001250 ']) assert.equal(matches(items,key)[0].id,'HP:0001250');
});

test('release gains reconcile to signed source rows', () => {
  const index = data('atlasIndex').phenotypes;
  const gains = data('atlasSearch').items.filter(t => t.gain);
  assert.equal(gains.length,791);
  assert.equal(gains.filter(t => t.gain==='previously_tested').length,628);
  for (const term of gains) {
    assert.equal(term.gain,coverage(index[term.id]));
    const rows = rankedRows(data('scbasecount/'+term.id.replace(':','_')).rows,CW);
    assert.equal(rows.length,term.positive[0]);
    assert.equal(rows[0].q,index[term.id].atlases[CW].top.q);
  }
});

test('biological controls retain exact organ, lineage and rank', () => {
  for (const [hp,first] of [['0001638','Heart: Ventricular cardiomyocyte'],['0000556','Eye: Rod cell'],
    ['0012622','Urine: Podocyte'],['0005110','Heart: Ventricular cardiomyocyte']]) {
    const rows = rankedRows(data('scbasecount/HP_'+hp).rows, CW);
    assert.equal(rows[0].cell,first);
    if (hp === '0005110') assert.equal(rows[2].cell,'Heart: Atrial cardiomyocyte');
  }
});
