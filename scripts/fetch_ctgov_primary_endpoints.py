#!/usr/bin/env python3
"""Pillar 5b: ClinicalTrials.gov v2 posted primary-endpoint extraction & strict single-HPO mapping.

Stages (separable so only network fetching needs outbound access):
  1. --extract-candidates : Extract candidate NCT IDs + OT 26.12 tier_b_direct links and
                            the 130 curated trial snapshots (requires pyarrow).
  2. --fetch              : Politely batch-fetch posted-results (HasResults=true) studies
                            from ClinicalTrials.gov v2 API with resumable chunk caching.
  3. --parse              : Deterministically parse PRIMARY outcomes, adjudicate p-values,
                            map strictly to single clinical HPO terms with explicit rejection
                            ledger, and write ctgov_primary_endpoints.json (+ SHA-256).
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OT_DIR = Path(
    "/Users/nathanskene/Projects/Rare-Disease-Web-Portal-76-benchmark"
    "/data/evidence/raw/opentargets-26.12"
)
DEFAULT_CURATED_TRIALS = ROOT / "data/evidence/published/trials.ndjson.gz"
DEFAULT_HPO_TERMS = ROOT / "frontend/src/data/evidence/hpoTerms.json"
DEFAULT_OUT_DIR = ROOT / "data/evidence/raw/ctgov-endpoints"

CTGOV_API_BASE = "https://clinicaltrials.gov/api/v2/studies"
SCHEMA_VERSION = "ctgov-primary-endpoints/1.0.0"

CTGOV_FIELDS = ",".join([
    "protocolSection.identificationModule.nctId",
    "protocolSection.identificationModule.briefTitle",
    "protocolSection.identificationModule.officialTitle",
    "protocolSection.statusModule.overallStatus",
    "protocolSection.statusModule.whyStopped",
    "protocolSection.statusModule.startDateStruct",
    "protocolSection.designModule.studyType",
    "protocolSection.designModule.phases",
    "protocolSection.designModule.designInfo",
    "hasResults",
    "resultsSection.outcomeMeasuresModule",
])

USER_AGENT = "RareDiseaseEvidencePortal/1.0 (pillar5b-ctgov-endpoints; public research)"

REJECTION_CATEGORIES = (
    "composite_scale",
    "survival",
    "pk_pd_biomarker",
    "safety_ae",
    "unmapped_other",
)

NCT_RE = re.compile(r"NCT\d{8}")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_json(path: Path, payload: Any, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    if compact:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def normalize_hpo_id(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.startswith("HP_"):
        s = "HP:" + s[3:]
    if re.fullmatch(r"HP:\d{7}", s):
        return s
    return None


def load_clinical_hpo_terms(hpo_terms_path: Path) -> dict[str, dict[str, Any]]:
    """Load non-obsolete phenotypic abnormality HPO terms from hpoTerms.json."""
    raw = json.loads(hpo_terms_path.read_text(encoding="utf-8"))
    terms = raw.get("terms", {})
    clinical: dict[str, dict[str, Any]] = {}
    for tid, info in terms.items():
        if info.get("isPhenotypicAbnormality") is True and not info.get("obsolete"):
            clinical[tid] = {
                "label": info["label"],
                "synonyms": list(info.get("synonyms") or []),
                "parents": list(info.get("parents") or []),
            }
    return clinical


# ---------------------------------------------------------------------------
# Stage 1: Candidate NCT Extraction
# ---------------------------------------------------------------------------


def extract_candidates(
    ot_dir: Path,
    curated_trials_path: Path,
    hpo_terms_path: Path,
    out_path: Path,
) -> dict[str, Any]:
    """Extract exact tier_b_direct NCT candidates from OT 26.12 parquets + 130 curated trials."""
    import pyarrow.parquet as pq

    clinical_hpo = load_clinical_hpo_terms(hpo_terms_path)

    # 1. Targets (ENSG -> approvedSymbol), matching build_therapy_benchmark.py
    tgt_tbl = pq.read_table(ot_dir / "target.parquet", columns=["id", "approvedSymbol"])
    target_symbol = {
        tid: str(sym).strip().upper()
        for tid, sym in zip(tgt_tbl["id"].to_pylist(), tgt_tbl["approvedSymbol"].to_pylist())
        if tid and sym
    }

    # 2. Molecules (canonical parentId), matching build_therapy_benchmark.py
    mol_tbl = pq.read_table(ot_dir / "drug_molecule.parquet", columns=["id", "parentId"])
    mol_parent = {
        mid: (pid if pid else mid)
        for mid, pid in zip(mol_tbl["id"].to_pylist(), mol_tbl["parentId"].to_pylist())
        if mid
    }

    # 3. Diseases with direct HPO dbXRefs, matching build_therapy_benchmark.py
    dis_tbl = pq.read_table(ot_dir / "disease.parquet", columns=["id", "dbXRefs"])
    disease_xref_hpos: set[str] = set()
    for did, xrefs in zip(dis_tbl["id"].to_pylist(), dis_tbl["dbXRefs"].to_pylist()):
        if not xrefs:
            continue
        for xr in xrefs:
            h = normalize_hpo_id(xr)
            if h and h in clinical_hpo:
                disease_xref_hpos.add(did)
                break

    # 4. Clinical reports -> NCT ID + report-level metadata.
    # Only read flat scalar columns to avoid nested struct duplicate column name collisions.
    cr_tbl = pq.read_table(
        ot_dir / "clinical_report.parquet",
        columns=[
            "id",
            "url",
            "source",
            "clinicalStage",
            "trialPhase",
            "trialWhyStopped",
            "trialOverallStatus",
            "trialStudyType",
            "year",
        ],
    )
    report_to_nct: dict[str, str] = {}
    nct_ot_meta: dict[str, dict[str, Any]] = {}
    for rid, url, src, cstage, tphase, twhy, tstat, ttype, yr in zip(
        cr_tbl["id"].to_pylist(),
        cr_tbl["url"].to_pylist(),
        cr_tbl["source"].to_pylist(),
        cr_tbl["clinicalStage"].to_pylist(),
        cr_tbl["trialPhase"].to_pylist(),
        cr_tbl["trialWhyStopped"].to_pylist(),
        cr_tbl["trialOverallStatus"].to_pylist(),
        cr_tbl["trialStudyType"].to_pylist(),
        cr_tbl["year"].to_pylist(),
    ):
        m = NCT_RE.search(str(rid or "")) or NCT_RE.search(str(url or ""))
        if not m:
            continue
        nct_id = m.group(0)
        report_to_nct[rid] = nct_id
        nct_ot_meta[nct_id] = {
            "clinicalStage": cstage or "UNKNOWN",
            "trialPhase": tphase,
            "trialWhyStopped": twhy,
            "trialOverallStatus": tstat,
            "trialStudyType": ttype,
            "year": int(yr) if yr is not None else None,
        }

    # 5. Evidence clinical precedence filtered to exact tier_b_direct scope
    ecp_tbl = pq.read_table(
        ot_dir / "evidence_clinical_precedence.parquet",
        columns=[
            "targetId",
            "drugId",
            "diseaseId",
            "clinicalReportId",
            "clinicalStage",
        ],
    )

    links_by_nct: dict[str, set[tuple[str, str, str, str, str, str, int | None]]] = defaultdict(set)
    tier_b_direct_ecp_rows = 0
    for tid, did_drug, disease_id, report_id, cstage in zip(
        ecp_tbl["targetId"].to_pylist(),
        ecp_tbl["drugId"].to_pylist(),
        ecp_tbl["diseaseId"].to_pylist(),
        ecp_tbl["clinicalReportId"].to_pylist(),
        ecp_tbl["clinicalStage"].to_pylist(),
    ):
        if not tid or not did_drug or not disease_id:
            continue
        sym = target_symbol.get(tid)
        if not sym:
            continue
        direct_hpo = normalize_hpo_id(disease_id)
        is_direct = (direct_hpo is not None and direct_hpo in clinical_hpo) or (
            disease_id in disease_xref_hpos
        )
        if not is_direct:
            continue
        tier_b_direct_ecp_rows += 1
        nct_id = report_to_nct.get(report_id)
        if not nct_id:
            continue
        meta = nct_ot_meta[nct_id]
        stage = cstage or meta["clinicalStage"] or "UNKNOWN"
        canon_drug = mol_parent.get(did_drug, did_drug)
        links_by_nct[nct_id].add(
            (did_drug, canon_drug, disease_id, tid, sym, stage, meta["year"])
        )

    # 6. Curated trial snapshots (130 trials)
    curated_ncts: set[str] = set()
    curated_has_results_ncts: set[str] = set()
    with gzip.open(curated_trials_path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            outer = json.loads(line)
            inner = json.loads(outer["content"])
            nct_id = inner.get("nctId")
            if nct_id and NCT_RE.fullmatch(nct_id):
                curated_ncts.add(nct_id)
                if inner.get("hasResults"):
                    curated_has_results_ncts.add(nct_id)

    all_ncts = sorted(set(links_by_nct.keys()) | curated_ncts)
    candidates: dict[str, dict[str, Any]] = {}
    for nct_id in all_ncts:
        ot_links = [
            {
                "drugId": drug_id,
                "canonicalDrugId": canon_drug,
                "diseaseId": disease_id,
                "targetId": target_id,
                "targetSymbol": sym,
                "clinicalStage": stage,
                "otYear": ot_year,
            }
            for (drug_id, canon_drug, disease_id, target_id, sym, stage, ot_year) in sorted(
                links_by_nct.get(nct_id, set()),
                key=lambda x: (x[0], x[2], x[3], x[5], x[6] if x[6] is not None else -1),
            )
        ]
        candidates[nct_id] = {
            "nctId": nct_id,
            "isCuratedSnapshot": nct_id in curated_ncts,
            "curatedSnapshotHasResults": nct_id in curated_has_results_ncts,
            "inTierBDirect": nct_id in links_by_nct,
            "otTrialMeta": nct_ot_meta.get(nct_id),
            "otLinks": ot_links,
        }

    payload = {
        "schemaVersion": "ctgov-candidates/1.0.0",
        "generatedAt": utc_now_iso(),
        "sources": {
            "openTargetsDir": str(ot_dir),
            "curatedTrialsPath": str(curated_trials_path),
            "hpoTermsPath": str(hpo_terms_path),
        },
        "summary": {
            "tierBDirectEcpRows": tier_b_direct_ecp_rows,
            "tierBDirectUniqueNcts": len(links_by_nct),
            "curatedSnapshotNcts": len(curated_ncts),
            "curatedSnapshotHasResults": len(curated_has_results_ncts),
            "overlapNcts": len(set(links_by_nct.keys()) & curated_ncts),
            "totalUniqueCandidateNcts": len(all_ncts),
        },
        "nctIds": all_ncts,
        "candidates": candidates,
    }
    atomic_write_json(out_path, payload, compact=True)
    return payload


# ---------------------------------------------------------------------------
# Stage 2: ClinicalTrials.gov v2 API Resumable Batch Fetcher
# ---------------------------------------------------------------------------


def _http_get_json(url: str, timeout: int = 45, max_attempts: int = 5) -> dict[str, Any]:
    last_err: Exception | None = None
    for attempt in range(max_attempts):
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code == 404:
                raise
            if exc.code in (400, 414):
                raise
            wait_s = min(30.0, (2.0 ** attempt) * 1.5)
            time.sleep(wait_s)
        except Exception as exc:
            last_err = exc
            wait_s = min(30.0, (2.0 ** attempt) * 1.5)
            time.sleep(wait_s)
    assert last_err is not None
    raise last_err


def _fetch_batch_studies(
    nct_ids: list[str],
    sleep_s: float,
    timeout: int = 45,
) -> list[dict[str, Any]]:
    """Fetch HasResults=true studies for a list of NCT IDs, handling pagination and splitting."""
    if not nct_ids:
        return []
    studies: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        params: dict[str, Any] = {
            "filter.ids": ",".join(nct_ids),
            "filter.advanced": "AREA[HasResults]true",
            "pageSize": min(1000, max(len(nct_ids), 10)),
            "fields": CTGOV_FIELDS,
        }
        if page_token:
            params["pageToken"] = page_token
        url = f"{CTGOV_API_BASE}?{urllib.parse.urlencode(params)}"
        try:
            data = _http_get_json(url, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 414) and len(nct_ids) > 1:
                mid = len(nct_ids) // 2
                left = _fetch_batch_studies(nct_ids[:mid], sleep_s=sleep_s, timeout=timeout)
                right = _fetch_batch_studies(nct_ids[mid:], sleep_s=sleep_s, timeout=timeout)
                return left + right
            raise
        if sleep_s > 0:
            time.sleep(sleep_s)
        batch = data.get("studies") or []
        studies.extend(batch)
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return studies


def _fetch_single_study(nct_id: str, sleep_s: float, timeout: int = 45) -> dict[str, Any] | None:
    params = {"fields": CTGOV_FIELDS}
    url = f"{CTGOV_API_BASE}/{urllib.parse.quote(nct_id)}?{urllib.parse.urlencode(params)}"
    try:
        data = _http_get_json(url, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if sleep_s > 0:
        time.sleep(sleep_s)
    return data


def fetch_ctgov_chunks(
    candidates_path: Path,
    out_dir: Path,
    *,
    chunk_size: int = 80,
    sleep_s: float = 0.25,
    max_chunks: int | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Fetch posted-results studies in polite, resumable cached chunks."""
    cand_data = json.loads(candidates_path.read_text(encoding="utf-8"))
    nct_ids: list[str] = cand_data["nctIds"]
    candidates_map: dict[str, Any] = cand_data["candidates"]

    chunks_dir = out_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "fetch_state.json"

    chunks = [nct_ids[i : i + chunk_size] for i in range(0, len(nct_ids), chunk_size)]
    total_chunks = len(chunks)
    if max_chunks is not None:
        chunks = chunks[:max_chunks]

    fetched_studies_count = 0
    cached_hits = 0
    network_fetches = 0
    errors: list[dict[str, Any]] = []
    seen_returned_ncts: set[str] = set()

    started_at = utc_now_iso()
    for idx, chunk_ids in enumerate(chunks):
        chunk_file = chunks_dir / f"chunk_{idx:04d}.json.gz"
        if chunk_file.exists() and not refresh:
            try:
                with gzip.open(chunk_file, "rt", encoding="utf-8") as fh:
                    cached = json.load(fh)
                if cached.get("nctIds") == chunk_ids:
                    studies = cached.get("studies", [])
                    fetched_studies_count += len(studies)
                    cached_hits += 1
                    for s in studies:
                        nid = (
                            s.get("protocolSection", {})
                            .get("identificationModule", {})
                            .get("nctId")
                        )
                        if nid:
                            seen_returned_ncts.add(nid)
                    continue
            except (OSError, EOFError, ValueError):
                pass

        try:
            studies = _fetch_batch_studies(chunk_ids, sleep_s=sleep_s)
            network_fetches += 1
            fetched_studies_count += len(studies)
            for s in studies:
                nid = (
                    s.get("protocolSection", {})
                    .get("identificationModule", {})
                    .get("nctId")
                )
                if nid:
                    seen_returned_ncts.add(nid)
            record = {
                "chunkIndex": idx,
                "nctIds": chunk_ids,
                "retrievedAt": utc_now_iso(),
                "studyCount": len(studies),
                "studies": studies,
            }
            tmp = chunk_file.with_suffix(".tmp")
            with gzip.open(tmp, "wt", encoding="utf-8") as fh:
                json.dump(record, fh, ensure_ascii=False, separators=(",", ":"))
            tmp.replace(chunk_file)
        except Exception as exc:
            errors.append({"chunkIndex": idx, "nctCount": len(chunk_ids), "error": str(exc)[:300]})

        if (idx + 1) % 25 == 0 or (idx + 1) == len(chunks):
            state = {
                "startedAt": started_at,
                "updatedAt": utc_now_iso(),
                "chunkSize": chunk_size,
                "totalChunks": total_chunks,
                "processedChunks": idx + 1,
                "cachedChunkHits": cached_hits,
                "networkChunkFetches": network_fetches,
                "fetchedHasResultsStudies": fetched_studies_count,
                "errors": errors,
            }
            atomic_write_json(state_path, state)
            print(
                f"[fetch] {idx + 1}/{len(chunks)} chunks "
                f"(cached={cached_hits}, net={network_fetches}, hasResults={fetched_studies_count}, err={len(errors)})",
                flush=True,
            )

    # Single-study fallback for any curated snapshot that should have results but wasn't returned
    curated_fallback_file = chunks_dir / "curated_fallback.json.gz"
    missing_curated = [
        nid
        for nid, c in candidates_map.items()
        if c.get("isCuratedSnapshot") and c.get("curatedSnapshotHasResults") and nid not in seen_returned_ncts
    ]
    fallback_studies: list[dict[str, Any]] = []
    if missing_curated:
        for nid in sorted(missing_curated):
            try:
                study = _fetch_single_study(nid, sleep_s=sleep_s)
                if study and study.get("hasResults"):
                    fallback_studies.append(study)
            except Exception as exc:
                errors.append({"curatedFallbackNct": nid, "error": str(exc)[:300]})
        tmp = curated_fallback_file.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump(
                {
                    "retrievedAt": utc_now_iso(),
                    "requestedNcts": sorted(missing_curated),
                    "studies": fallback_studies,
                },
                fh,
                ensure_ascii=False,
                separators=(",", ":"),
            )
        tmp.replace(curated_fallback_file)

    final_state = {
        "startedAt": started_at,
        "completedAt": utc_now_iso(),
        "chunkSize": chunk_size,
        "totalChunks": total_chunks,
        "processedChunks": len(chunks),
        "cachedChunkHits": cached_hits,
        "networkChunkFetches": network_fetches,
        "fetchedHasResultsStudies": fetched_studies_count + len(fallback_studies),
        "curatedFallbackRequested": len(missing_curated),
        "curatedFallbackFetched": len(fallback_studies),
        "errors": errors,
    }
    atomic_write_json(state_path, final_state)
    return final_state


