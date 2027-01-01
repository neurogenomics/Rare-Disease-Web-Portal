"""Enriched multi-modal public atlas loaders:
- ComplexPortal human stoichiometry (DN 1 - 0.5^k subunit poisoning)
- Google DeepMind AlphaMissense gene-level structural pathogenicity
- Sanger Project Score human CRISPR cell-autonomous essentiality
- UniProt extended structural features (coiled-coil, repeats, domains, IDRs, active/binding sites, disulfides, glycosylation, PDB, EC)
- GTEx v8 bulk 54-tissue median TPM & Human Protein Atlas secretome / MS plasma concentration
- IMPC unbiased genotype-phenotype assertions (zero literature curation bias)
- Alliance of Genome Resources 4-species phenotypes (Rat RGD, FlyBase, WormBase, Yeast SGD)
- Orphadata rare-disease point prevalence & clinical age of onset (Claim 3 stage_window + patient burden)
- MaveDB DMS experimental assay registry & NIH RePORTER active preclinical biologic grants
"""
from __future__ import annotations

import csv
import gzip
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

STOICH_RE = re.compile(r"([A-Z0-9]+)(?:-\d+)?\((\d+)\)")
PREVALENCE_ORDER = {
    ">1 / 1 000": 5,
    "1-5 / 10 000": 4,
    "1-9 / 100 000": 3,
    "1-9 / 1 000 000": 2,
    "<1 / 1 000 000": 1,
}


def load_complexportal_stoichiometry(path: Path, uniprot_to_gene: dict[str, str]) -> dict[str, dict]:
    """Parse EBI ComplexPortal 9606.tsv for human complex membership and exact subunit copy counts."""
    if not path.exists():
        return {}
    cpx_count: Counter[str] = Counter()
    max_copy: dict[str, int] = defaultdict(int)
    max_size: dict[str, int] = defaultdict(int)
    homomer_cpx: Counter[str] = Counter()

    with path.open(encoding="utf-8", errors="replace") as fh:
        header = fh.readline()
        if not header:
            return {}
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 5:
                continue
            members_str = parts[4]
            parsed = [(m.group(1), int(m.group(2))) for m in STOICH_RE.finditer(members_str)]
            if not parsed:
                continue
            # Treat stoichiometry 0 (unknown) as 1 for complex size, keep exact copy >= 2 for homomer count
            total_subunits = sum(max(1, c) for _, c in parsed)
            seen_genes = set()
            for acc, copy in parsed:
                g = uniprot_to_gene.get(acc)
                if not g:
                    continue
                if g not in seen_genes:
                    cpx_count[g] += 1
                    seen_genes.add(g)
                if copy > max_copy[g]:
                    max_copy[g] = copy
                if total_subunits > max_size[g]:
                    max_size[g] = total_subunits
                if copy >= 2:
                    homomer_cpx[g] += 1

    return {
        g: dict(
            cpComplexCount=int(cpx_count[g]),
            cpMaxSubunitCopy=int(max_copy[g]),
            cpMaxComplexSize=int(max_size[g]),
            cpHomomerComplexCount=int(homomer_cpx[g]),
        )
        for g in cpx_count
    }


