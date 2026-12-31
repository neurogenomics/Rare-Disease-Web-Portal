"""Zero-leakage calibrated multi-class mechanism classifier (M2) with gene-grouped CV and asymmetric safety routing."""
from __future__ import annotations

import math
from collections import Counter, defaultdict

CLASSES = ("loss of function", "gain of function", "dominant negative")
CLASS_TO_IDX = {c: i for i, c in enumerate(CLASSES)}

FEATURE_KEYS = (
    # Block 1: Inheritance (clinical pedigree)
    "b1_mono_ad", "b1_bi_ar", "b1_xlinked",
    # Block 2: Full ClinVar GRCh38 allelic architecture (pair + gene)
    "b2_p_log_tot", "b2_p_log_plof", "b2_p_log_mis", "b2_p_plof_frac", "b2_p_mis_frac",
    "b2_p_nmd_esc", "b2_p_nmd_exons", "b2_p_cnv_dup", "b2_p_mis_std", "b2_p_mis_iqr",
    "b2_p_mis_win10", "b2_p_mis_top1", "b2_p_mis_top3", "b2_p_mis_uniq", "b2_p_trunc_pos",
    "b2_g_log_tot", "b2_g_plof_frac", "b2_g_mis_frac", "b2_g_nmd_esc", "b2_g_nmd_exons",
    "b2_g_mis_std", "b2_g_mis_iqr", "b2_g_mis_win10", "b2_g_mis_top1", "b2_g_mis_uniq", "b2_g_trunc_pos",
    # Block 3: gnomAD v4.1 human population constraint
    "b3_lof_oe", "b3_loeuf", "b3_pLI", "b3_pRec", "b3_pNull", "b3_mis_oe", "b3_mis_z", "b3_lof_z", "b3_mis_lof_asym",
    # Block 4: Dosage sensitivity (Collins 2022 + ClinGen Gene & Region)
    "b4_pHaplo", "b4_pTriplo", "b4_dos_diff", "b4_cg_hi3", "b4_cg_ts3", "b4_reg_hi3", "b4_reg_ts3",
    # Block 5: UniProt quaternary stoichiometry, topology & protein family
    "b5_homomer", "b5_heteromer", "b5_monomer", "b5_complexportal", "b5_log_len",
    "b5_secreted", "b5_membrane", "b5_lysosomal", "b5_ntm",
    "b5_channel", "b5_kinase", "b5_receptor", "b5_tf", "b5_enzyme", "b5_structural",
    # Block 6: Unbiased mouse Null/KO zygosity & viability (MGI/IMPC; strictly excludes curated DN/GoF/Tg alleles)
    "b6_ko_hom_lethal", "b6_ko_log_het", "b6_ko_het_hom_ratio", "b6_ko_healthy_het_sick_hom",
    # Block 7: Zero-leakage human structural pathogenicity & cellular essentiality (DeepMind AlphaMissense + Sanger CRISPR + gnomAD mis_pphen)
    "b7_crispr_ess", "b7_alphamissense", "b7_mis_pphen_oe",
    # Block 8: Sub-gene regional missense constraint (gnomAD v2.1.1 + ExAC RMC; captures localized GoF/DN domains)
    "b8_rmc_min_oe", "b8_rmc_log_chisq",
)


def _flt(d: dict, k: str) -> float:
    v = d.get(k)
    return float("nan") if v is None else float(v)


def resolve_pair_clinvar(gene: str, entity: str, pair_cv: dict, pair_by_gene: dict, ancestors) -> tuple[dict, str]:
    """Tiered MONDO lookup: exact first, then MONDO child, then MONDO parent (same gene only)."""
    pf = pair_cv.get((gene, entity))
    if pf:
        return pf, "exact"
    if entity.startswith("MONDO:"):
        desc = [f for e2, f in pair_by_gene.get(gene, ()) if e2.startswith("MONDO:") and entity in ancestors(e2)]
        if desc:
            return max(desc, key=lambda x: x["n_total"]), "mondo_child"
        ent_anc = ancestors(entity)
        anc = [f for e2, f in pair_by_gene.get(gene, ()) if e2 in ent_anc]
        if anc:
            return max(anc, key=lambda x: x["n_total"]), "mondo_parent"
    return {}, "none"


