"""Mammalian Phenotype Ontology (MGI/MPO), IMPC systematic viability, and ZFIN zebrafish cross-species evidence."""
from __future__ import annotations

import csv
import gzip
import re
from collections import Counter, defaultdict
from pathlib import Path

# Verified MP ontology term IDs from MGI MPheno_OBO.ontology
MP_NEURODEGEN = frozenset({"MP:0002229"})
MP_MICROGLIA_GLIOSIS = frozenset({
    "MP:0000136", "MP:0003691", "MP:0010761", "MP:0010762", "MP:0011981", "MP:0008918", "MP:0002183",
})
MP_MYELIN = frozenset({"MP:0000920", "MP:0000921", "MP:0013438"})
MP_LYSOSOME = frozenset({"MP:0003172", "MP:0005058", "MP:0005059", "MP:0008842"})
MP_NERVOUS = frozenset({"MP:0003631"})
MP_SEIZURE = frozenset({"MP:0002064", "MP:0000947", "MP:0000948", "MP:0000951"})
MP_ATAXIA = frozenset({"MP:0001393"})
MP_EYE = frozenset({"MP:0005391"})
MP_CARDIO = frozenset({"MP:0005385"})
MP_HEMATOPOIETIC = frozenset({"MP:0005397"})
MP_IMMUNE = frozenset({"MP:0005387"})
MP_LIVER = frozenset({"MP:0005370"})
MP_RENAL = frozenset({"MP:0005367"})
MP_LETHAL = frozenset({"MP:0002080", "MP:0010770", "MP:0011100", "MP:0002083"})
MP_NORMAL = "MP:0002169"

ZFIN_NEURAL_KWS = ("brain", "neuron", "axon", "nervous", "spinal cord", "cerebell", "microglia", "myelin", "glia", "motor neuron", "retina")
ZFIN_EYE_KWS = ("eye", "retina", "photoreceptor", "optic", "lens")
ZFIN_CARDIO_KWS = ("heart", "cardiac", "ventricle", "atrium", "pericard")
ZFIN_HEM_KWS = ("blood", "hematopoietic", "macrophage", "neutrophil", "myeloid", "erythrocyte", "leukocyte")
ZFIN_LETHAL_KWS = ("lethal", "viability", "dead", "survival")


def parse_mp_obo(path: Path) -> tuple[dict[str, str], object]:
    """Parse MGI MPheno_OBO.ontology into term names and cached is_a ancestor expansion."""
    names: dict[str, str] = {}
    parents: dict[str, set[str]] = defaultdict(set)
    cur = None
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip()
            if line == "[Term]":
                cur = None
            elif line.startswith("id: MP:"):
                cur = line[4:].strip()
            elif cur and line.startswith("name: "):
                names[cur] = line[6:].strip()
            elif cur and line.startswith("is_a: MP:"):
                parents[cur].add(line[6:].split()[0])

    cache: dict[str, frozenset[str]] = {}

    def ancestors(mp_id: str) -> frozenset[str]:
        if mp_id in cache:
            return cache[mp_id]
        seen = {mp_id}
        stack = list(parents.get(mp_id, ()))
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x)
                stack.extend(parents.get(x, ()))
        res = frozenset(seen)
        cache[mp_id] = res
        return res

    return names, ancestors


def _classify_zygosity(comp: str) -> str:
    if "/" not in comp:
        return "single_or_tg"
    a, b = comp.split("/", 1)
    if "<+>" in a or "<+>" in b or a == "+" or b == "+":
        return "het"
    if a == b:
        return "hom"
    if b in ("Y", "0") or a in ("Y", "0"):
        return "hemi"
    return "compound"