# ---------------------------------------------------------------------------
# Stage 3: Deterministic Parsing, P-Value Adjudication & Strict Single-HPO Mapping
# ---------------------------------------------------------------------------

# Comparator + number regex supporting:
#   <0.0001, <.0001, p = 0.04, P <= 0.05, > 0.05, =0.6364, 1.2e-5, 2.3 x 10^-4, 0.12
_SCI_TIMES_RE = re.compile(
    r"^(?:p\s*[-]?\s*(?:value)?\s*)?"
    r"(<=|>=|≤|≥|<|>|=)?\s*"
    r"(\d+(?:\.\d+)?|\.\d+)\s*"
    r"(?:[x×\*]\s*10\s*\^?\s*\(?\s*([+-]?\d+)\s*\)?)"
    r"\s*$",
    re.IGNORECASE,
)

_STD_PVAL_RE = re.compile(
    r"^(?:p\s*[-]?\s*(?:value)?\s*)?"
    r"(<=|>=|≤|≥|<|>|=)?\s*"
    r"([+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?)"
    r"\s*$",
    re.IGNORECASE,
)

_COMP_NORM = {
    None: "=",
    "=": "=",
    "<": "<",
    "<=": "<=",
    "≤": "<=",
    ">": ">",
    ">=": ">=",
    "≥": ">=",
}


def parse_p_value(raw: Any) -> dict[str, Any]:
    """Deterministically parse a ClinicalTrials.gov pValue string.

    Returns dict with:
      - pNumeric: float in [0, 1] or None
      - pComparator: '=', '<', '<=', '>', '>=' or None
      - significance: 'lt_0_05' | 'gte_0_05' | 'ambiguous_bound' | 'unparseable'
    """
    if raw is None or isinstance(raw, bool):
        return {"pNumeric": None, "pComparator": None, "significance": "unparseable"}
    if isinstance(raw, (int, float)):
        val = float(raw)
        if not math.isfinite(val) or val < 0.0 or val > 1.0:
            return {"pNumeric": None, "pComparator": None, "significance": "unparseable"}
        sig = "lt_0_05" if val < 0.05 else "gte_0_05"
        return {"pNumeric": val, "pComparator": "=", "significance": sig}

    s = str(raw).strip()
    if not s:
        return {"pNumeric": None, "pComparator": None, "significance": "unparseable"}
    # Strip surrounding parentheses or trailing footnote asterisks/daggers
    s = re.sub(r"^\((.*)\)$", r"\1", s).strip()
    s = re.sub(r"[*†‡§]+$", "", s).strip()
    # Normalize rare CT.gov spacing typo after decimal point (e.g. "0. 9818")
    s = re.sub(r"(?<=\d)\.\s+(?=\d)", ".", s)

    comp: str | None = None
    val: float | None = None

    m_sci = _SCI_TIMES_RE.match(s)
    if m_sci:
        comp = _COMP_NORM[m_sci.group(1)]
        mantissa = float(m_sci.group(2))
        exp = int(m_sci.group(3))
        val = mantissa * (10.0 ** exp)
    else:
        m_std = _STD_PVAL_RE.match(s)
        if m_std:
            comp = _COMP_NORM[m_std.group(1)]
            val = float(m_std.group(2))

    if val is None or not math.isfinite(val) or val < 0.0 or val > 1.0:
        return {"pNumeric": None, "pComparator": None, "significance": "unparseable"}

    # Strict mathematical guarantee relative to alpha = 0.05:
    if comp in ("=", "<=", "<") and val < 0.05:
        sig = "lt_0_05"
    elif comp == "<" and val == 0.05:
        sig = "lt_0_05"
    elif comp in ("=", ">=", ">") and val >= 0.05:
        sig = "gte_0_05"
    else:
        # e.g., '<=0.05', '<0.10', '>0.01' — cannot prove strict <0.05 or >=0.05
        sig = "ambiguous_bound"

    return {"pNumeric": val, "pComparator": comp, "significance": sig}


