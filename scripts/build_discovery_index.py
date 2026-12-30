#!/usr/bin/env python3
"""Build compact, checksummed genome-wide discovery snapshots for `/discover`.

Usage:
  python3 scripts/build_discovery_index.py \
    --portal-data-dir /Users/nathanskene/Projects/Rare-Disease-Web-Portal/data

Outputs four compact JSON files in `frontend/public/data/evidence/discovery/`:
  - `genes.json`: genome-wide HPO + curated panel gene records (CDS, ClinVar, ClinGen, gnomAD, curated contexts)
  - `hpoGenes.json`: delta-encoded gene index lists per active clinical HPO term
  - `expression_DescartesHuman.json`: exact specificity & within-atlas percentile ranks (77 cells)
  - `expression_HumanCellLandscape.json`: exact specificity & within-atlas percentile ranks (124 cells)

All inputs are read-only. Existing variant, trial, association, and src evidence snapshots
are never mutated. Missing evidence stays null/unknown (never promoted to supported or
contradicted). ClinVar summaries are strictly stamped `gene_scoped_clinvar_not_phenotype_assigned`.
"""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[0]
sys.path.insert(0, str(SCRIPT_DIR))
from import_atlas_evidence import iter_json_array  # noqa: E402

DATA_DIR = ROOT / "frontend/src/data/evidence"
RAW_DIR = ROOT / "data/evidence/raw"
PUBLIC_DISCOVERY_DIR = ROOT / "frontend/public/data/evidence/discovery"
BACKEND_P2G = ROOT / "backend/data/phenotype_to_genes.tsv.gz"
DEFAULT_PORTAL_DATA_DIR = Path("/Users/nathanskene/Projects/Rare-Disease-Web-Portal/data")

ATLASES = ("DescartesHuman", "HumanCellLandscape")
SCBASECOUNT_ATLAS = "CellWeaver_scBaseCount"
DEFAULT_SCBASECOUNT_DIR = RAW_DIR / "cellweaver-scbasecount"
VARIANT_CLASSES = ("plof", "missense", "splice", "inframe", "structural_cnv", "other")
VARIANT_CLASS_IDX = {name: idx for idx, name in enumerate(VARIANT_CLASSES)}
CLINVAR_SCOPE = "gene_scoped_clinvar_not_phenotype_assigned"

SPEC_SCALE = 10000
CDF_STEPS = 200

SPLICE_RE = re.compile(r":c\.[-*]?\d+[+-]\d+")
PLOF_PROT_RE = re.compile(r"\(p\.[^)]*(?:Ter|\*|fs|Met1\?)[^)]*\)")
INFRAME_PROT_RE = re.compile(r"\(p\.[^)]*(?:del|dup|ins)[^)]*\)")
MISSENSE_PROT_RE = re.compile(r"\(p\.([A-Z][a-z]{2})\d+([A-Z][a-z]{2})\)")
CNV_TYPES = {
    "copy number gain",
    "copy number loss",
    "inversion",
    "translocation",
    "complex",
    "fusion",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, payload) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    encoded = text.encode("utf-8")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(encoded)
    tmp.replace(path)
    return len(encoded)


def finite_float(value, decimals=4):
    if value is None or value == "" or value == "NA" or value == "NaN":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    return round(num, decimals)


def delta_encode(sorted_ints):
    if not sorted_ints:
        return []
    out = [sorted_ints[0]]
    prev = sorted_ints[0]
    for val in sorted_ints[1:]:
        out.append(val - prev)
        prev = val
    return out


def delta_decode(deltas):
    out = []
    acc = 0
    for d in deltas:
        acc += d
        out.append(acc)
    return out


def classify_clinvar_significance(sig: str):
    s = (sig or "").lower()
    if "conflicting" in s:
        return "conflicting"
    if "benign" in s:
        return None
    if "pathogenic" in s:
        return "pathogenic_or_likely_pathogenic"
    if "uncertain significance" in s:
        return "vus"
    return None


def clinvar_review_stars(review_status: str) -> int:
    r = (review_status or "").lower().strip()
    if r == "practice guideline":
        return 4
    if r == "reviewed by expert panel":
        return 3
    if r == "criteria provided, multiple submitters, no conflicts":
        return 2
    if r in (
        "criteria provided, single submitter",
        "criteria provided, conflicting classifications",
    ):
        return 1
    return 0


