#!/usr/bin/env python3
"""Unit tests for the status-blind therapy benchmark pipeline.

Tests:
1. Programmatic status-blindness invariance (including the ttd_check.R counterexample)
2. Strict unit deduplication to (molecule_id, target_gene_symbol, hpo_id)
3. Mutually exclusive circularity partition and denominator reconciliation
4. Hubness-matched and within-HPO-branch permutation null calibration on shuffled labels
5. Positive-control enrichment detection and BH FDR monotonicity
"""

from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_therapy_benchmark as bench


def make_synthetic_atlas(n_genes=160, n_cells=25, n_hpos=40, n_branches=4, seed=42):
    """Build a deterministic synthetic atlas with varied cell hubness and HPO branches."""
    rng = np.random.default_rng(seed)
    genes = [f"GENE{i}" for i in range(n_genes)]
    cells = [f"Cell_{c}" for c in range(n_cells)]
    # Log-normal-like non-negative specificity with realistic sparsity
    raw_spec = rng.exponential(scale=1.0, size=(n_genes, n_cells))
    raw_spec[rng.random(raw_spec.shape) < 0.4] = 0.0
    rank_pct = bench.compute_within_gene_rank_percentiles(raw_spec)
    top10_mat = (rank_pct >= 0.90).astype(np.float32)

    # Skewed cell weights so cell hubness varies realistically
    cell_weights = np.linspace(1.0, 8.0, n_cells)
    cell_probs = cell_weights / cell_weights.sum()

    hpo_clinical = {}
    hpo_pos = {}
    hpo_top = {}
    hubness = np.zeros(n_cells, dtype=np.int32)
    branch_pools = {f"HP:000000{b + 1}": [] for b in range(n_branches)}

    for h in range(n_hpos):
        h_id = f"HP:{1000000 + h:07d}"
        b_id = f"HP:000000{(h % n_branches) + 1}"
        hpo_clinical[h_id] = {
            "label": f"Phenotype {h}",
            "branchId": b_id,
            "branchLabel": f"Branch {h % n_branches}",
        }
        k = int(rng.integers(2, 6))
        chosen = np.sort(rng.choice(n_cells, size=k, replace=False, p=cell_probs)).astype(np.int32)
        hpo_pos[h_id] = chosen
        top_c = int(chosen[0])
        hpo_top[h_id] = (top_c, cells[top_c], 0.001)
        hubness[chosen] += 1
        branch_pools[b_id].append(h_id)

    hub_strata = bench.build_hubness_strata(hubness, n_bins=5)
    stratum_cells = {
        int(s): np.where(hub_strata == s)[0].astype(np.int32)
        for s in sorted(set(int(x) for x in hub_strata))
    }
    atlas_data = {
        "atlas": "SyntheticAtlas",
        "genes": genes,
        "geneToIdx": {g: i for i, g in enumerate(genes)},
        "cells": cells,
        "cellToIdx": {c: i for i, c in enumerate(cells)},
        "rankPct": rank_pct,
        "top10Mat": top10_mat,
        "testedHpos": set(hpo_clinical.keys()),
        "hpoPositiveCells": hpo_pos,
        "hpoTopCell": hpo_top,
        "hubness": hubness,
        "hubnessStrata": hub_strata,
        "stratumCells": stratum_cells,
        "branchPools": branch_pools,
    }
    return atlas_data, hpo_clinical