def parse_start_year_and_decade(
    start_date_str: str | None, fallback_year: int | None = None
) -> tuple[int | None, str]:
    year: int | None = None
    if start_date_str and isinstance(start_date_str, str):
        m = re.match(r"^\s*(\d{4})\b", start_date_str)
        if m:
            y = int(m.group(1))
            if 1900 <= y <= 2100:
                year = y
    if year is None and isinstance(fallback_year, int) and 1900 <= fallback_year <= 2100:
        year = fallback_year
    if year is None:
        return None, "unknown"
    if year < 2000:
        return year, "pre-2000"
    if year < 2010:
        return year, "2000s"
    if year < 2020:
        return year, "2010s"
    return year, "2020s"


# --- Rejection regexes (explicit, word-boundary safe, ordered) ---

_SAFETY_AE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("teae_ae_sae", re.compile(
        r"\b(?:tea?es?|sae?s?|traes?|adverse\s+(?:events?|reactions?|effects?|drug\s+reactions?)"
        r"|serious\s+adverse|treatment[- ]emergent|treatment[- ]related\s+adverse"
        r"|adverse\s+event\s+rate|incidence\s+of\s+(?:any\s+)?(?:ae|aes|sae|saes|teae|teaes|adverse))\b",
        re.IGNORECASE,
    )),
    ("dlt_mtd_rp2d", re.compile(
        r"\b(?:dlts?|dose[- ]limiting\s+toxicit(?:y|ies)|maximum\s+tolerated\s+dose|\bmtd\b"
        r"|recommended\s+phase\s*(?:2|ii)\s*dose|\brp2d\b|dose\s+escalation)\b",
        re.IGNORECASE,
    )),
    ("safety_tolerability_toxicity", re.compile(
        r"\b(?:safety|tolerability|toxicit(?:y|ies)|ctcae|grade\s*[345]\b|grade\s*≥?\s*3"
        r"|discontinu(?:ed|ation)\s+(?:of\s+)?(?:study\s+)?(?:treatment|drug|therapy|medication)?\s*due\s+to\s+(?:an?\s+)?(?:ae|aes|sae|teae|adverse|safety|toxicity)"
        r"|withdrawal\s+due\s+to\s+(?:an?\s+)?(?:ae|adverse|safety|toxicity)"
        r"|infusion[- ]related\s+reaction|injection[- ]site\s+reaction"
        r"|hypersensitivity\s+reaction|anaphylaxis\s+rate"
        r"|by\s+maximum\s+(?:ctcae\s+)?grade|worst[- ]case\s+(?:on[- ]therapy|chemistry|hematology|laboratory)"
        r"|marked(?:ly)?\s+abnormal|\bmas\b\s+in\s+(?:serum|clinical|hematology|laboratory|vital|ecg)"
        r"|consecutive\s+elevations\s+in\s+(?:alanine|aspartate|alt|ast|bilirubin).*(?:uln|upper\s+limit))\b",
        re.IGNORECASE,
    )),
    ("generic_safety_labs_vitals", re.compile(
        r"\b(?:clinically\s+significant\s+(?:abnormalities|changes)\s+in\s+(?:laboratory|vital\s+signs|ecg)"
        r"|number\s+of\s+participants\s+with\s+(?:abnormal\s+laboratory|laboratory\s+abnormalities|vital\s+sign\s+abnormalities|ecg\s+abnormalities)"
        r"|serum\s+chemistry|clinical\s+chemistry|chemistry\s+panel|hematology\s+panel"
        r"|clinical\s+findings\s+in\s+electrocardiogram)\b",
        re.IGNORECASE,
    )),
]

_PK_PD_BIOMARKER_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("pk_parameters", re.compile(
        r"\b(?:pharmacokinetics?|\bpk\b|auc(?:0[-–](?:t|inf|tau|last|24|12|8|∞)|\(?0[-–](?:inf|t|tau|last)\)?|_?(?:inf|last|tau|0t|0inf))?"
        r"|area\s+under\s+the\s+(?:plasma|serum|blood|concentration)[- ]?(?:time)?\s*curve"
        r"|cmax|c_?max|cmin|c_?min|ctrough|c_?trough|tmax|t_?max|t1/2|t½|half[- ]life"
        r"|apparent\s+clearance|oral\s+clearance|total\s+clearance|renal\s+clearance"
        r"|volume\s+of\s+distribution|bioavailability|bioequivalence"
        r"|(?:plasma|serum|blood|trough|peak|steady[- ]state)\s+(?:drug\s+)?concentrations?\s+of\b"
        r"|drug\s+concentrations?|systemic\s+exposure)\b",
        re.IGNORECASE,
    )),
    ("pd_target_engagement_biomarker", re.compile(
        r"\b(?:pharmacodynamics?|\bpd\b|target\s+engagement|receptor\s+occupancy"
        r"|biomarkers?|mrna\s+(?:level|expression)|gene\s+expression|expression\s+level\s+of|knockdown"
        r"|ihc\s+positive|fdg[- ]pet|amyloid\s+pet|tau\s+pet|suvr|centiloid|neurofilament\s+light|\bnfl\b"
        r"|amyloid\s+beta|csf\s+(?:tau|a?beta|abeta|amyloid|htt|huntingtin|sod1|protein)"
        r"|cerebrospinal\s+fluid\s*\(?csf\)?\s+concentration)\b",
        re.IGNORECASE,
    )),
    ("immunogenicity_vaccines", re.compile(
        r"\b(?:immunogenicity|anti[- ]drug\s+antibod(?:y|ies)|\bada\b|neutralizing\s+antibod(?:y|ies)|\bnab\b"
        r"|antibody\s+(?:titer|titre|response|concentration)|seroconversion|seroprotection"
        r"|geometric\s+mean\s+(?:titer|titre|fold\s+rise|concentration)|\bgmt\b|\bgmc\b|\bgmfr\b"
        r"|hemagglutination\s+inhibition|\bhai\b\s+titer)\b",
        re.IGNORECASE,
    )),
    ("viral_microbial_load", re.compile(
        r"\b(?:viral\s+load|hiv[- ]?1\s+rna|hcv\s+rna|hbv\s+dna|sars[- ]cov[- ]2\s+rna"
        r"|sustained\s+virologic(?:al)?\s+response|\bsvr12\b|\bsvr24\b|virologic\s+(?:suppression|response|failure)"
        r"|microbiological\s+(?:cure|eradication|response)|bacterial\s+eradication)\b",
        re.IGNORECASE,
    )),
]

_SURVIVAL_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("os_pfs_efs_dfs", re.compile(
        r"\b(?:overall\s+survival|progression[- ]free\s+survival|event[- ]free\s+survival"
        r"|disease[- ]free\s+survival|recurrence[- ]free\s+survival|relapse[- ]free\s+survival"
        r"|metastasis[- ]free\s+survival|invasive\s+disease[- ]free\s+survival"
        r"|failure[- ]free\s+survival|leukemia[- ]free\s+survival|transplant[- ]free\s+survival"
        r"|amputation[- ]free\s+survival|ventilator[- ]free\s+survival|hospitalization[- ]free\s+survival"
        r"|cancer[- ]specific\s+survival|survival\s+(?:rate|time|probability|status)"
        r"|remaining\s+alive\s+and\s+progression[- ]free|^survival$"
        r"|\bos\b(?=\s*(?:\)|$|rate|at\b|in\b|time|from\b))|\bpfs\b|\befs\b|\bdfs\b|\brfs\b|\bidfs\b)\b",
        re.IGNORECASE,
    )),
    ("mortality_death", re.compile(
        r"\b(?:all[- ]cause\s+(?:mortality|death)|cardiovascular\s+(?:mortality|death)"
        r"|mortality(?:\s+rate)?|time\s+to\s+death|number\s+of\s+deaths|incidence\s+of\s+death"
        r"|death\s+from\s+any\s+cause|case\s+fatality|fatality\s+rate|and/or\s+death|[- ]related\s+death)\b",
        re.IGNORECASE,
    )),
    ("oncology_tte", re.compile(
        r"\b(?:time\s+to\s+(?:disease\s+)?progression|\bttp\b|time\s+to\s+treatment\s+failure|\bttf\b"
        r"|time\s+to\s+next\s+treatment|duration\s+of\s+response|\bdor\b)\b",
        re.IGNORECASE,
    )),
]