def classify_clinvar_variant(vtype: str, name: str, start, stop) -> str:
    tl = (vtype or "").lower().strip()
    if tl in CNV_TYPES:
        return "structural_cnv"
    try:
        span = abs(int(stop) - int(start)) + 1
    except (TypeError, ValueError):
        span = 0
    if tl in ("deletion", "duplication", "insertion", "indel") and span >= 50:
        return "structural_cnv"
    text = name or ""
    if PLOF_PROT_RE.search(text):
        return "plof"
    if SPLICE_RE.search(text):
        return "splice"
    if INFRAME_PROT_RE.search(text):
        return "inframe"
    match = MISSENSE_PROT_RE.search(text)
    if match and match.group(1) != match.group(2) and match.group(2) != "Ter":
        return "missense"
    lower = text.lower()
    if ("grch38" in lower or "hg38" in lower) and (
        span >= 50 or "x1" in lower or "x3" in lower or "del" in lower or "dup" in lower
    ):
        return "structural_cnv"
    return "other"


def load_hpo_universe(p2g_path: Path, hpo_terms_path: Path, gene_list_path: Path, gene_identifiers_path: Path):
    hpo_data = json.loads(hpo_terms_path.read_text(encoding="utf-8"))
    terms = hpo_data["terms"]
    clinical_hpos = {
        hpo_id
        for hpo_id, entry in terms.items()
        if not entry.get("obsolete") and entry.get("isPhenotypicAbnormality") is True
    }
    panel_genes = set(json.loads(gene_list_path.read_text(encoding="utf-8")))
    panel_id_to_sym = json.loads(gene_identifiers_path.read_text(encoding="utf-8"))
    panel_sym_to_id = {sym: gid for gid, sym in panel_id_to_sym.items()}

    gene_ncbi = {}
    gene_diseases = defaultdict(set)
    hpo_to_genes = defaultdict(set)
    gene_disease_hpos = defaultdict(lambda: defaultdict(set))
    all_genes = set(panel_genes)

    with gzip.open(p2g_path, "rt", encoding="utf-8") as stream:
        header = stream.readline().rstrip("\n").split("\t")
        idx = {name: i for i, name in enumerate(header)}
        for line in stream:
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 5:
                continue
            hpo_id = cols[idx["hpo_id"]]
            ncbi_id = cols[idx["ncbi_gene_id"]]
            symbol = cols[idx["gene_symbol"]]
            disease_id = cols[idx["disease_id"]]
            all_genes.add(symbol)
            if ncbi_id and symbol not in gene_ncbi:
                gene_ncbi[symbol] = ncbi_id
            if disease_id:
                gene_diseases[symbol].add(disease_id)
            if hpo_id in clinical_hpos:
                hpo_to_genes[hpo_id].add(symbol)
                if disease_id:
                    gene_disease_hpos[symbol][disease_id].add(hpo_id)

    for sym in panel_genes:
        if sym not in gene_ncbi and sym in panel_sym_to_id:
            gene_ncbi[sym] = panel_sym_to_id[sym]

    gene_symbols = sorted(all_genes)
    gene_to_idx = {sym: i for i, sym in enumerate(gene_symbols)}
    return {
        "gene_symbols": gene_symbols,
        "gene_to_idx": gene_to_idx,
        "panel_genes": panel_genes,
        "gene_ncbi": gene_ncbi,
        "gene_diseases": gene_diseases,
        "hpo_to_genes": hpo_to_genes,
        "gene_disease_hpos": gene_disease_hpos,
        "clinical_hpo_count": len(clinical_hpos),
    }


def find_mane_files(raw_dir: Path):
    summaries = sorted(raw_dir.glob("MANE.GRCh38.*.summary.txt.gz"))
    gffs = sorted(raw_dir.glob("MANE.GRCh38.*.refseq_genomic.gff.gz"))
    if not summaries or not gffs:
        raise FileNotFoundError(
            f"Missing MANE summary/GFF files in {raw_dir}. Download from NCBI MANE current/ first."
        )
    return summaries[-1], gffs[-1]


