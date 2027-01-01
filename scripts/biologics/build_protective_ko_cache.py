"""Build deterministic, SHA-256-lockable Open Targets 26.12 whole-genome protective-KO cache.

Extracts ALL ~20,000 human protein-coding genes (not restricted to Mendelian rare-disease genes)
from Open Targets Platform 26.12 aggregated `evidence_gene_burden.parquet` + `evidence_gwas_credible_sets.parquet`
+ `target.parquet` + `disease.parquet`, with zero raw SNP-level GWAS summary statistics ingested.

Scrubs four verified upstream Open Targets 26.12 data-quality bugs before gene selection:
  1. `Age <disease> diagnosed` sign-inversion bug (continuous age-of-onset beta < 0 stamped 'protect'
     when it actually indicates EARLIER/WORSE disease onset: e.g., FLG, NPR1, PKD1, FRK, CLSTN1, NUDC, ARR3).
  2. `#NMR ... Small HDL` UKB metabolomics rows mis-mapped onto `MONDO_0004251` (`small intestine neoplasm`).
  3. UKB bioelectrical `Impedance of arm/leg/whole body` rows mis-mapped onto `HP_0000924` (`Abnormality of
     the skeletal system`), falsely stamping obesity genes like `MC4R` as skeletal-protective.
  4. `synonymous` negative-control Genebass masks + non-disease behavioral/cognitive/pigmentation traits
     (`Fluid intelligence score`, `Touchscreen duration`, `Vitamin B12` -> `energy intake`, `Skin colour`).

Also computes an automated genome-wide +-500 kb same-chromosome stronger-neighbor LD-hitchhiker index
(catching e.g. PLEKHH2 -> ABCG5/ABCG8, DOCK6 -> ANGPTL8, DOCK7/ATG4C -> ANGPTL3, DUSP23 -> CRP,
CST9L -> CST3, WDR1/ZNF518B -> SLC2A9, PLG/SLC22A3 -> LPA) and attaches full adverse-clinical ExWAS,
safety-lab ExWAS (liver, lipids, cytopenias, RBC turnover, renal, telomere, height/lean-mass), and
fine-mapped GWAS L2G >= 0.50 cross-links for every extracted candidate gene.
"""
from __future__ import annotations

import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

from scripts.biologics.commercial_pilot import COMMON_DISEASE_CATALOG
from scripts.biologics.inputs import BIOLOGICS_RAW

# Scrubbing regular expressions verified directly against OT 26.12 evidence_gene_burden.parquet
AGE_BUG_RE = re.compile(
    r"(\bage\b.*(diagnos|started|when|first|onset|stop|at )|interpolated age|year of |\byears?\b.*diagnos)",
    re.I,
)
NMR_BUG_RE = re.compile(
    r"(#nmr\b|total lipids in |triglycerides to total lipids|cholesterol to total lipids|"
    r"free cholesterol to total|phospholipids to total)",
    re.I,
)
IMPEDANCE_BUG_RE = re.compile(r"\bimpedance of (arm|leg|whole body|trunk)", re.I)
NON_DISEASE_CLINICAL_RE = re.compile(
    r"(#number of|#duration|#score|#frequency|how many|average |time spent|months|weeks|days|"
    r"fluid intelligence|touchscreen duration|vitamin b12|skin colour|hair colour|eye colour|"
    r"alcohol intake|smoking|cigarettes|coffee|tea|sleep|walk|exercise|education|income|"
    r"qualification|handedness|baldness|menarche|menopause|births|children|glasses|contact lenses|"
    r"teeth|denture|snoring|chronotype|neuroticism|mood|happiness|loneliness|worry|nervous|risk taking)",
    re.I,
)
NON_DISEASE_NAME_RE = re.compile(
    r"(smoking|alcohol drinking|baldness|hair|skin pigmentation|tanning|menarche|menopause|"
    r"birth weight|education|income|coffee|tea|sleep|diet|physical activity|handedness|"
    r"injury|poisoning|surgery|operation|medical procedure|medication|drug use|vitamin|"
    r"supplement|contraceptive|glasses|lens|intelligence|behavior|energy intake|response to )",
    re.I,
)
MEAS_NAME_RE = re.compile(
    r"\b(measurement|amount|count|percentage|volume|ratio|concentration|index|circumference|"
    r"mass|height|weight|density|pressure|rate|level|capacity|velocity|length|strength)\b|\b(age at |response to )",
    re.I,
)
CANCER_NAME_RE = re.compile(
    r"(neoplasm|carcinoma|cancer|leukemia|leukaemia|lymphoma|melanoma|myeloma|sarcoma|glioma|tumor|tumour)",
    re.I,
)