def load_alphamissense_gene(path: Path, mane: dict, gnomad_path: Path | None = None) -> dict[str, float]:
    """Load DeepMind AlphaMissense gene-level mean pathogenicity mapped via MANE + gnomAD ENST transcripts."""
    if not path.exists():
        return {}
    am_by_enst: dict[str, float] = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("#") or line.startswith("transcript_id"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            try:
                am_by_enst[parts[0].split(".")[0]] = round(float(parts[1]), 4)
            except ValueError:
                pass

    out: dict[str, float] = {}
    for g, m in mane.items():
        enst = (m.get("Ensembl_nuc") or "").split(".")[0]
        if enst in am_by_enst:
            out[g] = am_by_enst[enst]

    if gnomad_path and gnomad_path.exists():
        best: dict[str, tuple[int, float]] = {}
        with gnomad_path.open(encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                t = (row.get("transcript") or "").split(".")[0]
                if t not in am_by_enst:
                    continue
                g = row["gene"]
                if g in out:
                    continue
                prio = 2 if row.get("mane_select") == "true" else (1 if row.get("canonical") == "true" else 0)
                if g not in best or prio > best[g][0]:
                    best[g] = (prio, am_by_enst[t])
        for g, (_, v) in best.items():
            out[g] = v
    return out


def load_sanger_crispr_essentiality(path: Path) -> dict[str, dict]:
    """Load Sanger Project Score binary CRISPR dependency scores across human cancer cell lines."""
    if not path.exists():
        return {}
    out: dict[str, dict] = {}
    with zipfile.ZipFile(path) as zf:
        name = zf.namelist()[0]
        with zf.open(name) as raw:
            lines = (b.decode("utf-8", "replace") for b in raw)
            hdr = next(lines, "").rstrip("\r\n").split("\t")
            n_lines = max(1, len(hdr) - 1)
            for line in lines:
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) < 2:
                    continue
                g = parts[0].strip()
                if not g:
                    continue
                deps = sum(1 for v in parts[1:] if v == "1")
                frac = deps / n_lines
                out[g] = dict(
                    crisprDepLines=deps,
                    crisprTotalLines=n_lines,
                    crisprEssentialFrac=round(frac, 4),
                    crisprCoreEssential=(frac >= 0.50),
                )
    return out


def load_uniprot_structural_ext(path: Path) -> dict[str, dict]:
    """Load UniProt extended biophysical & structural annotations (coiled-coil, repeats, domains, IDRs,
    active/binding sites, disulfides, glycosylation, solved human PDB structures, EC enzyme class)."""
    if not path.exists():
        return {}
    csv.field_size_limit(5_000_000)
    out: dict[str, dict] = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            g = (row.get("Gene Names (primary)") or "").strip()
            if not g or g in out:
                continue
            coiled = row.get("Coiled coil") or ""
            rep = row.get("Repeat") or ""
            dom = row.get("Domain [FT]") or ""
            reg = row.get("Region") or ""
            act = row.get("Active site") or ""
            bind = row.get("Binding site") or ""
            disulf = row.get("Disulfide bond") or ""
            glyco = row.get("Glycosylation") or ""
            pdb = row.get("PDB") or ""
            ec = (row.get("EC number") or "").strip()

            pdb_ids = [x.strip() for x in pdb.split(";") if x.strip()]
            out[g] = dict(
                nCoiledCoil=len(re.findall(r"\bCOILED\s+\d+", coiled)),
                nRepeats=len(re.findall(r"\bREPEAT\s+\d+", rep)),
                nDomains=len(re.findall(r"\bDOMAIN\s+\d+", dom)),
                nDisordered=len(re.findall(r'note="Disordered"', reg)),
                nActiveSites=len(re.findall(r"\bACT_SITE\s+\d+", act)),
                nBindingSites=len(re.findall(r"\bBINDING\s+\d+", bind)),
                nDisulfideBonds=len(re.findall(r"\bDISULFID\s+\d+", disulf)),
                nGlycosylation=len(re.findall(r"\bCARBOHYD\s+\d+", glyco)),
                nPdbStructures=len(pdb_ids),
                hasEcEnzyme=bool(ec),
                ecNumber=ec.split(";")[0].strip() if ec else "",
            )
    return out


def load_gtex_v8_tissue_tpm(path: Path) -> dict[str, dict]:
    """Load GTEx v8 or v10 bulk tissue median TPM for human Brain/Liver/Heart/Blood/Muscle/Nerve validation."""
    if not path.exists():
        return {}
    out: dict[str, dict] = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        next(fh, None)  # #1.2
        next(fh, None)  # dimensions
        hdr = next(fh, "").rstrip("\n").split("\t")
        tissues = hdr[2:]
        brain_idx = [i for i, t in enumerate(tissues) if t.startswith(("Brain - ", "Brain_"))]
        heart_idx = [i for i, t in enumerate(tissues) if t.startswith(("Heart - ", "Heart_"))]
        liver_idx = [i for i, t in enumerate(tissues) if t == "Liver"]
        blood_idx = [i for i, t in enumerate(tissues) if t in ("Whole Blood", "Whole_Blood")]
        muscle_idx = [i for i, t in enumerate(tissues) if t in ("Muscle - Skeletal", "Muscle_Skeletal")]
        nerve_idx = [i for i, t in enumerate(tissues) if t in ("Nerve - Tibial", "Nerve_Tibial")]

        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            g = parts[1].strip()
            if not g:
                continue
            vals = [float(x) for x in parts[2:]]
            brain_max = max((vals[i] for i in brain_idx), default=0.0)
            heart_max = max((vals[i] for i in heart_idx), default=0.0)
            liver = vals[liver_idx[0]] if liver_idx else 0.0
            blood = vals[blood_idx[0]] if blood_idx else 0.0
            muscle = vals[muscle_idx[0]] if muscle_idx else 0.0
            nerve = vals[nerve_idx[0]] if nerve_idx else 0.0
            gmax = max(vals) if vals else 0.0
            # If duplicate gene symbol in GTEx, keep higher max-TPM entry
            if g in out and out[g]["gtexMaxTpm"] >= gmax:
                continue
            out[g] = dict(
                gtexBrainMaxTpm=round(brain_max, 2),
                gtexHeartMaxTpm=round(heart_max, 2),
                gtexLiverTpm=round(liver, 2),
                gtexBloodTpm=round(blood, 2),
                gtexMuscleTpm=round(muscle, 2),
                gtexNerveTpm=round(nerve, 2),
                gtexMaxTpm=round(gmax, 2),
                gtexBrainToMax=round(brain_max / max(0.1, gmax), 3),
                gtexBrainHeartDual=(brain_max >= 10.0 and heart_max >= 10.0),
            )
    return out


def load_hpa_secretome_and_brain(path: Path) -> dict[str, dict]:
    """Load Human Protein Atlas secretome location, MS/immunoassay blood concentration, and brain specificity."""
    if not path.exists():
        return {}
    out: dict[str, dict] = {}
    with zipfile.ZipFile(path) as zf:
        with zf.open(zf.namelist()[0]) as raw:
            reader = csv.DictReader((b.decode("utf-8", "replace") for b in raw), delimiter="\t")
            for row in reader:
                g = (row.get("Gene") or "").strip()
                if not g or g in out:
                    continue
                sec_loc = (row.get("Secretome location") or "").strip()
                ms_s = (row.get("Blood concentration - Conc. blood MS [pg/L]") or "").strip()
                im_s = (row.get("Blood concentration - Conc. blood IM [pg/L]") or "").strip()

                def _num(s: str) -> float | None:
                    try:
                        return float(s) if s else None
                    except ValueError:
                        return None

                ms_v, im_v = _num(ms_s), _num(im_s)
                enr_str = (row.get("RNA tissue specific nTPM") or "").strip()
                liv_ntpm = None
                top_tissue = ""
                top_val = -1.0
                if enr_str:
                    for part in enr_str.split(";"):
                        if ":" in part:
                            tname, tval_s = part.split(":", 1)
                            tname = tname.strip()
                            tv = _num(tval_s.strip())
                            if tv is not None:
                                if tname.lower() == "liver":
                                    liv_ntpm = tv
                                if tv > top_val:
                                    top_val = tv
                                    top_tissue = f"{tname}: {tv:g} nTPM"
                out[g] = dict(
                    hpaSecretomeLoc=sec_loc,
                    hpaSecretedToBlood=("Secreted to blood" in sec_loc),
                    hpaSecretedToBrain=("Secreted to brain" in sec_loc),
                    hpaBloodMsPgL=ms_v,
                    hpaBloodImPgL=im_v,
                    hpaPlasmaVerified=bool(ms_v is not None or im_v is not None),
                    hpaBrainSpec=(row.get("RNA brain regional specificity") or "").strip(),
                    hpaSnBrainSpec=(row.get("RNA single nuclei brain specificity") or "").strip(),
                    hpaSubcellMain=(row.get("Subcellular main location") or "").strip(),
                    hpaTissueSpec=(row.get("RNA tissue specificity") or "").strip(),
                    hpaLiverNtpm=liv_ntpm,
                    hpaTopEnrichedTissue=top_tissue,
                )
    return out


def load_impc_unbiased_phenotypes(path: Path, hmd_path: Path) -> dict[str, dict]:
    """Load IMPC unbiased standardized mouse knockout genotype-phenotype calls (zero literature bias)."""
    if not (path.exists() and hmd_path.exists()):
        return {}
    mgi_to_human: dict[str, set[str]] = defaultdict(set)
    with hmd_path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 4 and parts[0].strip() and parts[3].strip().startswith("MGI:"):
                mgi_to_human[parts[3].strip()].add(parts[0].strip())

    hom_terms: dict[str, set[str]] = defaultdict(set)
    het_terms: dict[str, set[str]] = defaultdict(set)
    top_systems: dict[str, set[str]] = defaultdict(set)

    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            gmgi = (row.get("marker_accession_id") or "").strip()
            hsyms = mgi_to_human.get(gmgi)
            if not hsyms:
                continue
            zyg = (row.get("zygosity") or "").strip().lower()
            mp_id = (row.get("mp_term_id") or "").strip()
            top = (row.get("top_level_mp_term_name") or "").strip().lower()
            if not mp_id:
                continue
            for hs in hsyms:
                if zyg in ("homozygote", "hemizygote"):
                    hom_terms[hs].add(mp_id)
                elif zyg == "heterozygote":
                    het_terms[hs].add(mp_id)
                if top:
                    for part in top.split(","):
                        p = part.strip()
                        if p:
                            top_systems[hs].add(p)

    all_g = set(hom_terms) | set(het_terms)
    out = {}
    for g in all_g:
        sys_s = top_systems.get(g, set())
        out[g] = dict(
            impcUnbiasedHomCount=len(hom_terms.get(g, ())),
            impcUnbiasedHetCount=len(het_terms.get(g, ())),
            impcUnbiasedNeuro=any("nervous" in s or "behavior" in s for s in sys_s),
            impcUnbiasedVision=any("vision" in s for s in sys_s),
            impcUnbiasedCardio=any("cardiovascular" in s for s in sys_s),
            impcUnbiasedImmune=any("immune" in s or "hematopoietic" in s for s in sys_s),
            impcTopSystems=sorted(sys_s)[:6],
        )
    return out


def load_agr_multi_species(
    ortho_path: Path,
    rgd_path: Path,
    fb_path: Path,
    wb_path: Path,
    sgd_path: Path | None = None,
) -> dict[str, dict]:
    """Load Alliance of Genome Resources orthologs & phenotypes across Rat (RGD), Fly (FB), Worm (WB), Yeast (SGD)."""
    if not ortho_path.exists():
        return {}
    # Map non-human gene ID -> set of human HGNC symbols (best-score or >=3 algorithms)
    nonhuman_to_human: dict[str, set[str]] = defaultdict(set)
    human_orthos: dict[str, set[str]] = defaultdict(set)
    with gzip.open(ortho_path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("#") or line.startswith("Gene1ID"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 13:
                continue
            g1_id, g1_sym, t1, _, g2_id, g2_sym, t2, _, _, alg_m, _, best, best_rev = parts[:13]
            if t1 == "NCBITaxon:9606":
                hsym, oid, otax = g1_sym, g2_id, t2
            elif t2 == "NCBITaxon:9606":
                hsym, oid, otax = g2_sym, g1_id, t1
            else:
                continue
            if otax not in ("NCBITaxon:10116", "NCBITaxon:7227", "NCBITaxon:6239", "NCBITaxon:559292"):
                continue
            try:
                am = int(alg_m)
            except ValueError:
                am = 0
            if best == "Yes" or best_rev == "Yes" or am >= 3:
                nonhuman_to_human[oid].add(hsym)
                human_orthos[hsym].add(otax)

    def _scan_agr_pheno(p: Path | None, prefix: str) -> tuple[dict[str, set[str]], set[str], set[str]]:
        terms: dict[str, set[str]] = defaultdict(set)
        lethal_g: set[str] = set()
        neuro_g: set[str] = set()
        if not p or not p.exists():
            return terms, lethal_g, neuro_g
        with gzip.open(p, "rt", encoding="utf-8", errors="replace") as fh:
            rows = json.load(fh).get("data", [])
        for r in rows:
            oid = r.get("objectId") or ""
            if not oid.startswith(prefix):
                continue
            hsyms = nonhuman_to_human.get(oid)
            if not hsyms:
                continue
            stmt = (r.get("phenotypeStatement") or "").lower()
            if not stmt or "wild-type" in stmt or "normal" in stmt:
                continue
            is_leth = any(k in stmt for k in ("lethal", "inviable", "short lived", "premature death", "dead"))
            is_neu = any(k in stmt for k in ("neuro", "brain", "axon", "synap", "locomot", "uncoordinated", "seizure", "bang sensitive", "photoreceptor", "retina", "glia", "memory", "paralys"))
            for hs in hsyms:
                terms[hs].add(stmt[:80])
                if is_leth:
                    lethal_g.add(hs)
                if is_neu:
                    neuro_g.add(hs)
        return terms, lethal_g, neuro_g

    rat_t, rat_l, rat_n = _scan_agr_pheno(rgd_path, "RGD:")
    fly_t, fly_l, fly_n = _scan_agr_pheno(fb_path, "FB:FBgn")
    worm_t, worm_l, worm_n = _scan_agr_pheno(wb_path, "WB:WBGene")
    yeast_t, yeast_l, _ = _scan_agr_pheno(sgd_path, "SGD:")

    all_h = set(human_orthos) | set(rat_t) | set(fly_t) | set(worm_t) | set(yeast_t)
    out = {}
    for g in all_h:
        out[g] = dict(
            ratPhenoCount=len(rat_t.get(g, ())),
            ratLethal=(g in rat_l),
            ratNeuro=(g in rat_n),
            flyPhenoCount=len(fly_t.get(g, ())),
            flyLethal=(g in fly_l),
            flyNeuro=(g in fly_n),
            wormPhenoCount=len(worm_t.get(g, ())),
            wormLethal=(g in worm_l),
            wormNeuro=(g in worm_n),
            yeastPhenoCount=len(yeast_t.get(g, ())),
            yeastInviable=(g in yeast_l),
            agrSpeciesWithPheno=sum([
                len(rat_t.get(g, ())) > 0,
                len(fly_t.get(g, ())) > 0,
                len(worm_t.get(g, ())) > 0,
                len(yeast_t.get(g, ())) > 0,
            ]),
        )
    return out


def load_orphadata_epidemiology(prev_xml: Path, ages_xml: Path, gene_xml: Path) -> dict:
    """Parse Orphadata epidemiology (point/birth prevalence, exact AverageValue, CaseNumber), onset age & gene links."""
    by_orpha: dict[str, dict] = defaultdict(lambda: dict(
        orphaCode="", name="", prevalenceClass="", prevalenceGeographic="",
        pointPrevalencePer100k=None, birthPrevalencePer100k=None, annualIncidencePer100k=None,
        reportedCases=None, reportedFamilies=None,
        onsetAges=[], inheritances=[], genes=[],
    ))

    def _to_float(txt: str | None) -> float | None:
        if not txt:
            return None
        try:
            v = float(txt.strip())
            return v if v > 0 else None
        except ValueError:
            return None

    def _to_int(txt: str | None) -> int | None:
        if not txt:
            return None
        try:
            v = int(round(float(txt.strip())))
            return v if v > 0 else None
        except ValueError:
            return None

    # 1. Prevalence (en_product9_prev.xml)
    if prev_xml.exists():
        for _, elem in ET.iterparse(prev_xml, events=("end",)):
            if elem.tag != "Disorder":
                continue
            code = (elem.findtext("OrphaCode") or "").strip()
            name = (elem.findtext("Name") or "").strip()
            if code:
                oid = f"ORPHA:{code}"
                rec = by_orpha[oid]
                rec["orphaCode"] = oid
                if name and not rec["name"]:
                    rec["name"] = name
                best_rank, best_cls, best_geo = 0, "", ""
                pt_vals: list[tuple[int, float]] = []
                birth_vals: list[tuple[int, float]] = []
                inc_vals: list[tuple[int, float]] = []
                max_cases, max_fams = 0, 0
                for p in elem.findall(".//Prevalence"):
                    ptype = (p.findtext("PrevalenceType/Name") or "").strip()
                    pcls = (p.findtext("PrevalenceClass/Name") or "").strip()
                    pgeo = (
                        p.findtext("PrevalenceContinent/Name")
                        or p.findtext("PrevalenceGeographic/Name")
                        or p.findtext("Country/Name")
                        or ""
                    ).strip()
                    avg_val = _to_float(p.findtext("AverageValue"))
                    c_num = _to_int(p.findtext("CaseNumber"))
                    f_num = _to_int(p.findtext("FamilyNumber"))
                    if c_num and c_num > max_cases:
                        max_cases = c_num
                    if f_num and f_num > max_fams:
                        max_fams = f_num
                    geo_prio = 2 if pgeo in ("Worldwide", "Europe") else (1 if pgeo.upper() in ("UNITED STATES", "UNITED KINGDOM", "FRANCE", "GERMANY", "ITALY", "JAPAN", "NETHERLANDS", "SPAIN", "AUSTRALIA", "CANADA") else 0)
                    if avg_val is not None:
                        if ptype == "Point prevalence":
                            pt_vals.append((geo_prio, avg_val))
                        elif ptype == "Prevalence at birth":
                            birth_vals.append((geo_prio, avg_val))
                        elif ptype == "Annual incidence":
                            inc_vals.append((geo_prio, avg_val))
                    if ptype != "Point prevalence" and best_cls:
                        continue
                    rk = PREVALENCE_ORDER.get(pcls, 0)
                    # Prefer Worldwide / Europe point prevalence over regional single-country estimates
                    geo_bonus = 2 if pgeo in ("Worldwide", "Europe") else 0
                    if (rk + geo_bonus) > best_rank and pcls:
                        best_rank = rk + geo_bonus
                        best_cls = pcls
                        best_geo = pgeo
                if best_cls:
                    rec["prevalenceClass"] = best_cls
                    rec["prevalenceGeographic"] = best_geo

                def _pick_median(vals: list[tuple[int, float]]) -> float | None:
                    if not vals:
                        return None
                    top_p = max(x[0] for x in vals)
                    cand = sorted(x[1] for x in vals if x[0] == top_p)
                    return round(cand[len(cand) // 2], 4)

                rec["pointPrevalencePer100k"] = _pick_median(pt_vals)
                rec["birthPrevalencePer100k"] = _pick_median(birth_vals)
                rec["annualIncidencePer100k"] = _pick_median(inc_vals)
                rec["reportedCases"] = max_cases or None
                rec["reportedFamilies"] = max_fams or None
            elem.clear()

    # 2. Age of onset & Inheritance (en_product9_ages.xml)
    if ages_xml.exists():
        for _, elem in ET.iterparse(ages_xml, events=("end",)):
            if elem.tag != "Disorder":
                continue
            code = (elem.findtext("OrphaCode") or "").strip()
            name = (elem.findtext("Name") or "").strip()
            if code:
                oid = f"ORPHA:{code}"
                rec = by_orpha[oid]
                rec["orphaCode"] = oid
                if name and not rec["name"]:
                    rec["name"] = name
                ages = [(a.text or "").strip() for a in elem.findall(".//AverageAgeOfOnset/Name") if (a.text or "").strip()]
                inhs = [(i.text or "").strip() for i in elem.findall(".//TypeOfInheritance/Name") if (i.text or "").strip()]
                if ages:
                    rec["onsetAges"] = sorted(set(ages))
                if inhs:
                    rec["inheritances"] = sorted(set(inhs))
            elem.clear()

    # 3. Gene-Orpha links (en_product6.xml)
    by_gene: dict[str, list[dict]] = defaultdict(list)
    if gene_xml.exists():
        for _, elem in ET.iterparse(gene_xml, events=("end",)):
            if elem.tag != "Disorder":
                continue
            code = (elem.findtext("OrphaCode") or "").strip()
            if code:
                oid = f"ORPHA:{code}"
                rec = by_orpha[oid]
                rec["orphaCode"] = oid
                syms = sorted({(s.text or "").strip() for s in elem.findall(".//Gene/Symbol") + elem.findall(".//Gene/Smb") if (s.text or "").strip()})
                rec["genes"] = syms
                for s in syms:
                    by_gene[s].append(rec)
            elem.clear()

    return dict(byOrpha=dict(by_orpha), byGene=dict(by_gene))


def classify_onset_window(onset_ages: list[str]) -> str:
    """Summarize Orphanet AverageAgeOfOnset into a postnatal therapeutic window class."""
    if not onset_ages:
        return "unknown"
    s = {a.lower() for a in onset_ages}
    if s & {"adult", "elderly", "adolescent"} and not (s & {"antenatal", "neonatal"}):
        return "adolescent_or_adult"
    if "childhood" in s and not (s & {"antenatal", "neonatal"}):
        return "childhood_postnatal"
    if "infancy" in s and not (s & {"antenatal", "neonatal"}):
        return "infancy_postnatal"
    if s & {"antenatal", "neonatal"}:
        return "antenatal_or_neonatal"
    if "all ages" in s:
        return "all_ages"
    return "other"


def load_mavedb_dms_targets(path: Path) -> dict[str, int]:
    """Extract HGNC gene symbols that already have experimental DMS/MAVE assays in MaveDB."""
    if not path.exists():
        return {}
    try:
        exps = json.loads(path.read_text())
    except Exception:
        return {}
    counts: Counter[str] = Counter()
    sym_re = re.compile(r"\b([A-Z][A-Z0-9]{1,9})\b")
    for e in (exps if isinstance(exps, list) else []):
        # Check structured targetGenes if present, else title/shortDescription exact uppercase gene token
        found = set()
        for tg in (e.get("targetGenes") or []):
            if isinstance(tg, dict) and tg.get("name"):
                found.add(tg["name"].strip().upper())
            elif isinstance(tg, str):
                found.add(tg.strip().upper())
        if not found:
            title = (e.get("title") or "")
            for m in sym_re.findall(title):
                if len(m) >= 3 and m not in ("DNA", "RNA", "DMS", "AAV", "GFP", "HIV", "SARS", "COV", "THE", "FOR", "AND", "WITH", "HUMAN", "YEAST", "MUTANT", "PROTEIN"):
                    found.add(m)
        for g in found:
            counts[g] += 1
    return dict(counts)


def load_nih_reporter_grants(path: Path) -> dict[str, dict]:
    """Load NIH RePORTER preclinical biologic/gene-therapy/ASO grant sweep."""
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def load_reactome_pathway_neighbors(path: Path) -> dict[str, list[dict]]:
    """Load tight Reactome pathway (2..50 genes) drugged-neighbor bypass map from Open Targets 26.12."""
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return (json.load(fh).get("byGene") or {})


def resolve_stratum_orphadata(gene: str, diagnoses: list[str] | set[str], orpha: dict) -> dict:
    """Resolve Orphadata onset window, point/birth prevalence & exact case counts (exact ORPHA:ID first, gene fallback)."""
    by_orpha = orpha.get("byOrpha") or {}
    exact = [by_orpha[d] for d in (diagnoses or ()) if d in by_orpha]
    matched = exact if exact else (orpha.get("byGene") or {}).get(gene, [])
    ages = sorted({a for x in matched for a in (x.get("onsetAges") or ())})
    prevs = [
        (PREVALENCE_ORDER.get(x["prevalenceClass"], 0), x["prevalenceClass"], x.get("prevalenceGeographic", ""), len(x.get("genes") or ()))
        for x in matched if x.get("prevalenceClass")
    ]
    prev_cls, prev_geo, prev_gene_cnt = "", "", 0
    if prevs:
        # Prefer gene-specific disorders with a KNOWN prevalence (>0) over giant multi-gene umbrellas
        specific = [x for x in prevs if x[3] <= 2 and x[0] > 0]
        known_all = [x for x in prevs if x[0] > 0]
        pool = specific if specific else (known_all if known_all else prevs)
        pool.sort(reverse=True)
        _, prev_cls, prev_geo, prev_gene_cnt = pool[0]

    # Prefer gene-specific records (<=2 genes) for exact numeric prevalence to avoid multi-gene umbrella inflation
    spec_recs = [x for x in matched if len(x.get("genes") or ()) <= 2]
    num_pool = spec_recs if spec_recs else matched
    pt_vals = sorted(x["pointPrevalencePer100k"] for x in num_pool if x.get("pointPrevalencePer100k") is not None)
    birth_vals = sorted(x["birthPrevalencePer100k"] for x in num_pool if x.get("birthPrevalencePer100k") is not None)
    inc_vals = sorted(x["annualIncidencePer100k"] for x in num_pool if x.get("annualIncidencePer100k") is not None)
    case_vals = [x["reportedCases"] for x in num_pool if x.get("reportedCases") is not None]
    fam_vals = [x["reportedFamilies"] for x in num_pool if x.get("reportedFamilies") is not None]
    inheritances = sorted({inh for x in num_pool for inh in (x.get("inheritances") or ())})
    orpha_gene_counts = [len(x.get("genes") or ()) for x in num_pool if x.get("genes")]
    min_orpha_genes = min(orpha_gene_counts) if orpha_gene_counts else (prev_gene_cnt or 1)
    return dict(
        matchTier=("exact_orpha" if exact else ("gene_fallback" if matched else "none")),
        orphaCodes=sorted({x["orphaCode"] for x in matched if x.get("orphaCode")})[:5],
        onsetWindow=classify_onset_window(ages),
        onsetAges=ages,
        inheritances=inheritances,
        prevalenceClass=prev_cls,
        prevalenceGeographic=prev_geo,
        pointPrevalencePer100k=pt_vals[len(pt_vals) // 2] if pt_vals else None,
        birthPrevalencePer100k=birth_vals[len(birth_vals) // 2] if birth_vals else None,
        annualIncidencePer100k=inc_vals[len(inc_vals) // 2] if inc_vals else None,
        reportedCases=max(case_vals) if case_vals else None,
        reportedFamilies=max(fam_vals) if fam_vals else None,
        orphaGeneCount=int(min_orpha_genes),
        isMultiGeneUmbrella=bool(min_orpha_genes >= 3),
    )