def parse_mane_cds(summary_path: Path, gff_path: Path, panel_variant_index=None):
    """Extract canonical MANE Select CDS length (excluding stop codon) per gene."""
    mane_select = {}
    with gzip.open(summary_path, "rt", encoding="utf-8") as stream:
        header = stream.readline().lstrip("#").rstrip("\n").split("\t")
        idx = {k: i for i, k in enumerate(header)}
        for line in stream:
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= idx["MANE_status"]:
                continue
            if cols[idx["MANE_status"]] != "MANE Select":
                continue
            sym = cols[idx["symbol"]]
            mane_select[sym] = {
                "ncbiGeneId": cols[idx["NCBI_GeneID"]].replace("GeneID:", ""),
                "refseqNuc": cols[idx["RefSeq_nuc"]],
                "ensemblNuc": cols[idx["Ensembl_nuc"]],
            }

    # Map primary (first-seen) mRNA feature ID per RefSeq accession to avoid double counting fix/alt patches.
    mrna_id_to_refseq = {}
    seen_refseq = set()
    cds_by_mrna_id = defaultdict(int)
    id_re = re.compile(r"(?:^|;)ID=([^;]+)")
    name_re = re.compile(r"(?:^|;)Name=([^;]+)")
    parent_re = re.compile(r"(?:^|;)Parent=([^;]+)")

    with gzip.open(gff_path, "rt", encoding="utf-8") as stream:
        for line in stream:
            if not line or line.startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 9:
                continue
            ftype = cols[2]
            attrs = cols[8]
            if ftype == "mRNA":
                m_id = id_re.search(attrs)
                m_name = name_re.search(attrs)
                if m_id and m_name:
                    refseq = m_name.group(1)
                    if refseq not in seen_refseq:
                        seen_refseq.add(refseq)
                        mrna_id_to_refseq[m_id.group(1)] = refseq
            elif ftype == "CDS":
                m_parent = parent_re.search(attrs)
                if m_parent and m_parent.group(1) in mrna_id_to_refseq:
                    start, end = int(cols[3]), int(cols[4])
                    if end >= start:
                        cds_by_mrna_id[m_parent.group(1)] += end - start + 1

    refseq_cds = {}
    for mrna_id, total_bp in cds_by_mrna_id.items():
        refseq = mrna_id_to_refseq[mrna_id]
        # GFF CDS includes the 3-bp stop codon; codingBasesExcludingStop = total - 3.
        if total_bp >= 6:
            refseq_cds[refseq] = total_bp - 3

    gene_cds = {}
    for sym, info in mane_select.items():
        bp = refseq_cds.get(info["refseqNuc"])
        if bp is not None and bp > 0:
            gene_cds[sym] = {
                "cdsBp": bp,
                "transcript": info["refseqNuc"],
                "ensemblTranscript": info["ensemblNuc"],
                "source": "mane_select",
            }

    cross_check = {"checked": 0, "exactMatches": 0, "mismatches": [], "panelFallback": 0}
    if panel_variant_index:
        for sym, rec in sorted(panel_variant_index.items()):
            ct = (rec.get("reference") or {}).get("canonicalTranscript")
            panel_bp = ct.get("codingBasesExcludingStop") if ct else None
            if not isinstance(panel_bp, int) or panel_bp <= 0:
                continue
            cross_check["checked"] += 1
            mane_entry = gene_cds.get(sym)
            if mane_entry is None:
                gene_cds[sym] = {
                    "cdsBp": panel_bp,
                    "transcript": ct.get("id"),
                    "ensemblTranscript": ct.get("id"),
                    "source": "ensembl_panel",
                }
                cross_check["panelFallback"] += 1
            elif mane_entry["cdsBp"] == panel_bp:
                cross_check["exactMatches"] += 1
            else:
                cross_check["mismatches"].append(
                    {"gene": sym, "maneCdsBp": mane_entry["cdsBp"], "panelCdsBp": panel_bp}
                )

    return gene_cds, cross_check