MEAS_TA = "EFO_0001444"
CANCER_TA = "MONDO_0045024"

# Curated clinically validated disease-surrogate biomarkers with exact verified OT 26.12 polarity.
# Format: ot_disease_id -> (domain, beneficial_ot_dir, trait_label, linked_common_disease, cis_assay_genes)
SURROGATE_BIOMARKERS: dict[str, tuple[str, str, str, str, tuple[str, ...]]] = {
    "EFO_0004611": ("cardiometabolic_lipids", "protect", "LDL-C (lower)", "Coronary artery disease / ASCVD", ()),
    "EFO_0004615": ("cardiometabolic_lipids", "protect", "ApoB (lower)", "Coronary artery disease / ASCVD", ()),
    "EFO_0005689": ("cardiometabolic_lipids", "protect", "Non-HDL-C (lower)", "Coronary artery disease / ASCVD", ()),
    "EFO_0004530": ("cardiometabolic_lipids", "protect", "Triglycerides (lower)", "Hypertriglyceridemia / ASCVD", ()),
    "EFO_0006925": ("cardiometabolic_lipids", "protect", "Lipoprotein(a) (lower)", "ASCVD & Aortic valve stenosis", ()),
    "EFO_0004541": ("metabolic_diabetes_obesity", "protect", "HbA1c (lower)", "Type 2 diabetes mellitus", ()),
    "EFO_0004468": ("metabolic_diabetes_obesity", "protect", "Glucose (lower)", "Type 2 diabetes mellitus", ()),
    "EFO_0007788": ("metabolic_diabetes_obesity", "protect", "WHR-adj-BMI (lower)", "Visceral adiposity / T2D / MASLD", ()),
    "EFO_0004343": ("metabolic_diabetes_obesity", "protect", "Waist-hip ratio (lower)", "Visceral adiposity / T2D", ()),
    "EFO_0004340": ("metabolic_diabetes_obesity", "protect", "BMI (lower)", "Obesity / cardiometabolic disease", ()),
    "EFO_0007800": ("metabolic_diabetes_obesity", "protect", "Body fat % (lower)", "Obesity / cardiometabolic disease", ()),
    "OBA_VT0010482": ("metabolic_diabetes_obesity", "protect", "Body fat mass (lower)", "Obesity / cardiometabolic disease", ()),
    "OBA_2050062": ("hepatic_masld", "protect", "Serum ALT (lower)", "MASLD / MASH / cirrhosis", ("GPT", "GPT2")),
    "EFO_0004736": ("hepatic_masld", "protect", "Serum AST (lower)", "MASLD / MASH / cirrhosis", ("GOT1", "GOT2")),
    "EFO_0006335": ("cardiovascular_bp", "protect", "Systolic BP (lower)", "Hypertension / stroke / CVD", ()),
    "EFO_0006336": ("cardiovascular_bp", "protect", "Diastolic BP (lower)", "Hypertension / stroke / CVD", ()),
    "EFO_0004531": ("gout_urate", "protect", "Serum Urate (lower)", "Gout / hyperuricemia", ()),
    "EFO_0004842": ("immune_allergy_asthma", "protect", "Eosinophil count (lower)", "Asthma / COPD / allergic disease", ()),
    "EFO_0004695": ("ocular_glaucoma", "protect", "Intraocular pressure (lower)", "Primary open-angle glaucoma", ()),
    "EFO_0004458": ("immune_inflammation", "protect", "C-reactive protein (lower)", "Systemic inflammation / ASCVD", ("CRP",)),
    "OBA_2050096": ("renal_ckd", "protect", "Serum Creatinine (lower)", "Chronic kidney disease (CKD)", ("CKM", "GATM", "GAMT")),
    "EFO_0004617": ("renal_ckd", "protect", "Cystatin C (lower)", "Chronic kidney disease (CKD)", ("CST3",)),
    "EFO_0007778": ("renal_ckd", "protect", "Urinary Albumin/Creatinine (lower)", "Diabetic kidney disease / CKD", ("CUBN", "LRP2")),
    "EFO_0009270": ("musculoskeletal_bone", "risk", "Heel BMD (higher)", "Osteoporosis / skeletal fragility", ()),
    "EFO_0007701": ("musculoskeletal_bone", "risk", "Spine BMD (higher)", "Osteoporosis / skeletal fragility", ()),
    "EFO_0004314": ("respiratory_copd", "risk", "FEV1 lung function (higher)", "COPD / chronic lung disease", ()),
}

