"""Unit and regression tests for P0/P1 M1 fixes and the zero-leakage biologics prioritisation engine."""
import json
import tempfile
import unittest
from pathlib import Path

from scripts.biologics.allelic_architecture import CANONICAL_REPEAT_GENES, decode_stop_codon
from scripts.biologics.commercial_pilot import (
    SCALABLE_TYPE_A_MODALITIES,
    TYPE_B_POC_MODALITIES,
    compute_commercial_and_pilot_potential,
)
from scripts.biologics.competition import (
    GENERIC_DISEASE_TERMS,
    _norm_disease_phrase,
    assess_stratum_competition,
    classify_ctgov_modality,
)
from scripts.biologics.enriched_atlases import (
    classify_onset_window,
    load_complexportal_stoichiometry,
    resolve_stratum_orphadata,
)
from scripts.biologics.inputs import verify_gwas_ledger
from scripts.biologics.mammalian_phenotype import _classify_zygosity, parse_mp_obo
from scripts.biologics.mechanism_model import FEATURE_KEYS, build_feature_vector, route_mechanism_safety
from scripts.biologics.modality_router import (
    BIOLOGIC_CLASS_IDS,
    build_six_claims,
    classify_delivery_tier,
    evaluate_safety_gates,
    route_biologic_modalities,
)
from scripts.biologics.protective_knockouts import (
    _ld_shadow_region,
    _route_inhibitor_modalities,
    build_whole_genome_protective_knockouts,
)
from scripts.biologics.wave2_atlases import (
    build_fda_orphan_index,
    compute_translational_readiness,
    match_stratum_fda_orphan,
)
from scripts.mechanism_classes import is_structural_duplication_entity
from scripts.myeloid_contrasts import resolve_hpa_symbols
from scripts.opportunities import CORE, expand_hpo_terms, screen


class M1DataJoinFixesTests(unittest.TestCase):
    def test_hpo_descendant_propagation_recovers_pick_and_alsp(self):
        with tempfile.TemporaryDirectory() as tmp:
            adj = Path(tmp) / "adj.json"
            adj.write_text(json.dumps([
                {"source": "HP:0000726", "target": "HP:0002145"},  # Dementia -> Frontotemporal dementia (Pick)
                {"source": "HP:0000726", "target": "HP:0000727"},  # Dementia -> Frontal lobe dementia (CSF1R ALSP)
            ]))
            expanded = expand_hpo_terms(CORE, adj_path=adj)
            self.assertIn("HP:0002145", expanded)
            self.assertIn("HP:0000727", expanded)
            self.assertEqual(screen({"HP:0002145"}, ["Pick disease"], core_terms=expanded), "Core")
            self.assertEqual(screen({"HP:0000727"}, ["Leukoencephalopathy, diffuse hereditary, with spheroids"], core_terms=expanded), "Core")

    def test_hpa_multi_ensembl_rescues_matr3_and_tbce(self):
        hp_rows = [
            ("MATR3", "ENSG00000015479", 10.0, 2.0, 5.0, "macrophages"),
            ("MATR3", "ENSG00000280987", 1.0, 1.0, 1.0, "monocytes"),
            ("SINGLE", "ENSG00000100001", 8.0, 1.0, 2.0, "macrophages"),
            ("AMBIG", "ENSG00000200001", 3.0, 1.0, 1.0, "macrophages"),
            ("AMBIG", "ENSG00000200002", 4.0, 1.0, 1.0, "macrophages"),
        ]
        resolved = resolve_hpa_symbols(hp_rows, {"MATR3": "ENSG00000015479.19"})
        self.assertIn("MATR3", resolved)
        self.assertEqual(resolved["MATR3"][0], 10.0)
        self.assertIn("SINGLE", resolved)
        self.assertNotIn("AMBIG", resolved)

    def test_structural_duplication_guard_blocks_mecp2_dup(self):
        ds = {
            "OMIM:300260": {"entity": "MONDO:0010283", "names": {"OMIM": "MECP2 duplication syndrome"}},
            "OMIM:312750": {"entity": "MONDO:0010726", "names": {"OMIM": "Rett syndrome"}},
        }
        self.assertTrue(is_structural_duplication_entity("MONDO:0010283", ds))
        self.assertFalse(is_structural_duplication_entity("MONDO:0010726", ds))