def parse_clinvar_summary(clinvar_path: Path, target_genes: set):
    """Aggregate GRCh38 germline ClinVar assertions per target gene."""
    agg = {}
    seen = set()
    top_plp_candidates = defaultdict(list)

    def ensure(sym):
        rec = agg.get(sym)
        if rec is None:
            rec = {
                "plp": {"t": 0, "s1": 0, "s2": 0, "c": [0] * 6, "c1": [0] * 6, "c2": [0] * 6},
                "vus": {"t": 0, "s1": 0, "s2": 0, "c": [0] * 6},
                "conf": {"t": 0, "s1": 0, "s2": 0},
            }
            agg[sym] = rec
        return rec

    total_rows_scanned = 0
    matched_germline_variants = 0

    with gzip.open(clinvar_path, "rt", encoding="utf-8", errors="replace") as stream:
        header = stream.readline().rstrip("\n").split("\t")
        idx = {k: i for i, k in enumerate(header)}
        i_sym = idx["GeneSymbol"]
        i_asm = idx["Assembly"]
        i_ori = idx["OriginSimple"]
        i_scv = idx["SCVsForAggregateGermlineClassification"]
        i_vid = idx["VariationID"]
        i_sig = idx["ClinicalSignificance"]
        i_rev = idx["ReviewStatus"]
        i_typ = idx["Type"]
        i_nam = idx["Name"]
        i_sta = idx["Start"]
        i_sto = idx["Stop"]

        for line in stream:
            total_rows_scanned += 1
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= i_scv:
                continue
            sym = cols[i_sym]
            if sym not in target_genes:
                continue
            if cols[i_asm] != "GRCh38":
                continue
            if cols[i_ori].lower() == "somatic":
                continue
            scv = cols[i_scv]
            if not scv or scv == "-":
                continue
            vid = cols[i_vid]
            key = (sym, vid)
            if key in seen:
                continue
            seen.add(key)

            bucket = classify_clinvar_significance(cols[i_sig])
            if bucket is None:
                continue

            matched_germline_variants += 1
            stars = clinvar_review_stars(cols[i_rev])
            vclass = classify_clinvar_variant(cols[i_typ], cols[i_nam], cols[i_sta], cols[i_sto])
            cidx = VARIANT_CLASS_IDX[vclass]
            rec = ensure(sym)

            if bucket == "pathogenic_or_likely_pathogenic":
                plp = rec["plp"]
                plp["t"] += 1
                plp["c"][cidx] += 1
                if stars >= 1:
                    plp["s1"] += 1
                    plp["c1"][cidx] += 1
                if stars >= 2:
                    plp["s2"] += 1
                    plp["c2"][cidx] += 1
                try:
                    vid_num = int(vid)
                except ValueError:
                    vid_num = 10**12
                cand = top_plp_candidates[sym]
                entry = (-stars, vid_num, vid)
                if len(cand) < 5:
                    cand.append(entry)
                    cand.sort()
                elif entry < cand[-1]:
                    cand[-1] = entry
                    cand.sort()
            elif bucket == "vus":
                vus = rec["vus"]
                vus["t"] += 1
                vus["c"][cidx] += 1
                if stars >= 1:
                    vus["s1"] += 1
                if stars >= 2:
                    vus["s2"] += 1
            elif bucket == "conflicting":
                conf = rec["conf"]
                conf["t"] += 1
                if stars >= 1:
                    conf["s1"] += 1
                if stars >= 2:
                    conf["s2"] += 1

    for sym, rec in agg.items():
        rec["ids"] = [item[2] for item in top_plp_candidates.get(sym, [])]
        rec["scope"] = CLINVAR_SCOPE

    return agg, {
        "rowsScanned": total_rows_scanned,
        "matchedGermlineVariants": matched_germline_variants,
        "genesWithClinVar": len(agg),
    }


def parse_gnomad_constraint(gnomad_path: Path, target_genes: set):
    """Extract gnomAD v4.1 LOEUF, pLI, mis_z (context only; prefers MANE Select)."""
    best = {}  # sym -> (priority, record)
    with gnomad_path.open("r", encoding="utf-8") as stream:
        header = stream.readline().rstrip("\n").split("\t")
        idx = {k: i for i, k in enumerate(header)}
        i_gene = idx["gene"]
        i_mane = idx["mane_select"]
        i_canon = idx["canonical"]
        i_loeuf = idx["lof.oe_ci.upper"]
        i_pli = idx["lof.pLI"]
        i_misz = idx["mis.z_score"]
        i_tx = idx["transcript"]

        for line in stream:
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= max(i_gene, i_mane, i_canon, i_loeuf, i_pli, i_misz):
                continue
            sym = cols[i_gene]
            if sym not in target_genes:
                continue
            is_mane = cols[i_mane].lower() == "true"
            is_canon = cols[i_canon].lower() == "true"
            if not is_mane and not is_canon:
                continue
            loeuf = finite_float(cols[i_loeuf], 4)
            pli = finite_float(cols[i_pli], 4)
            mis_z = finite_float(cols[i_misz], 4)
            if loeuf is None and pli is None and mis_z is None:
                continue
            is_ensembl = cols[i_tx].startswith("ENST")
            # Prefer MANE Select + finite LOEUF + Ensembl transcript for determinism.
            priority = (
                2 if is_mane else 1,
                1 if loeuf is not None else 0,
                1 if is_ensembl else 0,
            )
            prev = best.get(sym)
            if prev is None or priority > prev[0]:
                best[sym] = (priority, {"lo": loeuf, "pli": pli, "mz": mis_z})
    return {sym: pair[1] for sym, pair in best.items()}