# Safety-lab ExWAS biomarkers with exact adverse direction in OT 26.12
# Format: ot_disease_id -> (safety_category, adverse_ot_dir, label)
SAFETY_BIOMARKERS: dict[str, tuple[str, str, str]] = {
    "OBA_2050062": ("liver_injury", "risk", "ALT elevated"),
    "EFO_0004736": ("liver_injury", "risk", "AST elevated"),
    "EFO_0004533": ("liver_cholestatic", "risk", "Alkaline phosphatase (ALP) elevated"),
    "EFO_0004570": ("liver_bilirubin", "risk", "Bilirubin elevated"),
    "EFO_0004532": ("liver_cholestatic", "risk", "GGT elevated"),
    "EFO_0004611": ("atherogenic_lipid", "risk", "LDL-C elevated"),
    "EFO_0004615": ("atherogenic_lipid", "risk", "ApoB elevated"),
    "EFO_0004530": ("atherogenic_lipid", "risk", "Triglycerides elevated"),
    "EFO_0004612": ("atherogenic_lipid", "protect", "HDL-C lowered"),
    "EFO_0004833": ("hematologic_cytopenia", "protect", "Neutrophil count lowered (neutropenia)"),
    "OBA_VT0000217": ("hematologic_cytopenia", "protect", "Leukocyte count lowered (leukopenia)"),
    "EFO_0004309": ("hematologic_cytopenia", "protect", "Platelet count lowered (thrombocytopenia)"),
    "EFO_0004509": ("hematologic_anemia", "protect", "Hemoglobin lowered (anemia)"),
    "EFO_0004305": ("hematologic_anemia", "protect", "Erythrocyte count lowered"),
    "EFO_0007986": ("rbc_turnover", "risk", "Reticulocyte count elevated (hemolysis/turnover)"),
    "OBA_0002272": ("rbc_turnover", "risk", "Reticulocyte amount elevated (hemolysis/turnover)"),
    "EFO_0004527": ("rbc_turnover", "protect", "MCH altered"),
    "EFO_0004528": ("rbc_turnover", "risk", "MCHC elevated (spherocytosis)"),
    "EFO_0004541": ("metabolic_dysglycemia", "risk", "HbA1c elevated"),
    "EFO_0004468": ("metabolic_dysglycemia", "risk", "Glucose elevated"),
    "OBA_2050096": ("renal_impairment", "risk", "Serum creatinine elevated"),
    "EFO_0004617": ("renal_impairment", "risk", "Cystatin C elevated"),
    "EFO_0006335": ("cardiovascular_hypertension", "risk", "Systolic BP elevated"),
    "EFO_0006336": ("cardiovascular_hypertension", "risk", "Diastolic BP elevated"),
    "EFO_0009270": ("skeletal_fragility", "protect", "Heel BMD lowered"),
    "OBA_0003784": ("telomere_attrition", "protect", "Telomere length shortened"),
    "OBA_VT0001253": ("growth_short_stature", "protect", "Body height lowered (short stature / growth)"),
    "EFO_0004995": ("lean_mass_loss", "protect", "Lean body mass lowered (sarcopenia/growth)"),
}

PTV_MASK_RE = re.compile(r"(^ptv|plof|add-wgr-firth_m1\.)", re.I)


