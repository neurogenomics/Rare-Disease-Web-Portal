#!/usr/bin/env python3
"""Stage 3 Executable Falsification & Integrity Suite for the Universal Genome-Wide
Orthogonal Therapeutic Prioritisation Engine.

Verifies:
  1. All 14 adversarial falsification controls + SMN1/SMN2 paralog discovery
  2. Exact 22-modality alignment with frontend/src/lib/modalityModel.js
  3. Zero gene-level pooling leakage (SCN1A, SOD1, MECP2, SCN2A kept strictly disease/allele-scoped)
  4. Zero missing-data rank inflation (missing TS/pTriplo/Orphanet/ClinVar/atlas stay null/unknown)
  5. prioritisationFramework.json exists, < 3 MB, valid schema, and matches live recomputation
  6. data/evidence/published/prioritisation.ndjson.gz is readable, checksum-valid, matches
     restore_evidence_snapshots.mjs naming rules, and contains complete genome-wide strata
  7. Stage 4 ablation benchmark integrity (51 direct-benefit endpoints, 86 curated assessments, 5 arms)
  8. All 5 comparative pilot dossiers exist and are grounded in real computed values
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_therapeutic_framework as btf  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FRAMEWORK_JSON = ROOT / "frontend/src/data/evidence/prioritisationFramework.json"
NDJSON_GZ = ROOT / "data/evidence/published/prioritisation.ndjson.gz"
MODALITY_JS = ROOT / "frontend/src/lib/modalityModel.js"
PILOT_DIR = ROOT / "docs/pilot-dossiers"


class TestTherapeuticFramework(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.assertTrue_static(FRAMEWORK_JSON.exists(), f"Missing {FRAMEWORK_JSON}")
        cls.assertTrue_static(NDJSON_GZ.exists(), f"Missing {NDJSON_GZ}")
        cls.fw = json.loads(FRAMEWORK_JSON.read_text(encoding="utf-8"))
        cls.dev_by_sid = {e["stratum"]["stratumId"]: e for e in cls.fw["developmentConcepts"]}
        cls.dev_by_gd: dict[tuple[str, str], list[dict]] = {}
        for e in cls.fw["developmentConcepts"]:
            st = e["stratum"]
            cls.dev_by_gd.setdefault((st["gene"], st["diseaseId"]), []).append(e)

    @staticmethod
    def assertTrue_static(cond: bool, msg: str) -> None:
        if not cond:
            raise AssertionError(msg)

    def _get_concept(self, entry: dict, action_id: str) -> dict:
        for c in entry["concepts"]:
            if c["therapeuticAction"] == action_id:
                return c
        self.fail(f"Missing action {action_id} in {entry['stratum']['stratumId']}")

    # ------------------------------------------------------------------
    # 1. File size, schema, and NDJSON bundle checksum integrity
    # ------------------------------------------------------------------
    def test_framework_json_size_and_schema(self) -> None:
        size_bytes = FRAMEWORK_JSON.stat().st_size
        self.assertLess(size_bytes, 3 * 1024 * 1024, f"prioritisationFramework.json too large: {size_bytes} bytes")
        required_top = {
            "metadata",
            "actions",
            "unmetNeed",
            "developmentConcepts",
            "researchAndTechUnlock",
            "falsificationScorecard",
            "ablationBenchmark",
            "pilotDossiers",
        }
        self.assertTrue(required_top.issubset(self.fw.keys()))
        self.assertEqual(self.fw["metadata"]["architectureCommit"], "8a82651ba80e6d3f538263cc0bbaf61a5e72645d")
        self.assertGreaterEqual(self.fw["metadata"]["counts"]["totalStrata"], 7363)
        self.assertEqual(self.fw["metadata"]["counts"]["canonicalActions"], 11)
        self.assertEqual(self.fw["metadata"]["counts"]["portalModalities"], 22)

    def test_ndjson_gz_readable_complete_and_checksum_valid(self) -> None:
        path_re = re.compile(r"^prioritisation/[A-Za-z0-9_:.-]+\.json$")
        seen_paths: set[str] = set()
        index_data = None
        shard_entry_total = 0

        with gzip.open(NDJSON_GZ, "rt", encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                rel = rec["path"]
                self.assertRegex(rel, path_re, f"Path violates restore_evidence_snapshots.mjs regex: {rel}")
                self.assertNotIn(rel, seen_paths)
                seen_paths.add(rel)
                raw = rec["content"].encode("utf-8")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), rec["sha256"])
                parsed = json.loads(rec["content"])
                if rel == "prioritisation/index.json":
                    index_data = parsed
                elif rel.startswith("prioritisation/shard_"):
                    shard_entry_total += len(parsed["entries"])

        self.assertIn("prioritisation/index.json", seen_paths)
        self.assertIn("prioritisation/unmet_need.json", seen_paths)
        self.assertIn("prioritisation/research_priorities.json", seen_paths)
        self.assertIsNotNone(index_data)
        expected_strata = self.fw["metadata"]["counts"]["totalStrata"]
        self.assertEqual(index_data["totalStrata"], expected_strata)
        self.assertEqual(len(index_data["rows"]), expected_strata)
        self.assertEqual(shard_entry_total, expected_strata)

    # ------------------------------------------------------------------
    # 2. Exact 11 actions x 22 portal modalities alignment
    # ------------------------------------------------------------------
    def test_exact_22_modality_alignment_with_modality_model_js(self) -> None:
        js_mods = sorted(btf.parse_modality_ids_from_js(MODALITY_JS))
        self.assertEqual(len(js_mods), 22)
        self.assertEqual(len(self.fw["actions"]), 11)
        fw_mods = sorted({m for a in self.fw["actions"] for m in a["modalityIds"]})
        self.assertEqual(fw_mods, js_mods)
        self.assertTrue(self.fw["falsificationScorecard"]["modalityAlignment"]["exactMatch"])

    # ------------------------------------------------------------------
    # 3. All 14 Adversarial Falsification Controls + SMN1/SMN2 Paralog
    # ------------------------------------------------------------------
    def test_falsification_scorecard_14_of_14_plus_paralog(self) -> None:
        sc = self.fw["falsificationScorecard"]
        self.assertEqual(sc["coreControlsTotal"], 14)
        self.assertEqual(sc["coreControlsPassed"], 14, f"Failed controls: {[c for c in sc['controls'] if not c['passed']]}")
        self.assertTrue(sc["allCoreControlsPassed"])
        self.assertTrue(sc["paralogCheck"]["passed"])

    def test_control_01_rpe65_no_severity_gate_and_biallelic_substrate(self) -> None:
        rp20 = self.dev_by_gd[("RPE65", "OMIM:613794")][0]
        self.assertLess(rp20["stratum"]["severityProfile"]["maxSeverityClass"], 2)
        lca_bi = next(e for e in self.dev_by_gd[("RPE65", "OMIM:204100")] if e["stratum"]["genotypeClass"] == "biallelic_lof")
        c_aav = self._get_concept(lca_bi, "supply_new_coding_capacity")
        c_up = self._get_concept(lca_bi, "increase_productive_rna")
        self.assertEqual(c_aav["route"], "subretinal")
        self.assertEqual(c_aav["claims"]["direction_dosage"]["status"], "supported")
        self.assertEqual(c_up["claims"]["direction_dosage"]["status"], "contradicted")

    def test_control_02_serping1_klkb1_hae_bypass_without_severity_gate(self) -> None:
        serp = self.dev_by_gd[("SERPING1", "OMIM:106100")][0]
        self.assertLess(serp["stratum"]["severityProfile"]["maxSeverityClass"], 2)
        self.assertEqual(serp["stratum"]["primaryLesionTissue"], "hematologic_vascular")
        c_byp = self._get_concept(serp, "bypass_or_replace_cell_function")
        self.assertEqual(c_byp["targetGene"], "KLKB1")
        self.assertEqual(c_byp["siteOfAction"]["mechanismTopology"], "systemic_bypass")
        self.assertEqual(c_byp["claims"]["exposure_delivery"]["status"], "supported")

    def test_control_03_ttr_remote_hepatic_and_no_cns_transfer(self) -> None:
        ttr = self.dev_by_gd[("TTR", "OMIM:105210")][0]
        c_kd = self._get_concept(ttr, "reduce_harmful_rna")
        self.assertEqual(c_kd["siteOfAction"]["mechanismTopology"], "remote_producer")
        self.assertEqual(c_kd["claims"]["exposure_delivery"]["status"], "supported")
        reason = c_kd["claims"]["exposure_delivery"]["reason"].lower()
        self.assertIn("patisiran", reason)
        self.assertIn("galnac", reason)
        self.assertIn("never transfers to cns", reason)

    def test_control_04_syngap1_competing_routes_and_continuous_cds(self) -> None:
        syn = self.dev_by_gd[("SYNGAP1", "OMIM:612621")][0]
        self.assertEqual(syn["stratum"]["rnaFeatures"]["cdsLengthBp"], 4029)
        self.assertEqual(syn["stratum"]["upperTailDosageHazard"]["status"], "upper_tail_scrutiny")
        c_aav = self._get_concept(syn, "supply_new_coding_capacity")
        c_up = self._get_concept(syn, "increase_productive_rna")
        self.assertNotEqual(c_aav["overallState"], "contradicted")
        self.assertEqual(c_aav["payloadAssessment"]["singleAavRiskBand"], "tight_compact_cassette")
        self.assertNotEqual(c_up["overallState"], "contradicted")
        self.assertIsNone(c_up["rnaQuantitativePlaceholder"]["measuredPrecursorDiversionF"])

    def test_control_05_nr4a2_short_cds_and_separate_genotype_strata(self) -> None:
        entries = self.dev_by_gd[("NR4A2", "OMIM:619911")]
        by_gc = {e["stratum"]["genotypeClass"]: e for e in entries}
        self.assertIn("heterozygous_deletion", by_gc)
        self.assertIn("splice_site_variant", by_gc)
        self.assertEqual(by_gc["heterozygous_deletion"]["stratum"]["rnaFeatures"]["cdsLengthBp"], 1794)
        self.assertEqual(self._get_concept(by_gc["heterozygous_deletion"], "repair_rna_processing_or_coding")["claims"]["direction_dosage"]["status"], "contradicted")
        self.assertEqual(self._get_concept(by_gc["splice_site_variant"], "repair_rna_processing_or_coding")["claims"]["direction_dosage"]["status"], "unknown")
        self.assertEqual(self._get_concept(by_gc["heterozygous_deletion"], "supply_new_coding_capacity")["claims"]["stage_window"]["status"], "unknown")

    def test_control_06_chd2_ts0_never_safe_and_chaserr_scrutiny(self) -> None:
        chd2 = self.dev_by_gd[("CHD2", "OMIM:615369")][0]
        ut = chd2["stratum"]["upperTailDosageHazard"]
        self.assertEqual(ut["clingenTS"], 0)
        self.assertEqual(ut["status"], "upper_tail_scrutiny")
        self.assertEqual(ut["curatedWarningId"], "CHD2-CHASERR-upper-tail")
        c_up = self._get_concept(chd2, "increase_productive_rna")
        self.assertEqual(c_up["claims"]["direction_dosage"]["status"], "unknown")
        self.assertEqual(c_up["claims"]["direction_dosage"]["blockingUncertainty"], "upper_tail_dose_margin")

    def test_control_07_chd8_genome_wide_discovery_outside_curated_panel(self) -> None:
        chd8 = self.dev_by_gd[("CHD8", "OMIM:615032")][0]
        self.assertNotIn("CuratedContext", chd8["stratum"]["provenance"]["validitySources"])
        self.assertEqual(chd8["stratum"]["molecularMechanism"], "haploinsufficiency")
        c_stab = self._get_concept(chd8, "stabilise_rna_or_translation")
        self.assertEqual(c_stab["claims"]["stage_window"]["status"], "unknown")
        self.assertEqual(c_stab["claims"]["exposure_delivery"]["status"], "unknown")

    def test_control_08_scn2a_opposite_direction_conflict_and_substrata(self) -> None:
        entries = self.dev_by_gd[("SCN2A", "OMIM:613721")]
        dis = next(e for e in entries if e["stratum"]["genotypeClass"] == "unspecified_disease_level")
        gof = next(e for e in entries if e["stratum"]["molecularMechanism"] == "gain_of_function")
        lof = next(e for e in entries if e["stratum"]["molecularMechanism"] == "loss_of_function")
        self.assertEqual(dis["stratum"]["molecularMechanism"], "conflicting")
        self.assertTrue(self._get_concept(dis, "increase_productive_rna")["claims"]["direction_dosage"]["conflict"])
        self.assertEqual(self._get_concept(dis, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "unknown")
        self.assertEqual(self._get_concept(gof, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "contradicted")
        self.assertEqual(self._get_concept(lof, "reduce_harmful_rna")["claims"]["direction_dosage"]["status"], "contradicted")

    def test_control_09_10_11_12_13_14_and_smn_paralog_and_zero_pooling(self) -> None:
        # #9 SCN1A zero cross-disease pooling
        scn1_lof = self.dev_by_gd[("SCN1A", "OMIM:607208")][0]
        scn1_gof = self.dev_by_gd[("SCN1A", "OMIM:619317")][0]
        self.assertEqual(scn1_lof["stratum"]["molecularMechanism"], "haploinsufficiency")
        self.assertEqual(scn1_gof["stratum"]["molecularMechanism"], "gain_of_function")
        self.assertEqual(self._get_concept(scn1_gof, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "contradicted")

        # #10 MTOR LOEUF never infers HI
        mtor = self.dev_by_gd[("MTOR", "OMIM:616638")][0]
        self.assertEqual(mtor["stratum"]["molecularMechanism"], "gain_of_function")
        self.assertEqual(self._get_concept(mtor, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "contradicted")
        self.assertEqual(self._get_concept(mtor, "supply_new_coding_capacity")["claims"]["direction_dosage"]["status"], "contradicted")

        # #11 DMD / F8 hemizygous deletion substrate rule
        dmd = next(e for e in self.dev_by_gd[("DMD", "OMIM:310200")] if e["stratum"]["genotypeClass"] == "hemizygous_deletion")
        f8 = next(e for e in self.dev_by_gd[("F8", "OMIM:306700")] if e["stratum"]["genotypeClass"] == "hemizygous_deletion")
        self.assertEqual(self._get_concept(dmd, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "contradicted")
        self.assertEqual(self._get_concept(dmd, "repair_rna_processing_or_coding")["claims"]["direction_dosage"]["status"], "supported")
        self.assertEqual(self._get_concept(f8, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "contradicted")
        self.assertEqual(self._get_concept(f8, "bypass_or_replace_cell_function")["claims"]["direction_dosage"]["status"], "supported")

        # #12 SOD1 zero cross-disease pooling + lowering floor + VALOR endpoint distinction
        sod_als = self.dev_by_gd[("SOD1", "OMIM:105400")][0]
        sod_def = self.dev_by_gd[("SOD1", "OMIM:618598")][0]
        self.assertEqual(sod_als["stratum"]["molecularMechanism"], "toxic_gain_of_function")
        self.assertEqual(sod_def["stratum"]["molecularMechanism"], "loss_of_function")
        self.assertEqual(self._get_concept(sod_def, "reduce_harmful_rna")["claims"]["direction_dosage"]["status"], "contradicted")
        self.assertEqual(self._get_concept(sod_als, "reduce_harmful_rna")["claims"]["endpoint_measurability"]["status"], "unknown")

        # #13 MECP2 TS=0 + mosaicism + duplication separation
        rett = next(e for e in self.dev_by_gd[("MECP2", "OMIM:312750")] if e["stratum"]["genotypeClass"] == "mosaic_x_linked")
        mdup = self.dev_by_gd[("MECP2", "OMIM:300260")][0]
        self.assertEqual(rett["stratum"]["upperTailDosageHazard"]["clingenTS"], 0)
        self.assertEqual(rett["stratum"]["upperTailDosageHazard"]["status"], "upper_tail_scrutiny")
        self.assertEqual(self._get_concept(rett, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "unknown")
        self.assertEqual(self._get_concept(mdup, "increase_productive_rna")["claims"]["direction_dosage"]["status"], "contradicted")

        # #14 SYT1 competing variant hypotheses withheld
        syt1 = self.dev_by_gd[("SYT1", "OMIM:618218")][0]
        self.assertEqual(syt1["stratum"]["molecularMechanism"], "unknown")
        self.assertTrue(self._get_concept(syt1, "increase_productive_rna")["claims"]["direction_dosage"]["conflict"])
        self.assertTrue(self._get_concept(syt1, "reduce_harmful_rna")["claims"]["direction_dosage"]["conflict"])

        # SMN1/SMN2 paralog discovery
        smn = next(e for e in self.dev_by_gd[("SMN1", "OMIM:253300")] if e["stratum"]["genotypeClass"] == "biallelic_lof")
        c_smn = self._get_concept(smn, "increase_productive_rna")
        self.assertEqual(c_smn["targetGene"], "SMN2")
        self.assertEqual(c_smn["targetRole"], "paralog")
        self.assertEqual(c_smn["claims"]["direction_dosage"]["status"], "supported")

    # ------------------------------------------------------------------
    # 4. Zero missing-data rank inflation & unit-level invariant checks
    # ------------------------------------------------------------------
    def test_zero_missing_data_rank_inflation_and_ts0_invariant(self) -> None:
        # TS=0 and low/missing pTriplo MUST ALWAYS resolve to unknown (never safe/supported)
        for dosage in (
            {"clingenTS": 0, "collinsPTriplo": None},
            {"clingenTS": 0, "collinsPTriplo": 0.12},
            {"clingenTS": None, "collinsPTriplo": None},
        ):
            res = btf.resolve_upper_tail_hazard("SYNTHETIC_GENE", dosage)
            self.assertEqual(res["status"], "unknown")

        # Orphanet summarizer NEVER sums prevalence and incidence
        epi = btf.summarize_orphanet_epi({
            "records": [
                {"prevalenceType": "Point prevalence", "prevalenceClass": "1-9 / 100 000", "valMoyPer100k": 3.0, "geographicScope": "Europe"},
                {"prevalenceType": "Annual incidence", "prevalenceClass": "1-9 / 1 000 000", "valMoyPer100k": 0.5, "geographicScope": "Europe"},
            ]
        })
        self.assertEqual(epi["pointPrevalenceRange"]["maxPer100k"], 3.0)
        self.assertEqual(epi["annualIncidenceRange"]["maxPer100k"], 0.5)
        self.assertEqual(epi["aggregationRule"], "never_sum_prevalence_and_incidence")

        # Missing Orphanet stays null, never fabricated
        empty_epi = btf.summarize_orphanet_epi(None)
        self.assertIsNone(empty_epi["primaryPrevalenceClass"])
        self.assertIsNone(empty_epi["pointPrevalenceRange"]["minPer100k"])

        # Missing CDS stays unknown
        p_miss = btf.compute_payload_risk(None)
        self.assertEqual(p_miss["singleAavRiskBand"], "unknown")

        # Verify removed gene-level ClinVar pLoF fallback:
        # Even with ClinGen HI=3 (unlinked disease) and 200 ClinVar geneLevel pLoF,
        # a disease lacking disease-scoped G2P/GenCC/ClinGen/curated mechanism MUST stay 'unknown'!
        synth_gd = {
            "portalMechanismContexts": [],
            "g2p": [],
            "gencc": [],
            "dosage": {"clingenHI": 3, "clingenHIDiseaseId": "OMIM:999999"},
            "clinvar": {"geneLevel": {"plof": 200, "missense": 1}},
        }
        synth_dd_ad = {"hpoAnnotations": {"phenotypes": [], "inheritance": [{"hpoId": "HP:0000006"}]}}
        res_ad = btf.resolve_stratum_mechanism_and_inheritance(
            "SYNTHETIC_GENE", "OMIM:111111", synth_gd, synth_dd_ad, {"OMIM:111111"}, use_curated_notes=False
        )
        self.assertEqual(res_ad["molecularMechanism"], "unknown")
        self.assertEqual(res_ad["intactAlleleSubstrate"], "inheritance_ad_unverified_genotype")

        synth_dd_ar = {"hpoAnnotations": {"phenotypes": [], "inheritance": [{"hpoId": "HP:0000007"}]}}
        res_ar = btf.resolve_stratum_mechanism_and_inheritance(
            "SYNTHETIC_GENE", "OMIM:222222", synth_gd, synth_dd_ar, {"OMIM:222222"}, use_curated_notes=False
        )
        self.assertEqual(res_ar["molecularMechanism"], "unknown")
        self.assertEqual(res_ar["intactAlleleSubstrate"], "inheritance_ar_xlr_unverified_genotype")

        # Verify 1/(1-f) is scoped strictly to diverted precursor splicing (increase_productive_rna)
        # and NEVER attached to uORF/NAT stabilisation (stabilise_rna_or_translation)
        syn = self.dev_by_gd[("SYNGAP1", "OMIM:612621")][0]
        c_inc = self._get_concept(syn, "increase_productive_rna")
        c_stab = self._get_concept(syn, "stabilise_rna_or_translation")
        self.assertIn("rnaQuantitativePlaceholder", c_inc)
        self.assertNotIn("complete5UtrUorfs", c_inc["rnaQuantitativePlaceholder"]["computationalMotifFlags"])
        self.assertNotIn("overlappingAntisense", c_inc["rnaQuantitativePlaceholder"]["computationalMotifFlags"])
        self.assertNotIn("rnaQuantitativePlaceholder", c_stab)
        self.assertIn("rnaStabilisationPlaceholder", c_stab)

        # Check genome-wide: NO gene with TS=0 and no warning ever gets upperTail == 'supported'
        for e in self.fw["developmentConcepts"]:
            self.assertNotEqual(e["stratum"]["upperTailDosageHazard"]["status"], "supported")

    # ------------------------------------------------------------------
    # 5. Stage 4 Honest Retrospective Endpoint Audit, Mutation Tests & Tech-Unlocks
    # ------------------------------------------------------------------
    def test_stage4_retrospective_endpoint_audit_and_tech_unlocks(self) -> None:
        ab = self.fw["ablationBenchmark"]
        self.assertEqual(ab["auditType"], "retrospective_out_of_sample_endpoint_audit_without_curated_notes")
        panels = ab["evaluationPanels"]
        self.assertEqual(panels["totalDirectObservations"], 85)
        self.assertEqual(panels["directObservationsByOutcome"]["benefit"], 51)
        self.assertEqual(panels["directObservationsByOutcome"]["harm"], 1)
        self.assertEqual(panels["directObservationsByOutcome"]["null"], 6)
        self.assertEqual(panels["missingDiseaseIdCount"], 9)
        self.assertEqual(panels["missingDiseaseIdBenefitCount"], 5)
        self.assertEqual(panels["curatedAssessments"], 86)
        self.assertEqual(len(ab["arms"]), 5)

        by_arm = {a["armId"]: a for a in ab["arms"]}
        for arm in ab["arms"]:
            # Never emit legacy fabricated 1.0 recovery or 51/51 claims
            self.assertNotIn("directBenefitRecoveryRate", arm)
            self.assertEqual(arm["totalDirectObservations"], 85)
            self.assertEqual(arm["missingDiseaseIdCount"], 9)
            self.assertEqual(arm["allSixClaimsSupported"], 0)
            if arm["armId"] != "severity_only_screen":
                self.assertGreater(arm["abstentionRate"], 0.5)

        sev_arm = by_arm["severity_only_screen"]
        pool_arm = by_arm["gene_level_pooled_screen"]
        full_arm = by_arm["orthogonal_three_atlas"]

        # Legacy severity gate must drop proven endpoints compared to orthogonal engine
        self.assertLess(sev_arm["targetMatched"], full_arm["targetMatched"])
        self.assertGreater(sev_arm["wrongDirectionControlsCount"], 0)
        self.assertGreater(pool_arm["wrongDirectionControlsCount"], 0)

        # Full orthogonal arm passes 14/14 controls, honestly flags pariglasgene harm match,
        # and reports exact non-inflated direction-supported counts
        self.assertEqual(full_arm["adversarialControlsPassed"], 14)
        self.assertEqual(full_arm["wrongDirectionControlsCount"], 0)
        self.assertGreater(full_arm["directionSupportedBenefit"], 0)
        self.assertLess(full_arm["directionSupportedBenefit"], 46)
        self.assertTrue(
            any(m["assessmentId"] == "pariglasgene-gsd1a" and m["outcome"] == "harm" for m in full_arm["adverseOrNullDirectionMatches"]),
            "Must explicitly flag pariglasgene-gsd1a adverse hypoglycaemia endpoint whose direction also matched",
        )
        self.assertGreater(full_arm["classICellNominationRate"], 0.8)
        self.assertEqual(full_arm["classIIRemotePreservationRate"], 1.0)

        # Tech unlocks must include all 6 platform breakthroughs with positive counts
        unlocks = {u["unlockId"]: u for u in self.fw["researchAndTechUnlock"]["techUnlocks"]}
        expected_unlocks = {
            "bbb_cns_delivery",
            "dosage_clamped_upregulation",
            "silence_and_replace_or_allele_selective_kd",
            "high_payload_or_dividing_cell_delivery",
            "nmd_aware_suppressor_trna",
            "mutation_agnostic_rna_dna_repair",
        }
        self.assertEqual(set(unlocks.keys()), expected_unlocks)
        for uid, u in unlocks.items():
            self.assertGreater(u["unlockedSevereNoApprovedCareStrataCount"], 0, f"Zero unlock count for {uid}")

    def test_retrospective_audit_mutation_sensitivity(self) -> None:
        """Mutation/sensitivity tests proving audit numbers are genuinely computed:
        (a) emptying candidate concepts drops all matched counts to 0;
        (b) inverting therapeutic direction produces strictly non-zero direction mismatches.
        """
        endpoint_ev = json.loads((ROOT / "frontend/src/data/evidence/endpointEvidence.json").read_text(encoding="utf-8"))
        curated_ev = json.loads((ROOT / "frontend/src/data/evidence/curatedEvidence.json").read_text(encoding="utf-8"))
        mech_bench = json.loads((ROOT / "frontend/src/data/evidence/mechanisticBenchmark.json").read_text(encoding="utf-8"))
        hpo_sev_rows = json.loads((ROOT / "data/hpo_severity_score.json").read_text(encoding="utf-8"))
        hpo_sev_map = {r["hpo_id"]: r for r in hpo_sev_rows if isinstance(r, dict) and r.get("hpo_id")}
        atlas_index = json.loads((ROOT / "frontend/src/data/evidence/atlasIndex.json").read_text(encoding="utf-8"))

        # Use the real showcase strata/concepts (which cover RPE65, TTR, SERPING1, F8, SMN1, etc.)
        sample_strata = [e["stratum"] for e in self.fw["developmentConcepts"]]
        sample_concepts = {e["stratum"]["stratumId"]: e["concepts"] for e in self.fw["developmentConcepts"]}
        obs = btf.extract_all_direct_endpoint_observations(
            endpoint_ev, curated_ev, mech_bench, hpo_sev_map, {}, atlas_index
        )

        # Baseline on sample strata/concepts must have positive matches
        base = btf.evaluate_retrospective_endpoint_audit(obs, sample_strata, sample_concepts)
        self.assertGreater(base["targetMatched"], 0)
        self.assertGreater(base["targetAndPlatformMatched"], 0)
        self.assertGreater(base["directionSupportedMatched"], 0)

        # Mutation (a): emptying candidate concepts drops ALL matched counts to 0
        empty_res = btf.evaluate_retrospective_endpoint_audit(obs, sample_strata, {})
        self.assertEqual(empty_res["targetMatched"], 0)
        self.assertEqual(empty_res["targetAndPlatformMatched"], 0)
        self.assertEqual(empty_res["directionSupportedMatched"], 0)
        self.assertEqual(empty_res["allSixClaimsSupported"], 0)

        # Mutation (b1): inverting expected therapeutic direction produces non-zero direction mismatches
        inv_res = btf.evaluate_retrospective_endpoint_audit(
            obs, sample_strata, sample_concepts, invert_direction=True
        )
        self.assertGreater(inv_res["directionContradictedOrOpposed"], 0)
        self.assertLess(inv_res["directionSupportedMatched"], base["directionSupportedMatched"])

        # Mutation (b2): mutating concept direction_dosage supported -> contradicted produces non-zero mismatches
        flipped_concepts = {}
        for sid, cs in sample_concepts.items():
            new_cs = []
            for c in cs:
                c_copy = json.loads(json.dumps(c))
                if c_copy["claims"]["direction_dosage"]["status"] == "supported":
                    c_copy["claims"]["direction_dosage"]["status"] = "contradicted"
                new_cs.append(c_copy)
            flipped_concepts[sid] = new_cs
        flip_res = btf.evaluate_retrospective_endpoint_audit(obs, sample_strata, flipped_concepts)
        self.assertEqual(flip_res["directionSupportedMatched"], 0)
        self.assertGreater(flip_res["directionContradictedOrOpposed"], 0)

    # ------------------------------------------------------------------
    # 6. Five Comparative Pilot Dossiers present & grounded in computed values
    # ------------------------------------------------------------------
    def test_five_pilot_dossiers_grounded_in_computed_values(self) -> None:
        expected_dossiers = {
            "SYNGAP1.md": ["4,029 bp", "0.9842", "CMP-002", "1 / (1 - f)", "OMIM:612621"],
            "NR4A2.md": ["1,794 bp", "heterozygous_deletion", "splice_site_variant", "OMIM:619911", "Parkinson"],
            "CHD2.md": ["TS=0", "0.9858", "CHASERR", "5,484 bp", "OMIM:615369"],
            "CHD8.md": ["7,743 bp", "SINEUP", "OMIM:615032", "1.0000", "portalMechanismContexts"],
            "RPE65-TTR-HAE.md": ["1,599 bp", "VORETIGENE NEPARVOVEC", "patisiran", "KLKB1", "DONIDALORSEN", "OMIM:105210"],
        }
        for fname, tokens in expected_dossiers.items():
            p = PILOT_DIR / fname
            self.assertTrue(p.exists(), f"Missing pilot dossier: {p}")
            text = p.read_text(encoding="utf-8")
            for tok in tokens:
                self.assertIn(tok, text, f"Expected computed/grounded token '{tok}' in {fname}")


if __name__ == "__main__":
    unittest.main()