class BiologicsEngineTests(unittest.TestCase):
    def test_exact_fasta_stop_codon_decoding(self):
        # 5'UTR = "AAA" (len 3), CDS = "CAG CGA TGG AAA" -> Gln(1) Arg(2) Trp(3) Lys(4)
        seq = "AAACAGCGA" + "TGGAAA"
        self.assertEqual(decode_stop_codon(seq, 3, 1, "C", "T"), "TAG")   # Gln -> TAG
        self.assertEqual(decode_stop_codon(seq, 3, 4, "C", "T"), "TGA")   # Arg -> TGA
        self.assertEqual(decode_stop_codon(seq, 3, 8, "G", "A"), "TAG")   # Trp -> TAG (ADAR WT)
        self.assertEqual(decode_stop_codon(seq, 3, 9, "G", "A"), "TGA")   # Trp -> TGA (ADAR WT)
        self.assertIsNone(decode_stop_codon(seq, 3, 1, "G", "T"))          # ref base mismatch rejected

    def test_repeat_expansion_registry_covers_clinvar_blindspots(self):
        for g in ("HTT", "C9orf72", "DMPK", "ATXN1", "ATXN3", "FMR1", "FXN", "RFC1", "CNBP"):
            self.assertIn(g, CANONICAL_REPEAT_GENES)

    def test_asymmetric_mechanism_safety_routing(self):
        self.assertEqual(route_mechanism_safety(0.95, 0.03, 0.02, is_duplication=True)["route"], "structural_copy_gain")
        self.assertEqual(route_mechanism_safety(0.93, 0.04, 0.03, is_repeat=True)["route"], "repeat_expansion")
        self.assertEqual(route_mechanism_safety(0.55, 0.25, 0.20)["route"], "dn_safety_review")
        self.assertEqual(route_mechanism_safety(0.45, 0.50, 0.05)["route"], "gof_or_mixed_review")
        self.assertEqual(route_mechanism_safety(0.92, 0.05, 0.03)["route"], "lof_high_conf")

    def test_six_safety_gates_and_modality_routing_controls(self):
        # Control 1: CHD2 upper dosage ceiling blocks uncalibrated single-AAV & epigenetic activation
        chd2_gates = evaluate_safety_gates(
            "CHD2", has_lof=True, has_gof=False, has_dn=False, has_ts=False,
            is_mono=True, is_biallelic_or_hemi=False, is_duplication_entity=False, is_repeat_gene=False,
            p_dn=0.02, gn={"loeuf": 0.1}, co={"pHaplo": 0.99, "pTriplo": 0.986}, gd={"hi": 3, "ts": 0}, reg_ts3={},
        )
        self.assertTrue(chd2_gates["gate1UpperDosageCeiling"])
        chd2_mods, chd2_notes = route_biologic_modalities(
            has_lof=True, has_gof=False, has_dn=False, has_ts=False, is_mono=True, is_bi_or_xl=False,
            cds_bp=5484, gates=chd2_gates, up={}, cv={"n_nonsense": 40, "n_splice": 10}, rna={"nmdIsoformCount": 2},
            topo={}, paralogs=[{"gene": "CHD1"}],
        )
        self.assertNotIn("single_aav_gene_addition", chd2_mods)
        self.assertNotIn("epigenetic_activation_crispra_zf", chd2_mods)
        self.assertTrue(any("dosage ceiling" in n.lower() for n in chd2_notes))

        # Control 2: TTR secreted GoF with tolerant LOEUF allows hepatic GalNAc-siRNA and extracellular mAb
        ttr_gates = evaluate_safety_gates(
            "TTR", has_lof=False, has_gof=True, has_dn=False, has_ts=False,
            is_mono=True, is_biallelic_or_hemi=False, is_duplication_entity=False, is_repeat_gene=False,
            p_dn=0.05, gn={"loeuf": 1.05}, co={"pHaplo": 0.31, "pTriplo": 0.2}, gd={"hi": 0, "ts": 0}, reg_ts3={},
        )
        self.assertFalse(ttr_gates["gate2FragileWtReserve"])
        ttr_mods, _ = route_biologic_modalities(
            has_lof=False, has_gof=True, has_dn=False, has_ts=False, is_mono=True, is_bi_or_xl=False,
            cds_bp=441, gates=ttr_gates, up={"is_secreted": 1}, cv={}, rna={},
            topo={"liverHepPct": 0.99}, paralogs=[],
        )
        self.assertIn("hepatic_galnac_sirna_lnp_ko", ttr_mods)
        self.assertIn("extracellular_mab_antagonist_lytac", ttr_mods)
        self.assertTrue(set(ttr_mods) <= BIOLOGIC_CLASS_IDS)

        # Control 3: Fragile WT reserve blocks non-selective knockdown -> routes to allele-selective
        pik_gates = evaluate_safety_gates(
            "PIK3CD", has_lof=False, has_gof=True, has_dn=False, has_ts=False,
            is_mono=True, is_biallelic_or_hemi=False, is_duplication_entity=False, is_repeat_gene=False,
            p_dn=0.04, gn={"loeuf": 0.23}, co={"pHaplo": 0.96, "pTriplo": 0.5}, gd={"hi": 0, "ts": 0}, reg_ts3={},
        )
        self.assertTrue(pik_gates["gate2FragileWtReserve"])
        pik_mods, _ = route_biologic_modalities(
            has_lof=False, has_gof=True, has_dn=False, has_ts=False, is_mono=True, is_bi_or_xl=False,
            cds_bp=3132, gates=pik_gates, up={}, cv={}, rna={}, topo={}, paralogs=[],
        )
        self.assertNotIn("nonselective_knockdown_aso_sirna", pik_mods)
        self.assertIn("allele_selective_or_silence_replace", pik_mods)

        # Control 4: RPE65 biallelic LoF contradicts TANGO upregulation while keeping single-AAV
        rpe_gates = evaluate_safety_gates(
            "RPE65", has_lof=True, has_gof=False, has_dn=False, has_ts=False,
            is_mono=False, is_biallelic_or_hemi=True, is_duplication_entity=False, is_repeat_gene=False,
            p_dn=0.01, gn={"loeuf": 0.8}, co={"pHaplo": 0.2, "pTriplo": 0.2}, gd={"hi": 0, "ts": 0}, reg_ts3={},
        )
        self.assertTrue(rpe_gates["gate3IntactAlleleAbsent"])
        rpe_mods, _ = route_biologic_modalities(
            has_lof=True, has_gof=False, has_dn=False, has_ts=False, is_mono=False, is_bi_or_xl=True,
            cds_bp=1602, gates=rpe_gates, up={}, cv={"n_nonsense": 10}, rna={"nmdIsoformCount": 3},
            topo={"primaryOrg": "Eye_Retina"}, paralogs=[],
        )
        self.assertIn("single_aav_gene_addition", rpe_mods)
        self.assertNotIn("tango_nmd_diversion_aso", rpe_mods)
        self.assertEqual(classify_delivery_tier({}, {"primaryOrg": "Eye_Retina"}), "T3_Intracellular_Eye_Local")

    def test_six_non_collapsed_claims_and_gwas_ledger_guard(self):
        claims = build_six_claims(
            conflict=False, multi_family=False,
            safety_route={"abstain": False, "label": "High-confidence reduced function"},
            gates={"gate1UpperDosageCeiling": True, "gate2FragileWtReserve": False, "gate4DominantNegativeGuard": False},
            delivery_tier="T1a_Secreted_Extracellular",
            topo={"fetalMaxPct": 0.95, "fetalExcess": 0.20, "brainNeuralPct": 0.1, "heartCardioPct": 0.1},
            unoccupied_ot=True,
        )
        self.assertEqual(len(claims), 6)
        self.assertEqual(claims["direction_dosage"]["status"], "unknown")
        self.assertEqual(claims["exposure_delivery"]["status"], "supported")

        self.assertEqual(verify_gwas_ledger(None)["gwasInputsIngested"], 0)
        with self.assertRaises(ValueError):
            verify_gwas_ledger([{"studyId": "bad_incomplete"}])

    def test_competition_modality_umbrella_and_tier_classification(self):
        self.assertEqual(
            classify_ctgov_modality({"briefTitle": "AAV9 gene therapy for CLN7", "interventions": []}),
            "in_vivo_gene_therapy",
        )
        self.assertEqual(
            classify_ctgov_modality({"briefTitle": "Autologous CD34+ HSC lentiviral gene therapy", "interventions": []}),
            "ex_vivo_hsc_gene",
        )
        self.assertEqual(
            classify_ctgov_modality({"briefTitle": "Phase 1/2 antisense oligonucleotide ION373", "interventions": []}),
            "oligo_rna",
        )
        self.assertEqual(_norm_disease_phrase("Mucopolysaccharidosis Type IIIC"), "mucopolysaccharidosis type 3c")
        self.assertIn("mucopolysaccharidosis", GENERIC_DISEASE_TERMS)

        fake_comp = {
            "otByTarget": {
                "RPE65": [{"id": "C1", "name": "VORETIGENE", "type": "Gene", "stage": "APPROVAL", "active": True, "act": [], "diseases": ["MONDO:0008758"]}],
                "ADJGENE": [{"id": "C2", "name": "DRUGX", "type": "Small molecule", "stage": "PHASE_2", "active": True, "act": [], "diseases": ["MONDO:9999999"]}],
            },
            "otByDisease": {
                "MONDO:0000100": [{"id": "C3", "name": "BYPASS", "type": "Antibody", "stage": "PHASE_3", "active": True, "targets": ["OTHER"], "act": []}],
            },
            "curatedByGene": {},
            "ctgovStudies": [
                {
                    "nctId": "NCT04737460", "title": "AAV9-MFSD8 for CLN7", "status": "RECRUITING",
                    "active": True, "stopped": False, "phases": ["PHASE1"], "sponsor": "UTSW",
                    "modality": "in_vivo_gene_therapy", "_search_text": "AAV9-MFSD8 CLN7", "_cond_norm": "cln7 disease",
                }
            ],
            "ctgovByToken": {"MFSD8": [0]},
            "ctgovByCond": {},
            "ctgovByPhrase": {},
            "mondoSynonyms": {},
            "hgncNames": {},
            "epmcPreclinical": {},
        }
        anc = lambda _: set()
        self.assertEqual(assess_stratum_competition("RPE65", "MONDO:0008758", "LCA2", [], {}, anc, fake_comp)["tier"], "occupied_approved_exact")
        self.assertEqual(assess_stratum_competition("MFSD8", "MONDO:0012000", "CLN7", [], {}, anc, fake_comp)["tier"], "occupied_clinical_biologic_exact")
        self.assertEqual(assess_stratum_competition("ADJGENE", "MONDO:0000200", "RareX", [], {}, anc, fake_comp)["tier"], "occupied_target_adjacent_indication")
        self.assertEqual(assess_stratum_competition("PATHGENE", "MONDO:0000100", "RareY", [], {}, anc, fake_comp)["tier"], "occupied_disease_pathway_competitor")
        ws = assess_stratum_competition("CTSF", "MONDO:0014000", "CLN13", [], {}, anc, fake_comp)
        self.assertEqual(ws["tier"], "unverified_white_space")
        self.assertTrue(ws["strictWhiteSpace"])

    def test_mpo_obo_propagation_zygosity_and_64_feature_vector(self):
        self.assertEqual(_classify_zygosity("Rb1<tm1>/Rb1<tm1>"), "hom")
        self.assertEqual(_classify_zygosity("Rb1<tm1>/Rb1<+>"), "het")
        self.assertEqual(_classify_zygosity("Mecp2<tm1>/Y"), "hemi")
        with tempfile.TemporaryDirectory() as tmp:
            obo = Path(tmp) / "mp.obo"
            obo.write_text(
                "[Term]\nid: MP:0002229\nname: neurodegeneration\n\n"
                "[Term]\nid: MP:0000876\nname: Purkinje cell degeneration\nis_a: MP:0002229 ! neurodegeneration\n"
            )
            names, anc = parse_mp_obo(obo)
            self.assertEqual(names["MP:0000876"], "Purkinje cell degeneration")
            self.assertIn("MP:0002229", anc("MP:0000876"))

        vec = build_feature_vector(
            "CSF1R", "MONDO:0009042", "monoallelic_autosomal",
            {}, {}, {"mis_pphen_oe": 0.42}, {}, {}, {}, {}, {},
            {"hasMouseKoData": True, "koHomLethal": True, "koHomPhenoCount": 56, "koHetPhenoCount": 18},
            {"crisprEssentialFrac": 0.05, "alphaMissenseMean": 0.62, "rmcMinOe": 0.31, "rmcMaxChisq": 42.0},
        )
        self.assertEqual(len(vec), len(FEATURE_KEYS))
        self.assertEqual(vec[-9], 1.0)
        self.assertGreater(vec[-8], 2.5)
        self.assertEqual(vec[-6], 0.0)
        self.assertEqual(vec[-5], 0.05)
        self.assertEqual(vec[-4], 0.62)
        self.assertEqual(vec[-3], 0.42)
        self.assertEqual(vec[-2], 0.31)
        self.assertGreater(vec[-1], 3.5)

        claims = build_six_claims(
            conflict=False, multi_family=False,
            safety_route={"abstain": False, "label": "High-confidence reduced function"},
            gates={"gate1UpperDosageCeiling": False, "gate2FragileWtReserve": False, "gate4DominantNegativeGuard": False},
            delivery_tier="T1b_Lysosomal_CrossCorrectable",
            topo={"fetalMaxPct": 0.2, "fetalExcess": 0.0, "brainNeuralPct": 0.1, "heartCardioPct": 0.1},
            unoccupied_ot=True,
            competition={"tier": "unverified_white_space"},
            cross_species={"tgWtOverexpToxicity": True, "tgWtOverexpPhenoCount": 25},
            enriched={
                "orphadata": {"onsetWindow": "adolescent_or_adult", "onsetAges": ["Adult"], "prevalenceClass": "1-9 / 100 000"},
                "hpaPlasmaVerified": True, "hpaBloodMsPgL": 8200000.0,
                "crisprCoreEssential": True, "crisprEssentialFrac": 0.78,
                "mavedbDmsCount": 2,
            },
        )
        self.assertEqual(claims["stage_window"]["status"], "supported")
        self.assertIn("postnatal onset", claims["stage_window"]["note"].lower())
        self.assertEqual(claims["direction_dosage"]["status"], "unknown")
        self.assertIn("overexpression toxicity", claims["direction_dosage"]["note"].lower())
        self.assertIn("crispr core cell-essential", claims["direction_dosage"]["note"].lower())
        self.assertIn("hpa plasma-verified", claims["exposure_delivery"]["note"].lower())
        self.assertIn("mavedb dms", claims["mechanism"]["note"].lower())
        self.assertIn("unverified white space", claims["incremental_value"]["note"].lower())

    def test_enriched_atlases_orphadata_and_complexportal(self):
        self.assertEqual(classify_onset_window(["Adult", "Adolescent"]), "adolescent_or_adult")
        self.assertEqual(classify_onset_window(["Antenatal", "Neonatal"]), "antenatal_or_neonatal")
        self.assertEqual(classify_onset_window(["Childhood"]), "childhood_postnatal")
        orpha = {
            "byOrpha": {
                "ORPHA:100": {"orphaCode": "ORPHA:100", "onsetAges": ["Adult"], "prevalenceClass": "1-9 / 100 000", "prevalenceGeographic": "Europe"},
                "ORPHA:200": {"orphaCode": "ORPHA:200", "onsetAges": ["Antenatal"], "prevalenceClass": "<1 / 1 000 000", "prevalenceGeographic": "Worldwide"},
            },
            "byGene": {
                "CSF1R": [
                    {"orphaCode": "ORPHA:100", "onsetAges": ["Adult"], "prevalenceClass": "1-9 / 100 000"},
                    {"orphaCode": "ORPHA:200", "onsetAges": ["Antenatal"], "prevalenceClass": "<1 / 1 000 000"},
                ]
            },
        }
        # Exact ORPHA match must NOT bleed antenatal onset from a different disorder on the same gene!
        res = resolve_stratum_orphadata("CSF1R", ["ORPHA:100"], orpha)
        self.assertEqual(res["matchTier"], "exact_orpha")
        self.assertEqual(res["onsetWindow"], "adolescent_or_adult")
        self.assertEqual(res["prevalenceClass"], "1-9 / 100 000")

        with tempfile.TemporaryDirectory() as tmp:
            cp_p = Path(tmp) / "cp.tsv"
            cp_p.write_text("#Complex ac\tName\tAlias\tTax\tMembers\nCPX-1\tTest\t-\t9606\tP12345(4)|Q99999(2)\n")
            st = load_complexportal_stoichiometry(cp_p, {"P12345": "GENE_A", "Q99999": "GENE_B"})
            self.assertEqual(st["GENE_A"]["cpMaxSubunitCopy"], 4)
            self.assertEqual(st["GENE_A"]["cpMaxComplexSize"], 6)
            self.assertEqual(st["GENE_B"]["cpHomomerComplexCount"], 1)

    def test_wave2_tm_lysosomal_split_sc_tropism_fda_odd_and_translational_readiness(self):
        # 1. Transmembrane lysosomal protein (SCARB2, 2 TM) MUST be blocked from soluble cross-correctable ERT!
        self.assertEqual(
            classify_delivery_tier({"is_lysosomal": 1, "n_tm": 2}, {"primaryOrg": "Other_Somatic"}),
            "T1b_Lysosomal_Membrane_CellAutonomous",
        )
        self.assertEqual(
            classify_delivery_tier({"is_lysosomal": 1, "n_tm": 0}, {"primaryOrg": "Other_Somatic"}),
            "T1b_Lysosomal_CrossCorrectable",
        )
        tm_gates = evaluate_safety_gates(
            "SCARB2", has_lof=True, has_gof=False, has_dn=False, has_ts=False,
            is_mono=False, is_biallelic_or_hemi=True, is_duplication_entity=False, is_repeat_gene=False,
            p_dn=0.02, gn={"loeuf": 0.68}, co={"pHaplo": 0.38, "pTriplo": 0.54}, gd={"hi": 0, "ts": 0}, reg_ts3={},
        )
        tm_mods, tm_notes = route_biologic_modalities(
            has_lof=True, has_gof=False, has_dn=False, has_ts=False, is_mono=False, is_bi_or_xl=True,
            cds_bp=1437, gates=tm_gates, up={"is_lysosomal": 1, "n_tm": 2, "is_enzyme": 0, "has_signal": 0},
            cv={"n_nonsense": 4, "n_splice": 4}, rna={}, topo={}, paralogs=[],
        )
        self.assertNotIn("lysosomal_ert_bbb_shuttle", tm_mods)
        self.assertTrue(any("transmembrane lysosomal" in n.lower() for n in tm_notes))

        # 2. HPA single-cell tropism promotes microglia-dominant (TYROBP) -> T2b and oligo-dominant (FA2H) -> T4a
        self.assertEqual(
            classify_delivery_tier({}, {"primaryOrg": "Other_Somatic"}, {"scMicrogliaDominant": True}),
            "T2b_Intracellular_Hematopoietic_Microglia",
        )
        self.assertEqual(
            classify_delivery_tier({}, {"primaryOrg": "Other_Somatic"}, {"scOligoDominant": True}),
            "T4a_Intracellular_CNS_HighBarrier",
        )

        # 3. FDA Orphan Drug Designation separates exact vs oncology-adjacent indications
        fda_rows = [
            dict(
                genericName="AAV9-HGSNAT", tradeName="", date="01/16/2019",
                indication="Treatment of Sanfilippo Syndrome IIIC", status="Designated",
                approved=False, withdrawn=False, sponsor="Abeona",
                _norm_prod="aav9 hgsnat", _norm_ind="treatment of sanfilippo syndrome 3c",
            ),
            dict(
                genericName="saposin C nanovesicle", tradeName="", date="04/28/2020",
                indication="Treatment of malignant glioma", status="Designated",
                approved=False, withdrawn=False, sponsor="Bexion",
                _norm_prod="saposin c nanovesicle", _norm_ind="treatment of malignant glioma",
            ),
        ]
        fda_idx = build_fda_orphan_index(fda_rows)
        hgs_match = match_stratum_fda_orphan("HGSNAT", "mucopolysaccharidosis type 3C", [], {}, fda_idx)
        self.assertEqual(hgs_match["activeExactCount"], 1)
        psap_match = match_stratum_fda_orphan("PSAP", "combined PSAP deficiency", [], {}, fda_idx, {"PSAP": {"name": "prosaposin"}})
        self.assertEqual(psap_match["activeExactCount"], 0)

        # 4. Non-collapsed Go-to-GMP translational readiness audit
        tr = compute_translational_readiness(
            gene="CTSF", is_bi_or_xl=True, delivery_tier="T1b_Lysosomal_CrossCorrectable",
            up={"n_tm": 0}, allelic={"nNonsense": 10, "nFrameshift": 3, "nSplice": 3, "nMissense": 3},
            eligible_modalities=["lysosomal_ert_bbb_shuttle"], sc={"scPrimaryBrainCell": "oligodendrocytes"},
            genc={"gencodeCodingIsoforms": 12, "hasManePlusClinical": False},
            tango={"tangoNmdEvents": 0, "tangoChxValidated": False},
            bio={"csfProteomeVerified": True, "olinkAssayAvailable": True, "olinkId": "OID21500", "olinkPctBelowLod": 0.0, "olinkCvPct": 4.8},
            enr={"hpaPlasmaVerified": True}, cs={"koAllPhenoCount": 13},
            comp={"strictWhiteSpace": True, "tier": "unverified_white_space"},
            fda_odd={"activeExactCount": 0, "topExact": []}, patents={"patentHits": 0},
            mouse_id={"mouseProteinIdentityPct": 82.4},
        )
        self.assertEqual(tr["crimStatus"], "high_crim_neg_ada_risk")
        self.assertEqual(tr["biomarkerStatus"], "csf_and_plasma_assay_ready")
        self.assertEqual(tr["isoformStatus"], "verify_brain_dominant_isoform")
        self.assertEqual(tr["stealthCompetitionStatus"], "clear_across_5_registries")

    def test_wave3_commercial_potential_and_rare_to_common_pilot_engine(self):
        # Exact partition invariant: Type A + Type B must partition all 17 biologic classes with zero typos or overlap!
        self.assertEqual(SCALABLE_TYPE_A_MODALITIES | TYPE_B_POC_MODALITIES, BIOLOGIC_CLASS_IDS)
        self.assertEqual(SCALABLE_TYPE_A_MODALITIES & TYPE_B_POC_MODALITIES, frozenset())

        hpo_atlas = dict(
            sevById={
                "HP:0000726": ("profound", 30.0, "Dementia"),
                "HP:0002352": ("severe", 25.0, "Leukoencephalopathy"),
                "HP:0003124": ("moderate", 14.0, "Hypercholesterolemia"),
            },
            hpoaByDiag={
                "OMIM:221820": {"HP:0000726", "HP:0002352"},
                "OMIM:603776": {"HP:0003124"},
            },
            otByEntity={},
        )
        common_gen = dict(
            genes={
                "PCSK9": dict(
                    exwasClinical=[dict(diseaseId="MONDO:0021187", name="hyperlipidemia", score=0.96, dirTrait="protect", oddsRatio=0.54, pExp=-17, cohort="UKB")],
                    l2gClinical=[dict(diseaseId="MONDO:0005068", name="myocardial infarction", l2g=0.95, score=0.95)],
                ),
                "GBA1": dict(
                    exwasClinical=[dict(diseaseId="MONDO:0005180", name="Parkinson disease", score=0.61, dirTrait="risk", oddsRatio=3.2, pExp=-12, cohort="UKB")],
                    l2gClinical=[dict(diseaseId="MONDO:0005180", name="Parkinson disease", l2g=0.86, score=0.86)],
                ),
                "PKD1": dict(
                    exwasClinical=[dict(diseaseId="MONDO:0005300", name="chronic kidney disease", score=1.0, dirTrait="risk", oddsRatio=17.8, pExp=-65, cohort="UKB")],
                    l2gClinical=[],
                ),
                "CONFLICTG": dict(
                    exwasClinical=[dict(diseaseId="MONDO:0004975", name="Alzheimer disease", score=0.70, dirTrait="protect", oddsRatio=0.55, pExp=-9, cohort="UKB")],
                    l2gClinical=[],
                ),
                "TREM2": dict(
                    exwasClinical=[],
                    l2gClinical=[dict(diseaseId="MONDO:0004975", name="Alzheimer disease", l2g=0.95, score=0.95)],
                ),
                "CTSF": dict(
                    exwasClinical=[],
                    l2gClinical=[dict(diseaseId="MONDO:0004979", name="asthma", l2g=0.58, score=0.58)],
                ),
            }
        )

        # 1. CSF1R AD underdiagnosis upside (Orphanet CaseNumber=27 vs Haldane-Kimura ~11k genetic equilibrium)
        csf1r = compute_commercial_and_pilot_potential(
            gene="CSF1R", entity="MONDO:0009042", disease_name="adult-onset leukoencephalopathy with axonal spheroids",
            diagnoses=["OMIM:221820"], ancestors=None, modes=["monoallelic_autosomal"],
            p_lof=0.85, p_gof=0.05, p_dn=0.10,
            eligible_modalities=["ex_vivo_hsc_myeloid_replacement"], delivery_tier="T2b_Intracellular_Hematopoietic_Microglia",
            topo={"brainMicrogliaPct": 0.99}, allelic={"nMissense": 80, "nNmd": 20, "nNmdEscape": 0},
            gn={"lof_mu": 1.28e-6}, enr={"shetPostMean": 0.036, "csfProteomeVerified": True, "orphadata": {"onsetWindow": "adolescent_or_adult", "prevalenceClass": "<1 / 1 000 000", "reportedCases": 27, "orphaGeneCount": 1, "isMultiGeneUmbrella": False}},
            cs={"mpMicrogliaGliosis": True}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertEqual(csf1r["patientPopulation"]["underdiagnosisStatus"], "high_underdiagnosis_upside_ad")
        self.assertIn(csf1r["patientPopulation"]["commercialScaleTier"], ("C1_Blockbuster_Rare", "C2_Commercial_Orphan"))
        self.assertEqual(csf1r["healthSystemBurden"]["burdenArchetype"], "progressive_neurodegeneration_dementia")
        self.assertEqual(csf1r["commercialArchetype"], "A2_Commercial_Orphan_Standalone")

        # 2. CTSF AR confirmed nano-rare + cross-organ asthma GWAS must NOT falsely trigger same-organ neuro pilot!
        ctsf = compute_commercial_and_pilot_potential(
            gene="CTSF", entity="MONDO:0014000", disease_name="neuronal ceroid lipofuscinosis 13",
            diagnoses=["OMIM:221820"], ancestors=None, modes=["biallelic_autosomal"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005,
            eligible_modalities=["lysosomal_ert_bbb_shuttle"], delivery_tier="T1b_Lysosomal_CrossCorrectable",
            topo={"brainNeuralPct": 0.90}, allelic={"nMissense": 3, "nNmd": 13, "nNmdEscape": 0},
            gn={"lof_mu": 8.29e-7}, enr={"shetPostMean": 0.0029, "csfProteomeVerified": True, "orphadata": {"onsetWindow": "adolescent_or_adult", "prevalenceClass": "<1 / 1 000 000", "reportedCases": 25, "orphaGeneCount": 1, "isMultiGeneUmbrella": False}},
            cs={"mpNeurodegen": True}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertEqual(ctsf["patientPopulation"]["underdiagnosisStatus"], "confirmed_nano_rare_ar")
        self.assertFalse(ctsf["commonDiseasePilot"]["hasSameOrganBridge"])
        self.assertEqual(len(ctsf["commonDiseasePilot"]["crossOrganCommonLinks"]), 1)
        self.assertEqual(ctsf["commercialArchetype"], "A4_UltraRare_NonProfit_BGTC_LifeArc")

        # 3. TYROBP AR nano-rare with Reactome partner TREM2 (AD L2G 0.95) -> Type B Mechanistic PoC Pilot & pricing insulated!
        tyrobp = compute_commercial_and_pilot_potential(
            gene="TYROBP", entity="MONDO:0009043", disease_name="Nasu-Hakola disease",
            diagnoses=["OMIM:221820"], ancestors=None, modes=["biallelic_autosomal"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005,
            eligible_modalities=["ex_vivo_hsc_myeloid_replacement"], delivery_tier="T2b_Intracellular_Hematopoietic_Microglia",
            topo={"brainMicrogliaPct": 0.99}, allelic={"nMissense": 0, "nNmd": 10, "nNmdEscape": 0},
            gn={"lof_mu": 3.98e-7}, enr={"shetPostMean": 0.0095, "orphadata": {"onsetWindow": "adolescent_or_adult", "prevalenceClass": "<1 / 1 000 000", "reportedCases": 100, "orphaGeneCount": 2, "isMultiGeneUmbrella": False}},
            cs={"mpMicrogliaGliosis": True}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[{"gene": "TREM2"}],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertEqual(tyrobp["commonDiseasePilot"]["geneticBridgeTier"], "Tier3_Complex_or_Pathway_Partner_Bridge")
        self.assertEqual(tyrobp["commonDiseasePilot"]["pilotArchitecture"], "Type_B_Mechanistic_PoC_Modality_Bridge")
        self.assertEqual(tyrobp["commonDiseasePilot"]["orphanPricingTrap"], "low_modality_switch_insulated")
        self.assertEqual(tyrobp["commercialArchetype"], "A3_UltraRare_Common_Pilot_Play")

        # 4. GBA1 LoF -> Parkinson ExWAS risk (verified concordant upregulate) + Type A scalable BBB-shuttle!
        gba1 = compute_commercial_and_pilot_potential(
            gene="GBA1", entity="MONDO:0018150", disease_name="Gaucher disease",
            diagnoses=["OMIM:221820"], ancestors=None, modes=["biallelic_autosomal"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005,
            eligible_modalities=["lysosomal_ert_bbb_shuttle"], delivery_tier="T1b_Lysosomal_CrossCorrectable",
            topo={"brainNeuralPct": 0.90}, allelic={"nMissense": 100, "nNmd": 50, "nNmdEscape": 0},
            gn={"lof_mu": 1.0e-6}, enr={"shetPostMean": 0.005, "orphadata": {"onsetWindow": "childhood_postnatal", "prevalenceClass": "1-9 / 100 000", "pointPrevalencePer100k": 1.0, "orphaGeneCount": 1, "isMultiGeneUmbrella": False}},
            cs={"mpLysosome": True}, comp={"tier": "occupied_approved_exact"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertEqual(gba1["commonDiseasePilot"]["directionalConcordance"], "verified_concordant_upregulate")
        self.assertEqual(gba1["commonDiseasePilot"]["pilotArchitecture"], "Type_A_Direct_Asset_Expansion")
        self.assertEqual(gba1["healthSystemBurden"]["socUnmetNeedStatus"], "partial_cns_or_modality_gap")

        # 5. PKD1 biobank circularity guard (OR=17.8 with no L2G) & opposite-sign conflict guard
        pkd1 = compute_commercial_and_pilot_potential(
            gene="PKD1", entity="MONDO:0008261", disease_name="autosomal dominant polycystic kidney disease",
            diagnoses=[], ancestors=None, modes=["monoallelic_autosomal"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005,
            eligible_modalities=["tango_nmd_diversion_aso"], delivery_tier="T6_Intracellular_Other_or_Unmapped",
            topo={}, allelic={"nMissense": 10, "nNmd": 100, "nNmdEscape": 0},
            gn={"lof_mu": 1.93e-6}, enr={"shetPostMean": 0.078, "orphadata": {"onsetWindow": "adolescent_or_adult", "prevalenceClass": "1-5 / 10 000", "orphaGeneCount": 2, "isMultiGeneUmbrella": False}},
            cs={}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertTrue(pkd1["commonDiseasePilot"]["biobankCircularityFlag"])

        conflict_g = compute_commercial_and_pilot_potential(
            gene="CONFLICTG", entity="MONDO:0099999", disease_name="rare dementia X",
            diagnoses=["OMIM:221820"], ancestors=None, modes=["monoallelic_autosomal"],
            p_lof=0.95, p_gof=0.02, p_dn=0.03,
            eligible_modalities=["tango_nmd_diversion_aso"], delivery_tier="T4a_Intracellular_CNS_HighBarrier",
            topo={"brainNeuralPct": 0.95}, allelic={"nMissense": 0, "nNmd": 20, "nNmdEscape": 0},
            gn={"lof_mu": 1.0e-6}, enr={"shetPostMean": 0.05, "orphadata": {"onsetWindow": "adolescent_or_adult", "prevalenceClass": "1-9 / 1 000 000", "orphaGeneCount": 1, "isMultiGeneUmbrella": False}},
            cs={"mpNeurodegen": True}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertEqual(conflict_g["commonDiseasePilot"]["directionalConcordance"], "directional_conflict_opposite_sign")
        self.assertFalse(conflict_g["commonDiseasePilot"]["hasSameOrganBridge"])

    def test_phenome_wide_laws_7_to_12_historical_gold_standards_and_traps(self):
        hpo_atlas = dict(
            sevById={
                "HP:0001397": ("severe", 22.0, "Hepatic steatosis"),
                "HP:0001892": ("mild", 10.0, "Abnormal bleeding"),
            },
            hpoaByDiag={"OMIM:200100": {"HP:0001397"}, "OMIM:612416": {"HP:0001892"}},
            otByEntity={},
        )
        common_gen = dict(
            genes={
                "F11": dict(
                    exwasClinical=[dict(diseaseId="MONDO:0005399", name="venous thromboembolism", score=0.35, dirTrait="protect", oddsRatio=0.65, pExp=-8, cohort="BRaVa")],
                    l2gClinical=[dict(diseaseId="EFO:1001976", name="cardioembolic stroke", l2g=0.93, score=0.93)],
                    exwasBiomarker=[], l2gBiomarker=[dict(name="factor XI measurement", l2g=0.92)],
                ),
                "SOST": dict(
                    exwasClinical=[],
                    l2gClinical=[dict(diseaseId="MONDO:0005068", name="myocardial infarction", l2g=0.61, score=0.61)],
                    exwasBiomarker=[], l2gBiomarker=[],
                ),
                "MTTP": dict(
                    exwasClinical=[],
                    l2gClinical=[dict(diseaseId="MONDO:0013209", name="MASLD", l2g=0.59, score=0.59)],
                    exwasBiomarker=[dict(name="serum alanine aminotransferase amount", dirTrait="risk", score=0.40)],
                    l2gBiomarker=[],
                ),
                "NLRP3": dict(
                    exwasClinical=[],
                    l2gClinical=[dict(diseaseId="MONDO:0005010", name="coronary artery disorder", l2g=0.53, score=0.53)],
                    exwasBiomarker=[dict(name="neutrophil count", dirTrait="protect", score=1.0)],
                    l2gBiomarker=[],
                ),
            }
        )

        # Law 7 + 8 clean protective mimetic: F11 -> VTE protect + clean KO mirror + fluid surrogate
        f11 = compute_commercial_and_pilot_potential(
            gene="F11", entity="MONDO:0020587", disease_name="congenital factor XI deficiency",
            diagnoses=["OMIM:612416"], ancestors=None, modes=["biallelic_autosomal"], families=["loss of function"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005,
            eligible_modalities=["extracellular_mab_antagonist_lytac"], delivery_tier="T1a_Secreted_Extracellular",
            topo={}, allelic={"nMissense": 10, "nNmd": 20, "nNmdEscape": 0},
            gn={"loeuf": 1.15, "lof_mu": 1e-6}, enr={"shetPostMean": 0.005, "hpaPlasmaVerified": True, "orphadata": {"onsetWindow": "all_ages"}},
            cs={}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
            gene_all_families={"loss of function"}, gene_lof_severity={"hasLofStratum": True, "maxLofProfound": 0, "maxLofSevere": 1},
        )
        pl_f11 = f11["phenomeLaws"]
        self.assertTrue(pl_f11["law7ProtectiveMimetic"]["hasProtectiveMimeticSignal"])
        self.assertEqual(pl_f11["law8OnTargetSafetyMirror"]["knockdownSafetyMirror"], "clean_human_ko_tolerant")
        self.assertTrue(pl_f11["law12SurrogateAndScreeningPath"]["hasFluidSurrogatePath"])

        # Law 7 + 8 cross-organ liability radar: SOST -> Myocardial infarction black-box warning; MTTP -> ALT elevation; NLRP3 -> neutropenia
        sost = compute_commercial_and_pilot_potential(
            gene="SOST", entity="MONDO:0010001", disease_name="sclerosteosis",
            diagnoses=[], ancestors=None, modes=["biallelic_autosomal"], families=["loss of function"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005, eligible_modalities=["extracellular_mab_antagonist_lytac"],
            delivery_tier="T1a_Secreted_Extracellular", topo={}, allelic={}, gn={"loeuf": 0.9},
            enr={"shetPostMean": 0.01, "orphadata": {"onsetWindow": "childhood_postnatal"}},
            cs={}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertTrue(sost["phenomeLaws"]["law7ProtectiveMimetic"]["isProtectiveExtremePhenotype"])
        self.assertTrue(any("myocardial infarction" in w.lower() for w in sost["phenomeLaws"]["law8OnTargetSafetyMirror"]["crossOrganLiabilityWarnings"]))

        mttp = compute_commercial_and_pilot_potential(
            gene="MTTP", entity="MONDO:0010002", disease_name="abetalipoproteinemia",
            diagnoses=["OMIM:200100"], ancestors=None, modes=["biallelic_autosomal"], families=["loss of function"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005, eligible_modalities=["single_aav_gene_addition"],
            delivery_tier="T2a_Intracellular_Liver", topo={}, allelic={}, gn={"loeuf": 0.40},
            enr={"shetPostMean": 0.09, "orphadata": {"onsetWindow": "infancy_postnatal"}},
            cs={}, comp={"tier": "unverified_white_space"}, pathway_neighbors=[],
            hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
            gene_lof_severity={"hasLofStratum": True, "maxLofProfound": 1, "maxLofSevere": 6},
        )
        self.assertEqual(mttp["phenomeLaws"]["law8OnTargetSafetyMirror"]["knockdownSafetyMirror"], "severe_human_lof_toxicity_ceiling")
        self.assertTrue(any("alanine aminotransferase" in w.lower() for w in mttp["phenomeLaws"]["law8OnTargetSafetyMirror"]["crossOrganLiabilityWarnings"]))

        # Law 10 Chronic-SoC GT adoption trap (F8 Roctavian) & Law 11 dual-mechanism gene trap (SERPINA1 / SCN5A)
        f8 = compute_commercial_and_pilot_potential(
            gene="F8", entity="MONDO:0010602", disease_name="hemophilia A",
            diagnoses=[], ancestors=None, modes=["hemizygous"], families=["loss of function"],
            p_lof=0.99, p_gof=0.005, p_dn=0.005, eligible_modalities=["single_aav_gene_addition"],
            delivery_tier="T2a_Intracellular_Liver", topo={}, allelic={}, gn={"loeuf": 0.3},
            enr={"orphadata": {"onsetWindow": "infancy_postnatal"}}, cs={}, comp={"tier": "occupied_approved_exact"},
            pathway_neighbors=[], hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertTrue(f8["phenomeLaws"]["law10GeneTherapyAdoptionTrap"]["hasAdoptionTrap"])

        serp = compute_commercial_and_pilot_potential(
            gene="SERPINA1", entity="MONDO:0013282", disease_name="alpha 1-antitrypsin deficiency",
            diagnoses=[], ancestors=None, modes=["biallelic_autosomal"], families=["loss of function"],
            p_lof=0.95, p_gof=0.03, p_dn=0.02, eligible_modalities=["hepatic_galnac_sirna_lnp_ko"],
            delivery_tier="T2a_Intracellular_Liver", topo={}, allelic={}, gn={"loeuf": 0.9},
            enr={"orphadata": {"onsetWindow": "adolescent_or_adult"}}, cs={}, comp={"tier": "occupied_clinical_biologic_exact"},
            pathway_neighbors=[], hpo_atlas=hpo_atlas, common_gen=common_gen, cp_partners=[],
        )
        self.assertTrue(serp["phenomeLaws"]["law11DualMechanismGeneTrap"]["sameGeneOppositeMechanisms"])

    def test_whole_genome_protective_knockout_guards_and_modality_routing(self):
        # LD shadow regions: MHC 6p21, chr17q21 inversion, APOE 19q13 (excluding APOE itself)
        self.assertEqual(_ld_shadow_region("VWA7", "6", 31_765_590, 31_777_328), "MHC_6p21")
        self.assertEqual(_ld_shadow_region("ZNF229", "19", 44_417_519, 44_448_578), "APOE_19q13_LD")
        self.assertEqual(_ld_shadow_region("APOE", "19", 44_903_787, 44_909_396), "")

        # Biophysical modality routing: liver-enriched intracellular (CIDEB/GRB14) -> GalNAc-siRNA;
        # adipose-dominant (PLIN1) -> small-mol/PROTAC (not falsely liver); short ECD stub (SIT1 16 aa) -> small-mol
        mod_liv, _, bio_liv, _ = _route_inhibitor_modalities(
            "GRB14", "metabolic_diabetes_obesity", {}, {"gtexLiverTpm": 45.5}, {"hpaTopEnrichedTissue": ""}, {"scHepatocyte": 142.1}
        )
        self.assertEqual(mod_liv, "hepatic_galnac_sirna_or_lnp_crispr")
        self.assertTrue(bio_liv)
        mod_adp, _, bio_adp, _ = _route_inhibitor_modalities(
            "PLIN1", "metabolic_diabetes_obesity", {}, {"gtexLiverTpm": 12.9}, {"hpaTopEnrichedTissue": "adipose tissue: 898.1 nTPM"}, {"scHepatocyte": 81.2}
        )
        self.assertEqual(mod_adp, "small_molecule_or_protac_intracellular")
        self.assertFalse(bio_adp)
        mod_sit, _, _, _ = _route_inhibitor_modalities(
            "SIT1", "immune_inflammation", {"is_plasma_membrane": 1, "ecd_aa": 16}, {}, {"hpaTopEnrichedTissue": "lymphoid tissue: 87.5 nTPM"}, {}
        )
        self.assertEqual(mod_sit, "small_molecule_or_protac_intracellular")

        # End-to-end synthetic scoring: PK1 white space vs cis-assay (GPT) vs RBC HbA1c (PIEZO1) vs CHIP (TET2) vs steatosis trap (TM6SF2)
        pk_in = {
            "ot": {
                "provenance": {"rawSnpGwasSummaryStatsIngested": 0, "scrubbedArtifacts": {"counts": {}}},
                "genes": {
                    "ANGPTL8": {
                        "gene": "ANGPTL8", "ensemblId": "ENSG1", "approvedName": "angiopoietin like 8",
                        "chromosome": "19", "start": 11_237_502, "end": 11_245_478, "targetClass": [],
                        "clinicalProtectHits": [],
                        "surrogateProtectHits": [{"diseaseId": "EFO:0004530", "trait": "Triglycerides (lower)", "domain": "cardiometabolic_lipids", "score": 1.0, "beta": -0.42, "pValueExponent": -42, "ptvSupported": True, "projects": ["REGENERON"]}],
                        "adverseClinicalRiskHits": [], "safetyBiomarkerHits": [], "gwasL2gHits": [], "nearbyStrongerNeighbors": [],
                        "protectiveProjects": ["REGENERON"], "ptvSupported": True,
                    },
                    "GPT": {
                        "gene": "GPT", "ensemblId": "ENSG2", "approvedName": "ALT",
                        "chromosome": "8", "start": 144_500_000, "end": 144_510_000, "targetClass": [],
                        "clinicalProtectHits": [],
                        "surrogateProtectHits": [{"diseaseId": "OBA:2050062", "trait": "Serum ALT (lower)", "domain": "hepatic_masld", "score": 1.0, "beta": -1.2, "pValueExponent": -300, "ptvSupported": True, "projects": ["REGENERON"]}],
                        "adverseClinicalRiskHits": [], "safetyBiomarkerHits": [], "gwasL2gHits": [], "nearbyStrongerNeighbors": [],
                        "protectiveProjects": ["REGENERON"], "ptvSupported": True,
                    },
                    "PIEZO1": {
                        "gene": "PIEZO1", "ensemblId": "ENSG3", "approvedName": "piezo 1",
                        "chromosome": "16", "start": 88_700_000, "end": 88_780_000, "targetClass": [],
                        "clinicalProtectHits": [],
                        "surrogateProtectHits": [{"diseaseId": "EFO:0004541", "trait": "HbA1c (lower)", "domain": "metabolic_diabetes_obesity", "score": 1.0, "beta": -0.5, "pValueExponent": -135, "ptvSupported": True, "projects": ["REGENERON"]}],
                        "adverseClinicalRiskHits": [],
                        "safetyBiomarkerHits": [{"diseaseId": "EFO:0007986", "category": "rbc_turnover", "label": "Reticulocyte count elevated", "score": 1.0, "beta": 0.4, "project": "REGENERON"}],
                        "gwasL2gHits": [], "nearbyStrongerNeighbors": [], "protectiveProjects": ["REGENERON"], "ptvSupported": True,
                    },
                    "TET2": {
                        "gene": "TET2", "ensemblId": "ENSG4", "approvedName": "tet2",
                        "chromosome": "4", "start": 105_000_000, "end": 105_200_000, "targetClass": [],
                        "clinicalProtectHits": [],
                        "surrogateProtectHits": [{"diseaseId": "EFO:0004842", "trait": "Eosinophil count (lower)", "domain": "immune_allergy_asthma", "score": 1.0, "beta": -0.3, "pValueExponent": -57, "ptvSupported": True, "projects": ["REGENERON"]}],
                        "adverseClinicalRiskHits": [], "safetyBiomarkerHits": [], "gwasL2gHits": [], "nearbyStrongerNeighbors": [],
                        "protectiveProjects": ["REGENERON"], "ptvSupported": True,
                    },
                    "TM6SF2": {
                        "gene": "TM6SF2", "ensemblId": "ENSG5", "approvedName": "tm6sf2",
                        "chromosome": "19", "start": 19_263_385, "end": 19_273_406, "targetClass": [],
                        "clinicalProtectHits": [],
                        "surrogateProtectHits": [{"diseaseId": "EFO:0004530", "trait": "Triglycerides (lower)", "domain": "cardiometabolic_lipids", "score": 1.0, "beta": -0.15, "pValueExponent": -18, "ptvSupported": True, "projects": ["REGENERON"]}],
                        "adverseClinicalRiskHits": [], "safetyBiomarkerHits": [],
                        "gwasL2gHits": [{"diseaseId": "MONDO:0005154", "disease": "Liver disorder / MASLD-cirrhosis", "organ": "renal_hepatic", "l2gScore": 0.75, "kind": "clinical_common_disease"}],
                        "nearbyStrongerNeighbors": [], "protectiveProjects": ["REGENERON"], "ptvSupported": True,
                    },
                },
            },
            "ctgov": {"byGene": {}},
        }
        res = build_whole_genome_protective_knockouts(
            pk_in,
            uniprot={"ANGPTL8": {"is_secreted": 1}},
            gnomad={"ANGPTL8": {"loeuf": 1.75}},
            collins={}, gene_dose={}, shet_map={}, crispr_ess={}, mpo={},
            gtex_tpm={"ANGPTL8": {"gtexLiverTpm": 149.8}},
            hpa_sec={"ANGPTL8": {"hpaLiverNtpm": 408.5, "hpaSecretedToBlood": True}},
            hpa_sc={}, bio_assays={}, mouse_id_map={},
            comp={"otByTarget": {}}, epmc_patents={}, gene_all_families={}, gene_lof_severity={},
        )
        by_g = {r["gene"]: r for r in res["genes"]}
        self.assertEqual(by_g["ANGPTL8"]["pkArchetype"], "PK1_WhiteSpace_Clean_Biologic_BenignKO")
        self.assertTrue(by_g["GPT"]["artifacts"]["cisAssayEnzymeArtifact"])
        self.assertTrue(by_g["PIEZO1"]["artifacts"]["rbcTurnoverHba1cArtifact"])
        self.assertTrue(by_g["TET2"]["artifacts"]["chipSomaticArtifact"])
        self.assertEqual(by_g["TM6SF2"]["safetyVerdict"], "Severe_OnTarget_Toxicity_Block")


if __name__ == "__main__":
    unittest.main()
