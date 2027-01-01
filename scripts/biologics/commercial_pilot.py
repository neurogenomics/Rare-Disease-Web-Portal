"""Commercial potential, health-system economic burden, and rare-to-common pilot assessment engine.

Strictly retrospective prioritisation, health-economics, and translational strategy modeling over
locked human reference atlases (Orphadata, gnomAD v4.1 + GeneBayes s_het, HPO phenotype.hpoa +
hpoSeverity.json, Open Targets 26.12 aggregated ExWAS gene burden & fine-mapped GWAS L2G credible
sets, ComplexPortal, and tight Reactome pathway neighbors).

Zero raw SNP-level GWAS summary statistics are ingested; all common-disease genetic evidence is
aggregated target-disease output from Open Targets Platform 26.12 with explicit cohort-omission
disclosures (omitting restricted 23andMe/MVP components per gwas-summary-stats governance).
"""
from __future__ import annotations

import csv
import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

# Developed-market denominator (US ~335M + EU27/UK/EEA ~515M + JP/CA/AU ~185M -> conservative 900M).
DEV_MKT_POP = 900_000_000
DEV_MKT_PER_100K = DEV_MKT_POP / 100_000.0  # 9,000

# Orphanet PrevalenceClass developed-market (900M) patient bands [low, mid, high].
PREVALENCE_CLASS_DEV_MKT: dict[str, tuple[int, int, int]] = {
    ">1 / 1000": (900_000, 1_500_000, 3_000_000),
    "6-9 / 10 000": (540_000, 675_000, 810_000),
    "1-5 / 10 000": (90_000, 225_000, 450_000),
    "1-9 / 100 000": (9_000, 27_000, 81_000),
    "1-9 / 1 000 000": (900, 2_700, 8_100),
    "<1 / 1 000 000": (50, 200, 800),
}

# Peer-reviewed annual health-system + societal economic burden benchmarks per patient (USD/yr),
# anchored to EveryLife Foundation / Lewin Group (Yang et al., Orphanet J Rare Dis 2022; mean direct
# ~$30k, total ~$66k, severe progressive neuro/LSD/leukodystrophy $120k-$350k+), USRDS ESRD (~$100k),
# and Alzheimer's Association 2024 dementia care costs. Explicitly ranges, never drug-price forecasts.
BURDEN_ARCHETYPES: dict[str, dict] = {
    "infantile_fatal_or_icu_metabolic": dict(
        label="Infantile / Neonatal Severe Progressive or Metabolic Crisis",
        perPatientAnnualUsd=(150_000, 240_000, 350_000),
        citation="EveryLife Foundation / Yang et al. (Orphanet J Rare Dis 2022) pediatric/LSD/neuro-metabolic upper stratum",
    ),
    "progressive_neurodegeneration_dementia": dict(
        label="Progressive Neurodegeneration, Dementia or Leukodystrophy",
        perPatientAnnualUsd=(120_000, 195_000, 300_000),
        citation="Yang et al. (2022) neuro-progressive & leukodystrophy cohorts; Alzheimer's Assoc (2024) intensive care",
    ),
    "end_stage_renal_or_heart_failure": dict(
        label="End-Stage Organ Failure (Renal Dialysis / Cardiomyopathy / Heart Failure)",
        perPatientAnnualUsd=(100_000, 155_000, 220_000),
        citation="USRDS Annual Data Report (ESRD/dialysis ~$100k/yr direct) & AHA heart-failure/transplant burden",
    ),
    "severe_hematologic_immune_hepatic": dict(
        label="Severe Hematologic, Immunodeficiency, Pulmonary or Hepatic Failure",
        perPatientAnnualUsd=(90_000, 140_000, 210_000),
        citation="Yang et al. (2022) hematologic/immunologic/respiratory rare disease cohorts",
    ),
    "chronic_disabling_neuro_sensory_msk": dict(
        label="Chronic Disabling Neuromuscular, Refractory Epilepsy or Sensory Loss",
        perPatientAnnualUsd=(45_000, 75_000, 115_000),
        citation="Yang et al. (2022) overall rare disease total mean (~$66k/yr) & severe sensory/motor strata",
    ),
    "moderate_chronic_manageable": dict(
        label="Moderate Chronic / Manageable Systemic or Metabolic Disorder",
        perPatientAnnualUsd=(15_000, 30_000, 55_000),
        citation="Yang et al. (2022) direct medical mean (~$30k/yr) & manageable endocrine/lipid disorders",
    ),
}