def parse_atlas_expression(atlas_path: Path, atlas_name: str, gene_symbols: list, gene_to_idx: dict):
    """Compute exact specificity and within-atlas percentile ranks across all atlas genes."""
    cell_values = defaultdict(list)
    all_atlas_genes = set()
    hpo_specs = defaultdict(dict)  # gene_idx -> {cell: float}

    for row in iter_json_array(atlas_path):
        gene = row.get("gene")
        cell = row.get("celltype")
        val = row.get("expression_specificity")
        if not gene or not cell or isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        if not math.isfinite(val) or val < 0:
            continue
        all_atlas_genes.add(gene)
        cell_values[cell].append(val)
        gidx = gene_to_idx.get(gene)
        if gidx is not None:
            hpo_specs[gidx][cell] = val

    cells = sorted(cell_values.keys())
    sorted_by_cell = [sorted(cell_values[c]) for c in cells]
    n_cells = len(cells)

    # Exact 201-point empirical CDF per cell across ALL atlas genes (0.0%, 0.5%, ..., 100.0%)
    # on the SPEC_SCALE (0..10000) scale, preserving full within-atlas percentile accuracy compactly.
    cdf_out = []
    for cidx in range(n_cells):
        vals = sorted_by_cell[cidx]
        n_vals = len(vals)
        if n_vals == 0:
            cdf_out.append([0] * (CDF_STEPS + 1))
        else:
            q_row = []
            for step in range(CDF_STEPS + 1):
                pos = int(round((step / CDF_STEPS) * (n_vals - 1)))
                q_row.append(round(vals[pos] * SPEC_SCALE, 2))
            cdf_out.append(q_row)

    specs_out = [None] * len(gene_symbols)
    matched = 0

    for gidx, cell_map in hpo_specs.items():
        matched += 1
        s_row = [0] * n_cells
        for cidx, cell in enumerate(cells):
            x = cell_map.get(cell, 0.0)
            s_row[cidx] = max(0, min(SPEC_SCALE, int(round(x * SPEC_SCALE))))
        specs_out[gidx] = s_row

    return {
        "metadata": {
            "schemaVersion": 1,
            "kind": "discovery_expression",
            "atlas": atlas_name,
            "sourceFile": atlas_path.name,
            "sha256": sha256_file(atlas_path),
            "totalAtlasGenes": len(all_atlas_genes),
            "matchedDiscoveryGenes": matched,
            "cellCount": n_cells,
            "specScale": SPEC_SCALE,
            "cdfSteps": CDF_STEPS,
            "percentileFormula": "empirical CDF over all atlas genes in cell (0.5% quantile breakpoints; 0% for specificity 0)",
        },
        "cells": cells,
        "cdf": cdf_out,
        "s": specs_out,
    }


