#!/usr/bin/env python3
"""Build the status-blind rare-disease therapy benchmark (GitHub Issue #76).

Implements the preregistered protocol in docs/benchmark-methods.md:
- Deduplicated analytical unit: (molecule_id, target_gene_symbol, hpo_id) per atlas
- Programmatically status-blind predictor (verified by invariance assertion)
- Mutually exclusive circularity partition: non_circular, circular_disease_gene, unmatched_target
- Separate clinical outcome fields (never collapsed to binary failed/nonfailed)
- Explicit mappingLevel tracking: primary_endpoint_hpo vs indication_hpo
- 1,000-replicate matched permutation nulls:
    (a) Hubness-matched random cell-type sets of size |C_t| in the same atlas
    (b) Within-HPO-branch label-swap permutation null
- Both DescartesHuman and HumanCellLandscape atlases
- Tier A (portal 86 curated assessments / 175 scoped clinical results) and
  Tier B (Open Targets 26.12 clinical precedence & trials: Direct + Expanded)
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

import numpy as np
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "frontend/src/data/evidence"
PUBLIC_DIR = ROOT / "frontend/public/data/evidence"
ATLASES = ("DescartesHuman", "HumanCellLandscape", "CellWeaver_scBaseCount")
SCBASECOUNT_ATLAS = "CellWeaver_scBaseCount"

OUTCOME_COLUMNS = frozenset({
    "regulatoryStatus",
    "maxPhase",
    "trialStatus",
    "stopReasonCategory",
    "endpointOutcome",
    "clinicalStage",
    "trialWhyStopped",
    "hasStoppedTrial",
    "rawStopReasons",
    "rawOutcome",
    "conclusionStatus",
})

STAGE_RANK = {
    "APPROVAL": 10,
    "PREAPPROVAL": 9,
    "PHASE_4": 8,
    "PHASE_3": 7,
    "PHASE_2_3": 6,
    "PHASE_2": 5,
    "PHASE_1_2": 4,
    "PHASE_1": 3,
    "EARLY_PHASE_1": 2,
    "IND": 1,
    "PRECLINICAL": 1,
    "WITHDRAWAL": 0,
    "UNKNOWN": 0,
}

STAGE_LABEL = {
    "APPROVAL": "Approved",
    "PREAPPROVAL": "Pre-approval",
    "PHASE_4": "Phase 4",
    "PHASE_3": "Phase 3",
    "PHASE_2_3": "Phase 2/3",
    "PHASE_2": "Phase 2",
    "PHASE_1_2": "Phase 1/2",
    "PHASE_1": "Phase 1",
    "EARLY_PHASE_1": "Early Phase 1",
    "IND": "Preclinical/IND",
    "PRECLINICAL": "Preclinical/IND",
    "WITHDRAWAL": "Withdrawn",
    "UNKNOWN": "Unknown",
}

TRIAL_STATUS_MAP = {
    "COMPLETED": "Completed",
    "APPROVED_FOR_MARKETING": "Completed",
    "ACTIVE_NOT_RECRUITING": "Active",
    "RECRUITING": "Active",
    "ENROLLING_BY_INVITATION": "Active",
    "NOT_YET_RECRUITING": "Active",
    "AVAILABLE": "Active",
    "TERMINATED": "Terminated",
    "SUSPENDED": "Suspended",
    "TEMPORARILY_NOT_AVAILABLE": "Suspended",
    "WITHDRAWN": "Withdrawn",
    "NO_LONGER_AVAILABLE": "Withdrawn",
    "UNKNOWN": "Unknown",
}

TRIAL_STATUS_PRECEDENCE = {
    "Completed": 6,
    "Active": 5,
    "Terminated": 4,
    "Suspended": 3,
    "Withdrawn": 2,
    "Unknown": 1,
}

STOP_REASON_MAP = {
    "Negative": "Efficacy_Futility",
    "Safety_Sideeffects": "Safety_Toxicity",
    "Business_Administrative": "Commercial_Recruitment",
    "Insufficient_Enrollment": "Commercial_Recruitment",
    "Logistics_Resources": "Commercial_Recruitment",
    "Covid19": "Commercial_Recruitment",
    "Study_Staff_Moved": "Commercial_Recruitment",
    "Another_Study": "Commercial_Recruitment",
    "Study_Design": "Commercial_Recruitment",
    "Regulatory": "Commercial_Recruitment",
    "No_Context": "Unknown",
    "Uncategorised": "Unknown",
    "Invalid_Reason": "Unknown",
}

STOP_REASON_PRECEDENCE = {
    "Efficacy_Futility": 5,
    "Safety_Toxicity": 4,
    "Commercial_Recruitment": 3,
    "Unknown": 2,
    "Not_Stopped": 1,
}

CURATED_OUTCOME_MAP = {
    "benefit": "Positive",
    "null": "Null",
    "harm": "Harmful",
    "surrogate": "Surrogate",
    "mixed": "Unknown",
    "unknown": "Unknown",
    "not_measured": "Unknown",
}

ENDPOINT_OUTCOME_PRECEDENCE = {
    "Harmful": 5,
    "Positive": 4,
    "Null": 3,
    "Surrogate": 2,
    "Unknown": 1,
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_hpo_id(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.startswith("HP_"):
        s = "HP:" + s[3:]
    if re.fullmatch(r"HP:\d{7}", s):
        return s
    return None


def load_hpo_terms(hpo_terms_path: Path) -> dict[str, Any]:
    raw = json.loads(hpo_terms_path.read_text(encoding="utf-8"))
    terms = raw["terms"]
    top_branches = {
        tid
        for tid, info in terms.items()
        if not info.get("obsolete") and "HP:0000118" in info.get("parents", [])
    }

    branch_cache: dict[str, str | None] = {}

    def resolve_branch(tid: str, visiting: set[str] | None = None) -> str | None:
        if tid in branch_cache:
            return branch_cache[tid]
        if tid in top_branches:
            branch_cache[tid] = tid
            return tid
        info = terms.get(tid)
        if not info or tid == "HP:0000118":
            branch_cache[tid] = None
            return None
        if visiting is None:
            visiting = set()
        if tid in visiting:
            return None
        visiting.add(tid)
        found = []
        for parent in info.get("parents", []):
            b = resolve_branch(parent, visiting)
            if b:
                found.append(b)
        visiting.remove(tid)
        chosen = sorted(set(found))[0] if found else None
        branch_cache[tid] = chosen
        return chosen

    clinical_terms = {}
    for tid, info in terms.items():
        if info.get("isPhenotypicAbnormality") is True and not info.get("obsolete"):
            branch_id = resolve_branch(tid)
            clinical_terms[tid] = {
                "label": info["label"],
                "branchId": branch_id or "HP:0000118",
                "branchLabel": terms[branch_id]["label"] if branch_id and branch_id in terms else "Phenotypic abnormality",
            }
    return {
        "metadata": raw.get("metadata", {}),
        "clinicalTerms": clinical_terms,
        "topBranches": {tid: terms[tid]["label"] for tid in sorted(top_branches)},
        "sha256": sha256_file(hpo_terms_path),
    }


def load_frozen_phenotype_to_genes(
    p2g_paths: list[Path],
    gene_phenotypes_path: Path | None = None,
) -> tuple[dict[str, set[str]], list[dict[str, Any]]]:
    """Build conservative union of HPO -> gene symbol sets for circularity filtering."""
    hpo_to_genes: dict[str, set[str]] = defaultdict(set)
    provenance: list[dict[str, Any]] = []

    for path in p2g_paths:
        if not path.exists():
            continue
        rows = 0
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            header_line = fh.readline()
            while header_line.startswith("#"):
                header_line = fh.readline()
            headers = [h.strip().lower() for h in header_line.rstrip("\r\n").split("\t")]
            hpo_col = next((i for i, h in enumerate(headers) if h in ("hpo_id", "hpo-id")), 0)
            gene_col = next((i for i, h in enumerate(headers) if h in ("gene_symbol", "gene", "gene-name")), 3)
            for line in fh:
                if not line or line.startswith("#"):
                    continue
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) <= max(hpo_col, gene_col):
                    continue
                hpo_id = normalize_hpo_id(parts[hpo_col])
                gene = parts[gene_col].strip().upper()
                if hpo_id and gene:
                    hpo_to_genes[hpo_id].add(gene)
                    rows += 1
        provenance.append({
            "kind": "hpo_phenotype_to_genes",
            "file": str(path.name),
            "releaseHint": path.parent.name,
            "rows": rows,
            "sha256": sha256_file(path),
        })

    if gene_phenotypes_path and gene_phenotypes_path.exists():
        gp = json.loads(gene_phenotypes_path.read_text(encoding="utf-8"))
        rows = 0
        for gene, entries in gp.get("genes", {}).items():
            g_up = gene.strip().upper()
            for entry in entries:
                hpo_id = normalize_hpo_id(entry.get("hpo_id"))
                if hpo_id and g_up:
                    hpo_to_genes[hpo_id].add(g_up)
                    rows += 1
        provenance.append({
            "kind": "portal_gene_phenotypes",
            "file": gene_phenotypes_path.name,
            "rows": rows,
            "sha256": sha256_file(gene_phenotypes_path),
        })

    return dict(hpo_to_genes), provenance


def compute_within_gene_rank_percentiles(spec_matrix: np.ndarray) -> np.ndarray:
    """Midpoint within-gene specificity percentile in (0, 1); exact row mean = 0.5."""
    n_cells = spec_matrix.shape[1]
    ranks = rankdata(spec_matrix, method="average", axis=1)
    return ((ranks - 0.5) / float(n_cells)).astype(np.float32)


def build_hubness_strata(hubness: np.ndarray, n_bins: int = 5) -> np.ndarray:
    """Partition cell types into hubness strata (0-hubness separate + quantiles of positive)."""
    strata = np.zeros(len(hubness), dtype=np.int32)
    pos_idx = np.where(hubness > 0)[0]
    if len(pos_idx) == 0:
        return strata
    order = pos_idx[np.argsort(hubness[pos_idx], kind="mergesort")]
    k = min(n_bins, len(order))
    splits = np.array_split(order, k)
    for bin_id, grp in enumerate(splits, start=1):
        strata[grp] = bin_id
    return strata


def load_atlas_data(
    atlas: str,
    assoc_parquet: Path,
    spec_parquet: Path,
    hpo_clinical: dict[str, Any],
    q_threshold: float = 0.05,
) -> dict[str, Any]:
    """Load atlas specificity matrix and positive significant HPO->cell associations."""
    import pyarrow.parquet as pq

    spec_table = pq.read_table(spec_parquet)
    col_names = spec_table.schema.names
    gene_col = "gene"
    cells = [c for c in col_names if c != gene_col]
    genes_raw = spec_table[gene_col].to_pylist()
    genes = [str(g).strip().upper() for g in genes_raw]

    # Deduplicate any case-colliding gene symbols deterministically (keep first)
    seen_genes: dict[str, int] = {}
    keep_rows = []
    for i, g in enumerate(genes):
        if g and g not in seen_genes:
            seen_genes[g] = len(keep_rows)
            keep_rows.append(i)

    raw_mat = np.column_stack([
        np.nan_to_num(spec_table[c].to_numpy(zero_copy_only=False).astype(np.float64), nan=0.0)
        for c in cells
    ])[keep_rows]
    rank_pct = compute_within_gene_rank_percentiles(raw_mat)
    top10_mat = (rank_pct >= 0.90).astype(np.float32)
    cell_to_idx = {c: i for i, c in enumerate(cells)}

    assoc_table = pq.read_table(
        assoc_parquet,
        columns=["hpo_id", "celltype_name", "estimate", "q"],
    )
    hpo_col = assoc_table["hpo_id"].to_pylist()
    cell_col = assoc_table["celltype_name"].to_pylist()
    est_col = assoc_table["estimate"].to_numpy(zero_copy_only=False)
    q_col = assoc_table["q"].to_numpy(zero_copy_only=False)

    tested_hpos: set[str] = set()
    pos_cells: dict[str, list[tuple[float, str, int]]] = defaultdict(list)

    for h_raw, c_name, est, q_val in zip(hpo_col, cell_col, est_col, q_col):
        h_id = normalize_hpo_id(h_raw)
        if not h_id:
            continue
        tested_hpos.add(h_id)
        if c_name not in cell_to_idx:
            continue
        if est is None or q_val is None:
            continue
        if math.isfinite(float(q_val)) and math.isfinite(float(est)):
            if float(q_val) < q_threshold and float(est) > 0:
                pos_cells[h_id].append((float(q_val), c_name, cell_to_idx[c_name]))

    hpo_positive_cells: dict[str, np.ndarray] = {}
    hpo_top_cell: dict[str, tuple[int, str, float]] = {}
    hubness = np.zeros(len(cells), dtype=np.int32)

    for h_id, items in pos_cells.items():
        items.sort(key=lambda x: (x[0], x[1]))
        # Deduplicate cell indices if any duplicate rows exist
        uniq_idx = []
        seen_c = set()
        for q_v, c_name, c_idx in items:
            if c_idx not in seen_c:
                seen_c.add(c_idx)
                uniq_idx.append(c_idx)
        arr = np.array(uniq_idx, dtype=np.int32)
        hpo_positive_cells[h_id] = arr
        hpo_top_cell[h_id] = (items[0][2], items[0][1], items[0][0])
        hubness[arr] += 1

    hubness_strata = build_hubness_strata(hubness, n_bins=5)
    stratum_cells: dict[int, np.ndarray] = {}
    for s_id in sorted(set(int(x) for x in hubness_strata)):
        stratum_cells[s_id] = np.where(hubness_strata == s_id)[0].astype(np.int32)

    # Branch pools of all clinical HPO terms in this atlas with |C_t| > 0
    branch_pools: dict[str, list[str]] = defaultdict(list)
    for h_id in sorted(hpo_positive_cells):
        if h_id in hpo_clinical:
            branch_pools[hpo_clinical[h_id]["branchId"]].append(h_id)

    return {
        "atlas": atlas,
        "genes": [genes[i] for i in keep_rows],
        "geneToIdx": seen_genes,
        "cells": cells,
        "cellToIdx": cell_to_idx,
        "rankPct": rank_pct,
        "top10Mat": top10_mat,
        "testedHpos": tested_hpos,
        "hpoPositiveCells": hpo_positive_cells,
        "hpoTopCell": hpo_top_cell,
        "hubness": hubness,
        "hubnessStrata": hubness_strata,
        "stratumCells": stratum_cells,
        "branchPools": dict(branch_pools),
        "sources": [
            {"kind": "atlas_associations", "atlas": atlas, "file": assoc_parquet.name, "sha256": sha256_file(assoc_parquet), "rows": len(hpo_col)},
            {"kind": "atlas_specificity", "atlas": atlas, "file": spec_parquet.name, "sha256": sha256_file(spec_parquet), "genes": len(keep_rows), "cells": len(cells)},
        ],
    }


def classify_curated_regulatory_status(status_text: str) -> str:
    low = (status_text or "").lower()
    if "investigational" in low:
        return "Investigational"
    if (
        "voluntary market withdrawal" in low
        or "all supplements withdrawn" in low
        or "authorization expired" in low
        or ("withdrawn" in low and "us approval" not in low and "us approved" not in low and "accelerated approval" not in low)
    ):
        return "Withdrawn"
    return "Approved"


def infer_curated_mechanism_mode(assessment: dict[str, Any]) -> str:
    conc = (assessment.get("conclusion") or {}).get("status", "")
    disease_genes = set(g.upper() for g in assessment.get("diseaseGenes", []))
    target_genes = set(g.upper() for g in assessment.get("therapeuticTargets", []))
    bypass = (assessment.get("cells") or {}).get("bypass") or []
    if not target_genes:
        return "non_gene_target"
    if conc == "indirect" or bool(bypass):
        if disease_genes and not target_genes.intersection(disease_genes):
            return "indirect_modifier_target"
        return "indirect_bypass_organ"
    if disease_genes and not target_genes.intersection(disease_genes):
        return "modifier_target"
    return "direct_target"


def build_tier_a_units(
    curated_path: Path,
    endpoint_path: Path,
    hpo_clinical: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Construct Tier A deduplicated units from curatedEvidence.json + endpointEvidence.json."""
    curated = json.loads(curated_path.read_text(encoding="utf-8"))
    endpoints = json.loads(endpoint_path.read_text(encoding="utf-8"))
    ep_by_assessment = {a["assessmentId"]: a for a in endpoints["assessments"]}

    raw_rows = []
    assessments_without_gene_target = []
    unmapped_endpoint_results = 0
    total_endpoint_results = 0

    for assessment in curated["assessments"]:
        aid = assessment["id"]
        therapy_name = assessment["therapyName"]
        disease_name = assessment["disease"]
        modality = assessment.get("modality", "")
        reg_text = (assessment.get("regulatory") or {}).get("status", "")
        reg_status = classify_curated_regulatory_status(reg_text)
        conc_status = (assessment.get("conclusion") or {}).get("status", "unknown")
        mech_mode = infer_curated_mechanism_mode(assessment)
        disease_genes = [g.strip().upper() for g in assessment.get("diseaseGenes", []) if g]
        target_genes = [g.strip().upper() for g in assessment.get("therapeuticTargets", []) if g]
        trials = assessment.get("trials", [])
        nct_ids = sorted({t["nctId"] for t in trials if t.get("nctId")})

        ep_rec = ep_by_assessment.get(aid, {})
        ep_results = ep_rec.get("endpointResults", [])
        total_endpoint_results += len(ep_results)

        if not target_genes:
            assessments_without_gene_target.append({
                "assessmentId": aid,
                "therapyName": therapy_name,
                "disease": disease_name,
                "diseaseGenes": disease_genes,
                "reason": "No gene-level therapeutic target (tissue/elemental/small-molecule non-gene intervention)",
            })
            continue

        # Collect endpoint-level rows first
        mapped_hpos_from_ep = set()
        for res in ep_results:
            h_id = normalize_hpo_id(res.get("hpoId"))
            if not h_id or h_id not in hpo_clinical:
                unmapped_endpoint_results += 1
                continue
            mapped_hpos_from_ep.add(h_id)
            raw_out = res.get("outcome", "unknown")
            mapped_out = CURATED_OUTCOME_MAP.get(raw_out, "Unknown")
            mapping_level = (
                "primary_endpoint_hpo"
                if res.get("mapping") in ("direct", "proxy")
                else "indication_hpo"
            )
            # Infer stop/trial status honestly from curated assessment metadata
            trial_status = "Completed" if reg_status in ("Approved", "Withdrawn") else "Active"
            stop_reason = "Not_Stopped"
            if raw_out == "harm" or "unfavorable benefit-risk" in reg_text.lower():
                trial_status = "Terminated"
                stop_reason = "Safety_Toxicity"
            elif reg_status == "Investigational" and raw_out == "null":
                trial_status = "Completed"
                stop_reason = "Not_Stopped"
            elif reg_status == "Withdrawn":
                stop_reason = "Commercial_Recruitment"

            max_phase = (
                "Approved" if reg_status == "Approved"
                else "Withdrawn" if reg_status == "Withdrawn"
                else "Phase 3" if "phase 3" in reg_text.lower() or "generation hd1" in reg_text.lower() or "illuminate" in reg_text.lower()
                else "Phase 1/2"
            )

            for tgt in target_genes:
                raw_rows.append({
                    "molecule_id": aid,
                    "molecule_name": therapy_name,
                    "target_gene_symbol": tgt,
                    "hpo_id": h_id,
                    "hpo_label": hpo_clinical[h_id]["label"],
                    "disease_name": disease_name,
                    "drug_type": modality,
                    "disease_genes": disease_genes,
                    "mechanism_mode": mech_mode,
                    "conclusion_status": conc_status,
                    "mapping_level": mapping_level,
                    "mapping_source": f"curated_{res.get('mapping', 'direct')}",
                    "regulatory_status": reg_status,
                    "max_phase": max_phase,
                    "trial_status": trial_status,
                    "stop_reason": stop_reason,
                    "has_stopped_trial": trial_status in ("Terminated", "Suspended", "Withdrawn") or reg_status == "Withdrawn",
                    "raw_stop_reasons": [stop_reason] if stop_reason != "Not_Stopped" else [],
                    "endpoint_outcome": mapped_out,
                    "raw_outcomes": [raw_out],
                    "endpoint_text": res.get("endpoint", ""),
                    "nct_ids": sorted({t.get("nctId") for t in res.get("trialRefs", []) if t.get("nctId")} or set(nct_ids)),
                    "report_id": res.get("id", aid),
                    "assessment_id": aid,
                })

        # Also include any curated phenotype not already covered by endpointResults
        for pheno in assessment.get("phenotypes", []):
            h_id = normalize_hpo_id(pheno.get("hpoId"))
            if not h_id or h_id not in hpo_clinical or h_id in mapped_hpos_from_ep:
                continue
            for tgt in target_genes:
                raw_rows.append({
                    "molecule_id": aid,
                    "molecule_name": therapy_name,
                    "target_gene_symbol": tgt,
                    "hpo_id": h_id,
                    "hpo_label": hpo_clinical[h_id]["label"],
                    "disease_name": disease_name,
                    "drug_type": modality,
                    "disease_genes": disease_genes,
                    "mechanism_mode": mech_mode,
                    "conclusion_status": conc_status,
                    "mapping_level": "indication_hpo",
                    "mapping_source": f"curated_indication_{pheno.get('mapping', 'direct')}",
                    "regulatory_status": reg_status,
                    "max_phase": "Approved" if reg_status == "Approved" else ("Withdrawn" if reg_status == "Withdrawn" else "Phase 1/2"),
                    "trial_status": "Completed" if reg_status in ("Approved", "Withdrawn") else "Active",
                    "stop_reason": "Commercial_Recruitment" if reg_status == "Withdrawn" else "Not_Stopped",
                    "has_stopped_trial": reg_status == "Withdrawn",
                    "raw_stop_reasons": ["Commercial_Recruitment"] if reg_status == "Withdrawn" else [],
                    "endpoint_outcome": "Unknown",
                    "raw_outcomes": ["unknown"],
                    "endpoint_text": pheno.get("endpoint", ""),
                    "nct_ids": nct_ids,
                    "report_id": f"{aid}-{h_id}",
                    "assessment_id": aid,
                })

    units = deduplicate_units(raw_rows)
    accounting = {
        "curatedAssessments": len(curated["assessments"]),
        "scopedEndpointResults": total_endpoint_results,
        "unmappedEndpointResults": unmapped_endpoint_results,
        "assessmentsWithoutGeneTarget": len(assessments_without_gene_target),
        "excludedNonGeneTargetAssessments": assessments_without_gene_target,
        "rawMappedRows": len(raw_rows),
        "deduplicatedUnits": len(units),
        "sources": [
            {"kind": "curated_evidence", "file": curated_path.name, "sha256": sha256_file(curated_path)},
            {"kind": "endpoint_evidence", "file": endpoint_path.name, "sha256": sha256_file(endpoint_path)},
        ],
    }
    return units, accounting