def build_feature_vector(
    gene: str,
    entity: str,
    mode: str,
    pf: dict,
    gf: dict,
    gn: dict,
    co: dict,
    gd: dict,
    reg_hi3: dict,
    reg_ts3: dict,
    up: dict,
    mpo: dict | None = None,
    enriched: dict | None = None,
) -> list[float]:
    """Construct the 69-feature zero-leakage M2 vector (60 human/UniProt + 4 unbiased mouse Null/KO + 3 CRISPR/AlphaMissense/mis_pphen + 2 sub-gene RMC)."""
    mis_z, lof_z = _flt(gn, "mis_z"), _flt(gn, "lof_z")
    asym = (mis_z - lof_z) if (not math.isnan(mis_z) and not math.isnan(lof_z)) else float("nan")
    phap, ptrip = _flt(co, "pHaplo"), _flt(co, "pTriplo")
    dos_diff = (ptrip - phap) if (not math.isnan(phap) and not math.isnan(ptrip)) else float("nan")
    mv = mpo or {}
    has_ko = bool(mv.get("hasMouseKoData"))
    hom_n = mv.get("koHomPhenoCount", 0)
    het_n = mv.get("koHetPhenoCount", 0)
    enr = enriched or {}

    vals = dict(
        b1_mono_ad=float(mode in ("monoallelic_autosomal", "AD", "dosage")),
        b1_bi_ar=float(mode in ("biallelic_autosomal", "AR")),
        b1_xlinked=float("X" in mode),
        b2_p_log_tot=math.log1p(pf.get("n_total", 0)),
        b2_p_log_plof=math.log1p(pf.get("n_plof", 0)),
        b2_p_log_mis=math.log1p(pf.get("n_missense", 0)),
        b2_p_plof_frac=_flt(pf, "plof_frac"),
        b2_p_mis_frac=_flt(pf, "missense_frac"),
        b2_p_nmd_esc=_flt(pf, "nmd_escape_ratio"),
        b2_p_nmd_exons=float(pf.get("n_nmd_exons", 0)),
        b2_p_cnv_dup=_flt(pf, "cnv_dup_ratio"),
        b2_p_mis_std=_flt(pf, "mis_std"),
        b2_p_mis_iqr=_flt(pf, "mis_iqr"),
        b2_p_mis_win10=_flt(pf, "mis_win10"),
        b2_p_mis_top1=_flt(pf, "mis_top1"),
        b2_p_mis_top3=_flt(pf, "mis_top3"),
        b2_p_mis_uniq=_flt(pf, "mis_uniq_ratio"),
        b2_p_trunc_pos=_flt(pf, "trunc_med_pos"),
        b2_g_log_tot=math.log1p(gf.get("n_total", 0)),
        b2_g_plof_frac=_flt(gf, "plof_frac"),
        b2_g_mis_frac=_flt(gf, "missense_frac"),
        b2_g_nmd_esc=_flt(gf, "nmd_escape_ratio"),
        b2_g_nmd_exons=float(gf.get("n_nmd_exons", 0)),
        b2_g_mis_std=_flt(gf, "mis_std"),
        b2_g_mis_iqr=_flt(gf, "mis_iqr"),
        b2_g_mis_win10=_flt(gf, "mis_win10"),
        b2_g_mis_top1=_flt(gf, "mis_top1"),
        b2_g_mis_uniq=_flt(gf, "mis_uniq_ratio"),
        b2_g_trunc_pos=_flt(gf, "trunc_med_pos"),
        b3_lof_oe=_flt(gn, "lof_oe"),
        b3_loeuf=_flt(gn, "loeuf"),
        b3_pLI=_flt(gn, "pLI"),
        b3_pRec=_flt(gn, "pRec"),
        b3_pNull=_flt(gn, "pNull"),
        b3_mis_oe=_flt(gn, "mis_oe"),
        b3_mis_z=mis_z,
        b3_lof_z=lof_z,
        b3_mis_lof_asym=asym,
        b4_pHaplo=phap,
        b4_pTriplo=ptrip,
        b4_dos_diff=dos_diff,
        b4_cg_hi3=float(gd.get("hi") == 3),
        b4_cg_ts3=float(gd.get("ts") == 3),
        b4_reg_hi3=float(gene in reg_hi3),
        b4_reg_ts3=float(gene in reg_ts3),
        b5_homomer=_flt(up, "is_homomer"),
        b5_heteromer=_flt(up, "is_heteromer"),
        b5_monomer=_flt(up, "is_monomer"),
        b5_complexportal=_flt(up, "n_complexportal"),
        b5_log_len=math.log1p(up["length"]) if up.get("length") else float("nan"),
        b5_secreted=_flt(up, "is_secreted"),
        b5_membrane=_flt(up, "is_membrane"),
        b5_lysosomal=_flt(up, "is_lysosomal"),
        b5_ntm=_flt(up, "n_tm"),
        b5_channel=_flt(up, "is_channel"),
        b5_kinase=_flt(up, "is_kinase"),
        b5_receptor=_flt(up, "is_receptor"),
        b5_tf=_flt(up, "is_tf"),
        b5_enzyme=_flt(up, "is_enzyme"),
        b5_structural=_flt(up, "is_structural"),
        b6_ko_hom_lethal=float(bool(mv.get("koHomLethal"))) if has_ko else float("nan"),
        b6_ko_log_het=math.log1p(het_n) if has_ko else float("nan"),
        b6_ko_het_hom_ratio=(het_n / (hom_n + 1.0)) if has_ko else float("nan"),
        b6_ko_healthy_het_sick_hom=float(het_n == 0 and hom_n >= 5) if has_ko else float("nan"),
        b7_crispr_ess=_flt(enr, "crisprEssentialFrac"),
        b7_alphamissense=_flt(enr, "alphaMissenseMean"),
        b7_mis_pphen_oe=_flt(gn, "mis_pphen_oe"),
        b8_rmc_min_oe=_flt(enr, "rmcMinOe"),
        b8_rmc_log_chisq=math.log1p(enr["rmcMaxChisq"]) if enr.get("rmcMaxChisq") is not None else 0.0,
    )
    return [vals[k] for k in FEATURE_KEYS]


