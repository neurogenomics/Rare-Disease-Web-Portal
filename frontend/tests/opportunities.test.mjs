import test from 'node:test';
import assert from 'node:assert/strict';
import {reviewRows} from '../src/lib/opportunities.js';

const data={rows:[
  {gene:'X',action:'Existing work',compartmentCall:'CNS myeloid evidence'},
  {gene:'Y',action:'Explore feasibility'},
  {gene:'A',action:'Unreviewed',queue:true},
  {gene:'Z',action:'Test restoration'}
],leads:{A:[{tags:['DN']}]},cells:{A:{call:'Shared'},X:{call:'Shared'}}};
test('new proposals exclude existing and unchecked work',()=>{
  assert.deepEqual(reviewRows(data,'short','').map(r=>r.gene),['Z','Y']);
  assert.deepEqual(reviewRows(data,'queue','').map(r=>r.gene),['A']);
  assert.deepEqual(reviewRows(data,'brain','').map(r=>r.gene),['X']);
});
test('mechanism tag and cell pattern intersect without inferring new indications',()=>{
  assert.deepEqual(reviewRows(data,'biology','','Shared','DN').map(r=>r.gene),['A']);
  assert.equal(reviewRows(data,'active','X','Shared','DN').length,0);
});