_COMPOSITE_SCALE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("alsfrs", re.compile(r"\balsfrs(?:[- ]?r)?\b|amyotrophic\s+lateral\s+sclerosis\s+functional\s+rating", re.IGNORECASE)),
    ("6mwt", re.compile(r"\b(?:6[- ]?mwt|6[- ]?mwd|six[- ]minute\s+walk|6[- ]minute\s+walk|2[- ]?mwt|two[- ]minute\s+walk|12[- ]?mwt)\b", re.IGNORECASE)),
    ("chop_intend", re.compile(r"\bchop[- ]?intend\b|children'?s\s+hospital\s+of\s+philadelphia\s+infant\s+test", re.IGNORECASE)),
    ("mace", re.compile(r"\bmace\b|major\s+adverse\s+(?:cardiac|cardiovascular)\s+events?", re.IGNORECASE)),
    ("rheum_composite", re.compile(
        r"\b(?:acr\s*(?:20|50|70|90|n)|das[- ]?28|sdai|cdai|haq[- ]?di|basdai|basfi|asdas"
        r"|asas\s*(?:20|40)|sledai|sri[- ]?4|bicla|bilag|essdai|esspri)\b",
        re.IGNORECASE,
    )),
    ("derm_composite", re.compile(
        r"\b(?:pasi(?:\s*(?:50|75|90|100))?|psoriasis\s+area\s+and\s+severity|easi(?:\s*(?:50|75|90))?"
        r"|scorad|\biga\b|\bpga\b|\bspga\b|investigator'?s?\s+global\s+assessment"
        r"|physician'?s?\s+global\s+assessment|dlqi|bsa\s+x\s+iga)\b",
        re.IGNORECASE,
    )),
    ("psych_composite", re.compile(
        r"\b(?:madrs|montgomery[- ]?asberg|ham[- ]?d(?:17|21|24)?|hamilton\s+(?:depression|anxiety)"
        r"|ham[- ]?a|phq[- ]?9|bdi[- ]?(?:ii|2)?|ymrs|panss|bprs|\bcgi(?:[- ]?[sic])?\b"
        r"|clinical\s+global\s+impression|c[- ]?ssrs|y[- ]?bocs|gad[- ]?7|caps[- ]?5|pcl[- ]?5"
        r"|cdrs[- ]?r|qids[- ]?(?:sr|c)|beck\s+depression|brief\s+psychiatric\s+rating)\b",
        re.IGNORECASE,
    )),
    ("neuro_movement_composite", re.compile(
        r"\b(?:(?:mds[- ]?)?updrs|unified\s+parkinson'?s?\s+disease\s+rating|hoehn\s+and\s+yahr|pdq[- ]?39"
        r"|uhdrs|unified\s+huntington'?s?|total\s+functional\s+capacity|\bsara\b|icars|mfars|\bfars\b"
        r"|bfmdrs|twstrs|ygtss|nis[- ]?ll|mnis\+7|nis\+7)\b",
        re.IGNORECASE,
    )),
    ("dementia_cognitive_composite", re.compile(
        r"\b(?:adas[- ]?cog|alzheimer'?s?\s+disease\s+assessment\s+scale|cdr[- ]?sb"
        r"|clinical\s+dementia\s+rating|mmse|mini[- ]mental\s+state|moca|adcs[- ]?(?:adl|cgic|pacc)"
        r"|cibic\+?|npi[- ]?q?|neuropsychiatric\s+inventory|iadrs)\b",
        re.IGNORECASE,
    )),
    ("neuromuscular_peds_composite", re.compile(
        r"\b(?:nsaa|north\s+star\s+ambulatory|hine(?:[- ]?2)?|hfmse|hammersmith\s+functional"
        r"|rulm|revised\s+upper\s+limb|mfm[- ]?(?:20|32)?|motor\s+function\s+measure"
        r"|bayley|bsid[- ]?(?:iii|3|iv|4)?|gmfm|peabody|vineland|griffiths|weefim|\bfim\b"
        r"|barthel\s+index|modified\s+rankin|\bmrs\b|nihss|nih\s+stroke\s+scale)\b",
        re.IGNORECASE,
    )),
    ("ms_composite", re.compile(
        r"\b(?:edss|expanded\s+disability\s+status|msfc|t25fw|timed\s+25[- ]foot\s+walk|9[- ]?hpt|sdmt|pasat)\b",
        re.IGNORECASE,
    )),
    ("cardiac_hf_composite", re.compile(
        r"\b(?:kccq|kansas\s+city\s+cardiomyopathy|mlhfq|nyha|new\s+york\s+heart\s+association"
        r"|win\s+ratio|heart\s+failure\s+hospitalization\s+or\s+death|cv\s+death\s+or\s+hf)\b",
        re.IGNORECASE,
    )),
    ("gi_pulm_uro_msk_composite", re.compile(
        r"\b(?:mayo\s+(?:clinic\s+)?score|partial\s+mayo|harvey[- ]bradshaw|ses[- ]cd|uceis|ibdq"
        r"|inflammatory\s+bowel\s+disease\s+questionnaire|brief\s+pain\s+inventory|\bbpi[- ]?sf\b"
        r"|roland[- ]morris|rmdq|health\s+assessment\s+questionnaire|diepss"
        r"|sf[- ]?36|eq[- ]?5d|promis|eortc\s+qlq|fact[- ]?[gbpl]|facit|pedsql|sgrq"
        r"|st\.?\s*george'?s?\s+respiratory|asthma\s+control\s+(?:questionnaire|test)|\bacq\b|\baqlq\b"
        r"|snot[- ]?22|ipss|iief|womac|koos|hoos|oswestry|\bodi\b|fiq|epworth\s+sleepiness"
        r"|pittsburgh\s+sleep\s+quality|psqi|insomnia\s+severity\s+index)\b",
        re.IGNORECASE,
    )),
    ("oncology_response_composite", re.compile(
        r"\b(?:recist|objective\s+(?:tumor\s+)?response(?:\s+rate)?|overall\s+objective\s+response"
        r"|\borr\b|overall\s+response\s+rate|tumor\s+response(?:\s+rate)?"
        r"|complete\s+response\s+rate|pathologic(?:al)?\s+complete\s+response|\bpcr\b"
        r"|disease\s+control\s+rate|\bdcr\b|clinical\s+benefit\s+rate|\bcbr\b"
        r"|major\s+molecular\s+response|\bmmr\b|complete\s+cytogenetic\s+response"
        r"|complete\s+hematologic\s+response|best\s+overall\s+response|ecog|karnofsky|\bkps\b)\b",
        re.IGNORECASE,
    )),
    ("generic_composite_or_qol", re.compile(
        r"\b(?:composite\s+(?:endpoint|outcome|score|index|measure|event|of)"
        r"|quality\s+of\s+life|\bqol\b|\bhrqol\b|patient[- ]reported\s+outcome\s+(?:scale|score|composite)"
        r"|clinical\s+worsening|clinical\s+deterioration|global\s+impression|patient\s+global\s+assessment"
        r"|total\s+(?:symptom|severity|activity|disability|functional)\s+score"
        r"|functional\s+(?:rating|assessment)\s+scale|disease\s+activity\s+(?:score|index))\b",
        re.IGNORECASE,
    )),
]

# Strip trailing population / indication clause before single-HPO matching so we never
# map the patient cohort's indication instead of the measured primary endpoint.
_POPULATION_CLAUSE_RE = re.compile(
    r"\b(?:in|among)\s+(?:(?:adult|pediatric|paediatric|elderly|older|young|male|female|healthy|"
    r"hospitalized|ambulatory|newly\s+diagnosed|treatment[- ]naive|previously\s+treated|"
    r"refractory|relapsed|chronic|acute|severe|moderate|mild)\s+)*"
    r"(?:patients?|participants?|subjects?|individuals?|adults?|children|infants?|neonates?|"
    r"adolescents?|volunteers?|men|women|people)\s+(?:with|who\s+have|having|suffering\s+from|diagnosed\s+with)\b.*$",
    re.IGNORECASE,
)

