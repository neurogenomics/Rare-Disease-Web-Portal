import test from 'node:test';
import assert from 'node:assert/strict';
import {casePhenotypeObservations, caseTreatmentObservations, matchPublishedCaseIdentity,
  mergeCaseObservationRefs, publishedGenotypeLabel, treatmentEndpointRefs} from '../src/lib/alleleCaseModel.js';

const source = 'https://example.org/primary-patient-genotype';
const mapping = variantId => ({variantId,status:'exact',normalizedTranscript:'NM_000001.3',
  normalizedHgvsC:variantId === '123' ? 'c.352C>T' : 'c.525C>A',
  normalizationRationale:'Primary nucleotide identity with a sourced versioned transcript bridge.',sourceUrls:[source]});
const publishedCase = (overrides={}) => ({id:'patient1',gene:'GENE1',diseaseId:'OMIM:1',
  evidenceScope:'patient_genotype',variantIds:['123','124'],
  genotype:{id:'family1-genotype',kind:'compound_heterozygous',phase:'in_trans',
    alleles:[{variantId:'123',copyCount:1,reportedHgvsC:'c.352C>T'},
      {variantId:'124',copyCount:1,reportedHgvsC:'c.525C>A'}]},
  subject:{id:'patient1',sourceLabel:'Older sibling'},
  identityEvidence:{gene:'GENE1',diseaseId:'OMIM:1',status:'exact',sourceUrls:[source],
    alleleMappings:[mapping('123'),mapping('124')]},...overrides});
const match = item => matchPublishedCaseIdentity(item,{gene:'GENE1',diseaseId:'OMIM:1',variantId:'123'});

test('primary complete nucleotide genotype identity qualifies discovery without functional mechanism', () => {
  const item=publishedCase();
  assert.equal(match(item).qualified,true);
  assert.equal(match({...item,mechanismEvidence:undefined}).qualified,true);
  assert.equal(matchPublishedCaseIdentity(item,{gene:'GENE1',diseaseId:'OMIM:1',variantId:'124'}).qualified,true);
  assert.match(match(item).reason,/does not attribute.*response.*allele alone/i);
  assert.match(publishedGenotypeLabel(item),/c\.352C>T.*c\.525C>A/);
});

test('a partial compound identity, duplicate mapping or contradictory copy count never verifies a whole genotype', () => {
  const item=publishedCase();
  for (const changes of [
    {identityEvidence:{...item.identityEvidence,alleleMappings:[mapping('123')]}},
    {identityEvidence:{...item.identityEvidence,alleleMappings:[mapping('123'),mapping('123')]}},
    {identityEvidence:{...item.identityEvidence,alleleMappings:[mapping('123'),{...mapping('124'),status:'unresolved'}]}},
    {identityEvidence:{...item.identityEvidence,alleleMappings:[mapping('123'),{...mapping('124'),normalizedTranscript:'NM_000001'}]}},
    {variantIds:['123']}, {variantIds:['123','124','124']},
    {genotype:{...item.genotype,alleles:[item.genotype.alleles[0],{...item.genotype.alleles[1],copyCount:2}]}},
    {genotype:{...item.genotype,alleles:[item.genotype.alleles[0],null]}},
  ]) assert.equal(match({...item,...changes}).qualified,false,JSON.stringify(changes));
});

test('the same protein label does not match an alternate nucleotide identifier or unresolved primary identity', () => {
  const item=publishedCase({variantLabel:'p.G666R'});
  assert.equal(matchPublishedCaseIdentity(item,{gene:'GENE1',diseaseId:'OMIM:1',variantId:'125'}).qualified,false);
  for (const changes of [{status:'unresolved'}, {gene:'OTHER'}, {diseaseId:'OMIM:2'}, {sourceUrls:['https://']}]) {
    assert.equal(match({...item,identityEvidence:{...item.identityEvidence,...changes}}).qualified,false);
  }
  assert.equal(match({...item,identityEvidence:{...item.identityEvidence,alleleMappings:
    [mapping('123'),{...mapping('124'),normalizedHgvsC:'p.G666R'}]}}).qualified,false);
});

test('legacy examples qualify discovery only through explicitly resolver-verified case identity', () => {
  const item=publishedCase({identityEvidence:undefined});
  assert.equal(match(item).qualified,false);
  assert.equal(matchPublishedCaseIdentity(item,{gene:'GENE1',diseaseId:'OMIM:1',variantId:'123',legacyCaseIds:['patient1']}).qualified,true);
});

test('patient observation provenance remains separate across siblings sharing one genotype', () => {
  const observations=[{hpoId:'HP:0001250',label:'Seizure',present:true,mapping:'direct',sourceUrls:[source]},
    {hpoId:'HP:0001263',label:'Global developmental delay',present:false,mapping:'direct',sourceUrls:[source]}];
  const older=casePhenotypeObservations(publishedCase({observedPhenotypes:observations}));
  const younger=casePhenotypeObservations(publishedCase({id:'patient2',subject:{id:'patient2',sourceLabel:'Younger sibling'},observedPhenotypes:observations}));
  assert.equal(older[1].present,false);
  assert.equal(older[0].genotypeId,younger[0].genotypeId);
  assert.notEqual(older[0].subjectId,younger[0].subjectId);
  assert.equal(mergeCaseObservationRefs(older,[...older,...younger]).length,4);
  assert.deepEqual(casePhenotypeObservations(publishedCase({observedPhenotypes:[{...observations[0],sourceUrls:[]}]})),[]);
});

test('treatment observations and exact result links require explicit patient, genotype and relationship scopes', () => {
  const item=publishedCase();
  const valid={id:'response1',patientCaseId:item.id,genotypeId:item.genotype.id,sourceUrls:[source],
    endpointResultRefs:[{assessmentId:'therapy1',resultId:'result1',relationship:'same_patient'}]};
  const selected=caseTreatmentObservations({...item,treatmentObservations:[valid,
    {...valid,patientCaseId:'patient2'}, {...valid,genotypeId:'another-genotype'}, {...valid,sourceUrls:[]}]});
  assert.equal(selected.length,1);
  assert.equal(treatmentEndpointRefs(selected[0])[0].resultId,'result1');
  assert.deepEqual(treatmentEndpointRefs({endpointResultRefs:[
    {...valid.endpointResultRefs[0],relationship:'allele_response'}, {assessmentId:'therapy1',relationship:'same_patient'}]}),[]);
  assert.deepEqual(caseTreatmentObservations({treatmentObservations:[{sourceUrls:[source]}]}),[]);
});