def route_mechanism_safety(
    p_lof: float,
    p_gof: float,
    p_dn: float,
    *,
    is_duplication: bool = False,
    is_repeat: bool = False,
    dn_threshold: float = 0.15,
    gof_threshold: float = 0.25,
    high_conf_lof: float = 0.80,
) -> dict:
    """Asymmetric clinical safety routing: prevents wrong-direction LoF calls on DN, GoF, copy-gain, and repeat strata."""
    if is_duplication:
        return dict(route="structural_copy_gain", label="Excess copy dosage (structural guard)", abstain=False)
    if is_repeat:
        return dict(route="repeat_expansion", label="Repeat expansion / toxic-RNA guard", abstain=False)
    if p_dn >= dn_threshold and p_lof < 0.85:
        return dict(route="dn_safety_review", label="DN / allele-selective functional review", abstain=True)
    if p_gof >= gof_threshold and p_lof < high_conf_lof:
        return dict(route="gof_or_mixed_review", label="GoF / mixed allele-split review", abstain=True)
    if p_lof >= high_conf_lof:
        return dict(route="lof_high_conf", label="High-confidence reduced function", abstain=False)
    return dict(route="abstain_review", label="Insufficient mechanism certainty — functional review", abstain=True)


def fit_and_evaluate_oof(withheld_rows: list[dict], feature_rows: list[list[float]]) -> tuple[dict, dict, object]:
    """Run strict 5-fold Gene-Grouped CV on withheld G2P assertions and fit full model for non-G2P genes."""
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    X = np.array(feature_rows, dtype=float)
    y = np.array([CLASS_TO_IDX[r["effect"]] for r in withheld_rows], dtype=int)
    groups = np.array([r["gene"] for r in withheld_rows])
    mono = np.array([r["mode"] == "monoallelic_autosomal" for r in withheld_rows])
    ev = np.array([r["support"] == "evidence" for r in withheld_rows])

    def make_pair():
        hgb = HistGradientBoostingClassifier(
            max_iter=200, max_depth=4, learning_rate=0.05, min_samples_leaf=20,
            l2_regularization=2.0, random_state=42,
        )
        lr = make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            StandardScaler(),
            LogisticRegression(max_iter=1000, C=0.25),
        )
        return hgb, lr

    gkf = GroupKFold(n_splits=5)
    oof = np.zeros((len(y), 3), dtype=float)
    for tr, te in gkf.split(X, y, groups):
        assert not (set(groups[tr]) & set(groups[te])), "Gene leakage detected across CV folds"
        hgb, lr = make_pair()
        hgb.fit(X[tr], y[tr])
        lr.fit(X[tr], y[tr])
        oof[te] = 0.5 * hgb.predict_proba(X[te]) + 0.5 * lr.predict_proba(X[te])

    def calc_ece(yb, p):
        bins = np.linspace(0, 1, 6)
        ece = 0.0
        for b0, b1 in zip(bins[:-1], bins[1:]):
            in_b = (p >= b0) & (p < (b1 + 1e-9 if b1 == 1 else b1))
            if in_b.sum() > 0:
                ece += (in_b.sum() / len(yb)) * abs(yb[in_b].mean() - p[in_b].mean())
        return round(float(ece), 4)

    metrics = {}
    for subset_name, mask in (("all", np.ones(len(y), dtype=bool)), ("monoallelicAD", mono), ("evidenceOnly", ev)):
        ys, ps = y[mask], oof[mask]
        sub_m = {}
        for ci, cname in enumerate(CLASSES):
            yb = (ys == ci).astype(int)
            if yb.sum() == 0:
                continue
            sub_m[cname] = dict(
                n=int(yb.sum()),
                baseRate=round(float(yb.mean()), 4),
                auroc=round(float(roc_auc_score(yb, ps[:, ci])), 4),
                auprc=round(float(average_precision_score(yb, ps[:, ci])), 4),
                brier=round(float(brier_score_loss(yb, ps[:, ci])), 4),
                ece=calc_ece(yb, ps[:, ci]),
            )
        metrics[subset_name] = sub_m

    # Safety-gate & selective-prediction metrics
    m1_wrong_dn = np.array([r["effect"] == "dominant negative" and r.get("diseaseExtended") == "discordant" for r in withheld_rows])
    dn_flag = oof[:, 2] >= 0.15
    metrics["dnSafetyGateAt015"] = dict(
        flagged=int(dn_flag.sum()),
        total=int(len(y)),
        dnRecall=int((dn_flag & (y == 2)).sum()),
        dnTotal=int((y == 2).sum()),
        ppv=round(float((dn_flag & (y == 2)).sum() / max(1, dn_flag.sum())), 4),
        catchesM1WrongDN=int((dn_flag & m1_wrong_dn).sum()),
        m1WrongDNTotal=int(m1_wrong_dn.sum()),
    )
    selective = {}
    for thr in (0.50, 0.70, 0.80, 0.90):
        pred = oof.argmax(axis=1)
        called = oof.max(axis=1) >= thr
        selective[f"pMax>={thr:.2f}"] = dict(
            coverage=int(called.sum()),
            coverageRate=round(float(called.mean()), 4),
            accuracy=round(float((pred[called] == y[called]).mean()), 4) if called.sum() else 0.0,
            dnTP=int(((y == 2) & called & (pred == 2)).sum()),
            gofTP=int(((y == 1) & called & (pred == 1)).sum()),
            lofTP=int(((y == 0) & called & (pred == 0)).sum()),
        )
    metrics["selectivePrediction"] = selective

    # Map strictly OOF probabilities by (gene, entity) for G2P genes
    oof_by_pair: dict[tuple[str, str], tuple[float, float, float]] = {}
    oof_by_gene: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    for r, probs in zip(withheld_rows, oof):
        tup = (round(float(probs[0]), 4), round(float(probs[1]), 4), round(float(probs[2]), 4))
        oof_by_pair[(r["gene"], r["entity"])] = tup
        oof_by_gene[r["gene"]].append(tup)

    # Fit full ensemble for non-G2P genes
    full_hgb, full_lr = make_pair()
    full_hgb.fit(X, y)
    full_lr.fit(X, y)

    class _FullPredictor:
        def predict_one(self, vec: list[float]) -> tuple[float, float, float]:
            arr = np.array([vec], dtype=float)
            p = 0.5 * full_hgb.predict_proba(arr)[0] + 0.5 * full_lr.predict_proba(arr)[0]
            return (round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4))

        def predict_batch(self, vecs: list[list[float]]) -> list[tuple[float, float, float]]:
            if not vecs:
                return []
            arr = np.array(vecs, dtype=float)
            ps = 0.5 * full_hgb.predict_proba(arr) + 0.5 * full_lr.predict_proba(arr)
            return [(round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4)) for p in ps]

    return metrics, dict(byPair=oof_by_pair, byGene=dict(oof_by_gene)), _FullPredictor()
