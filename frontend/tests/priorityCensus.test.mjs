import { test } from 'node:test';
import assert from 'node:assert/strict';
import {matches, matchingStrata, readRelease} from '../src/lib/priorityCensus.js';

const row = ['D','Fictional','D',['X','Y'],'Subtype of disorder',0,0,2,{X:[0],Y:[1]},0];
const patterns = ['?h','v?'];
test('route and gene have to match in the same clinical stratum', () => {
    const check = (q, col, state) => matches(row,q,col,state,'disorder',patterns);
    assert.equal(check('x',0,'v'),false);
    assert.equal(check('Y',0,'v'),true);
    assert.equal(check('Fictional',-1,'h'),true);
    assert.equal(check('Y',1,'v'),false);
    const d = {genes: {X:[],Y:[]}, strata:[{gene:'X',states:'?h'},{gene:'Y',states:'v?'}]};
    assert.deepEqual(matchingStrata(d,-1,'h','Y'),[]);
    assert.deepEqual(matchingStrata(d,0,'','y'),[d.strata[1]]);
    assert.equal(matches(row,'',-1,'','unlinked',patterns),false);
});
test('declines unverified release paths', async () => {
    await assert.rejects(readRelease({version:'x',hashes:{},shards:{}},'unknown.json'),/Unrecognised/);
});