# Auditable deterministic physiological / single-organ endpoint rules -> verified HPO IDs
# Every target hpoId MUST exist in clinical_hpo (validated at runtime!).
SINGLE_HPO_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    # Pulmonary function (specific single physiological measures)
    ("forced_vital_capacity", "HP:0032341", re.compile(
        r"\b(?:forced\s+vital\s+capacity|\bfvc\b(?!\s*/\s*fev)|\bppfvc\b|%?\s*predicted\s+fvc)\b",
        re.IGNORECASE,
    )),
    ("fev1", "HP:0032342", re.compile(
        r"\b(?:forced\s+expiratory\s+volume\s+in\s+(?:1|one)\s+second|\bfev\s*1\b(?!\s*/\s*fvc)|\bppfev1\b)\b",
        re.IGNORECASE,
    )),
    # Cardiac single-organ physiological measures
    ("lvef", "HP:0012664", re.compile(
        r"\b(?:left\s+ventricular\s+ejection\s+fraction|\blvef\b|ejection\s+fraction)\b",
        re.IGNORECASE,
    )),
    ("qtc_interval", "HP:0005184", re.compile(
        r"\b(?:qtc[fb]?\s+interval|qt\s+prolongation|prolonged\s+qtc)\b",
        re.IGNORECASE,
    )),
    ("blood_pressure_hypertension", "HP:0000822", re.compile(
        r"\b(?:(?:systolic|diastolic|mean\s+arterial|ambulatory|seated|sitting|trough)\s+blood\s+pressure"
        r"|\bsbp\b|\bdbp\b|\bmsdbp\b|\bmssbp\b|blood\s+pressure\s+(?:reduction|lowering|control|change)"
        r"|arterial\s+hypertension)\b",
        re.IGNORECASE,
    )),
    ("pulmonary_arterial_hypertension", "HP:0002092", re.compile(
        r"\b(?:pulmonary\s+vascular\s+resistance|mean\s+pulmonary\s+arter(?:y|ial)\s+pressure|\bmpap\b)\b",
        re.IGNORECASE,
    )),
    ("atrial_fibrillation", "HP:0005110", re.compile(
        r"\b(?:atrial\s+fibrillation\s+(?:recurrence|burden|episode|free)|recurrence\s+of\s+atrial\s+fibrillation)\b",
        re.IGNORECASE,
    )),
    # Hematology single-organ lab measures
    ("platelet_count", "HP:0001873", re.compile(
        r"\b(?:platelet\s+(?:count|response|concentration)|thrombocytopenia)\b",
        re.IGNORECASE,
    )),
    ("hemoglobin_anemia", "HP:0001903", re.compile(
        r"\b(?:(?:blood|serum|mean|change\s+in)\s+h(?:a)?emoglobin(?!\s*a1c)\b|h(?:a)?emoglobin\s+(?:level|concentration|response|increase|change)(?!\s*a1c)|\bhgb\b|\bhb\b(?=\s+(?:level|concentration|response|change|increase))|anemia)\b",
        re.IGNORECASE,
    )),
    ("neutrophil_count", "HP:0001875", re.compile(
        r"\b(?:(?:absolute\s+)?neutrophil\s+count|\banc\b|neutropenia|febrile\s+neutropenia)\b",
        re.IGNORECASE,
    )),
    ("ferritin", "HP:0003281", re.compile(
        r"\b(?:serum\s+ferritin|ferritin\s+(?:level|concentration|change|reduction))\b",
        re.IGNORECASE,
    )),
    ("bleeding_rate", "HP:0001892", re.compile(
        r"\b(?:annualized\s+bleeding\s+rate|\babr\b|bleeding\s+(?:episodes?|events?|rate)|major\s+bleeding)\b",
        re.IGNORECASE,
    )),
    # Renal single-organ physiological measures
    ("egfr", "HP:0012213", re.compile(
        r"(?:(?i:\b(?:estimated\s+)?glomerular\s+filtration\s+rate\b)|\beGFR\b|\bGFR\b)"
    )),
    ("serum_creatinine", "HP:0003259", re.compile(
        r"\b(?:serum\s+creatinine|creatinine\s+clearance)\b",
        re.IGNORECASE,
    )),
    ("proteinuria", "HP:0000093", re.compile(
        r"\b(?:proteinuria|urine\s+protein[- ]to[- ]creatinine\s+ratio|\bupcr\b|urinary\s+protein)\b",
        re.IGNORECASE,
    )),
    ("albuminuria", "HP:0012592", re.compile(
        r"\b(?:albuminuria|urine\s+albumin[- ]to[- ]creatinine\s+ratio|\buacr\b|microalbuminuria)\b",
        re.IGNORECASE,
    )),
    ("hyperoxaluria", "HP:0003159", re.compile(
        r"\b(?:urinary\s+oxalate|urine\s+oxalate|24[- ]hour\s+urinary\s+oxalate|hyperoxaluria)\b",
        re.IGNORECASE,
    )),
    # Hepatobiliary single-organ lab/organ measures
    ("bilirubin", "HP:0002904", re.compile(
        r"\b(?:(?:total|direct|serum|plasma)\s+bilirubin|bilirubin\s+(?:level|concentration|reduction|change)|hyperbilirubinemia)\b",
        re.IGNORECASE,
    )),
    ("alt", "HP:0031964", re.compile(
        r"\b(?:alanine\s+(?:aminotransferase|transaminase)|\balt\b(?=\s+(?:level|normalization|change|reduction|concentration)))\b",
        re.IGNORECASE,
    )),
    ("ast", "HP:0031956", re.compile(
        r"\b(?:aspartate\s+(?:aminotransferase|transaminase)|\bast\b(?=\s+(?:level|normalization|change|reduction|concentration)))\b",
        re.IGNORECASE,
    )),
    ("alkaline_phosphatase", "HP:0003155", re.compile(
        r"\b(?:alkaline\s+phosphatase|\balp\b(?=\s+(?:level|normalization|change|reduction|concentration)))\b",
        re.IGNORECASE,
    )),
    ("splenomegaly_spleen_volume", "HP:0001744", re.compile(
        r"\b(?:spleen\s+volume|splenic\s+volume|splenomegaly)\b",
        re.IGNORECASE,
    )),
    ("hepatomegaly_liver_volume", "HP:0002240", re.compile(
        r"\b(?:liver\s+volume|hepatic\s+volume|hepatomegaly)\b",
        re.IGNORECASE,
    )),
    ("hepatic_steatosis_liver_fat", "HP:0001397", re.compile(
        r"\b(?:liver\s+fat\s+(?:content|fraction)|hepatic\s+fat\s+(?:content|fraction)|mri[- ]pdff|hepatic\s+steatosis)\b",
        re.IGNORECASE,
    )),
    # Metabolic / endocrine single lab measures
    ("hba1c", "HP:0040217", re.compile(
        r"\b(?:hba1c|hb\s*a1c|a1c|hemoglobin\s+a1c|haemoglobin\s+a1c|glycated\s+h(?:a)?emoglobin|glycosylated\s+h(?:a)?emoglobin)\b",
        re.IGNORECASE,
    )),
    ("fasting_glucose_hyperglycemia", "HP:0003074", re.compile(
        r"\b(?:fasting\s+(?:plasma|blood|serum)\s+glucose|\bfpg\b|postprandial\s+glucose|hyperglycemia)\b",
        re.IGNORECASE,
    )),
    ("hypoglycemia", "HP:0001943", re.compile(
        r"\b(?:hypoglycemi(?:a|c)\s+(?:events?|episodes?|rate|incidence)|severe\s+hypoglycemia)\b",
        re.IGNORECASE,
    )),
    ("ldl_cholesterol", "HP:0003141", re.compile(
        r"\b(?:ldl[- ]?c|ldl\s+cholesterol|low[- ]density\s+lipoprotein\s+cholesterol)\b",
        re.IGNORECASE,
    )),
    ("hypercholesterolemia", "HP:0003124", re.compile(
        r"\b(?:total\s+cholesterol|serum\s+cholesterol|hypercholesterolemia)\b",
        re.IGNORECASE,
    )),
    ("triglycerides", "HP:0002155", re.compile(
        r"\b(?:(?:fasting\s+|serum\s+|plasma\s+)?triglycerides?|hypertriglyceridemia)\b",
        re.IGNORECASE,
    )),
    ("uric_acid", "HP:0002149", re.compile(
        r"\b(?:serum\s+uric\s+acid|serum\s+urate|\bsua\b|hyperuricemia)\b",
        re.IGNORECASE,
    )),
    ("body_weight", "HP:0004324", re.compile(
        r"\b(?:body\s+weight(?:\s+(?:loss|change|reduction))?|percent\s+change\s+in\s+weight|weight\s+loss)\b",
        re.IGNORECASE,
    )),
    ("bmi", "HP:0031418", re.compile(
        r"\b(?:body\s+mass\s+index|\bbmi\b)\b",
        re.IGNORECASE,
    )),
    ("serum_potassium_hyperkalemia", "HP:0002153", re.compile(
        r"\b(?:serum\s+potassium|hyperkalemia)\b",
        re.IGNORECASE,
    )),
    ("serum_phosphorus_hyperphosphatemia", "HP:0002905", re.compile(
        r"\b(?:serum\s+phosph(?:orus|ate)|hyperphosphatemia)\b",
        re.IGNORECASE,
    )),
    ("blood_phenylalanine", "HP:0004923", re.compile(
        r"\b(?:blood\s+phenylalanine|plasma\s+phenylalanine|serum\s+phenylalanine|hyperphenylalaninemia)\b",
        re.IGNORECASE,
    )),
    ("blood_ammonia", "HP:0001987", re.compile(
        r"\b(?:(?:blood|plasma|venous)\s+ammonia|hyperammonemia)\b",
        re.IGNORECASE,
    )),
    ("pth", "HP:0003165", re.compile(
        r"\b(?:parathyroid\s+hormone|\bipth\b|\bpth\b(?=\s+(?:level|concentration|reduction|change)))\b",
        re.IGNORECASE,
    )),
    ("growth_hormone", "HP:0000845", re.compile(
        r"\b(?:growth\s+hormone\s+(?:level|concentration|suppression|normalization))\b",
        re.IGNORECASE,
    )),
    # Neurology / ophthalmology / musculoskeletal / dermatology single phenotypes
    ("seizure_frequency", "HP:0001250", re.compile(
        r"\b(?:seizure\s+(?:frequency|rate|count|free|freedom|reduction|days|control)"
        r"|(?:convulsive|drop|tonic[- ]clonic|focal|partial[- ]onset|motor)\s+seizures?"
        r"|number\s+of\s+seizures)\b",
        re.IGNORECASE,
    )),
    ("migraine_days", "HP:0002076", re.compile(
        r"\b(?:migraine\s+(?:days|hours|attacks?|episodes?|frequency|freedom)|monthly\s+migraine\s+days|\bmmd\b)\b",
        re.IGNORECASE,
    )),
    ("headache_days", "HP:0002315", re.compile(
        r"\b(?:headache\s+(?:days|hours|frequency|freedom|relief|pain\s+freedom)|monthly\s+headache\s+days)\b",
        re.IGNORECASE,
    )),
    ("intraocular_pressure", "HP:0012632", re.compile(
        r"\b(?:intraocular\s+pressure|\biop\b)\b",
        re.IGNORECASE,
    )),
    ("visual_acuity", "HP:0007663", re.compile(
        r"\b(?:(?:best[- ]corrected\s+)?visual\s+acuity|\bbcva\b|etdrs\s+(?:letters?|visual\s+acuity))\b",
        re.IGNORECASE,
    )),
    ("macular_edema", "HP:0040049", re.compile(
        r"\b(?:macular\s+edema|macular\s+oedema)\b",
        re.IGNORECASE,
    )),
    ("retinal_thickening", "HP:0020039", re.compile(
        r"\b(?:central\s+(?:sub)?field\s+(?:retinal\s+)?thickness|central\s+retinal\s+thickness|central\s+macular\s+thickness|\bcst\b(?=\s+on\s+oct))\b",
        re.IGNORECASE,
    )),
    ("bone_mineral_density", "HP:0004349", re.compile(
        r"\b(?:bone\s+mineral\s+density|\bbmd\b)\b",
        re.IGNORECASE,
    )),
    ("bone_fracture", "HP:0020110", re.compile(
        r"\b(?:(?:vertebral|non[- ]?vertebral|hip|clinical|osteoporotic)\s+fractures?|incidence\s+of\s+(?:new\s+)?fractures?)\b",
        re.IGNORECASE,
    )),
    ("pruritus", "HP:0000989", re.compile(
        r"\b(?:pruritus|itch(?:ing)?\s+(?:severity|intensity|score|nrs|vas|reduction))\b",
        re.IGNORECASE,
    )),
    ("diarrhea", "HP:0002014", re.compile(
        r"\b(?:diarrhea|diarrhoea|stool\s+frequency|bowel\s+movement\s+frequency)\b",
        re.IGNORECASE,
    )),
    ("vomiting", "HP:0002013", re.compile(
        r"\b(?:emesis|vomiting\s+(?:episodes?|free|rate|incidence)|no\s+emesis)\b",
        re.IGNORECASE,
    )),
    ("nausea", "HP:0002018", re.compile(
        r"\b(?:nausea\s+(?:severity|score|free|rate|incidence|episodes?))\b",
        re.IGNORECASE,
    )),
    ("constipation", "HP:0002019", re.compile(
        r"\b(?:spontaneous\s+bowel\s+movements|\bsbm\b|\bcsbm\b|constipation)\b",
        re.IGNORECASE,
    )),
    ("sleep_apnea", "HP:0010535", re.compile(
        r"\b(?:apnea[- ]hypopnea\s+index|\bahi\b|sleep\s+apnea)\b",
        re.IGNORECASE,
    )),
    ("cataplexy", "HP:0002524", re.compile(
        r"\b(?:cataplexy\s+(?:attacks?|episodes?|frequency|rate|days))\b",
        re.IGNORECASE,
    )),
    ("urinary_incontinence", "HP:0000020", re.compile(
        r"\b(?:urinary\s+incontinence\s+(?:episodes?|frequency|rate)|incontinence\s+episodes?)\b",
        re.IGNORECASE,
    )),
    ("hot_flashes", "HP:0031217", re.compile(
        r"\b(?:hot\s+flash(?:es)?|hot\s+flush(?:es)?|vasomotor\s+symptoms?)\b",
        re.IGNORECASE,
    )),
    ("tremor", "HP:0001337", re.compile(
        r"\b(?:tremor\s+(?:severity|amplitude|score|rating|reduction)|essential\s+tremor)\b",
        re.IGNORECASE,
    )),
    ("spasticity", "HP:0001257", re.compile(
        r"\b(?:spasticity|modified\s+ashworth\s+scale|\bmas\b\s+score)\b",
        re.IGNORECASE,
    )),
    ("dystonia", "HP:0001332", re.compile(
        r"\b(?:cervical\s+dystonia|dystonia\s+severity)\b",
        re.IGNORECASE,
    )),
    ("venous_thrombosis", "HP:0004936", re.compile(
        r"\b(?:venous\s+thromboembolism|\bvte\b|deep\s+vein\s+thrombosis|\bdvt\b)\b",
        re.IGNORECASE,
    )),
    ("cough", "HP:0012735", re.compile(
        r"\b(?:cough\s+(?:frequency|count|severity|score|rate)|24[- ]hour\s+cough)\b",
        re.IGNORECASE,
    )),
    ("dyspnea", "HP:0002094", re.compile(
        r"\b(?:dyspnea|dyspnoea|shortness\s+of\s+breath)\b",
        re.IGNORECASE,
    )),
    ("hearing_impairment", "HP:0000365", re.compile(
        r"\b(?:pure[- ]tone\s+(?:average|audiometry)|\bpta\b|hearing\s+(?:threshold|loss|impairment))\b",
        re.IGNORECASE,
    )),
    ("fever", "HP:0001945", re.compile(
        r"\b(?:febrile\s+(?:episodes?|days)|defervescence|body\s+temperature\s+normalization|fever\s+clearance)\b",
        re.IGNORECASE,
    )),
    ("pain_general", "HP:0012531", re.compile(
        r"\b(?:pain\s+(?:intensity|severity|score|nrs|vas|reduction|relief|freedom)"
        r"|worst\s+pain|average\s+daily\s+pain|neuropathic\s+pain)\b",
        re.IGNORECASE,
    )),
]