def parse_parquet_atlas_expression(parquet_path: Path, atlas_name: str, gene_symbols: list, gene_to_idx: dict):
    """Compute exact specificity and within-atlas empirical CDFs from a wide gene × cell parquet."""
    import numpy as np
    import pyarrow.parquet as pq

    table = pq.read_table(parquet_path)
    cells = sorted(c for c in table.schema.names if c != "gene")
    gene_col = table["gene"].to_pylist()
    n_cells = len(cells)

    col_arrays = [
        np.nan_to_num(table[c].to_numpy(zero_copy_only=False).astype(np.float64), nan=0.0)
        for c in cells
    ]
    mat = np.column_stack(col_arrays) if n_cells else np.zeros((len(gene_col), 0), dtype=np.float64)

    cdf_out = []
    for cidx in range(n_cells):
        vals = np.sort(np.clip(mat[:, cidx], 0.0, None))
        n_vals = len(vals)
        if n_vals == 0:
            cdf_out.append([0] * (CDF_STEPS + 1))
        else:
            positions = np.rint((np.arange(CDF_STEPS + 1) / CDF_STEPS) * (n_vals - 1)).astype(int)
            cdf_out.append([round(float(vals[p]) * SPEC_SCALE, 2) for p in positions])

    specs_out = [None] * len(gene_symbols)
    matched = 0
    seen_genes = set()
    for row_i, raw_gene in enumerate(gene_col):
        if not raw_gene:
            continue
        seen_genes.add(raw_gene)
        gidx = gene_to_idx.get(raw_gene)
        if gidx is None or specs_out[gidx] is not None:
            continue
        matched += 1
        row_scaled = np.clip(np.rint(np.clip(mat[row_i], 0.0, 1.0) * SPEC_SCALE), 0, SPEC_SCALE).astype(int)
        specs_out[gidx] = row_scaled.tolist()

    return {
        "metadata": {
            "schemaVersion": 1,
            "kind": "discovery_expression",
            "atlas": atlas_name,
            "sourceFile": parquet_path.name,
            "sha256": sha256_file(parquet_path),
            "totalAtlasGenes": len(seen_genes),
            "matchedDiscoveryGenes": matched,
            "cellCount": n_cells,
            "specScale": SPEC_SCALE,
            "cdfSteps": CDF_STEPS,
            "percentileFormula": "empirical CDF over all atlas genes in cell (0.5% quantile breakpoints; 0% for specificity 0)",
        },
        "cells": cells,
        "cdf": cdf_out,
        "s": specs_out,
    }


