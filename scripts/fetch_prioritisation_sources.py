#!/usr/bin/env python3
"""Fetch and normalize genome-wide sources for therapeutic prioritisation.

Strictly separates network downloads from offline local parsing/normalization:
  1. Download phase (network only, skips existing files unless --force):
       python3 scripts/fetch_prioritisation_sources.py --download
  2. Normalization phase (offline only, reads local downloads + cached raw files +
     read-only Open Targets 26.12 parquets; requires pyarrow in the interpreter):
       /Users/nathanskene/Projects/Rare-Disease-Web-Portal-76-benchmark/data/evidence/raw/.venv-benchmark/bin/python \
           scripts/fetch_prioritisation_sources.py --normalize

Outputs:
  - data/evidence/raw/prioritisation/downloads/*
  - data/evidence/raw/prioritisation/downloads/download_manifest.json
  - data/evidence/raw/prioritisation/normalized_features.json.gz

Epistemic invariants:
  - Missing data remains null / unknown; never imputed as safe, zero-risk, or supported.
  - ClinGen TS=0 remains 0 (no gene-level evidence evaluated), never safe.
  - Collins et al. 2022 pTriplo is upper-tail scrutiny only, never safe-ceiling certification.
  - Orphanet epidemiology preserves ranges and geographic scope; never sums prevalence + incidence.
  - ClinVar counts are condition-scoped variant submission counts, never unique-patient prevalence.
  - MANE/GENCODE RNA-regulation features are computational motif/annotation hypotheses requiring
    target-cell RNA-seq (with 1/(1-f) fold-change ceiling scoped strictly to fully redirectable
    diverted precursor splicing such as NMD/poison exons — not uORF translation or antisense/NAT counts).
  - UniProt subcellular/secretion tags are prior hypotheses only, never certifying cross-correction.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
RAW_DIR = ROOT / "data/evidence/raw"
PRIO_DIR = RAW_DIR / "prioritisation"
DOWNLOAD_DIR = PRIO_DIR / "downloads"
MANIFEST_PATH = DOWNLOAD_DIR / "download_manifest.json"
OUTPUT_PATH = PRIO_DIR / "normalized_features.json.gz"

DEFAULT_OT_DIR = Path(
    "/Users/nathanskene/Projects/Rare-Disease-Web-Portal-76-benchmark/data/evidence/raw/opentargets-26.12"
)

USER_AGENT = "RareDiseaseAtlasPrioritisation/1.0 (+https://github.com/neurogenomics)"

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

# Upstream download specifications: (key, filename, core_spine, [primary_url, fallback_url, ...])
DOWNLOAD_SPECS = [
    (
        "hpo_phenotype_hpoa",
        "phenotype.hpoa",
        True,
        [
            "https://github.com/obophenotype/human-phenotype-ontology/releases/latest/download/phenotype.hpoa",
            "https://purl.obolibrary.org/obo/hp/hpoa/phenotype.hpoa",
        ],
    ),
    (
        "gencc",
        "gencc-submissions.tsv",
        True,
        [
            "https://search.thegencc.org/download/action/submissions-export-tsv",
        ],
    ),
    (
        "g2p_all",
        "g2p-all.csv",
        True,
        [
            "https://www.ebi.ac.uk/gene2phenotype/api/panel/all/download",
            "https://www.ebi.ac.uk/gene2phenotype/api/panel/all/download/",
        ],
    ),
    (
        "collins_2022_dosage",
        "Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz",
        False,
        [
            "https://zenodo.org/records/6347673/files/Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz?download=1",
            "https://zenodo.org/record/6347673/files/Collins_rCNV_2022.dosage_sensitivity_scores.tsv.gz",
        ],
    ),
    (
        "orphanet_epidemiology",
        "en_product9_prev.xml",
        False,
        [
            "https://www.orphadata.com/data/xml/en_product9_prev.xml",
            "https://raw.githubusercontent.com/Orphanet/Orphadata_aggregated/master/Epidemiological%20data/en_product9_prev.xml",
        ],
    ),
    (
        "gencode_v47_comp",
        "wgEncodeGencodeCompV47.txt.gz",
        False,
        [
            "https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/wgEncodeGencodeCompV47.txt.gz",
            "https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/wgEncodeGencodeCompV46.txt.gz",
        ],
    ),
    (
        "gencode_v47_attrs",
        "wgEncodeGencodeAttrsV47.txt.gz",
        False,
        [
            "https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/wgEncodeGencodeAttrsV47.txt.gz",
            "https://hgdownload.soe.ucsc.edu/goldenPath/hg38/database/wgEncodeGencodeAttrsV46.txt.gz",
        ],
    ),
    (
        "mane_v15_rna_fna",
        "MANE.GRCh38.v1.5.refseq_rna.fna.gz",
        False,
        [
            "https://ftp.ncbi.nlm.nih.gov/refseq/MANE/MANE_human/release_1.5/MANE.GRCh38.v1.5.refseq_rna.fna.gz",
            "https://ftp.ncbi.nlm.nih.gov/refseq/MANE/MANE_human/current/MANE.GRCh38.v1.5.refseq_rna.fna.gz",
        ],
    ),
    (
        "uniprot_human_subcellular",
        "uniprot_human_reviewed_subcellular.tsv.gz",
        False,
        [
            "https://rest.uniprot.org/uniprotkb/stream?query=organism_id:9606+AND+reviewed:true&format=tsv&fields=accession,gene_primary,cc_subcellular_location,keyword&compressed=true",
        ],
    ),
]

G2P_INDIVIDUAL_PANELS = ("DD", "Eye", "Skin", "Cardiac", "Skeletal", "Cancer", "Ear")

# ClinVar parsing regexes (aligned with scripts/build_discovery_index.py)
SPLICE_RE = re.compile(r":c\.[-*]?\d+[+-]\d+")
PLOF_PROT_RE = re.compile(r"\(p\.[^)]*(?:Ter|\*|fs|Met1\?)[^)]*\)")
NONSENSE_PTC_RE = re.compile(r"\(p\.[A-Z][a-z]{2}\d+(?:Ter|\*)\)")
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
NONSPECIFIC_MEDGEN = {"MedGen:CN517202", "MedGen:C3661900", "MedGen:CN169374"}

STAGE_ORDER = {
    "UNKNOWN": 0,
    "PRECLINICAL": 1,
    "IND": 2,
    "EARLY_PHASE_1": 3,
    "PHASE_1": 4,
    "PHASE_1_2": 5,
    "PHASE_2": 6,
    "PHASE_2_3": 7,
    "PHASE_3": 8,
    "PREAPPROVAL": 9,
    "APPROVAL": 10,
    "PHASE_4": 11,
    "WITHDRAWAL": 10,
}

STOPPED_STATUSES = {"TERMINATED", "WITHDRAWN", "SUSPENDED"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def finite_float(value, decimals=4):
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.upper() in {"NA", "NAN", "NONE", "NULL", "-", "."}:
        return None
    try:
        num = float(s)
    except ValueError:
        return None
    if not math.isfinite(num):
        return None
    return round(num, decimals)


def safe_int(value):
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.upper() in {"NA", "NONE", "NULL", "-"}:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def verify_gzip_file(path: Path) -> None:
    with gzip.open(path, "rb") as gz:
        while gz.read(4 * 1024 * 1024):
            pass


def download_url(url: str, dest: Path, timeout: int = 300) -> tuple[str, int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    digest = hashlib.sha256()
    total = 0
    expected_len = None
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        cl = resp.headers.get("Content-Length")
        if cl and cl.isdigit():
            expected_len = int(cl)
        with tmp.open("wb") as out:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                total += len(chunk)
    if total == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Empty response from {url}")
    if expected_len is not None and total != expected_len:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Truncated download from {url}: got {total} of {expected_len} bytes")
    if dest.suffix == ".gz":
        try:
            verify_gzip_file(tmp)
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"Corrupt gzip from {url}: {exc}") from exc
    tmp.replace(dest)
    return final_url, total, digest.hexdigest()


def download_g2p_fallback_panels(dest: Path) -> tuple[str, int, str]:
    """Fallback if /api/panel/all/download fails: combine individual EBI G2P panels."""
    header_line = None
    rows = []
    urls_used = []
    for panel in G2P_INDIVIDUAL_PANELS:
        url = f"https://www.ebi.ac.uk/gene2phenotype/api/panel/{panel}/download"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = resp.read()
        if raw[:2] == b"\x1f\x8b":
            text = gzip.decompress(raw).decode("utf-8", errors="replace")
        else:
            text = raw.decode("utf-8", errors="replace")
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if not lines:
            continue
        if header_line is None:
            header_line = lines[0]
        rows.extend(lines[1:])
        urls_used.append(url)
    if not header_line or not rows:
        raise RuntimeError("G2P individual panel fallback returned no rows")
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    payload = ("\n".join([header_line] + rows) + "\n").encode("utf-8")
    tmp.write_bytes(payload)
    tmp.replace(dest)
    return ";".join(urls_used), len(payload), sha256_file(dest)


def run_download(force: bool = False) -> dict:
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {}
    if MANIFEST_PATH.exists():
        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    sources = manifest.get("sources", {})
    core_failures = []

    for key, filename, is_core, urls in DOWNLOAD_SPECS:
        dest = DOWNLOAD_DIR / filename
        if dest.exists() and dest.stat().st_size > 0 and not force:
            existing = sources.get(key, {})
            sha = existing.get("sha256") or sha256_file(dest)
            sources[key] = {
                "url": existing.get("url") or urls[0],
                "finalUrl": existing.get("finalUrl") or urls[0],
                "localPath": str(dest.relative_to(ROOT)),
                "retrievedAt": existing.get("retrievedAt") or utc_now(),
                "bytes": dest.stat().st_size,
                "sha256": sha,
                "coreSpine": is_core,
                "status": "ok",
            }
            print(f"[skip-existing] {key}: {dest.name} ({dest.stat().st_size:,} bytes, sha256={sha[:12]}...)")
            continue

        last_err = None
        succeeded = False
        for url in urls:
            try:
                print(f"[download] {key} <- {url}")
                final_url, nbytes, sha = download_url(url, dest)
                sources[key] = {
                    "url": url,
                    "finalUrl": final_url,
                    "localPath": str(dest.relative_to(ROOT)),
                    "retrievedAt": utc_now(),
                    "bytes": nbytes,
                    "sha256": sha,
                    "coreSpine": is_core,
                    "status": "ok",
                }
                print(f"  -> OK ({nbytes:,} bytes, sha256={sha[:12]}...)")
                succeeded = True
                break
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                print(f"  -> FAILED ({last_err})")

        if not succeeded and key == "g2p_all":
            try:
                print("[download] g2p_all <- individual panel fallback")
                final_url, nbytes, sha = download_g2p_fallback_panels(dest)
                sources[key] = {
                    "url": final_url,
                    "finalUrl": final_url,
                    "localPath": str(dest.relative_to(ROOT)),
                    "retrievedAt": utc_now(),
                    "bytes": nbytes,
                    "sha256": sha,
                    "coreSpine": is_core,
                    "status": "ok",
                }
                print(f"  -> OK fallback ({nbytes:,} bytes, sha256={sha[:12]}...)")
                succeeded = True
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                print(f"  -> FAILED fallback ({last_err})")

        if not succeeded:
            sources[key] = {
                "url": urls[0],
                "finalUrl": None,
                "localPath": str(dest.relative_to(ROOT)),
                "retrievedAt": utc_now(),
                "bytes": 0,
                "sha256": None,
                "coreSpine": is_core,
                "status": "failed" if is_core else "optional_unavailable",
                "error": last_err,
            }
            if is_core:
                core_failures.append((key, last_err))

    manifest = {
        "schemaVersion": "1.0.0",
        "updatedAt": utc_now(),
        "sources": sources,
    }
    tmp = MANIFEST_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(MANIFEST_PATH)

    if core_failures:
        print(f"ERROR: Core spine download failures: {core_failures}", file=sys.stderr)
        sys.exit(2)
    return manifest


def open_maybe_gzip(path: Path):
    with path.open("rb") as probe:
        magic = probe.read(2)
    if magic == b"\x1f\x8b":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return path.open("rt", encoding="utf-8", errors="replace")


def normalize_disease_id(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    if not s or s == "-":
        return None
    if s.startswith("MONDO:MONDO:"):
        return "MONDO:" + s.split("MONDO:MONDO:", 1)[1]
    if s.startswith("MONDO_"):
        return "MONDO:" + s[6:]
    if s.startswith("Orphanet:") or s.startswith("ORPHANET:") or s.startswith("Orphanet_"):
        code = re.split(r"[:_]", s, maxsplit=1)[1]
        return f"ORPHA:{code}"
    if s.startswith("ORPHA:"):
        return s
    if s.startswith("OMIM:") or s.startswith("MIM:"):
        code = s.split(":", 1)[1]
        return f"OMIM:{code}"
    if s.startswith("OMIM_"):
        return "OMIM:" + s[5:]
    if s.startswith("MedGen:"):
        return s
    if s.startswith("HP:") or s.startswith("HP_"):
        return "HP:" + re.split(r"[:_]", s, maxsplit=1)[1]
    return s


def load_portal_discovery_genes() -> tuple[dict, str]:
    disc_path = ROOT / "data/evidence/published/discovery.ndjson.gz"
    sha = sha256_file(disc_path)
    genes_meta = {}
    with gzip.open(disc_path, "rt", encoding="utf-8") as handle:
        for line in handle:
            rec = json.loads(line)
            if rec.get("path") == "discovery/genes.json":
                payload = json.loads(rec["content"])
                # discovery/genes.json stores list or dict of genes
                genes_obj = payload.get("genes")
                if isinstance(genes_obj, list):
                    for g in genes_obj:
                        sym = g.get("g") or g.get("s") or g.get("symbol")
                        if sym:
                            genes_meta[sym] = g
                elif isinstance(genes_obj, dict):
                    for sym, g in genes_obj.items():
                        genes_meta[sym] = g
                break
    return genes_meta, sha


def load_portal_p2g() -> tuple[dict[str, set[str]], dict[str, set[str]], str]:
    p2g_path = ROOT / "backend/data/phenotype_to_genes.tsv.gz"
    sha = sha256_file(p2g_path)
    gene_to_diseases = defaultdict(set)
    disease_to_genes = defaultdict(set)
    with gzip.open(p2g_path, "rt", encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        idx = {k: i for i, k in enumerate(header)}
        sym_i = idx["gene_symbol"]
        dis_i = idx["disease_id"]
        for line in handle:
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= max(sym_i, dis_i):
                continue
            sym = cols[sym_i].strip()
            did = normalize_disease_id(cols[dis_i])
            if sym and did:
                gene_to_diseases[sym].add(did)
                disease_to_genes[did].add(sym)
    return gene_to_diseases, disease_to_genes, sha


def load_portal_mechanism_contexts() -> tuple[dict[str, list], str]:
    mc_path = ROOT / "frontend/src/data/evidence/mechanismContexts.json"
    sha = sha256_file(mc_path)
    items = json.loads(mc_path.read_text(encoding="utf-8"))
    by_gene = defaultdict(list)
    for item in items:
        gene = item.get("gene")
        if not gene:
            continue
        by_gene[gene].append(
            {
                "id": item.get("id"),
                "disease": item.get("disease"),
                "diseaseIds": item.get("diseaseIds") or [],
                "mechanism": item.get("mechanism"),
                "scope": item.get("scope"),
                "notes": item.get("notes"),
                "sourceUrls": item.get("sourceUrls") or [],
            }
        )
    return by_gene, sha


def load_clingen_dosage() -> tuple[dict[str, dict], str]:
    path = RAW_DIR / "clingen-dosage-GRCh38.tsv"
    sha = sha256_file(path)
    out = {}
    with path.open("rt", encoding="utf-8", errors="replace") as handle:
        header = None
        for line in handle:
            if line.startswith("#Gene Symbol"):
                header = line.lstrip("#").rstrip("\n").split("\t")
                continue
            if line.startswith("#") or not line.strip():
                continue
            if header is None:
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 14:
                continue
            sym = cols[0].strip()
            if not sym:
                continue
            hi_score = safe_int(cols[4])
            hi_desc = cols[5].strip() or None
            ts_score = safe_int(cols[12])
            ts_desc = cols[13].strip() or None
            hi_dis = cols[21].strip() if len(cols) > 21 and cols[21].strip() else None
            ts_dis = cols[22].strip() if len(cols) > 22 and cols[22].strip() else None
            date_eval = cols[20].strip() if len(cols) > 20 and cols[20].strip() else None
            out[sym] = {
                "clingenHI": hi_score,
                "clingenHIDescription": hi_desc,
                "clingenHIDiseaseId": normalize_disease_id(hi_dis),
                "clingenTS": ts_score,
                "clingenTSDescription": ts_desc,
                "clingenTSDiseaseId": normalize_disease_id(ts_dis),
                "clingenDateEvaluated": date_eval,
            }
    return out, sha


def load_gnomad_constraint() -> tuple[dict[str, dict], str]:
    path = RAW_DIR / "gnomad.v4.1.constraint_metrics.tsv"
    sha = sha256_file(path)
    best = {}
    with path.open("rt", encoding="utf-8", errors="replace") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        idx = {k: i for i, k in enumerate(header)}
        i_gene = idx["gene"]
        i_tx = idx["transcript"]
        i_can = idx["canonical"]
        i_mane = idx["mane_select"]
        i_loeuf = idx["lof.oe_ci.upper"]
        i_pli = idx["lof.pLI"]
        i_misz = idx["mis.z_score"]
        for line in handle:
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= i_misz:
                continue
            gene = cols[i_gene].strip()
            if not gene:
                continue
            is_mane = cols[i_mane].strip().lower() == "true"
            is_can = cols[i_can].strip().lower() == "true"
            if not (is_mane or is_can):
                continue
            rank = 2 if is_mane else 1
            prev = best.get(gene)
            if prev is not None and prev["_rank"] >= rank:
                continue
            best[gene] = {
                "_rank": rank,
                "gnomadLoeuf": finite_float(cols[i_loeuf], 4),
                "gnomadPLi": finite_float(cols[i_pli], 4),
                "gnomadMisZ": finite_float(cols[i_misz], 4),
                "gnomadTranscript": cols[i_tx].strip() or None,
            }
    for rec in best.values():
        rec.pop("_rank", None)
    return best, sha


def load_collins_dosage(path: Path) -> tuple[dict[str, dict], int]:
    out = {}
    if not path.exists() or path.stat().st_size == 0:
        return out, 0
    count = 0
    with open_maybe_gzip(path) as handle:
        header = handle.readline().lstrip("#").rstrip("\n").split("\t")
        idx = {k.strip(): i for i, k in enumerate(header)}
        gene_col = idx.get("gene", 0)
        ph_col = idx.get("pHaplo", 1)
        pt_col = idx.get("pTriplo", 2)
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= max(gene_col, ph_col, pt_col):
                continue
            gene = cols[gene_col].strip()
            if not gene:
                continue
            out[gene] = {
                "collinsPHaplo": finite_float(cols[ph_col], 4),
                "collinsPTriplo": finite_float(cols[pt_col], 4),
            }
            count += 1
    return out, count


def load_hpo_phenotype_hpoa(path: Path) -> tuple[dict[str, dict], int]:
    """Parse phenotype.hpoa preserving exact OMIM/ORPHA disease IDs, Qualifier, Aspect, Onset, Frequency, Evidence."""
    diseases = {}
    row_count = 0
    with open_maybe_gzip(path) as handle:
        header = None
        for line in handle:
            if line.startswith("#"):
                continue
            if header is None:
                header = line.rstrip("\n").split("\t")
                idx = {k.strip(): i for i, k in enumerate(header)}
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 10:
                continue
            did = normalize_disease_id(cols[idx["database_id"]])
            if not did:
                continue
            dname = cols[idx["disease_name"]].strip() or None
            qualifier = cols[idx["qualifier"]].strip() or None
            hpo_id = cols[idx["hpo_id"]].strip()
            evidence = cols[idx["evidence"]].strip() or None
            onset = cols[idx["onset"]].strip() or None
            frequency = cols[idx["frequency"]].strip() or None
            sex = cols[idx["sex"]].strip() or None
            modifier = cols[idx["modifier"]].strip() or None
            aspect = cols[idx["aspect"]].strip() or None
            ref = cols[idx["reference"]].strip() or None
            row_count += 1

            rec = diseases.get(did)
            if rec is None:
                rec = {
                    "diseaseId": did,
                    "diseaseName": dname,
                    "phenotypes": [],
                    "excludedPhenotypes": [],
                    "inheritance": [],
                    "clinicalCourse": [],
                }
                diseases[did] = rec
            elif rec["diseaseName"] is None and dname:
                rec["diseaseName"] = dname

            entry = {
                "hpoId": hpo_id,
                "aspect": aspect,
                "qualifier": qualifier,
                "onset": onset,
                "frequency": frequency,
                "evidence": evidence,
                "sex": sex,
                "modifier": modifier,
                "reference": ref,
            }
            # Compact out None optional keys to keep gzipped JSON lean while preserving missingness cleanly
            compact = {k: v for k, v in entry.items() if v is not None}

            if qualifier == "NOT":
                rec["excludedPhenotypes"].append(compact)
            elif aspect == "I":
                rec["inheritance"].append(compact)
            elif aspect == "C":
                rec["clinicalCourse"].append(compact)
            else:
                rec["phenotypes"].append(compact)
    return diseases, row_count


def load_gencc(path: Path) -> tuple[dict[str, list], dict[str, set[str]], dict[str, str], int]:
    """Parse GenCC submissions TSV."""
    by_gene = defaultdict(list)
    disease_to_genes = defaultdict(set)
    gene_hgnc = {}
    row_count = 0
    with open_maybe_gzip(path) as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            sym = (row.get("gene_symbol") or "").strip()
            if not sym:
                continue
            row_count += 1
            hgnc = (row.get("gene_curie") or row.get("submitted_as_hgnc_id") or "").strip() or None
            if hgnc and sym not in gene_hgnc:
                gene_hgnc[sym] = hgnc
            dcurie = normalize_disease_id(row.get("disease_curie") or row.get("disease_original_curie"))
            dorig = normalize_disease_id(row.get("disease_original_curie"))
            if dcurie:
                disease_to_genes[dcurie].add(sym)
            if dorig:
                disease_to_genes[dorig].add(sym)
            by_gene[sym].append(
                {
                    "diseaseCurie": dcurie,
                    "diseaseOriginalCurie": dorig,
                    "diseaseTitle": (row.get("disease_title") or "").strip() or None,
                    "classification": (row.get("classification_title") or "").strip() or None,
                    "moi": (row.get("moi_title") or "").strip() or None,
                    "submitter": (row.get("submitter_title") or "").strip() or None,
                    "hgncId": hgnc,
                    "submittedDate": (row.get("submitted_as_date") or "").strip() or None,
                }
            )
    return by_gene, disease_to_genes, gene_hgnc, row_count


def load_g2p(path: Path) -> tuple[dict[str, list], dict[str, set[str]], dict[str, str], int]:
    """Parse EBI Gene2Phenotype CSV (handles both v2 API columns and legacy columns)."""
    by_gene = defaultdict(list)
    disease_to_genes = defaultdict(set)
    gene_hgnc = {}
    row_count = 0
    with open_maybe_gzip(path) as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            sym = (row.get("gene symbol") or row.get("gene_symbol") or "").strip()
            if not sym:
                continue
            row_count += 1
            hgnc_raw = (row.get("hgnc id") or row.get("hgnc_id") or "").strip()
            hgnc = None
            if hgnc_raw:
                hgnc = hgnc_raw if hgnc_raw.startswith("HGNC:") else f"HGNC:{hgnc_raw}"
                if sym not in gene_hgnc:
                    gene_hgnc[sym] = hgnc

            mim = (row.get("disease mim") or row.get("disease_mim") or "").strip()
            mondo = (row.get("disease MONDO") or row.get("disease_mondo") or "").strip()
            disease_ids = []
            if mim and mim.isdigit():
                did = f"OMIM:{mim}"
                disease_ids.append(did)
                disease_to_genes[did].add(sym)
            elif mim and mim.startswith("OMIM:"):
                disease_ids.append(mim)
                disease_to_genes[mim].add(sym)
            if mondo:
                md = normalize_disease_id(mondo)
                if md and md not in disease_ids:
                    disease_ids.append(md)
                    disease_to_genes[md].add(sym)

            entry = {
                "g2pId": (row.get("g2p id") or row.get("g2p_id") or "").strip() or None,
                "diseaseName": (row.get("disease name") or row.get("disease_name") or "").strip() or None,
                "diseaseIds": disease_ids,
                "allelicRequirement": (row.get("allelic requirement") or row.get("allelic_requirement") or "").strip() or None,
                "molecularMechanism": (
                    row.get("molecular mechanism")
                    or row.get("mutation consequence")
                    or row.get("molecular_mechanism")
                    or ""
                ).strip() or None,
                "molecularMechanismSupport": (row.get("molecular mechanism support") or "").strip() or None,
                "molecularMechanismCategorisation": (
                    row.get("molecular mechanism categorisation") or ""
                ).strip() or None,
                "variantConsequence": (
                    row.get("variant consequence") or row.get("mutation consequence") or ""
                ).strip() or None,
                "variantTypes": (row.get("variant types") or "").strip() or None,
                "confidence": (row.get("confidence") or row.get("confidence category") or "").strip() or None,
                "panel": (row.get("panel") or "").strip() or None,
                "crossCuttingModifier": (row.get("cross cutting modifier") or "").strip() or None,
                "hgncId": hgnc,
            }
            by_gene[sym].append({k: v for k, v in entry.items() if v is not None and v != []})
    return by_gene, disease_to_genes, gene_hgnc, row_count


def load_orphanet_epidemiology(path: Path) -> tuple[dict[str, dict], int]:
    """Parse Orphanet en_product9_prev.xml (NJDBOR & legacy JDBOR) preserving ranges and geographic scope.

    Never sums prevalence + incidence.
    """
    out = {}
    record_count = 0
    if not path.exists() or path.stat().st_size == 0:
        return out, 0
    with open_maybe_gzip(path) as handle:
        context = ET.iterparse(handle, events=("end",))
        for _event, elem in context:
            if elem.tag != "Disorder":
                continue
            code = (elem.findtext("OrphaCode") or "").strip()
            name = (elem.findtext("Name") or "").strip() or None
            if not code:
                elem.clear()
                continue
            did = f"ORPHA:{code}"
            prev_nodes = elem.findall("./DisorderPrevalenceAssociationList/DisorderPrevalenceAssociation/Prevalence")
            if not prev_nodes:
                prev_nodes = elem.findall("./PrevalenceList/Prevalence")
            prev_list = []
            for prev in prev_nodes:
                ptype = (prev.findtext("./PrevalenceType/Name") or "").strip() or None
                pqual = (prev.findtext("./PrevalenceQualification/Name") or "").strip() or None
                pclass = (prev.findtext("./PrevalenceClass/Name") or "").strip() or None
                val_moy = finite_float(prev.findtext("AverageValue") or prev.findtext("ValMoy"), 6)
                case_num = safe_int(prev.findtext("CaseNumber"))
                fam_num = safe_int(prev.findtext("FamilyNumber"))
                geo = (
                    (prev.findtext("./Country/Name") or "").strip()
                    or (prev.findtext("./PrevalenceContinent/Name") or "").strip()
                    or (prev.findtext("./PrevalenceGeographic/Name") or "").strip()
                    or None
                )
                exp_val = (prev.findtext("ExpertValidation") or "").strip().lower()
                if exp_val == "true":
                    status = "Validated"
                elif exp_val == "false":
                    status = "Not yet validated"
                else:
                    status = (prev.findtext("./PrevalenceValidationStatus/Name") or "").strip() or None

                refs = []
                for ref_assoc in prev.findall(
                    "./PrevalenceExternalReferenceSourceAssociationList/PrevalenceExternalReferenceSourceAssociation"
                ):
                    ref_val = (ref_assoc.findtext("Reference") or "").strip()
                    ref_src = (ref_assoc.findtext("./ExternalReferenceSource/Source") or "").strip()
                    if ref_val:
                        refs.append(f"{ref_src}:{ref_val}" if ref_src else ref_val)
                legacy_source = (prev.findtext("Source") or "").strip() or None
                source_str = "; ".join(refs) if refs else legacy_source

                rec = {
                    "prevalenceType": ptype,
                    "qualification": pqual,
                    "prevalenceClass": pclass,
                    "valMoyPer100k": val_moy,
                    "caseNumber": case_num,
                    "familyNumber": fam_num,
                    "geographicScope": geo,
                    "validationStatus": status,
                    "source": source_str,
                }
                prev_list.append({k: v for k, v in rec.items() if v is not None})
                record_count += 1
            if prev_list:
                out[did] = {"diseaseName": name, "records": prev_list}
            elem.clear()
    return out, record_count


def parse_gff_attrs(attr_str: str) -> dict[str, str]:
    attrs = {}
    for part in attr_str.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            attrs[k] = v
    return attrs


def load_mane_and_gencode_rna(
    gencode_comp_path: Path | None,
    gencode_attrs_path: Path | None,
    mane_rna_fna_path: Path | None,
) -> tuple[dict[str, dict], dict[str, dict], dict[str, dict], dict]:
    """Build MANE Select v1.5 structural/UTR/NMD-escape coordinates + uORF scan + GENCODE v47 NMD/NAT features.

    Returns:
      - rna_by_gene: symbol -> rnaRegulation feature dict
      - ids_by_gene: symbol -> {hgncId, ensemblGeneId, maneTranscript}
      - nmd_escape_regions: symbol -> {chrom, strand, escapeIntervals: [(start, end), ...]}
      - source_meta: provenance stats
    """
    mane_summary_path = RAW_DIR / "MANE.GRCh38.v1.5.summary.txt.gz"
    mane_gff_path = RAW_DIR / "MANE.GRCh38.v1.5.refseq_genomic.gff.gz"

    tx_to_gene = {}
    ids_by_gene = {}
    with gzip.open(mane_summary_path, "rt", encoding="utf-8") as handle:
        header = handle.readline().lstrip("#").rstrip("\n").split("\t")
        idx = {k: i for i, k in enumerate(header)}
        for line in handle:
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= idx["MANE_status"]:
                continue
            if cols[idx["MANE_status"]] != "MANE Select":
                continue
            sym = cols[idx["symbol"]].strip()
            refseq_nuc = cols[idx["RefSeq_nuc"]].strip()
            ens_gene = cols[idx["Ensembl_Gene"]].strip().split(".")[0] or None
            hgnc = cols[idx["HGNC_ID"]].strip() or None
            if sym and refseq_nuc:
                tx_to_gene[refseq_nuc] = sym
                ids_by_gene[sym] = {
                    "hgncId": hgnc,
                    "ensemblGeneId": ens_gene,
                    "maneTranscript": refseq_nuc,
                }

    # Parse MANE Select exons and CDS intervals
    tx_exons = defaultdict(list)
    tx_cds = defaultdict(list)
    tx_meta = {}
    with gzip.open(mane_gff_path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 9:
                continue
            ftype = cols[2]
            if ftype not in ("exon", "CDS"):
                continue
            attrs = parse_gff_attrs(cols[8])
            if "MANE Select" not in attrs.get("tag", ""):
                continue
            tx = attrs.get("transcript_id")
            if not tx:
                parent = attrs.get("Parent", "")
                if parent.startswith("rna-"):
                    tx = parent[4:]
            if tx not in tx_to_gene:
                continue
            chrom = cols[0]
            start = int(cols[3])
            end = int(cols[4])
            strand = cols[6]
            if tx not in tx_meta:
                tx_meta[tx] = (chrom, strand)
            if ftype == "exon":
                tx_exons[tx].append((start, end))
            else:
                tx_cds[tx].append((start, end))

    rna_by_gene = {}
    nmd_escape_regions = {}
    tx_utr5_len = {}

    for tx, sym in tx_to_gene.items():
        exons = sorted(tx_exons.get(tx, []))
        cds = sorted(tx_cds.get(tx, []))
        if not exons or not cds:
            continue
        chrom, strand = tx_meta[tx]
        cds_total = sum(e - s + 1 for s, e in cds)
        cds_no_stop = max(0, cds_total - 3)
        cds_min = cds[0][0]
        cds_max = cds[-1][1]

        # Compute 5'UTR and 3'UTR lengths & exon counts respecting strand
        utr_left_bp = 0
        utr_left_exons = 0
        utr_right_bp = 0
        utr_right_exons = 0
        for s, e in exons:
            if s < cds_min:
                seg_end = min(e, cds_min - 1)
                if seg_end >= s:
                    utr_left_bp += seg_end - s + 1
                    utr_left_exons += 1
            if e > cds_max:
                seg_start = max(s, cds_max + 1)
                if e >= seg_start:
                    utr_right_bp += e - seg_start + 1
                    utr_right_exons += 1

        if strand == "+":
            utr5_bp, utr5_ex = utr_left_bp, utr_left_exons
            utr3_bp, utr3_ex = utr_right_bp, utr_right_exons
            cds_ordered = cds  # 5' -> 3'
            exons_ordered = exons
        else:
            utr5_bp, utr5_ex = utr_right_bp, utr_right_exons
            utr3_bp, utr3_ex = utr_left_bp, utr_left_exons
            cds_ordered = list(reversed(cds))  # 5' -> 3'
            exons_ordered = list(reversed(exons))

        tx_utr5_len[tx] = utr5_bp

        # NMD-escape region: canonical Nagy & Maquat rule
        # Last coding exon + terminal 50 bp of penultimate exon (if multi-exon transcript)
        # Specifically: any PTC downstream of (last exon-exon junction - 50 bp) escapes NMD.
        escape_intervals = []
        if len(exons_ordered) == 1:
            # Single-exon gene: no exon-exon junction -> entire CDS is NMD-escape
            escape_intervals.append(cds_ordered[0])
            last_exon_cds_bp = cds_no_stop
            nmd_escape_cds_bp = cds_no_stop
            penult_50_boundary = cds_ordered[0][0] if strand == "+" else cds_ordered[0][1]
        else:
            last_exon = exons_ordered[-1]
            penult_exon = exons_ordered[-2]
            # Everything in last exon (from its 5' splice acceptor to stop codon)
            last_exon_cds_bp = 0
            nmd_escape_cds_bp = 0
            for cs, ce in cds_ordered:
                if cs >= last_exon[0] and ce <= last_exon[1]:
                    escape_intervals.append((cs, ce))
                    last_exon_cds_bp += ce - cs + 1
                    nmd_escape_cds_bp += ce - cs + 1
            # Plus final 50 bp of penultimate exon (5' of the last splice junction)
            if strand == "+":
                penult_50_start = max(penult_exon[0], penult_exon[1] - 49)
                penult_50_end = penult_exon[1]
                penult_50_boundary = penult_50_start
            else:
                penult_50_start = penult_exon[0]
                penult_50_end = min(penult_exon[1], penult_exon[0] + 49)
                penult_50_boundary = penult_50_end
            # Intersect penultimate 50 bp with CDS exons
            for cs, ce in cds_ordered:
                ov_s = max(cs, penult_50_start)
                ov_e = min(ce, penult_50_end)
                if ov_e >= ov_s:
                    escape_intervals.append((ov_s, ov_e))
                    nmd_escape_cds_bp += ov_e - ov_s + 1
            # Adjust for 3 bp stop codon
            last_exon_cds_bp = max(0, last_exon_cds_bp - 3) if last_exon_cds_bp > 0 else 0
            nmd_escape_cds_bp = min(cds_no_stop, max(0, nmd_escape_cds_bp - 3))

        nmd_escape_regions[sym] = {
            "chrom": chrom.replace("chr", ""),
            "strand": strand,
            "escapeIntervals": escape_intervals,
        }

        rna_by_gene[sym] = {
            "maneTranscript": tx,
            "chrom": chrom,
            "strand": strand,
            "cdsLengthBp": cds_no_stop,
            "exonCount": len(exons),
            "cdsExonCount": len(cds),
            "utr5LengthBp": utr5_bp,
            "utr5ExonCount": utr5_ex,
            "utr3LengthBp": utr3_bp,
            "utr3ExonCount": utr3_ex,
            "lastExonCdsBp": last_exon_cds_bp,
            "nmdEscapeCdsBp": nmd_escape_cds_bp,
            "nmdEscapeCdsFraction": round(nmd_escape_cds_bp / cds_no_stop, 4) if cds_no_stop > 0 else None,
            "penultimateExon50bpRuleCoord": penult_50_boundary,
            "nmdIsoformCount": None,
            "retainedIntronIsoformCount": None,
            "totalTranscriptCount": None,
            "overlappingAntisenseCount": None,
            "overlappingAntisenseGenes": [],
            "uorfAtgCount": None,
            "uorfCompleteCount": None,
            "uorfOverlappingCdsCount": None,
        }

    # Optional: True 5'UTR uORF ATG scan from MANE.GRCh38.v1.5.refseq_rna.fna.gz
    uorf_scanned = 0
    if mane_rna_fna_path and mane_rna_fna_path.exists() and mane_rna_fna_path.stat().st_size > 0:
        cur_tx = None
        seq_chunks = []

        def process_tx(tx_id: str | None, chunks: list[str]):
            nonlocal uorf_scanned
            if not tx_id or tx_id not in tx_to_gene:
                return
            sym = tx_to_gene[tx_id]
            rec = rna_by_gene.get(sym)
            if rec is None:
                return
            utr5_len = tx_utr5_len.get(tx_id, 0)
            seq = "".join(chunks).upper().replace("U", "T")
            if len(seq) < utr5_len + 3:
                return
            utr5 = seq[:utr5_len]
            atg_count = 0
            complete_count = 0
            overlap_count = 0
            pos = 0
            while True:
                idx = utr5.find("ATG", pos)
                if idx == -1:
                    break
                atg_count += 1
                # Walk codons in-frame from idx until stop codon or end of 5'UTR
                found_stop = False
                for j in range(idx + 3, utr5_len - 2, 3):
                    codon = utr5[j : j + 3]
                    if codon in ("TAA", "TAG", "TGA"):
                        found_stop = True
                        break
                if found_stop:
                    complete_count += 1
                else:
                    # Extends past CDS start (if out-of-frame with CDS, overlapping uORF)
                    if (utr5_len - idx) % 3 != 0:
                        overlap_count += 1
                pos = idx + 1
            rec["uorfAtgCount"] = atg_count
            rec["uorfCompleteCount"] = complete_count
            rec["uorfOverlappingCdsCount"] = overlap_count
            uorf_scanned += 1

        with open_maybe_gzip(mane_rna_fna_path) as handle:
            for line in handle:
                if line.startswith(">"):
                    process_tx(cur_tx, seq_chunks)
                    cur_tx = line[1:].split()[0].strip()
                    seq_chunks = []
                else:
                    seq_chunks.append(line.strip())
            process_tx(cur_tx, seq_chunks)

    # Optional: UCSC GENCODE v47 comprehensive GenePred + Attrs for NMD/retained_intron isoforms & antisense NAT
    gencode_genes_scanned = 0
    if (
        gencode_comp_path
        and gencode_attrs_path
        and gencode_comp_path.exists()
        and gencode_attrs_path.exists()
        and gencode_comp_path.stat().st_size > 0
        and gencode_attrs_path.stat().st_size > 0
    ):
        gc_total_tx = defaultdict(int)
        gc_nmd_tx = defaultdict(int)
        gc_ri_tx = defaultdict(int)
        # First read attrs: geneId(0), geneName(1), geneType(2), geneStatus(3), transcriptId(4), transcriptName(5), transcriptType(6)
        tx_gene_type = {}
        with open_maybe_gzip(gencode_attrs_path) as handle:
            for line in handle:
                if not line.strip():
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 7:
                    continue
                gname = cols[1].strip()
                gtype = cols[2].strip()
                tid = cols[4].strip()
                ttype = cols[6].strip()
                if not gname:
                    continue
                gc_total_tx[gname] += 1
                if ttype == "nonsense_mediated_decay":
                    gc_nmd_tx[gname] += 1
                elif ttype == "retained_intron":
                    gc_ri_tx[gname] += 1
                if tid:
                    tx_gene_type[tid] = (gname, gtype)

        # Build gene-level spans from wgEncodeGencodeCompV47: bin(0), name(1), chrom(2), strand(3), txStart(4), txEnd(5), ..., name2(12)
        gene_spans = {}  # (chrom, strand, gname) -> [min_start, max_end, gtype]
        with open_maybe_gzip(gencode_comp_path) as handle:
            for line in handle:
                if not line.strip():
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 13:
                    continue
                tid = cols[1].strip()
                chrom = cols[2].strip()
                strand = cols[3].strip()
                if "_" in chrom:  # skip alt/fix haplotypes for primary GRCh38 locus overlap
                    continue
                tstart = int(cols[4]) + 1  # GenePred 0-based -> 1-based inclusive
                tend = int(cols[5])
                gname, gtype = tx_gene_type.get(tid, (cols[12].strip(), ""))
                if not gname:
                    continue
                k = (chrom, strand, gname)
                prev = gene_spans.get(k)
                if prev is None:
                    gene_spans[k] = [tstart, tend, gtype]
                else:
                    if tstart < prev[0]:
                        prev[0] = tstart
                    if tend > prev[1]:
                        prev[1] = tend
                    if not prev[2] and gtype:
                        prev[2] = gtype

        genes_by_chrom_strand = defaultdict(list)
        coding_gene_intervals = {}
        for (chrom, strand, gname), (gstart, gend, gtype) in gene_spans.items():
            genes_by_chrom_strand[(chrom, strand)].append((gstart, gend, gname, gtype))
            if gtype == "protein_coding" and gname not in coding_gene_intervals:
                coding_gene_intervals[gname] = (chrom, strand, gstart, gend)

        # Sort opposite-strand intervals by start coordinate and compute prefix max end for fast overlap lookup
        indexed_opp = {}
        for key, items in genes_by_chrom_strand.items():
            items.sort(key=lambda x: x[0])
            starts = [x[0] for x in items]
            max_ends = []
            cur_max = 0
            for x in items:
                if x[1] > cur_max:
                    cur_max = x[1]
                max_ends.append(cur_max)
            indexed_opp[key] = (items, starts, max_ends)

        for sym, rec in rna_by_gene.items():
            if sym in gc_total_tx:
                rec["totalTranscriptCount"] = gc_total_tx[sym]
                rec["nmdIsoformCount"] = gc_nmd_tx[sym]
                rec["retainedIntronIsoformCount"] = gc_ri_tx[sym]
                gencode_genes_scanned += 1
            loc = coding_gene_intervals.get(sym)
            if loc:
                chrom, strand, gstart, gend = loc
                opp_strand = "-" if strand == "+" else "+"
                opp_data = indexed_opp.get((chrom, opp_strand))
                nat_genes = []
                if opp_data:
                    items, starts, max_ends = opp_data
                    hi = bisect_left(starts, gend + 1)
                    i = hi - 1
                    while i >= 0 and max_ends[i] >= gstart:
                        ost, oen, oname, otype = items[i]
                        if oen >= gstart and ost <= gend and oname != sym:
                            if oname not in nat_genes:
                                nat_genes.append(oname)
                        i -= 1
                nat_genes.sort()
                rec["overlappingAntisenseCount"] = len(nat_genes)
                rec["overlappingAntisenseGenes"] = nat_genes[:15]

    meta = {
        "maneSelectGenes": len(rna_by_gene),
        "uorfScannedGenes": uorf_scanned,
        "gencodeIsoformAnnotatedGenes": gencode_genes_scanned,
        "maneSummarySha256": sha256_file(mane_summary_path),
        "maneGffSha256": sha256_file(mane_gff_path),
    }
    return rna_by_gene, ids_by_gene, nmd_escape_regions, meta


def classify_clinvar_significance(sig: str):
    s = (sig or "").lower()
    if "conflicting" in s:
        return "conflicting"
    if "benign" in s:
        return None
    if "pathogenic" in s:
        return "plp"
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


def classify_clinvar_variant(vtype: str, name: str, start, stop) -> tuple[str, bool]:
    """Return (variant_class, is_nonsense_ptc)."""
    tl = (vtype or "").lower().strip()
    if tl in CNV_TYPES:
        return "structural_cnv", False
    try:
        span = abs(int(stop) - int(start)) + 1
    except (TypeError, ValueError):
        span = 0
    if tl in ("deletion", "duplication", "insertion", "indel") and span >= 50:
        return "structural_cnv", False
    text = name or ""
    if PLOF_PROT_RE.search(text):
        is_ptc = bool(NONSENSE_PTC_RE.search(text))
        return "plof", is_ptc
    if SPLICE_RE.search(text):
        return "splice", False
    if INFRAME_PROT_RE.search(text):
        return "inframe", False
    match = MISSENSE_PROT_RE.search(text)
    if match and match.group(1) != match.group(2) and match.group(2) != "Ter":
        return "missense", False
    lower = text.lower()
    if ("grch38" in lower or "hg38" in lower) and (
        span >= 50 or "x1" in lower or "x3" in lower or "del" in lower or "dup" in lower
    ):
        return "structural_cnv", False
    return "other", False


def empty_clinvar_bucket(has_mane_nmd_coords: bool) -> dict:
    return {
        "plp_total": 0,
        "plp_1star_plus": 0,
        "vus_total": 0,
        "conflicting_total": 0,
        "plof": 0,
        "nonsense_ptc": 0,
        "missense": 0,
        "splice": 0,
        "inframe": 0,
        "structural_cnv": 0,
        "other": 0,
        "nmd_escape_proxy": 0 if has_mane_nmd_coords else None,
        "nmd_escape_unknown_coords": 0,
        "ct_ga_base_edit_snv": 0,
        "base_edit_breakdown": {"C>T": 0, "G>A": 0, "A>G": 0, "T>C": 0},
    }


UNSPECIFIED_PHENOTYPE_NAMES = {
    "",
    "-",
    "not provided",
    "not specified",
    "see cases",
}


def classify_clinvar_condition_slots(
    pheno_ids_raw: str, pheno_list_raw: str = ""
) -> tuple[str, list[str]]:
    """Classify a ClinVar row's condition slots without broadcasting multi-condition aggregates.

    Returns (status, condition_ids) where status is one of:
      - 'single': unambiguous single condition slot (no '|' or ';' delimiters in PhenotypeIDS
        or PhenotypeList, non-placeholder name, and at most one distinct condition per ontology).
        Safe to index under `byCondition[cid]`.
      - 'ambiguous_multi': multiple condition slots ('|' or ';'), including mixed/unspecified/empty
        slots alongside another condition (e.g. 'not provided|OMIM:...' or '||OMIM:...'), OR >1
        distinct condition ID within the same ontology. NEVER broadcast to `byCondition[cid]`;
        route into `ambiguousMultiCondition` instead.
      - 'unspecified': single slot with no specific condition ID (e.g. 'not provided', '-', empty).
    """
    raw_ids = (pheno_ids_raw or "").strip()
    raw_list = (pheno_list_raw or "").strip()

    # Any pipe or semicolon delimiter indicates multiple condition slots (even if one slot is
    # empty or 'not provided'/'not specified') — aggregate ClinicalSignificance is ambiguous.
    if "|" in raw_ids or ";" in raw_ids or "|" in raw_list or ";" in raw_list:
        return "ambiguous_multi", []

    if (not raw_ids or raw_ids == "-") and raw_list.lower() in UNSPECIFIED_PHENOTYPE_NAMES:
        return "unspecified", []
    if raw_list and raw_list.lower() in UNSPECIFIED_PHENOTYPE_NAMES:
        return "unspecified", []

    omim_ids = []
    orpha_ids = []
    mondo_ids = []
    medgen_ids = []
    for token in raw_ids.split(","):
        t = normalize_disease_id(token)
        if not t:
            continue
        if t.startswith("OMIM:") and t not in omim_ids:
            omim_ids.append(t)
        elif t.startswith("ORPHA:") and t not in orpha_ids:
            orpha_ids.append(t)
        elif t.startswith("MONDO:") and t not in mondo_ids:
            mondo_ids.append(t)
        elif t.startswith("MedGen:") and t not in NONSPECIFIC_MEDGEN and t not in medgen_ids:
            medgen_ids.append(t)

    # Multiple distinct IDs within the same ontology in one slot is also ambiguous
    if len(omim_ids) > 1 or len(orpha_ids) > 1 or len(mondo_ids) > 1 or len(medgen_ids) > 1:
        return "ambiguous_multi", []

    chosen = []
    if omim_ids:
        chosen.append(omim_ids[0])
    if orpha_ids:
        chosen.append(orpha_ids[0])
    if not chosen and medgen_ids:
        chosen.append(medgen_ids[0])

    if not chosen:
        return "unspecified", []
    return "single", chosen


def extract_clinvar_condition_ids(pheno_ids_raw: str, pheno_list_raw: str = "") -> list[str]:
    """Return condition IDs ONLY for unambiguous single-condition ClinVar rows (empty for multi-slot/ambiguous)."""
    status, ids = classify_clinvar_condition_slots(pheno_ids_raw, pheno_list_raw)
    return ids if status == "single" else []


def parse_condition_scoped_clinvar(
    target_genes: set[str], nmd_escape_regions: dict[str, dict]
) -> tuple[dict[str, dict], int, str, dict[str, int]]:
    """Stream GRCh38 germline ClinVar variant_summary.txt.gz and aggregate gene-level,
    unambiguous single-condition (`byCondition`), and ambiguous multi-condition counts."""
    path = RAW_DIR / "variant_summary.txt.gz"
    sha = sha256_file(path)
    gene_clinvar = {}
    parsed_rows = 0
    stats = {
        "singleConditionRows": 0,
        "ambiguousMultiConditionRows": 0,
        "unspecifiedConditionRows": 0,
        "nmdEscapeKnownCoordsPlof": 0,
        "nmdEscapeUnknownCoordsPlof": 0,
    }

    def get_gene_store(sym: str) -> dict:
        store = gene_clinvar.get(sym)
        if store is None:
            has_nmd = sym in nmd_escape_regions
            store = {
                "geneLevel": empty_clinvar_bucket(has_nmd),
                "byCondition": {},
                "ambiguousMultiCondition": empty_clinvar_bucket(has_nmd),
            }
            gene_clinvar[sym] = store
        return store

    def update_bucket(
        bucket: dict,
        sig_class: str,
        stars: int,
        vclass: str,
        is_ptc: bool,
        in_nmd_escape: bool | None,
        transition_key: str | None,
    ):
        if sig_class == "plp":
            bucket["plp_total"] += 1
            if stars >= 1:
                bucket["plp_1star_plus"] += 1
            bucket[vclass] += 1
            if is_ptc:
                bucket["nonsense_ptc"] += 1
            if vclass == "plof":
                if in_nmd_escape is True and bucket["nmd_escape_proxy"] is not None:
                    bucket["nmd_escape_proxy"] += 1
                elif in_nmd_escape is None:
                    bucket["nmd_escape_unknown_coords"] += 1
            if transition_key is not None:
                bucket["ct_ga_base_edit_snv"] += 1
                bucket["base_edit_breakdown"][transition_key] += 1
        elif sig_class == "vus":
            bucket["vus_total"] += 1
        elif sig_class == "conflicting":
            bucket["conflicting_total"] += 1

    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as handle:
        header = handle.readline().lstrip("#").rstrip("\n").split("\t")
        idx = {k: i for i, k in enumerate(header)}
        i_type = idx["Type"]
        i_name = idx["Name"]
        i_gene = idx["GeneSymbol"]
        i_sig = idx["ClinicalSignificance"]
        i_pheno = idx["PhenotypeIDS"]
        i_pheno_list = idx.get("PhenotypeList")
        i_origin = idx["OriginSimple"]
        i_asm = idx["Assembly"]
        i_chr = idx["Chromosome"]
        i_start = idx["Start"]
        i_stop = idx["Stop"]
        i_rev = idx["ReviewStatus"]
        i_ref = idx["ReferenceAlleleVCF"]
        i_alt = idx["AlternateAlleleVCF"]
        min_cols = max(i_alt, i_rev, i_pheno, i_pheno_list or 0) + 1

        for line in handle:
            cols = line.rstrip("\n").split("\t")
            if len(cols) < min_cols:
                continue
            if cols[i_asm] != "GRCh38":
                continue
            origin = cols[i_origin].lower()
            if "germline" not in origin:
                continue
            gene = cols[i_gene].strip()
            if not gene or gene == "-" or ";" in gene or "," in gene:
                continue
            if gene not in target_genes:
                continue
            sig_class = classify_clinvar_significance(cols[i_sig])
            if sig_class is None:
                continue

            parsed_rows += 1
            stars = clinvar_review_stars(cols[i_rev])
            vclass, is_ptc = classify_clinvar_variant(cols[i_type], cols[i_name], cols[i_start], cols[i_stop])

            # Check transition SNVs for ABE/CBE/ADAR screening
            transition_key = None
            ref_a = cols[i_ref].upper()
            alt_a = cols[i_alt].upper()
            if len(ref_a) == 1 and len(alt_a) == 1:
                pair = f"{ref_a}>{alt_a}"
                if pair in ("C>T", "G>A", "A>G", "T>C"):
                    transition_key = pair

            # Check NMD-escape coordinate proxy for pLoF variants.
            # Missing or mismatched coordinates MUST stay None (NEVER False).
            in_nmd_escape = None
            nmd_reg = nmd_escape_regions.get(gene)
            if nmd_reg is not None and vclass == "plof":
                vchrom = cols[i_chr].replace("chr", "")
                vstart = safe_int(cols[i_start])
                vstop = safe_int(cols[i_stop])
                if vstart is not None and vstop is not None and vchrom == nmd_reg["chrom"]:
                    in_nmd_escape = any(
                        vstop >= es and vstart <= ee for es, ee in nmd_reg["escapeIntervals"]
                    )
                    if sig_class == "plp":
                        stats["nmdEscapeKnownCoordsPlof"] += 1
                else:
                    in_nmd_escape = None
                    if sig_class == "plp":
                        stats["nmdEscapeUnknownCoordsPlof"] += 1
            elif vclass == "plof" and sig_class == "plp":
                stats["nmdEscapeUnknownCoordsPlof"] += 1

            store = get_gene_store(gene)
            update_bucket(store["geneLevel"], sig_class, stars, vclass, is_ptc, in_nmd_escape, transition_key)

            pheno_list_val = cols[i_pheno_list] if i_pheno_list is not None else ""
            slot_status, cond_ids = classify_clinvar_condition_slots(cols[i_pheno], pheno_list_val)
            has_nmd = nmd_reg is not None
            if slot_status == "single":
                stats["singleConditionRows"] += 1
                for cid in cond_ids:
                    cbucket = store["byCondition"].get(cid)
                    if cbucket is None:
                        cbucket = empty_clinvar_bucket(has_nmd)
                        store["byCondition"][cid] = cbucket
                    update_bucket(cbucket, sig_class, stars, vclass, is_ptc, in_nmd_escape, transition_key)
            elif slot_status == "ambiguous_multi":
                stats["ambiguousMultiConditionRows"] += 1
                update_bucket(
                    store["ambiguousMultiCondition"],
                    sig_class,
                    stars,
                    vclass,
                    is_ptc,
                    in_nmd_escape,
                    transition_key,
                )
            else:
                stats["unspecifiedConditionRows"] += 1

    return gene_clinvar, parsed_rows, sha, stats


def load_uniprot_subcellular(path: Path) -> tuple[dict[str, dict], int]:
    """Parse reviewed human UniProt subcellular location & keywords TSV."""
    out = {}
    if not path.exists() or path.stat().st_size == 0:
        return out, 0
    row_count = 0
    with open_maybe_gzip(path) as handle:
        header = handle.readline().rstrip("\n").split("\t")
        idx = {k.strip(): i for i, k in enumerate(header)}
        i_acc = idx.get("Entry", 0)
        i_gene = idx.get("Gene Names (primary)", 1)
        i_sub = idx.get("Subcellular location [CC]", 2)
        i_kw = idx.get("Keywords", 3)

        for line in handle:
            cols = line.rstrip("\n").split("\t")
            if len(cols) <= i_gene:
                continue
            gene = cols[i_gene].strip()
            if not gene:
                continue
            # Take primary gene symbol if multiple semicolon-separated
            gene = gene.split(";")[0].strip()
            acc = cols[i_acc].strip() if len(cols) > i_acc else None
            sub_text = cols[i_sub] if len(cols) > i_sub else ""
            kw_text = cols[i_kw] if len(cols) > i_kw else ""
            combined = f"{sub_text} ; {kw_text}".lower()

            tags = []
            if "secreted" in combined:
                tags.append("secreted")
            if "extracellular" in combined:
                tags.append("extracellular")
            if "lysosom" in combined:
                tags.append("lysosome")
            if any(k in combined for k in ("membrane", "transmembrane", "cell surface", "gpi-anchor")):
                tags.append("membrane")
            if any(k in combined for k in ("nucleus", "nuclear", "chromatin", "chromosome")):
                tags.append("nuclear")
            if any(k in combined for k in ("cytoplasm", "cytosol")):
                tags.append("cytoplasmic")
            if "mitochondri" in combined:
                tags.append("mitochondrial")

            # Extract concise location phrases from CC text
            locs = []
            for m in re.finditer(r"SUBCELLULAR LOCATION:\s*([^.;{]+)", sub_text):
                phrase = m.group(1).strip()
                if phrase and phrase not in locs:
                    locs.append(phrase[:120])

            out[gene] = {
                "uniprotAccession": acc,
                "tags": tags,
                "locations": locs[:5],
            }
            row_count += 1
    return out, row_count


def load_opentargets_26_12(
    ot_dir: Path, target_genes: set[str], known_disease_ids: set[str]
) -> tuple[dict[str, dict], dict[str, dict], dict]:
    """Aggregate Open Targets 26.12 approved drugs, max clinical stage, stopped trials, and pathway comparators."""
    import pyarrow.parquet as pq

    prov_path = ot_dir / "provenance.json"
    ot_prov = json.loads(prov_path.read_text(encoding="utf-8")) if prov_path.exists() else {}

    # 1. Target ENSG -> approvedSymbol
    t_table = pq.read_table(ot_dir / "target.parquet", columns=["id", "approvedSymbol"])
    ensg_to_sym = {}
    sym_to_ensg = {}
    for ensg, sym in zip(t_table["id"].to_pylist(), t_table["approvedSymbol"].to_pylist()):
        if ensg and sym:
            ensg_to_sym[ensg] = sym
            if sym not in sym_to_ensg:
                sym_to_ensg[sym] = ensg

    # 2. Disease OT ID -> canonical OMIM / ORPHA / MONDO xrefs + therapeutic areas
    d_table = pq.read_table(
        ot_dir / "disease.parquet", columns=["id", "name", "dbXRefs", "therapeuticAreas"]
    )
    ot_dis_to_canon = defaultdict(set)
    ot_dis_name = {}
    ot_dis_areas = {}
    for did, name, xrefs, areas in zip(
        d_table["id"].to_pylist(),
        d_table["name"].to_pylist(),
        d_table["dbXRefs"].to_pylist(),
        d_table["therapeuticAreas"].to_pylist(),
    ):
        if not did:
            continue
        ot_dis_name[did] = name
        ot_dis_areas[did] = areas or []
        norm_self = normalize_disease_id(did)
        if norm_self and (norm_self.startswith("OMIM:") or norm_self.startswith("ORPHA:") or norm_self.startswith("MONDO:")):
            ot_dis_to_canon[did].add(norm_self)
        for xr in xrefs or []:
            nx = normalize_disease_id(xr)
            if nx and (nx.startswith("OMIM:") or nx.startswith("ORPHA:") or nx.startswith("MONDO:")):
                ot_dis_to_canon[did].add(nx)

    # 3. Drug metadata & drug -> target symbols (via drug_mechanism_of_action)
    dm_table = pq.read_table(
        ot_dir / "drug_molecule.parquet",
        columns=["id", "name", "drugType", "maximumClinicalStage"],
    )
    drug_info = {}
    for did, name, dtype, mstage in zip(
        dm_table["id"].to_pylist(),
        dm_table["name"].to_pylist(),
        dm_table["drugType"].to_pylist(),
        dm_table["maximumClinicalStage"].to_pylist(),
    ):
        if did:
            drug_info[did] = {"name": name, "drugType": dtype, "maxStage": mstage}

    moa_table = pq.read_table(
        ot_dir / "drug_mechanism_of_action.parquet",
        columns=["chemblIds", "actionType", "mechanismOfAction", "targets"],
    )
    drug_targets = defaultdict(set)
    drug_actions = defaultdict(set)
    for cids, action, _moa, targets in zip(
        moa_table["chemblIds"].to_pylist(),
        moa_table["actionType"].to_pylist(),
        moa_table["mechanismOfAction"].to_pylist(),
        moa_table["targets"].to_pylist(),
    ):
        syms = [ensg_to_sym[t] for t in (targets or []) if t in ensg_to_sym]
        for cid in cids or []:
            for s in syms:
                drug_targets[cid].add(s)
            if action:
                drug_actions[cid].add(action)

    # 4. Clinical reports for stopped/terminated trials + stage tracking
    cr_table = pq.read_table(
        ot_dir / "clinical_report.parquet",
        columns=[
            "id",
            "clinicalStage",
            "trialOverallStatus",
            "trialStopReasonCategories",
            "trialWhyStopped",
            "year",
            "drugs",
            "diseases",
        ],
    )
    stopped_reports = {}
    report_stage = {}
    for rid, stage, status, stop_cats, why, year, drugs, diseases in zip(
        cr_table["id"].to_pylist(),
        cr_table["clinicalStage"].to_pylist(),
        cr_table["trialOverallStatus"].to_pylist(),
        cr_table["trialStopReasonCategories"].to_pylist(),
        cr_table["trialWhyStopped"].to_pylist(),
        cr_table["year"].to_pylist(),
        cr_table["drugs"].to_pylist(),
        cr_table["diseases"].to_pylist(),
    ):
        if not rid:
            continue
        report_stage[rid] = stage
        if status in STOPPED_STATUSES or stop_cats:
            stopped_reports[rid] = {
                "reportId": rid,
                "clinicalStage": stage,
                "overallStatus": status,
                "stopReasonCategories": list(stop_cats) if stop_cats else [],
                "whyStopped": (why[:240] if isinstance(why, str) and why.strip() else None),
                "year": year,
                "drugIds": [d.get("drugId") for d in (drugs or []) if isinstance(d, dict) and d.get("drugId")],
                "diseaseIds": [
                    d.get("diseaseId") for d in (diseases or []) if isinstance(d, dict) and d.get("diseaseId")
                ],
            }

    # 5. Aggregate by target (clinical_target.parquet)
    ct_table = pq.read_table(
        ot_dir / "clinical_target.parquet",
        columns=["drugId", "targetId", "diseases", "clinicalReportIds", "maxClinicalStage"],
    )
    ot_by_gene = {}
    gene_accum = defaultdict(
        lambda: {
            "approved": {},
            "maxStage": None,
            "trialsByStage": defaultdict(int),
            "stopped": {},
            "rareDiseaseIds": set(),
            "commonExtensionIndications": set(),
        }
    )

    for drug_id, target_id, diseases, report_ids, max_stage in zip(
        ct_table["drugId"].to_pylist(),
        ct_table["targetId"].to_pylist(),
        ct_table["diseases"].to_pylist(),
        ct_table["clinicalReportIds"].to_pylist(),
        ct_table["maxClinicalStage"].to_pylist(),
    ):
        sym = ensg_to_sym.get(target_id)
        if not sym or sym not in target_genes:
            continue
        acc = gene_accum[sym]
        if max_stage and (
            acc["maxStage"] is None or STAGE_ORDER.get(max_stage, -1) > STAGE_ORDER.get(acc["maxStage"], -1)
        ):
            acc["maxStage"] = max_stage
        if max_stage:
            acc["trialsByStage"][max_stage] += 1

        d_info = drug_info.get(drug_id, {})
        canon_dids = set()
        non_rare_names = set()
        for d_item in diseases or []:
            if not isinstance(d_item, dict):
                continue
            ot_did = d_item.get("diseaseId")
            if not ot_did:
                continue
            cids = ot_dis_to_canon.get(ot_did, set())
            matched_rare = [c for c in cids if c in known_disease_ids]
            if matched_rare:
                canon_dids.update(matched_rare)
            else:
                dname = ot_dis_name.get(ot_did) or d_item.get("diseaseFromSource")
                if dname:
                    non_rare_names.add(dname)

        acc["rareDiseaseIds"].update(canon_dids)
        if non_rare_names:
            for nm in list(non_rare_names)[:5]:
                acc["commonExtensionIndications"].add(nm)

        if max_stage in ("APPROVAL", "PHASE_4"):
            acc["approved"][drug_id] = {
                "drugId": drug_id,
                "name": d_info.get("name"),
                "drugType": d_info.get("drugType"),
                "actionTypes": sorted(drug_actions.get(drug_id, set())),
                "maxClinicalStage": max_stage,
                "matchedDiseaseIds": sorted(canon_dids)[:20],
            }

        for rid in report_ids or []:
            if rid in stopped_reports and len(acc["stopped"]) < 25:
                sr = stopped_reports[rid]
                acc["stopped"][rid] = {
                    "drugId": drug_id,
                    "drugName": d_info.get("name"),
                    "clinicalStage": sr["clinicalStage"],
                    "overallStatus": sr["overallStatus"],
                    "stopReasonCategories": sr["stopReasonCategories"],
                    "whyStopped": sr["whyStopped"],
                    "year": sr["year"],
                }

    for sym, acc in gene_accum.items():
        ot_by_gene[sym] = {
            "ensemblId": sym_to_ensg.get(sym),
            "approvedDrugs": sorted(acc["approved"].values(), key=lambda x: (x["name"] or "", x["drugId"])),
            "maxClinicalStage": acc["maxStage"],
            "trialsByStage": dict(sorted(acc["trialsByStage"].items())),
            "terminatedOrStoppedTrials": list(acc["stopped"].values())[:20],
            "distinctDiseaseIdsWithPrograms": sorted(acc["rareDiseaseIds"])[:50],
            "commonDiseaseExtensionFlags": sorted(acc["commonExtensionIndications"])[:15],
        }

    # 6. Aggregate by disease (clinical_indication.parquet) — captures ALL targets/comparators in same disease!
    ci_table = pq.read_table(
        ot_dir / "clinical_indication.parquet",
        columns=["drugId", "diseaseId", "maxClinicalStage", "clinicalReportIds"],
    )
    dis_accum = defaultdict(
        lambda: {
            "otDiseaseIds": set(),
            "approved": {},
            "maxStage": None,
            "stopped": {},
            "comparatorTargets": defaultdict(lambda: {"maxStage": None, "drugs": set()}),
        }
    )
    for drug_id, ot_did, max_stage, report_ids in zip(
        ci_table["drugId"].to_pylist(),
        ci_table["diseaseId"].to_pylist(),
        ci_table["maxClinicalStage"].to_pylist(),
        ci_table["clinicalReportIds"].to_pylist(),
    ):
        canon_ids = [c for c in ot_dis_to_canon.get(ot_did, set()) if c in known_disease_ids]
        if not canon_ids:
            continue
        d_info = drug_info.get(drug_id, {})
        t_syms = sorted(drug_targets.get(drug_id, set()))
        for cid in canon_ids:
            acc = dis_accum[cid]
            acc["otDiseaseIds"].add(ot_did)
            if max_stage and (
                acc["maxStage"] is None or STAGE_ORDER.get(max_stage, -1) > STAGE_ORDER.get(acc["maxStage"], -1)
            ):
                acc["maxStage"] = max_stage

            for tsym in t_syms:
                trec = acc["comparatorTargets"][tsym]
                if max_stage and (
                    trec["maxStage"] is None
                    or STAGE_ORDER.get(max_stage, -1) > STAGE_ORDER.get(trec["maxStage"], -1)
                ):
                    trec["maxStage"] = max_stage
                if d_info.get("name"):
                    trec["drugs"].add(d_info["name"])

            if max_stage in ("APPROVAL", "PHASE_4"):
                acc["approved"][drug_id] = {
                    "drugId": drug_id,
                    "name": d_info.get("name"),
                    "drugType": d_info.get("drugType"),
                    "targetSymbols": t_syms,
                    "actionTypes": sorted(drug_actions.get(drug_id, set())),
                    "maxClinicalStage": max_stage,
                }

            for rid in report_ids or []:
                if rid in stopped_reports and len(acc["stopped"]) < 20:
                    sr = stopped_reports[rid]
                    acc["stopped"][rid] = {
                        "drugId": drug_id,
                        "drugName": d_info.get("name"),
                        "targetSymbols": t_syms,
                        "clinicalStage": sr["clinicalStage"],
                        "overallStatus": sr["overallStatus"],
                        "stopReasonCategories": sr["stopReasonCategories"],
                        "whyStopped": sr["whyStopped"],
                        "year": sr["year"],
                    }

    ot_by_disease = {}
    for cid, acc in dis_accum.items():
        comp_targets = [
            {
                "targetSymbol": tsym,
                "maxClinicalStage": trec["maxStage"],
                "exampleDrugs": sorted(trec["drugs"])[:8],
            }
            for tsym, trec in sorted(
                acc["comparatorTargets"].items(),
                key=lambda kv: (-STAGE_ORDER.get(kv[1]["maxStage"] or "", -1), kv[0]),
            )
        ]
        ot_by_disease[cid] = {
            "otDiseaseIds": sorted(acc["otDiseaseIds"]),
            "approvedDrugs": sorted(acc["approved"].values(), key=lambda x: (x["name"] or "", x["drugId"])),
            "maxClinicalStage": acc["maxStage"],
            "terminatedOrStoppedTrials": list(acc["stopped"].values())[:15],
            "comparatorTargets": comp_targets[:25],
        }

    ot_meta = {
        "release": "26.12",
        "dir": str(ot_dir),
        "genesWithClinicalPrograms": len(ot_by_gene),
        "diseasesWithClinicalPrograms": len(ot_by_disease),
        "provenanceSha256": sha256_file(prov_path) if prov_path.exists() else None,
        "clinicalReportSha256": ot_prov.get("clinical_report", {}).get("sha256"),
        "clinicalIndicationSha256": ot_prov.get("clinical_indication", {}).get("sha256"),
        "clinicalTargetSha256": ot_prov.get("clinical_target", {}).get("sha256"),
    }
    return ot_by_gene, ot_by_disease, ot_meta


def run_normalize(ot_dir: Path) -> dict:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Missing {MANIFEST_PATH}. Run with --download first.")
    dl_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    dl_sources = dl_manifest.get("sources", {})

    # Verify core spine files exist
    for core_key in ("hpo_phenotype_hpoa", "gencc", "g2p_all"):
        info = dl_sources.get(core_key)
        if not info or info.get("status") != "ok":
            raise RuntimeError(f"Core spine source {core_key} unavailable in download manifest.")
        p = ROOT / info["localPath"]
        if not p.exists() or p.stat().st_size == 0:
            raise FileNotFoundError(f"Core spine file missing: {p}")

    print("[1/10] Loading portal Discovery baseline, HPO gene-disease join, and mechanism contexts...")
    portal_genes, discovery_sha = load_portal_discovery_genes()
    p2g_gene_diseases, p2g_disease_genes, p2g_sha = load_portal_p2g()
    portal_mechs, mech_sha = load_portal_mechanism_contexts()

    print("[2/10] Loading ClinGen dosage & gnomAD v4.1 constraint...")
    clingen_dosage, clingen_sha = load_clingen_dosage()
    gnomad_constraint, gnomad_sha = load_gnomad_constraint()

    print("[3/10] Loading HPO phenotype.hpoa...")
    hpoa_path = ROOT / dl_sources["hpo_phenotype_hpoa"]["localPath"]
    hpoa_diseases, hpoa_rows = load_hpo_phenotype_hpoa(hpoa_path)

    print("[4/10] Loading GenCC submissions...")
    gencc_path = ROOT / dl_sources["gencc"]["localPath"]
    gencc_by_gene, gencc_dis_genes, gencc_hgnc, gencc_rows = load_gencc(gencc_path)

    print("[5/10] Loading Gene2Phenotype (G2P)...")
    g2p_path = ROOT / dl_sources["g2p_all"]["localPath"]
    g2p_by_gene, g2p_dis_genes, g2p_hgnc, g2p_rows = load_g2p(g2p_path)

    print("[6/10] Loading Collins et al. 2022 pHaplo / pTriplo & Orphanet epidemiology...")
    collins_info = dl_sources.get("collins_2022_dosage", {})
    collins_path = ROOT / collins_info["localPath"] if collins_info.get("status") == "ok" else Path("/nonexistent")
    collins_dosage, collins_rows = load_collins_dosage(collins_path)

    orpha_info = dl_sources.get("orphanet_epidemiology", {})
    orpha_path = ROOT / orpha_info["localPath"] if orpha_info.get("status") == "ok" else Path("/nonexistent")
    orpha_epi, orpha_rows = load_orphanet_epidemiology(orpha_path)

    print("[7/10] Computing MANE v1.5 + GENCODE v47 RNA-regulation features & uORF scan...")
    gc_comp_info = dl_sources.get("gencode_v47_comp", {})
    gc_comp_path = ROOT / gc_comp_info["localPath"] if gc_comp_info.get("status") == "ok" else None
    gc_attrs_info = dl_sources.get("gencode_v47_attrs", {})
    gc_attrs_path = ROOT / gc_attrs_info["localPath"] if gc_attrs_info.get("status") == "ok" else None
    rna_info = dl_sources.get("mane_v15_rna_fna", {})
    rna_path = ROOT / rna_info["localPath"] if rna_info.get("status") == "ok" else None
    rna_by_gene, mane_ids, nmd_escape_regions, rna_meta = load_mane_and_gencode_rna(
        gc_comp_path, gc_attrs_path, rna_path
    )

    # Assemble genome-wide rare disease gene universe
    portal_gene_set = set(portal_genes.keys())
    all_genes = set(portal_gene_set) | set(gencc_by_gene.keys()) | set(g2p_by_gene.keys()) | set(CONTROL_GENES)
    # Also include any gene in portal p2g or curated mechanisms
    all_genes |= set(p2g_gene_diseases.keys()) | set(portal_mechs.keys())
    # Drop empty or malformed symbols
    all_genes = {g for g in all_genes if g and g != "-"}

    # Build unified gene <-> disease map
    gene_to_diseases = defaultdict(set)
    disease_to_genes = defaultdict(set)
    for g, dset in p2g_gene_diseases.items():
        gene_to_diseases[g].update(dset)
        for d in dset:
            disease_to_genes[d].add(g)
    for d, gset in gencc_dis_genes.items():
        for g in gset:
            gene_to_diseases[g].add(d)
            disease_to_genes[d].add(g)
    for d, gset in g2p_dis_genes.items():
        for g in gset:
            gene_to_diseases[g].add(d)
            disease_to_genes[d].add(g)
    for g, items in portal_mechs.items():
        for item in items:
            for d in item.get("diseaseIds", []):
                nd = normalize_disease_id(d)
                if nd:
                    gene_to_diseases[g].add(nd)
                    disease_to_genes[nd].add(g)

    print(f"[8/10] Parsing condition-scoped ClinVar GRCh38 germline across {len(all_genes):,} genes...")
    clinvar_by_gene, clinvar_rows, clinvar_sha, clinvar_stats = parse_condition_scoped_clinvar(
        all_genes, nmd_escape_regions
    )
    for g, cdata in clinvar_by_gene.items():
        for cid in cdata["byCondition"].keys():
            if cid.startswith("OMIM:") or cid.startswith("ORPHA:"):
                gene_to_diseases[g].add(cid)
                disease_to_genes[cid].add(g)

    print("[9/10] Loading UniProt human subcellular & secretion priors...")
    up_info = dl_sources.get("uniprot_human_subcellular", {})
    up_path = ROOT / up_info["localPath"] if up_info.get("status") == "ok" else Path("/nonexistent")
    uniprot_by_gene, uniprot_rows = load_uniprot_subcellular(up_path)

    # Known disease universe for Open Targets join
    all_disease_ids = set(hpoa_diseases.keys()) | set(disease_to_genes.keys()) | set(orpha_epi.keys())

    print(f"[10/10] Aggregating Open Targets 26.12 across {len(all_genes):,} genes & {len(all_disease_ids):,} diseases...")
    ot_by_gene, ot_by_disease, ot_meta = load_opentargets_26_12(ot_dir, all_genes, all_disease_ids)

    # Assemble final normalized gene records
    genes_out = {}
    for sym in sorted(all_genes):
        m_id = mane_ids.get(sym, {})
        hgnc_id = m_id.get("hgncId") or gencc_hgnc.get(sym) or g2p_hgnc.get(sym)
        ensg_id = m_id.get("ensemblGeneId") or ot_by_gene.get(sym, {}).get("ensemblId")
        cg = clingen_dosage.get(sym, {})
        co = collins_dosage.get(sym, {})
        gn = gnomad_constraint.get(sym, {})
        rna = rna_by_gene.get(sym)
        cv = clinvar_by_gene.get(sym)
        up = uniprot_by_gene.get(sym)
        otg = ot_by_gene.get(sym)

        genes_out[sym] = {
            "symbol": sym,
            "hgncId": hgnc_id,
            "ensemblGeneId": ensg_id,
            "inPortalDiscovery": sym in portal_gene_set,
            "diseaseIds": sorted(gene_to_diseases.get(sym, set())),
            "dosage": {
                "clingenHI": cg.get("clingenHI"),
                "clingenHIDescription": cg.get("clingenHIDescription"),
                "clingenHIDiseaseId": cg.get("clingenHIDiseaseId"),
                "clingenTS": cg.get("clingenTS"),
                "clingenTSDescription": cg.get("clingenTSDescription"),
                "clingenTSDiseaseId": cg.get("clingenTSDiseaseId"),
                "clingenDateEvaluated": cg.get("clingenDateEvaluated"),
                "collinsPHaplo": co.get("collinsPHaplo"),
                "collinsPTriplo": co.get("collinsPTriplo"),
                "pTriploNotice": "upper_tail_scrutiny_only_never_safe_ceiling_certification",
            },
            "constraint": {
                "gnomadLoeuf": gn.get("gnomadLoeuf"),
                "gnomadPLi": gn.get("gnomadPLi"),
                "gnomadMisZ": gn.get("gnomadMisZ"),
                "gnomadTranscript": gn.get("gnomadTranscript"),
            },
            "gencc": gencc_by_gene.get(sym, []),
            "g2p": g2p_by_gene.get(sym, []),
            "portalMechanismContexts": portal_mechs.get(sym, []),
            "rnaRegulation": (
                {
                    "notice": "computational_motif_hypothesis_requiring_target_cell_rnaseq_and_1_over_1_minus_f_for_diverted_precursor_splicing_only",
                    **rna,
                }
                if rna is not None
                else None
            ),
            "clinvar": (
                {
                    "notice": "variant_submission_counts_never_unique_patient_prevalence_multi_condition_rows_excluded_from_byCondition",
                    "geneLevel": cv["geneLevel"],
                    "byCondition": cv["byCondition"],
                    "ambiguousMultiCondition": cv["ambiguousMultiCondition"],
                }
                if cv is not None
                else None
            ),
            "subcellularPrior": (
                {
                    "notice": "prior_hypothesis_only_never_certifies_cross_correction",
                    **up,
                }
                if up is not None
                else None
            ),
            "openTargetsTarget": otg,
        }

    # Assemble normalized disease records (exact OMIM/ORPHA/MONDO IDs)
    diseases_out = {}
    for did in sorted(all_disease_ids):
        hpo_rec = hpoa_diseases.get(did)
        epi_rec = orpha_epi.get(did)
        ot_rec = ot_by_disease.get(did)
        dgenes = sorted(disease_to_genes.get(did, set()))
        dname = (
            (hpo_rec.get("diseaseName") if hpo_rec else None)
            or (epi_rec.get("diseaseName") if epi_rec else None)
        )
        diseases_out[did] = {
            "diseaseId": did,
            "diseaseName": dname,
            "genes": dgenes,
            "hpoAnnotations": (
                {
                    "phenotypes": hpo_rec["phenotypes"],
                    "excludedPhenotypes": hpo_rec["excludedPhenotypes"],
                    "inheritance": hpo_rec["inheritance"],
                    "clinicalCourse": hpo_rec["clinicalCourse"],
                }
                if hpo_rec is not None
                else None
            ),
            "orphanetEpidemiology": (
                {
                    "notice": "ranges_preserved_with_geographic_scope_never_sum_prevalence_and_incidence",
                    "records": epi_rec["records"],
                }
                if epi_rec is not None
                else None
            ),
            "openTargetsDisease": ot_rec,
        }

    # Build complete SHA-256 provenance map for every source
    sources_prov = {}
    for key, info in sorted(dl_sources.items()):
        rec_counts = {
            "hpo_phenotype_hpoa": hpoa_rows,
            "gencc": gencc_rows,
            "g2p_all": g2p_rows,
            "collins_2022_dosage": collins_rows,
            "orphanet_epidemiology": orpha_rows,
            "gencode_v47_comp": rna_meta["gencodeIsoformAnnotatedGenes"],
            "gencode_v47_attrs": rna_meta["gencodeIsoformAnnotatedGenes"],
            "mane_v15_rna_fna": rna_meta["uorfScannedGenes"],
            "uniprot_human_subcellular": uniprot_rows,
        }
        sources_prov[key] = {
            "url": info.get("url"),
            "finalUrl": info.get("finalUrl"),
            "localPath": info.get("localPath"),
            "retrievedAt": info.get("retrievedAt"),
            "sha256": info.get("sha256"),
            "bytes": info.get("bytes"),
            "recordCount": rec_counts.get(key, 0),
            "status": info.get("status"),
        }

    # Add local cached & read-only portal sources with exact SHA-256s
    local_sources = [
        ("clinvar_variant_summary", RAW_DIR / "variant_summary.txt.gz", clinvar_rows, "GRCh38 germline only"),
        ("clingen_dosage", RAW_DIR / "clingen-dosage-GRCh38.tsv", len(clingen_dosage), "Gene-level HI/TS; TS=0 stays unknown"),
        ("gnomad_v4_1_constraint", RAW_DIR / "gnomad.v4.1.constraint_metrics.tsv", len(gnomad_constraint), "Evolutionary constraint context only"),
        ("mane_v15_summary", RAW_DIR / "MANE.GRCh38.v1.5.summary.txt.gz", rna_meta["maneSelectGenes"], "MANE Select v1.5 transcript map"),
        ("mane_v15_gff", RAW_DIR / "MANE.GRCh38.v1.5.refseq_genomic.gff.gz", rna_meta["maneSelectGenes"], "MANE Select v1.5 exons/CDS/UTRs/NMD-escape"),
        ("portal_discovery_bundle", ROOT / "data/evidence/published/discovery.ndjson.gz", len(portal_genes), "5,285 portal Discovery genes"),
        ("portal_phenotype_to_genes", ROOT / "backend/data/phenotype_to_genes.tsv.gz", len(p2g_gene_diseases), "Frozen portal HPO gene-disease join"),
        ("portal_mechanism_contexts", ROOT / "frontend/src/data/evidence/mechanismContexts.json", sum(len(v) for v in portal_mechs.values()), "27 curated mechanism contexts across 21 genes"),
    ]
    for key, path, rcount, note in local_sources:
        sources_prov[key] = {
            "url": None,
            "localPath": str(path.relative_to(ROOT)),
            "retrievedAt": None,
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "recordCount": rcount,
            "status": "ok",
            "notes": note,
        }

    sources_prov["opentargets_26_12"] = {
        "url": "https://ftp.ebi.ac.uk/pub/databases/opentargets/platform/26.12/",
        "localPath": str(ot_dir),
        "retrievedAt": None,
        "sha256": ot_meta["provenanceSha256"],
        "clinicalReportSha256": ot_meta["clinicalReportSha256"],
        "clinicalIndicationSha256": ot_meta["clinicalIndicationSha256"],
        "clinicalTargetSha256": ot_meta["clinicalTargetSha256"],
        "recordCount": ot_meta["genesWithClinicalPrograms"],
        "diseasesWithPrograms": ot_meta["diseasesWithClinicalPrograms"],
        "status": "ok",
        "notes": "Read-only Open Targets 26.12 parquets aggregated by both diseaseId and targetId",
    }

    g2p_support_counts = defaultdict(int)
    for recs in g2p_by_gene.values():
        for rec in recs:
            sup = rec.get("molecularMechanismSupport")
            if sup:
                g2p_support_counts[sup] += 1

    generated_at = utc_now()
    summary_counts = {
        "totalGenes": len(genes_out),
        "portalGenesCovered": sum(1 for g in genes_out.values() if g["inPortalDiscovery"]),
        "newlyAddedDiseaseGenes": sum(1 for g in genes_out.values() if not g["inPortalDiscovery"]),
        "totalDiseases": len(diseases_out),
        "genesWithGenCC": sum(1 for g in genes_out.values() if g["gencc"]),
        "genesWithG2P": sum(1 for g in genes_out.values() if g["g2p"]),
        "g2pMechanismSupportCounts": dict(sorted(g2p_support_counts.items())),
        "genesWithCollinsDosage": sum(
            1 for g in genes_out.values() if g["dosage"]["collinsPHaplo"] is not None
        ),
        "genesWithClinVar": sum(1 for g in genes_out.values() if g["clinvar"] is not None),
        "clinvarSingleConditionRows": clinvar_stats["singleConditionRows"],
        "clinvarAmbiguousMultiConditionRows": clinvar_stats["ambiguousMultiConditionRows"],
        "clinvarUnspecifiedConditionRows": clinvar_stats["unspecifiedConditionRows"],
        "clinvarNmdEscapeKnownCoordsPlof": clinvar_stats["nmdEscapeKnownCoordsPlof"],
        "clinvarNmdEscapeUnknownCoordsPlof": clinvar_stats["nmdEscapeUnknownCoordsPlof"],
        "genesWithRnaRegulation": sum(1 for g in genes_out.values() if g["rnaRegulation"] is not None),
        "matchedManeTranscripts": sum(
            1
            for g in genes_out.values()
            if g["rnaRegulation"] and g["rnaRegulation"].get("maneTranscript") is not None
        ),
        "genesWithUorfScan": sum(
            1
            for g in genes_out.values()
            if g["rnaRegulation"] and g["rnaRegulation"].get("uorfAtgCount") is not None
        ),
        "genesWithGencodeNmdIsoforms": sum(
            1
            for g in genes_out.values()
            if g["rnaRegulation"] and g["rnaRegulation"].get("nmdIsoformCount") is not None
        ),
        "genesWithSubcellularPrior": sum(
            1 for g in genes_out.values() if g["subcellularPrior"] is not None
        ),
        "genesWithOpenTargetsPrograms": sum(
            1 for g in genes_out.values() if g["openTargetsTarget"] is not None
        ),
        "diseasesWithHpoAnnotations": sum(
            1 for d in diseases_out.values() if d["hpoAnnotations"] is not None
        ),
        "diseasesWithOrphanetEpidemiology": sum(
            1 for d in diseases_out.values() if d["orphanetEpidemiology"] is not None
        ),
        "diseasesWithOpenTargetsPrograms": sum(
            1 for d in diseases_out.values() if d["openTargetsDisease"] is not None
        ),
        "controlGenesPresent": [g for g in CONTROL_GENES if g in genes_out],
    }

    payload = {
        "schemaVersion": "1.0.0",
        "generatedAt": generated_at,
        "metadata": {
            "schemaVersion": "1.0.0",
            "generatedAt": generated_at,
            "counts": summary_counts,
        },
        "epistemicNotices": {
            "missingDataRule": "null_or_unknown_never_inferred_safe_or_supported",
            "pTriplo": "upper_tail_scrutiny_only_never_safe_ceiling_certification",
            "clinvar": "condition_scoped_variant_submission_counts_never_unique_patient_prevalence_multi_condition_rows_excluded_from_byCondition",
            "rnaRegulation": "computational_motif_hypothesis_requiring_target_cell_rnaseq_and_1_over_1_minus_f_for_diverted_precursor_splicing_only",
            "subcellularPrior": "uniprot_localization_prior_hypothesis_only_never_certifies_cross_correction",
            "orphanetEpidemiology": "ranges_preserved_with_geographic_scope_never_sum_prevalence_and_incidence",
        },
        "sources": sources_prov,
        "summary": summary_counts,
        "genes": genes_out,
        "diseases": diseases_out,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT_PATH.with_suffix(".gz.tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as out:
        json.dump(payload, out, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    tmp.replace(OUTPUT_PATH)

    out_bytes = OUTPUT_PATH.stat().st_size
    out_sha = sha256_file(OUTPUT_PATH)
    print(f"Wrote {OUTPUT_PATH} ({out_bytes:,} bytes, sha256={out_sha[:16]}...)")
    print("Summary:", json.dumps(payload["summary"], indent=2))
    return payload


def main():
    parser = argparse.ArgumentParser(description="Fetch and normalize genome-wide prioritisation sources.")
    parser.add_argument("--download", action="store_true", help="Download upstream raw sources (network only).")
    parser.add_argument("--normalize", action="store_true", help="Normalize local sources into normalized_features.json.gz (offline).")
    parser.add_argument("--force", action="store_true", help="Re-download existing files during --download.")
    parser.add_argument("--ot-dir", type=Path, default=DEFAULT_OT_DIR, help="Path to read-only Open Targets 26.12 parquets.")
    args = parser.parse_args()

    if not args.download and not args.normalize:
        parser.error("Specify --download or --normalize (keep download and normalization steps separate).")
    if args.download and args.normalize:
        parser.error("Do not combine --download and --normalize in a single command; run --download then --normalize.")

    if args.download:
        run_download(force=args.force)
    elif args.normalize:
        run_normalize(args.ot_dir)


if __name__ == "__main__":
    main()