def _is_ptv_mask(method: str | None) -> bool:
    s = str(method or "").strip()
    if not s:
        return False
    # Exclude pure missense or combined pLoF|missense masks from strict PTV-only tag
    if "missense" in s.lower() or "raredmg" in s.lower() or "flex" in s.lower():
        return False
    return bool(PTV_MASK_RE.search(s))


def _norm_id(ot_id: str) -> str:
    return ot_id.replace("_", ":", 1) if "_" in ot_id else ot_id


def _infer_clinical_domain(disease_name: str, therapeutic_areas: set[str]) -> str:
    dl = disease_name.lower()
    if any(k in dl for k in ("lipid", "cholester", "triglycer", "lipoprotein", "atheroscl", "coronary", "myocardial", "cardio", "thrombo", "embol", "vein", "vascular", "tachycard", "atrial", "heart")):
        return "cardiometabolic_lipids"
    if any(k in dl for k in ("hypertens", "blood pressure")):
        return "cardiovascular_bp"
    if any(k in dl for k in ("diabet", "obesity", "metabolic")):
        return "metabolic_diabetes_obesity"
    if any(k in dl for k in ("gout", "urate", "uric")):
        return "gout_urate"
    if any(k in dl for k in ("cholelith", "cholecyst", "liver", "cirrho", "hepat", "pancrea", "fatty liver", "steato")):
        return "hepatic_masld"
    if any(k in dl for k in ("asthma", "rhinitis", "allerg", "eosinoph", "bronch", "copd", "lung", "respiratory")):
        return "immune_allergy_asthma"
    if any(k in dl for k in ("autoimmun", "thyroid", "hypothyroid", "myxedema", "psoria", "celiac", "crohn", "colitis", "lupus", "arthritis", "spondyl", "lymphatic", "tonsil", "malabsorp")):
        return "immune_inflammation"
    if any(k in dl for k in ("osteoarthr", "osteopor", "bone", "shoulder", "patella", "meniscus", "hernia", "skeletal", "joint")):
        return "musculoskeletal_bone"
    if any(k in dl for k in ("glaucoma", "cataract", "macular", "retin", "eye", "myopia", "refract")):
        return "ocular_glaucoma"
    if any(k in dl for k in ("kidney", "renal", "glomerul", "nephro")):
        return "renal_ckd"
    if any(k in dl for k in ("alzheimer", "dementia", "parkinson", "epilep", "bipolar", "schizo", "neuro", "stroke")):
        return "neuro_psych"
    return "other_clinical"