def build_exact_hpo_lookup(clinical_hpo: dict[str, dict[str, Any]]) -> dict[str, tuple[str, str, str]]:
    """Build exact normalized label/synonym -> (hpoId, hpoLabel, ruleType) map.

    Only retains unambiguous entries (length >= 6, unique HPO ID across clinical terms,
    excluding overly generic single words that cause false positives).
    """
    blacklist = {
        "height", "weight", "growth", "status", "death", "pain", "edema", "fatigue",
        "weakness", "nausea", "fever", "cough", "rash", "bleeding", "infection",
        "anemia", "stroke", "asthma", "allergy", "fracture", "seizure", "tremor",
        "ataxia", "dystonia", "spasticity", "vertigo", "tinnitus", "alopecia",
        "pruritus", "diarrhea", "vomiting", "headache", "migraine", "insomnia",
        "depression", "anxiety", "obesity", "dyspnea", "ascites", "syncope",
        "hypertension", "hypotension", "hypoglycemia", "hyperglycemia",
    }
    candidates: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    for tid, info in clinical_hpo.items():
        label = info["label"]
        norm_label = re.sub(r"\s+", " ", label.strip().lower())
        if len(norm_label) >= 6 and norm_label not in blacklist:
            candidates[norm_label].add((tid, label, "exact_hpo_label"))
        for syn in info.get("synonyms", []):
            norm_syn = re.sub(r"\s+", " ", syn.strip().lower())
            if len(norm_syn) >= 8 and norm_syn not in blacklist:
                candidates[norm_syn].add((tid, label, "exact_hpo_synonym"))

    unique: dict[str, tuple[str, str, str]] = {}
    for key, vals in candidates.items():
        hpo_ids = {v[0] for v in vals}
        if len(hpo_ids) == 1:
            # Prefer exact_hpo_label over exact_hpo_synonym if both present
            chosen = sorted(vals, key=lambda x: (0 if x[2] == "exact_hpo_label" else 1, x[0]))[0]
            unique[key] = chosen
    return unique


# Multi-analyte lab panel guard: reject titles enumerating >=2 distinct lab analytes
_LAB_ANALYTE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("bilirubin", re.compile(r"\bbilirubin\b", re.IGNORECASE)),
    ("creatinine", re.compile(r"\bcreatinine\b", re.IGNORECASE)),
    ("bun", re.compile(r"\b(?:blood\s+urea\s+nitrogen|\bbun\b)\b", re.IGNORECASE)),
    ("calcium", re.compile(r"\bcalcium\b", re.IGNORECASE)),
    ("phosphorus", re.compile(r"\bphosphor(?:us|ous|ate)\b", re.IGNORECASE)),
    ("glucose", re.compile(r"\bglucose\b", re.IGNORECASE)),
    ("alt", re.compile(r"\b(?:alanine\s+amino\s*transferase|\balt\b|\bsgpt\b)\b", re.IGNORECASE)),
    ("ast", re.compile(r"\b(?:aspartate\s+amino\s*transferase|\bast\b|\bsgot\b)\b", re.IGNORECASE)),
    ("alp", re.compile(r"\b(?:alkaline\s+phosphatase|\balp\b)\b", re.IGNORECASE)),
    ("ggt", re.compile(r"\b(?:gamma[- ]glutamyl\s*transferase|\bggt\b)\b", re.IGNORECASE)),
    ("potassium", re.compile(r"\bpotassium\b", re.IGNORECASE)),
    ("sodium", re.compile(r"\bsodium\b", re.IGNORECASE)),
    ("uric_acid", re.compile(r"\b(?:uric\s+acid|urate)\b", re.IGNORECASE)),
]

_OXYGEN_SATURATION_RE = re.compile(
    r"\b(?:oxygen\s+saturation|spo2|scvo2|sao2|svo2|pulse\s+oximetry)\b",
    re.IGNORECASE,
)