def load_cross_species_evidence(mpo_dir: Path) -> dict[str, dict]:
    """Load MGI/MPO (with strict zero-leakage Null/KO separation vs transgenic overexpression audit),
    IMPC systematic viability, and ZFIN zebrafish perturbation evidence keyed by human HGNC symbol."""
    obo_path = mpo_dir / "MPheno_OBO.ontology"
    hmd_path = mpo_dir / "HMD_HumanPhenotype.rpt"
    allele_path = mpo_dir / "MGI_PhenotypicAllele.rpt"
    gp_path = mpo_dir / "MGI_GenePheno.rpt"
    pg_path = mpo_dir / "MGI_PhenoGenoMP.rpt"
    impc_path = mpo_dir / "impc_viability.csv.gz"
    zfin_ortho_path = mpo_dir / "human_orthos.txt"
    zfin_pheno_path = mpo_dir / "phenoGeneCleanData_fish.txt"

    if not (obo_path.exists() and hmd_path.exists() and allele_path.exists() and gp_path.exists()):
        return {}

    mp_names, mp_anc = parse_mp_obo(obo_path)

    # 1. Human <-> Mouse ortholog map (HMD_HumanPhenotype.rpt)
    # Cols: 0=Human Symbol, 1=Human Entrez, 2=Mouse Symbol, 3=Mouse MGI ID, 4=MP top-level summary
    mgi_to_human: dict[str, set[str]] = defaultdict(set)
    human_to_mgi: dict[str, set[str]] = defaultdict(set)
    mouse_sym_to_human: dict[str, set[str]] = defaultdict(set)
    with hmd_path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            hsym, msym, mgi_id = parts[0].strip(), parts[2].strip(), parts[3].strip()
            if hsym and mgi_id.startswith("MGI:"):
                mgi_to_human[mgi_id].add(hsym)
                human_to_mgi[hsym].add(mgi_id)
            if hsym and msym:
                mouse_sym_to_human[msym].add(hsym)

    # 2. Classify every MGI allele strictly into:
    #    - unbiased_ko (Null/knockout or Gene trapped — zero human-mechanism label leakage!)
    #    - transgenic_overexp (Transgenic / Inserted expressed sequence — upper dosage ceiling toxicity audit!)
    #    - curated_dn / curated_gof (external model audit ONLY, NEVER fed into OOF ML features!)
    allele_class: dict[str, str] = {}
    allele_sym_to_mgi: dict[str, str] = {}
    allele_sym_to_gene_mgi: dict[str, str] = {}
    gene_curated_dn: Counter[str] = Counter()
    gene_curated_gof: Counter[str] = Counter()
    gene_tg_wt_alleles: dict[str, set[str]] = defaultdict(set)   # WT overexpression transgenes (no * mutant suffix!)
    gene_tg_mut_alleles: dict[str, set[str]] = defaultdict(set)  # Mutant-protein transgenes (e.g. SOD1*G93A, SNCA*A53T)

    # Extract expressed gene symbol from Tg(...) inside parentheses (after promoter '-' or directly after '(')
    # Exclude common ubiquitous promoters so we map to the expressed cargo gene, not ACTB/Prnp/Thy1/CAG/Camk2a!
    PROMOTERS = frozenset({
        "ACTB", "CAG", "CMV", "PRNP", "THY1", "CAMK2A", "GFAP", "SYN1", "NES", "ROSA26", "TETO", "TRE",
        "PDGFB", "MBP", "PLP", "KRT14", "MMTV", "ALB", "MYH6", "MCK", "HSA", "CD2", "LCK", "VAV1", "CX3CR1",
        "TIE2", "TEK", "COLL1A1", "COL1A1", "INS1", "INS2", "PDX1", "RIP", "WAP", "APOE", "H2K", "PGK1",
        "EF1A", "UBC", "SV40", "TUBA1A", "NSE", "ENO2", "MAP2", "SOX2", "PAX6", "FOXJ1", "K14", "K5",
    })
    tg_paren_re = re.compile(r"Tg\(([^)]+)\)")
    tg_tok_re = re.compile(r"([A-Za-z][A-Za-z0-9]{2,11})(\*[A-Za-z0-9_-]+)?")

    with allele_path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 8:
                continue
            aid, asym, atype, aattr, gmgi, gsym = parts[0], parts[1], parts[3], parts[4], parts[6], parts[7]
            attrs = {x.strip() for x in aattr.split("|") if x.strip()}
            allele_sym_to_mgi[asym] = aid
            if gmgi.startswith("MGI:"):
                allele_sym_to_gene_mgi[asym] = gmgi

            # External audit counters (NOT used for ML)
            if "Dominant negative" in attrs:
                for hs in mgi_to_human.get(gmgi, ()):
                    gene_curated_dn[hs] += 1
            if "Constitutively active" in attrs:
                for hs in mgi_to_human.get(gmgi, ()):
                    gene_curated_gof[hs] += 1

            # Transgenic / overexpression detection: parse expressed gene from Tg(...) regardless of insertion site!
            if atype == "Transgenic" and not (attrs & {"Reporter", "Recombinase", "Transactivator"}):
                allele_class[aid] = "transgenic"
                m_par = tg_paren_re.search(asym)
                if m_par:
                    inner = m_par.group(1)
                    # Split promoter-cargo on '-' if present; take cargo side(s)
                    segments = inner.split("-")
                    cargo_segs = segments[1:] if len(segments) > 1 else segments
                    for seg in cargo_segs:
                        for tm in tg_tok_re.finditer(seg):
                            tok, mut_suf = tm.group(1), tm.group(2)
                            if tok.upper() in PROMOTERS or tok.lower() in ("cre", "ert2", "gfp", "egfp", "lacz", "luc", "tta", "rtta", "flp", "dtr"):
                                continue
                            matched_humans = set()
                            if tok in human_to_mgi:
                                matched_humans.add(tok)
                            elif tok.upper() in human_to_mgi and tok[0].isupper():
                                matched_humans.add(tok.upper())
                            elif tok in mouse_sym_to_human:
                                matched_humans.update(mouse_sym_to_human[tok])
                            for hs in matched_humans:
                                if mut_suf or any(k in seg.lower() for k in ("swe", "lon", "ind", "v717", "p301", "a53t", "g93a", "de9", "mut")):
                                    gene_tg_mut_alleles[hs].add(asym)
                                else:
                                    gene_tg_wt_alleles[hs].add(asym)
            elif "Null/knockout" in attrs or atype == "Gene trapped":
                # Strict unbiased knockout: exclude alleles also annotated as Dominant negative or Constitutively active
                if not (attrs & {"Dominant negative", "Constitutively active"}):
                    allele_class[aid] = "null_ko"

    # Reverse map Tg allele symbol -> human genes (WT vs mutant separately!)
    tg_wt_asym_to_human: dict[str, set[str]] = defaultdict(set)
    for hs, asyms in gene_tg_wt_alleles.items():
        for a in asyms:
            tg_wt_asym_to_human[a].add(hs)
    tg_mut_asym_to_human: dict[str, set[str]] = defaultdict(set)
    for hs, asyms in gene_tg_mut_alleles.items():
        for a in asyms:
            tg_mut_asym_to_human[a].add(hs)

    # 3. Parse MGI_GenePheno.rpt (single-gene phenotypes by zygosity & allele class)
    # Cols: 0=Allelic Composition, 1=Allele Symbol(s), 2=Allele ID(s), 3=Background, 4=MP ID, 5=PMID, 6=Marker MGI ID
    ko_hom_mps: dict[str, set[str]] = defaultdict(set)
    ko_het_mps: dict[str, set[str]] = defaultdict(set)
    ko_all_mps: dict[str, set[str]] = defaultdict(set)
    ko_hom_normal: set[str] = set()
    all_allele_mps: dict[str, set[str]] = defaultdict(set)

    with gp_path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 7:
                continue
            comp, aids_s, mp_id, gmgi = parts[0], parts[2], parts[4], parts[6]
            hsyms = mgi_to_human.get(gmgi)
            if not hsyms or not mp_id.startswith("MP:"):
                continue
            for hs in hsyms:
                if mp_id != MP_NORMAL:
                    all_allele_mps[hs].add(mp_id)
            aids = [x.strip() for x in aids_s.split("|") if x.strip()]
            # Require ALL alleles in the genotype to be unbiased null_ko
            if not aids or not all(allele_class.get(a) == "null_ko" for a in aids):
                continue
            zyg = _classify_zygosity(comp)
            for hs in hsyms:
                if mp_id == MP_NORMAL:
                    if zyg in ("hom", "hemi"):
                        ko_hom_normal.add(hs)
                    continue
                ko_all_mps[hs].add(mp_id)
                if zyg in ("hom", "hemi", "compound"):
                    ko_hom_mps[hs].add(mp_id)
                elif zyg == "het":
                    ko_het_mps[hs].add(mp_id)

    # 4. Parse MGI_PhenoGenoMP.rpt for WT Overexpression Toxicity vs Mutant Transgene Toxicity (single-allele Tg only!)
    # Cols: 0=Allelic Composition, 1=Allele Symbol(s), 2=Background, 3=MP ID, 4=PMID, 5=Marker MGI ID(s)
    tg_wt_mps: dict[str, set[str]] = defaultdict(set)
    tg_mut_mps: dict[str, set[str]] = defaultdict(set)
    if pg_path.exists():
        with pg_path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 5:
                    continue
                asyms_s, mp_id = parts[1], parts[3]
                if not mp_id.startswith("MP:") or mp_id == MP_NORMAL:
                    continue
                # Single transgene locus only (exclude multi-gene crosses that confound causality!)
                if "|" in asyms_s or "Tg(" not in asyms_s:
                    continue
                for hs in tg_wt_asym_to_human.get(asyms_s, ()):
                    tg_wt_mps[hs].add(mp_id)
                for hs in tg_mut_asym_to_human.get(asyms_s, ()):
                    tg_mut_mps[hs].add(mp_id)

    # 5. Parse IMPC systematic viability (impc_viability.csv.gz)
    # Priority: lethal > subviable > viable (if multiple alleles exist, record all calls + worst-case)
    impc_calls: dict[str, set[str]] = defaultdict(set)
    if impc_path.exists():
        with gzip.open(impc_path, "rt", encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh):
                gmgi = (row.get("Gene Accession Id") or "").strip()
                call = (row.get("Viability Phenotype HOMs/HEMIs") or "").strip().lower()
                if not gmgi or call not in ("lethal", "subviable", "viable"):
                    continue
                for hs in mgi_to_human.get(gmgi, ()):
                    impc_calls[hs].add(call)

    # 6. Parse ZFIN zebrafish orthologs & mutant phenotypes
    zfin_gene_to_human: dict[str, set[str]] = defaultdict(set)
    human_has_zfin_ortho: set[str] = set()
    if zfin_ortho_path.exists():
        with zfin_ortho_path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 4:
                    continue
                zdb_id, hsym = parts[0].strip(), parts[3].strip()
                if zdb_id.startswith("ZDB-GENE-") and hsym:
                    zfin_gene_to_human[zdb_id].add(hsym)
                    human_has_zfin_ortho.add(hsym)

    zfin_phenos: dict[str, set[str]] = defaultdict(set)
    zfin_flags: dict[str, set[str]] = defaultdict(set)
    if zfin_pheno_path.exists():
        with zfin_pheno_path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 12:
                    continue
                zdb_id = parts[2].strip()
                hsyms = zfin_gene_to_human.get(zdb_id)
                if not hsyms:
                    continue
                tag = parts[11].strip().lower()
                if tag != "abnormal":
                    continue
                ent = (parts[8] + " " + parts[10]).strip().lower()
                if not ent:
                    continue
                for hs in hsyms:
                    zfin_phenos[hs].add(ent)
                    if any(k in ent for k in ZFIN_NEURAL_KWS):
                        zfin_flags[hs].add("neural")
                    if any(k in ent for k in ZFIN_EYE_KWS):
                        zfin_flags[hs].add("eye")
                    if any(k in ent for k in ZFIN_CARDIO_KWS):
                        zfin_flags[hs].add("cardio")
                    if any(k in ent for k in ZFIN_HEM_KWS):
                        zfin_flags[hs].add("hematopoietic")
                    if any(k in ent for k in ZFIN_LETHAL_KWS):
                        zfin_flags[hs].add("lethal")

    # 7. Assemble per-human-gene cross-species record with MP is_a ancestor propagation!
    all_humans = set(human_to_mgi) | human_has_zfin_ortho
    out: dict[str, dict] = {}
    for hs in all_humans:
        hom_raw = ko_hom_mps.get(hs, set())
        het_raw = ko_het_mps.get(hs, set())
        ko_raw = ko_all_mps.get(hs, set())
        tg_wt_raw = tg_wt_mps.get(hs, set())
        tg_mut_raw = tg_mut_mps.get(hs, set())

        # Expand MP is_a ancestors for unbiased Null KO
        ko_anc: set[str] = set()
        for mp in ko_raw:
            ko_anc.update(mp_anc(mp))
        hom_anc: set[str] = set()
        for mp in hom_raw:
            hom_anc.update(mp_anc(mp))
        het_anc: set[str] = set()
        for mp in het_raw:
            het_anc.update(mp_anc(mp))
        tg_wt_anc: set[str] = set()
        for mp in tg_wt_raw:
            tg_wt_anc.update(mp_anc(mp))
        tg_mut_anc: set[str] = set()
        for mp in tg_mut_raw:
            tg_mut_anc.update(mp_anc(mp))

        # IMPC viability call
        ic = impc_calls.get(hs, set())
        if "lethal" in ic:
            impc_v = "lethal"
        elif "subviable" in ic:
            impc_v = "subviable"
        elif "viable" in ic:
            impc_v = "viable"
        else:
            impc_v = "none"

        hom_lethal = bool(impc_v == "lethal" or (hom_anc & MP_LETHAL))
        het_lethal = bool(het_anc & MP_LETHAL)
        has_ko_data = bool(ko_raw or (hs in ko_hom_normal) or impc_v != "none")
        ko_normal_hom_only = bool((hs in ko_hom_normal or impc_v == "viable") and len(hom_raw) == 0 and len(het_raw) == 0)

        # WT overexpression toxicity from single-gene mouse WT transgenes (direct upper-dosage-ceiling proof!)
        tg_wt_tox_severe = bool(tg_wt_anc & (MP_LETHAL | MP_NEURODEGEN | MP_SEIZURE | MP_CARDIO))
        tg_wt_tox_neuro = bool(tg_wt_anc & (MP_NEURODEGEN | MP_SEIZURE | MP_NERVOUS))
        tg_mut_tox_severe = bool(tg_mut_anc & (MP_LETHAL | MP_NEURODEGEN | MP_SEIZURE | MP_CARDIO))

        # Concise readable top MP phenotypes for UI / human inspection (prioritize neuro/microglia/lethal/lysosome)
        priority_mps = [
            mp for mp in sorted(ko_raw)
            if mp_anc(mp) & (MP_NEURODEGEN | MP_MICROGLIA_GLIOSIS | MP_MYELIN | MP_LYSOSOME | MP_SEIZURE | MP_ATAXIA | MP_LETHAL)
        ]
        sample_mp_labels = [mp_names.get(mp, mp) for mp in (priority_mps[:6] or sorted(ko_raw)[:6])]
        tg_wt_labels = [mp_names.get(mp, mp) for mp in sorted(tg_wt_raw)[:5]]

        zf = zfin_flags.get(hs, set())
        out[hs] = dict(
            hasMouseOrtholog=bool(hs in human_to_mgi),
            hasMouseKoData=has_ko_data,
            impcViability=impc_v,
            koHomLethal=hom_lethal,
            koHomSubviable=(impc_v == "subviable"),
            koHetLethal=het_lethal,
            koHomPhenoCount=len(hom_raw),
            koHetPhenoCount=len(het_raw),
            koAllPhenoCount=len(ko_raw),
            koNormalHomOnly=ko_normal_hom_only,
            # Propagated MP organ/cell-type flags (Null/KO only — zero-leakage!)
            mpNeurodegen=bool(ko_anc & MP_NEURODEGEN),
            mpMicrogliaGliosis=bool(ko_anc & MP_MICROGLIA_GLIOSIS),
            mpMyelin=bool(ko_anc & MP_MYELIN),
            mpLysosome=bool(ko_anc & MP_LYSOSOME),
            mpNervous=bool(ko_anc & MP_NERVOUS),
            mpSeizure=bool(ko_anc & MP_SEIZURE),
            mpAtaxia=bool(ko_anc & MP_ATAXIA),
            mpEye=bool(ko_anc & MP_EYE),
            mpCardio=bool(ko_anc & MP_CARDIO),
            mpHematopoietic=bool(ko_anc & MP_HEMATOPOIETIC),
            mpImmune=bool(ko_anc & MP_IMMUNE),
            mpLiver=bool(ko_anc & MP_LIVER),
            mpRenal=bool(ko_anc & MP_RENAL),
            # Human-readable KO phenotypes
            sampleKoPhenotypes=sample_mp_labels,
            # WT Overexpression vs Mutant Transgene toxicity audit (NOT fed into M2 CV)
            tgWtOverexpPhenoCount=len(tg_wt_raw),
            tgWtOverexpToxicity=tg_wt_tox_severe,
            tgWtOverexpNeuroToxicity=tg_wt_tox_neuro,
            tgMutantPhenoCount=len(tg_mut_raw),
            tgMutantToxicity=tg_mut_tox_severe,
            sampleTgWtPhenotypes=tg_wt_labels,
            # External curated MGI allele audit (NOT fed into M2 CV)
            mgiCuratedDnAlleles=int(gene_curated_dn.get(hs, 0)),
            mgiCuratedGofAlleles=int(gene_curated_gof.get(hs, 0)),
            # ZFIN zebrafish orthogonal perturbation
            zfinHasOrtholog=(hs in human_has_zfin_ortho),
            zfinPhenoCount=len(zfin_phenos.get(hs, set())),
            zfinNeural=("neural" in zf),
            zfinEye=("eye" in zf),
            zfinCardio=("cardio" in zf),
            zfinHematopoietic=("hematopoietic" in zf),
            zfinLethal=("lethal" in zf),
        )
    return out