def build_cache(
    gb_path: Path,
    gwas_path: Path,
    target_path: Path,
    disease_path: Path,
    out_path: Path,
) -> dict:
    print("Loading target.parquet & disease.parquet ...")
    tgt_rows = pq.read_table(
        target_path,
        columns=["id", "approvedSymbol", "approvedName", "biotype", "genomicLocation", "targetClass"],
    ).to_pylist()
    tgt_by_id = {}
    for r in tgt_rows:
        loc = r.get("genomicLocation") or {}
        tclasses = []
        for tc in (r.get("targetClass") or []):
            if isinstance(tc, dict) and tc.get("label"):
                tclasses.append(str(tc["label"]))
        tgt_by_id[r["id"]] = dict(
            ensemblId=r["id"],
            gene=r["approvedSymbol"],
            approvedName=r.get("approvedName") or "",
            biotype=r.get("biotype") or "",
            chromosome=str(loc.get("chromosome") or ""),
            start=int(loc.get("start") or 0),
            end=int(loc.get("end") or 0),
            targetClass=tclasses[:3],
        )

    dis_rows = pq.read_table(disease_path, columns=["id", "name", "therapeuticAreas"]).to_pylist()
    dis_by_id = {
        r["id"]: dict(
            name=r.get("name") or r["id"],
            tas=set(r.get("therapeuticAreas") or ()),
        )
        for r in dis_rows
    }

    print("Scanning evidence_gene_burden.parquet ...")
    gb_rows = pq.read_table(gb_path).to_pylist()
    total_gb_rows = len(gb_rows)
    project_counts = Counter()

    scrubbed_counts = Counter()
    scrubbed_examples: dict[str, set[str]] = defaultdict(set)

    # Track per-gene hits across ALL ~20,000 protein-coding genes
    clin_protect_by_gene: dict[str, list[dict]] = defaultdict(list)
    surr_protect_by_gene: dict[str, list[dict]] = defaultdict(list)
    adverse_clin_by_gene: dict[str, list[dict]] = defaultdict(list)
    safety_bio_by_gene: dict[str, list[dict]] = defaultdict(list)
    all_protective_loci: list[tuple[str, str, int, int, str, float, int]] = []

    for r in gb_rows:
        project_counts[str(r.get("projectId") or "unspecified")] += 1
        tinfo = tgt_by_id.get(r["targetId"])
        if not tinfo or tinfo["biotype"] != "protein_coding" or not tinfo["gene"]:
            continue
        g = tinfo["gene"]
        method = str(r.get("statisticalMethod") or "")
        if method.lower() == "synonymous":
            scrubbed_counts["synonymousNegativeControlMask"] += 1
            if len(scrubbed_examples["synonymousNegativeControlMask"]) < 25:
                scrubbed_examples["synonymousNegativeControlMask"].add(g)
            continue

        did = r["diseaseId"]
        di = dis_by_id.get(did) or dict(name=did, tas=set())
        dn = di["name"]
        tas = di["tas"]
        dfs = str(r.get("diseaseFromSource") or "")
        direction = r.get("directionOnTrait")
        score = float(r.get("score") or 0.0)
        p_exp = int(r["pValueExponent"]) if r.get("pValueExponent") is not None else 0
        p_man = float(r["pValueMantissa"]) if r.get("pValueMantissa") is not None else None
        beta = round(float(r["beta"]), 4) if r.get("beta") is not None else None
        odds_r = round(float(r["oddsRatio"]), 4) if r.get("oddsRatio") is not None else None
        proj = str(r.get("projectId") or "unspecified")
        is_ptv = _is_ptv_mask(method)

        # 1. Check curated surrogate biomarkers (exact verified polarity)
        if did in SURROGATE_BIOMARKERS and score >= 0.25:
            dom, want_dir, label, linked_dis, _ = SURROGATE_BIOMARKERS[did]
            if direction == want_dir:
                surr_protect_by_gene[g].append(dict(
                    diseaseId=_norm_id(did),
                    trait=label,
                    domain=dom,
                    linkedCommonDisease=linked_dis,
                    otDirection=direction,
                    score=round(score, 4),
                    beta=beta,
                    pValueExponent=p_exp,
                    pValueMantissa=round(p_man, 3) if p_man is not None else None,
                    project=proj,
                    mask=method,
                    ptvMask=is_ptv,
                ))

        # 2. Check safety-lab ExWAS biomarkers (exact adverse polarity)
        if did in SAFETY_BIOMARKERS and score >= 0.30:
            scat, adv_dir, slabel = SAFETY_BIOMARKERS[did]
            if direction == adv_dir:
                safety_bio_by_gene[g].append(dict(
                    diseaseId=_norm_id(did),
                    category=scat,
                    label=slabel,
                    score=round(score, 4),
                    beta=beta,
                    pValueExponent=p_exp,
                    project=proj,
                    mask=method,
                    ptvMask=is_ptv,
                ))

        # 3. Check clinical disease rows (non-measurement, non-cancer)
        is_meas = (MEAS_TA in tas) or bool(MEAS_NAME_RE.search(dn))
        if is_meas:
            continue

        # Scrub upstream OT 26.12 bugs on clinical disease rows
        if AGE_BUG_RE.search(dfs) or AGE_BUG_RE.search(dn):
            if direction == "protect":
                scrubbed_counts["ageAtDiagnosisSignInversion"] += 1
                scrubbed_examples["ageAtDiagnosisSignInversion"].add(g)
            continue
        if NMR_BUG_RE.search(dfs):
            if direction == "protect":
                scrubbed_counts["nmrLipidMappedToNeoplasm"] += 1
                scrubbed_examples["nmrLipidMappedToNeoplasm"].add(g)
            continue
        if IMPEDANCE_BUG_RE.search(dfs):
            if direction == "protect":
                scrubbed_counts["bioelectricalImpedanceMappedToSkeletal"] += 1
                scrubbed_examples["bioelectricalImpedanceMappedToSkeletal"].add(g)
            continue
        if NON_DISEASE_CLINICAL_RE.search(dfs) or NON_DISEASE_NAME_RE.search(dn):
            if direction == "protect":
                scrubbed_counts["nonDiseaseCognitiveBehavioral"] += 1
                scrubbed_examples["nonDiseaseCognitiveBehavioral"].add(g)
            continue

        is_cancer = (CANCER_TA in tas) and bool(CANCER_NAME_RE.search(dn))
        if is_cancer:
            continue

        if score < 0.25:
            continue

        if direction == "protect":
            dom = _infer_clinical_domain(dn, tas)
            clin_protect_by_gene[g].append(dict(
                diseaseId=_norm_id(did),
                disease=dn,
                domain=dom,
                score=round(score, 4),
                beta=beta,
                oddsRatio=odds_r,
                pValueExponent=p_exp,
                pValueMantissa=round(p_man, 3) if p_man is not None else None,
                project=proj,
                mask=method,
                ptvMask=is_ptv,
                diseaseFromSource=dfs[:90],
            ))
        elif direction == "risk":
            adverse_clin_by_gene[g].append(dict(
                diseaseId=_norm_id(did),
                disease=dn,
                score=round(score, 4),
                beta=beta,
                oddsRatio=odds_r,
                pValueExponent=p_exp,
                project=proj,
                mask=method,
                ptvMask=is_ptv,
            ))

    # Candidate gene universe: every protein-coding gene with >=1 clean clinical protect hit (score >= 0.25)
    # OR >=1 surrogate biomarker protect hit (score >= 0.30, OR score >= 0.25 for high-value hepatic/adiposity/ocular/BMD/FEV1/lipid traits).
    HIGH_VALUE_LOW_THR_IDS = {
        "OBA:2050062", "EFO:0007788", "EFO:0004611", "EFO:0004615",
        "EFO:0004695", "EFO:0009270", "EFO:0007701", "EFO:0004314",
    }
    candidate_genes: set[str] = set(clin_protect_by_gene.keys())
    for g, hits in surr_protect_by_gene.items():
        if any(h["score"] >= 0.30 or (h["diseaseId"] in HIGH_VALUE_LOW_THR_IDS and h["score"] >= 0.25) for h in hits):
            candidate_genes.add(g)

    sym_to_info = {v["gene"]: v for v in tgt_by_id.values() if v["biotype"] == "protein_coding" and v["gene"]}
    cand_ensembl_ids = {sym_to_info[g]["ensemblId"] for g in candidate_genes if g in sym_to_info}

    # Build locus list across ALL protective genes (score & pExp per domain) for +-500 kb neighbor hitchhiker check
    gene_domain_best: dict[tuple[str, str], tuple[float, int, str]] = {}
    for g in candidate_genes:
        for h in clin_protect_by_gene.get(g, ()):
            k = (g, h["domain"])
            cur = gene_domain_best.get(k)
            if cur is None or (h["score"], -h["pValueExponent"]) > (cur[0], -cur[1]):
                gene_domain_best[k] = (h["score"], h["pValueExponent"], h["disease"])
        for h in surr_protect_by_gene.get(g, ()):
            k = (g, h["domain"])
            cur = gene_domain_best.get(k)
            if cur is None or (h["score"], -h["pValueExponent"]) > (cur[0], -cur[1]):
                gene_domain_best[k] = (h["score"], h["pValueExponent"], h["trait"])

    by_chr_dom: dict[tuple[str, str], list[tuple[str, int, int, float, int, str]]] = defaultdict(list)
    for (g, dom), (sc, pe, lbl) in gene_domain_best.items():
        ti = sym_to_info.get(g)
        if ti and ti["chromosome"]:
            by_chr_dom[(ti["chromosome"], dom)].append((g, ti["start"], ti["end"], sc, pe, lbl))

    # Extract fine-mapped GWAS credible-sets L2G >= 0.50 for candidate genes (aggregated target-disease only!)
    print(f"Scanning evidence_gwas_credible_sets.parquet for {len(candidate_genes)} candidate genes ...")
    common_ot_ids = {cid.replace(":", "_", 1) for cid in COMMON_DISEASE_CATALOG}
    gwas_best: dict[tuple[str, str], float] = {}
    pf = pq.ParquetFile(gwas_path)
    for batch in pf.iter_batches(batch_size=250_000, columns=["targetId", "diseaseId", "score"]):
        tids = batch["targetId"].to_pylist()
        dids = batch["diseaseId"].to_pylist()
        scs = batch["score"].to_pylist()
        for tid, did, sc in zip(tids, dids, scs):
            if tid not in cand_ensembl_ids or sc is None or sc < 0.50:
                continue
            if did not in common_ot_ids and did not in SURROGATE_BIOMARKERS:
                continue
            g = tgt_by_id[tid]["gene"]
            ndid = _norm_id(did)
            k = (g, ndid)
            if sc > gwas_best.get(k, 0.0):
                gwas_best[k] = float(sc)

    gwas_by_gene: dict[str, list[dict]] = defaultdict(list)
    for (g, ndid), sc in gwas_best.items():
        cat = COMMON_DISEASE_CATALOG.get(ndid)
        if cat:
            gwas_by_gene[g].append(dict(
                diseaseId=ndid,
                disease=cat["name"],
                organ=cat["organ"],
                l2gScore=round(sc, 3),
                kind="clinical_common_disease",
            ))
        else:
            ot_d = ndid.replace(":", "_", 1)
            if ot_d in SURROGATE_BIOMARKERS:
                dom, _, lbl, _, _ = SURROGATE_BIOMARKERS[ot_d]
                gwas_by_gene[g].append(dict(
                    diseaseId=ndid,
                    disease=lbl,
                    organ=dom,
                    l2gScore=round(sc, 3),
                    kind="surrogate_biomarker",
                ))

    def _dedup_hits(rows: list[dict], key_field: str) -> list[dict]:
        grouped: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            grouped[row[key_field]].append(row)
        out = []
        for _, grp in grouped.items():
            best = max(grp, key=lambda x: (x["score"], -x["pValueExponent"], int(bool(x.get("ptvMask")))))
            rec = dict(best)
            rec["projects"] = sorted({x["project"] for x in grp if x.get("project") and x["project"] != "unspecified"})
            rec["ptvSupported"] = any(bool(x.get("ptvMask")) for x in grp)
            rec["evidenceRows"] = len(grp)
            out.append(rec)
        return sorted(out, key=lambda x: (-x["score"], x["pValueExponent"], x[key_field]))

    genes_payload: dict[str, dict] = {}
    for g in sorted(candidate_genes):
        ti = sym_to_info[g]
        c_hits = _dedup_hits(clin_protect_by_gene.get(g, []), "diseaseId")
        s_hits = _dedup_hits(surr_protect_by_gene.get(g, []), "diseaseId")
        adv_hits = _dedup_hits(adverse_clin_by_gene.get(g, []), "diseaseId")[:12]
        saf_hits = _dedup_hits(safety_bio_by_gene.get(g, []), "diseaseId")[:15]
        l2g_hits = sorted(gwas_by_gene.get(g, []), key=lambda x: (-x["l2gScore"], x["diseaseId"]))[:15]

        # +-500 kb same-chromosome same-domain stronger neighbor check
        nearby_stronger = []
        g_domains = {h["domain"] for h in c_hits} | {h["domain"] for h in s_hits}
        for dom in sorted(g_domains):
            my_sc, my_pe, _ = gene_domain_best[(g, dom)]
            for og, ost, oen, osc, ope, olbl in by_chr_dom.get((ti["chromosome"], dom), ()):
                if og == g:
                    continue
                dist = 0 if not (oen < ti["start"] or ti["end"] < ost) else min(abs(ti["start"] - oen), abs(ost - ti["end"]))
                if dist <= 500_000:
                    # Flag if neighbor is strictly stronger by >=0.20 OT score OR >=3 orders of magnitude lower p-value
                    if (osc >= my_sc + 0.20) or (ope <= my_pe - 3 and osc >= my_sc):
                        nearby_stronger.append(dict(
                            neighborGene=og,
                            domain=dom,
                            distanceBp=int(dist),
                            neighborScore=round(osc, 3),
                            neighborPExp=int(ope),
                            neighborTrait=olbl,
                        ))
        nearby_stronger.sort(key=lambda x: (x["distanceBp"], -x["neighborScore"], x["neighborGene"]))

        all_projs = sorted({
            p
            for h in (*c_hits, *s_hits)
            for p in h.get("projects", ())
        })
        genes_payload[g] = dict(
            gene=g,
            ensemblId=ti["ensemblId"],
            approvedName=ti["approvedName"],
            chromosome=ti["chromosome"],
            start=ti["start"],
            end=ti["end"],
            targetClass=ti["targetClass"],
            clinicalProtectHits=c_hits[:10],
            surrogateProtectHits=s_hits[:10],
            adverseClinicalRiskHits=adv_hits,
            safetyBiomarkerHits=saf_hits,
            gwasL2gHits=l2g_hits,
            nearbyStrongerNeighbors=nearby_stronger[:5],
            protectiveProjects=all_projs,
            ptvSupported=any(h["ptvSupported"] for h in (*c_hits, *s_hits)),
        )

    payload = dict(
        provenance=dict(
            source="Open Targets Platform 26.12 (evidence_gene_burden.parquet + evidence_gwas_credible_sets.parquet + target.parquet + disease.parquet)",
            rawSnpGwasSummaryStatsIngested=0,
            genomeScope="All ~20,000 GRCh38 human protein-coding genes (unrestricted by Mendelian rare-disease census)",
            totalGeneBurdenRowsScanned=total_gb_rows,
            cohortsRepresented=dict(project_counts.most_common()),
            omittedRestrictedCohorts=(
                "Public Open Targets 26.12 ExWAS and fine-mapped L2G aggregates omit restricted 23andMe, "
                "Million Veteran Program (MVP), and proprietary biobank cohorts (e.g., unpublished GPR75 ExWAS); "
                "common protective variants (e.g., HSD17B13 splice, IL23R R381Q, TYK2 P1104A) appear primarily in "
                "common GWAS rather than rare-variant gene-burden masks. Absence of a gene never proves absence of biology."
            ),
            scrubbedArtifacts=dict(
                counts=dict(scrubbed_counts),
                sampleGenesByCategory={k: sorted(v)[:30] for k, v in scrubbed_examples.items()},
            ),
            extractedCandidateGenes=len(genes_payload),
            clinicalProtectGenes=sum(1 for v in genes_payload.values() if v["clinicalProtectHits"]),
            surrogateProtectGenes=sum(1 for v in genes_payload.values() if v["surrogateProtectHits"]),
            convergentClinicalAndSurrogateGenes=sum(
                1 for v in genes_payload.values() if v["clinicalProtectHits"] and v["surrogateProtectHits"]
            ),
        ),
        genes=genes_payload,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with out_path.open("wb") as raw_fh:
        with gzip.GzipFile(filename="opentargets_26_12_whole_genome_protective_ko.json", mode="wb", fileobj=raw_fh, mtime=0) as gz:
            gz.write(raw_bytes)

    print(f"Wrote {out_path} ({out_path.stat().st_size:,} bytes): {len(genes_payload)} protein-coding protective-KO genes")
    print("Provenance summary:", json.dumps(payload["provenance"], indent=2))
    return payload


if __name__ == "__main__":
    scratch = Path(
        "/Users/nathanskene/.t3/userdata/providers/antigravity/"
        "ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/"
        "antigravity-acp/brain/c1a992d2-5546-4c96-ab9e-0e8372af9d7c/scratch/ot2612"
    )
    ot_raw = Path("/Users/nathanskene/Projects/Rare-Disease-Web-Portal-76-benchmark/data/evidence/raw/opentargets-26.12")
    build_cache(
        gb_path=scratch / "evidence_gene_burden.parquet",
        gwas_path=scratch / "evidence_gwas_credible_sets.parquet",
        target_path=ot_raw / "target.parquet",
        disease_path=ot_raw / "disease.parquet",
        out_path=BIOLOGICS_RAW / "wave4/opentargets_26_12_whole_genome_protective_ko.json.gz",
    )
