"""Independent audit & invariant verification for the biologics prioritisation release."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.biologics.inputs import OUT, verify_gwas_ledger
from scripts.biologics.modality_router import BIOLOGIC_CLASS_IDS
from scripts.priority.sources import digest


def verify_release(site: Path = OUT) -> dict:
    manifest_path = site / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing biologics manifest: {manifest_path}")
    m = json.loads(manifest_path.read_text())
    version = m["version"]
    folder = site / version

    # 1. Verify GWAS governance invariant
    assert m["gwasGovernance"]["gwasInputsIngested"] == 0
    verify_gwas_ledger(None)

    # 2. Verify SHA-256 of top-level files and all shards
    for rel, expected in {**m["hashes"], **m["shards"]}.items():
        actual = digest(folder / rel)
        if actual != expected:
            raise ValueError(f"Corrupt artifact {rel}: {actual} != {expected}")

    index_rows = json.loads((folder / "index.json").read_text())
    codons = json.loads((folder / "codons.json").read_text())
    val = json.loads((folder / "validation.json").read_text())

    # 3. Verify shard completeness & schema invariants
    seen_ids = set()
    by_gene_entity = {}
    for shard_rel in sorted(m["shards"]):
        shard = json.loads((folder / shard_rel).read_text())
        for g, recs in shard.items():
            for r in recs:
                assert r["gene"] == g
                assert r["id"] not in seen_ids
                seen_ids.add(r["id"])
                assert set(r["eligibleModalities"]) <= BIOLOGIC_CLASS_IDS
                p = r["posteriors"]
                assert abs((p["lof"] + p["gof"] + p["dn"]) - 1.0) <= 0.02
                assert len(r["claims"]) == 6
                by_gene_entity[(g, r["entity"])] = r

    assert len(seen_ids) == len(index_rows) == m["counts"]["strata"]

    # 4. Verify zero-leakage OOF CV & 72-therapy clinical alignment benchmarks
    cv = val["oofMechanismCV"]
    assert cv["all"]["loss of function"]["auroc"] >= 0.95
    assert cv["all"]["gain of function"]["auroc"] >= 0.94
    assert cv["all"]["gain of function"]["auprc"] >= 0.63
    assert cv["all"]["dominant negative"]["auroc"] >= 0.92
    assert cv["all"]["dominant negative"]["auprc"] >= 0.50
    assert cv["monoallelicAD"]["dominant negative"]["auprc"] >= 0.52
    assert cv["all"]["dominant negative"]["ece"] <= 0.025
    assert cv["dnSafetyGateAt015"]["dnRecall"] >= 70
    assert cv["dnSafetyGateAt015"]["catchesM1WrongDN"] >= 24

    clin = val["clinicalValidation72Mendelian"]
    assert clin["mabSecretedOrEcd"] == clin["mabTotal"] and clin["mabTotal"] >= 4
    assert clin["ertLysosomalOrSecreted"] == clin["ertTotal"] and clin["ertTotal"] >= 10
    assert clin["hscHemOrMicro90Pct"] == clin["hscTotal"] and clin["hscTotal"] >= 8
    assert clin["kdAsoSiRnaWtReserveOk"] == clin["kdAsoSiRnaTotal"] and clin["kdAsoSiRnaTotal"] >= 12
    assert clin["paralogArchetypeHits"] == clin["paralogArchetypeTotal"]

    # 4b. Verify full-scale competitive intelligence, MPO cross-species & enriched multi-modal atlases
    comp_sum = val["competitionSummary"]
    cs_sum = val["crossSpeciesSummary"]
    enr_sum = val["enrichedAtlasesSummary"]
    assert comp_sum["ctgovBiologics"]["totalStudies"] >= 15_000
    assert comp_sum["strictWhiteSpaceCount"] < len(seen_ids) * 0.85
    assert cs_sum["strataCoverage"]["hasMouseKoData"] >= int(len(seen_ids) * 0.90)
    assert enr_sum["strataCoverage"]["orphadataOnset"] >= int(len(seen_ids) * 0.85)
    assert enr_sum["strataCoverage"]["sangerCrispr"] >= int(len(seen_ids) * 0.90)
    assert enr_sum["strataCoverage"]["gtexV8"] >= int(len(seen_ids) * 0.95)
    assert enr_sum["strataCoverage"]["alphaMissense"] >= int(len(seen_ids) * 0.85)
    assert enr_sum["strataCoverage"]["reactomeDruggedBypass"] >= 1_500

    # 5. Verify key adversarial controls in the real genome-wide release!
    # CHD2 upper-tail dosage ceiling blocks uncalibrated single-AAV
    chd2 = [r for (g, _), r in by_gene_entity.items() if g == "CHD2"]
    assert chd2 and all(r["gates"]["gate1UpperDosageCeiling"] for r in chd2)
    assert all("single_aav_gene_addition" not in r["eligibleModalities"] for r in chd2)

    # HTT repeat-expansion guard prevents naive LoF upregulation
    htt = [r for (g, _), r in by_gene_entity.items() if g == "HTT"]
    assert htt and all(r["gates"]["gate6RepeatExpansion"] for r in htt)
    assert all("single_aav_gene_addition" not in r["eligibleModalities"] for r in htt)

    # RPE65 biallelic LoF retains single-AAV, contradicts endogenous RNA TANGO, and is marked occupied
    rpe = [r for (g, _), r in by_gene_entity.items() if g == "RPE65"]
    assert rpe and any("single_aav_gene_addition" in r["eligibleModalities"] for r in rpe)
    assert all("tango_nmd_diversion_aso" not in r["eligibleModalities"] for r in rpe)
    assert any(not r["competition"]["strictWhiteSpace"] for r in rpe)

    # TTR secreted hepatic GoF/toxic allows hepatic GalNAc-siRNA and is marked occupied
    ttr = [r for (g, _), r in by_gene_entity.items() if g == "TTR"]
    assert ttr and any("hepatic_galnac_sirna_lnp_ko" in r["eligibleModalities"] for r in ttr)
    assert any(not r["competition"]["strictWhiteSpace"] for r in ttr)

    # Competition controls: GRN, MFSD8, CLN3, ADA2 must be marked occupied (biologic clinical); CTSF & SLC17A5 white space
    for occ_g in ("GRN", "MFSD8", "CLN3", "ADA2"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == occ_g]
        assert recs and any(not r["competition"]["biologicWhiteSpace"] for r in recs), f"Expected {occ_g} occupied"
    for ws_g in ("CTSF", "SLC17A5"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == ws_g]
        assert recs and all(r["competition"]["strictWhiteSpace"] for r in recs), f"Expected {ws_g} strict white space"

    # Mouse WT transgenic overexpression toxicity controls (MPO/MGI): MECP2, SNCA, PLP1, PMP22, APP, MAPT, SOD1, FUS
    for tg_g in ("MECP2", "SNCA", "PLP1", "PMP22", "APP", "MAPT", "SOD1", "FUS"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == tg_g]
        assert recs and all(r["crossSpecies"].get("tgWtOverexpToxicity") for r in recs), f"Expected {tg_g} WT Tg tox"

    # Enriched atlas adversarial controls: HPA plasma secretome (CTSF, MANBA, PSAP) & Reactome bypass (MANBA->MAN2B1, TYROBP->TREM2)
    for pl_g in ("CTSF", "MANBA", "PSAP"):
        recs = [r for (g, _), r in by_gene_entity.items() if g == pl_g]
        assert recs and all(r["enriched"].get("hpaPlasmaVerified") for r in recs), f"Expected {pl_g} HPA plasma verified"
    manba_recs = [r for (g, _), r in by_gene_entity.items() if g == "MANBA"]
    assert manba_recs and any(any(n["gene"] == "MAN2B1" for n in r["pathwayNeighbors"]) for r in manba_recs)
    tyrobp_recs = [r for (g, _), r in by_gene_entity.items() if g == "TYROBP"]
    assert tyrobp_recs and any(any(n["gene"] == "TREM2" for n in r["pathwayNeighbors"]) for r in tyrobp_recs)

    # Exact FASTA stop-codon coverage sanity
    assert codons["totalVerifiedNonsenseSnvs"] >= 60_000
    assert sum(v["variants"] for v in codons["byCodon"].values()) == codons["totalVerifiedNonsenseSnvs"]

    summary = dict(
        version=version,
        strataVerified=len(seen_ids),
        genesVerified=m["counts"]["genes"],
        ptcVerified=codons["totalVerifiedNonsenseSnvs"],
        strictWhiteSpaceStrata=comp_sum["strictWhiteSpaceCount"],
        strataWithMouseKoData=cs_sum["strataCoverage"]["hasMouseKoData"],
        dnAuroc=cv["all"]["dominant negative"]["auroc"],
        gofAuprc=cv["all"]["gain of function"]["auprc"],
        adDnAuprc=cv["monoallelicAD"]["dominant negative"]["auprc"],
        mpoAblation=val.get("oofMpoAblationDelta"),
        clinicalAlignment=clin,
    )
    print("Biologics audit PASSED:", json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    verify_release()