def build_discovery_index(
    portal_data_dir: Path = DEFAULT_PORTAL_DATA_DIR,
    data_dir: Path = DATA_DIR,
    raw_dir: Path = RAW_DIR,
    p2g_path: Path = BACKEND_P2G,
    output_dir: Path = PUBLIC_DISCOVERY_DIR,
    scbasecount_dir: Path = DEFAULT_SCBASECOUNT_DIR,
):
    generated_at = datetime.now(timezone.utc).isoformat()
    universe = load_hpo_universe(
        p2g_path=p2g_path,
        hpo_terms_path=data_dir / "hpoTerms.json",
        gene_list_path=data_dir / "geneList.json",
        gene_identifiers_path=data_dir / "geneIdentifiers.json",
    )
    gene_symbols = universe["gene_symbols"]
    gene_to_idx = universe["gene_to_idx"]
    target_genes = set(gene_symbols)

    dosage = json.loads((data_dir / "dosageEvidence.json").read_text(encoding="utf-8"))
    dosage_genes = dosage.get("genes", {})
    variant_index = json.loads((data_dir / "variantIndex.json").read_text(encoding="utf-8")).get("genes", {})
    mechanism_contexts = json.loads((data_dir / "mechanismContexts.json").read_text(encoding="utf-8"))
    curated = json.loads((data_dir / "curatedEvidence.json").read_text(encoding="utf-8"))
    vfe = json.loads((data_dir / "variantFunctionalEvidence.json").read_text(encoding="utf-8"))

    # Group curated summaries by gene
    mc_by_gene = defaultdict(list)
    for ctx in mechanism_contexts:
        mc_by_gene[ctx["gene"]].append(
            {
                "id": ctx["id"],
                "dis": ctx["disease"],
                "dids": ctx.get("diseaseIds", []),
                "mech": ctx["mechanism"],
                "urls": ctx.get("sourceUrls", []),
            }
        )

    assessments_by_gene = defaultdict(int)
    for item in curated.get("assessments", []):
        for g in set([item.get("gene")] + item.get("diseaseGenes", []) + item.get("therapeuticTargets", [])):
            if g:
                assessments_by_gene[g] += 1

    allele_cases_by_gene = defaultdict(int)
    for item in vfe.get("cases", []):
        if item.get("gene"):
            allele_cases_by_gene[item["gene"]] += 1

    # Parse external datasets
    mane_summary, mane_gff = find_mane_files(raw_dir)
    gene_cds, mane_crosscheck = parse_mane_cds(mane_summary, mane_gff, panel_variant_index=variant_index)

    clinvar_path = raw_dir / "variant_summary.txt.gz"
    clinvar_agg, clinvar_stats = parse_clinvar_summary(clinvar_path, target_genes)

    gnomad_path = raw_dir / "gnomad.v4.1.constraint_metrics.tsv"
    gnomad_agg = parse_gnomad_constraint(gnomad_path, target_genes)

    # Assemble genes.json
    genes_records = []
    counts = {
        "totalGenes": len(gene_symbols),
        "panelGenes": len(universe["panel_genes"]),
        "genesWithCds": 0,
        "genesMissingCds": 0,
        "genesWithClinVar": 0,
        "genesWithDosage": 0,
        "genesWithGnomad": 0,
        "genesWithMechanismContext": 0,
    }
    for sym in gene_symbols:
        cds_info = gene_cds.get(sym)
        if cds_info:
            counts["genesWithCds"] += 1
        else:
            counts["genesMissingCds"] += 1
        dos = dosage_genes.get(sym)
        hi = dos["haploinsufficiency"]["score"] if dos else None
        ts = dos["triplosensitivity"]["score"] if dos else None
        if dos:
            counts["genesWithDosage"] += 1
        gn = gnomad_agg.get(sym)
        if gn:
            counts["genesWithGnomad"] += 1
        cv = clinvar_agg.get(sym)
        if cv:
            counts["genesWithClinVar"] += 1
        mcs = mc_by_gene.get(sym, [])
        if mcs:
            counts["genesWithMechanismContext"] += 1

        rec = {
            "g": sym,
            "id": universe["gene_ncbi"].get(sym),
            "p": sym in universe["panel_genes"],
            "d": sorted(universe["gene_diseases"].get(sym, ())),
            "cds": cds_info["cdsBp"] if cds_info else None,
            "tx": cds_info["transcript"] if cds_info else None,
            "cdsSrc": cds_info["source"] if cds_info else None,
            "hi": hi,
            "ts": ts,
            "gn": gn,
            "cv": cv,
        }
        if mcs:
            rec["mc"] = mcs
            # Exact clinical HPO sets per diseaseId for mechanism-curated genes so disease scoping is exact.
            rec["dh"] = {
                did: sorted(universe["gene_disease_hpos"][sym].get(did, ()))
                for did in sorted({d for ctx in mcs for d in ctx["dids"]})
            }
        cur_assess = assessments_by_gene.get(sym, 0)
        cur_cases = allele_cases_by_gene.get(sym, 0)
        has_var = sym in variant_index
        if cur_assess or cur_cases or has_var:
            rec["cur"] = {"a": cur_assess, "c": cur_cases, "v": has_var}
        genes_records.append(rec)

    sources_manifest = {
        "hpoPhenotypeToGenes": {
            "file": p2g_path.name,
            "sha256": sha256_file(p2g_path),
        },
        "maneSummary": {
            "file": mane_summary.name,
            "sourceUrl": f"https://ftp.ncbi.nlm.nih.gov/refseq/MANE/MANE_human/current/{mane_summary.name}",
            "sha256": sha256_file(mane_summary),
        },
        "maneGff": {
            "file": mane_gff.name,
            "sourceUrl": f"https://ftp.ncbi.nlm.nih.gov/refseq/MANE/MANE_human/current/{mane_gff.name}",
            "sha256": sha256_file(mane_gff),
        },
        "clinvarVariantSummary": {
            "file": clinvar_path.name,
            "sourceUrl": "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/tab_delimited/variant_summary.txt.gz",
            "sha256": sha256_file(clinvar_path),
        },
        "gnomadConstraint": {
            "file": gnomad_path.name,
            "sourceUrl": "https://storage.googleapis.com/gcp-public-data--gnomad/release/4.1/constraint/gnomad.v4.1.constraint_metrics.tsv",
            "sha256": sha256_file(gnomad_path),
        },
        "clingenDosage": {
            "file": "dosageEvidence.json",
            "sha256": dosage.get("metadata", {}).get("sha256"),
        },
    }

    genes_payload = {
        "metadata": {
            "schemaVersion": 1,
            "kind": "discovery_genes",
            "generatedAt": generated_at,
            "clinvarScope": CLINVAR_SCOPE,
            "variantClasses": list(VARIANT_CLASSES),
            "counts": counts,
            "manePanelCrossCheck": mane_crosscheck,
            "clinvarStats": clinvar_stats,
            "sources": sources_manifest,
            "limitations": [
                "ClinVar summaries are strictly gene-scoped (gene_scoped_clinvar_not_phenotype_assigned) and do not attribute variants to a selected HPO phenotype or cell type.",
                "Zero ClinVar pathogenic LoF variants stays unknown and never proves LoF cannot cause disease.",
                "Missing MANE/canonical CDS length remains null/unknown and is never replaced with genomic span.",
                "ClinGen triplosensitivity scores 0, 1, 2, or null remain unknown; only TS=3 flags dosage risk (contradicted for upregulation/addition) and TS=40 supports dosage tolerance.",
                "gnomAD v4.1 LOEUF, pLI, and mis_z are gene-level evolutionary constraint context only and never establish variant mechanism or modality compatibility.",
            ],
        },
        "genes": genes_records,
    }

    # Assemble delta-encoded hpoGenes.json
    hpo_map = {}
    total_pairs = 0
    for hpo_id in sorted(universe["hpo_to_genes"].keys()):
        idxs = sorted(gene_to_idx[sym] for sym in universe["hpo_to_genes"][hpo_id])
        total_pairs += len(idxs)
        hpo_map[hpo_id] = delta_encode(idxs)

    hpo_genes_payload = {
        "metadata": {
            "schemaVersion": 1,
            "kind": "discovery_hpo_genes",
            "generatedAt": generated_at,
            "encoding": "delta_sorted_gene_indices",
            "hpoCount": len(hpo_map),
            "geneCount": len(gene_symbols),
            "pairCount": total_pairs,
            "sourceSha256": sources_manifest["hpoPhenotypeToGenes"]["sha256"],
        },
        "hpo": hpo_map,
    }

    sizes = {}
    sizes["genes.json"] = atomic_json(output_dir / "genes.json", genes_payload)
    sizes["hpoGenes.json"] = atomic_json(output_dir / "hpoGenes.json", hpo_genes_payload)

    atlas_stats = {}
    for atlas in ATLASES:
        atlas_path = portal_data_dir / f"celltype_gene_{atlas}.json"
        expr_payload = parse_atlas_expression(atlas_path, atlas, gene_symbols, gene_to_idx)
        fname = f"expression_{atlas}.json"
        sizes[fname] = atomic_json(output_dir / fname, expr_payload)
        atlas_stats[atlas] = {
            "totalAtlasGenes": expr_payload["metadata"]["totalAtlasGenes"],
            "matchedDiscoveryGenes": expr_payload["metadata"]["matchedDiscoveryGenes"],
            "cellCount": expr_payload["metadata"]["cellCount"],
        }

    scbc_parquet = scbasecount_dir / f"celltype_gene_{SCBASECOUNT_ATLAS}.parquet" if scbasecount_dir else None
    if scbc_parquet is not None and scbc_parquet.exists():
        scbc_payload = parse_parquet_atlas_expression(scbc_parquet, SCBASECOUNT_ATLAS, gene_symbols, gene_to_idx)
        scbc_fname = f"expression_{SCBASECOUNT_ATLAS}.json"
        sizes[scbc_fname] = atomic_json(output_dir / scbc_fname, scbc_payload)
        atlas_stats[SCBASECOUNT_ATLAS] = {
            "totalAtlasGenes": scbc_payload["metadata"]["totalAtlasGenes"],
            "matchedDiscoveryGenes": scbc_payload["metadata"]["matchedDiscoveryGenes"],
            "cellCount": scbc_payload["metadata"]["cellCount"],
        }

    total_uncompressed = sum(sizes.values())
    gz_sizes = {}
    for fname in sizes:
        raw_bytes = (output_dir / fname).read_bytes()
        gz_sizes[fname] = len(gzip.compress(raw_bytes, compresslevel=9, mtime=0))

    summary = {
        "counts": counts,
        "hpoCount": len(hpo_map),
        "geneHpoPairs": total_pairs,
        "manePanelCrossCheck": mane_crosscheck,
        "clinvarStats": clinvar_stats,
        "atlases": atlas_stats,
        "uncompressedBytes": sizes,
        "totalUncompressedBytes": total_uncompressed,
        "gzippedBytes": gz_sizes,
        "totalGzippedBytes": sum(gz_sizes.values()),
    }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portal-data-dir", type=Path, default=DEFAULT_PORTAL_DATA_DIR)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--p2g-path", type=Path, default=BACKEND_P2G)
    parser.add_argument("--output-dir", type=Path, default=PUBLIC_DISCOVERY_DIR)
    parser.add_argument("--scbasecount-dir", type=Path, default=DEFAULT_SCBASECOUNT_DIR)
    args = parser.parse_args()
    summary = build_discovery_index(
        portal_data_dir=args.portal_data_dir,
        data_dir=args.data_dir,
        raw_dir=args.raw_dir,
        p2g_path=args.p2g_path,
        output_dir=args.output_dir,
        scbasecount_dir=args.scbasecount_dir,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