class TherapyBenchmarkTests(unittest.TestCase):
    def test_status_blindness_rejects_outcome_columns_and_fixes_ttd_counterexample(self):
        atlas_data, hpo_clinical = make_synthetic_atlas()
        p2g_map = {}

        # Guardrail: passing outcome fields into predictor MUST fail fast
        with self.assertRaises(ValueError):
            bench.build_status_blind_predictor(
                [{"moleculeId": "DRUG_A", "targetGene": "GENE1", "hpoId": "HP:1000000", "regulatoryStatus": "Approved"}],
                atlas_data,
                p2g_map,
                hpo_clinical,
            )

        # Two-row ttd_check.R counterexample: failed/terminated drug vs approved drug
        # targeting the exact same selected gene/HPO must receive IDENTICAL scores
        units = [
            {
                "moleculeId": "FAILED_DRUG",
                "targetGene": "GENE1",
                "hpoId": "HP:1000000",
                "regulatoryStatus": "Withdrawn",
                "maxPhase": "Phase 3",
                "trialStatus": "Terminated",
                "stopReasonCategory": "Efficacy_Futility",
                "endpointOutcome": "Null",
            },
            {
                "moleculeId": "APPROVED_DRUG",
                "targetGene": "GENE1",
                "hpoId": "HP:1000000",
                "regulatoryStatus": "Approved",
                "maxPhase": "Approved",
                "trialStatus": "Completed",
                "stopReasonCategory": "Not_Stopped",
                "endpointOutcome": "Positive",
            },
        ]
        preds = bench.build_status_blind_predictor(
            bench.strip_outcomes(units), atlas_data, p2g_map, hpo_clinical
        )
        self.assertEqual(preds[0]["meanSpecificityPct"], preds[1]["meanSpecificityPct"])
        self.assertEqual(preds[0]["topCellSpecificityPct"], preds[1]["topCellSpecificityPct"])
        self.assertEqual(preds[0]["topCell"], preds[1]["topCell"])
        self.assertEqual(preds[0]["circularityClass"], preds[1]["circularityClass"])

        # Programmatic invariance check under outcome permutation/inversion
        inv = bench.verify_status_blindness_invariance(units, atlas_data, p2g_map, hpo_clinical)
        self.assertTrue(inv["verified"])
        self.assertEqual(inv["testedUnits"], 2)

    def test_unit_deduplication_and_outcome_separation(self):
        # 4 rows for the same (CHEMBL1, GENE1, HP:1000000): Phase 1 completed + Phase 3 terminated for futility
        raw_rows = [
            {
                "molecule_id": "CHEMBL1", "molecule_name": "DrugOne", "target_gene_symbol": "gene1",
                "hpo_id": "HP:1000000", "hpo_label": "Phenotype 0", "drug_type": "Small molecule",
                "disease_name": "Disease X", "disease_ids": ["MONDO_1"], "mapping_level": "indication_hpo",
                "mapping_source": "direct_hpo_id", "regulatory_status": "Investigational",
                "raw_stage": "PHASE_1", "max_phase": "Phase 1", "trial_status": "Completed",
                "stop_reason": "Not_Stopped", "has_stopped_trial": False, "raw_stop_reasons": [],
                "endpoint_outcome": "Unknown", "raw_outcomes": [], "nct_ids": ["NCT00000001"], "report_id": "NCT00000001",
            },
            {
                "molecule_id": "CHEMBL1", "molecule_name": "DrugOne", "target_gene_symbol": "GENE1",
                "hpo_id": "HP:1000000", "hpo_label": "Phenotype 0", "drug_type": "Small molecule",
                "disease_name": "Disease X", "disease_ids": ["MONDO_1"], "mapping_level": "indication_hpo",
                "mapping_source": "direct_hpo_id", "regulatory_status": "Investigational",
                "raw_stage": "PHASE_3", "max_phase": "Phase 3", "trial_status": "Terminated",
                "stop_reason": "Efficacy_Futility", "has_stopped_trial": True, "raw_stop_reasons": ["Negative"],
                "endpoint_outcome": "Unknown", "raw_outcomes": [], "nct_ids": ["NCT00000002"], "report_id": "NCT00000002",
            },
            {
                "molecule_id": "CHEMBL1", "molecule_name": "DrugOne", "target_gene_symbol": "GENE1",
                "hpo_id": "HP:1000000", "hpo_label": "Phenotype 0", "drug_type": "Small molecule",
                "disease_name": "Disease X", "disease_ids": ["MONDO_1"], "mapping_level": "indication_hpo",
                "mapping_source": "direct_hpo_id", "regulatory_status": "Investigational",
                "raw_stage": "PHASE_2", "max_phase": "Phase 2", "trial_status": "Completed",
                "stop_reason": "Not_Stopped", "has_stopped_trial": False, "raw_stop_reasons": [],
                "endpoint_outcome": "Unknown", "raw_outcomes": [], "nct_ids": ["NCT00000003"], "report_id": "NCT00000003",
            },
            # Distinct HPO term => separate unit
            {
                "molecule_id": "CHEMBL1", "molecule_name": "DrugOne", "target_gene_symbol": "GENE1",
                "hpo_id": "HP:1000001", "hpo_label": "Phenotype 1", "drug_type": "Small molecule",
                "disease_name": "Disease Y", "disease_ids": ["MONDO_2"], "mapping_level": "primary_endpoint_hpo",
                "mapping_source": "curated_direct", "regulatory_status": "Approved",
                "raw_stage": "APPROVAL", "max_phase": "Approved", "trial_status": "Completed",
                "stop_reason": "Not_Stopped", "has_stopped_trial": False, "raw_stop_reasons": [],
                "endpoint_outcome": "Positive", "raw_outcomes": ["benefit"], "nct_ids": ["NCT00000004"], "report_id": "NCT00000004",
            },
        ]
        units = bench.deduplicate_units(raw_rows)
        self.assertEqual(len(units), 2)
        u0 = next(u for u in units if u["hpoId"] == "HP:1000000")
        self.assertEqual(u0["reportCount"], 3)
        self.assertEqual(u0["trialCount"], 3)
        self.assertEqual(u0["maxPhase"], "Phase 3")
        self.assertEqual(u0["regulatoryStatus"], "Investigational")
        # Earlier completed Phase 1/2 must NOT mask Phase 3 efficacy stop reason
        self.assertTrue(u0["hasStoppedTrial"])
        self.assertEqual(u0["stopReasonCategory"], "Efficacy_Futility")
        self.assertEqual(u0["endpointOutcome"], "Unknown")
        self.assertEqual(u0["mappingLevel"], "indication_hpo")

        u1 = next(u for u in units if u["hpoId"] == "HP:1000001")
        self.assertEqual(u1["regulatoryStatus"], "Approved")
        self.assertEqual(u1["endpointOutcome"], "Positive")
        self.assertEqual(u1["mappingLevel"], "primary_endpoint_hpo")

    def test_circularity_separation_and_denominator_reconciliation(self):
        atlas_data, hpo_clinical = make_synthetic_atlas()
        # Add an HPO with zero significant positive cells to verify denominator tracking
        hpo_clinical["HP:9999999"] = {"label": "No cells HPO", "branchId": "HP:0000001", "branchLabel": "Branch 0"}
        atlas_data["testedHpos"].add("HP:9999999")

        p2g_map = {"HP:1000000": {"GENE0", "GENE1"}}
        blind_units = [
            {"moleculeId": "M1", "targetGene": "GENE0", "hpoId": "HP:1000000"},       # circular_disease_gene, evaluated
            {"moleculeId": "M2", "targetGene": "GENE2", "hpoId": "HP:1000000"},       # non_circular, evaluated
            {"moleculeId": "M3", "targetGene": "MISSING_GENE", "hpoId": "HP:1000000"},# unmatched_target
            {"moleculeId": "M4", "targetGene": "GENE3", "hpoId": "HP:9999999"},       # non_circular, noSignificantCells
        ]
        preds = bench.build_status_blind_predictor(blind_units, atlas_data, p2g_map, hpo_clinical)
        by_mol = {p["moleculeId"]: p for p in preds}
        self.assertEqual(by_mol["M1"]["circularityClass"], "circular_disease_gene")
        self.assertTrue(by_mol["M1"]["evaluated"])
        self.assertEqual(by_mol["M2"]["circularityClass"], "non_circular")
        self.assertTrue(by_mol["M2"]["evaluated"])
        self.assertEqual(by_mol["M3"]["circularityClass"], "unmatched_target")
        self.assertFalse(by_mol["M3"]["evaluated"])
        self.assertEqual(by_mol["M4"]["circularityClass"], "non_circular")
        self.assertFalse(by_mol["M4"]["evaluated"])

        st = bench.evaluate_stratum(preds, atlas_data, n_perms=50, min_eval_for_perms=5)
        d = st["denominators"]
        self.assertEqual(d["totalUnits"], 4)
        self.assertEqual(d["unmatchedTargetUnits"], 1)
        self.assertEqual(d["inAtlasUnits"], 3)
        self.assertEqual(d["noSignificantCellsUnits"], 1)
        self.assertEqual(d["evaluatedUnits"], 2)
        self.assertEqual(
            d["circularityCounts"]["non_circular"]
            + d["circularityCounts"]["circular_disease_gene"]
            + d["circularityCounts"]["unmatched_target"],
            d["totalUnits"],
        )

    def test_null_calibration_on_shuffled_labels_and_positive_control_power(self):
        atlas_data, hpo_clinical = make_synthetic_atlas(n_genes=200, n_cells=30, n_hpos=40, n_branches=4, seed=7)
        hpo_ids = sorted(atlas_data["hpoPositiveCells"].keys())
        genes = atlas_data["genes"]
        p2g_map = {}

        # 1. Calibration across 16 independent shuffled-label null datasets
        hub_shifts, branch_shifts = [], []
        hub_fp, branch_fp = 0, 0
        n_trials = 16
        for t in range(n_trials):
            rng = np.random.default_rng(1000 + t)
            units = [
                {
                    "moleculeId": f"MOL_{i}",
                    "targetGene": genes[int(rng.integers(0, len(genes)))],
                    "hpoId": hpo_ids[int(rng.integers(0, len(hpo_ids)))],
                }
                for i in range(60)
            ]
            preds = bench.build_status_blind_predictor(units, atlas_data, p2g_map, hpo_clinical)
            res = bench.evaluate_stratum(
                preds, atlas_data, n_perms=200, seed_hub=2000 + t, seed_branch=3000 + t, seed_boot=4000 + t
            )
            hub_shifts.append(res["hubnessNull"]["meanShift"])
            branch_shifts.append(res["branchSwapNull"]["meanShift"])
            if res["hubnessNull"]["pEnrich"] < 0.05:
                hub_fp += 1
            if res["branchSwapNull"]["pEnrich"] < 0.05:
                branch_fp += 1

        # Mean shift under shuffled null must be near zero; no systematic false-positive inflation
        self.assertLess(abs(float(np.mean(hub_shifts))), 0.025)
        self.assertLess(abs(float(np.mean(branch_shifts))), 0.025)
        self.assertLessEqual(hub_fp, 4)
        self.assertLessEqual(branch_fp, 4)

        # 2. Positive-control power: deliberately pair each HPO with a gene whose max specificity is in its top cell
        rank_pct = atlas_data["rankPct"]
        pos_units = []
        for i, h_id in enumerate(hpo_ids):
            top_c = atlas_data["hpoTopCell"][h_id][0]
            best_g_idx = int(np.argmax(rank_pct[:, top_c]))
            pos_units.append({
                "moleculeId": f"POS_{i}",
                "targetGene": genes[best_g_idx],
                "hpoId": h_id,
            })
        pos_preds = bench.build_status_blind_predictor(pos_units, atlas_data, p2g_map, hpo_clinical)
        pos_res = bench.evaluate_stratum(pos_preds, atlas_data, n_perms=250)
        self.assertGreater(pos_res["hubnessNull"]["meanShift"], 0.10)
        self.assertGreater(pos_res["branchSwapNull"]["meanShift"], 0.10)
        self.assertLess(pos_res["hubnessNull"]["pEnrich"], 0.01)
        self.assertLess(pos_res["branchSwapNull"]["pEnrich"], 0.01)
        self.assertGreater(pos_res["hubnessNull"]["topCellTopDecileOR"], 5.0)
        self.assertGreater(pos_res["branchSwapNull"]["topCellTopDecileOR"], 5.0)

    def test_bh_fdr_preserves_none_and_is_bounded(self):
        q = bench.apply_bh_fdr([0.001, None, 0.04, 0.5, 0.01])
        self.assertIsNone(q[1])
        self.assertAlmostEqual(q[0], 0.004, places=6)
        self.assertAlmostEqual(q[4], 0.02, places=6)
        self.assertAlmostEqual(q[2], 0.053333, places=5)
        self.assertAlmostEqual(q[3], 0.5, places=6)
        for val in q:
            if val is not None:
                self.assertGreaterEqual(val, 0.0)
                self.assertLessEqual(val, 1.0)


if __name__ == "__main__":
    unittest.main()