# Curated, citation-anchored catalog of high-burden common chronic diseases (GBD 2021 / WHO / AHA /
# IDF / Alzheimer's Assoc) keyed by Open Targets disease ID (MONDO:/EFO:).
# Every entry carries an explicit Payer & Therapeutic-Index Tier (Law 9):
#   - P1_Specialty_HighPrice_Biologic ($30k-$150k+/yr precedent: AD, PD, ALS, MS, IBD, SLE, IPF, wtATTR, HCM, etc.)
#   - P2_Mass_Biologic_CVOT ($3k-$12k/yr precedent: CAD/MI, Dyslipidemia, HF, AFib, VTE, T2D, MASLD, COPD, Asthma, Psoriasis, RA, AMD)
#   - P3_Genericized_PrimaryCare_Wall (<$1k/yr generic SoC: Hypertension, Depression, Migraine, Gout, Osteoporosis, OA, Hypothyroidism)
COMMON_DISEASE_CATALOG: dict[str, dict] = {
    # Nervous system & Neurodegeneration
    "MONDO:0004975": dict(name="Alzheimer disease", organ="neuro_psych", devMktPatientsM=15.0, annualBurdenTier="mega_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "EFO:1001870": dict(name="Late-onset Alzheimer disease", organ="neuro_psych", devMktPatientsM=14.0, annualBurdenTier="mega_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0001627": dict(name="Dementia", organ="neuro_psych", devMktPatientsM=18.0, annualBurdenTier="mega_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005559": dict(name="Neurodegenerative disease", organ="neuro_psych", devMktPatientsM=20.0, annualBurdenTier="mega_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005544": dict(name="Hippocampal sclerosis of aging (LATE-NC)", organ="neuro_psych", devMktPatientsM=4.0, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005180": dict(name="Parkinson disease", organ="neuro_psych", devMktPatientsM=2.8, annualBurdenTier="mega_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0007488": dict(name="Lewy body dementia", organ="neuro_psych", devMktPatientsM=2.0, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005937": dict(name="REM sleep behavior disorder (prodromal synucleinopathy)", organ="neuro_psych", devMktPatientsM=1.5, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0004976": dict(name="Amyotrophic lateral sclerosis (ALS)", organ="neuro_psych", devMktPatientsM=0.06, annualBurdenTier="orphan_high_burden", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0019037": dict(name="Progressive supranuclear palsy (PSP)", organ="neuro_psych", devMktPatientsM=0.06, annualBurdenTier="orphan_high_burden", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005301": dict(name="Multiple sclerosis", organ="neuro_psych", devMktPatientsM=1.5, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005027": dict(name="Epilepsy", organ="neuro_psych", devMktPatientsM=6.0, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0020476": dict(name="Mesial temporal lobe epilepsy with hippocampal sclerosis", organ="neuro_psych", devMktPatientsM=0.8, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005384": dict(name="Focal epilepsy", organ="neuro_psych", devMktPatientsM=3.5, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005098": dict(name="Stroke / cerebrovascular disease", organ="neuro_psych", devMktPatientsM=18.0, annualBurdenTier="mega_cardio_neuro", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:1060198": dict(name="Ischemic stroke", organ="neuro_psych", devMktPatientsM=15.0, annualBurdenTier="mega_cardio_neuro", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "EFO:1001976": dict(name="Cardioembolic stroke", organ="cardio_metabolic", devMktPatientsM=4.5, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005244": dict(name="Peripheral neuropathy", organ="neuro_psych", devMktPatientsM=15.0, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0003620": dict(name="Peripheral nervous system disorder", organ="neuro_psych", devMktPatientsM=15.0, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005090": dict(name="Schizophrenia", organ="neuro_psych", devMktPatientsM=4.5, annualBurdenTier="major_psych", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0004985": dict(name="Bipolar disorder", organ="neuro_psych", devMktPatientsM=9.0, annualBurdenTier="major_psych", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0002009": dict(name="Major depressive disorder", organ="neuro_psych", devMktPatientsM=45.0, annualBurdenTier="mega_psych", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0005277": dict(name="Migraine disorder", organ="neuro_psych", devMktPatientsM=100.0, annualBurdenTier="major_neuro", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0005258": dict(name="Autism spectrum disorder", organ="neuro_psych", devMktPatientsM=8.0, annualBurdenTier="major_neuro", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    # Cardiovascular & Cardiometabolic
    "MONDO:0005010": dict(name="Coronary artery disease", organ="cardio_metabolic", devMktPatientsM=35.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0021661": dict(name="Coronary atherosclerosis", organ="cardio_metabolic", devMktPatientsM=35.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005311": dict(name="Atherosclerosis", organ="cardio_metabolic", devMktPatientsM=45.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005068": dict(name="Myocardial infarction", organ="cardio_metabolic", devMktPatientsM=20.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005399": dict(name="Venous thromboembolism (VTE)", organ="cardio_metabolic", devMktPatientsM=4.0, annualBurdenTier="major_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005252": dict(name="Heart failure", organ="cardio_metabolic", devMktPatientsM=15.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0004994": dict(name="Cardiomyopathy", organ="cardio_metabolic", devMktPatientsM=3.0, annualBurdenTier="major_cardio", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005045": dict(name="Hypertrophic cardiomyopathy", organ="cardio_metabolic", devMktPatientsM=1.8, annualBurdenTier="major_cardio", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0004981": dict(name="Atrial fibrillation", organ="cardio_metabolic", devMktPatientsM=18.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0042981": dict(name="Aortic valve stenosis", organ="cardio_metabolic", devMktPatientsM=4.5, annualBurdenTier="major_cardio", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005044": dict(name="Hypertensive disorder", organ="cardio_metabolic", devMktPatientsM=240.0, annualBurdenTier="mega_cardio", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0001134": dict(name="Essential hypertension", organ="cardio_metabolic", devMktPatientsM=220.0, annualBurdenTier="mega_cardio", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0021187": dict(name="Hyperlipidemia / dyslipidemia", organ="cardio_metabolic", devMktPatientsM=120.0, annualBurdenTier="mega_cardio", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0002525": dict(name="Dyslipidemia / lipid metabolism disorder", organ="cardio_metabolic", devMktPatientsM=120.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005347": dict(name="Hypertriglyceridemia", organ="cardio_metabolic", devMktPatientsM=55.0, annualBurdenTier="mega_cardio", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0019065": dict(name="Amyloidosis (incl. wild-type ATTR cardiomyopathy)", organ="cardio_metabolic", devMktPatientsM=0.5, annualBurdenTier="major_cardio", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005148": dict(name="Type 2 diabetes mellitus", organ="cardio_metabolic", devMktPatientsM=75.0, annualBurdenTier="mega_metabolic", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005015": dict(name="Diabetes mellitus", organ="cardio_metabolic", devMktPatientsM=80.0, annualBurdenTier="mega_metabolic", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0011122": dict(name="Obesity", organ="cardio_metabolic", devMktPatientsM=220.0, annualBurdenTier="mega_metabolic", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "EFO:0000195": dict(name="Metabolic syndrome", organ="cardio_metabolic", devMktPatientsM=150.0, annualBurdenTier="mega_metabolic", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005393": dict(name="Gout", organ="cardio_metabolic", devMktPatientsM=20.0, annualBurdenTier="major_metabolic", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0001741": dict(name="Hyperparathyroidism", organ="cardio_metabolic", devMktPatientsM=1.2, annualBurdenTier="major_metabolic", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005420": dict(name="Hypothyroidism", organ="cardio_metabolic", devMktPatientsM=40.0, annualBurdenTier="major_metabolic", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    # Renal & Hepatobiliary
    "MONDO:0005300": dict(name="Chronic kidney disease (CKD)", organ="renal_hepatic", devMktPatientsM=80.0, annualBurdenTier="mega_renal", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "EFO:0009909": dict(name="Stage 5 chronic kidney disease (ESRD)", organ="renal_hepatic", devMktPatientsM=2.2, annualBurdenTier="mega_renal", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0002462": dict(name="Glomerulonephritis", organ="renal_hepatic", devMktPatientsM=2.5, annualBurdenTier="major_renal", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005154": dict(name="Liver disorder / MASLD-cirrhosis", organ="renal_hepatic", devMktPatientsM=90.0, annualBurdenTier="mega_hepatic", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0013209": dict(name="MASLD / metabolic steatotic liver disease", organ="renal_hepatic", devMktPatientsM=90.0, annualBurdenTier="mega_hepatic", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005388": dict(name="Primary biliary cholangitis", organ="renal_hepatic", devMktPatientsM=0.35, annualBurdenTier="major_hepatic", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0012672": dict(name="Cholelithiasis (gallstones)", organ="renal_hepatic", devMktPatientsM=60.0, annualBurdenTier="major_hepatic", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    # Respiratory
    "MONDO:0005002": dict(name="Chronic obstructive pulmonary disease (COPD)", organ="respiratory", devMktPatientsM=35.0, annualBurdenTier="mega_respiratory", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "EFO:0009910": dict(name="Chronic lung disease", organ="respiratory", devMktPatientsM=40.0, annualBurdenTier="mega_respiratory", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0004979": dict(name="Asthma", organ="respiratory", devMktPatientsM=60.0, annualBurdenTier="mega_respiratory", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0004822": dict(name="Non-CF bronchiectasis", organ="respiratory", devMktPatientsM=1.5, annualBurdenTier="major_respiratory", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005167": dict(name="Idiopathic pulmonary fibrosis", organ="respiratory", devMktPatientsM=0.35, annualBurdenTier="major_respiratory", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    # Immune & Inflammatory
    "MONDO:0005265": dict(name="Inflammatory bowel disease (IBD)", organ="immune_heme", devMktPatientsM=5.0, annualBurdenTier="mega_immune", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005011": dict(name="Crohn disease", organ="immune_heme", devMktPatientsM=2.5, annualBurdenTier="mega_immune", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005101": dict(name="Ulcerative colitis", organ="immune_heme", devMktPatientsM=2.8, annualBurdenTier="mega_immune", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0007915": dict(name="Systemic lupus erythematosus (SLE)", organ="immune_heme", devMktPatientsM=1.0, annualBurdenTier="major_immune", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    "MONDO:0005083": dict(name="Psoriasis", organ="immune_heme", devMktPatientsM=18.0, annualBurdenTier="mega_immune", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0008383": dict(name="Rheumatoid arthritis", organ="immune_heme", devMktPatientsM=6.0, annualBurdenTier="mega_immune", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005306": dict(name="Ankylosing spondylitis", organ="immune_heme", devMktPatientsM=3.0, annualBurdenTier="major_immune", highUnmet=False, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005147": dict(name="Type 1 diabetes mellitus", organ="immune_heme", devMktPatientsM=4.0, annualBurdenTier="mega_immune", highUnmet=True, payerTier="P1_Specialty_HighPrice_Biologic"),
    # Visual, Ear & Musculoskeletal
    "MONDO:0005338": dict(name="Primary open-angle glaucoma", organ="visual_ear", devMktPatientsM=12.0, annualBurdenTier="major_visual", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005041": dict(name="Glaucoma", organ="visual_ear", devMktPatientsM=14.0, annualBurdenTier="major_visual", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "EFO:0001365": dict(name="Age-related macular degeneration (AMD)", organ="visual_ear", devMktPatientsM=15.0, annualBurdenTier="mega_visual", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005150": dict(name="Age-related macular degeneration", organ="visual_ear", devMktPatientsM=15.0, annualBurdenTier="mega_visual", highUnmet=True, payerTier="P2_Mass_Biologic_CVOT"),
    "MONDO:0005178": dict(name="Osteoarthritis", organ="msk", devMktPatientsM=85.0, annualBurdenTier="mega_msk", highUnmet=True, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0005416": dict(name="Knee osteoarthritis", organ="msk", devMktPatientsM=55.0, annualBurdenTier="mega_msk", highUnmet=True, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0006629": dict(name="Hip osteoarthritis", organ="msk", devMktPatientsM=25.0, annualBurdenTier="mega_msk", highUnmet=True, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0005298": dict(name="Osteoporosis", organ="msk", devMktPatientsM=45.0, annualBurdenTier="major_msk", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
    "MONDO:0005322": dict(name="Bone fracture / skeletal fragility", organ="msk", devMktPatientsM=25.0, annualBurdenTier="major_msk", highUnmet=False, payerTier="P3_Genericized_PrimaryCare_Wall"),
}

# One-time irreversible gene therapy / editing modalities vulnerable to the Chronic-SoC Adoption Trap (Law 10: F8/F9 Roctavian/Hemgenix law)
ONE_TIME_GT_MODALITIES: frozenset[str] = frozenset({
    "single_aav_gene_addition",
    "dual_aav_or_nonviral_addition",
    "hepatic_or_secreted_depot_aav_mrna",
    "ex_vivo_hsc_myeloid_replacement",
    "base_or_prime_editing_hotspot",
})

# Canonical single-variant dual-organ opposite-mechanism genes (same pathogenic allele causes toxic polymer GoF
# in one organ and systemic circulating LoF in another; complements automated multi-stratum LoF+GoF census).
CANONICAL_DUAL_ORGAN_OPPOSITE_GENES: dict[str, str] = {
    "SERPINA1": "Z-allele causes hepatic toxic-polymer GoF (cirrhosis) simultaneously with pulmonary circulating AAT LoF (emphysema); hepatic knockdown must be paired with lung augmentation or folding correction.",
}

# Exact 17 BIOLOGIC_CLASS_IDS partitioned into:
# - SCALABLE_TYPE_A_MODALITIES (8 mutation-agnostic modalities directly scalable to 100k-10M+ common patients)
# - TYPE_B_POC_MODALITIES (9 high-intensity or mutation-specific modalities that serve as human PoC pilots)
SCALABLE_TYPE_A_MODALITIES: frozenset[str] = frozenset({
    "recombinant_secreted_protein",
    "lysosomal_ert_bbb_shuttle",
    "extracellular_mab_antagonist_lytac",
    "receptor_agonist_biologic",
    "hepatic_or_secreted_depot_aav_mrna",
    "hepatic_galnac_sirna_lnp_ko",
    "tango_nmd_diversion_aso",
    "nonselective_knockdown_aso_sirna",
})

TYPE_B_POC_MODALITIES: frozenset[str] = frozenset({
    "ex_vivo_hsc_myeloid_replacement",
    "single_aav_gene_addition",
    "dual_aav_or_nonviral_addition",
    "epigenetic_activation_crispra_zf",
    "splice_correcting_aso",
    "allele_selective_or_silence_replace",
    "suppressor_trna_ptc_rescue",
    "base_or_prime_editing_hotspot",
    "paralog_or_pathway_bypass",
})

# Curated well-established genetically stratified common-disease subpopulations (heterozygous carrier or
# common risk-allele bridges verified in peer-reviewed human genetics, used strictly as a transparent flag).
KNOWN_GENETIC_COMMON_SUBPOPS: dict[str, str] = {
    "GBA1": "Heterozygous GBA1 carriers represent ~5-10% of sporadic Parkinson disease & Lewy body dementia (~150k-250k dev-mkt patients).",
    "LRRK2": "LRRK2 G2019S/risk carriers represent ~1-3% of Parkinson disease (~30k-80k dev-mkt patients).",
    "GRN": "GRN heterozygous LoF drives ~5-10% of FTD (~10k-15k dev-mkt); common rs5848 T allele increases AD & LATE-NC risk.",
    "TREM2": "TREM2 R47H/R62H heterozygous variants confer ~2-4x Alzheimer disease risk (~200k-400k dev-mkt AD carriers).",
    "TBK1": "TBK1 haploinsufficiency accounts for ~1-2% of sporadic/familial ALS & FTD (~3k-5k dev-mkt patients).",
    "PCSK9": "PCSK9 GoF causes ADFH; LoF carriers have lifelong ~30-40% lower LDL-C & ~50-88% lower CAD risk across 35M+ ASCVD market.",
    "APOC3": "APOC3 LoF carriers exhibit ~40% lower triglycerides & ~40% lower CAD risk across severe hypertriglyceridemia & ASCVD.",
    "ANGPTL3": "ANGPTL3 LoF lowers LDL-C, triglycerides & CAD risk across HoFH and mixed dyslipidemia.",
    "LDLR": "LDLR HeFH (~1 in 250 = ~3.5M dev-mkt) bridges HoFH directly into broad ASCVD.",
    "TTR": "Hereditary ATTR (~50k global) directly pilots wild-type ATTR cardiac amyloidosis (~300k-500k dev-mkt HFpEF subpopulation).",
    "CFTR": "CFTR heterozygous carriers have elevated risk of non-CF bronchiectasis, COPD & chronic pancreatitis.",
    "SCN1A": "Dravet LoF & common SCN1A GWAS variants directly bridge into focal / mesial temporal lobe epilepsy.",
    "PKD1": "ADPKD (~400k-600k dev-mkt) is the single largest Mendelian driver of ESRD/dialysis (~5-10% of ESRD).",
    "SCARB2": "LIMP-2 (SCARB2) is the obligate lysosomal trafficking receptor for GBA1/GCase, linking to AD (L2G 0.58) & PD.",
    "TYROBP": "DAP12 (TYROBP) is the obligate 1:1 signaling adaptor for TREM2 (AD L2G 0.95) in microglial activation.",
    "PSAP": "Prosaposin (Saposin C) is the obligate lysosomal cofactor activating GBA1/GCase; links to PD/LBD lysosomal biology.",
    "GALC": "GALC variants show L2G links to multiple sclerosis (0.50) and Parkinson disease (0.46) via myelin/lysosomal lipid biology.",
    "APOB": "APOB drives familial hypercholesterolemia & broad atherosclerotic CVD.",
    "LPA": "Elevated Lp(a) (>125 nmol/L) affects ~20% of population (~180M dev-mkt ASCVD & aortic stenosis risk).",
}


def load_hpo_severity_atlas(
    hpo_severity_path: Path,
    hpoa_path: Path,
    ot_hpo_supp_path: Path | None = None,
) -> dict:
    """Load HPO clinical severity scores (17,141 terms) and disease->HPO maps (phenotype.hpoa + OT 26.12)."""
    sev_by_id: dict[str, tuple[str, float, str]] = {}
    if hpo_severity_path.exists():
        for r in json.loads(hpo_severity_path.read_text()):
            hid = r.get("hpo_id")
            if hid:
                sev_by_id[hid] = (
                    str(r.get("severity_class") or "mild"),
                    float(r.get("severity_score") or 0.0),
                    str(r.get("hpo_name") or ""),
                )

    dis_hpos: dict[str, set[str]] = defaultdict(set)
    if hpoa_path.exists():
        with hpoa_path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("#") or line.startswith("database_id"):
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 4:
                    continue
                db_id, _, qual, hpo_id = parts[0], parts[1], parts[2], parts[3]
                if qual == "NOT":
                    continue
                dis_hpos[db_id].add(hpo_id)

    ot_supp: dict[str, list[str]] = {}
    if ot_hpo_supp_path and ot_hpo_supp_path.exists():
        with gzip.open(ot_hpo_supp_path, "rt", encoding="utf-8") as fh:
            ot_supp = (json.load(fh).get("byDisease") or {})

    return dict(sevById=sev_by_id, hpoaByDiag=dict(dis_hpos), otByEntity=ot_supp)


def load_common_disease_genetics(path: Path) -> dict:
    """Load SHA-256-locked Open Targets 26.12 aggregated ExWAS gene-burden & GWAS L2G common-disease extract."""
    if not path.exists():
        return dict(provenance={}, genes={})
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def load_complexportal_partners(cp_path: Path, uniprot_to_gene: dict[str, str]) -> dict[str, list[str]]:
    """Extract tight physical protein-complex partner symbols (complex size 2..15) from EBI ComplexPortal."""
    if not cp_path.exists():
        return {}
    partners: dict[str, set[str]] = defaultdict(set)
    with cp_path.open("r", encoding="utf-8", errors="replace") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            mols = row.get("Identifiers (and stoichiometry) of molecules in complex") or ""
            syms = set()
            for tok in mols.split("|"):
                acc = tok.split("(")[0].split("-")[0].strip()
                if acc in uniprot_to_gene:
                    syms.add(uniprot_to_gene[acc])
            if 2 <= len(syms) <= 15:
                for g in syms:
                    partners[g] |= (syms - {g})
    return {g: sorted(ps) for g, ps in partners.items()}


def _infer_rare_organ_domains(
    disease_name: str,
    hpo_names: list[str],
    delivery_tier: str,
    topo: dict,
    cs: dict,
) -> set[str]:
    """Infer primary affected organ systems from disease name, delivery tier, MPO primary flags & top-10 severe HPOs."""
    # Use disease name + top-10 highest-severity HPOs only (avoids incidental mild HPOs bleeding unrelated organs!)
    name_txt = disease_name.lower()
    txt = (disease_name + " " + " ".join(hpo_names[:10])).lower()
    organs: set[str] = set()
    if (
        delivery_tier in ("T1c_Membrane_ECD_CNS_BBB", "T2b_Intracellular_Hematopoietic_Microglia", "T4a_Intracellular_CNS_HighBarrier")
        or topo.get("brainNeuralPct", 0) >= 0.90
        or topo.get("brainMicrogliaPct", 0) >= 0.90
        or cs.get("mpNeurodegen") or cs.get("mpMicrogliaGliosis") or cs.get("mpMyelin") or cs.get("mpSeizure") or cs.get("mpAtaxia")
        or any(k in txt for k in (
            "dementia", "leukoencephalopathy", "leukodystrophy", "lipofuscinosis", "neurodegenerat",
            "epilep", "seizure", "ataxia", "spastic paraplegia", "encephalopathy", "parkinson",
            "amyotrophic", "motor neuron", "myoclonus", "neuropathy", "brain calcification",
            "intellectual disability", "autism", "dystonia", "chorea", "cerebellar", "microcephaly",
            "sanfilippo", "mucopolysaccharidosis", "mannosidosis", "gaucher", "krabbe", "metachromatic",
            "tay-sachs", "batten", "niemann-pick", "alexander", "nasu-hakola", "kufs", "dravet",
            "frontotemporal", "amyloid neuropathy", "brain abnormalities",
        ))
    ):
        organs.add("neuro_psych")
    if (
        delivery_tier == "T4b_Intracellular_Heart_Muscle"
        or topo.get("heartCardioPct", 0) >= 0.92
        or any(k in name_txt for k in (
            "cardiomyopathy", "arrhythmia", "long qt", "brugada", "heart failure", "aortic",
            "hypercholesterolemia", "hyperlipidemia", "hypertriglyceridemia", "hyperalphalipoproteinemia",
            "atherosclerosis", "amyloid", "hypertension", "diabetes", "lipodystrophy", "obesity", "coronary",
        ))
        or (
            "neuro_psych" not in organs
            and (cs.get("mpCardio") or any(k in txt for k in ("cardiomyopathy", "heart failure", "arrhythmia", "hypercholesterolemia", "hyperlipidemia", "diabetes mellitus")))
        )
    ):
        organs.add("cardio_metabolic")
    if (
        delivery_tier == "T2a_Intracellular_Liver"
        or any(k in name_txt for k in (
            "renal", "kidney", "nephro", "polycystic kidney", "alport", "glomerul", "tubulopathy",
            "hepatic", "liver", "cholestasis", "cirrhosis", "biliary", "urea cycle", "wilson",
            "hyperoxaluria", "porphyria", "amyloid", "hyperuricemic",
        ))
        or ("neuro_psych" not in organs and any(k in txt for k in ("renal failure", "nephrotic", "chronic kidney", "cirrhosis", "liver failure")))
    ):
        organs.add("renal_hepatic")
    if any(k in name_txt for k in (
        "cystic fibrosis", "pulmonary", "lung", "bronchiectasis", "surfactant", "ciliary dyskinesia",
        "emphysema", "antitrypsin", "respiratory", "asthma",
    )):
        organs.add("respiratory")
    if (
        (delivery_tier == "T2b_Intracellular_Hematopoietic_Microglia" and "neuro_psych" not in organs)
        or (topo.get("hematopoieticPct", 0) >= 0.92 and "neuro_psych" not in organs)
        or any(k in name_txt for k in (
            "immunodeficiency", "autoinflammatory", "anemia", "thalassemia", "sickle", "hemophilia",
            "thrombocytopenia", "neutropenia", "lymphoproliferative", "lupus", "colitis", "inflammatory",
            "complement", "angioedema", "hemolytic",
        ))
    ):
        organs.add("immune_heme")
    if (
        delivery_tier == "T3_Intracellular_Eye_Local"
        or any(k in name_txt for k in (
            "retinal", "retinitis", "macular", "blindness", "optic atrophy", "glaucoma", "corneal",
            "cone-rod", "leber", "usher", "amaurosis", "deafness", "hearing loss", "sensorineural",
        ))
    ):
        organs.add("visual_ear")
    if any(k in name_txt for k in (
        "osteogenesis", "skeletal dysplasia", "achondroplasia", "osteopetrosis", "ehlers-danlos",
        "marfan", "collagen", "muscular dystrophy", "myopathy", "arthritis", "chondrodysplasia",
        "epiphyseal", "osteochondroma",
    )):
        organs.add("msk")
    return organs or {"other"}


def _estimate_patient_population(
    orpha: dict,
    gn: dict,
    shet: float | None,
    modes: list[str],
    p_lof: float,
    allelic: dict,
) -> dict:
    """Pillar 1: Dual diagnosed (Orphadata) + genetic carrier-pool (gnomAD lof.mu / GeneBayes s_het) estimate."""
    onset = orpha.get("onsetWindow", "unknown")
    pcls = orpha.get("prevalenceClass") or ""
    pt100k = orpha.get("pointPrevalencePer100k")
    birth100k = orpha.get("birthPrevalencePer100k")
    cases = orpha.get("reportedCases")
    fams = orpha.get("reportedFamilies")
    orpha_genes = int(orpha.get("orphaGeneCount") or 1)
    is_umbrella = bool(orpha.get("isMultiGeneUmbrella"))

    # Survival-duration multiplier converting birth prevalence -> living point prevalence
    birth_to_pt = {
        "antenatal_or_neonatal": 0.15,
        "infancy_postnatal": 0.25,
        "childhood_postnatal": 0.50,
        "adolescent_or_adult": 0.75,
        "all_ages": 0.65,
    }.get(onset, 0.50)

    # Umbrella share guard: if Orphadata prevalence comes from a >=3-gene umbrella (e.g., ALS=40 genes, RP=80 genes),
    # explicitly apportion conservative gene share (1 / max(orpha_genes, 5)) rather than crediting 100% of the umbrella.
    umbrella_div = max(orpha_genes, 5) if is_umbrella else 1.0

    # Guard against Orphanet XML point-prevalence outliers (e.g., HGSNAT MPS IIIC pt=5.0 vs birth=0.07/100k):
    # for any disorder with both point and birth prevalence where point > 4x birth, use birth prevalence instead!
    use_pt = pt100k is not None and not (birth100k is not None and pt100k > 4.0 * birth100k)

    diag_range: tuple[int, int, int] | None = None
    diag_source = "unmapped"
    if use_pt:
        mid = max(10, int(round((pt100k / umbrella_div) * DEV_MKT_PER_100K)))
        diag_range = (max(5, int(round(mid * 0.6))), mid, int(round(mid * 1.5)))
        diag_source = "orphadata_exact_point_prevalence" + ("_umbrella_apportioned" if is_umbrella else "")
    elif birth100k is not None:
        mid = max(10, int(round((birth100k * birth_to_pt / umbrella_div) * DEV_MKT_PER_100K)))
        diag_range = (max(5, int(round(mid * 0.5))), mid, int(round(mid * 1.8)))
        diag_source = "orphadata_birth_prevalence_adjusted" + ("_umbrella_apportioned" if is_umbrella else "")
    elif pcls in PREVALENCE_CLASS_DEV_MKT:
        lo, md, hi = PREVALENCE_CLASS_DEV_MKT[pcls]
        if pcls == "<1 / 1 000 000" and cases:
            # Published worldwide literature cases anchor nano-rare range
            lo = max(10, int(round(cases * 0.5)))
            md = max(25, int(round(cases * 1.5)))
            hi = min(900, max(100, int(round(cases * 5.0))))
            diag_source = "orphadata_sub_million_with_case_count"
        else:
            lo = max(5, int(round(lo / umbrella_div)))
            md = max(10, int(round(md / umbrella_div)))
            hi = max(20, int(round(hi / umbrella_div)))
            diag_source = "orphadata_prevalence_class" + ("_umbrella_apportioned" if is_umbrella else "")
        diag_range = (lo, md, hi)
    elif cases:
        diag_range = (max(10, int(round(cases * 0.5))), max(25, int(round(cases * 1.5))), max(100, int(round(cases * 5.0))))
        diag_source = "orphadata_case_count_only"
    elif fams:
        diag_range = (max(10, fams * 2), max(30, fams * 5), max(100, fams * 15))
        diag_source = "orphadata_family_count_only"

    # Genetic mutation-selection balance equilibrium (Haldane-Kimura using gnomAD v4.1 lof.mu + GeneBayes s_het)
    # Reconcile M1 modes with Orphadata inheritances when M1 mode is 'unspecified' (e.g., CSF1R ALSP, GRN FTD, SLC20A2 PFBC)!
    mset = set(modes or ())
    orpha_inhs = {x.lower() for x in (orpha.get("inheritances") or ())}
    is_mono = bool(mset & {"monoallelic", "monoallelic_autosomal", "monoallelic_X_het", "dosage"})
    is_bi = bool(mset & {"biallelic", "biallelic_autosomal"}) and not is_mono
    is_xl = any("X" in m or m in ("x-linked", "hemizygous") for m in mset) and not is_mono and not is_bi
    if not (is_mono or is_bi or is_xl):
        if any("x-linked" in i for i in orpha_inhs):
            is_xl = True
        elif "autosomal dominant" in orpha_inhs and "autosomal recessive" not in orpha_inhs:
            is_mono = True
        elif "autosomal recessive" in orpha_inhs and "autosomal dominant" not in orpha_inhs:
            is_bi = True
        elif "autosomal dominant" in orpha_inhs and (shet is not None and shet >= 0.015):
            # Mixed AD/AR gene with strong heterozygous constraint (e.g., CSF1R ALSP, GRN FTD, SLC20A2)
            is_mono = True
        else:
            is_bi = True

    lof_mu = gn.get("lof_mu")
    sh = shet if (shet is not None and shet > 0) else 0.05
    genetic_symp_mid: int | None = None
    genetic_lifetime_per100k: float | None = None
    genetic_basis = "unavailable"

    # Fraction of carrier lifespan spent alive & clinically symptomatic (times penetrance)
    active_window_frac = {
        "adolescent_or_adult": 0.18,
        "childhood_postnatal": 0.60,
        "infancy_postnatal": 0.35,
        "antenatal_or_neonatal": 0.15,
        "all_ages": 0.35,
    }.get(onset, 0.30)

    if lof_mu and lof_mu > 0:
        if is_mono and not is_bi:
            # AD equilibrium carrier prevalence 2 * mu / s_het (capped at realistic 200/100k to prevent neutral-gene blowup)
            raw_per100k = min(200.0, (2.0 * lof_mu / max(sh, 0.003)) * 1e5)
            # If predominantly missense (e.g. GoF or kinase-domain DN), pLoF-only is a conservative lower bound
            missense_dominated = (allelic.get("nMissense", 0) > (allelic.get("nNmd", 0) + allelic.get("nNmdEscape", 0)) * 2) and p_lof < 0.65
            genetic_lifetime_per100k = round(raw_per100k, 3)
            genetic_symp_mid = max(50, int(round(raw_per100k * active_window_frac * DEV_MKT_PER_100K)))
            genetic_basis = "ad_haldane_kimura_plof" + ("_missense_lower_bound" if missense_dominated else "")
        elif is_xl and not is_bi:
            raw_per100k = min(100.0, (lof_mu / max(sh, 0.005)) * 0.5 * 1e5)
            genetic_lifetime_per100k = round(raw_per100k, 3)
            genetic_symp_mid = max(20, int(round(raw_per100k * active_window_frac * DEV_MKT_PER_100K)))
            genetic_basis = "xl_haldane_kimura_plof"
        else:
            # AR outbred equilibrium q_AR = min(sqrt(mu / s_hom), mu / max(s_het, 0.001)); prevalence = q_AR^2
            # Include modest 3x missense+consanguinity factor for realistic outbred developed-market expectation
            q_ar = min(math.sqrt(lof_mu / 0.8), lof_mu / max(sh, 0.001))
            raw_per100k = min(50.0, (q_ar ** 2) * 3.0 * 1e5)
            genetic_lifetime_per100k = round(raw_per100k, 5)
            genetic_symp_mid = max(5, int(round(raw_per100k * birth_to_pt * DEV_MKT_PER_100K)))
            genetic_basis = "ar_outbred_equilibrium_no_founder"

    # Reconcile diagnosed vs genetic pool (transparently preserving BOTH and flagging under-diagnosis upside!)
    underdiag_status = "consistent_or_unverified"
    underdiag_ratio: float | None = None
    if diag_range is not None and genetic_symp_mid is not None:
        diag_mid = diag_range[1]
        underdiag_ratio = round(genetic_symp_mid / max(1, diag_mid), 2)
        if (is_mono or is_xl) and not is_bi:
            # Adult/postnatal AD disorders where Orphanet has <1/1M or tiny case count yet mutation-selection predicts >=1,000 patients
            if (pcls in ("<1 / 1 000 000", "", "Unknown") or (cases and cases < 150)) and genetic_symp_mid >= 800 and underdiag_ratio >= 4.0:
                underdiag_status = "high_underdiagnosis_upside_ad"
            elif underdiag_ratio >= 4.0:
                underdiag_status = "moderate_underdiagnosis_upside"
            elif underdiag_ratio <= 0.25:
                underdiag_status = "diagnosed_exceeds_plof_model_founder_or_missense"
            else:
                underdiag_status = "aligned_diagnosed_and_genetic"
        else:
            if diag_mid >= 5 * max(10, genetic_symp_mid):
                underdiag_status = "founder_or_carrier_enriched_ar"
            elif diag_mid < 300 and genetic_symp_mid < 300:
                underdiag_status = "confirmed_nano_rare_ar"
            else:
                underdiag_status = "aligned_diagnosed_and_genetic"
    elif diag_range is None and genetic_symp_mid is not None:
        underdiag_status = "genetic_model_only_unmapped_orphanet"

    # Addressable developed-market patient range [low, mid, high]:
    # - Always anchor to Orphanet when well-powered;
    # - For AD high-underdiagnosis upside (e.g., CSF1R ALSP CaseNumber=27 vs ~11k genetic equilibrium),
    #   expand upper/mid addressable band conservatively (50% diagnostic capture of genetic pool) while showing diagnosed floor!
    if diag_range is not None:
        if underdiag_status == "high_underdiagnosis_upside_ad" and genetic_symp_mid is not None:
            addr_low = diag_range[1]
            addr_mid = max(diag_range[2], int(round(genetic_symp_mid * 0.45)))
            addr_high = max(addr_mid, int(round(genetic_symp_mid * 1.1)))
        else:
            addr_low, addr_mid, addr_high = diag_range
    elif genetic_symp_mid is not None:
        addr_low = max(5, int(round(genetic_symp_mid * 0.35)))
        addr_mid = genetic_symp_mid
        addr_high = max(addr_mid, int(round(genetic_symp_mid * 2.0)))
    else:
        addr_low, addr_mid, addr_high = (50, 200, 800)

    if addr_mid >= 10_000:
        scale_tier = "C1_Blockbuster_Rare"
    elif addr_mid >= 1_000:
        scale_tier = "C2_Commercial_Orphan"
    elif addr_mid >= 100:
        scale_tier = "C3_UltraRare_Specialty"
    else:
        scale_tier = "C4_NanoRare_Academic_or_Pilot"

    return dict(
        devMarketDenominator=DEV_MKT_POP,
        diagnosedSource=diag_source,
        diagnosedDevMktRange=list(diag_range) if diag_range is not None else None,
        orphadataPointPer100k=pt100k,
        orphadataBirthPer100k=birth100k,
        orphadataReportedCases=cases,
        orphadataReportedFamilies=fams,
        isMultiGeneOrphaUmbrella=is_umbrella,
        orphaGeneCount=orpha_genes,
        geneticModelBasis=genetic_basis,
        geneticLifetimePer100k=genetic_lifetime_per100k,
        geneticSymptomaticDevMktMid=genetic_symp_mid,
        underdiagnosisStatus=underdiag_status,
        underdiagnosisRatio=underdiag_ratio,
        addressableDevMktRange=[addr_low, addr_mid, addr_high],
        addressableDevMktMid=addr_mid,
        commercialScaleTier=scale_tier,
    )


def _estimate_health_system_burden(
    disease_name: str,
    entity: str,
    diagnoses: list[str] | set[str],
    hpo_atlas: dict,
    orpha: dict,
    cs: dict,
    comp: dict,
    delivery_tier: str,
    addressable_range: list[int],
) -> tuple[dict, list[str]]:
    """Pillar 2: Empirical HPO severity + clinical cost archetype + NICE HST QALY horizon + SoC unmet-need discount."""
    sev_by_id = hpo_atlas.get("sevById") or {}
    hpoa_by_diag = hpo_atlas.get("hpoaByDiag") or {}
    ot_by_ent = hpo_atlas.get("otByEntity") or {}

    hpos: set[str] = set()
    match_tier = "unmapped"
    for d in (diagnoses or ()):
        if d in hpoa_by_diag:
            hpos |= hpoa_by_diag[d]
    if hpos:
        match_tier = "exact_hpoa"
    elif entity in ot_by_ent:
        hpos |= set(ot_by_ent[entity])
        match_tier = "ot_disease_phenotype"

    scored = [sev_by_id[h] for h in hpos if h in sev_by_id]
    cls_counts = Counter(x[0] for x in scored)
    scores_desc = sorted((x[1] for x in scored), reverse=True)
    hpo_names = [x[2] for x in sorted(scored, key=lambda x: x[1], reverse=True)]
    max_sev = round(scores_desc[0], 2) if scores_desc else None
    top5_sev = round(sum(scores_desc[:5]) / min(5, len(scores_desc)), 2) if scores_desc else None
    n_profound = int(cls_counts.get("profound", 0))
    n_severe = int(cls_counts.get("severe", 0))

    onset = orpha.get("onsetWindow", "unknown")
    txt = (disease_name + " " + " ".join(hpo_names[:40])).lower()

    is_neuro_prog = bool(
        cs.get("mpNeurodegen") or cs.get("mpMyelin") or cs.get("mpMicrogliaGliosis") or cs.get("mpLysosome")
        or any(k in txt for k in (
            "dementia", "leukoencephalopathy", "leukodystrophy", "lipofuscinosis", "neurodegenerat",
            "amyotrophic", "motor neuron", "sanfilippo", "mucopolysaccharidosis", "mannosidosis",
            "krabbe", "metachromatic", "alexander", "nasu-hakola", "kufs", "frontotemporal",
            "huntington", "spinal muscular atrophy", "parkinson", "myoclonus", "ataxia",
        ))
    )
    is_organ_fail = any(k in txt for k in (
        "renal failure", "end stage renal", "chronic kidney", "nephrotic", "polycystic kidney",
        "cardiomyopathy", "heart failure", "dilated cardiomyopathy", "hypertrophic cardiomyopathy",
        "amyloid", "cirrhosis", "liver failure", "pulmonary fibrosis", "cystic fibrosis",
    ))
    is_heme_imm = any(k in txt for k in (
        "severe combined immunodeficiency", "immunodeficiency", "thalassemia", "sickle cell",
        "hemophilia", "aplastic anemia", "bone marrow failure", "lysosomal storage", "urea cycle",
    ))
    is_chronic_disabling = any(k in txt for k in (
        "epilep", "seizure", "spastic paraplegia", "muscular dystrophy", "retinal", "retinitis",
        "blindness", "optic atrophy", "deafness", "neuropathy", "encephalopathy", "intellectual disability",
    ))

    # Select transparent clinical cost archetype
    if onset in ("antenatal_or_neonatal", "infancy_postnatal") and (n_profound >= 2 or (top5_sev or 0) >= 24.0 or is_neuro_prog):
        arch_key = "infantile_fatal_or_icu_metabolic"
    elif is_neuro_prog and (n_profound >= 1 or n_severe >= 5 or (top5_sev or 0) >= 20.0):
        arch_key = "progressive_neurodegeneration_dementia"
    elif is_organ_fail and (n_severe >= 4 or (top5_sev or 0) >= 18.0):
        arch_key = "end_stage_renal_or_heart_failure"
    elif is_heme_imm and (n_severe >= 4 or (top5_sev or 0) >= 18.0):
        arch_key = "severe_hematologic_immune_hepatic"
    elif is_chronic_disabling or n_profound >= 1 or n_severe >= 6 or (top5_sev or 0) >= 19.0:
        arch_key = "chronic_disabling_neuro_sensory_msk"
    else:
        arch_key = "moderate_chronic_manageable"

    arch = BURDEN_ARCHETYPES[arch_key]
    pp_low, pp_mid, pp_high = arch["perPatientAnnualUsd"]

    # NICE HST / ICER QALY-gain horizon tier (combining age of onset + severity)
    if arch_key in ("infantile_fatal_or_icu_metabolic", "progressive_neurodegeneration_dementia") and onset in ("infancy_postnatal", "childhood_postnatal", "antenatal_or_neonatal"):
        qaly_tier = "Q1_HST_Catastrophic_HighQALY"
    elif arch_key in ("progressive_neurodegeneration_dementia", "end_stage_renal_or_heart_failure", "severe_hematologic_immune_hepatic") and (n_profound >= 1 or n_severe >= 6 or (top5_sev or 0) >= 20.0):
        qaly_tier = "Q2_Substantial_Adult_Progressive"
    elif arch_key == "chronic_disabling_neuro_sensory_msk" or (top5_sev or 0) >= 17.0:
        qaly_tier = "Q3_Moderate_Chronic_Disability"
    else:
        qaly_tier = "Q4_Low_Mild_or_Preventive"

    # Aggregate developed-market annual health-system + societal burden ($M/yr)
    agg_low_m = round((addressable_range[0] * pp_low) / 1e6, 2)
    agg_mid_m = round((addressable_range[1] * pp_mid) / 1e6, 2)
    agg_high_m = round((addressable_range[2] * pp_high) / 1e6, 2)

    # Standard-of-Care (SoC) unmet-need discount
    comp_tier = comp.get("tier") or "unverified_white_space"
    has_cns_ert_gap = (
        comp_tier == "occupied_approved_exact"
        and delivery_tier in ("T1b_Lysosomal_CrossCorrectable", "T1b_Lysosomal_Membrane_CellAutonomous", "T4a_Intracellular_CNS_HighBarrier")
        and is_neuro_prog
    )
    if comp_tier == "occupied_approved_exact":
        soc_status = "partial_cns_or_modality_gap" if has_cns_ert_gap else "occupied_high_soc_bar"
        soc_mult = 0.55 if has_cns_ert_gap else 0.25
    elif comp_tier == "occupied_clinical_biologic_exact":
        soc_status = "active_clinical_biologic_race"
        soc_mult = 0.70
    else:
        soc_status = "full_unmet_need"
        soc_mult = 1.0

    unmet_mid_m = round(agg_mid_m * soc_mult, 2)
    return (
        dict(
            hpoMatchTier=match_tier,
            hpoTermCount=len(hpos),
            hpoProfoundCount=n_profound,
            hpoSevereCount=n_severe,
            hpoMaxSeverityScore=max_sev,
            hpoTop5MeanSeverity=top5_sev,
            burdenArchetype=arch_key,
            burdenArchetypeLabel=arch["label"],
            burdenCitation=arch["citation"],
            perPatientAnnualUsdRange=[pp_low, pp_mid, pp_high],
            qalyHorizonTier=qaly_tier,
            aggregateAnnualBurdenUsdM=[agg_low_m, agg_mid_m, agg_high_m],
            aggregateAnnualBurdenMidUsdM=agg_mid_m,
            socUnmetNeedStatus=soc_status,
            socUnmetNeedMultiplier=soc_mult,
            unmetAdjustedBurdenMidUsdM=unmet_mid_m,
        ),
        hpo_names,
    )


def _assess_common_disease_pilot(
    gene: str,
    entity: str,
    diagnoses: list[str] | set[str],
    ancestors: dict[str, set[str]] | None,
    disease_name: str,
    rare_organs: set[str],
    families: list[str] | set[str],
    p_lof: float,
    p_gof: float,
    p_dn: float,
    eligible_modalities: list[str],
    scale_tier: str,
    onset: str,
    enr: dict,
    common_gen: dict,
    cp_partners: list[str],
    pathway_neighbors: list[dict],
) -> dict:
    """Pillar 3: Rare-to-Common Disease Secondary Pilot Assessment applying all 6 generalised pilot criteria."""
    g_data = (common_gen.get("genes") or {}).get(gene) or {}
    self_ids = {entity} | set(diagnoses or ())
    # Note: we exclude exact self disease IDs; broad common parents (like Alzheimer/Parkinson/CKD)
    # are kept so rare-to-common links surface while guarding Mendelian ascertainment separately via biobankCircularityFlag.

    # Merge direct ExWAS + L2G records keyed by catalog common disease ID
    merged: dict[str, dict] = {}
    for ex in (g_data.get("exwasClinical") or []):
        did = ex["diseaseId"]
        if did in self_ids or did not in COMMON_DISEASE_CATALOG:
            continue
        cat = COMMON_DISEASE_CATALOG[did]
        cur = merged.setdefault(did, dict(
            diseaseId=did, name=cat["name"], organ=cat["organ"],
            devMktPatientsM=cat["devMktPatientsM"], highUnmet=cat["highUnmet"],
            payerTier=cat["payerTier"],
            exwasScore=None, exwasDirTrait="", exwasOr=None, exwasPExp=None, exwasCohort="",
            l2g=None, sources=[],
        ))
        cur["exwasScore"] = ex["score"]
        cur["exwasDirTrait"] = ex.get("dirTrait") or ""
        cur["exwasOr"] = ex.get("oddsRatio")
        cur["exwasPExp"] = ex.get("pExp")
        cur["exwasCohort"] = ex.get("cohort") or ""
        if "exwas" not in cur["sources"]:
            cur["sources"].append("exwas")

    for lg in (g_data.get("l2gClinical") or []):
        did = lg["diseaseId"]
        if did in self_ids or did not in COMMON_DISEASE_CATALOG:
            continue
        cat = COMMON_DISEASE_CATALOG[did]
        cur = merged.setdefault(did, dict(
            diseaseId=did, name=cat["name"], organ=cat["organ"],
            devMktPatientsM=cat["devMktPatientsM"], highUnmet=cat["highUnmet"],
            payerTier=cat["payerTier"],
            exwasScore=None, exwasDirTrait="", exwasOr=None, exwasPExp=None, exwasCohort="",
            l2g=None, sources=[],
        ))
        cur["l2g"] = max(cur["l2g"] or 0.0, float(lg["l2g"]))
        if "l2g" not in cur["sources"]:
            cur["sources"].append("l2g")

    # Classify each link: same-organ vs cross-organ, biobank circularity guard, directional concordance
    # Prioritize curated M1 mechanism families (e.g. PCSK9 ADFH is curated 'gain of function' even when
    # ClinVar also holds protective LoF variants); fall back to M2 posteriors when families are absent/mixed.
    fset = set(families or ())
    curated_lof = bool(fset & {"loss of function", "haploinsufficiency"}) and not bool(fset & {"gain of function", "dominant negative", "dosage gain"})
    curated_gof_dn = bool(fset & {"gain of function", "dominant negative", "dosage gain"}) and not bool(fset & {"loss of function", "haploinsufficiency"})
    if curated_lof:
        rare_is_lof, rare_is_gof_or_dn = True, False
    elif curated_gof_dn:
        rare_is_lof, rare_is_gof_or_dn = False, True
    else:
        rare_is_lof = p_lof >= 0.50 and p_lof >= max(p_gof, p_dn)
        rare_is_gof_or_dn = (p_gof + p_dn) >= 0.50 and not rare_is_lof

    same_organ: list[dict] = []
    cross_organ: list[dict] = []
    for rec in merged.values():
        l2g_v = rec["l2g"] or 0.0
        ex_sc = rec["exwasScore"] or 0.0
        ex_or = rec["exwasOr"]
        ex_dir = rec["exwasDirTrait"]

        # Biobank Mendelian-ascertainment guard: extreme ExWAS OR >= 8 with no common-variant L2G >= 0.45
        # often reflects rare Mendelian patients inside UKB receiving an umbrella ICD-10 code (e.g., PKD1 -> CKD).
        biobank_circ = bool(
            ex_sc > 0 and ex_or is not None and ex_or >= 8.0 and ex_dir == "risk" and l2g_v < 0.45
        )
        rec["biobankCircularityRisk"] = biobank_circ

        # Directional concordance check (ExWAS directionOnTarget is ALWAYS 'LoF' in OT 26.12)
        if ex_dir in ("risk", "protect"):
            if rare_is_lof:
                rec["directionStatus"] = "verified_concordant_upregulate" if ex_dir == "risk" else "directional_conflict_opposite_sign"
            elif rare_is_gof_or_dn:
                rec["directionStatus"] = "verified_concordant_knockdown" if ex_dir == "protect" else "directional_conflict_opposite_sign"
            else:
                rec["directionStatus"] = "ambiguous_rare_mechanism"
        else:
            rec["directionStatus"] = "unsigned_l2g_verify_direction"

        # Composite strength rank strictly for ordering links:
        # 1) Non-circularity, 2) Verified directional concordance, 3) High-unmet disease priority, 4) Genetic strength (L2G + ExWAS)!
        rank_key = (
            0 if biobank_circ else 1,
            1 if rec["directionStatus"].startswith("verified_concordant") else (0 if rec["directionStatus"] != "directional_conflict_opposite_sign" else -1),
            1 if rec["highUnmet"] else 0,
            round(l2g_v + (0.65 if ex_sc >= 0.30 else 0.0), 3),
            rec["devMktPatientsM"],
        )
        rec["_rank"] = rank_key
        if rec["organ"] in rare_organs:
            same_organ.append(rec)
        else:
            cross_organ.append(rec)

    same_organ.sort(key=lambda x: x["_rank"], reverse=True)
    cross_organ.sort(key=lambda x: x["_rank"], reverse=True)
    for lst in (same_organ, cross_organ):
        for x in lst:
            x.pop("_rank", None)

    # Quantitative biomarker links (LDL-C, triglycerides, eGFR, MRI, etc.)
    biomarkers = [
        dict(name=b["name"], source="exwas", score=b["score"], dirTrait=b.get("dirTrait", ""))
        for b in (g_data.get("exwasBiomarker") or [])[:4]
    ] + [
        dict(name=b["name"], source="l2g", l2g=b["l2g"])
        for b in (g_data.get("l2gBiomarker") or [])[:4]
    ]

    # Indirect physical-complex (ComplexPortal) or tight Reactome pathway partner bridge
    # (Strictly separated from direct gene-level evidence; catches TYROBP <-> TREM2 [AD L2G 0.95] & PSAP <-> GBA1 [PD L2G 0.86]!)
    partner_links: list[dict] = []
    partner_pool: list[tuple[str, str]] = [(p, "ComplexPortal_physical_complex") for p in (cp_partners or ())]
    seen_p = set(cp_partners or ())
    for n in (pathway_neighbors or ()):
        pg = n.get("gene")
        if pg and pg != gene and pg not in seen_p:
            seen_p.add(pg)
            partner_pool.append((pg, "Reactome_tight_pathway"))

    for pg, psrc in partner_pool:
        pdata = (common_gen.get("genes") or {}).get(pg) or {}
        for lg in (pdata.get("l2gClinical") or []):
            did = lg["diseaseId"]
            if did in COMMON_DISEASE_CATALOG and float(lg["l2g"]) >= 0.70:
                cat = COMMON_DISEASE_CATALOG[did]
                if cat["organ"] in rare_organs:
                    partner_links.append(dict(
                        partnerGene=pg, partnerSource=psrc,
                        diseaseId=did, name=cat["name"], organ=cat["organ"],
                        devMktPatientsM=cat["devMktPatientsM"], l2g=float(lg["l2g"]),
                    ))
        for ex in (pdata.get("exwasClinical") or []):
            did = ex["diseaseId"]
            if did in COMMON_DISEASE_CATALOG and float(ex["score"]) >= 0.50 and ex.get("dirTrait"):
                cat = COMMON_DISEASE_CATALOG[did]
                if cat["organ"] in rare_organs:
                    partner_links.append(dict(
                        partnerGene=pg, partnerSource=psrc,
                        diseaseId=did, name=cat["name"], organ=cat["organ"],
                        devMktPatientsM=cat["devMktPatientsM"], exwasScore=float(ex["score"]),
                        exwasDirTrait=ex["dirTrait"],
                    ))
    # Dedup partner links by (partnerGene, diseaseId) keeping strongest
    dedup_p: dict[tuple[str, str], dict] = {}
    for pl in partner_links:
        k = (pl["partnerGene"], pl["diseaseId"])
        score_v = pl.get("l2g") or pl.get("exwasScore") or 0.0
        if k not in dedup_p or score_v > (dedup_p[k].get("l2g") or dedup_p[k].get("exwasScore") or 0.0):
            dedup_p[k] = pl
    partner_links_sorted = sorted(
        dedup_p.values(),
        key=lambda x: (1 if x["partnerSource"] == "ComplexPortal_physical_complex" else 0, x.get("l2g") or x.get("exwasScore") or 0.0),
        reverse=True,
    )[:5]

    # Determine overall genetic bridge tier & lead common disease
    strong_same = [x for x in same_organ if not x["biobankCircularityRisk"] and ((x["l2g"] or 0) >= 0.45 or (x["exwasScore"] or 0) >= 0.35)]
    mod_same = [x for x in same_organ if (x["l2g"] or 0) >= 0.20 or (x["exwasScore"] or 0) >= 0.25]
    lead_same = strong_same[0] if strong_same else (mod_same[0] if mod_same else None)

    has_direct_strong = bool(strong_same)
    has_direct_mod = bool(mod_same)
    has_partner_strong = bool(partner_links_sorted)

    if lead_same and "exwas" in lead_same["sources"] and "l2g" in lead_same["sources"] and not lead_same["biobankCircularityRisk"]:
        bridge_tier = "Tier1_Direct_ExWAS_and_L2G"
    elif has_direct_strong:
        bridge_tier = "Tier1_Direct_Strong_Common_Link" if (lead_same.get("l2g") or 0) >= 0.65 or lead_same["directionStatus"].startswith("verified_concordant") else "Tier2_Direct_Moderate_Common_Link"
    elif has_direct_mod:
        bridge_tier = "Tier2_Direct_Biobank_or_Moderate_Link"
    elif has_partner_strong:
        bridge_tier = "Tier3_Complex_or_Pathway_Partner_Bridge"
    else:
        bridge_tier = "None_in_Public_OT_26_12"

    # Lead directional concordance across same-organ links
    if lead_same:
        dir_status = lead_same["directionStatus"]
        biobank_flag = lead_same["biobankCircularityRisk"]
    elif has_partner_strong:
        dir_status = "indirect_partner_verify_epistasis"
        biobank_flag = False
    else:
        dir_status = "no_common_link"
        biobank_flag = False

    # Criterion 3: Modality Scalability Bridge (Type A Direct Asset Expansion vs Type B Mechanistic PoC Modality Switch)
    mods_set = set(eligible_modalities or ())
    has_scalable_mod = bool(mods_set & SCALABLE_TYPE_A_MODALITIES)
    has_poc_mod = bool(mods_set & TYPE_B_POC_MODALITIES)
    has_any_bridge = bridge_tier != "None_in_Public_OT_26_12" and dir_status != "directional_conflict_opposite_sign"

    if not has_any_bridge:
        pilot_arch = "Rare_Standalone_Only"
        pilot_arch_note = "No verified same-organ common-disease genetic bridge in public OT 26.12 (restricted 23andMe/MVP cohorts omitted; absence is not proof of no shared biology)."
    elif has_scalable_mod:
        pilot_arch = "Type_A_Direct_Asset_Expansion"
        scalable_list = sorted(mods_set & SCALABLE_TYPE_A_MODALITIES)[:3]
        pilot_arch_note = f"Scalable rare modality ({', '.join(scalable_list)}) can expand directly into common disease (manage orphan pricing floor via distinct SKU/subpopulation ladder)."
    elif has_poc_mod:
        pilot_arch = "Type_B_Mechanistic_PoC_Modality_Bridge"
        poc_list = sorted(mods_set & TYPE_B_POC_MODALITIES)[:3]
        pilot_arch_note = f"High-intensity rare modality ({', '.join(poc_list)}) is non-scalable to millions, but validates human causal biology & CSF/MRI biomarkers in 15-30 rare patients to de-risk a scalable sister modality (small molecule / BBB-shuttle / LNP)."
    else:
        pilot_arch = "Type_B_Mechanistic_PoC_Modality_Bridge"
        pilot_arch_note = "No direct scalable biologic cleared all safety gates; rare cohort functions as human causal biology & biomarker PoC."

    # Criterion 4: Pilot Speed & Signal-to-Noise Advantage
    has_biomarker = bool(enr.get("csfProteomeVerified") or enr.get("olinkAssayAvailable") or enr.get("hpaPlasmaVerified"))
    if onset in ("adolescent_or_adult", "childhood_postnatal") and has_biomarker:
        pilot_speed = "high_speed_biomarker_pilot"
        pilot_speed_note = "Postnatal progressive window with verified CSF/Olink/plasma target-engagement assay enables 18-36 mo PoC readout in 15-40 rare patients."
    elif onset in ("adolescent_or_adult", "childhood_postnatal", "all_ages"):
        pilot_speed = "moderate_pilot_speed"
        pilot_speed_note = "Postnatal progression suitable for rare PoC, though target-engagement CSF/plasma assay verification or natural-history kinetics need locking."
    elif onset in ("antenatal_or_neonatal", "infancy_postnatal"):
        pilot_speed = "low_pilot_speed_early_structural"
        pilot_speed_note = "Antenatal/infantile developmental onset may poorly mirror late-life common-disease pathophysiology and requires early/newborn intervention."
    else:
        pilot_speed = "unmapped_kinetics"
        pilot_speed_note = "Onset window unmapped in Orphadata; natural-history kinetics require clinical registry audit."

    # Criterion 5: Orphan Pricing-Floor / Cannibalization Risk
    if pilot_arch == "Type_A_Direct_Asset_Expansion":
        if scale_tier in ("C3_UltraRare_Specialty", "C4_NanoRare_Academic_or_Pilot"):
            pricing_trap = "high_pricing_anchor_conflict"
            pricing_note = "Ultra/nano-rare orphan launch ($300k-$2M anchor) clashes directly with common-disease reimbursement ($5k-$30k/yr); requires distinct brand/dose SKU, indication-based contracting, or running rare as unpriced Phase 1b/2a PoC before commercializing in common disease."
        else:
            pricing_trap = "moderate_commercial_ladder_manageable"
            pricing_note = "C1/C2 rare cohort supports staged 3-step ladder (Rare -> Genetically Stratified Common Subpopulation -> Broad Common) with manageable rebate/SKU architecture."
    elif pilot_arch == "Type_B_Mechanistic_PoC_Modality_Bridge":
        pricing_trap = "low_modality_switch_insulated"
        pricing_note = "Modality switch (e.g. rare HSC-GT/AAV -> common small molecule/mAb/LNP) separates products completely, eliminating orphan pricing-floor cannibalization."
    else:
        pricing_trap = "not_applicable_rare_standalone"
        pricing_note = "No common-disease expansion currently bridged; standard orphan/HST pricing applies."

    # Criterion 6: Genetically Stratified Common Subpopulation Bridge
    subpop_note = KNOWN_GENETIC_COMMON_SUBPOPS.get(gene, "")
    if not subpop_note and lead_same and "exwas" in lead_same["sources"] and not lead_same["biobankCircularityRisk"]:
        subpop_note = f"ExWAS rare-variant burden in {lead_same['name']} ({lead_same['exwasCohort']}) indicates a genetically definable carrier subpopulation bridge."

    # Target common-disease patient scale (millions, developed markets) & payer tier
    lead_common_name = lead_same["name"] if lead_same else (partner_links_sorted[0]["name"] if partner_links_sorted else "")
    lead_common_patients_m = lead_same["devMktPatientsM"] if lead_same else (partner_links_sorted[0]["devMktPatientsM"] if partner_links_sorted else 0.0)
    lead_common_id = lead_same["diseaseId"] if lead_same else (partner_links_sorted[0]["diseaseId"] if partner_links_sorted else "")
    lead_payer_tier = COMMON_DISEASE_CATALOG.get(lead_common_id, {}).get("payerTier", "") if lead_common_id else ""

    return dict(
        geneticBridgeTier=bridge_tier,
        hasSameOrganBridge=has_any_bridge,
        leadCommonDisease=lead_common_name,
        leadCommonDevMktPatientsM=lead_common_patients_m,
        leadCommonPayerTier=lead_payer_tier,
        directionalConcordance=dir_status,
        biobankCircularityFlag=biobank_flag,
        pilotArchitecture=pilot_arch,
        pilotArchitectureNote=pilot_arch_note,
        pilotSpeedAdvantage=pilot_speed,
        pilotSpeedNote=pilot_speed_note,
        orphanPricingTrap=pricing_trap,
        orphanPricingNote=pricing_note,
        commonSubpopulationBridge=subpop_note,
        sameOrganCommonLinks=same_organ[:5],
        crossOrganCommonLinks=cross_organ[:4],
        complexOrPathwayPartnerLinks=partner_links_sorted,
        quantitativeBiomarkerLinks=biomarkers[:5],
        publicReleaseCaveat="Public OT 26.12 aggregate L2G + ExWAS omits restricted 23andMe/MVP cohorts; null or low L2G does not exclude shared biology.",
    )


def _compute_phenome_laws(
    *,
    gene: str,
    disease_name: str,
    modes: list[str],
    families: list[str] | set[str],
    eligible_modalities: list[str],
    gn: dict,
    enr: dict,
    cs: dict,
    comp: dict,
    pop: dict,
    burden: dict,
    pilot: dict,
    common_gen: dict,
    gene_all_families: set[str] | None,
    gene_lof_severity: dict | None,
) -> dict:
    """Compute Generalised Phenome-Wide Translational Laws 7-12 derived from 25+ historical successes & traps."""
    g_data = (common_gen.get("genes") or {}).get(gene) or {}
    orpha = enr.get("orphadata") or {}

    # ── Law 8: Mendelian On-Target Pharmacology Safety Mirror & Cross-Organ Pleiotropy Liability Radar ──
    loeuf = gn.get("loeuf")
    shet = enr.get("shetPostMean")
    crispr_core = bool(enr.get("crisprCoreEssential"))
    ko_lethal = bool(cs.get("koHomLethal"))
    lof_prof = int((gene_lof_severity or {}).get("maxLofProfound", burden.get("hpoProfoundCount", 0)))
    lof_sev = int((gene_lof_severity or {}).get("maxLofSevere", burden.get("hpoSevereCount", 0)))
    lof_has_mendelian = bool((gene_lof_severity or {}).get("hasLofStratum", bool(set(families or ()) & {"loss of function", "haploinsufficiency"})))

    if (
        (loeuf is not None and loeuf < 0.55)
        or (shet is not None and shet >= 0.08)
        or crispr_core
        or (lof_has_mendelian and (lof_prof >= 1 or lof_sev >= 6))
    ):
        kd_mirror = "severe_human_lof_toxicity_ceiling"
        kd_mirror_note = (
            f"Human LoF safety mirror warns of high on-target knockdown ceiling "
            f"(LOEUF={loeuf}, s_het={shet}, Mendelian LoF profound/severe HPOs={lof_prof}/{lof_sev}, CRISPR_core={crispr_core})."
        )
    elif (
        (loeuf is not None and loeuf >= 0.80)
        and (shet is None or shet < 0.03)
        and not crispr_core
        and (not lof_has_mendelian or (lof_prof == 0 and lof_sev <= 2))
    ):
        kd_mirror = "clean_human_ko_tolerant"
        kd_mirror_note = (
            f"Human LoF safety mirror supports broad knockdown tolerance "
            f"(LOEUF={loeuf}, s_het={shet}, Mendelian LoF profound/severe HPOs={lof_prof}/{lof_sev}, non-essential CRISPR)."
        )
    else:
        kd_mirror = "moderate_on_target_monitoring"
        kd_mirror_note = (
            f"Moderate human LoF safety mirror (LOEUF={loeuf}, s_het={shet}, LoF profound/severe HPOs={lof_prof}/{lof_sev}, "
            f"mouse Hom-KO lethal={ko_lethal}); monitor dose-dependent organ-specific on-target liabilities."
        )

    # Cross-organ pleiotropic GWAS & biomarker on-target safety radar (catches SOST->MI, MTTP->ALT/MASLD, NLRP3->neutropenia, ABCG5/8->sitosterolemia)
    liability_warnings: list[str] = []
    for cl in (pilot.get("crossOrganCommonLinks") or []):
        l2g_v = cl.get("l2g") or 0.0
        ex_v = cl.get("exwasScore") or 0.0
        if l2g_v >= 0.55 or ex_v >= 0.40:
            ev_txt = f"L2G={l2g_v}" if l2g_v else f"ExWAS={ex_v} {cl.get('exwasDirTrait', '')}".strip()
            liability_warnings.append(f"Off-organ common liability: {cl['name']} ({ev_txt})")
    for eb in (g_data.get("exwasBiomarker") or []):
        bnm = (eb.get("name") or "").lower()
        bdir = eb.get("dirTrait") or ""
        if any(k in bnm for k in ("alanine aminotransferase", "aspartate aminotransferase", "bilirubin", "liver")) and bdir == "risk":
            liability_warnings.append(f"ExWAS hepatic enzyme elevation on LoF: {eb['name']} (score={eb['score']})")
        elif any(k in bnm for k in ("neutrophil", "leukocyte", "platelet")) and bdir == "protect" and eb.get("score", 0) >= 0.50:
            liability_warnings.append(f"ExWAS cytopenia/immune-suppression signal on LoF: {eb['name']} drops (score={eb['score']})")
    liability_warnings = liability_warnings[:4]

    # ── Law 7: Protective-Mimetic ('Inverse') Rare-to-Common Opportunity (SOST / PCSK9 / APOC3 / F11 / SLC22A12 law) ──
    prot_targets: list[dict] = []
    for ex in (g_data.get("exwasClinical") or []):
        if ex.get("dirTrait") == "protect" and float(ex.get("score") or 0.0) >= 0.25:
            did = ex["diseaseId"]
            cat = COMMON_DISEASE_CATALOG.get(did)
            prot_targets.append(dict(
                diseaseId=did,
                name=(cat["name"] if cat else ex["name"]),
                score=float(ex["score"]),
                oddsRatio=ex.get("oddsRatio"),
                pExp=ex.get("pExp"),
                cohort=ex.get("cohort") or "",
                payerTier=(cat["payerTier"] if cat else "Unclassified"),
            ))
    # Also detect canonical protective bone/lipid/pain Mendelian mimicry when rare phenotype is a benign/high-mass extreme
    dlow = disease_name.lower()
    is_protective_extreme_pheno = any(k in dlow for k in (
        "sclerosteosis", "van buchem", "high bone mass", "hypouricemia", "hypocholesterolemia",
        "hyperalphalipoproteinemia", "factor xi deficiency", "insensitivity to pain", "hereditary persistence of fetal hemoglobin",
    ))
    has_prot_signal = bool(prot_targets) or is_protective_extreme_pheno
    if has_prot_signal:
        if kd_mirror == "severe_human_lof_toxicity_ceiling":
            prot_verdict = "caution_mendelian_lof_toxicity_mirror"
        elif liability_warnings:
            prot_verdict = "protective_mimetic_with_pleiotropic_warning"
        else:
            prot_verdict = "clean_human_protective_knockout_mimetic"
    else:
        prot_verdict = "none_detected_in_public_ot_26_12"

    # ── Law 9: Payer Tier & Therapeutic-Index Compression (Alexion C5 P1 vs CANTOS NLRP3 P3 wall) ──
    lead_payer = pilot.get("leadCommonPayerTier") or ""
    pilot_arch = pilot.get("pilotArchitecture") or "Rare_Standalone_Only"
    if not pilot.get("hasSameOrganBridge"):
        ti_status = "rare_standalone_orphan_pricing"
        ti_note = "No bridged common indication; reimbursed under orphan/HST benefit-risk and pricing frameworks."
    elif lead_payer == "P1_Specialty_HighPrice_Biologic":
        ti_status = "smooth_specialty_to_specialty"
        ti_note = f"Specialty-to-specialty expansion into {pilot.get('leadCommonDisease')} (P1 $30k-$150k/yr biologic precedent; Alexion C5 / GBA1-PD / TBK1-ALS model)."
    elif lead_payer == "P2_Mass_Biologic_CVOT":
        ti_status = "mass_biologic_cvot_and_sku_required"
        ti_note = f"Mass-biologic cardiometabolic/organ expansion into {pilot.get('leadCommonDisease')} (P2 $3k-$12k/yr precedent; requires outcomes trial, clean safety mirror, and SKU/price architecture)."
    else:
        ti_status = "severe_primary_care_ti_compression"
        ti_note = f"Genericized primary-care wall in {pilot.get('leadCommonDisease') or 'linked common trait'} (P3 <$1k/yr generic SoC; high therapeutic-index compression & CANTOS-style reimbursement risk unless refractory subpopulation)."

    # ── Law 10: Chronic-SoC Gene-Therapy Adoption Trap (F8/F9 Roctavian & Hemgenix law) ──
    mods_set = set(eligible_modalities or ())
    active_bio = set(comp.get("activeBiologicModalities") or ())
    has_onetime_gt = bool(mods_set & ONE_TIME_GT_MODALITIES) or bool(active_bio & {"in_vivo_gene_therapy", "ex_vivo_hsc_gene", "gene_editing"})
    soc_status = burden.get("socUnmetNeedStatus") or "full_unmet_need"
    if soc_status == "occupied_high_soc_bar" and has_onetime_gt:
        gt_adopt = "high_chronic_soc_adoption_trap"
        gt_adopt_note = "Approved convenient/effective chronic SoC already treats primary organ; irreversible one-time gene therapy faces severe Hemophilia-A (Roctavian)-style adoption headwinds."
    elif soc_status == "partial_cns_or_modality_gap" and has_onetime_gt:
        gt_adopt = "differentiated_cns_or_organ_gap_window"
        gt_adopt_note = "Approved systemic SoC leaves a residual CNS/organ gap; one-time CNS-penetrant biologic can achieve rapid adoption if durable."
    elif has_onetime_gt:
        gt_adopt = "clear_unmet_gt_adoption_window"
        gt_adopt_note = "No approved primary-organ SoC blocks one-time genetic medicine adoption (SMA/MLD/LCA2 archetype)."
    else:
        gt_adopt = "not_applicable_chronic_or_non_gt"
        gt_adopt_note = "Primary routed modalities are chronic/repeatable biologics rather than irreversible one-time gene therapy."

    # ── Law 11: Same-Gene Opposite-Mechanism / Multi-Organ Dual-Direction Trap (SERPINA1 / SCN5A / LRP5 law) ──
    all_f = set(gene_all_families or set(families or ()))
    has_dual_fams = bool(all_f & {"loss of function", "haploinsufficiency"}) and bool(all_f & {"gain of function", "dominant negative", "dosage gain"})
    canon_dual_note = CANONICAL_DUAL_ORGAN_OPPOSITE_GENES.get(gene, "")
    is_dual_mech_trap = has_dual_fams or bool(canon_dual_note)
    if canon_dual_note:
        dual_note = canon_dual_note
    elif has_dual_fams:
        dual_note = f"Gene {gene} causes BOTH LoF and GoF/DN Mendelian syndromes ({', '.join(sorted(all_f))}); systemic dosage shifts risk inducing the opposite-direction pathology (require allele/organ selectivity)."
    else:
        dual_note = "Single predominant curated mechanism direction across Mendelian strata."

    # ── Law 12: Surrogate Biomarker Accelerated-Approval & Pre-Symptomatic Screening Path (SOD1 / SMN1 / APP law) ──
    fluid_sources = []
    if enr.get("csfProteomeVerified"):
        fluid_sources.append("Yang_CSF")
    if enr.get("olinkAssayAvailable"):
        fluid_sources.append("Olink_3072")
    if enr.get("hpaPlasmaVerified"):
        fluid_sources.append("HPA_Plasma")
    if pilot.get("quantitativeBiomarkerLinks"):
        fluid_sources.append("OT2612_QuantBiomarker")
    has_fluid_surrogate = bool(fluid_sources)

    mset = set(modes or ())
    inhs_l = {x.lower() for x in (orpha.get("inheritances") or ())}
    is_ad = bool(mset & {"monoallelic", "monoallelic_autosomal", "dosage"}) or ("autosomal dominant" in inhs_l and "autosomal recessive" not in inhs_l)
    onset = orpha.get("onsetWindow", "unknown")
    qaly = burden.get("qalyHorizonTier", "")

    if is_ad and onset in ("adolescent_or_adult", "childhood_postnatal", "all_ages"):
        screen_path = "ad_family_cascade_presymptomatic"
        screen_note = "Autosomal dominant cascade screening enables presymptomatic carrier enrollment prior to irreversible organ loss (SOD1 ATLAS / TTR / GRN / CSF1R model)."
    elif (not is_ad) and qaly == "Q1_HST_Catastrophic_HighQALY" and onset in ("infancy_postnatal", "antenatal_or_neonatal", "childhood_postnatal"):
        screen_path = "ar_newborn_screening_eligible"
        screen_note = "Severe early-onset recessive burden qualifies for newborn-screening presymptomatic intervention (SMN1 NURTURE / MLD / Krabbe model)."
    elif not has_fluid_surrogate and burden.get("burdenArchetype") == "progressive_neurodegeneration_dementia":
        screen_path = "late_intervention_biomarker_gap_risk"
        screen_note = "Progressive neurodegeneration without a verified fluid surrogate or cascade window carries elevated late-intervention clinical trial risk (DIAN-TU / GENERATION-HD1 trap)."
    else:
        screen_path = "postnatal_symptomatic_chronic"
        screen_note = "Postnatal clinical diagnosis with standard symptomatic/progression trial design."

    return dict(
        law7ProtectiveMimetic=dict(
            hasProtectiveMimeticSignal=has_prot_signal,
            verdict=prot_verdict,
            protectiveTargets=prot_targets[:4],
            isProtectiveExtremePhenotype=is_protective_extreme_pheno,
            benignKnockoutBlindSpotNote="70.1% (47/67) of human ExWAS LoF->protect clinical targets (e.g. IL33, ANGPTL3, SLC30A8, MAP3K15) are benign knockouts absent from Mendelian catalogs.",
        ),
        law8OnTargetSafetyMirror=dict(
            knockdownSafetyMirror=kd_mirror,
            note=kd_mirror_note,
            crossOrganLiabilityWarnings=liability_warnings,
            hasCrossOrganLiabilityWarning=bool(liability_warnings),
        ),
        law9PayerAndTiCompression=dict(
            status=ti_status,
            leadCommonPayerTier=lead_payer or "None",
            note=ti_note,
        ),
        law10GeneTherapyAdoptionTrap=dict(
            status=gt_adopt,
            hasAdoptionTrap=(gt_adopt == "high_chronic_soc_adoption_trap"),
            note=gt_adopt_note,
        ),
        law11DualMechanismGeneTrap=dict(
            sameGeneOppositeMechanisms=is_dual_mech_trap,
            geneAllFamilies=sorted(all_f),
            note=dual_note,
        ),
        law12SurrogateAndScreeningPath=dict(
            hasFluidSurrogatePath=has_fluid_surrogate,
            fluidSurrogateSources=fluid_sources,
            presymptomaticWindowPath=screen_path,
            note=screen_note,
        ),
    )


def compute_commercial_and_pilot_potential(
    *,
    gene: str,
    entity: str,
    disease_name: str,
    diagnoses: list[str] | set[str],
    ancestors: dict[str, set[str]] | None,
    modes: list[str],
    families: list[str] | set[str] | None = None,
    p_lof: float,
    p_gof: float,
    p_dn: float,
    eligible_modalities: list[str],
    delivery_tier: str,
    topo: dict,
    allelic: dict,
    gn: dict,
    enr: dict,
    cs: dict,
    comp: dict,
    pathway_neighbors: list[dict],
    hpo_atlas: dict,
    common_gen: dict,
    cp_partners: list[str],
    gene_all_families: set[str] | None = None,
    gene_lof_severity: dict | None = None,
) -> dict:
    """Assemble transparent, non-collapsed 3-pillar Commercial Potential & Rare-to-Common Pilot profile."""
    orpha = enr.get("orphadata") or {}
    pop = _estimate_patient_population(
        orpha=orpha, gn=gn, shet=enr.get("shetPostMean"),
        modes=modes, p_lof=p_lof, allelic=allelic,
    )
    burden, hpo_names = _estimate_health_system_burden(
        disease_name=disease_name, entity=entity, diagnoses=diagnoses,
        hpo_atlas=hpo_atlas, orpha=orpha, cs=cs, comp=comp,
        delivery_tier=delivery_tier, addressable_range=pop["addressableDevMktRange"],
    )
    rare_organs = _infer_rare_organ_domains(disease_name, hpo_names, delivery_tier, topo, cs)
    pilot = _assess_common_disease_pilot(
        gene=gene, entity=entity, diagnoses=diagnoses, ancestors=ancestors,
        disease_name=disease_name, rare_organs=rare_organs,
        families=families or (),
        p_lof=p_lof, p_gof=p_gof, p_dn=p_dn,
        eligible_modalities=eligible_modalities, scale_tier=pop["commercialScaleTier"],
        onset=orpha.get("onsetWindow", "unknown"), enr=enr,
        common_gen=common_gen, cp_partners=cp_partners, pathway_neighbors=pathway_neighbors,
    )

    # Transparent Strategic Commercial Archetype (6 mutually exclusive categories; no opaque composite dollar score)
    scale = pop["commercialScaleTier"]
    qaly = burden["qalyHorizonTier"]
    soc = burden["socUnmetNeedStatus"]
    onset = orpha.get("onsetWindow", "unknown")
    onset_ages_l = {a.lower() for a in (orpha.get("onsetAges") or ())}
    # Pure antenatal-only in-utero structural malformations (with NO postnatal onset) are structural barriers;
    # neonatal/infantile onset (SMA, Dravet, LCA2, Krabbe) is a prime newborn-screenable therapeutic window!
    antenatal_only_barrier = bool(onset_ages_l and onset_ages_l <= {"antenatal"})
    has_direct_bridge = pilot["geneticBridgeTier"] in ("Tier1_Direct_ExWAS_and_L2G", "Tier1_Direct_Strong_Common_Link", "Tier2_Direct_Moderate_Common_Link", "Tier2_Direct_Biobank_or_Moderate_Link") and pilot["directionalConcordance"] != "directional_conflict_opposite_sign"
    has_partner_bridge = pilot["geneticBridgeTier"] == "Tier3_Complex_or_Pathway_Partner_Bridge"
    postnatal_ok = not antenatal_only_barrier
    high_or_sub_burden = qaly in ("Q1_HST_Catastrophic_HighQALY", "Q2_Substantial_Adult_Progressive")

    if soc == "occupied_high_soc_bar":
        archetype = "A5_Occupied_Differentiation_Required"
        rationale = "Approved disease-modifying therapy already covers primary organ; commercial entry requires next-gen convenience, durability, or common-disease expansion."
    elif (has_direct_bridge and not pilot["biobankCircularityFlag"]) and scale in ("C1_Blockbuster_Rare", "C2_Commercial_Orphan") and (high_or_sub_burden or pilot["leadCommonDevMktPatientsM"] >= 5.0) and postnatal_ok:
        archetype = "A1_Rare_to_Common_Flagship"
        rationale = f"Commercial-scale rare cohort ({scale}) with direct same-organ bridge to {pilot['leadCommonDisease']} (~{pilot['leadCommonDevMktPatientsM']}M dev-mkt) via {pilot['pilotArchitecture']}."
    elif (has_direct_bridge or has_partner_bridge) and scale in ("C3_UltraRare_Specialty", "C4_NanoRare_Academic_or_Pilot") and postnatal_ok:
        archetype = "A3_UltraRare_Common_Pilot_Play"
        rationale = f"Rare cohort ({scale}) is small standalone, but {pilot['geneticBridgeTier']} links to {pilot['leadCommonDisease']} (~{pilot['leadCommonDevMktPatientsM']}M dev-mkt) as a {pilot['pilotArchitecture']}."
    elif scale in ("C1_Blockbuster_Rare", "C2_Commercial_Orphan") and (high_or_sub_burden or qaly == "Q3_Moderate_Chronic_Disability") and postnatal_ok:
        archetype = "A2_Commercial_Orphan_Standalone"
        rationale = f"Commercial-scale rare cohort ({scale}, mid ~{pop['addressableDevMktMid']:,} dev-mkt; {pop['underdiagnosisStatus']}) with {qaly} and ~${burden['aggregateAnnualBurdenMidUsdM']}M/yr health-system burden."
    elif scale in ("C3_UltraRare_Specialty", "C4_NanoRare_Academic_or_Pilot") and high_or_sub_burden:
        archetype = "A4_UltraRare_NonProfit_BGTC_LifeArc"
        rationale = f"High-burden ultra/nano-rare cohort ({scale}) without verified same-organ common-disease bridge in public OT 26.12; best suited for BGTC / LifeArc / NCATS / foundation translational path (or platform-vector sharing)."
    else:
        archetype = "A6_Low_Burden_or_Structural_Barrier"
        rationale = f"Lower QALY/burden ({qaly}) or pure antenatal structural barrier ({onset}) without an actionable postnatal common-disease bridge."

    phenome_laws = _compute_phenome_laws(
        gene=gene, disease_name=disease_name, modes=modes, families=families or (),
        eligible_modalities=eligible_modalities, gn=gn, enr=enr, cs=cs, comp=comp,
        pop=pop, burden=burden, pilot=pilot, common_gen=common_gen,
        gene_all_families=gene_all_families, gene_lof_severity=gene_lof_severity,
    )

    return dict(
        commercialArchetype=archetype,
        commercialRationale=rationale,
        rareOrganDomains=sorted(rare_organs),
        patientPopulation=pop,
        healthSystemBurden=burden,
        commonDiseasePilot=pilot,
        phenomeLaws=phenome_laws,
    )
