import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CW, sources, phenotypeHref, positiveEnrichment, coverage, rankedRows, matches } from '../src/lib/atlasComparison.js';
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

test('positive enrichments exclude missing and nonpositive estimates and threshold ties', () => {
  const rows = [null,0,.04,.05,-1].flatMap(q => [1,0,-1,null,Infinity].map(estimate => ({atlas:CW, q, estimate})));
  assert.deepEqual(rankedRows(rows, CW).map(r => [r.q,r.estimate]), [[0,1],[.04,1]]);
  assert.equal(rankedRows(rows,'Other').length,0);
  assert.deepEqual(rows.filter(r => positiveEnrichment(r,.01)).map(r => r.q),[0]);
});

test('home and saved comparisons use the original explorer URL contract', () => {
  assert.equal(phenotypeHref(null), '/phenotype');
  const url = new URL(phenotypeHref('hp:0001638'),'https://example.org');
  assert.equal(url.pathname,'/phenotype');
  assert.equal(url.searchParams.get('jump'),'HP:0001638');
  assert.equal(url.searchParams.get('db_type'),CW);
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

test('bladder results include positive T cell labels and exclude the depleted prostate population', () => {
  const rows = ['scbasecount','associations'].flatMap(folder => data(folder + '/HP_0000009').rows);
  assert.ok(rows.some(r => r.cell === 'Prostate gland: Plasma cell' && r.estimate < 0));
  const results = sources.map(atlas => rankedRows(rows, atlas));
  assert.deepEqual(results.map(r => r.length), [23,1,3]);
  assert.ok(results.flat().every(r => r.estimate > 0 && r.q < .05));
  assert.ok(results[0].some(r => r.cell === 'Thymus: Double negative T cell'));
});