def deduplicate_units(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate raw clinical rows strictly to (molecule_id, target_gene_symbol, hpo_id).

    Aggregates separate outcome dimensions without collapsing to binary failed/nonfailed.
    """
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in raw_rows:
        key = (
            str(row["molecule_id"]).strip(),
            str(row["target_gene_symbol"]).strip().upper(),
            str(row["hpo_id"]).strip(),
        )
        grouped[key].append(row)

    units: list[dict[str, Any]] = []
    for (mol_id, tgt, hpo_id) in sorted(grouped.keys()):
        rows = grouped[(mol_id, tgt, hpo_id)]
        first = rows[0]

        reg_statuses = {r["regulatory_status"] for r in rows}
        if "Withdrawn" in reg_statuses:
            reg_status = "Withdrawn"
        elif "Approved" in reg_statuses:
            reg_status = "Approved"
        else:
            reg_status = "Investigational"

        # Max clinical phase (highest stage rank)
        best_stage_rank = -1
        max_phase = "Unknown"
        for r in rows:
            phase = r.get("max_phase", "Unknown")
            stage_key = r.get("raw_stage")
            rank = STAGE_RANK.get(stage_key, -1) if stage_key else {
                "Approved": 10, "Pre-approval": 9, "Phase 4": 8, "Phase 3": 7,
                "Phase 2/3": 6, "Phase 2": 5, "Phase 1/2": 4, "Phase 1": 3,
                "Early Phase 1": 2, "Preclinical/IND": 1, "Withdrawn": 0, "Unknown": 0,
            }.get(phase, 0)
            if rank > best_stage_rank:
                best_stage_rank = rank
                max_phase = phase

        # Trial status summary (preserving hasStoppedTrial independently)
        trial_statuses = [r.get("trial_status", "Unknown") for r in rows]
        trial_status = max(trial_statuses, key=lambda s: TRIAL_STATUS_PRECEDENCE.get(s, 0))
        has_stopped = any(bool(r.get("has_stopped_trial")) for r in rows)

        # Stop reason category (independent of earlier completed trials)
        stop_reasons = [r.get("stop_reason", "Not_Stopped") for r in rows]
        stop_reason = max(stop_reasons, key=lambda s: STOP_REASON_PRECEDENCE.get(s, 0))
        if has_stopped and stop_reason == "Not_Stopped":
            stop_reason = "Unknown"

        raw_stop_set = sorted({sr for r in rows for sr in r.get("raw_stop_reasons", []) if sr})

        # Endpoint outcome (strictly separate from programme status)
        ep_outcomes = [r.get("endpoint_outcome", "Unknown") for r in rows]
        ep_outcome = max(ep_outcomes, key=lambda s: ENDPOINT_OUTCOME_PRECEDENCE.get(s, 0))
        raw_out_set = sorted({o for r in rows for o in r.get("raw_outcomes", []) if o})

        mapping_levels = {r.get("mapping_level", "indication_hpo") for r in rows}
        mapping_level = "primary_endpoint_hpo" if "primary_endpoint_hpo" in mapping_levels else "indication_hpo"
        mapping_sources = sorted({r.get("mapping_source", "unknown") for r in rows})

        report_ids = {r.get("report_id") for r in rows if r.get("report_id")}
        nct_ids = sorted({n for r in rows for n in r.get("nct_ids", []) if n})
        disease_ids = sorted({d for r in rows for d in r.get("disease_ids", []) if d})
        disease_names = sorted({r.get("disease_name") for r in rows if r.get("disease_name")})

        unit = {
            "moleculeId": mol_id,
            "moleculeName": first.get("molecule_name") or mol_id,
            "targetGene": tgt,
            "hpoId": hpo_id,
            "hpoLabel": first.get("hpo_label") or hpo_id,
            "drugType": first.get("drug_type") or "Unknown",
            "diseaseName": disease_names[0] if disease_names else "",
            "diseaseIds": disease_ids[:5],
            "mappingLevel": mapping_level,
            "mappingSources": mapping_sources,
            "regulatoryStatus": reg_status,
            "maxPhase": max_phase,
            "trialStatus": trial_status,
            "stopReasonCategory": stop_reason,
            "hasStoppedTrial": has_stopped,
            "rawStopReasons": raw_stop_set,
            "endpointOutcome": ep_outcome,
            "rawOutcomes": raw_out_set,
            "reportCount": len(report_ids) if report_ids else len(rows),
            "trialCount": len(nct_ids),
            "nctIds": nct_ids[:5],
        }
        if first.get("assessment_id"):
            unit["assessmentId"] = first["assessment_id"]
            unit["diseaseGenes"] = first.get("disease_genes", [])
            unit["mechanismMode"] = first.get("mechanism_mode", "direct_target")
            unit["conclusionStatus"] = first.get("conclusion_status", "unknown")
            unit["endpointText"] = first.get("endpoint_text", "")
        units.append(unit)

    return units


def build_tier_b_units(
    ot_dir: Path,
    hpo_clinical: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Construct Tier B-Direct and Tier B-Expanded from Open Targets 26.12 parquets."""
    import pyarrow.parquet as pq

    # 1. Target ENSG -> approvedSymbol
    tgt_tbl = pq.read_table(ot_dir / "target.parquet", columns=["id", "approvedSymbol"])
    target_symbol = {
        tid: str(sym).strip().upper()
        for tid, sym in zip(tgt_tbl["id"].to_pylist(), tgt_tbl["approvedSymbol"].to_pylist())
        if tid and sym
    }

    # 2. Molecule canonical parentId, name, drugType
    mol_tbl = pq.read_table(
        ot_dir / "drug_molecule.parquet",
        columns=["id", "parentId", "name", "drugType"],
    )
    mol_info: dict[str, tuple[str, str, str]] = {}
    for mid, pid, name, dtype in zip(
        mol_tbl["id"].to_pylist(),
        mol_tbl["parentId"].to_pylist(),
        mol_tbl["name"].to_pylist(),
        mol_tbl["drugType"].to_pylist(),
    ):
        canon = pid if pid else mid
        mol_info[mid] = (canon, name or mid, dtype or "Unknown")

    # Resolve canonical name/type for parent IDs
    canon_meta = {}
    for mid, (canon, name, dtype) in mol_info.items():
        if mid == canon or canon not in canon_meta:
            canon_meta[canon] = (name, dtype)

    # 3. Disease -> direct HPO xrefs and name
    dis_tbl = pq.read_table(ot_dir / "disease.parquet", columns=["id", "name", "dbXRefs"])
    disease_name_map: dict[str, str] = {}
    disease_xref_hpos: dict[str, list[str]] = {}
    for did, dname, xrefs in zip(
        dis_tbl["id"].to_pylist(),
        dis_tbl["name"].to_pylist(),
        dis_tbl["dbXRefs"].to_pylist(),
    ):
        disease_name_map[did] = dname or did
        if xrefs:
            hits = []
            for xr in xrefs:
                h = normalize_hpo_id(xr)
                if h and h in hpo_clinical:
                    hits.append(h)
            if hits:
                disease_xref_hpos[did] = sorted(set(hits))

    # 4. Disease -> phenotype HPOs (for Tier B-Expanded sensitivity)
    dp_tbl = pq.read_table(ot_dir / "disease_phenotype.parquet", columns=["disease", "phenotype"])
    disease_pheno_hpos: dict[str, set[str]] = defaultdict(set)
    for did, pheno in zip(dp_tbl["disease"].to_pylist(), dp_tbl["phenotype"].to_pylist()):
        h = normalize_hpo_id(pheno)
        if h and h in hpo_clinical:
            disease_pheno_hpos[did].add(h)

    # 5. Clinical reports -> trialOverallStatus, trialStopReasonCategories, clinicalStage, url/NCT
    cr_tbl = pq.read_table(
        ot_dir / "clinical_report.parquet",
        columns=["id", "clinicalStage", "trialOverallStatus", "trialStopReasonCategories", "source"],
    )
    report_meta: dict[str, tuple[str, str, list[str], str]] = {}
    for rid, cstage, tstat, sreasons, src in zip(
        cr_tbl["id"].to_pylist(),
        cr_tbl["clinicalStage"].to_pylist(),
        cr_tbl["trialOverallStatus"].to_pylist(),
        cr_tbl["trialStopReasonCategories"].to_pylist(),
        cr_tbl["source"].to_pylist(),
    ):
        report_meta[rid] = (
            cstage or "UNKNOWN",
            tstat or "UNKNOWN",
            list(sreasons) if sreasons else [],
            src or "",
        )

    # 6. Evidence clinical precedence
    ecp_tbl = pq.read_table(
        ot_dir / "evidence_clinical_precedence.parquet",
        columns=[
            "targetId",
            "drugId",
            "diseaseId",
            "clinicalReportId",
            "clinicalStage",
            "trialStopReasonCategories",
        ],
    )

    direct_rows: list[dict[str, Any]] = []
    expanded_rows: list[dict[str, Any]] = []
    total_ecp_rows = ecp_tbl.num_rows
    mapped_direct_ecp_rows = 0
    mapped_expanded_ecp_rows = 0
    direct_clusters: set[tuple[str, str, str]] = set()
    expanded_clusters: set[tuple[str, str, str]] = set()

    for tid, did_drug, disease_id, report_id, cstage, ecp_stops in zip(
        ecp_tbl["targetId"].to_pylist(),
        ecp_tbl["drugId"].to_pylist(),
        ecp_tbl["diseaseId"].to_pylist(),
        ecp_tbl["clinicalReportId"].to_pylist(),
        ecp_tbl["clinicalStage"].to_pylist(),
        ecp_tbl["trialStopReasonCategories"].to_pylist(),
    ):
        if not tid or not did_drug or not disease_id:
            continue
        sym = target_symbol.get(tid)
        if not sym:
            continue
        canon_mol, _, _ = mol_info.get(did_drug, (did_drug, did_drug, "Unknown"))
        mol_name, drug_type = canon_meta.get(canon_mol, (canon_mol, "Unknown"))

        # Resolve clinical status fields (strictly separate!)
        rep_stage, rep_trial_stat, rep_stops, _ = report_meta.get(
            report_id, (cstage or "UNKNOWN", "UNKNOWN", [], "")
        )
        stage = cstage or rep_stage or "UNKNOWN"
        if stage == "WITHDRAWAL" or rep_stage == "WITHDRAWAL":
            reg_status = "Withdrawn"
        elif stage == "APPROVAL" or rep_stage == "APPROVAL":
            reg_status = "Approved"
        else:
            reg_status = "Investigational"

        max_phase = STAGE_LABEL.get(stage, "Unknown")
        trial_status = TRIAL_STATUS_MAP.get(rep_trial_stat, "Unknown")
        stops_combined = list(ecp_stops or []) + list(rep_stops or [])
        has_stopped = (
            trial_status in ("Terminated", "Suspended", "Withdrawn")
            or reg_status == "Withdrawn"
            or bool(stops_combined)
        )
        if stops_combined:
            mapped_stops = [STOP_REASON_MAP.get(s, "Unknown") for s in stops_combined]
            stop_reason = max(mapped_stops, key=lambda s: STOP_REASON_PRECEDENCE.get(s, 0))
        elif has_stopped:
            stop_reason = "Unknown"
        else:
            stop_reason = "Not_Stopped"

        nct_list = [report_id] if isinstance(report_id, str) and re.fullmatch(r"NCT\d{8}", report_id) else []

        # Status-blind indication -> HPO mapping
        direct_hpo = normalize_hpo_id(disease_id)
        if direct_hpo and direct_hpo in hpo_clinical:
            direct_targets = [(direct_hpo, "direct_hpo_id")]
        elif disease_id in disease_xref_hpos:
            direct_targets = [(h, "disease_dbxref_hpo") for h in disease_xref_hpos[disease_id]]
        else:
            direct_targets = []

        if direct_targets:
            mapped_direct_ecp_rows += 1
            direct_clusters.add((canon_mol, sym, disease_id))
            for h_id, m_src in direct_targets:
                row = {
                    "molecule_id": canon_mol,
                    "molecule_name": mol_name,
                    "target_gene_symbol": sym,
                    "hpo_id": h_id,
                    "hpo_label": hpo_clinical[h_id]["label"],
                    "disease_name": disease_name_map.get(disease_id, hpo_clinical[h_id]["label"]),
                    "disease_ids": [disease_id],
                    "drug_type": drug_type,
                    "mapping_level": "indication_hpo",
                    "mapping_source": m_src,
                    "regulatory_status": reg_status,
                    "raw_stage": stage,
                    "max_phase": max_phase,
                    "trial_status": trial_status,
                    "stop_reason": stop_reason,
                    "has_stopped_trial": has_stopped,
                    "raw_stop_reasons": sorted(set(stops_combined)),
                    "endpoint_outcome": "Unknown",
                    "raw_outcomes": [],
                    "nct_ids": nct_list,
                    "report_id": report_id or f"{canon_mol}:{disease_id}",
                }
                direct_rows.append(row)
                expanded_rows.append(row)
                expanded_clusters.add((canon_mol, sym, disease_id))
            mapped_expanded_ecp_rows += 1
        elif disease_id in disease_pheno_hpos:
            mapped_expanded_ecp_rows += 1
            expanded_clusters.add((canon_mol, sym, disease_id))
            for h_id in disease_pheno_hpos[disease_id]:
                expanded_rows.append({
                    "molecule_id": canon_mol,
                    "molecule_name": mol_name,
                    "target_gene_symbol": sym,
                    "hpo_id": h_id,
                    "hpo_label": hpo_clinical[h_id]["label"],
                    "disease_name": disease_name_map.get(disease_id, disease_id),
                    "disease_ids": [disease_id],
                    "drug_type": drug_type,
                    "mapping_level": "indication_hpo",
                    "mapping_source": "disease_phenotype_hpo",
                    "regulatory_status": reg_status,
                    "raw_stage": stage,
                    "max_phase": max_phase,
                    "trial_status": trial_status,
                    "stop_reason": stop_reason,
                    "has_stopped_trial": has_stopped,
                    "raw_stop_reasons": sorted(set(stops_combined)),
                    "endpoint_outcome": "Unknown",
                    "raw_outcomes": [],
                    "nct_ids": nct_list,
                    "report_id": report_id or f"{canon_mol}:{disease_id}",
                })

    direct_units = deduplicate_units(direct_rows)
    expanded_units = deduplicate_units(expanded_rows)

    ot_files = [
        "evidence_clinical_precedence.parquet",
        "clinical_report.parquet",
        "drug_molecule.parquet",
        "target.parquet",
        "disease.parquet",
        "disease_phenotype.parquet",
    ]
    accounting = {
        "openTargetsRelease": "26.12",
        "totalClinicalPrecedenceRows": total_ecp_rows,
        "directMappedPrecedenceRows": mapped_direct_ecp_rows,
        "expandedMappedPrecedenceRows": mapped_expanded_ecp_rows,
        "directUniqueMoleculeTargetDiseaseClusters": len(direct_clusters),
        "expandedUniqueMoleculeTargetDiseaseClusters": len(expanded_clusters),
        "directDeduplicatedUnits": len(direct_units),
        "expandedDeduplicatedUnits": len(expanded_units),
        "sources": [
            {"kind": "opentargets_26_12", "file": fn, "sha256": sha256_file(ot_dir / fn)}
            for fn in ot_files
        ],
    }
    return direct_units, expanded_units, accounting


def strip_outcomes(units: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Strip all clinical outcome/status fields prior to predictor construction."""
    return [
        {
            "moleculeId": u["moleculeId"],
            "targetGene": u["targetGene"],
            "hpoId": u["hpoId"],
        }
        for u in units
    ]


def build_status_blind_predictor(
    blind_units: list[dict[str, str]],
    atlas_data: dict[str, Any],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compute status-blind predictor features strictly from (moleculeId, targetGene, hpoId).

    Raises ValueError if any clinical outcome or status column is present in blind_units.
    """
    for item in blind_units:
        forbidden = OUTCOME_COLUMNS.intersection(item.keys())
        if forbidden:
            raise ValueError(f"Status-blindness violation: outcome columns present in predictor input: {sorted(forbidden)}")

    gene_to_idx = atlas_data["geneToIdx"]
    rank_pct = atlas_data["rankPct"]
    top10_mat = atlas_data["top10Mat"]
    hpo_pos = atlas_data["hpoPositiveCells"]
    hpo_top = atlas_data["hpoTopCell"]
    tested_hpos = atlas_data["testedHpos"]

    results: list[dict[str, Any]] = []
    for item in blind_units:
        tgt = item["targetGene"].upper()
        hpo_id = item["hpoId"]
        g_idx = gene_to_idx.get(tgt)
        in_atlas = g_idx is not None
        is_disease_gene = tgt in p2g_map.get(hpo_id, set())

        if not in_atlas:
            circ_class = "unmatched_target"
        elif is_disease_gene:
            circ_class = "circular_disease_gene"
        else:
            circ_class = "non_circular"

        pos_cells = hpo_pos.get(hpo_id)
        has_pos_cells = pos_cells is not None and len(pos_cells) > 0
        hpo_tested = hpo_id in tested_hpos

        mean_pct: float | None = None
        top_cell_name: str | None = None
        top_cell_q: float | None = None
        top_cell_pct: float | None = None
        top_cell_top10: bool | None = None
        set_top10_frac: float | None = None
        pos_count = int(len(pos_cells)) if has_pos_cells else 0

        if has_pos_cells:
            top_c_idx, top_cell_name, top_cell_q = hpo_top[hpo_id]
            if in_atlas:
                mean_pct = float(rank_pct[g_idx, pos_cells].mean())
                top_cell_pct = float(rank_pct[g_idx, top_c_idx])
                top_cell_top10 = bool(top10_mat[g_idx, top_c_idx] >= 0.5)
                set_top10_frac = float(top10_mat[g_idx, pos_cells].mean())

        term_meta = hpo_clinical.get(hpo_id, {})
        results.append({
            "moleculeId": item["moleculeId"],
            "targetGene": tgt,
            "hpoId": hpo_id,
            "inAtlas": in_atlas,
            "hpoTestedInAtlas": hpo_tested,
            "hasPositiveCells": has_pos_cells,
            "evaluated": bool(in_atlas and has_pos_cells),
            "circularityClass": circ_class,
            "positiveCellCount": pos_count,
            "topCell": top_cell_name,
            "topCellQ": top_cell_q,
            "meanSpecificityPct": mean_pct,
            "topCellSpecificityPct": top_cell_pct,
            "topCellTopDecile": top_cell_top10,
            "setTopDecileFraction": set_top10_frac,
            "hpoBranchId": term_meta.get("branchId", "HP:0000118"),
            "hpoBranchLabel": term_meta.get("branchLabel", "Phenotypic abnormality"),
        })

    return results


def verify_status_blindness_invariance(
    units: list[dict[str, Any]],
    atlas_data: dict[str, Any],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
    seed: int = 20261215,
) -> dict[str, Any]:
    """Assert that permuting/inverting all outcome columns leaves predictor outputs bit-for-bit identical."""
    rng = np.random.default_rng(seed)
    pred_original = build_status_blind_predictor(strip_outcomes(units), atlas_data, p2g_map, hpo_clinical)

    if len(units) > 1:
        perm = rng.permutation(len(units))
    else:
        perm = np.arange(len(units))

    perturbed = []
    reg_flip = {"Approved": "Withdrawn", "Withdrawn": "Investigational", "Investigational": "Approved"}
    for i, u in enumerate(units):
        copy_u = dict(u)
        j = int(perm[i])
        copy_u["regulatoryStatus"] = reg_flip.get(units[j]["regulatoryStatus"], "Withdrawn")
        copy_u["trialStatus"] = units[j]["trialStatus"]
        copy_u["stopReasonCategory"] = "Efficacy_Futility" if u["stopReasonCategory"] == "Not_Stopped" else "Not_Stopped"
        copy_u["endpointOutcome"] = "Harmful" if u["endpointOutcome"] == "Positive" else "Positive"
        copy_u["maxPhase"] = "Phase 1"
        perturbed.append(copy_u)

    pred_perturbed = build_status_blind_predictor(strip_outcomes(perturbed), atlas_data, p2g_map, hpo_clinical)
    if pred_original != pred_perturbed:
        raise AssertionError("Status-blindness invariance FAILED: predictor outputs changed under outcome perturbation!")

    return {
        "verified": True,
        "testedUnits": len(units),
        "atlas": atlas_data["atlas"],
        "method": "Permuted and inverted regulatoryStatus, maxPhase, trialStatus, stopReasonCategory, and endpointOutcome; asserted exact equality of predictor outputs.",
    }


def _odds_ratio(a: float, b: float, c: float, d: float) -> float:
    if a <= 0 or b <= 0 or c <= 0 or d <= 0:
        a, b, c, d = a + 0.5, b + 0.5, c + 0.5, d + 0.5
    return float((a * d) / (b * c))


def _hist_summary(values: np.ndarray, n_bins: int = 24) -> dict[str, Any]:
    counts, edges = np.histogram(values, bins=n_bins)
    return {
        "mean": round(float(np.mean(values)), 6),
        "sd": round(float(np.std(values, ddof=1)) if len(values) > 1 else 0.0, 6),
        "q025": round(float(np.quantile(values, 0.025)), 6),
        "q500": round(float(np.quantile(values, 0.500)), 6),
        "q975": round(float(np.quantile(values, 0.975)), 6),
        "binEdges": [round(float(x), 5) for x in edges],
        "binCounts": [int(x) for x in counts],
    }


def evaluate_stratum(
    scored_units: list[dict[str, Any]],
    atlas_data: dict[str, Any],
    n_perms: int = 1000,
    seed_hub: int = 20261215,
    seed_branch: int = 20261216,
    seed_boot: int = 20261217,
    min_eval_for_perms: int = 5,
    include_histograms: bool = True,
) -> dict[str, Any]:
    """Compute primary & secondary statistics + hubness-matched & branch-swap permutation nulls."""
    circ_counts = Counter(u["circularityClass"] for u in scored_units)
    total = len(scored_units)
    unmatched = circ_counts["unmatched_target"]
    in_atlas = total - unmatched
    evaluated = [u for u in scored_units if u["evaluated"]]
    n_eval = len(evaluated)
    no_sig_cells = in_atlas - n_eval

    summary: dict[str, Any] = {
        "denominators": {
            "totalUnits": total,
            "unmatchedTargetUnits": unmatched,
            "inAtlasUnits": in_atlas,
            "noSignificantCellsUnits": no_sig_cells,
            "evaluatedUnits": n_eval,
            "uniqueMolecules": len({u["moleculeId"] for u in evaluated}),
            "uniqueTargets": len({u["targetGene"] for u in evaluated}),
            "uniqueHpos": len({u["hpoId"] for u in evaluated}),
            "circularityCounts": {
                "non_circular": circ_counts["non_circular"],
                "circular_disease_gene": circ_counts["circular_disease_gene"],
                "unmatched_target": circ_counts["unmatched_target"],
            },
        },
        "observed": None,
        "hubnessNull": None,
        "branchSwapNull": None,
        "nPermutations": n_perms,
    }

    if n_eval == 0:
        return summary

    obs_scores = np.array([u["meanSpecificityPct"] for u in evaluated], dtype=np.float64)
    obs_top_hits = np.array([1.0 if u["topCellTopDecile"] else 0.0 for u in evaluated], dtype=np.float64)
    obs_set_top10 = np.array([u["setTopDecileFraction"] for u in evaluated], dtype=np.float64)

    obs_mean = float(obs_scores.mean())
    obs_median = float(np.median(obs_scores))
    obs_top_rate = float(obs_top_hits.mean())
    obs_set_top10_rate = float(obs_set_top10.mean())

    # Gene-clustered bootstrap 95% CI on observed mean and top-decile rate
    gene_groups: dict[str, list[int]] = defaultdict(list)
    for idx, u in enumerate(evaluated):
        gene_groups[u["targetGene"]].append(idx)
    gene_keys = sorted(gene_groups.keys())
    g_count = len(gene_keys)
    g_sum_s = np.array([obs_scores[gene_groups[g]].sum() for g in gene_keys], dtype=np.float64)
    g_sum_h = np.array([obs_top_hits[gene_groups[g]].sum() for g in gene_keys], dtype=np.float64)
    g_sum_f = np.array([obs_set_top10[gene_groups[g]].sum() for g in gene_keys], dtype=np.float64)
    g_n = np.array([len(gene_groups[g]) for g in gene_keys], dtype=np.float64)

    rng_boot = np.random.default_rng(seed_boot)
    boot_n_reps = 1000
    if g_count >= 2:
        draws = rng_boot.integers(0, g_count, size=(boot_n_reps, g_count))
        denom_b = g_n[draws].sum(axis=1)
        boot_means = g_sum_s[draws].sum(axis=1) / denom_b
        boot_top_rates = g_sum_h[draws].sum(axis=1) / denom_b
        boot_set_rates = g_sum_f[draws].sum(axis=1) / denom_b
        mean_ci = [round(float(np.quantile(boot_means, 0.025)), 6), round(float(np.quantile(boot_means, 0.975)), 6)]
        top_ci = [round(float(np.quantile(boot_top_rates, 0.025)), 6), round(float(np.quantile(boot_top_rates, 0.975)), 6)]
    else:
        boot_means = np.full(boot_n_reps, obs_mean)
        boot_top_rates = np.full(boot_n_reps, obs_top_rate)
        boot_set_rates = np.full(boot_n_reps, obs_set_top10_rate)
        mean_ci = [round(obs_mean, 6), round(obs_mean, 6)]
        top_ci = [round(obs_top_rate, 6), round(obs_top_rate, 6)]

    summary["observed"] = {
        "meanSpecificityPct": round(obs_mean, 6),
        "medianSpecificityPct": round(obs_median, 6),
        "meanSpecificityCi95": mean_ci,
        "shiftVsUniform05": round(obs_mean - 0.5, 6),
        "topCellTopDecileRate": round(obs_top_rate, 6),
        "topCellTopDecileCount": int(obs_top_hits.sum()),
        "topCellTopDecileCi95": top_ci,
        "setTopDecileRate": round(obs_set_top10_rate, 6),
    }

    if n_eval < min_eval_for_perms:
        return summary

    # Aggregate by unique HPO for exact vectorized permutations (preserving HPO cluster correlation!)
    rank_pct = atlas_data["rankPct"]
    top10_mat = atlas_data["top10Mat"]
    gene_to_idx = atlas_data["geneToIdx"]
    hpo_pos = atlas_data["hpoPositiveCells"]
    hpo_top = atlas_data["hpoTopCell"]
    hub_strata = atlas_data["hubnessStrata"]
    stratum_cells = atlas_data["stratumCells"]
    branch_pools = atlas_data["branchPools"]
    n_cells = len(atlas_data["cells"])

    hpo_to_u_idx: dict[str, list[int]] = defaultdict(list)
    for idx, u in enumerate(evaluated):
        hpo_to_u_idx[u["hpoId"]].append(idx)
    uniq_hpos = sorted(hpo_to_u_idx.keys())
    k_hpos = len(uniq_hpos)

    # W[k, c] = sum_{u in HPO k} rank_pct[gene_u, c]
    W = np.zeros((k_hpos, n_cells), dtype=np.float64)
    W_top10 = np.zeros((k_hpos, n_cells), dtype=np.float64)
    hpo_set_sizes = np.zeros(k_hpos, dtype=np.int32)
    hpo_stratum_counts: list[list[tuple[int, int]]] = []
    hpo_top_stratum = np.zeros(k_hpos, dtype=np.int32)

    for k, h_id in enumerate(uniq_hpos):
        g_indices = np.array([gene_to_idx[evaluated[i]["targetGene"]] for i in hpo_to_u_idx[h_id]], dtype=np.int32)
        W[k] = rank_pct[g_indices].sum(axis=0)
        W_top10[k] = top10_mat[g_indices].sum(axis=0)
        c_arr = hpo_pos[h_id]
        hpo_set_sizes[k] = len(c_arr)
        s_cnt = Counter(int(hub_strata[c]) for c in c_arr)
        hpo_stratum_counts.append(sorted(s_cnt.items()))
        top_c_idx = hpo_top[h_id][0]
        hpo_top_stratum[k] = int(hub_strata[top_c_idx])

    # --- NULL (a): Hubness-matched random cell sets of exact size |C_t| ---
    rng_hub = np.random.default_rng(seed_hub)
    hub_perm_means = np.zeros(n_perms, dtype=np.float64)
    hub_perm_top = np.zeros(n_perms, dtype=np.float64)
    hub_perm_set_top10 = np.zeros(n_perms, dtype=np.float64)

    # Group HPOs by identical (stratum_counts) signature to minimize overhead? Even per-k loop is tiny!
    for k in range(k_hpos):
        inv_size = 1.0 / float(hpo_set_sizes[k])
        wk = W[k]
        wtk = W_top10[k]
        for s_id, cnt in hpo_stratum_counts[k]:
            pool = stratum_cells[s_id]
            pool_len = len(pool)
            if cnt == pool_len:
                hub_perm_means += wk[pool].sum() * inv_size
                hub_perm_set_top10 += wtk[pool].sum() * inv_size
            elif cnt == 1:
                picks = pool[rng_hub.integers(0, pool_len, size=n_perms)]
                hub_perm_means += wk[picks] * inv_size
                hub_perm_set_top10 += wtk[picks] * inv_size
            else:
                # Vectorized without-replacement sampling via random keys argpartition
                keys = rng_hub.random((n_perms, pool_len))
                chosen_pos = np.argpartition(keys, cnt - 1, axis=1)[:, :cnt]
                chosen_cells = pool[chosen_pos]
                hub_perm_means += wk[chosen_cells].sum(axis=1) * inv_size
                hub_perm_set_top10 += wtk[chosen_cells].sum(axis=1) * inv_size
        top_pool = stratum_cells[int(hpo_top_stratum[k])]
        top_picks = top_pool[rng_hub.integers(0, len(top_pool), size=n_perms)]
        hub_perm_top += wtk[top_picks]

    hub_perm_means /= float(n_eval)
    hub_perm_top /= float(n_eval)
    hub_perm_set_top10 /= float(n_eval)

    # --- NULL (b): Within-HPO-branch label-swap permutation null ---
    rng_branch = np.random.default_rng(seed_branch)
    branch_perm_means = np.zeros(n_perms, dtype=np.float64)
    branch_perm_top = np.zeros(n_perms, dtype=np.float64)
    branch_perm_set_top10 = np.zeros(n_perms, dtype=np.float64)

    hpos_by_branch: dict[str, list[int]] = defaultdict(list)
    for k, h_id in enumerate(uniq_hpos):
        b_id = evaluated[hpo_to_u_idx[h_id][0]]["hpoBranchId"]
        hpos_by_branch[b_id].append(k)

    all_pos_hpos = sorted(hpo_pos.keys())
    for b_id, k_list in hpos_by_branch.items():
        pool_hpos = branch_pools.get(b_id, [])
        if len(pool_hpos) < len(k_list):
            pool_hpos = all_pos_hpos
        p_len = len(pool_hpos)
        k_len = len(k_list)

        # Build indicator matrix C_pool (p_len x n_cells) and top-cell index array
        c_pool = np.zeros((p_len, n_cells), dtype=np.float64)
        top_pool_idx = np.zeros(p_len, dtype=np.int32)
        for p_i, ph_id in enumerate(pool_hpos):
            cells_p = hpo_pos[ph_id]
            c_pool[p_i, cells_p] = 1.0 / float(len(cells_p))
            top_pool_idx[p_i] = hpo_top[ph_id][0]

        wb = W[k_list]           # (k_len, n_cells)
        wtb = W_top10[k_list]    # (k_len, n_cells)
        score_mat = wb @ c_pool.T          # (k_len, p_len)
        set_top10_mat = wtb @ c_pool.T     # (k_len, p_len)
        top_cell_mat = wtb[:, top_pool_idx]  # (k_len, p_len)

        row_idx = np.arange(k_len)
        for b in range(n_perms):
            sampled = rng_branch.choice(p_len, size=k_len, replace=False)
            branch_perm_means[b] += score_mat[row_idx, sampled].sum()
            branch_perm_set_top10[b] += set_top10_mat[row_idx, sampled].sum()
            branch_perm_top[b] += top_cell_mat[row_idx, sampled].sum()

    branch_perm_means /= float(n_eval)
    branch_perm_top /= float(n_eval)
    branch_perm_set_top10 /= float(n_eval)

    def summarize_null(perm_means: np.ndarray, perm_top: np.ndarray, perm_set_top10: np.ndarray) -> dict[str, Any]:
        null_mean = float(perm_means.mean())
        shift = obs_mean - null_mean
        p_enrich = float((1 + np.sum(perm_means >= obs_mean)) / (1 + n_perms))
        p_two = float((1 + np.sum(np.abs(perm_means - null_mean) >= abs(shift))) / (1 + n_perms))
        # Shift 95% CI from gene-clustered bootstrap minus permutation null mean
        shift_boot = boot_means - null_mean
        shift_ci = [round(float(np.quantile(shift_boot, 0.025)), 6), round(float(np.quantile(shift_boot, 0.975)), 6)]

        # Top-decile enrichment OR (top-cell)
        null_top_rate = float(perm_top.mean())
        a = obs_top_rate * n_eval
        b_cnt = (1.0 - obs_top_rate) * n_eval
        c_cnt = null_top_rate * n_eval
        d_cnt = (1.0 - null_top_rate) * n_eval
        or_top = _odds_ratio(a, b_cnt, c_cnt, d_cnt)
        # Bootstrap CI for OR (paired across gene-clustered bootstrap & permutation draws)
        or_draws = np.array([
            _odds_ratio(
                boot_top_rates[i] * n_eval,
                (1.0 - boot_top_rates[i]) * n_eval,
                perm_top[i % n_perms] * n_eval,
                (1.0 - perm_top[i % n_perms]) * n_eval,
            )
            for i in range(boot_n_reps)
        ])
        or_top_ci = [round(float(np.quantile(or_draws, 0.025)), 4), round(float(np.quantile(or_draws, 0.975)), 4)]
        p_or_top = float((1 + np.sum(perm_top >= obs_top_rate)) / (1 + n_perms))

        # Set-level top-decile enrichment OR
        null_set_rate = float(perm_set_top10.mean())
        or_set = _odds_ratio(
            obs_set_top10_rate * n_eval,
            (1.0 - obs_set_top10_rate) * n_eval,
            null_set_rate * n_eval,
            (1.0 - null_set_rate) * n_eval,
        )
        or_set_draws = np.array([
            _odds_ratio(
                boot_set_rates[i] * n_eval,
                (1.0 - boot_set_rates[i]) * n_eval,
                perm_set_top10[i % n_perms] * n_eval,
                (1.0 - perm_set_top10[i % n_perms]) * n_eval,
            )
            for i in range(boot_n_reps)
        ])
        or_set_ci = [round(float(np.quantile(or_set_draws, 0.025)), 4), round(float(np.quantile(or_set_draws, 0.975)), 4)]
        p_or_set = float((1 + np.sum(perm_set_top10 >= obs_set_top10_rate)) / (1 + n_perms))

        out = {
            "nullMeanSpecificityPct": round(null_mean, 6),
            "meanShift": round(shift, 6),
            "meanShiftCi95": shift_ci,
            "pEnrich": round(p_enrich, 6),
            "pTwoSided": round(p_two, 6),
            "nullTopCellTopDecileRate": round(null_top_rate, 6),
            "topCellTopDecileOR": round(or_top, 4),
            "topCellTopDecileORCi95": or_top_ci,
            "topCellTopDecileP": round(p_or_top, 6),
            "nullSetTopDecileRate": round(null_set_rate, 6),
            "setTopDecileOR": round(or_set, 4),
            "setTopDecileORCi95": or_set_ci,
            "setTopDecileP": round(p_or_set, 6),
        }
        if include_histograms:
            out["distribution"] = _hist_summary(perm_means)
        return out

    summary["hubnessNull"] = summarize_null(hub_perm_means, hub_perm_top, hub_perm_set_top10)
    summary["branchSwapNull"] = summarize_null(branch_perm_means, branch_perm_top, branch_perm_set_top10)
    return summary


def apply_bh_fdr(p_values: list[float | None]) -> list[float | None]:
    """Benjamini-Hochberg FDR adjustment preserving None slots."""
    valid = [(i, p) for i, p in enumerate(p_values) if p is not None and math.isfinite(p)]
    m = len(valid)
    result: list[float | None] = [None] * len(p_values)
    if m == 0:
        return result
    valid.sort(key=lambda x: x[1])
    q_vals = [0.0] * m
    running_min = 1.0
    for rank_rev in range(m - 1, -1, -1):
        rank = rank_rev + 1
        p = valid[rank_rev][1]
        val = min(running_min, p * m / rank)
        running_min = val
        q_vals[rank_rev] = round(min(1.0, val), 6)
    for (orig_idx, _), q in zip(valid, q_vals):
        result[orig_idx] = q
    return result


def attach_fdr_to_strata(strata_dict: dict[str, dict[str, Any]]) -> None:
    keys = list(strata_dict.keys())
    for null_key in ("hubnessNull", "branchSwapNull"):
        p_list = [
            strata_dict[k][null_key]["pEnrich"]
            if strata_dict[k].get(null_key) is not None
            else None
            for k in keys
        ]
        q_list = apply_bh_fdr(p_list)
        for k, q_val in zip(keys, q_list):
            if strata_dict[k].get(null_key) is not None:
                strata_dict[k][null_key]["qBh"] = q_val


def evaluate_cohort_strata_batched(
    strata_tasks: list[tuple[str, str, str | None, str | None, list[dict[str, Any]], bool]],
    atlas_data: dict[str, Any],
    n_perms: int = 1000,
    seed_hub: int = 20261215,
    seed_branch: int = 20261216,
    seed_boot: int = 20261217,
    min_eval_for_perms: int = 5,
) -> list[dict[str, Any]]:
    """Exact cohort-batched evaluator for large atlases (e.g. 1,226-population CellWeaver_scBaseCount).

    Draws each unique HPO's hubness-matched cell set C_t^(b) and each organ branch's
    without-replacement HPO swap mapping once per replicate b in 0..n_perms-1, then
    accumulates exact sums simultaneously across all active strata containing that HPO.
    Mathematically identical marginal distribution to evaluate_stratum for every stratum,
    ~50x faster on >1,000-cell atlases.
    """
    rank_pct = atlas_data["rankPct"]
    top10_mat = atlas_data["top10Mat"]
    gene_to_idx = atlas_data["geneToIdx"]
    hpo_pos = atlas_data["hpoPositiveCells"]
    hpo_top = atlas_data["hpoTopCell"]
    hub_strata = atlas_data["hubnessStrata"]
    stratum_cells = atlas_data["stratumCells"]
    branch_pools = atlas_data["branchPools"]
    n_cells = len(atlas_data["cells"])

    n_strata = len(strata_tasks)
    summaries: list[dict[str, Any]] = []
    boot_cache: list[tuple[int, float, float, float, np.ndarray, np.ndarray, np.ndarray] | None] = [None] * n_strata
    # hpo_id -> list of (stratum_idx, gene_indices_array)
    hpo_stratum_genes: dict[str, list[tuple[int, np.ndarray]]] = defaultdict(list)
    hpo_branch_map: dict[str, str] = {}
    active_strata_n_eval = np.zeros(n_strata, dtype=np.int32)

    for s_idx, (_, _, _, _, scored_units, _) in enumerate(strata_tasks):
        circ_counts = Counter(u["circularityClass"] for u in scored_units)
        total = len(scored_units)
        unmatched = circ_counts["unmatched_target"]
        in_atlas = total - unmatched
        evaluated = [u for u in scored_units if u["evaluated"]]
        n_eval = len(evaluated)
        no_sig_cells = in_atlas - n_eval
        summary: dict[str, Any] = {
            "denominators": {
                "totalUnits": total,
                "unmatchedTargetUnits": unmatched,
                "inAtlasUnits": in_atlas,
                "noSignificantCellsUnits": no_sig_cells,
                "evaluatedUnits": n_eval,
                "uniqueMolecules": len({u["moleculeId"] for u in evaluated}),
                "uniqueTargets": len({u["targetGene"] for u in evaluated}),
                "uniqueHpos": len({u["hpoId"] for u in evaluated}),
                "circularityCounts": {
                    "non_circular": circ_counts["non_circular"],
                    "circular_disease_gene": circ_counts["circular_disease_gene"],
                    "unmatched_target": circ_counts["unmatched_target"],
                },
            },
            "observed": None,
            "hubnessNull": None,
            "branchSwapNull": None,
            "nPermutations": n_perms,
        }
        summaries.append(summary)
        if n_eval == 0:
            continue

        obs_scores = np.array([u["meanSpecificityPct"] for u in evaluated], dtype=np.float64)
        obs_top_hits = np.array([1.0 if u["topCellTopDecile"] else 0.0 for u in evaluated], dtype=np.float64)
        obs_set_top10 = np.array([u["setTopDecileFraction"] for u in evaluated], dtype=np.float64)
        obs_mean = float(obs_scores.mean())
        obs_median = float(np.median(obs_scores))
        obs_top_rate = float(obs_top_hits.mean())
        obs_set_top10_rate = float(obs_set_top10.mean())

        gene_groups: dict[str, list[int]] = defaultdict(list)
        for idx, u in enumerate(evaluated):
            gene_groups[u["targetGene"]].append(idx)
        gene_keys = sorted(gene_groups.keys())
        g_count = len(gene_keys)
        g_sum_s = np.array([obs_scores[gene_groups[g]].sum() for g in gene_keys], dtype=np.float64)
        g_sum_h = np.array([obs_top_hits[gene_groups[g]].sum() for g in gene_keys], dtype=np.float64)
        g_sum_f = np.array([obs_set_top10[gene_groups[g]].sum() for g in gene_keys], dtype=np.float64)
        g_n = np.array([len(gene_groups[g]) for g in gene_keys], dtype=np.float64)

        rng_boot = np.random.default_rng(seed_boot)
        boot_n_reps = 1000
        if g_count >= 2:
            draws = rng_boot.integers(0, g_count, size=(boot_n_reps, g_count))
            denom_b = g_n[draws].sum(axis=1)
            boot_means = g_sum_s[draws].sum(axis=1) / denom_b
            boot_top_rates = g_sum_h[draws].sum(axis=1) / denom_b
            boot_set_rates = g_sum_f[draws].sum(axis=1) / denom_b
            mean_ci = [round(float(np.quantile(boot_means, 0.025)), 6), round(float(np.quantile(boot_means, 0.975)), 6)]
            top_ci = [round(float(np.quantile(boot_top_rates, 0.025)), 6), round(float(np.quantile(boot_top_rates, 0.975)), 6)]
        else:
            boot_means = np.full(boot_n_reps, obs_mean)
            boot_top_rates = np.full(boot_n_reps, obs_top_rate)
            boot_set_rates = np.full(boot_n_reps, obs_set_top10_rate)
            mean_ci = [round(obs_mean, 6), round(obs_mean, 6)]
            top_ci = [round(obs_top_rate, 6), round(obs_top_rate, 6)]

        summary["observed"] = {
            "meanSpecificityPct": round(obs_mean, 6),
            "medianSpecificityPct": round(obs_median, 6),
            "meanSpecificityCi95": mean_ci,
            "shiftVsUniform05": round(obs_mean - 0.5, 6),
            "topCellTopDecileRate": round(obs_top_rate, 6),
            "topCellTopDecileCount": int(obs_top_hits.sum()),
            "topCellTopDecileCi95": top_ci,
            "setTopDecileRate": round(obs_set_top10_rate, 6),
        }
        if n_eval < min_eval_for_perms:
            continue

        active_strata_n_eval[s_idx] = n_eval
        boot_cache[s_idx] = (n_eval, obs_mean, obs_top_rate, obs_set_top10_rate, boot_means, boot_top_rates, boot_set_rates)
        by_hpo: dict[str, list[int]] = defaultdict(list)
        for u in evaluated:
            h_id = u["hpoId"]
            by_hpo[h_id].append(gene_to_idx[u["targetGene"]])
            if h_id not in hpo_branch_map:
                hpo_branch_map[h_id] = u["hpoBranchId"]
        for h_id, g_list in by_hpo.items():
            hpo_stratum_genes[h_id].append((s_idx, np.array(g_list, dtype=np.int32)))

    if not hpo_stratum_genes:
        return summaries

    hub_perm_means = np.zeros((n_strata, n_perms), dtype=np.float64)
    hub_perm_top = np.zeros((n_strata, n_perms), dtype=np.float64)
    hub_perm_set_top10 = np.zeros((n_strata, n_perms), dtype=np.float64)
    branch_perm_means = np.zeros((n_strata, n_perms), dtype=np.float64)
    branch_perm_top = np.zeros((n_strata, n_perms), dtype=np.float64)
    branch_perm_set_top10 = np.zeros((n_strata, n_perms), dtype=np.float64)

    # --- NULL (a): Hubness-matched random cell sets (drawn ONCE per unique HPO) ---
    rng_hub = np.random.default_rng(seed_hub)
    uniq_hpos = sorted(hpo_stratum_genes.keys())
    for h_id in uniq_hpos:
        entries = hpo_stratum_genes[h_id]
        s_ids = [e[0] for e in entries]
        w_h = np.vstack([rank_pct[e[1]].sum(axis=0) for e in entries])
        wt_h = np.vstack([top10_mat[e[1]].sum(axis=0) for e in entries])
        c_arr = hpo_pos[h_id]
        inv_size = 1.0 / float(len(c_arr))
        s_cnt = sorted(Counter(int(hub_strata[c]) for c in c_arr).items())

        for st_id, cnt in s_cnt:
            pool = stratum_cells[st_id]
            pool_len = len(pool)
            if cnt == pool_len:
                hub_perm_means[s_ids] += (w_h[:, pool].sum(axis=1) * inv_size)[:, None]
                hub_perm_set_top10[s_ids] += (wt_h[:, pool].sum(axis=1) * inv_size)[:, None]
            elif cnt == 1:
                picks = pool[rng_hub.integers(0, pool_len, size=n_perms)]
                hub_perm_means[s_ids] += w_h[:, picks] * inv_size
                hub_perm_set_top10[s_ids] += wt_h[:, picks] * inv_size
            else:
                keys = rng_hub.random((n_perms, pool_len), dtype=np.float32)
                chosen_pos = np.argpartition(keys, cnt - 1, axis=1)[:, :cnt]
                chosen_cells = pool[chosen_pos]  # (n_perms, cnt)
                hub_perm_means[s_ids] += w_h[:, chosen_cells].sum(axis=2) * inv_size
                hub_perm_set_top10[s_ids] += wt_h[:, chosen_cells].sum(axis=2) * inv_size
        top_pool = stratum_cells[int(hub_strata[hpo_top[h_id][0]])]
        top_picks = top_pool[rng_hub.integers(0, len(top_pool), size=n_perms)]
        hub_perm_top[s_ids] += wt_h[:, top_picks]

    # --- NULL (b): Within-HPO-branch label swaps (drawn ONCE per branch) ---
    rng_branch = np.random.default_rng(seed_branch)
    hpos_by_branch: dict[str, list[str]] = defaultdict(list)
    for h_id in uniq_hpos:
        hpos_by_branch[hpo_branch_map[h_id]].append(h_id)

    all_pos_hpos = sorted(hpo_pos.keys())
    for b_id, h_list in sorted(hpos_by_branch.items()):
        pool_hpos = branch_pools.get(b_id, [])
        if len(pool_hpos) < len(h_list):
            pool_hpos = all_pos_hpos
        p_len = len(pool_hpos)
        k_len = len(h_list)

        c_pool = np.zeros((p_len, n_cells), dtype=np.float64)
        top_pool_idx = np.zeros(p_len, dtype=np.int32)
        for p_i, ph_id in enumerate(pool_hpos):
            cells_p = hpo_pos[ph_id]
            c_pool[p_i, cells_p] = 1.0 / float(len(cells_p))
            top_pool_idx[p_i] = hpo_top[ph_id][0]
        c_pool_t = c_pool.T  # (n_cells, p_len)

        perms = np.empty((n_perms, k_len), dtype=np.int32)
        for b in range(n_perms):
            perms[b] = rng_branch.choice(p_len, size=k_len, replace=False)

        for pos, h_id in enumerate(h_list):
            entries = hpo_stratum_genes[h_id]
            s_ids = [e[0] for e in entries]
            w_h = np.vstack([rank_pct[e[1]].sum(axis=0) for e in entries])
            wt_h = np.vstack([top10_mat[e[1]].sum(axis=0) for e in entries])
            targets = perms[:, pos]
            score_row = w_h @ c_pool_t
            set_top10_row = wt_h @ c_pool_t
            top_row = wt_h[:, top_pool_idx]
            branch_perm_means[s_ids] += score_row[:, targets]
            branch_perm_set_top10[s_ids] += set_top10_row[:, targets]
            branch_perm_top[s_ids] += top_row[:, targets]

    # Summarize each active stratum
    boot_n_reps = 1000
    for s_idx, info in enumerate(boot_cache):
        if info is None:
            continue
        n_eval, obs_mean, obs_top_rate, obs_set_top10_rate, boot_means, boot_top_rates, boot_set_rates = info
        inc_hist = strata_tasks[s_idx][5]
        inv_n = 1.0 / float(n_eval)

        def summarize(pm: np.ndarray, pt: np.ndarray, ps: np.ndarray) -> dict[str, Any]:
            pm = pm * inv_n
            pt = pt * inv_n
            ps = ps * inv_n
            null_mean = float(pm.mean())
            shift = obs_mean - null_mean
            p_enrich = float((1 + np.sum(pm >= obs_mean)) / (1 + n_perms))
            p_two = float((1 + np.sum(np.abs(pm - null_mean) >= abs(shift))) / (1 + n_perms))
            shift_boot = boot_means - null_mean
            shift_ci = [round(float(np.quantile(shift_boot, 0.025)), 6), round(float(np.quantile(shift_boot, 0.975)), 6)]
            null_top_rate = float(pt.mean())
            or_top = _odds_ratio(obs_top_rate * n_eval, (1.0 - obs_top_rate) * n_eval, null_top_rate * n_eval, (1.0 - null_top_rate) * n_eval)
            or_draws = np.array([
                _odds_ratio(boot_top_rates[i] * n_eval, (1.0 - boot_top_rates[i]) * n_eval, pt[i % n_perms] * n_eval, (1.0 - pt[i % n_perms]) * n_eval)
                for i in range(boot_n_reps)
            ])
            or_top_ci = [round(float(np.quantile(or_draws, 0.025)), 4), round(float(np.quantile(or_draws, 0.975)), 4)]
            p_or_top = float((1 + np.sum(pt >= obs_top_rate)) / (1 + n_perms))
            null_set_rate = float(ps.mean())
            or_set = _odds_ratio(obs_set_top10_rate * n_eval, (1.0 - obs_set_top10_rate) * n_eval, null_set_rate * n_eval, (1.0 - null_set_rate) * n_eval)
            or_set_draws = np.array([
                _odds_ratio(boot_set_rates[i] * n_eval, (1.0 - boot_set_rates[i]) * n_eval, ps[i % n_perms] * n_eval, (1.0 - ps[i % n_perms]) * n_eval)
                for i in range(boot_n_reps)
            ])
            or_set_ci = [round(float(np.quantile(or_set_draws, 0.025)), 4), round(float(np.quantile(or_set_draws, 0.975)), 4)]
            p_or_set = float((1 + np.sum(ps >= obs_set_top10_rate)) / (1 + n_perms))
            out = {
                "nullMeanSpecificityPct": round(null_mean, 6),
                "meanShift": round(shift, 6),
                "meanShiftCi95": shift_ci,
                "pEnrich": round(p_enrich, 6),
                "pTwoSided": round(p_two, 6),
                "nullTopCellTopDecileRate": round(null_top_rate, 6),
                "topCellTopDecileOR": round(or_top, 4),
                "topCellTopDecileORCi95": or_top_ci,
                "topCellTopDecileP": round(p_or_top, 6),
                "nullSetTopDecileRate": round(null_set_rate, 6),
                "setTopDecileOR": round(or_set, 4),
                "setTopDecileORCi95": or_set_ci,
                "setTopDecileP": round(p_or_set, 6),
            }
            if inc_hist:
                out["distribution"] = _hist_summary(pm)
            return out

        summaries[s_idx]["hubnessNull"] = summarize(hub_perm_means[s_idx], hub_perm_top[s_idx], hub_perm_set_top10[s_idx])
        summaries[s_idx]["branchSwapNull"] = summarize(branch_perm_means[s_idx], branch_perm_top[s_idx], branch_perm_set_top10[s_idx])

    return summaries


def run_cohort_for_atlas(
    cohort_name: str,
    units: list[dict[str, Any]],
    atlas_data: dict[str, Any],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
    n_perms: int = 1000,
    include_stratified_hists: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Score a cohort in one atlas, verify status-blindness, and compute all stratified results."""
    invariance = verify_status_blindness_invariance(units, atlas_data, p2g_map, hpo_clinical)
    preds = build_status_blind_predictor(strip_outcomes(units), atlas_data, p2g_map, hpo_clinical)

    merged: list[dict[str, Any]] = []
    for u, p in zip(units, preds):
        m = dict(u)
        m.update({k: v for k, v in p.items() if k not in ("moleculeId", "targetGene", "hpoId")})
        merged.append(m)

    partitions = {
        "all": merged,
        "non_circular": [u for u in merged if u["circularityClass"] == "non_circular"],
        "circular_disease_gene": [u for u in merged if u["circularityClass"] == "circular_disease_gene"],
    }

    # Stratifications computed for each circularity view (all, non_circular, circular_disease_gene)
    strat_fields = [
        ("regulatoryStatus", ["Approved", "Investigational", "Withdrawn"]),
        ("maxPhase", ["Approved", "Pre-approval", "Phase 4", "Phase 3", "Phase 2/3", "Phase 2", "Phase 1/2", "Phase 1", "Early Phase 1", "Preclinical/IND", "Withdrawn", "Unknown"]),
        ("trialStatus", ["Completed", "Active", "Terminated", "Suspended", "Withdrawn", "Unknown"]),
        ("stopReasonCategory", ["Efficacy_Futility", "Safety_Toxicity", "Commercial_Recruitment", "Unknown", "Not_Stopped"]),
        ("endpointOutcome", ["Positive", "Surrogate", "Null", "Harmful", "Unknown"]),
        ("mappingLevel", ["primary_endpoint_hpo", "indication_hpo"]),
    ]
    if cohort_name == "tier_a_curated":
        strat_fields.append(("mechanismMode", ["direct_target", "indirect_bypass_organ", "indirect_modifier_target", "modifier_target"]))

    tasks = []
    for p_name, subset in partitions.items():
        tasks.append(("overall", p_name, None, None, subset, True))
        for field_name, ordered_vals in strat_fields:
            by_val: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for u in subset:
                by_val[u.get(field_name, "Unknown")].append(u)
            for val in ordered_vals:
                if val in by_val:
                    tasks.append(("strat", p_name, field_name, val, by_val[val], include_stratified_hists))

    overall = {}
    stratifications: dict[str, dict[str, dict[str, Any]]] = {
        p_name: {field_name: {} for field_name, _ in strat_fields}
        for p_name in partitions
    }

    if len(atlas_data["cells"]) > 250:
        results = evaluate_cohort_strata_batched(tasks, atlas_data, n_perms=n_perms)
        for (kind, p_name, field_name, val, _, _), res in zip(tasks, results):
            if kind == "overall":
                overall[p_name] = res
            else:
                stratifications[p_name][field_name][val] = res
    else:
        for kind, p_name, field_name, val, sub, inc_hist in tasks:
            res = evaluate_stratum(sub, atlas_data, n_perms=n_perms, include_histograms=inc_hist)
            if kind == "overall":
                overall[p_name] = res
            else:
                stratifications[p_name][field_name][val] = res

    for p_name in partitions:
        for field_name, _ in strat_fields:
            attach_fdr_to_strata(stratifications[p_name][field_name])

    return {
        "statusBlindnessInvariance": invariance,
        "overall": overall,
        "stratifications": stratifications,
    }, merged


def compact_drilldown_record(u: dict[str, Any], atlas_scores: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Build compact per-unit drill-down record combining both atlases."""
    rec = {
        "id": f"{u['moleculeId']}|{u['targetGene']}|{u['hpoId']}",
        "moleculeId": u["moleculeId"],
        "moleculeName": u["moleculeName"],
        "targetGene": u["targetGene"],
        "hpoId": u["hpoId"],
        "hpoLabel": u["hpoLabel"],
        "hpoBranchLabel": u.get("hpoBranchLabel", ""),
        "diseaseName": u.get("diseaseName", ""),
        "drugType": u.get("drugType", "Unknown"),
        "mappingLevel": u["mappingLevel"],
        "mappingSources": u["mappingSources"],
        "regulatoryStatus": u["regulatoryStatus"],
        "maxPhase": u["maxPhase"],
        "trialStatus": u["trialStatus"],
        "stopReasonCategory": u["stopReasonCategory"],
        "endpointOutcome": u["endpointOutcome"],
        "reportCount": u["reportCount"],
        "trialCount": u["trialCount"],
        "nctIds": u.get("nctIds", [])[:3],
        "atlases": {},
    }
    if u.get("assessmentId"):
        rec["assessmentId"] = u["assessmentId"]
        rec["diseaseGenes"] = u.get("diseaseGenes", [])
        rec["mechanismMode"] = u.get("mechanismMode", "direct_target")
        rec["conclusionStatus"] = u.get("conclusionStatus", "unknown")
        rec["endpointText"] = u.get("endpointText", "")
    for atlas, s in atlas_scores.items():
        rec["atlases"][atlas] = {
            "circularityClass": s["circularityClass"],
            "evaluated": s["evaluated"],
            "positiveCellCount": s["positiveCellCount"],
            "topCell": s["topCell"],
            "topCellQ": round(s["topCellQ"], 8) if s["topCellQ"] is not None else None,
            "meanSpecificityPct": round(s["meanSpecificityPct"], 4) if s["meanSpecificityPct"] is not None else None,
            "topCellSpecificityPct": round(s["topCellSpecificityPct"], 4) if s["topCellSpecificityPct"] is not None else None,
            "topCellTopDecile": s["topCellTopDecile"],
        }
    return rec


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ot-dir",
        type=Path,
        default=Path("/Users/nathanskene/Projects/Rare-Disease-Web-Portal-76-benchmark/data/evidence/raw/opentargets-26.12"),
    )
    parser.add_argument(
        "--atlas-interim-dir",
        type=Path,
        default=Path("/Users/nathanskene/Projects/celltype-vus-prior/data/interim"),
    )
    parser.add_argument(
        "--hpo-raw-dir",
        type=Path,
        default=Path("/Users/nathanskene/Projects/celltype-vus-prior/data/raw/hpo"),
    )
    parser.add_argument(
        "--scbasecount-dir",
        type=Path,
        default=ROOT / "data/evidence/raw/cellweaver-scbasecount",
    )
    parser.add_argument("--n-perms", type=int, default=1000)
    parser.add_argument("--max-tier-b-drilldown", type=int, default=4000)
    args = parser.parse_args()

    print("Loading HPO terms and frozen phenotype_to_genes union...", flush=True)
    hpo_info = load_hpo_terms(DATA_DIR / "hpoTerms.json")
    hpo_clinical = hpo_info["clinicalTerms"]

    p2g_candidates = [
        args.hpo_raw_dir / "v2023-04-05/phenotype_to_genes.txt",
        args.hpo_raw_dir / "HPOExplorer_latest/phenotype_to_genes.txt",
        args.hpo_raw_dir / "v2026-12-09/phenotype_to_genes.txt",
    ]
    p2g_map, p2g_prov = load_frozen_phenotype_to_genes(p2g_candidates, DATA_DIR / "genePhenotypes.json")
    print(f"Loaded conservative phenotype_to_genes union: {len(p2g_map):,} HPO terms.", flush=True)

    print("Building Tier A (curated primary-endpoint cohort)...", flush=True)
    tier_a_units, tier_a_accounting = build_tier_a_units(
        DATA_DIR / "curatedEvidence.json",
        DATA_DIR / "endpointEvidence.json",
        hpo_clinical,
    )
    print(f"Tier A deduplicated units: {len(tier_a_units):,}", flush=True)

    print("Building Tier B (Open Targets 26.12 clinical precedence)...", flush=True)
    tier_b_direct_units, tier_b_expanded_units, tier_b_accounting = build_tier_b_units(
        args.ot_dir,
        hpo_clinical,
    )
    print(
        f"Tier B-Direct units: {len(tier_b_direct_units):,} | Tier B-Expanded units: {len(tier_b_expanded_units):,}",
        flush=True,
    )

    atlas_payloads: dict[str, Any] = {}
    atlas_sources: list[dict[str, Any]] = []
    tier_a_scored_by_atlas: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    tier_b_direct_scored_by_atlas: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)

    for atlas in ATLASES:
        print(f"Loading atlas {atlas}...", flush=True)
        if atlas == SCBASECOUNT_ATLAS:
            assoc_path = args.scbasecount_dir / f"hpo_celltype_{atlas}.parquet"
            spec_path = args.scbasecount_dir / f"celltype_gene_{atlas}.parquet"
        else:
            assoc_path = args.atlas_interim_dir / f"assoc_{atlas}.parquet"
            spec_path = args.atlas_interim_dir / f"spec_{atlas}.parquet"
        adata = load_atlas_data(
            atlas,
            assoc_path,
            spec_path,
            hpo_clinical,
        )
        atlas_sources.extend(adata["sources"])
        print(
            f"  {atlas}: {len(adata['genes']):,} genes x {len(adata['cells'])} cells, "
            f"{len(adata['hpoPositiveCells']):,} HPOs with |C_t| > 0",
            flush=True,
        )

        print(f"  Running Tier A on {atlas} ({args.n_perms} perms)...", flush=True)
        res_a, merged_a = run_cohort_for_atlas(
            "tier_a_curated", tier_a_units, adata, p2g_map, hpo_clinical, n_perms=args.n_perms
        )
        for m in merged_a:
            key = f"{m['moleculeId']}|{m['targetGene']}|{m['hpoId']}"
            tier_a_scored_by_atlas[key][atlas] = m

        print(f"  Running Tier B-Direct on {atlas} ({args.n_perms} perms)...", flush=True)
        res_b_dir, merged_b_dir = run_cohort_for_atlas(
            "tier_b_direct", tier_b_direct_units, adata, p2g_map, hpo_clinical, n_perms=args.n_perms
        )
        for m in merged_b_dir:
            key = f"{m['moleculeId']}|{m['targetGene']}|{m['hpoId']}"
            tier_b_direct_scored_by_atlas[key][atlas] = m

        print(f"  Running Tier B-Expanded on {atlas} ({args.n_perms} perms)...", flush=True)
        res_b_exp, _ = run_cohort_for_atlas(
            "tier_b_expanded", tier_b_expanded_units, adata, p2g_map, hpo_clinical, n_perms=args.n_perms
        )

        atlas_payloads[atlas] = {
            "atlasSummary": {
                "genes": len(adata["genes"]),
                "cells": len(adata["cells"]),
                "testedHpos": len(adata["testedHpos"]),
                "positiveHpos": len(adata["hpoPositiveCells"]),
            },
            "cohorts": {
                "tier_a_curated": res_a,
                "tier_b_direct": res_b_dir,
                "tier_b_expanded": res_b_exp,
            },
        }

    # Build drilldown tables: ALL Tier A units, and Tier B-Direct units (prioritizing evaluated + stopped/approved/withdrawn if capped)
    tier_a_drilldown = [
        compact_drilldown_record(
            tier_a_scored_by_atlas[f"{u['moleculeId']}|{u['targetGene']}|{u['hpoId']}"]["DescartesHuman"],
            tier_a_scored_by_atlas[f"{u['moleculeId']}|{u['targetGene']}|{u['hpoId']}"],
        )
        for u in tier_a_units
    ]

    tier_b_all_drilldown = [
        compact_drilldown_record(
            tier_b_direct_scored_by_atlas[f"{u['moleculeId']}|{u['targetGene']}|{u['hpoId']}"]["DescartesHuman"],
            tier_b_direct_scored_by_atlas[f"{u['moleculeId']}|{u['targetGene']}|{u['hpoId']}"],
        )
        for u in tier_b_direct_units
    ]
    # Keep all evaluated Tier B-Direct units if within cap; otherwise prioritize non_circular + stopped/approved/withdrawn
    if len(tier_b_all_drilldown) > args.max_tier_b_drilldown:
        def priority_key(r: dict[str, Any]) -> tuple[int, int, int, str]:
            eval_any = any(a["evaluated"] for a in r["atlases"].values())
            non_circ = any(a["circularityClass"] == "non_circular" and a["evaluated"] for a in r["atlases"].values())
            interesting = r["regulatoryStatus"] in ("Approved", "Withdrawn") or r["stopReasonCategory"] in ("Efficacy_Futility", "Safety_Toxicity")
            return (0 if eval_any else 1, 0 if non_circ else 1, 0 if interesting else 1, r["id"])
        tier_b_all_drilldown.sort(key=priority_key)
        tier_b_drilldown = tier_b_all_drilldown[: args.max_tier_b_drilldown]
        tier_b_truncated = True
    else:
        tier_b_drilldown = tier_b_all_drilldown
        tier_b_truncated = False

    prior_audit_disclosure = {
        "auditDoc": "docs/statistical-audit.md",
        "findings": [
            {
                "id": "audit-1",
                "title": "Structurally biased failed-therapy filter (ttd_check.R lines 123–139)",
                "summary": "The prior row-level benchmark joined only failed==FALSE records to prioritised genes and labelled drugs prioritised solely from that restricted match set, mechanically forcing 0% row overlap for exclusively failed drugs.",
                "correction": "This benchmark strips all regulatory, trial, stop-reason, and endpoint outcome fields before constructing the predictor and enforces programmatic status-blindness invariance.",
            },
            {
                "id": "audit-2",
                "title": "Programme status conflated with clinical efficacy; row-inflated denominators",
                "summary": "Termination, withdrawal, and discontinuation were collapsed into a single binary 'failed' label while multi-trial rows inflated recovery fractions.",
                "correction": "Every unit is deduplicated to (molecule_id, target_gene_symbol, hpo_id) per atlas and stratified separately by regulatoryStatus, maxPhase, trialStatus, stopReasonCategory, and endpointOutcome.",
            },
            {
                "id": "audit-3",
                "title": "Published Table S11 catalogue overlap is not diagnostic accuracy",
                "summary": "Published Table S11 had TP+FN=0 for failed gene therapies (undefined sensitivity) and 125/460 (27.2%) gene overlap for all failed therapies; untested genes were treated as negatives.",
                "correction": "Target specificity is evaluated continuously against 1,000 hubness-matched random cell-set permutations and 1,000 within-HPO-branch label-swap permutations, with explicit circularity separation and denominator accounting.",
            },
        ],
    }

    payload_body = {
        "schemaVersion": 1,
        "protocolDoc": "docs/benchmark-methods.md",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "parameters": {
            "qThreshold": 0.05,
            "direction": "positive_estimate_only",
            "topDecileThreshold": 0.90,
            "nPermutations": args.n_perms,
            "seeds": {"hubnessNull": 20261215, "branchSwapNull": 20261216, "geneClusterBootstrap": 20261217},
            "unitOfAnalysis": "(molecule_id, target_gene_symbol, hpo_id) per atlas",
        },
        "cohortAccounting": {
            "tier_a_curated": tier_a_accounting,
            "tier_b_opentargets": tier_b_accounting,
        },
        "priorAuditDisclosure": prior_audit_disclosure,
        "atlases": atlas_payloads,
        "drilldown": {
            "tier_a_curated": tier_a_drilldown,
            "tier_b_direct": tier_b_drilldown,
            "tier_b_direct_total": len(tier_b_direct_units),
            "tier_b_direct_truncated": tier_b_truncated,
        },
        "provenance": {
            "hpoTermsSha256": hpo_info["sha256"],
            "hpoVersion": hpo_info["metadata"].get("version", "unknown"),
            "phenotypeToGenesSources": p2g_prov,
            "atlasSources": atlas_sources,
        },
        "vusValidationSlot": {
            "status": "published_stage1_three_atlases",
            "title": "Prospective Disease-Gene & VUS Prior Validation",
            "description": "Stage 1 public prospective validation suite across DescartesHuman, HumanCellLandscape, and CellWeaver_scBaseCount: temporal HPO hold-out (v2023-04-05 -> v2026-12-09 and post-2024-08-13), GenCC evidence-tier dose-response with Refuted/Disputed negative control, and expression-unbiased statistical discovery gene lists.",
            "expectedSchemaArtifact": "vusPriorSummary.json",
        },
    }

    canonical_bytes = json.dumps(payload_body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload = {
        "metadata": {
            "contentSha256": hashlib.sha256(canonical_bytes).hexdigest(),
            "schemaVersion": 1,
            "generatedAt": payload_body["generatedAt"],
            "interpretation": "Status-blind empirical alignment between HPO-associated cell types and therapeutic target expression specificity. Enrichment does not establish causal cell mediation, clinical efficacy probability, or modality suitability.",
        },
        **payload_body,
    }

    out_src = DATA_DIR / "therapyBenchmark.json"
    out_pub = PUBLIC_DIR / "therapyBenchmark.json"
    atomic_write_json(out_src, payload)
    atomic_write_json(out_pub, payload)

    size_kb = out_src.stat().st_size / 1024.0
    print(f"Wrote {out_src} ({size_kb:.1f} KB) and mirrored to {out_pub}.", flush=True)
    print(f"Content SHA256: {payload['metadata']['contentSha256']}", flush=True)

    # Print concise verified summary table
    for atlas in ATLASES:
        print(f"\n=== {atlas} ===", flush=True)
        for cohort in ("tier_a_curated", "tier_b_direct", "tier_b_expanded"):
            ov = payload["atlases"][atlas]["cohorts"][cohort]["overall"]
            for part in ("non_circular", "circular_disease_gene", "all"):
                st = ov[part]
                d = st["denominators"]
                obs = st["observed"]
                hn = st["hubnessNull"]
                bn = st["branchSwapNull"]
                if obs and hn and bn:
                    print(
                        f"  {cohort:16s} [{part:21s}] eval={d['evaluatedUnits']:5d}/{d['totalUnits']:5d} "
                        f"mean={obs['meanSpecificityPct']:.4f} "
                        f"dHub={hn['meanShift']:+.4f} (p={hn['pEnrich']:.4f}, OR={hn['topCellTopDecileOR']:.2f}) "
                        f"dBr={bn['meanShift']:+.4f} (p={bn['pEnrich']:.4f}, OR={bn['topCellTopDecileOR']:.2f})",
                        flush=True,
                    )
                elif obs:
                    print(
                        f"  {cohort:16s} [{part:21s}] eval={d['evaluatedUnits']:5d}/{d['totalUnits']:5d} "
                        f"mean={obs['meanSpecificityPct']:.4f} (N<5, perms skipped)",
                        flush=True,
                    )


if __name__ == "__main__":
    main()
