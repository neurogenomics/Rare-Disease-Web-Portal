#!/usr/bin/env python3
"""Unit tests for Pillar 5b ClinicalTrials.gov v2 primary-endpoint extraction & HPO mapping."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import fetch_ctgov_primary_endpoints as mod  # noqa: E402

HPO_TERMS_PATH = ROOT / "frontend/src/data/evidence/hpoTerms.json"


class TestPValueParsing(unittest.TestCase):
    def test_standard_and_comparator_pvalues(self) -> None:
        cases = [
            ("<0.0001", 0.0001, "<", "lt_0_05"),
            ("<.0001", 0.0001, "<", "lt_0_05"),
            ("< 0.05", 0.05, "<", "lt_0_05"),
            ("p = 0.04", 0.04, "=", "lt_0_05"),
            ("=0.0004", 0.0004, "=", "lt_0_05"),
            ("<=0.001", 0.001, "<=", "lt_0_05"),
            ("0.12", 0.12, "=", "gte_0_05"),
            ("0.05", 0.05, "=", "gte_0_05"),
            (">0.05", 0.05, ">", "gte_0_05"),
            (">= 0.05", 0.05, ">=", "gte_0_05"),
            ("<=0.05", 0.05, "<=", "ambiguous_bound"),
            ("<0.10", 0.10, "<", "ambiguous_bound"),
            (">0.01", 0.01, ">", "ambiguous_bound"),
            ("2.5 x 10^-4", 2.5e-4, "=", "lt_0_05"),
            ("1.2e-5", 1.2e-5, "=", "lt_0_05"),
        ]
        for raw, exp_num, exp_comp, exp_sig in cases:
            with self.subTest(raw=raw):
                parsed = mod.parse_p_value(raw)
                self.assertIsNotNone(parsed["pNumeric"])
                self.assertAlmostEqual(parsed["pNumeric"], exp_num, places=9)
                self.assertEqual(parsed["pComparator"], exp_comp)
                self.assertEqual(parsed["significance"], exp_sig)

    def test_ns_and_non_numeric_pvalues(self) -> None:
        for raw in ("NS", "N.S.", "not significant", "non-numeric", "N/A", "--", "", None, "1.5", "-0.01", True):
            with self.subTest(raw=raw):
                parsed = mod.parse_p_value(raw)
                self.assertIsNone(parsed["pNumeric"])
                self.assertIsNone(parsed["pComparator"])
                self.assertEqual(parsed["significance"], "unparseable")


class TestOutcomeClassification(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.clinical_hpo = mod.load_clinical_hpo_terms(HPO_TERMS_PATH)
        cls.exact_lookup = mod.build_exact_hpo_lookup(cls.clinical_hpo)

    def _adjudicate(self, title: str, analyses: list[dict], *, single_arm: bool = False) -> tuple[str, str]:
        hpo_map = mod.map_primary_outcome_to_hpo(title, None, self.clinical_hpo, self.exact_lookup)
        outcome, reason, _ = mod.adjudicate_primary_outcome(
            {"title": title, "analyses": analyses},
            hpo_map,
            is_single_arm_study=single_arm,
        )
        return outcome, reason

    def test_superiority_positive_and_null(self) -> None:
        out_pos, reason_pos = self._adjudicate(
            "Percent of Predicted Forced Vital Capacity (FVC)",
            [{"groupIds": ["OG0", "OG1"], "nonInferiorityType": "SUPERIORITY", "pValue": "0.0055"}],
        )
        self.assertEqual(out_pos, "Primary_Positive")
        self.assertEqual(reason_pos, "superiority_p_lt_0_05")

        out_null, reason_null = self._adjudicate(
            "Change in Platelet Count From Baseline",
            [{"groupIds": ["OG0", "OG1"], "nonInferiorityType": "SUPERIORITY_OR_OTHER", "pValue": "0.12"}],
        )
        self.assertEqual(out_null, "Primary_Null")
        self.assertEqual(reason_null, "superiority_p_gte_0_05")

        out_gt, _ = self._adjudicate(
            "Change in Intraocular Pressure (IOP)",
            [{"groupIds": ["OG0", "OG1"], "nonInferiorityType": "SUPERIORITY", "pValue": ">0.05"}],
        )
        self.assertEqual(out_gt, "Primary_Null")

    def test_non_inferiority_failed_vs_unadjudicated(self) -> None:
        out_fail, reason_fail = self._adjudicate(
            "Change in Hemoglobin A1c (HbA1c)",
            [{
                "groupIds": ["OG0", "OG1"],
                "nonInferiorityType": "NON_INFERIORITY",
                "testedNonInferiority": True,
                "pValue": "0.42",
                "nonInferiorityComment": "Non-inferiority was not met because the upper bound exceeded the margin.",
            }],
        )
        self.assertEqual(out_fail, "Primary_Null")
        self.assertEqual(reason_fail, "failed_non_inferiority")

        out_ni, reason_ni = self._adjudicate(
            "Change in Hemoglobin A1c (HbA1c)",
            [{
                "groupIds": ["OG0", "OG1"],
                "nonInferiorityType": "NON_INFERIORITY",
                "testedNonInferiority": True,
                "pValue": "<0.001",
                "nonInferiorityComment": "Non-inferiority margin of 0.4% was met.",
            }],
        )
        self.assertEqual(out_ni, "Unadjudicated_No_PValue")
        self.assertEqual(reason_ni, "non_inferiority_or_equivalence_design")

    def test_safety_pk_and_single_arm_excluded(self) -> None:
        out_ae, reason_ae = self._adjudicate(
            "Number of Participants With Treatment-Emergent Adverse Events (TEAEs)",
            [{"groupIds": ["OG0", "OG1"], "nonInferiorityType": "SUPERIORITY", "pValue": "0.001"}],
        )
        self.assertEqual(out_ae, "Unadjudicated_No_PValue")
        self.assertEqual(reason_ae, "safety_primary_excluded")

        out_pk, reason_pk = self._adjudicate(
            "Maximum Observed Plasma Concentration (Cmax) and AUC0-inf",
            [{"groupIds": ["OG0", "OG1"], "nonInferiorityType": "SUPERIORITY", "pValue": "0.002"}],
        )
        self.assertEqual(out_pk, "Unadjudicated_No_PValue")
        self.assertEqual(reason_pk, "pk_pd_primary_excluded")

        out_sa, reason_sa = self._adjudicate(
            "Change in Left Ventricular Ejection Fraction (LVEF)",
            [{"groupIds": ["OG0"], "nonInferiorityType": "SUPERIORITY", "pValue": "0.001"}],
            single_arm=True,
        )
        self.assertEqual(out_sa, "Unadjudicated_No_PValue")
        self.assertEqual(reason_sa, "single_arm_study")

    def test_contradictory_coprimaries_never_collapsed(self) -> None:
        trial_out, trial_reason, breakdown = mod.summarize_trial_primary_outcome([
            {"primaryEndpointOutcome": "Primary_Positive", "adjudicationReason": "superiority_p_lt_0_05"},
            {"primaryEndpointOutcome": "Primary_Null", "adjudicationReason": "superiority_p_gte_0_05"},
        ])
        self.assertEqual(trial_out, "Unadjudicated_No_PValue")
        self.assertEqual(trial_reason, "contradictory_coprimaries")
        self.assertEqual(breakdown["positive"], 1)
        self.assertEqual(breakdown["null"], 1)

        # Contradictory analyses within a single primary outcome
        out_mix, reason_mix = self._adjudicate(
            "Change in Forced Vital Capacity (FVC)",
            [
                {"groupIds": ["OG0", "OG1"], "nonInferiorityType": "SUPERIORITY", "pValue": "0.003"},
                {"groupIds": ["OG0", "OG2"], "nonInferiorityType": "SUPERIORITY", "pValue": "0.31"},
            ],
        )
        self.assertEqual(out_mix, "Unadjudicated_No_PValue")
        self.assertEqual(reason_mix, "contradictory_analyses_within_primary")


class TestStrictSingleHpoMappingAndRejectionLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.clinical_hpo = mod.load_clinical_hpo_terms(HPO_TERMS_PATH)
        cls.exact_lookup = mod.build_exact_hpo_lookup(cls.clinical_hpo)

    def test_all_pattern_hpo_ids_exist_in_clinical_hpo(self) -> None:
        for rule_name, hpo_id, _ in mod.SINGLE_HPO_PATTERNS:
            with self.subTest(rule=rule_name, hpo_id=hpo_id):
                self.assertIn(hpo_id, self.clinical_hpo)

    def test_explicit_composite_scale_rejections(self) -> None:
        composite_titles = [
            "Change From Baseline in ALSFRS-R Total Score at Week 48",
            "Mean Distance Walked in Six-Minute Walk Test (6MWT)",
            "Change From Baseline in CHOP-INTEND Score",
            "Time to First Occurrence of Major Adverse Cardiovascular Event (MACE)",
            "Proportion of Participants Achieving ACR20 Response at Week 12",
            "Percentage of Participants Achieving PASI 75 Response",
            "Change From Baseline in MADRS Total Score",
            "Change From Baseline in HAM-D 17 Total Score",
            "Change From Baseline in MDS-UPDRS Part II and III Combined Score",
            "Change From Baseline in ADAS-Cog 11 Score at Week 24",
            "Change From Baseline in North Star Ambulatory Assessment (NSAA)",
            "Change From Baseline in EDSS Score",
            "Change From Baseline in KCCQ Clinical Summary Score",
            "Change in PANSS Total Score",
            "Change in CDR-SB Score",
        ]
        for title in composite_titles:
            with self.subTest(title=title):
                res = mod.map_primary_outcome_to_hpo(title, None, self.clinical_hpo, self.exact_lookup)
                self.assertEqual(res["mappingStatus"], "composite_scale")
                self.assertIsNone(res["hpoId"])

    def test_survival_pk_and_safety_rejections(self) -> None:
        cases = [
            ("Overall Survival (OS) at 24 Months", "survival"),
            ("Progression-Free Survival (PFS) per Independent Review", "survival"),
            ("Event-Free Survival (EFS)", "survival"),
            ("All-Cause Mortality Through Month 12", "survival"),
            ("Area Under the Plasma Concentration-Time Curve (AUC0-inf) and Cmax", "pk_pd_biomarker"),
            ("Trough Concentration and Anti-Drug Antibody (ADA) Incidence", "pk_pd_biomarker"),
            ("Target Engagement via Receptor Occupancy", "pk_pd_biomarker"),
            ("Number of Participants With Treatment-Emergent Adverse Events (TEAEs)", "safety_ae"),
            ("Incidence of Dose-Limiting Toxicities (DLT) and Maximum Tolerated Dose (MTD)", "safety_ae"),
            ("Number of Participants With Serious Adverse Events Including Seizure", "safety_ae"),
        ]
        for title, expected_status in cases:
            with self.subTest(title=title):
                res = mod.map_primary_outcome_to_hpo(title, None, self.clinical_hpo, self.exact_lookup)
                self.assertEqual(res["mappingStatus"], expected_status)
                self.assertIsNone(res["hpoId"])

    def test_valid_single_hpo_mappings_and_guards(self) -> None:
        valid_cases = [
            ("Percent of Predicted Forced Vital Capacity (FVC)", "percent predicted FVC", "HP:0032341", "title"),
            ("Change From Baseline in Left Ventricular Ejection Fraction (LVEF)", "%", "HP:0012664", "title"),
            ("Change From Baseline in Platelet Count", "10^9/L", "HP:0001873", "title"),
            ("Change From Baseline in Total Bilirubin", "mg/dL", "HP:0002904", "title"),
            ("Change From Baseline in Estimated Glomerular Filtration Rate (eGFR)", "mL/min/1.73m2", "HP:0012213", "title"),
            ("Percent Change in Convulsive Seizure Frequency per 28 Days", "%", "HP:0001250", "title"),
            ("Mean Change From Baseline in Intraocular Pressure (IOP)", "mmHg", "HP:0012632", "title"),
            ("Mean Change in Best-Corrected Visual Acuity (BCVA)", "ETDRS letters", "HP:0007663", "title"),
            ("Change From Baseline in Hemoglobin A1c (HbA1c)", "%", "HP:0040217", "title"),
            ("Change From Baseline at Week 52", "percent predicted FVC", "HP:0032341", "unitOfMeasure"),
        ]
        for title, unit, exp_hpo, exp_from in valid_cases:
            with self.subTest(title=title):
                res = mod.map_primary_outcome_to_hpo(title, unit, self.clinical_hpo, self.exact_lookup)
                self.assertEqual(res["mappingStatus"], "mapped_single_hpo")
                self.assertEqual(res["hpoId"], exp_hpo)
                self.assertEqual(res["hpoLabel"], self.clinical_hpo[exp_hpo]["label"])
                self.assertEqual(res["mappedFrom"], exp_from)

        # Guard: indication in population clause must NOT trigger false HPO mapping
        pop_res = mod.map_primary_outcome_to_hpo(
            "Proportion of Responders in Patients With Refractory Seizures",
            None,
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(pop_res["mappingStatus"], "unmapped_other")
        self.assertIsNone(pop_res["hpoId"])

        # Guard: multiple distinct physiological HPOs in one endpoint must be rejected
        multi_res = mod.map_primary_outcome_to_hpo(
            "Change From Baseline in Systolic Blood Pressure and Serum Creatinine",
            None,
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(multi_res["mappingStatus"], "unmapped_other")
        self.assertEqual(multi_res["matchRule"], "rejected:unmapped_other:multi_hpo_ambiguous")

        # Guard: no substring false positives ('dose' != 'os', 'painting' != 'pain')
        sub_res = mod.map_primary_outcome_to_hpo(
            "Proportion Completing Dose Optimization Schedule",
            None,
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(sub_res["mappingStatus"], "unmapped_other")

        # Audit regressions: EGFR oncology receptor != renal eGFR; PVR postvoid != PAH;
        # multi-analyte chemistry panel rejected; ScvO2 unitOfMeasure != anemia;
        # composite VTE + death rejected; AE discontinuation rejected as safety_ae.
        egfr_onc = mod.map_primary_outcome_to_hpo(
            "Number of Participants With Change in Expression Level of EGFR",
            None,
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(egfr_onc["mappingStatus"], "pk_pd_biomarker")

        pvr_uro = mod.map_primary_outcome_to_hpo(
            "Change From Baseline in Post-Void Residual (PVR) Volume at Week 12",
            "mL",
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(pvr_uro["mappingStatus"], "unmapped_other")

        panel_res = mod.map_primary_outcome_to_hpo(
            "Change From Baseline in Total Bilirubin, Creatinine, BUN, Phosphorus, Calcium, and Glucose",
            None,
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(panel_res["mappingStatus"], "unmapped_other")
        self.assertEqual(panel_res["matchRule"], "rejected:unmapped_other:multi_analyte_panel")

        scvo2_res = mod.map_primary_outcome_to_hpo(
            "Early Postresuscitation Central Venous Oxygen Saturation",
            "Percent Hemoglobin Concentration",
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(scvo2_res["mappingStatus"], "unmapped_other")

        vte_death = mod.map_primary_outcome_to_hpo(
            "Incidence of Composite of Adjudicated Total Venous Thromboembolism (VTE) and VTE-related Death",
            None,
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(vte_death["mappingStatus"], "survival")

        ae_disc = mod.map_primary_outcome_to_hpo(
            "Number of Participants Who Discontinued Study Treatment Due to an AE",
            None,
            self.clinical_hpo,
            self.exact_lookup,
        )
        self.assertEqual(ae_disc["mappingStatus"], "safety_ae")


class TestSchemaAndDeduplication(unittest.TestCase):
    def test_end_to_end_parse_schema_and_nct_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            candidates_path = tmp / "candidates.json"
            chunks_dir = tmp / "chunks"
            chunks_dir.mkdir()
            out_path = tmp / "ctgov_primary_endpoints.json"

            candidates_payload = {
                "schemaVersion": "ctgov-candidates/1.0.0",
                "generatedAt": "2026-12-29T00:00:00+00:00",
                "summary": {
                    "tierBDirectEcpRows": 2,
                    "tierBDirectUniqueNcts": 2,
                    "curatedSnapshotNcts": 1,
                    "curatedSnapshotHasResults": 1,
                    "overlapNcts": 1,
                    "totalUniqueCandidateNcts": 2,
                },
                "nctIds": ["NCT00000001", "NCT00000002"],
                "candidates": {
                    "NCT00000001": {
                        "nctId": "NCT00000001",
                        "isCuratedSnapshot": True,
                        "curatedSnapshotHasResults": True,
                        "inTierBDirect": True,
                        "otTrialMeta": {
                            "clinicalStage": "PHASE_3",
                            "trialPhase": "PHASE3",
                            "trialWhyStopped": None,
                            "trialOverallStatus": "COMPLETED",
                            "trialStudyType": "INTERVENTIONAL",
                            "year": 2018,
                        },
                        "otLinks": [{
                            "drugId": "CHEMBL1",
                            "canonicalDrugId": "CHEMBL1",
                            "diseaseId": "MONDO_0000001",
                            "targetId": "ENSG00000000001",
                            "targetSymbol": "GENE1",
                            "clinicalStage": "PHASE_3",
                            "otYear": 2018,
                        }],
                    },
                    "NCT00000002": {
                        "nctId": "NCT00000002",
                        "isCuratedSnapshot": False,
                        "curatedSnapshotHasResults": False,
                        "inTierBDirect": True,
                        "otTrialMeta": None,
                        "otLinks": [],
                    },
                },
            }
            candidates_path.write_text(json.dumps(candidates_payload), encoding="utf-8")

            study1 = {
                "hasResults": True,
                "protocolSection": {
                    "identificationModule": {"nctId": "NCT00000001", "briefTitle": "Study One"},
                    "statusModule": {
                        "overallStatus": "COMPLETED",
                        "startDateStruct": {"date": "2018-05-01"},
                    },
                    "designModule": {
                        "studyType": "INTERVENTIONAL",
                        "phases": ["PHASE3"],
                        "designInfo": {"interventionModel": "PARALLEL"},
                    },
                },
                "resultsSection": {
                    "outcomeMeasuresModule": {
                        "outcomeMeasures": [
                            {
                                "type": "PRIMARY",
                                "title": "Percent of Predicted Forced Vital Capacity (FVC)",
                                "timeFrame": "Week 52",
                                "unitOfMeasure": "% predicted FVC",
                                "analyses": [{
                                    "groupIds": ["OG0", "OG1"],
                                    "nonInferiorityType": "SUPERIORITY",
                                    "pValue": "0.004",
                                    "statisticalMethod": "ANCOVA",
                                    "paramType": "Mean Difference",
                                    "paramValue": "3.2",
                                    "ciLowerLimit": "1.1",
                                    "ciUpperLimit": "5.3",
                                }],
                            },
                            {
                                "type": "SECONDARY",
                                "title": "Ignored Secondary Endpoint",
                                "analyses": [],
                            },
                        ]
                    }
                },
            }
            study2 = {
                "hasResults": True,
                "protocolSection": {
                    "identificationModule": {"nctId": "NCT00000002", "briefTitle": "Study Two"},
                    "statusModule": {
                        "overallStatus": "TERMINATED",
                        "whyStopped": "Lack of efficacy",
                        "startDateStruct": {"date": "2021-01"},
                    },
                    "designModule": {
                        "studyType": "INTERVENTIONAL",
                        "phases": ["PHASE2"],
                        "designInfo": {"interventionModel": "PARALLEL"},
                    },
                },
                "resultsSection": {
                    "outcomeMeasuresModule": {
                        "outcomeMeasures": [
                            {
                                "type": "PRIMARY",
                                "title": "Change From Baseline in ALSFRS-R Total Score",
                                "timeFrame": "Week 24",
                                "unitOfMeasure": "points",
                                "analyses": [{
                                    "groupIds": ["OG0", "OG1"],
                                    "nonInferiorityType": "SUPERIORITY",
                                    "pValue": "0.45",
                                }],
                            }
                        ]
                    }
                },
            }

            # Intentionally duplicate study1 across two chunks to verify NCT deduplication
            with gzip.open(chunks_dir / "chunk_0000.json.gz", "wt", encoding="utf-8") as fh:
                json.dump({"chunkIndex": 0, "nctIds": ["NCT00000001"], "studies": [study1]}, fh)
            with gzip.open(chunks_dir / "chunk_0001.json.gz", "wt", encoding="utf-8") as fh:
                json.dump({"chunkIndex": 1, "nctIds": ["NCT00000001", "NCT00000002"], "studies": [study1, study2]}, fh)

            mod.parse_all_fetched_studies(
                candidates_path=candidates_path,
                chunks_dir=chunks_dir,
                hpo_terms_path=HPO_TERMS_PATH,
                out_path=out_path,
            )
            doc = json.loads(out_path.read_text(encoding="utf-8"))

            for req_key in (
                "schemaVersion",
                "generatedAt",
                "sourceApi",
                "querySummary",
                "funnel",
                "rejectionLedger",
                "sha256",
                "trials",
            ):
                self.assertIn(req_key, doc)

            self.assertEqual(len(doc["sha256"]), 64)
            nct_ids = [t["nctId"] for t in doc["trials"]]
            self.assertEqual(nct_ids, ["NCT00000001", "NCT00000002"])
            self.assertEqual(len(nct_ids), len(set(nct_ids)))

            self.assertEqual(doc["trials"][0]["decade"], "2010s")
            self.assertEqual(doc["trials"][1]["decade"], "2020s")
            self.assertEqual(doc["trials"][0]["trialPrimaryEndpointOutcome"], "Primary_Positive")
            self.assertEqual(doc["trials"][1]["trialPrimaryEndpointOutcome"], "Primary_Null")
            self.assertEqual(doc["funnel"]["totalPrimaryOutcomes"], 2)
            self.assertEqual(doc["funnel"]["mappedSingleHpoPrimaryOutcomes"], 1)
            self.assertEqual(doc["rejectionLedger"]["composite_scale"], 1)
            self.assertEqual(doc["rejectionLedger"]["totalRejected"], 1)
            self.assertEqual(doc["rejectionLedger"]["mapped_single_hpo"], 1)


if __name__ == "__main__":
    unittest.main()
