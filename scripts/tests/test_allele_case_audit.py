"""Counterexamples for patient identity, normalization and genotype evidence."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_snapshots import allele_case_errors


class AlleleCaseBoundaryTests(unittest.TestCase):
    def fixture(self):
        case = {
            'id': 'patient1', 'gene': 'TEST', 'diseaseId': 'OMIM:123456', 'variantIds': ['1'],
            'evidenceScope': 'patient_genotype', 'subject': {'id': 'source-p1', 'sourceLabel': 'Patient 1'},
            'genotype': {'id': 'shared-genotype', 'kind': 'homozygous', 'phase': 'homozygous',
                         'alleles': [{'variantId': '1', 'copyCount': 2}]},
            'identityEvidence': {'gene': 'TEST', 'diseaseId': 'OMIM:123456', 'status': 'exact',
                'sourceUrls': ['https://example.org/primary'], 'alleleMappings': [{
                    'variantId': '1', 'status': 'exact', 'normalizedTranscript': 'NM_123456.2',
                    'normalizedHgvsC': 'c.10A>G', 'normalizationRationale': 'Primary nucleotide and frozen accession.',
                    'sourceUrls': ['https://example.org/primary'],
                }]},
            'functionalObservations': [], 'treatmentObservations': [{
                'id': 'response1', 'patientCaseId': 'patient1', 'genotypeId': 'shared-genotype',
                'endpointResultRefs': [{'assessmentId': 'therapy1', 'resultId': 'result1', 'relationship': 'same_patient'}],
            }],
        }
        variants = {'1': {'title': 'NM_123456.2(TEST):c.10A>G (p.Ile4Val)', 'alleles': []}}
        endpoints = {'therapy1': {'endpointResults': [{'id': 'result1', 'hpoId': None, 'diseaseIds': ['OMIM:123456']}]}}
        return case, variants, endpoints

    def test_primary_identity_allows_unknown_mechanism_and_unmapped_outcome(self):
        self.assertEqual(allele_case_errors(*self.fixture()), [])

    def test_same_protein_different_nucleotide_does_not_match(self):
        case, variants, endpoints = self.fixture()
        variants['1']['title'] = 'NM_123456.2(TEST):c.10A>T (p.Ile4Val)'
        self.assertTrue(any('nucleotide expression' in error for error in allele_case_errors(case, variants, endpoints)))

    def test_unversioned_transcript_and_protein_only_are_rejected(self):
        case, variants, endpoints = self.fixture()
        case['identityEvidence']['alleleMappings'][0].update(normalizedTranscript='NM_123456', normalizedHgvsC='p.Ile4Val')
        self.assertTrue(any('versioned nucleotide' in error for error in allele_case_errors(case, variants, endpoints)))

    def test_compound_genotype_cannot_supply_an_isolated_allele_mechanism(self):
        case, variants, endpoints = self.fixture()
        case['functionalObservations'] = [{'evidenceScope': 'patient_genotype'}]
        case['mechanismEvidence'] = {'scope': {'variantId': '1'}}
        self.assertTrue(any('genotype assay promoted' in error for error in allele_case_errors(case, variants, endpoints)))
        case['functionalObservations'] = [{'evidenceScope': 'allele', 'variantId': '1',
            'observationScope': {'variantId': '1', 'unit': 'isolated_allele_heterologous_expression'}}]
        self.assertEqual(allele_case_errors(case, variants, endpoints), [])

    def test_siblings_retain_separate_response_identity(self):
        case, variants, endpoints = self.fixture()
        sibling = deepcopy(case)
        sibling['id'] = 'patient2'
        sibling['subject']['id'] = 'source-p2'
        self.assertTrue(any('different patient/genotype' in error for error in allele_case_errors(sibling, variants, endpoints)))
        sibling['treatmentObservations'][0]['patientCaseId'] = 'patient2'
        self.assertEqual(allele_case_errors(sibling, variants, endpoints), [])

    def test_unresolved_literature_case_cannot_claim_a_selected_clinvar_allele(self):
        case, variants, endpoints = self.fixture()
        case['identityEvidence']['status'] = 'unresolved'
        self.assertTrue(any('unresolved literature identity' in error for error in allele_case_errors(case, variants, endpoints)))
        case['variantIds'] = []
        case['genotype']['alleles'] = []
        case['identityEvidence']['alleleMappings'] = []
        self.assertEqual(allele_case_errors(case, variants, endpoints), [])

    def test_endpoint_reference_must_match_assessment_and_diagnosis(self):
        case, variants, endpoints = self.fixture()
        endpoints['therapy1']['endpointResults'][0]['diseaseIds'] = ['OMIM:654321']
        self.assertTrue(any('diagnosis differs' in error for error in allele_case_errors(case, variants, endpoints)))
        case['treatmentObservations'][0]['endpointResultRefs'][0]['assessmentId'] = 'other-therapy'
        self.assertTrue(any('does not resolve' in error for error in allele_case_errors(case, variants, endpoints)))

    def test_exact_identity_must_cover_every_genotype_component(self):
        case, variants, endpoints = self.fixture()
        case['genotype'].update(kind='compound_heterozygous', phase='in_trans', alleles=[
            {'variantId': '1', 'copyCount': 1}, {'variantId': '2', 'copyCount': 1}])
        case['variantIds'].append('2')
        self.assertTrue(any('every genotype component' in error for error in allele_case_errors(case, variants, endpoints)))


if __name__ == '__main__':
    unittest.main()
