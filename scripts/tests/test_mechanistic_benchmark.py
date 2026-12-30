#!/usr/bin/env python3
"""Unit and contract tests for scripts/build_mechanistic_benchmark.py."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy.stats import false_discovery_control, linregress

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import build_mechanistic_benchmark as mb


class TestLogoZeroLeakageAndOls(unittest.TestCase):
    def test_exact_ols_matches_scipy_linregress_within_1e10(self) -> None:
        rng = np.random.default_rng(12345)
        X = rng.normal(size=(250, 12))
        y = np.zeros(250, dtype=np.float64)
        y[:35] = rng.uniform(1.0, 5.0, size=35)

        est, se, t_stat, p_val = mb.exact_standardized_ols_matrix(X, y)
        y_z = (y - y.mean()) / y.std(ddof=1)
        for j in range(X.shape[1]):
            x_z = (X[:, j] - X[:, j].mean()) / X[:, j].std(ddof=1)
            lr = linregress(x_z, y_z)
            self.assertLess(abs(est[j] - lr.slope), 1e-12)
            self.assertLess(abs(se[j] - lr.stderr), 1e-12)
            self.assertLess(abs(p_val[j] - lr.pvalue), 1e-12)

    def test_logo_zero_leakage_excludes_target_and_paralogs(self) -> None:
        rng = np.random.default_rng(999)
        genes = [f"G{i}" for i in range(60)]
        genes[0] = "SMN1"
        genes[1] = "SMN2"
        genes[2] = "GEMIN2"
        X = rng.normal(size=(60, 5))
        # Inject extreme fake signal ONLY in SMN1, SMN2, GEMIN2!
        X[0, 0] = 1e6
        X[1, 0] = 1e6
        X[2, 0] = 1e6
        y = np.zeros(60, dtype=np.float64)
        y[:10] = 1.0  # includes SMN1, SMN2, GEMIN2 plus 7 other genes

        excl = set(mb.LOGO_PARALOG_EXCLUSIONS["SMN1"])
        res = mb.logo_ols_single_case(X, y, genes, excl)
        self.assertTrue(res["eligible"])
        self.assertEqual(res["nGenesFull"], 60)
        self.assertEqual(res["nGenesLogo"], 57)
        self.assertEqual(res["nPosFull"], 10)
        self.assertEqual(res["nPosLogo"], 7)
        self.assertEqual(res["removedGenesPresentInUniverse"], ["GEMIN2", "SMN1", "SMN2"])

        # Compare against explicitly sliced matrix without SMN1, SMN2, GEMIN2
        est_ref, _, _, p_ref = mb.exact_standardized_ols_matrix(X[3:], y[3:])
        np.testing.assert_allclose(res["estimate"], est_ref, atol=1e-14)
        np.testing.assert_allclose(res["pVal"], p_ref, atol=1e-14)

        # Verify perturbing SMN1/SMN2/GEMIN2 in X or y changes LOGO output by EXACTLY 0.0
        X_pert = X.copy()
        X_pert[:3, :] = -999999.0
        y_pert = y.copy()
        y_pert[:3] = 500.0
        res_pert = mb.logo_ols_single_case(X_pert, y_pert, genes, excl)
        np.testing.assert_array_equal(res["estimate"], res_pert["estimate"])
        np.testing.assert_array_equal(res["pVal"], res_pert["pVal"])

    def test_bh_tail_exact_match_for_significant_q(self) -> None:
        rng = np.random.default_rng(77)
        p_all = np.concatenate([rng.uniform(0, 0.0005, 200), rng.uniform(0.0005, 1.0, 9800)])
        q_full = false_discovery_control(p_all)
        low_mask = p_all < 0.10
        q_tail = mb.bh_qvalues_with_total_n(p_all[low_mask], len(p_all))
        sig_in_tail = q_full[low_mask] < 0.05
        self.assertTrue(np.any(sig_in_tail))
        np.testing.assert_allclose(q_tail[sig_in_tail], q_full[low_mask][sig_in_tail], atol=1e-14)


class TestBlindMechanismPartition(unittest.TestCase):
    def test_covers_all_86_curated_assessments_without_duplicates_or_score_fields(self) -> None:
        curated_path = ROOT / "frontend/src/data/evidence/curatedEvidence.json"
        curated = json.loads(curated_path.read_text(encoding="utf-8"))
        assessments = curated["assessments"]
        self.assertEqual(len(assessments), 86)

        ids = [a["id"] for a in assessments]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate curated assessment IDs")
        self.assertEqual(set(ids), set(mb.MECHANISM_PARTITION.keys()))

        allowed_classes = {
            "class_i_cell_autonomous",
            "class_ii_remote_bypass",
            "class_iii_oncology_immune_other",
        }
        forbidden_score_keys = {
            "meanSpecificityPct", "specificity", "rankPct", "q", "p", "estimate",
            "topCell", "topCellQ", "score", "delta", "enrichment",
        }
        for aid, rec in mb.MECHANISM_PARTITION.items():
            self.assertIn(rec["mechanismClass"], allowed_classes, msg=aid)
            self.assertTrue(rec["subClass"], msg=aid)
            self.assertTrue(rec["rationale"], msg=aid)
            self.assertEqual(set(rec.keys()), {"mechanismClass", "subClass", "rationale"})
            self.assertTrue(forbidden_score_keys.isdisjoint(set(rec.keys())))


class TestCrossAtlasStrictTargetIsolation(unittest.TestCase):
    def _make_synthetic_atlas(self, name: str, rank_pct: np.ndarray, pos_hpos: dict[str, np.ndarray]) -> dict:
        n_genes, n_cells = rank_pct.shape
        genes = [f"GENE{i}" for i in range(n_genes)]
        cells = [f"CELL{j}" for j in range(n_cells)]
        top10 = (rank_pct >= 0.90).astype(np.float32)
        hpo_top = {h: (int(arr[0]), cells[int(arr[0])], 1e-4) for h, arr in pos_hpos.items()}
        hub_strata = np.ones(n_cells, dtype=np.int32)
        return {
            "atlas": name,
            "genes": genes,
            "geneToIdx": {g: i for i, g in enumerate(genes)},
            "cells": cells,
            "cellToIdx": {c: j for j, c in enumerate(cells)},
            "rankPct": rank_pct.astype(np.float32),
            "top10Mat": top10,
            "hpoPositiveCells": pos_hpos,
            "hpoTopCell": hpo_top,
            "hubnessStrata": hub_strata,
            "stratumCells": {1: np.arange(n_cells, dtype=np.int32)},
            "branchPools": {"HP:0000707": sorted(pos_hpos.keys())},
        }

    def test_cross_atlas_strictly_uses_target_matrix_SB_not_SA(self) -> None:
        # 6 genes, 4 cells (lineages 0, 1, 2, 3)
        # Atlas A has high rankPct in cell 0 for GENE0..GENE5
        S_A = np.array([
            [0.95, 0.05, 0.50, 0.50],
            [0.95, 0.05, 0.50, 0.50],
            [0.95, 0.05, 0.50, 0.50],
            [0.95, 0.05, 0.50, 0.50],
            [0.95, 0.05, 0.50, 0.50],
            [0.95, 0.05, 0.50, 0.50],
        ], dtype=np.float32)
        # Atlas B has OPPOSITE specificity in lineage 0 (low: 0.15)
        S_B = np.array([
            [0.15, 0.85, 0.50, 0.50],
            [0.15, 0.85, 0.50, 0.50],
            [0.15, 0.85, 0.50, 0.50],
            [0.15, 0.85, 0.50, 0.50],
            [0.15, 0.85, 0.50, 0.50],
            [0.15, 0.85, 0.50, 0.50],
        ], dtype=np.float32)

        pos_A = {f"HP:000000{i}": np.array([0], dtype=np.int32) for i in range(6)}
        atlas_A = self._make_synthetic_atlas("A", S_A, pos_A)
        atlas_B = self._make_synthetic_atlas("B", S_B, pos_A)

        units = [
            {"moleculeId": f"M{i}", "targetGene": f"GENE{i}", "hpoId": f"HP:000000{i}", "hpoBranchId": "HP:0000707"}
            for i in range(6)
        ]
        c_to_l = {0: 0, 1: 1, 2: 2, 3: 3}
        l_to_c = {k: np.array([k], dtype=np.int32) for k in range(4)}

        res_AA = mb.evaluate_cross_atlas_pair("A", "A", units, atlas_A, atlas_A, c_to_l, l_to_c, 4, n_perms=50)
        res_AB = mb.evaluate_cross_atlas_pair("A", "B", units, atlas_A, atlas_B, c_to_l, l_to_c, 4, n_perms=50)

        # A -> A uses S_A (0.95), A -> B uses S_B (0.15)
        self.assertAlmostEqual(res_AA["observed"]["meanSpecificityPct"], 0.95, places=5)
        self.assertAlmostEqual(res_AB["observed"]["meanSpecificityPct"], 0.15, places=5)
        self.assertNotEqual(res_AA["observed"]["meanSpecificityPct"], res_AB["observed"]["meanSpecificityPct"])

        # Corrupting S_A must leave A -> B BIT-FOR-BIT IDENTICAL!
        atlas_A_corrupt = self._make_synthetic_atlas("A", np.full_like(S_A, 0.99), pos_A)
        res_AB_corruptA = mb.evaluate_cross_atlas_pair("A", "B", units, atlas_A_corrupt, atlas_B, c_to_l, l_to_c, 4, n_perms=50)
        self.assertEqual(res_AB["observed"], res_AB_corruptA["observed"])
        self.assertEqual(res_AB["hubnessNull"]["meanShift"], res_AB_corruptA["hubnessNull"]["meanShift"])

        # Perturbing S_B MUST change A -> B immediately!
        atlas_B_mod = self._make_synthetic_atlas("B", np.full_like(S_B, 0.72), pos_A)
        res_AB_modB = mb.evaluate_cross_atlas_pair("A", "B", units, atlas_A, atlas_B_mod, c_to_l, l_to_c, 4, n_perms=50)
        self.assertAlmostEqual(res_AB_modB["observed"]["meanSpecificityPct"], 0.72, places=5)


class TestStratifiedMatchingBalanceAndCalibration(unittest.TestCase):
    def test_confounded_zero_effect_yields_zero_matched_diff_and_zero_smd(self) -> None:
        # Construct strongly confounded data where true treatment effect = 0 in EVERY stratum:
        # Stratum (Antibody, 2020s): high baseline score (0.80), mostly Approved (80 vs 10)
        # Stratum (Small molecule, 2000s): low baseline score (0.30), mostly Futility (10 vs 80)
        rng = np.random.default_rng(2026)
        rows = []
        for _ in range(80):
            rows.append({"arm": "Approved", "drugType": "Antibody", "decade": "2020s", "hpoBranch": "Immune",
                         "meanSpecificityPct": float(0.80 + rng.normal(0, 0.02)), "topCellTopDecile": True})
        for _ in range(10):
            rows.append({"arm": "Efficacy_Futility", "drugType": "Antibody", "decade": "2020s", "hpoBranch": "Immune",
                         "meanSpecificityPct": float(0.80 + rng.normal(0, 0.02)), "topCellTopDecile": True})
        for _ in range(10):
            rows.append({"arm": "Approved", "drugType": "Small molecule", "decade": "2000s", "hpoBranch": "Nervous",
                         "meanSpecificityPct": float(0.30 + rng.normal(0, 0.02)), "topCellTopDecile": False})
        for _ in range(80):
            rows.append({"arm": "Efficacy_Futility", "drugType": "Small molecule", "decade": "2000s", "hpoBranch": "Nervous",
                         "meanSpecificityPct": float(0.30 + rng.normal(0, 0.02)), "topCellTopDecile": False})

        raw = mb.compute_raw_arm_contrast(rows, n_perms=200)
        matched = mb.compute_exact_matched_contrast(rows, strata_keys=("drugType", "decade", "hpoBranch"), n_perms=200)

        # Raw contrast is severely confounded (~ +0.39)
        self.assertGreater(raw["meanDiff"], 0.30)
        # Pre-matching SMD is huge (> 1.5)
        self.assertGreater(matched["balance"]["before"]["maxAbsSmd"], 1.5)
        # Post-matching weighted SMD is identically 0.0
        self.assertEqual(matched["balance"]["after"]["maxAbsSmd"], 0.0)
        # Matched IVW diff recovers true null (~ 0.0) with non-significant p-value
        self.assertLess(abs(matched["ivwMeanDiff"]), 0.02)
        self.assertGreater(matched["permPValueTwoSided"], 0.05)


class TestCtgovIngestionAndOutputContract(unittest.TestCase):
    def test_synthetic_ctgov_ingestion(self) -> None:
        # Build tiny synthetic 3-atlas map and run evaluate_ctgov_endpoints
        genes = ["GENE1", "GENE2", "GENE3", "GENE4"]
        rank_pct = np.array([
            [0.95, 0.05],
            [0.92, 0.08],
            [0.20, 0.80],
            [0.25, 0.75],
        ], dtype=np.float32)
        atlas_stub = {
            "genes": genes,
            "geneToIdx": {g: i for i, g in enumerate(genes)},
            "cells": ["C0", "C1"],
            "cellToIdx": {"C0": 0, "C1": 1},
            "rankPct": rank_pct,
            "top10Mat": (rank_pct >= 0.90).astype(np.float32),
            "testedHpos": {"HP:0001250"},
            "hpoPositiveCells": {"HP:0001250": np.array([0], dtype=np.int32)},
            "hpoTopCell": {"HP:0001250": (0, "C0", 1e-5)},
        }
        atlas_map = {a: atlas_stub for a in mb.ATLASES}
        hpo_clin = {"HP:0001250": {"label": "Seizure", "branchId": "HP:0000707", "branchLabel": "Abnormality of the nervous system"}}
        ctgov_fixture = {
            "funnel": {"candidateTrials": 4, "mappedAdjudicatedTrials": 4},
            "rejectionLedger": {"composite_scale": 1},
            "trials": [
                {
                    "nctId": "NCT00000001", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL1", "targetSymbol": "GENE1"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Positive"}],
                },
                {
                    "nctId": "NCT00000002", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL2", "targetSymbol": "GENE2"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Positive"}],
                },
                {
                    "nctId": "NCT00000003", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL3", "targetSymbol": "GENE3"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Null"}],
                },
                {
                    "nctId": "NCT00000004", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL4", "targetSymbol": "GENE4"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Null"}],
                },
                {
                    "nctId": "NCT00000005", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL5", "targetSymbol": "GENE1"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Unadjudicated_No_PValue"}],
                },
            ],
        }
        canon_dt = {"CHEMBL1": "Small molecule", "CHEMBL2": "Small molecule", "CHEMBL3": "Small molecule", "CHEMBL4": "Small molecule"}
        out = mb.evaluate_ctgov_endpoints(ctgov_fixture, atlas_map, {}, hpo_clin, canon_dt, n_perms=100)
        self.assertEqual(out["status"], "evaluated")
        self.assertEqual(out["deduplicatedAdjudicatedUnits"], 4)
        self.assertEqual(out["excludedUnadjudicatedOnlyUnits"], 1)
        dh = out["atlases"]["DescartesHuman"]
        self.assertAlmostEqual(dh["rawUnmatched"]["meanArm1"], 0.935, places=4)
        self.assertAlmostEqual(dh["rawUnmatched"]["meanArm0"], 0.225, places=4)
        self.assertAlmostEqual(dh["matchedModalityDecade"]["ivwMeanDiff"], 0.71, places=4)
        self.assertIn("commonSupport", out)
        self.assertEqual(out["commonSupport"]["commonUnitCount"], 4)

    def test_common_support_enforces_identical_unit_sets_and_v2_outcomes(self) -> None:
        # Construct 3 distinct atlases with DIFFERENT evaluable gene sets:
        # - GENE1..GENE4 present in ALL 3 atlases (common support)
        # - GENE_DH_ONLY present ONLY in DescartesHuman (huge outlier)
        # - GENE_CW_ONLY present ONLY in CellWeaver_scBaseCount (negative outlier)
        def _make_atlas(extra_gene: str | None, scores_by_gene: dict[str, float]) -> dict:
            genes = list(scores_by_gene.keys())
            rank_pct = np.array([[scores_by_gene[g], 1.0 - scores_by_gene[g]] for g in genes], dtype=np.float32)
            return {
                "genes": genes,
                "geneToIdx": {g: i for i, g in enumerate(genes)},
                "cells": ["C0", "C1"],
                "cellToIdx": {"C0": 0, "C1": 1},
                "rankPct": rank_pct,
                "top10Mat": (rank_pct >= 0.90).astype(np.float32),
                "testedHpos": {"HP:0001250"},
                "hpoPositiveCells": {"HP:0001250": np.array([0], dtype=np.int32)},
                "hpoTopCell": {"HP:0001250": (0, "C0", 1e-5)},
            }

        atlas_map = {
            "DescartesHuman": _make_atlas("GENE_DH_ONLY", {
                "GENE1": 0.90, "GENE2": 0.80, "GENE3": 0.30, "GENE4": 0.20, "GENE_DH_ONLY": 0.99,
            }),
            "HumanCellLandscape": _make_atlas(None, {
                "GENE1": 0.85, "GENE2": 0.75, "GENE3": 0.35, "GENE4": 0.25,
            }),
            "CellWeaver_scBaseCount": _make_atlas("GENE_CW_ONLY", {
                "GENE1": 0.40, "GENE2": 0.30, "GENE3": 0.70, "GENE4": 0.80, "GENE_CW_ONLY": 0.01,
            }),
        }
        hpo_clin = {
            "HP:0001250": {
                "label": "Seizure",
                "branchId": "HP:0000707",
                "branchLabel": "Abnormality of the nervous system",
            }
        }
        # Include Primary_Positive, Primary_Null, Primary_Comparator_Favored (non-positive),
        # Unadjudicated_Direction_Unclear (excluded), and atlas-only genes
        ctgov_fixture = {
            "funnel": {"candidateTrials": 7, "mappedAdjudicatedTrials": 6},
            "rejectionLedger": {"composite_scale": 0},
            "trials": [
                {
                    "nctId": "NCT00000001", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL1", "targetSymbol": "GENE1"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Positive"}],
                },
                {
                    "nctId": "NCT00000002", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL2", "targetSymbol": "GENE2"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Positive"}],
                },
                {
                    "nctId": "NCT00000003", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL3", "targetSymbol": "GENE3"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Null"}],
                },
                {
                    "nctId": "NCT00000004", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL4", "targetSymbol": "GENE4"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Comparator_Favored"}],
                },
                {
                    "nctId": "NCT00000005", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL5", "targetSymbol": "GENE1"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Unadjudicated_Direction_Unclear"}],
                },
                {
                    "nctId": "NCT00000006", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL6", "targetSymbol": "GENE_DH_ONLY"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Positive"}],
                },
                {
                    "nctId": "NCT00000007", "decade": "2010s",
                    "otLinks": [{"canonicalDrugId": "CHEMBL7", "targetSymbol": "GENE_CW_ONLY"}],
                    "primaryOutcomes": [{"mappingStatus": "mapped_single_hpo", "hpoId": "HP:0001250", "primaryEndpointOutcome": "Primary_Positive"}],
                },
            ],
        }
        canon_dt = {f"CHEMBL{i}": "Small molecule" for i in range(1, 8)}
        out = mb.evaluate_ctgov_endpoints(ctgov_fixture, atlas_map, {}, hpo_clin, canon_dt, n_perms=50)

        # Primary_Comparator_Favored enters arm0 and is transparently tracked;
        # Unadjudicated_Direction_Unclear is excluded and NEVER enters Primary_Positive
        self.assertEqual(out["deduplicatedAdjudicatedUnits"], 6)
        self.assertEqual(out["comparatorFavoredUnits"], 1)
        self.assertEqual(out["arm0SubtypeCounts"].get("Primary_Comparator_Favored"), 1)
        self.assertEqual(out["excludedDirectionUnclearOnlyUnits"], 1)
        self.assertEqual(out["excludedUnadjudicatedOnlyUnits"], 1)

        # Full per-atlas unit counts differ (DH=5, HCL=4, CW=5)
        self.assertEqual(out["atlases"]["DescartesHuman"]["evaluatedNonCircularUnits"], 5)
        self.assertEqual(out["atlases"]["HumanCellLandscape"]["evaluatedNonCircularUnits"], 4)
        self.assertEqual(out["atlases"]["CellWeaver_scBaseCount"]["evaluatedNonCircularUnits"], 5)

        # Common support MUST restrict all 3 atlases to exact 4-unit intersection!
        cs = out["commonSupport"]
        self.assertEqual(cs["commonUnitCount"], 4)
        self.assertEqual(cs["perAtlasEvaluableUnitCounts"], {
            "DescartesHuman": 5,
            "HumanCellLandscape": 4,
            "CellWeaver_scBaseCount": 5,
        })
        for atlas in mb.ATLASES:
            a_cs = cs["atlases"][atlas]
            self.assertEqual(a_cs["commonUnitCount"], 4)
            self.assertEqual(a_cs["rawUnmatched"]["nArm1"], 2)
            self.assertEqual(a_cs["rawUnmatched"]["nArm0"], 2)
            self.assertEqual(a_cs["matchedModalityDecade"]["overlap"]["retainedArm1"], 2)
            self.assertEqual(a_cs["matchedModalityDecade"]["overlap"]["retainedArm0"], 2)
            self.assertEqual(a_cs["matchedModalityDecadeBranch"]["overlap"]["retainedArm1"], 2)
            self.assertEqual(a_cs["matchedModalityDecadeBranch"]["overlap"]["retainedArm0"], 2)

        # DH (+0.60) and HCL (+0.50) positive, CW (-0.40) negative -> mixed signs summary
        self.assertAlmostEqual(cs["atlases"]["DescartesHuman"]["rawUnmatched"]["meanDiff"], 0.60, places=4)
        self.assertAlmostEqual(cs["atlases"]["HumanCellLandscape"]["rawUnmatched"]["meanDiff"], 0.50, places=4)
        self.assertAlmostEqual(cs["atlases"]["CellWeaver_scBaseCount"]["rawUnmatched"]["meanDiff"], -0.40, places=4)
        sa = cs["signAgreement"]["rawUnmatched"]
        self.assertFalse(sa["allThreeAgree"])
        self.assertEqual(sa["positiveCount"], 2)
        self.assertEqual(sa["negativeCount"], 1)

        # Direct test of build_common_support_summary for Pillar 4 arm labels
        p4_rows = {
            "DescartesHuman": [
                {"moleculeId": "M1", "targetGene": "G1", "hpoId": "HP:0001250", "arm": "Approved", "drugType": "Small molecule", "decade": "2010s", "hpoBranch": "Nervous", "meanSpecificityPct": 0.80, "topCellTopDecile": True},
                {"moleculeId": "M2", "targetGene": "G2", "hpoId": "HP:0001250", "arm": "Efficacy_Futility", "drugType": "Small molecule", "decade": "2010s", "hpoBranch": "Nervous", "meanSpecificityPct": 0.40, "topCellTopDecile": False},
                {"moleculeId": "M_EXTRA", "targetGene": "G3", "hpoId": "HP:0001250", "arm": "Approved", "drugType": "Small molecule", "decade": "2010s", "hpoBranch": "Nervous", "meanSpecificityPct": 0.05, "topCellTopDecile": False},
            ],
            "HumanCellLandscape": [
                {"moleculeId": "M1", "targetGene": "G1", "hpoId": "HP:0001250", "arm": "Approved", "drugType": "Small molecule", "decade": "2010s", "hpoBranch": "Nervous", "meanSpecificityPct": 0.70, "topCellTopDecile": True},
                {"moleculeId": "M2", "targetGene": "G2", "hpoId": "HP:0001250", "arm": "Efficacy_Futility", "drugType": "Small molecule", "decade": "2010s", "hpoBranch": "Nervous", "meanSpecificityPct": 0.50, "topCellTopDecile": False},
            ],
            "CellWeaver_scBaseCount": [
                {"moleculeId": "M1", "targetGene": "G1", "hpoId": "HP:0001250", "arm": "Approved", "drugType": "Small molecule", "decade": "2010s", "hpoBranch": "Nervous", "meanSpecificityPct": 0.65, "topCellTopDecile": True},
                {"moleculeId": "M2", "targetGene": "G2", "hpoId": "HP:0001250", "arm": "Efficacy_Futility", "drugType": "Small molecule", "decade": "2010s", "hpoBranch": "Nervous", "meanSpecificityPct": 0.45, "topCellTopDecile": False},
            ],
        }
        p4_cs = mb.build_common_support_summary(
            p4_rows, arm1_val="Approved", arm0_val="Efficacy_Futility", seed_perm=101, seed_boot=102, n_perms=50
        )
        self.assertEqual(p4_cs["commonUnitCount"], 2)
        self.assertTrue(p4_cs["signAgreement"]["matchedModalityDecadeBranch"]["allThreeAgree"])
        self.assertEqual(p4_cs["signAgreement"]["matchedModalityDecadeBranch"]["positiveCount"], 3)

    def test_published_artifact_if_present_meets_contract(self) -> None:
        artifact = ROOT / "frontend/src/data/evidence/mechanisticBenchmark.json"
        if not artifact.exists():
            self.skipTest("mechanisticBenchmark.json not built yet")
        size_bytes = artifact.stat().st_size
        self.assertLess(size_bytes, 2 * 1024 * 1024, f"Artifact too large: {size_bytes} bytes")
        data = json.loads(artifact.read_text(encoding="utf-8"))
        for key in (
            "contentSha256", "schemaVersion", "generatedAt", "methodsDocPath",
            "methodsCommitSha", "seed", "gates", "pillar1Logo",
            "pillar2MechanismPartition", "pillar3CrossAtlasTransfer",
            "pillar4MatchedOutcomes", "pillar5Endpoints", "provenance",
        ):
            self.assertIn(key, data, f"Missing required key {key}")
        self.assertTrue(data["gates"]["pillar1OlsConcordance1e10"])
        self.assertTrue(data["gates"]["pillar3LineageCoverageGe50Pct"])
        for atlas in mb.ATLASES:
            oc = data["pillar1Logo"]["atlases"][atlas]["olsConcordance"]
            self.assertTrue(oc["formulaVerifiedWithin1e10"])
            self.assertLessEqual(oc["medianAbsEstimateDiff"], 1e-10)
        self.assertEqual(data["pillar2MechanismPartition"]["totalAssessments"], 86)
        self.assertEqual(len(data["pillar3CrossAtlasTransfer"]["pairs"]), 9)
        self.assertIn("commonSupport", data["pillar4MatchedOutcomes"])
        self.assertIn(data["pillar5Endpoints"]["ctgov"]["status"], ("awaiting_fetch", "evaluated"))
        if data["pillar5Endpoints"]["ctgov"]["status"] == "evaluated":
            self.assertIn("commonSupport", data["pillar5Endpoints"]["ctgov"])


if __name__ == "__main__":
    unittest.main()
