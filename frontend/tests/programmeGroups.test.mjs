import {test} from 'node:test';
import assert from 'node:assert/strict';
import {groupRows, searchGroups} from '../src/lib/programmeGroups.js';

const a = ['A','a','D','Alpha','one allele','class',false,['D','X'],'0.json','p','reduced function','','inspect scoped evidence'];
const b = ['A','b','D','Alpha','reduced dosage','dosage',false,['Y'],'0.json','p','reduced function','','inspect scoped evidence'];
test('grouping preserves dose and case subsets, separating competing effects',()=>{
    const groups=groupRows([a,b,['A','c','D','Alpha','activating','missense',true,['D'],'0.json','q','gain of function','','resolve subset first']]);
    assert.equal(groups.length,2);
    assert.equal(searchGroups(groups,'a','dosage').length,1);
    assert.equal(searchGroups(groups,'Y','')[0].tiers.length,2);
    assert.equal(searchGroups(groups,'gain','split')[0].id,'q');
    assert.equal(searchGroups(groups,'X','review').length,0);
    assert.throws(()=>groupRows([a,['B',...b.slice(1)]]),/Scope mismatch/);
});
