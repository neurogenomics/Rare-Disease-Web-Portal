"""Wave 2 public translational & biophysical atlas loaders:
- GeneBayes s_het heterozygous selection posteriors (Zeng et al., Nature Genetics 2024)
- gnomAD v2.1.1 + ExAC sub-gene Regional Missense Constraint (RMC) & Quinlan Constrained Coding Regions (CCRs v2)
- Human Protein Atlas 155-cell-type single-cell tropism (Microglia, Oligodendrocytes, Astrocytes, Neurons, Endothelial, Cardiomyocytes, Hepatocytes)
- GTEx v10 54-tissue bulk median TPM (upgraded from v8)
- GENCODE v47 transcript architecture (protein-coding isoform multiplicity, NMD, retained intron, MANE Plus Clinical)
- Stoke Therapeutics TANGO RNA-seq & CHX-validated NMD poison-exon catalog (Lim et al., Nature Communications 2020)
- Human CSF & plasma target-engagement biomarker readiness (Yang et al., Nature Neuroscience 2021 CSF SomaScan + Sun et al., Nature 2023 UKB-PPP Olink Explore 3072)
- FDA Orphan Drug Designations 1983-2026 (full OOPD registry) & Europe PMC SRC:PAT patent sweep
- Ensembl 113 Compara human-to-mouse protein sequence identity
- Non-collapsed Go-to-GMP translational readiness audit (CRIM immunogenicity, cell-type-to-vector match, isoform splicing risk, CSF/Olink biomarker readiness, preclinical model fidelity, 5-registry competition/IP)
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

from scripts.biologics.competition import AMBIGUOUS_SYMBOLS, GENERIC_DISEASE_TERMS, _norm_disease_phrase

MAIN_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RE_GNAME = re.compile(r'gene_name "([^"]+)"')
RE_TBIOTYPE = re.compile(r'transcript_type "([^"]+)"')
RE_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
RE_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)
RE_TAG = re.compile(r"<[^>]+>")


def _iter_xlsx_rows(path: Path, sheet_num: int):
    """Stream rows from an .xlsx worksheet using only Python stdlib (zipfile + ElementTree)."""
    with zipfile.ZipFile(path) as zf:
        sst: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{MAIN_NS}si"):
                sst.append("".join(t.text or "" for t in si.iter(f"{MAIN_NS}t")))
        sp = f"xl/worksheets/sheet{sheet_num}.xml"
        if sp not in zf.namelist():
            return
        with zf.open(sp) as fh:
            for _, elem in ET.iterparse(fh, events=("end",)):
                if elem.tag.endswith("}row"):
                    vals: list[str] = []
                    for c in elem:
                        t = c.attrib.get("t")
                        v = c.find(f"{MAIN_NS}v")
                        if v is not None and v.text is not None:
                            vals.append(sst[int(v.text)] if t == "s" else v.text)
                        else:
                            is_el = c.find(f"{MAIN_NS}is")
                            vals.append("".join(is_el.itertext()) if is_el is not None else "")
                    yield vals
                    elem.clear()


def _load_hgnc_maps(hgnc_path: Path | None) -> tuple[dict[str, str], dict[str, str]]:
    hgnc_id_to_sym: dict[str, str] = {}
    ensg_to_sym: dict[str, str] = {}
    if not hgnc_path or not hgnc_path.exists():
        return hgnc_id_to_sym, ensg_to_sym
    with hgnc_path.open(encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if row.get("status") != "Approved":
                continue
            sym = (row.get("symbol") or "").strip()
            if not sym:
                continue
            if row.get("hgnc_id"):
                hgnc_id_to_sym[row["hgnc_id"].strip()] = sym
            if row.get("ensembl_gene_id"):
                ensg_to_sym[row["ensembl_gene_id"].strip().split(".")[0]] = sym
    return hgnc_id_to_sym, ensg_to_sym


def load_genebayes_shet(path: Path, hgnc_path: Path) -> dict[str, dict]:
    """Load GeneBayes s_het posterior means and 95% credible intervals (Zeng et al., Nature Genetics 2024)."""
    if not path.exists():
        return {}
    hgnc_id_to_sym, ensg_to_sym = _load_hgnc_maps(hgnc_path)
    out: dict[str, dict] = {}
    header = None
    for vals in _iter_xlsx_rows(path, 2):  # Supplementary Table 1
        if header is None:
            header = vals
            continue
        if len(vals) < 9:
            continue
        sym = hgnc_id_to_sym.get(vals[1].strip()) or ensg_to_sym.get(vals[0].strip().split(".")[0])
        if not sym:
            continue
        try:
            pm = float(vals[6])
            lo = float(vals[7])
            hi = float(vals[8])
        except ValueError:
            continue
        out[sym] = dict(
            shetPostMean=round(pm, 5),
            shetLog10=round(math.log10(max(1e-6, pm)), 4),
            shetLower95=round(lo, 5),
            shetUpper95=round(hi, 5),
        )
    return out


def load_regional_missense_constraint(gnomad_rmc_path: Path, exac_rmc_path: Path | None = None) -> dict[str, dict]:
    """Load sub-gene regional missense constraint breakpoints (gnomAD v2.1.1 RMC supplemented by ExAC RMC)."""
    by_gene: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    if gnomad_rmc_path.exists():
        with gnomad_rmc_path.open(encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                g = (row.get("gene_name") or "").strip()
                if not g:
                    continue
                try:
                    oe = float(row["oe"])
                    chisq = float(row["chisq"])
                except (ValueError, KeyError):
                    continue
                span = f"{row.get('start_aa', '')}-{row.get('stop_aa', '')}"
                by_gene[g].append((oe, chisq, span))
    if exac_rmc_path and exac_rmc_path.exists():
        with exac_rmc_path.open(encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                g = (row.get("gene") or "").strip()
                if not g or g in by_gene:
                    continue
                try:
                    oe = float(row["obs_exp"])
                    chisq = float(row["chisq_diff_null"])
                except (ValueError, KeyError):
                    continue
                by_gene[g].append((oe, chisq, row.get("amino_acids", "")))

    out: dict[str, dict] = {}
    for g, items in by_gene.items():
        oes = [x[0] for x in items]
        chis = [x[1] for x in items]
        min_item = min(items, key=lambda x: x[0])
        out[g] = dict(
            rmcHasBreakpoint=True,
            rmcRegionCount=len(items),
            rmcMinOe=round(min(oes), 4),
            rmcMaxOe=round(max(oes), 4),
            rmcOeContrast=round(max(oes) - min(oes), 4),
            rmcMaxChisq=round(max(chis), 2),
            rmcMostConstrainedSpan=min_item[2],
        )
    return out


def load_ccrs_v2(path: Path) -> dict[str, dict]:
    """Load Quinlan Lab Constrained Coding Regions v2 (autosomal sub-gene coding depletion)."""
    if not path.exists():
        return {}
    ccr_max: dict[str, float] = defaultdict(float)
    ccr_bp95: dict[str, int] = defaultdict(int)
    ccr_bp99: dict[str, int] = defaultdict(int)
    ccr_tot: dict[str, int] = defaultdict(int)
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        next(fh, None)
        for line in fh:
            p = line.split("\t", 6)
            if len(p) < 5:
                continue
            g = p[4]
            try:
                pct = float(p[3])
                bp = int(p[2]) - int(p[1])
            except ValueError:
                continue
            if pct > ccr_max[g]:
                ccr_max[g] = pct
            ccr_tot[g] += bp
            if pct >= 95.0:
                ccr_bp95[g] += bp
            if pct >= 99.0:
                ccr_bp99[g] += bp
    return {
        g: dict(
            ccrMaxPct=round(ccr_max[g], 2),
            ccrFracGe95=round(ccr_bp95[g] / max(1, ccr_tot[g]), 4),
            ccrBpGe99=int(ccr_bp99[g]),
        )
        for g in ccr_max
    }


def load_hpa_single_cell_tropism(path: Path) -> dict[str, dict]:
    """Load Human Protein Atlas 155-cell-type single-cell RNA-seq for brain & organ vector tropism matching."""
    if not path.exists():
        return {}
    BRAIN_MAP = {
        "microglia": "microglia",
        "oligodendrocytes": "oligodendrocytes",
        "oligodendrocyte progenitor cells": "opc",
        "astrocytes": "astrocytes",
        "brain excitatory neurons": "excitatory_neurons",
        "brain inhibitory neurons": "inhibitory_neurons",
        "other brain neurons": "other_neurons",
        "vascular endothelial cells": "endothelial",
    }
    OTHER_MAP = {
        "cardiomyocytes": "cardiomyocytes",
        "hepatocytes": "hepatocytes",
        "macrophages": "macrophages",
        "monocytes": "monocytes",
        "cone photoreceptor cells": "photoreceptors",
        "rod photoreceptor cells": "photoreceptors",
        "schwann cells": "schwann",
    }
    per_gene: dict[str, dict[str, float]] = defaultdict(dict)
    with zipfile.ZipFile(path) as zf:
        with zf.open(zf.namelist()[0]) as raw:
            next(raw, None)
            for b in raw:
                parts = b.decode("utf-8", "replace").rstrip("\n").split("\t")
                if len(parts) < 4:
                    continue
                g = parts[1].strip()
                ct = parts[2].strip()
                if not g or (ct not in BRAIN_MAP and ct not in OTHER_MAP):
                    continue
                try:
                    val = float(parts[3])
                except ValueError:
                    continue
                key = BRAIN_MAP.get(ct) or OTHER_MAP[ct]
                if val > per_gene[g].get(key, -1.0):
                    per_gene[g][key] = val

    out: dict[str, dict] = {}
    brain_keys = ("microglia", "oligodendrocytes", "opc", "astrocytes", "excitatory_neurons", "inhibitory_neurons", "other_neurons", "endothelial")
    for g, m in per_gene.items():
        bvals = {k: m.get(k, 0.0) for k in brain_keys}
        bsum = sum(bvals.values())
        bmax_k = max(brain_keys, key=lambda k: bvals[k])
        bmax_v = bvals[bmax_k]
        neu_max = max(bvals["excitatory_neurons"], bvals["inhibitory_neurons"], bvals["other_neurons"])
        out[g] = dict(
            scMicroglia=round(bvals["microglia"], 1),
            scOligodendrocyte=round(bvals["oligodendrocytes"], 1),
            scAstrocyte=round(bvals["astrocytes"], 1),
            scNeuronMax=round(neu_max, 1),
            scEndothelial=round(bvals["endothelial"], 1),
            scCardiomyocyte=round(m.get("cardiomyocytes", 0.0), 1),
            scHepatocyte=round(m.get("hepatocytes", 0.0), 1),
            scMacrophage=round(m.get("macrophages", 0.0), 1),
            scPhotoreceptor=round(m.get("photoreceptors", 0.0), 1),
            scPrimaryBrainCell=(bmax_k if bmax_v >= 5.0 else "low_or_absent_brain"),
            scPrimaryBrainNcpm=round(bmax_v, 1),
            scMicrogliaShare=round(bvals["microglia"] / max(0.1, bsum), 3) if bsum >= 5.0 else 0.0,
            scOligoShare=round(bvals["oligodendrocytes"] / max(0.1, bsum), 3) if bsum >= 5.0 else 0.0,
            scMicrogliaDominant=bool(bvals["microglia"] >= 20.0 and bvals["microglia"] >= 2.0 * max(bvals["oligodendrocytes"], bvals["astrocytes"], neu_max, 1.0)),
            scOligoDominant=bool(bvals["oligodendrocytes"] >= 20.0 and bvals["oligodendrocytes"] >= 2.0 * max(bvals["microglia"], bvals["astrocytes"], neu_max, 1.0)),
        )
    return out


def load_gencode_v47_isoforms(path: Path) -> dict[str, dict]:
    """Parse GENCODE v47 GTF for protein-coding isoform multiplicity, NMD transcripts, retained introns & MANE Plus Clinical."""
    if not path.exists():
        return {}
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])  # coding, nmd, ri, mane_plus
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("#") or "\ttranscript\t" not in line:
                continue
            mg = RE_GNAME.search(line)
            if not mg:
                continue
            g = mg.group(1)
            mb = RE_TBIOTYPE.search(line)
            bt = mb.group(1) if mb else ""
            c = counts[g]
            if bt == "protein_coding":
                c[0] += 1
            elif bt == "nonsense_mediated_decay":
                c[1] += 1
            elif bt == "retained_intron":
                c[2] += 1
            if "MANE_Plus_Clinical" in line:
                c[3] += 1
    return {
        g: dict(
            gencodeCodingIsoforms=c[0],
            gencodeNmdTranscripts=c[1],
            gencodeRetainedIntrons=c[2],
            hasManePlusClinical=(c[3] > 0),
        )
        for g, c in counts.items()
    }


def load_tango_poison_exons(moesm5_path: Path, moesm6_path: Path | None = None) -> dict[str, dict]:
    """Load Stoke Therapeutics RNA-seq & CHX-validated non-productive/poison-exon NMD events (Lim et al., Nat Commun 2020)."""
    events: dict[str, int] = defaultdict(int)
    as_types: dict[str, set[str]] = defaultdict(set)
    chx_genes: set[str] = set()
    if moesm5_path.exists():
        for i, vals in enumerate(_iter_xlsx_rows(moesm5_path, 1)):
            if i < 2 or not vals or not vals[0].strip():
                continue
            g = vals[0].strip()
            events[g] += 1
            if len(vals) >= 3 and vals[2].strip():
                as_types[g].add(vals[2].strip())
    if moesm6_path and moesm6_path.exists():
        for i, vals in enumerate(_iter_xlsx_rows(moesm6_path, 1)):
            if i < 2 or not vals or not vals[0].strip():
                continue
            chx_genes.add(vals[0].strip())
    all_g = set(events) | chx_genes
    return {
        g: dict(
            tangoNmdEvents=int(events.get(g, 0)),
            tangoAsTypes=sorted(as_types.get(g, ()))[:4],
            tangoChxValidated=(g in chx_genes),
        )
        for g in all_g
    }


def load_biomarker_assays(ukb_olink_path: Path, yang_csf_path: Path) -> dict[str, dict]:
    """Load UKB-PPP Olink Explore 3072 assay QC (Sun et al., Nature 2023 ST3) & Yang et al. (Nat Neurosci 2021) CSF/Brain/Plasma SomaScan QC."""
    out: dict[str, dict] = defaultdict(lambda: dict(
        olinkAssayAvailable=False, olinkId="", olinkPanel="", olinkPctBelowLod=None, olinkCvPct=None,
        csfProteomeVerified=False, brainProteomeVerified=False, somaPlasmaVerified=False,
    ))
    if ukb_olink_path.exists():
        for i, r in enumerate(_iter_xlsx_rows(ukb_olink_path, 4)):  # ST3
            if i < 2 or len(r) < 12 or not r[4].strip():
                continue
            try:
                lod = round(float(r[10]) * 100.0, 2) if r[10] else None
            except ValueError:
                lod = None
            try:
                cv = round(float(r[11]), 2) if r[11] else None
            except ValueError:
                cv = None
            for sym in re.split(r"[_/,\s]+", r[4].strip()):
                if not sym:
                    continue
                rec = out[sym]
                # Keep lowest %belowLOD if a protein has multiple Olink assays
                if not rec["olinkAssayAvailable"] or (lod is not None and (rec["olinkPctBelowLod"] is None or lod < rec["olinkPctBelowLod"])):
                    rec["olinkAssayAvailable"] = True
                    rec["olinkId"] = r[1].strip()
                    rec["olinkPanel"] = r[3].strip()
                    rec["olinkPctBelowLod"] = lod
                    rec["olinkCvPct"] = cv

    if yang_csf_path.exists():
        for i, r in enumerate(_iter_xlsx_rows(yang_csf_path, 3)):  # TableS2
            if i < 2 or len(r) < 9 or not r[4].strip():
                continue
            for sym in re.split(r"[;,\s/|]+", r[4].strip()):
                if not sym:
                    continue
                rec = out[sym]
                if r[6].strip() == "Yes":
                    rec["csfProteomeVerified"] = True
                if r[7].strip() == "Yes":
                    rec["somaPlasmaVerified"] = True
                if r[8].strip() == "Yes":
                    rec["brainProteomeVerified"] = True
    return dict(out)


def load_fda_orphan_designations(path: Path) -> list[dict]:
    """Parse full 1983-2026 FDA Orphan Drug Designation HTML-XLS export."""
    if not path.exists():
        return []
    raw = path.read_text("utf-8", errors="replace")
    rows: list[dict] = []
    for idx, m in enumerate(RE_TR.finditer(raw)):
        if idx == 0:
            continue
        cells = [RE_TAG.sub("", c).replace("&nbsp;", "").strip() for c in RE_TD.findall(m.group(1))]
        if len(cells) < 7:
            continue
        gen_name = cells[0]
        trade = cells[1]
        date_str = cells[2]
        indication = cells[3]
        status = cells[4]
        approval = cells[6]
        sponsor = cells[9] if len(cells) > 9 else ""
        if not gen_name and not indication:
            continue
        rows.append(dict(
            genericName=gen_name[:140],
            tradeName=trade[:80],
            date=date_str,
            indication=indication[:180],
            status=status,
            approved=("Approved" in approval and "Not FDA Approved" not in approval),
            withdrawn=("Withdrawn" in status or "Revoked" in status),
            sponsor=sponsor[:80],
            _norm_prod=_norm_disease_phrase(gen_name + " " + trade),
            _norm_ind=_norm_disease_phrase(indication),
        ))
    return rows


def build_fda_orphan_index(fda_rows: list[dict]) -> dict:
    """Build fast token & normalized-indication lookup over FDA Orphan Drug Designations."""
    by_token: dict[str, list[int]] = defaultdict(list)
    by_ind_word: dict[str, list[int]] = defaultdict(list)
    tok_re = re.compile(r"\b[A-Za-z][A-Za-z0-9]{2,15}\b")
    for idx, r in enumerate(fda_rows):
        for t in set(tok_re.findall(r["genericName"] + " " + r["indication"])):
            tu = t.upper()
            if len(tu) >= 4:
                by_token[tu].append(idx)
        for w in set(r["_norm_ind"].split()):
            if len(w) >= 6:
                by_ind_word[w].append(idx)
    return dict(rows=fda_rows, byToken=dict(by_token), byIndWord=dict(by_ind_word))


def match_stratum_fda_orphan(
    gene: str,
    disease_name: str,
    diagnoses: list[str] | set[str],
    ds: dict,
    fda_index: dict,
    hgnc_names: dict | None = None,
    mondo_syns: dict | None = None,
    entity: str = "",
) -> dict:
    """Match a gene-disease stratum against FDA Orphan Drug Designations (exact vs adjacent indication)."""
    rows = fda_index.get("rows") or []
    if not rows:
        return dict(exactCount=0, activeExactCount=0, adjacentCount=0, topExact=[], topAdjacent=[])

    # Build normalized disease phrases (strictly excluding generic multi-gene umbrellas)
    d_phrases: set[str] = set()
    raw_names = [disease_name]
    if entity and mondo_syns and entity in mondo_syns:
        raw_names.extend(mondo_syns[entity])
    for d_id in (diagnoses or ()):
        if d_id in ds:
            raw_names.extend(x for x in ds[d_id].get("names", {}).values() if x)
        if mondo_syns and d_id in mondo_syns:
            raw_names.extend(mondo_syns[d_id])
    for nm in raw_names:
        np_ = _norm_disease_phrase(nm)
        if len(np_) >= 10 and np_ not in GENERIC_DISEASE_TERMS:
            d_phrases.add(np_)

    # Candidate rows from gene token OR rare disease rare-word tokens
    cand_idxs: set[int] = set()
    gu = gene.upper()
    if len(gu) >= 4 and gu not in AMBIGUOUS_SYMBOLS:
        cand_idxs.update(fda_index["byToken"].get(gu, ()))
    hinfo = (hgnc_names or {}).get(gene) or {}
    prot_name = _norm_disease_phrase(hinfo.get("name", ""))
    for dp in d_phrases:
        words = [w for w in dp.split() if len(w) >= 6 and w not in ("syndrome", "disease", "disorder", "deficiency", "type", "related", "autosomal", "recessive", "dominant", "hereditary", "congenital", "infantile", "juvenile", "adult", "progressive", "neuropathy", "encephalopathy", "leukodystrophy")]
        if words:
            best_w = min(words, key=lambda w: len(fda_index["byIndWord"].get(w, ())))
            if len(fda_index["byIndWord"].get(best_w, ())) <= 400:
                cand_idxs.update(fda_index["byIndWord"].get(best_w, ()))

    exact_hits = []
    adj_hits = []
    gene_re = re.compile(rf"\b{re.escape(gu)}\b", re.I) if (len(gu) >= 4 and gu not in AMBIGUOUS_SYMBOLS) else None
    prot_ok = len(prot_name) >= 12 and prot_name not in ("transmembrane protein", "membrane protein", "solute carrier")
    gene_therapy_re = re.compile(r"\b(aav\w*|adeno-associated|lentivir\w*|gene therapy|recombinant human|mrna|antisense|oligonucleotide)\b", re.I)
    oncology_re = re.compile(r"\b(cancer|tumor|tumour|glioma|glioblastoma|leukemia|leukaemia|lymphoma|carcinoma|melanoma|sarcoma|myeloma|neoplasm|neuroblastoma)\b", re.I)
    for idx in sorted(cand_idxs):
        r = rows[idx]
        gene_in_prod = bool(gene_re and gene_re.search(r["genericName"]))
        prod_hit = bool(gene_in_prod or (prot_ok and prot_name in r["_norm_prod"]))
        ind_clean = re.sub(r"^(?:for the )?(?:treatment|prevention|diagnosis|management) of ", "", r["_norm_ind"]).strip()
        ind_hit = bool(
            (gene_re and gene_re.search(r["indication"]))
            or any(
                re.search(rf"\b{re.escape(dp)}\b", ind_clean)
                or (len(ind_clean) >= 12 and ind_clean not in GENERIC_DISEASE_TERMS and re.search(rf"\b{re.escape(ind_clean)}\b", dp))
                for dp in d_phrases
            )
        )
        # Direct gene-specific genetic/replacement product (e.g. AAV9-HGSNAT) for a non-oncology rare indication is exact unless stratum is oncology
        is_direct_gene_prod = bool(gene_in_prod and gene_therapy_re.search(r["genericName"]) and not oncology_re.search(r["indication"]))
        item = dict(
            product=r["genericName"],
            date=r["date"],
            indication=r["indication"],
            status=r["status"],
            approved=r["approved"],
            withdrawn=r["withdrawn"],
        )
        if ind_hit or is_direct_gene_prod:
            exact_hits.append(item)
        elif prod_hit:
            adj_hits.append(item)

    active_exact = [x for x in exact_hits if not x["withdrawn"]]
    return dict(
        exactCount=len(exact_hits),
        activeExactCount=len(active_exact),
        adjacentCount=len(adj_hits),
        topExact=exact_hits[:4],
        topAdjacent=adj_hits[:3],
    )


def load_epmc_biologics_patents(path: Path) -> dict[str, dict]:
    """Load Europe PMC SRC:PAT (EPO/WIPO/USPTO) biologics patent sweep."""
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text())
        return d.get("genes") or {}
    except Exception:
        return {}


def load_human_mouse_identity(path: Path, hgnc_path: Path | None = None) -> dict[str, dict]:
    """Load human-to-mouse protein sequence % identity (UniProt Swiss-Prot + MGI orthologs or Ensembl Compara)."""
    if not path.exists() or path.stat().st_size == 0:
        return {}
    out: dict[str, dict] = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        if hdr and hdr[0] == "human_gene" and len(hdr) >= 7:
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if len(p) < 7:
                    continue
                try:
                    pid = float(p[6])
                except ValueError:
                    continue
                out[p[0]] = dict(mouseProteinIdentityPct=round(pid, 1), mouseHomologyType="swissprot_mgi_ortholog")
            return out
    _, ensg_to_sym = _load_hgnc_maps(hgnc_path)
    best: dict[str, tuple[int, float, str]] = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        if len(hdr) < 9:
            return {}
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) < 9:
                continue
            if p[7] == "homo_sapiens" and p[2] == "mus_musculus":
                ensg, pid_s = p[5].split(".")[0], p[8]
            elif p[7] == "mus_musculus" and p[2] == "homo_sapiens":
                ensg, pid_s = p[0].split(".")[0], p[3]
            else:
                continue
            sym = ensg_to_sym.get(ensg)
            if not sym:
                continue
            try:
                pid = float(pid_s)
            except ValueError:
                continue
            htype = p[4]
            prio = 2 if htype == "ortholog_one2one" else (1 if htype == "ortholog_one2many" else 0)
            if sym not in best or (prio, pid) > (best[sym][0], best[sym][1]):
                best[sym] = (prio, pid, htype)
    return {
        g: dict(mouseProteinIdentityPct=round(pid, 1), mouseHomologyType=htype)
        for g, (_, pid, htype) in best.items()
    }


def compute_translational_readiness(
    *,
    gene: str,
    is_bi_or_xl: bool,
    is_mono: bool = False,
    delivery_tier: str,
    up: dict,
    allelic: dict,
    eligible_modalities: list[str],
    sc: dict,
    genc: dict,
    tango: dict,
    bio: dict,
    enr: dict,
    cs: dict,
    comp: dict,
    fda_odd: dict,
    patents: dict,
    mouse_id: dict,
) -> dict:
    """Non-collapsed Go-to-GMP translational readiness audit across 6 independent operational gates."""
    # 1. CRIM / anti-drug antibody immunogenicity risk (for AR/XL/unspecified-non-AD protein replacement or AAV)
    n_plof = allelic.get("nNonsense", 0) + allelic.get("nFrameshift", 0) + allelic.get("nSplice", 0)
    n_mis = allelic.get("nMissense", 0)
    denom = n_plof + n_mis
    null_frac = round(n_plof / denom, 3) if denom >= 3 else None
    if is_mono and not is_bi_or_xl:
        crim_status = "crim_pos_intact_wt_allele"
        crim_note = f"Monoallelic/AD with intact WT allele ({f'{null_frac:.0%} ClinVar pLoF' if null_frac is not None else 'low ClinVar count'}) — endogenous WT protein confers immune tolerance"
    elif null_frac is not None and null_frac >= 0.80:
        crim_status = "high_crim_neg_ada_risk"
        crim_note = f"{null_frac:.0%} ClinVar P/LP alleles are pLoF ({n_plof}/{denom}) — high CRIM-negative neutralizing ADA risk for systemic ERT; favors HSC-GT central tolerance or immune-tolerance induction"
    elif null_frac is not None and null_frac >= 0.50:
        crim_status = "moderate_mixed_crim"
        crim_note = f"{null_frac:.0%} ClinVar pLoF ({n_plof}/{denom}) — screen patient CRIM/residual-protein status before ERT/AAV"
    elif null_frac is not None:
        crim_status = "low_crim_pos_expected"
        crim_note = f"{null_frac:.0%} ClinVar pLoF ({n_plof}/{denom}) — residual missense protein reduces CRIM-negative ADA risk"
    else:
        crim_status = "unassessed_low_variant_count"
        crim_note = "Too few ClinVar P/LP coding alleles (<3) to estimate CRIM-negative fraction"

    # 2. Cell-type-to-vector match (HPA 155-cell-type single-cell tropism + soluble vs TM lysosomal biophysics)
    top_cell = sc.get("scPrimaryBrainCell", "unmapped")
    if delivery_tier == "T1b_Lysosomal_CrossCorrectable":
        vec_match = "cross_correctable_luminal_enzyme"
        vec_note = f"Soluble luminal lysosomal protein (0 TM helices); primary brain cell={top_cell} — supports BBB-shuttle ERT, depot AAV, or HSC-GT cross-correction"
    elif delivery_tier == "T1b_Lysosomal_Membrane_CellAutonomous":
        vec_match = "cell_autonomous_lysosomal_membrane_only"
        vec_note = f"Transmembrane lysosomal protein ({up.get('n_tm', 0)} TM helices) — NOT cross-correctable by soluble ERT; requires cell-autonomous AAV/HSC matching {top_cell}"
    elif sc.get("scMicrogliaDominant"):
        vec_match = "microglia_dominant_hsc_preferred"
        vec_note = f"Microglia-dominant ({sc.get('scMicroglia', 0)} nCPM, {sc.get('scMicrogliaShare', 0):.0%} of brain signal) — standard AAV9 poorly transduces microglia; ex vivo HSC-GT / myeloid replacement preferred"
    elif sc.get("scOligoDominant"):
        vec_match = "oligodendrocyte_dominant_oligo_aav"
        vec_note = f"Oligodendrocyte-dominant ({sc.get('scOligodendrocyte', 0)} nCPM, {sc.get('scOligoShare', 0):.0%} of brain signal) — requires oligodendrocyte-tropic AAV/promoter (not HSC-GT)"
    else:
        vec_match = "standard_compartment_match"
        vec_note = f"Primary brain cell={top_cell} ({sc.get('scPrimaryBrainNcpm', 0)} nCPM); match capsid/route to {delivery_tier}"

    # 3. Isoform / splicing complexity (GENCODE v47) & TANGO poison-exon verification
    n_iso = genc.get("gencodeCodingIsoforms", 0)
    mane_plus = bool(genc.get("hasManePlusClinical"))
    if mane_plus or n_iso >= 6:
        iso_status = "verify_brain_dominant_isoform"
        iso_note = f"GENCODE v47 lists {n_iso} protein-coding isoforms" + (" + MANE Plus Clinical" if mane_plus else "") + " — verify brain-dominant cDNA before AAV/protein synthesis"
    elif n_iso >= 1:
        iso_status = "low_isoform_complexity"
        iso_note = f"GENCODE v47 lists {n_iso} protein-coding isoform(s)"
    else:
        iso_status = "unmapped"
        iso_note = "GENCODE v47 isoform count unmapped"

    # 4. Target-engagement biomarker assay readiness (Human CSF SomaScan + UKB-PPP Olink + HPA MS plasma)
    has_csf = bool(bio.get("csfProteomeVerified"))
    has_olink = bool(bio.get("olinkAssayAvailable"))
    has_plasma = bool(enr.get("hpaPlasmaVerified"))
    if has_csf and (has_olink or has_plasma):
        bm_status = "csf_and_plasma_assay_ready"
        bm_note = "QC-verified in human CSF (Yang 2021) + plasma/Olink (" + (f"{bio['olinkId']} {bio['olinkPctBelowLod']}%<LOD" if has_olink else "HPA MS") + ")"
    elif has_olink or has_plasma or has_csf:
        parts = []
        if has_csf:
            parts.append("human CSF SomaScan QC-pass")
        if has_olink:
            parts.append(f"Olink {bio['olinkId']} ({bio['olinkPanel']}, {bio['olinkPctBelowLod']}%<LOD, CV {bio['olinkCvPct']}%)")
        if has_plasma:
            parts.append("HPA MS/IM plasma")
        bm_status = "partial_assay_ready"
        bm_note = " · ".join(parts)
    else:
        bm_status = "custom_biomarker_dev_required"
        bm_note = "Not detected in Yang CSF, UKB-PPP Olink 3072, or HPA MS plasma — requires custom LC-MS / enzymatic activity or downstream substrate PD assay"

    # 5. Preclinical model readiness (Mouse KO phenocopy + Ensembl 113 protein % identity)
    pid = mouse_id.get("mouseProteinIdentityPct")
    has_mko = bool(cs.get("koAllPhenoCount", 0) > 0)
    if has_mko and pid is not None and pid >= 80.0:
        mod_status = "strong_mouse_model_and_conservation"
        mod_note = f"Mouse KO phenocopy ({cs.get('koAllPhenoCount')} MP terms) + {pid}% human-mouse protein identity"
    elif has_mko:
        mod_status = "mouse_ko_available"
        mod_note = f"Mouse KO available ({cs.get('koAllPhenoCount')} MP terms)" + (f"; {pid}% human-mouse identity" if pid is not None else "")
    else:
        mod_status = "needs_model_or_ipsc"
        mod_note = "No MGI mouse KO phenocopy recorded" + (f" ({pid}% human-mouse identity)" if pid is not None else "") + " — rely on patient iPSC-derived CNS cells"

    # 6. 5-registry competition + stealth FDA ODD / NIH / patent clearance
    fda_active = fda_odd.get("activeExactCount", 0)
    nih_active = (enr.get("nihGrants") or {}).get("activeGrants", 0)
    pat_hits = patents.get("patentHits", 0)
    if not comp.get("strictWhiteSpace"):
        ip_status = "occupied_clinical_or_approved"
        ip_note = f"Existing clinical/approved program ({comp.get('tier')})" + (f" · {fda_active} active FDA ODD(s)" if fda_active else "")
    elif fda_active > 0:
        ip_status = "flagged_fda_orphan_preclinical"
        ip_note = f"{fda_active} active exact-indication FDA Orphan Drug Designation(s) ({fda_odd['topExact'][0]['product'][:60]})"
    elif nih_active > 0:
        ip_status = "flagged_nih_preclinical_grant"
        ip_note = f"{nih_active} active NIH RePORTER biologic grant(s) flagged — verify target/indication scope before committing"
    else:
        ip_status = "clear_across_5_registries"
        ip_note = f"0 OT 26.12 / CT.gov / curated / active FDA ODD / active NIH grants" + (f" ({pat_hits} broad EPMC patent hits — run formal FTO)" if pat_hits else " · 0 EPMC SRC:PAT hits (still run formal FTO)")

    return dict(
        crimNullFraction=null_frac,
        crimStatus=crim_status,
        crimNote=crim_note,
        cellTypeVectorMatch=vec_match,
        cellTypeVectorNote=vec_note,
        isoformStatus=iso_status,
        isoformNote=iso_note,
        tangoPoisonExonEvents=int(tango.get("tangoNmdEvents", 0)),
        tangoChxValidated=bool(tango.get("tangoChxValidated")),
        biomarkerStatus=bm_status,
        biomarkerNote=bm_note,
        preclinicalModelStatus=mod_status,
        preclinicalModelNote=mod_note,
        stealthCompetitionStatus=ip_status,
        stealthCompetitionNote=ip_note,
    )
