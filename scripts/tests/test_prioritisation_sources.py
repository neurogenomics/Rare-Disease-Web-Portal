#!/usr/bin/env python3
"""Unit and data-integrity tests for genome-wide prioritisation source normalization."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import fetch_prioritisation_sources as fps  # noqa: E402

NORMALIZED_PATH = ROOT / "data/evidence/raw/prioritisation/normalized_features.json.gz"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

CONTROL_GENES = (
    "SYNGAP1",
    "NR4A2",
    "CHD2",
    "CHD8",
    "SCN2A",
    "SCN1A",
    "DMD",
    "F8",
    "MTOR",
    "SOD1",
    "TTR",
    "RPE65",
    "SERPING1",
    "KLKB1",
    "MECP2",
    "SYT1",
)

REQUIRED_CORE_SOURCES = (
    "hpo_phenotype_hpoa",
    "gencc",
    "g2p_all",
    "clinvar_variant_summary",
    "clingen_dosage",
    "gnomad_v4_1_constraint",
    "mane_v15_summary",
    "mane_v15_gff",
    "portal_discovery_bundle",
    "portal_phenotype_to_genes",
    "portal_mechanism_contexts",
    "opentargets_26_12",
)


class TestHelperFunctions(unittest.TestCase):
    def test_normalize_disease_id(self):
        self.assertEqual(fps.normalize_disease_id("OMIM:612621"), "OMIM:612621")
        self.assertEqual(fps.normalize_disease_id("MIM:612621"), "OMIM:612621")
        self.assertEqual(fps.normalize_disease_id("Orphanet:91378"), "ORPHA:91378")
        self.assertEqual(fps.normalize_disease_id("Orphanet_91378"), "ORPHA:91378")
        self.assertEqual(fps.normalize_disease_id("MONDO:MONDO:0013342"), "MONDO:0013342")
        self.assertEqual(fps.normalize_disease_id("MONDO_0013342"), "MONDO:0013342")
        self.assertIsNone(fps.normalize_disease_id("-"))
        self.assertIsNone(fps.normalize_disease_id(""))

    def test_extract_clinvar_condition_ids_rejects_multi_slot_and_preserves_single_slot(self):
        # Multi-slot with empty and unspecified slots MUST NOT broadcast to byCondition
        multi_mixed = "MONDO:MONDO:0013342,MedGen:C3150901,OMIM:613647,Orphanet:306511||MedGen:C3661900|MedGen:CN517202"
        status, ids = fps.classify_clinvar_condition_slots(multi_mixed, "Spastic paraplegia|Macular dystrophy|not provided")
        self.assertEqual(status, "ambiguous_multi")
        self.assertEqual(ids, [])
        self.assertEqual(fps.extract_clinvar_condition_ids(multi_mixed), [])

        # Multi-slot with two real conditions
        status2, ids2 = fps.classify_clinvar_condition_slots("OMIM:612621|OMIM:615369", "Disorder A|Disorder B")
        self.assertEqual(status2, "ambiguous_multi")
        self.assertEqual(ids2, [])

        # Multi-condition semicolon delimiter
        status3, ids3 = fps.classify_clinvar_condition_slots("OMIM:160800;OMIM:255700", "Myotonia AD;Myotonia AR")
        self.assertEqual(status3, "ambiguous_multi")
        self.assertEqual(ids3, [])

        # Unspecified single slot
        status4, ids4 = fps.classify_clinvar_condition_slots("MedGen:C3661900", "not provided")
        self.assertEqual(status4, "unspecified")
        self.assertEqual(ids4, [])

        # Unambiguous single condition slot with OMIM + ORPHA xrefs for the SAME single condition
        single = "MONDO:MONDO:0013342,MedGen:C3150901,OMIM:613647,Orphanet:306511"
        status5, ids5 = fps.classify_clinvar_condition_slots(single, "Autosomal recessive spastic paraplegia type 48")
        self.assertEqual(status5, "single")
        self.assertEqual(ids5, ["OMIM:613647", "ORPHA:306511"])
        self.assertEqual(fps.extract_clinvar_condition_ids(single), ["OMIM:613647", "ORPHA:306511"])

        # Single slot containing two distinct OMIM IDs is ambiguous
        status6, ids6 = fps.classify_clinvar_condition_slots("OMIM:612621,OMIM:615369", "Combined condition")
        self.assertEqual(status6, "ambiguous_multi")
        self.assertEqual(ids6, [])

    def test_classify_clinvar_variant_distinguishes_nonsense_ptc(self):
        vclass, is_ptc = fps.classify_clinvar_variant(
            "single nucleotide variant", "NM_006772.3(SYNGAP1):c.3706C>T (p.Arg1236Ter)", 100, 100
        )
        self.assertEqual(vclass, "plof")
        self.assertTrue(is_ptc)

        vclass2, is_ptc2 = fps.classify_clinvar_variant(
            "Deletion", "NM_006772.3(SYNGAP1):c.100_101del (p.Ala34fs)", 100, 101
        )
        self.assertEqual(vclass2, "plof")
        self.assertFalse(is_ptc2)

    def test_finite_float_preserves_missing(self):
        self.assertIsNone(fps.finite_float(""))
        self.assertIsNone(fps.finite_float("NA"))
        self.assertIsNone(fps.finite_float("NaN"))
        self.assertIsNone(fps.finite_float(None))
        self.assertEqual(fps.finite_float("0.98765", 4), 0.9877)


class TestNormalizedFeaturesArtifact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not NORMALIZED_PATH.exists():
            raise unittest.SkipTest(f"Missing {NORMALIZED_PATH}; run --download and --normalize first.")
        with gzip.open(NORMALIZED_PATH, "rt", encoding="utf-8") as handle:
            cls.data = json.load(handle)
        cls.genes = cls.data["genes"]
        cls.diseases = cls.data["diseases"]
        cls.sources = cls.data["sources"]

    def test_artifact_schema_and_provenance_sha256(self):
        self.assertEqual(self.data["schemaVersion"], "1.0.0")
        self.assertIn("generatedAt", self.data)
        self.assertIn("metadata", self.data)
        self.assertIn("counts", self.data["metadata"])
        self.assertIn("epistemicNotices", self.data)
        self.assertGreaterEqual(len(self.genes), 5285)
        self.assertGreaterEqual(self.data["summary"]["portalGenesCovered"], 5270)
        self.assertEqual(
            self.data["metadata"]["counts"]["portalGenesCovered"],
            self.data["summary"]["portalGenesCovered"],
        )
        self.assertGreater(len(self.diseases), 10000)

        # Real-input minimum coverage assertions (prevents silent empty XML/join regressions)
        counts = self.data["metadata"]["counts"]
        self.assertGreaterEqual(counts["portalGenesCovered"], 5270)
        self.assertGreaterEqual(counts["matchedManeTranscripts"], 6300)
        self.assertGreaterEqual(counts["diseasesWithOrphanetEpidemiology"], 6000)
        g2p_sup = counts["g2pMechanismSupportCounts"]
        self.assertGreaterEqual(g2p_sup.get("inferred", 0), 3000)
        self.assertGreaterEqual(g2p_sup.get("evidence", 0), 200)
        # Verify G2P records preserve g2pId and molecularMechanismSupport
        sample_g2p = [r for g in self.genes.values() for r in g["g2p"] if r.get("g2pId")]
        self.assertGreater(len(sample_g2p), 3000)

        # Multi-condition ClinVar rows must be routed to ambiguousMultiCondition, never broadcast
        self.assertGreater(counts["clinvarAmbiguousMultiConditionRows"], 100000)
        self.assertGreater(counts["clinvarSingleConditionRows"], 100000)
        syngap_cv = self.genes["SYNGAP1"]["clinvar"]
        self.assertIn("ambiguousMultiCondition", syngap_cv)
        self.assertIn("nmd_escape_unknown_coords", syngap_cv["geneLevel"])
        self.assertIn("nmd_escape_unknown_coords", syngap_cv["ambiguousMultiCondition"])

        for key in REQUIRED_CORE_SOURCES:
            self.assertIn(key, self.sources, f"Missing required source provenance: {key}")
            src = self.sources[key]
            self.assertEqual(src["status"], "ok", f"Core source not ok: {key}")
            self.assertRegex(src["sha256"], HEX64_RE, f"Invalid SHA-256 for {key}")
            self.assertGreater(src["recordCount"], 0, f"Zero records for {key}")

        # Every source that succeeded must carry a valid 64-hex SHA-256
        for key, src in self.sources.items():
            if src.get("status") == "ok":
                self.assertRegex(src["sha256"], HEX64_RE, f"Invalid SHA-256 for {key}")

    def test_zero_missing_data_inflation(self):
        # X-linked genes are absent from autosomal Collins 2022 -> must stay None, never 0
        for xgene in ("DMD", "F8", "MECP2"):
            g = self.genes[xgene]
            self.assertIsNone(g["dosage"]["collinsPHaplo"], f"{xgene} pHaplo must remain None")
            self.assertIsNone(g["dosage"]["collinsPTriplo"], f"{xgene} pTriplo must remain None")

        # ClinGen TS=0 must remain integer 0 (not 40 / not promoted to safe)
        for ts0_gene in ("MECP2", "CHD2"):
            self.assertEqual(
                self.genes[ts0_gene]["dosage"]["clingenTS"],
                0,
                f"{ts0_gene} ClinGen gene-level TS must remain 0 (unknown/not evaluated), never safe",
            )

        # Verify there exist genes with genuinely missing ClinGen TS (None), missing Orphanet (None),
        # missing ClinVar (None), and missing MOI/GenCC (empty list) — proving no zero/default inflation.
        self.assertTrue(any(g["dosage"]["clingenTS"] is None for g in self.genes.values()))
        self.assertTrue(any(g["dosage"]["collinsPTriplo"] is None for g in self.genes.values()))
        self.assertTrue(any(g["clinvar"] is None for g in self.genes.values()))
        self.assertTrue(any(len(g["gencc"]) == 0 for g in self.genes.values()))
        self.assertTrue(any(d["orphanetEpidemiology"] is None for d in self.diseases.values()))

        # Epistemic notices must be stamped on populated records
        syngap1 = self.genes["SYNGAP1"]
        self.assertIn("upper_tail_scrutiny", syngap1["dosage"]["pTriploNotice"])
        self.assertIn("never_unique_patient_prevalence", syngap1["clinvar"]["notice"])
        self.assertIn("1_over_1_minus_f", syngap1["rnaRegulation"]["notice"])
        self.assertIn("never_certifies_cross_correction", syngap1["subcellularPrior"]["notice"])

    def test_all_16_control_genes_present(self):
        for sym in CONTROL_GENES:
            self.assertIn(sym, self.genes, f"Control gene missing: {sym}")

    def test_control_syngap1(self):
        g = self.genes["SYNGAP1"]
        self.assertTrue(g["inPortalDiscovery"])
        self.assertEqual(g["dosage"]["clingenHI"], 3)
        self.assertEqual(g["rnaRegulation"]["cdsLengthBp"], 4029)
        self.assertGreater(g["clinvar"]["geneLevel"]["plof"], 50)
        self.assertGreater(len(g["clinvar"]["byCondition"]), 0)
        self.assertGreater(len(g["gencc"]), 0)
        self.assertGreater(len(g["g2p"]), 0)

    def test_control_nr4a2_short_gene_retained(self):
        g = self.genes["NR4A2"]
        self.assertEqual(g["dosage"]["clingenHI"], 3)
        self.assertEqual(g["rnaRegulation"]["cdsLengthBp"], 1794)
        self.assertGreater(g["clinvar"]["geneLevel"]["plp_total"], 0)
        self.assertGreater(len(g["gencc"]) + len(g["g2p"]), 0)

    def test_control_chd2_upper_tail_scrutiny(self):
        g = self.genes["CHD2"]
        self.assertEqual(g["dosage"]["clingenHI"], 3)
        self.assertEqual(g["dosage"]["clingenTS"], 0)
        if g["dosage"]["collinsPTriplo"] is not None:
            self.assertGreater(g["dosage"]["collinsPTriplo"], 0.5)
        self.assertGreater(g["clinvar"]["geneLevel"]["plof"], 20)

    def test_control_chd8_outside_local_27_context_panel(self):
        g = self.genes["CHD8"]
        self.assertEqual(len(g["portalMechanismContexts"]), 0)
        self.assertEqual(g["dosage"]["clingenHI"], 3)
        self.assertGreater(g["rnaRegulation"]["cdsLengthBp"], 7000)
        self.assertGreater(len(g["gencc"]) + len(g["g2p"]), 0)
        self.assertGreater(g["clinvar"]["geneLevel"]["plof"], 20)

    def test_control_scn2a_and_scn1a_opposing_mechanisms(self):
        scn2a = self.genes["SCN2A"]
        self.assertIn("OMIM:613721", scn2a["diseaseIds"])
        self.assertGreater(scn2a["clinvar"]["geneLevel"]["missense"], 20)
        self.assertGreater(scn2a["clinvar"]["geneLevel"]["plof"], 20)
        self.assertGreater(len(scn2a["g2p"]), 0)

        scn1a = self.genes["SCN1A"]
        self.assertIn("OMIM:607208", scn1a["diseaseIds"])
        self.assertEqual(scn1a["dosage"]["clingenHI"], 3)
        self.assertGreater(scn1a["clinvar"]["geneLevel"]["plp_total"], 100)
        self.assertIsNotNone(scn1a["openTargetsTarget"])

    def test_control_dmd_and_f8_hemizygous_and_secretion(self):
        dmd = self.genes["DMD"]
        self.assertGreater(dmd["rnaRegulation"]["cdsLengthBp"], 10000)
        self.assertGreater(dmd["clinvar"]["geneLevel"]["plof"], 100)
        self.assertGreater(dmd["clinvar"]["geneLevel"]["structural_cnv"], 10)
        self.assertIsNotNone(dmd["openTargetsTarget"])
        self.assertGreater(len(dmd["openTargetsTarget"]["approvedDrugs"]), 0)

        f8 = self.genes["F8"]
        self.assertIn("secreted", f8["subcellularPrior"]["tags"])
        self.assertGreater(f8["clinvar"]["geneLevel"]["plp_total"], 50)
        self.assertIsNotNone(f8["openTargetsTarget"])
        self.assertGreater(len(f8["openTargetsTarget"]["approvedDrugs"]), 0)

    def test_control_mtor_constraint_vs_gof(self):
        mtor = self.genes["MTOR"]
        self.assertIsNotNone(mtor["constraint"]["gnomadLoeuf"])
        self.assertLess(mtor["constraint"]["gnomadLoeuf"], 0.35)
        self.assertNotEqual(mtor["dosage"]["clingenHI"], 3)
        self.assertGreater(mtor["clinvar"]["geneLevel"]["missense"], 0)

    def test_control_sod1_dual_diseases_and_trials(self):
        sod1 = self.genes["SOD1"]
        self.assertIn("OMIM:105400", sod1["diseaseIds"])
        self.assertIn("OMIM:618598", sod1["diseaseIds"])
        self.assertIsNotNone(sod1["openTargetsTarget"])
        self.assertIsNotNone(sod1["openTargetsTarget"]["maxClinicalStage"])

    def test_control_ttr_and_rpe65_delivery_and_approvals(self):
        ttr = self.genes["TTR"]
        self.assertIn("secreted", ttr["subcellularPrior"]["tags"])
        self.assertIsNotNone(ttr["openTargetsTarget"])
        self.assertGreater(len(ttr["openTargetsTarget"]["approvedDrugs"]), 0)

        rpe65 = self.genes["RPE65"]
        self.assertTrue(
            "OMIM:204100" in rpe65["diseaseIds"] or "OMIM:613794" in rpe65["diseaseIds"]
        )
        self.assertGreater(rpe65["clinvar"]["geneLevel"]["plp_total"], 20)
        # Check disease-level or target-level approval in Open Targets
        ot_dis_hit = any(
            (self.diseases.get(did, {}).get("openTargetsDisease") or {}).get("approvedDrugs")
            for did in rpe65["diseaseIds"]
        )
        ot_tgt_hit = bool((rpe65.get("openTargetsTarget") or {}).get("approvedDrugs"))
        self.assertTrue(ot_dis_hit or ot_tgt_hit, "RPE65 must show approved comparator in Open Targets")

    def test_control_serping1_and_klkb1_remote_pathway_target(self):
        serp = self.genes["SERPING1"]
        klkb1 = self.genes["KLKB1"]
        self.assertIn("OMIM:106100", serp["diseaseIds"])
        self.assertIn("secreted", serp["subcellularPrior"]["tags"])
        self.assertIn("secreted", klkb1["subcellularPrior"]["tags"])
        self.assertIsNotNone(klkb1["openTargetsTarget"])
        self.assertGreater(len(klkb1["openTargetsTarget"]["approvedDrugs"]), 0)

        # Verify HAE disease record (ORPHA:91378) links KLKB1 as a comparator target alongside SERPING1
        hae_omim = self.diseases.get("OMIM:106100")
        self.assertIsNotNone(hae_omim)
        self.assertIsNotNone(hae_omim["hpoAnnotations"])
        hae_orpha = self.diseases.get("ORPHA:91378")
        self.assertIsNotNone(hae_orpha)
        self.assertIsNotNone(hae_orpha["orphanetEpidemiology"])
        ot_hae = hae_orpha.get("openTargetsDisease")
        self.assertIsNotNone(ot_hae)
        comp_syms = {t["targetSymbol"] for t in ot_hae.get("comparatorTargets", [])}
        self.assertIn("KLKB1", comp_syms)
        self.assertIn("SERPING1", comp_syms)

    def test_control_mecp2_and_syt1(self):
        mecp2 = self.genes["MECP2"]
        self.assertEqual(mecp2["dosage"]["clingenHI"], 3)
        self.assertEqual(mecp2["dosage"]["clingenTS"], 0)
        self.assertGreater(mecp2["clinvar"]["geneLevel"]["plp_total"], 100)

        syt1 = self.genes["SYT1"]
        self.assertIn("OMIM:618218", syt1["diseaseIds"])
        self.assertGreater(syt1["clinvar"]["geneLevel"]["missense"], 0)
        self.assertGreater(len(syt1["gencc"]) + len(syt1["g2p"]), 0)

    def test_hpo_and_orphanet_disease_structure(self):
        # Verify phenotype.hpoa preserves NOT qualifiers and distinct aspects across the dataset
        has_not = any(
            d["hpoAnnotations"] and len(d["hpoAnnotations"]["excludedPhenotypes"]) > 0
            for d in self.diseases.values()
        )
        has_inh = any(
            d["hpoAnnotations"] and len(d["hpoAnnotations"]["inheritance"]) > 0
            for d in self.diseases.values()
        )
        self.assertTrue(has_not, "Expected NOT-qualified excluded phenotypes from phenotype.hpoa")
        self.assertTrue(has_inh, "Expected Aspect=I inheritance records from phenotype.hpoa")

        # Verify Orphanet epidemiology keeps records as a list of typed ranges, never summed scalar
        epi_records = [
            d["orphanetEpidemiology"]
            for d in self.diseases.values()
            if d["orphanetEpidemiology"] is not None
        ]
        self.assertGreaterEqual(len(epi_records), 6000)
        sample = epi_records[0]
        self.assertIn("never_sum_prevalence_and_incidence", sample["notice"])
        self.assertIsInstance(sample["records"], list)
        self.assertGreater(len(sample["records"]), 0)


if __name__ == "__main__":
    unittest.main()