def _count_lab_analytes(text: str) -> int:
    # Exclude ratios like urine protein/creatinine or albumin/creatinine ratio
    cleaned = re.sub(
        r"\b(?:protein|albumin)[- /]+(?:to[- /]+)?creatinine\s+ratio\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    return sum(1 for _, pat in _LAB_ANALYTE_PATTERNS if pat.search(cleaned))


def map_primary_outcome_to_hpo(
    title: str | None,
    unit_of_measure: str | None,
    clinical_hpo: dict[str, dict[str, Any]],
    exact_lookup: dict[str, tuple[str, str, str]],
) -> dict[str, Any]:
    """Strictly map a PRIMARY outcome measure to a single clinical HPO term or reject explicitly."""
    title_str = (title or "").strip()
    unit_str = (unit_of_measure or "").strip()
    combined = f"{title_str} {unit_str}".strip()

    if not combined:
        return {
            "mappingStatus": "unmapped_other",
            "hpoId": None,
            "hpoLabel": None,
            "matchRule": "rejected:unmapped_other:empty_title",
            "mappedFrom": None,
        }

    # 1. Explicit rejection gates FIRST (never map safety, PK/PD, survival, or composite scales)
    for rule_name, pat in _SAFETY_AE_RULES:
        if pat.search(title_str):
            return {
                "mappingStatus": "safety_ae",
                "hpoId": None,
                "hpoLabel": None,
                "matchRule": f"rejected:safety_ae:{rule_name}",
                "mappedFrom": None,
            }

    for rule_name, pat in _PK_PD_BIOMARKER_RULES:
        if pat.search(title_str):
            return {
                "mappingStatus": "pk_pd_biomarker",
                "hpoId": None,
                "hpoLabel": None,
                "matchRule": f"rejected:pk_pd_biomarker:{rule_name}",
                "mappedFrom": None,
            }

    for rule_name, pat in _SURVIVAL_RULES:
        if pat.search(title_str):
            return {
                "mappingStatus": "survival",
                "hpoId": None,
                "hpoLabel": None,
                "matchRule": f"rejected:survival:{rule_name}",
                "mappedFrom": None,
            }

    for rule_name, pat in _COMPOSITE_SCALE_RULES:
        if pat.search(title_str) or (unit_str and pat.search(unit_str)):
            return {
                "mappingStatus": "composite_scale",
                "hpoId": None,
                "hpoLabel": None,
                "matchRule": f"rejected:composite_scale:{rule_name}",
                "mappedFrom": None,
            }

    # Strip trailing population/indication phrase ("... in Patients With <Disease>")
    endpoint_core = _POPULATION_CLAUSE_RE.sub("", title_str).strip() or title_str

    # Reject multi-analyte lab panels (e.g., "Bilirubin, Creatinine, BUN, Phosphorus, Calcium, and Glucose")
    if _count_lab_analytes(endpoint_core) >= 2:
        return {
            "mappingStatus": "unmapped_other",
            "hpoId": None,
            "hpoLabel": None,
            "matchRule": "rejected:unmapped_other:multi_analyte_panel",
            "mappedFrom": None,
        }

    # 2. Exact HPO label/synonym match on full normalized endpoint title
    norm_core = re.sub(r"\s+", " ", endpoint_core.lower()).strip(" .:;,-")
    if norm_core in exact_lookup:
        tid, label, rule_type = exact_lookup[norm_core]
        return {
            "mappingStatus": "mapped_single_hpo",
            "hpoId": tid,
            "hpoLabel": label,
            "matchRule": rule_type,
            "mappedFrom": "title",
        }

    # 3. Deterministic physiological/single-organ pattern match on endpoint_core first
    title_hits: list[tuple[str, str]] = []
    for rule_name, hpo_id, pat in SINGLE_HPO_PATTERNS:
        if hpo_id not in clinical_hpo:
            continue
        if pat.search(endpoint_core):
            title_hits.append((rule_name, hpo_id))

    unique_title_hpos = {h for _, h in title_hits}
    if len(unique_title_hpos) == 1:
        rule_name, hpo_id = title_hits[0]
        return {
            "mappingStatus": "mapped_single_hpo",
            "hpoId": hpo_id,
            "hpoLabel": clinical_hpo[hpo_id]["label"],
            "matchRule": f"pattern:{rule_name}",
            "mappedFrom": "title",
        }
    if len(unique_title_hpos) > 1:
        return {
            "mappingStatus": "unmapped_other",
            "hpoId": None,
            "hpoLabel": None,
            "matchRule": "rejected:unmapped_other:multi_hpo_ambiguous",
            "mappedFrom": None,
        }

    # 4. Fallback to unitOfMeasure ONLY when title didn't trigger any rejection and unit is unambiguous
    if unit_str:
        unit_hits: list[tuple[str, str]] = []
        is_ox_sat = bool(_OXYGEN_SATURATION_RE.search(title_str))
        for rule_name, hpo_id, pat in SINGLE_HPO_PATTERNS:
            if hpo_id not in clinical_hpo:
                continue
            if is_ox_sat and rule_name == "hemoglobin_anemia":
                continue
            if pat.search(unit_str):
                unit_hits.append((rule_name, hpo_id))
        unique_unit_hpos = {h for _, h in unit_hits}
        if len(unique_unit_hpos) == 1:
            rule_name, hpo_id = unit_hits[0]
            return {
                "mappingStatus": "mapped_single_hpo",
                "hpoId": hpo_id,
                "hpoLabel": clinical_hpo[hpo_id]["label"],
                "matchRule": f"pattern:{rule_name}",
                "mappedFrom": "unitOfMeasure",
            }

    return {
        "mappingStatus": "unmapped_other",
        "hpoId": None,
        "hpoLabel": None,
        "matchRule": "rejected:unmapped_other:no_unambiguous_single_hpo",
        "mappedFrom": None,
    }


_FAILED_NI_RE = re.compile(
    r"(?:non[- ]?inferior(?:ity)?\s+(?:was\s+|is\s+)?(?:not\s+(?:met|achieved|demonstrated|established|shown|confirmed)|failed)"
    r"|(?:did\s+not|failed\s+to)\s+(?:meet|demonstrate|show|achieve|establish)\s+non[- ]?inferior(?:ity)?"
    r"|not\s+(?:met|achieved|demonstrated|established|shown)\s+for\s+non[- ]?inferior(?:ity)?"
    r"|failed\s+non[- ]?inferior(?:ity)?)",
    re.IGNORECASE,
)

_DESCRIPTIVE_ONLY_RE = re.compile(
    r"\b(?:descriptive\s+(?:only|statistics|analysis)|no\s+formal\s+(?:statistical\s+)?(?:hypothesis\s+)?test(?:ing)?|exploratory\s+only)\b",
    re.IGNORECASE,
)

_NI_OR_EQ_TYPES = frozenset({
    "NON_INFERIORITY",
    "NON_INFERIORITY_OR_EQUIVALENCE",
    "NON_INFERIORITY_OR_EQUIVALENCE_LEGACY",
    "EQUIVALENCE",
})


def adjudicate_analysis(
    analysis: dict[str, Any],
    *,
    is_single_arm_study: bool,
) -> tuple[str, str]:
    """Adjudicate a single CT.gov statistical analysis block.

    Returns (outcome, reason) where outcome is one of:
      'Primary_Positive', 'Primary_Null', 'Unadjudicated_No_PValue'.
    """
    if is_single_arm_study:
        return "Unadjudicated_No_PValue", "single_arm_study"

    group_ids = analysis.get("groupIds")
    if isinstance(group_ids, list) and len(group_ids) < 2:
        return "Unadjudicated_No_PValue", "single_group_analysis"

    ni_type = (analysis.get("nonInferiorityType") or "").upper()
    tested_ni = bool(analysis.get("testedNonInferiority"))
    ni_comment = " ".join(
        str(analysis.get(k) or "")
        for k in ("nonInferiorityComment", "pValueComment", "statisticalComment", "estimateComment")
    )

    is_ni_or_eq = ni_type in _NI_OR_EQ_TYPES or tested_ni
    if is_ni_or_eq:
        if _FAILED_NI_RE.search(ni_comment):
            return "Primary_Null", "failed_non_inferiority"
        return "Unadjudicated_No_PValue", "non_inferiority_or_equivalence_design"

    other_desc = str(analysis.get("otherAnalysisDescription") or "")
    if _DESCRIPTIVE_ONLY_RE.search(other_desc) or _DESCRIPTIVE_ONLY_RE.search(ni_comment):
        return "Unadjudicated_No_PValue", "descriptive_only"

    parsed = parse_p_value(analysis.get("pValue"))
    sig = parsed["significance"]
    if sig == "lt_0_05":
        return "Primary_Positive", "superiority_p_lt_0_05"
    if sig == "gte_0_05":
        return "Primary_Null", "superiority_p_gte_0_05"
    if sig == "ambiguous_bound":
        return "Unadjudicated_No_PValue", "ambiguous_pvalue_bound"
    return "Unadjudicated_No_PValue", "missing_or_unparseable_pvalue"


def adjudicate_primary_outcome(
    outcome_measure: dict[str, Any],
    hpo_mapping: dict[str, Any],
    *,
    is_single_arm_study: bool,
) -> tuple[str, str, list[dict[str, Any]]]:
    """Parse analyses and adjudicate a single PRIMARY outcome measure."""
    raw_analyses = outcome_measure.get("analyses") or []
    parsed_analyses: list[dict[str, Any]] = []

    mapping_status = hpo_mapping["mappingStatus"]

    for a in raw_analyses:
        p_parsed = parse_p_value(a.get("pValue"))
        a_outcome, a_reason = adjudicate_analysis(a, is_single_arm_study=is_single_arm_study)
        gdesc = a.get("groupDescription")
        if isinstance(gdesc, str) and len(gdesc) > 250:
            gdesc = gdesc[:247] + "..."
        ni_comm = a.get("nonInferiorityComment")
        if isinstance(ni_comm, str) and len(ni_comm) > 250:
            ni_comm = ni_comm[:247] + "..."
        parsed_analyses.append({
            "pValue": a.get("pValue"),
            "pNumeric": p_parsed["pNumeric"],
            "pComparator": p_parsed["pComparator"],
            "statMethod": a.get("statisticalMethod"),
            "paramType": a.get("paramType"),
            "paramValue": a.get("paramValue"),
            "ciLowerLimit": a.get("ciLowerLimit"),
            "ciUpperLimit": a.get("ciUpperLimit"),
            "nonInferiorityType": a.get("nonInferiorityType"),
            "nonInferiorityComment": ni_comm,
            "groupDescription": gdesc,
            "analysisOutcome": a_outcome,
            "analysisReason": a_reason,
        })

    if mapping_status == "safety_ae":
        return "Unadjudicated_No_PValue", "safety_primary_excluded", parsed_analyses
    if mapping_status == "pk_pd_biomarker":
        return "Unadjudicated_No_PValue", "pk_pd_primary_excluded", parsed_analyses
    if is_single_arm_study:
        return "Unadjudicated_No_PValue", "single_arm_study", parsed_analyses
    if not parsed_analyses:
        return "Unadjudicated_No_PValue", "no_statistical_analyses", parsed_analyses

    pos_count = sum(1 for a in parsed_analyses if a["analysisOutcome"] == "Primary_Positive")
    null_count = sum(1 for a in parsed_analyses if a["analysisOutcome"] == "Primary_Null")
    unadj_reasons = [
        a["analysisReason"]
        for a in parsed_analyses
        if a["analysisOutcome"] == "Unadjudicated_No_PValue"
    ]

    if pos_count > 0 and null_count > 0:
        return "Unadjudicated_No_PValue", "contradictory_analyses_within_primary", parsed_analyses
    if pos_count > 0:
        return "Primary_Positive", "superiority_p_lt_0_05", parsed_analyses
    if null_count > 0:
        if any(a["analysisReason"] == "failed_non_inferiority" for a in parsed_analyses):
            return "Primary_Null", "failed_non_inferiority", parsed_analyses
        return "Primary_Null", "superiority_p_gte_0_05", parsed_analyses

    # All analyses were unadjudicated -> surface most informative reason
    priority = [
        "non_inferiority_or_equivalence_design",
        "single_group_analysis",
        "descriptive_only",
        "ambiguous_pvalue_bound",
        "missing_or_unparseable_pvalue",
    ]
    for r in priority:
        if r in unadj_reasons:
            return "Unadjudicated_No_PValue", r, parsed_analyses
    return "Unadjudicated_No_PValue", unadj_reasons[0] if unadj_reasons else "no_adjudicable_pvalue", parsed_analyses


def summarize_trial_primary_outcome(
    primary_outcomes: list[dict[str, Any]],
) -> tuple[str, str, dict[str, int]]:
    """Trial-level adjudication keeping multi-primary ambiguity honest (never collapsing contradictions)."""
    breakdown = {
        "totalPrimary": len(primary_outcomes),
        "positive": 0,
        "null": 0,
        "unadjudicatedEfficacy": 0,
        "safetyOrPkExcluded": 0,
    }
    if not primary_outcomes:
        return "Unadjudicated_No_PValue", "no_primary_outcomes", breakdown

    for po in primary_outcomes:
        out = po["primaryEndpointOutcome"]
        reason = po["adjudicationReason"]
        if reason in ("safety_primary_excluded", "pk_pd_primary_excluded"):
            breakdown["safetyOrPkExcluded"] += 1
        elif out == "Primary_Positive":
            breakdown["positive"] += 1
        elif out == "Primary_Null":
            breakdown["null"] += 1
        else:
            breakdown["unadjudicatedEfficacy"] += 1

    eff_total = breakdown["positive"] + breakdown["null"] + breakdown["unadjudicatedEfficacy"]
    if eff_total == 0:
        return "Unadjudicated_No_PValue", "all_primaries_safety_or_pk", breakdown

    if breakdown["positive"] > 0 and breakdown["null"] > 0:
        return "Unadjudicated_No_PValue", "contradictory_coprimaries", breakdown

    if breakdown["positive"] > 0 and breakdown["unadjudicatedEfficacy"] > 0:
        return "Unadjudicated_No_PValue", "incomplete_coprimary_adjudication", breakdown

    if breakdown["null"] > 0 and breakdown["unadjudicatedEfficacy"] > 0:
        return "Unadjudicated_No_PValue", "incomplete_coprimary_adjudication", breakdown

    if breakdown["positive"] == eff_total:
        reason = (
            "single_primary_positive"
            if breakdown["totalPrimary"] == 1
            else (
                "efficacy_primary_positive_with_safety_or_pk_coprimary"
                if breakdown["safetyOrPkExcluded"] > 0
                else "all_efficacy_primaries_positive"
            )
        )
        return "Primary_Positive", reason, breakdown

    if breakdown["null"] == eff_total:
        reason = (
            "single_primary_null"
            if breakdown["totalPrimary"] == 1
            else (
                "efficacy_primary_null_with_safety_or_pk_coprimary"
                if breakdown["safetyOrPkExcluded"] > 0
                else "all_efficacy_primaries_null"
            )
        )
        return "Primary_Null", reason, breakdown

    # All efficacy primaries were unadjudicated
    eff_reasons = [
        po["adjudicationReason"]
        for po in primary_outcomes
        if po["adjudicationReason"] not in ("safety_primary_excluded", "pk_pd_primary_excluded")
    ]
    top_reason = Counter(eff_reasons).most_common(1)[0][0] if eff_reasons else "no_adjudicable_pvalue"
    return "Unadjudicated_No_PValue", top_reason, breakdown


def parse_study_record(
    study: dict[str, Any],
    candidate_info: dict[str, Any],
    clinical_hpo: dict[str, dict[str, Any]],
    exact_lookup: dict[str, tuple[str, str, str]],
) -> dict[str, Any]:
    """Deterministically parse a single CT.gov v2 study JSON into the target schema."""
    proto = study.get("protocolSection") or {}
    ident = proto.get("identificationModule") or {}
    status_mod = proto.get("statusModule") or {}
    design_mod = proto.get("designModule") or {}
    design_info = design_mod.get("designInfo") or {}
    results_sec = study.get("resultsSection") or {}
    om_mod = results_sec.get("outcomeMeasuresModule") or {}

    nct_id = ident.get("nctId") or candidate_info["nctId"]
    title = ident.get("briefTitle") or ident.get("officialTitle") or ""
    ot_meta = candidate_info.get("otTrialMeta") or {}
    start_date_str = (status_mod.get("startDateStruct") or {}).get("date")
    start_year, decade = parse_start_year_and_decade(start_date_str, ot_meta.get("year"))

    study_type = design_mod.get("studyType") or ot_meta.get("trialStudyType") or "UNKNOWN"
    phases = design_mod.get("phases") or []
    phase = "/".join(phases) if phases else (ot_meta.get("trialPhase") or "UNKNOWN")
    intervention_model = design_info.get("interventionModel") or ""
    is_single_arm = intervention_model.upper() == "SINGLE_GROUP"

    raw_oms = om_mod.get("outcomeMeasures") or []
    primary_outcomes: list[dict[str, Any]] = []
    for om in raw_oms:
        if (om.get("type") or "").upper() != "PRIMARY":
            continue
        om_title = om.get("title") or ""
        om_desc = om.get("description")
        if isinstance(om_desc, str) and len(om_desc) > 400:
            om_desc = om_desc[:397] + "..."
        om_unit = om.get("unitOfMeasure")
        om_tf = om.get("timeFrame")

        hpo_map = map_primary_outcome_to_hpo(om_title, om_unit, clinical_hpo, exact_lookup)
        ep_outcome, ep_reason, analyses = adjudicate_primary_outcome(
            om, hpo_map, is_single_arm_study=is_single_arm
        )
        primary_outcomes.append({
            "title": om_title,
            "description": om_desc,
            "timeFrame": om_tf,
            "unitOfMeasure": om_unit,
            "analyses": analyses,
            "primaryEndpointOutcome": ep_outcome,
            "adjudicationReason": ep_reason,
            "mappingStatus": hpo_map["mappingStatus"],
            "hpoId": hpo_map["hpoId"],
            "hpoLabel": hpo_map["hpoLabel"],
            "matchRule": hpo_map["matchRule"],
            "mappedFrom": hpo_map["mappedFrom"],
        })

    trial_outcome, trial_reason, co_breakdown = summarize_trial_primary_outcome(primary_outcomes)

    # Compact deduplicated otLinks matching exact required fields
    ot_links = candidate_info.get("otLinks") or []

    return {
        "nctId": nct_id,
        "studyTitle": title,
        "studyType": study_type,
        "interventionModel": intervention_model or None,
        "studyStartYear": start_year,
        "decade": decade,
        "overallStatus": status_mod.get("overallStatus") or ot_meta.get("trialOverallStatus") or "UNKNOWN",
        "whyStopped": status_mod.get("whyStopped") or ot_meta.get("trialWhyStopped"),
        "phase": phase,
        "isCuratedSnapshot": bool(candidate_info.get("isCuratedSnapshot")),
        "inTierBDirect": bool(candidate_info.get("inTierBDirect")),
        "otTrialMeta": ot_meta if ot_meta else None,
        "otLinks": ot_links,
        "trialPrimaryEndpointOutcome": trial_outcome,
        "trialAdjudicationReason": trial_reason,
        "coPrimaryBreakdown": co_breakdown,
        "primaryOutcomes": primary_outcomes,
    }


def parse_all_fetched_studies(
    candidates_path: Path,
    chunks_dir: Path,
    hpo_terms_path: Path,
    out_path: Path,
    curated_trials_path: Path | None = None,
) -> dict[str, Any]:
    """Parse all cached fetched CT.gov studies and emit ctgov_primary_endpoints.json."""
    cand_data = json.loads(candidates_path.read_text(encoding="utf-8"))
    candidates_map: dict[str, Any] = cand_data["candidates"]
    clinical_hpo = load_clinical_hpo_terms(hpo_terms_path)
    exact_lookup = build_exact_hpo_lookup(clinical_hpo)

    # Load all studies from cached chunk files, deduplicating by NCT ID
    studies_by_nct: dict[str, dict[str, Any]] = {}
    chunk_files = sorted(chunks_dir.glob("chunk_*.json.gz"))
    fallback_file = chunks_dir / "curated_fallback.json.gz"
    all_files = chunk_files + ([fallback_file] if fallback_file.exists() else [])

    for cf in all_files:
        with gzip.open(cf, "rt", encoding="utf-8") as fh:
            rec = json.load(fh)
        for s in rec.get("studies") or []:
            nid = (
                s.get("protocolSection", {})
                .get("identificationModule", {})
                .get("nctId")
            )
            if nid and nid in candidates_map and s.get("hasResults") is True:
                studies_by_nct[nid] = s

    # Optional offline fallback for curated snapshots if not present in API cache
    curated_local_fallback_used = 0
    if curated_trials_path and curated_trials_path.exists():
        with gzip.open(curated_trials_path, "rt", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                inner = json.loads(json.loads(line)["content"])
                nid = inner.get("nctId")
                if nid and nid in candidates_map and inner.get("hasResults") is True and nid not in studies_by_nct:
                    studies_by_nct[nid] = {
                        "hasResults": True,
                        "protocolSection": {
                            "identificationModule": {
                                "nctId": nid,
                                "briefTitle": inner.get("title"),
                            },
                            "statusModule": {
                                "overallStatus": inner.get("status"),
                                "whyStopped": inner.get("whyStopped"),
                            },
                            "designModule": inner.get("design") or {},
                        },
                        "resultsSection": {
                            "outcomeMeasuresModule": {
                                "outcomeMeasures": inner.get("reportedOutcomes") or [],
                            }
                        },
                    }
                    curated_local_fallback_used += 1

    trials: list[dict[str, Any]] = []
    for nid in sorted(studies_by_nct.keys()):
        trials.append(
            parse_study_record(
                studies_by_nct[nid],
                candidates_map[nid],
                clinical_hpo,
                exact_lookup,
            )
        )

    # Compute exact funnel and rejectionLedger
    interventional_trials = [t for t in trials if (t["studyType"] or "").upper() == "INTERVENTIONAL"]
    trials_with_primary = [t for t in trials if len(t["primaryOutcomes"]) > 0]
    trials_with_analyses = [
        t for t in trials if any(len(po["analyses"]) > 0 for po in t["primaryOutcomes"])
    ]
    interventional_with_analyses = [
        t for t in interventional_trials if any(len(po["analyses"]) > 0 for po in t["primaryOutcomes"])
    ]

    all_primaries = [po for t in trials for po in t["primaryOutcomes"]]
    mapping_counts = Counter(po["mappingStatus"] for po in all_primaries)
    po_outcome_counts = Counter(po["primaryEndpointOutcome"] for po in all_primaries)
    po_reason_counts = Counter(po["adjudicationReason"] for po in all_primaries)
    trial_outcome_counts = Counter(t["trialPrimaryEndpointOutcome"] for t in trials)
    trial_reason_counts = Counter(t["trialAdjudicationReason"] for t in trials)
    decade_counts = Counter(t["decade"] for t in trials)

    mapped_primaries = [po for po in all_primaries if po["mappingStatus"] == "mapped_single_hpo"]
    mapped_po_outcome_counts = Counter(po["primaryEndpointOutcome"] for po in mapped_primaries)
    mapped_unique_hpos = sorted({po["hpoId"] for po in mapped_primaries if po["hpoId"]})
    trials_with_mapped_hpo = sum(
        1 for t in trials if any(po["mappingStatus"] == "mapped_single_hpo" for po in t["primaryOutcomes"])
    )
    trials_with_mapped_hpo_and_adjudicated = sum(
        1
        for t in trials
        if any(
            po["mappingStatus"] == "mapped_single_hpo"
            and po["primaryEndpointOutcome"] in ("Primary_Positive", "Primary_Null")
            for po in t["primaryOutcomes"]
        )
    )

    rejection_ledger = {
        cat: mapping_counts.get(cat, 0) for cat in REJECTION_CATEGORIES
    }
    rejection_ledger["totalRejected"] = sum(rejection_ledger.values())
    rejection_ledger["mapped_single_hpo"] = mapping_counts.get("mapped_single_hpo", 0)
    rejection_ledger["topRejectionRules"] = dict(
        Counter(
            po["matchRule"] for po in all_primaries if po["mappingStatus"] != "mapped_single_hpo"
        ).most_common(25)
    )

    fetch_state_path = chunks_dir.parent / "fetch_state.json"
    fetch_state = (
        json.loads(fetch_state_path.read_text(encoding="utf-8"))
        if fetch_state_path.exists()
        else {}
    )

    funnel = {
        "candidateNcts": len(cand_data["nctIds"]),
        "candidateTierBDirectNcts": cand_data["summary"]["tierBDirectUniqueNcts"],
        "candidateCuratedSnapshotNcts": cand_data["summary"]["curatedSnapshotNcts"],
        "fetchedHasResultsTrials": len(trials),
        "fetchedInterventionalHasResultsTrials": len(interventional_trials),
        "trialsWithPrimaryOutcomes": len(trials_with_primary),
        "trialsWithPrimaryAnalyses": len(trials_with_analyses),
        "interventionalTrialsWithPrimaryAnalyses": len(interventional_with_analyses),
        "curatedLocalFallbackUsed": curated_local_fallback_used,
        "totalPrimaryOutcomes": len(all_primaries),
        "mappedSingleHpoPrimaryOutcomes": len(mapped_primaries),
        "uniqueMappedHpoTerms": len(mapped_unique_hpos),
        "trialsWithMappedSingleHpo": trials_with_mapped_hpo,
        "trialsWithMappedSingleHpoAndAdjudicatedPValue": trials_with_mapped_hpo_and_adjudicated,
        "primaryOutcomeAdjudication": {
            "Primary_Positive": po_outcome_counts.get("Primary_Positive", 0),
            "Primary_Null": po_outcome_counts.get("Primary_Null", 0),
            "Unadjudicated_No_PValue": po_outcome_counts.get("Unadjudicated_No_PValue", 0),
        },
        "mappedSingleHpoOutcomeAdjudication": {
            "Primary_Positive": mapped_po_outcome_counts.get("Primary_Positive", 0),
            "Primary_Null": mapped_po_outcome_counts.get("Primary_Null", 0),
            "Unadjudicated_No_PValue": mapped_po_outcome_counts.get("Unadjudicated_No_PValue", 0),
        },
        "trialLevelAdjudication": {
            "Primary_Positive": trial_outcome_counts.get("Primary_Positive", 0),
            "Primary_Null": trial_outcome_counts.get("Primary_Null", 0),
            "Unadjudicated_No_PValue": trial_outcome_counts.get("Unadjudicated_No_PValue", 0),
        },
        "primaryAdjudicationReasons": dict(po_reason_counts.most_common()),
        "trialAdjudicationReasons": dict(trial_reason_counts.most_common()),
        "trialsByDecade": dict(decade_counts),
    }

    payload_without_hash = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": utc_now_iso(),
        "sourceApi": CTGOV_API_BASE,
        "querySummary": {
            "filterAdvanced": "AREA[HasResults]true",
            "requestedFields": CTGOV_FIELDS.split(","),
            "chunkCount": len(chunk_files),
            "fetchState": fetch_state,
            "hpoTermsSha256": sha256_file(hpo_terms_path),
            "candidatesSummary": cand_data["summary"],
        },
        "funnel": funnel,
        "rejectionLedger": rejection_ledger,
        "sha256": "",
        "trials": trials,
    }

    # Compute deterministic content SHA-256 over the trials + funnel + rejectionLedger payload
    canonical_body = json.dumps(
        {
            "schemaVersion": payload_without_hash["schemaVersion"],
            "funnel": funnel,
            "rejectionLedger": rejection_ledger,
            "trials": trials,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    payload_without_hash["sha256"] = sha256_bytes(canonical_body)

    atomic_write_json(out_path, payload_without_hash, compact=True)
    file_sha = sha256_file(out_path)
    return {
        "outputPath": str(out_path),
        "fileSha256": file_sha,
        "contentSha256": payload_without_hash["sha256"],
        "funnel": funnel,
        "rejectionLedger": rejection_ledger,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract-candidates", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--parse", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--ot-dir", type=Path, default=DEFAULT_OT_DIR)
    parser.add_argument("--curated-trials", type=Path, default=DEFAULT_CURATED_TRIALS)
    parser.add_argument("--hpo-terms", type=Path, default=DEFAULT_HPO_TERMS)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--chunk-size", type=int, default=80)
    parser.add_argument("--sleep", type=float, default=0.25)
    parser.add_argument("--max-chunks", type=int, default=None)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args(argv)

    if not any((args.extract_candidates, args.fetch, args.parse, args.all)):
        parser.error("Specify at least one of --extract-candidates, --fetch, --parse, or --all")

    candidates_path = args.out_dir / "candidates.json"
    chunks_dir = args.out_dir / "chunks"
    output_path = args.out_dir / "ctgov_primary_endpoints.json"

    if args.extract_candidates or args.all:
        cand = extract_candidates(
            ot_dir=args.ot_dir,
            curated_trials_path=args.curated_trials,
            hpo_terms_path=args.hpo_terms,
            out_path=candidates_path,
        )
        print("Candidate extraction complete:", json.dumps(cand["summary"], indent=2), flush=True)

    if args.fetch or args.all:
        state = fetch_ctgov_chunks(
            candidates_path=candidates_path,
            out_dir=args.out_dir,
            chunk_size=args.chunk_size,
            sleep_s=args.sleep,
            max_chunks=args.max_chunks,
            refresh=args.refresh,
        )
        print("Fetch complete:", json.dumps(state, indent=2), flush=True)

    if args.parse or args.all:
        res = parse_all_fetched_studies(
            candidates_path=candidates_path,
            chunks_dir=chunks_dir,
            hpo_terms_path=args.hpo_terms,
            out_path=output_path,
            curated_trials_path=args.curated_trials,
        )
        print("Parse complete:", flush=True)
        print("Output file:", res["outputPath"], flush=True)
        print("File SHA-256:", res["fileSha256"], flush=True)
        print("Content SHA-256:", res["contentSha256"], flush=True)
        print("Funnel:", json.dumps(res["funnel"], indent=2), flush=True)
        print("Rejection ledger:", json.dumps(res["rejectionLedger"], indent=2), flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
