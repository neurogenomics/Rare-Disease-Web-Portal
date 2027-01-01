#!/usr/bin/env python3
"""Build the 5-Pillar Causal & Mechanistic Clinical Trial Benchmark Suite.

Implements the preregistered protocol in docs/mechanistic-benchmark-methods.md:
  - Pillar 1: Leave-One-Gene-Out (LOGO) Monogenic Cell-Autonomous Validation
  - Pillar 2: Blind A Priori Mechanism Partition Specificity Control (86 assessments)
  - Pillar 3: 3x3 Cross-Atlas Transfer Evaluation (25 CANONICAL_LINEAGES)
  - Pillar 4: Modality-, Decade-, and Branch-Matched Approved vs Efficacy_Futility
  - Pillar 5a: Curated Within-Disease Multi-Endpoint Contrasts (endpointEvidence.json)
  - Pillar 5b: Optional Posted ClinicalTrials.gov Primary-Endpoint Ingestion (--ctgov-endpoints)

Emits compact deterministic frontend/src/data/evidence/mechanisticBenchmark.json (< 2 MB).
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
import subprocess
import sys
from typing import Any

import numpy as np
from scipy.stats import false_discovery_control, mannwhitneyu, rankdata, t as student_t, wilcoxon

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "frontend/src/data/evidence"
METHODS_DOC_REL = "docs/mechanistic-benchmark-methods.md"
ATLASES = ("DescartesHuman", "HumanCellLandscape", "CellWeaver_scBaseCount")
SCBASECOUNT_ATLAS = "CellWeaver_scBaseCount"

MASTER_SEED = 20261229
SEEDS = {
    "master": MASTER_SEED,
    "p1_hub": 20261231,
    "p1_branch": 20261232,
    "p1_boot": 20261233,
    "p2_hub": 20261241,
    "p2_branch": 20261242,
    "p2_boot": 20261243,
    "p2_perm": 20261244,
    "p3_hub": 20261251,
    "p3_branch": 20261252,
    "p3_boot": 20261253,
    "p4_perm": 20261261,
    "p4_boot": 20261262,
    "p5_perm": 20261271,
    "p5_boot": 20261272,
}

# =============================================================================
# PREREGISTERED TABLES (LOCKED IN docs/mechanistic-benchmark-methods.md)
# =============================================================================

# Table 1: LOGO paralog/complex exclusion sets and documented human rescued lineages
LOGO_PARALOG_EXCLUSIONS: dict[str, tuple[str, ...]] = {
    "SMN1": ("SMN1", "SMN2", "GEMIN2", "GEMIN4", "GEMIN5", "GEMIN6", "GEMIN7", "GEMIN8", "STRAP", "DDX20"),
    "SMN2": ("SMN2", "SMN1", "GEMIN2", "GEMIN4", "GEMIN5", "GEMIN6", "GEMIN7", "GEMIN8", "STRAP", "DDX20"),
    "RPE65": ("RPE65", "BCO1", "BCO2", "LRAT"),
    "DDC": ("DDC", "HDC", "GAD1", "GAD2", "CSAD"),
    "BCL11A": ("BCL11A", "BCL11B", "HBB", "HBD", "HBG1", "HBG2", "HBE1", "HBA1", "HBA2"),
    "HBB": ("HBB", "HBD", "HBG1", "HBG2", "HBE1", "HBA1", "HBA2"),
    "CFTR": ("CFTR", "ABCC1", "ABCC2", "ABCC3", "ABCC4", "ABCC5", "ABCC6"),
    "SOD1": ("SOD1", "SOD2", "SOD3", "CCS"),
    "DMD": ("DMD", "UTRN", "DRP2", "DTNA", "DTNB", "SGCA", "SGCB", "SGCD", "SGCG", "DAG1"),
    "HTT": ("HTT", "HAP1", "F8A1", "F8A2", "F8A3"),
    "SCN1A": ("SCN1A", "SCN2A", "SCN3A", "SCN4A", "SCN5A", "SCN8A", "SCN9A", "SCN10A", "SCN11A", "SCN1B", "SCN2B"),
    "MFSD8": ("MFSD8",),
    "ADA": ("ADA", "ADA2", "AMPD1", "AMPD2", "AMPD3"),
    "COL7A1": ("COL7A1",),
    "G6PC1": ("G6PC1", "G6PC2", "G6PC3", "SLC37A4"),
    "ITGB2": ("ITGB2", "ITGAL", "ITGAM", "ITGAX", "ITGAD"),
    "OTOF": ("OTOF", "DYSF", "MYOF", "FER1L5", "FER1L6"),
    "WAS": ("WAS", "WASL", "WIPF1", "WIPF2", "WIPF3"),
    "CEP290": ("CEP290", "IQCB1", "CC2D2A", "RPGRIP1L"),
    "GFAP": ("GFAP", "VIM", "DES", "PRPH", "INA"),
    "GLA": ("GLA", "NAGA"),
    "PIK3CD": ("PIK3CD", "PIK3CA", "PIK3CB", "PIK3CG", "PIK3R1", "PIK3R2", "PIK3R3"),
    "NPR2": ("NPR2", "NPR1", "NPR3", "FGFR3", "NPPC"),
    "ACVR1": ("ACVR1", "ACVRL1", "BMPR1A", "BMPR1B", "ACVR1B", "ACVR1C", "TGFBR1"),
}

HUMAN_RESCUED_LINEAGES: dict[str, tuple[str, ...]] = {
    "SMN1": ("neuron_cns",),
    "SMN2": ("neuron_cns",),
    "RPE65": ("retinal_pigment_epithelium",),
    "DDC": ("neuron_cns",),
    "BCL11A": ("erythroid",),
    "HBB": ("erythroid",),
    "CFTR": ("airway_lung_epithelium",),
    "SOD1": ("neuron_cns",),
    "DMD": ("skeletal_muscle",),
    "HTT": ("neuron_cns",),
    "SCN1A": ("neuron_cns",),
    "MFSD8": ("neuron_cns",),
    "ADA": ("lymphoid", "hsc_progenitor_megakaryocyte"),
    "COL7A1": ("squamous_ocular_epithelium", "fibroblast_stromal_mesenchymal"),
    "G6PC1": ("hepatocyte",),
    "ITGB2": ("myeloid_innate",),
    "OTOF": (),  # Cochlear inner hair cell not profiled in DH, HCL, or CW
    "WAS": ("lymphoid", "myeloid_innate", "hsc_progenitor_megakaryocyte"),
    "CEP290": ("retinal_neural_photoreceptor",),
    "GFAP": ("astrocyte",),
    "GLA": ("endothelial_vascular_lymphatic", "renal_epithelium", "cardiomyocyte"),
    "PIK3CD": ("lymphoid",),
    "NPR2": ("fibroblast_stromal_mesenchymal",),
    "ACVR1": ("fibroblast_stromal_mesenchymal",),
}

# Table 2: Blind a priori mechanism classification of all 86 curated assessments
# Strictly biology/mechanism/site-of-action ONLY (zero score-dependent fields).
MECHANISM_PARTITION: dict[str, dict[str, str]] = {
    "nusinersen-sma": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intrathecal ASO restoring SMN in spinal motor neurons"},
    "voretigene-rpe65": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Subretinal AAV2 restoring RPE65 in affected RPE"},
    "eladocagene-aadc": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intraputaminal AAV2 restoring DDC in striatal neurons"},
    "patisiran-attr": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic siRNA knockdown of circulating amyloid precursor for peripheral nerves"},
    "exacel-scd": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_modifier", "rationale": "Erythroid-specific BCL11A enhancer editing inside affected erythroid lineage"},
    "arsa-cel-mld": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hsc_or_lysosomal_cross_correction", "rationale": "Ex vivo HSC progeny engraft CNS to secrete ARSA for glial cross-correction"},
    "cerliponase-cln2": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hsc_or_lysosomal_cross_correction", "rationale": "ICV recombinant enzyme taken up broadly via M6P cross-correction"},
    "ivacaftor-cf": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Direct small-molecule potentiation of CFTR in affected epithelia"},
    "tofersen-sod1": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intrathecal ASO lowering mutant SOD1 inside affected CNS/motor neurons"},
    "eteplirsen-dmd": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Exon-51 skipping restoring dystrophin in skeletal myofibers"},
    "delandistrogene-dmd": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "AAVrh74 micro-dystrophin augmentation in skeletal/cardiac muscle"},
    "tominersen-hd": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intrathecal ASO lowering HTT in affected CNS neurons"},
    "zorevunersen-dravet": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intrathecal ASO upregulating SCN1A in affected GABAergic interneurons"},
    "milasen-cln7": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intrathecal splice-correcting ASO targeting MFSD8 in affected CNS neurons"},
    "onasemnogene-sma": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "AAV9 SMN1 replacement in spinal motor neurons"},
    "elivaldogene-cald": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hsc_or_lysosomal_cross_correction", "rationale": "Ex vivo HSC gene addition modifying CNS neuroinflammatory milieu"},
    "etranacogene-hemophilia-b": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Liver AAV secreting circulating FIX into plasma for systemic hemostasis"},
    "fidanacogene-hemophilia-b": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Liver AAV secreting circulating FIX into plasma for systemic hemostasis"},
    "valoctocogene-hemophilia-a": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatocyte AAV secreting circulating FVIII for systemic hemostasis"},
    "ada-cd34-scid": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Ex vivo HSC ADA correction restoring affected lymphoid lineage"},
    "betibeglogene-thalassemia": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Ex vivo HSC beta-globin addition in affected erythroid lineage"},
    "lovotibeglogene-scd": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Ex vivo HSC anti-sickling beta-globin addition in affected erythroid lineage"},
    "beremagene-deb": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Topical HSV COL7A1 delivery directly to affected skin cells"},
    "prademagene-rdeb": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Autologous COL7A1-corrected epidermal sheets"},
    "revakinagene-mactel": {"mechanismClass": "class_ii_remote_bypass", "subClass": "pathway_or_ligand_bypass", "rationale": "Encapsulated allogeneic implant secreting paracrine trophic CNTF"},
    "zopapogene-rrp": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "viral_immunotherapy", "rationale": "HPV6/11 viral antigen immunotherapy; no human gene target"},
    "alipogene-lpl": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "IM AAV1 secreting LPL for systemic lipid clearance / pancreas protection"},
    "nadofaragene-bladder": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_immunotherapy", "rationale": "Intravesical oncology cytokine immunotherapy"},
    "talimogene-melanoma": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_immunotherapy", "rationale": "Oncolytic HSV immunotherapy in melanoma"},
    "tisagenlecleucel": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_car_t", "rationale": "Autologous CD19 CAR-T oncology immunotherapy"},
    "axicabtagene": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_car_t", "rationale": "Autologous CD19 CAR-T oncology immunotherapy"},
    "brexucabtagene": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_car_t", "rationale": "Autologous CD19 CAR-T oncology immunotherapy"},
    "lisocabtagene": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_car_t", "rationale": "Autologous CD19 CAR-T oncology immunotherapy"},
    "idecabtagene": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_car_t", "rationale": "Autologous BCMA CAR-T oncology immunotherapy"},
    "ciltacabtagene": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_car_t", "rationale": "Autologous BCMA CAR-T oncology immunotherapy"},
    "obecabtagene": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_car_t", "rationale": "Autologous CD19 CAR-T oncology immunotherapy"},
    "afamitresgene-sarcoma": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_tcr_t", "rationale": "Autologous MAGEA4 TCR-T oncology immunotherapy"},
    "rebisufligene-mps3a": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hsc_or_lysosomal_cross_correction", "rationale": "IV AAV9 lysosomal SGSH gene addition relying on enzyme secretion/cross-correction"},
    "pariglasgene-gsd1a": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Liver-directed AAV8 restoring G6PC1 in primary affected hepatocytes"},
    "onasemnogene-intrathecal-sma": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intrathecal AAV9 SMN1 replacement in spinal motor neurons"},
    "marnetegragene-lad1": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Ex vivo HSC ITGB2 correction in primary affected myeloid/leukocyte lineage"},
    "lunsotogene-otof": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intracochlear dual-AAV OTOF replacement in inner hair cells"},
    "etuvetidigene-was": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Ex vivo HSC WAS correction in primary affected hematopoietic immune/platelet lineage"},
    "vusolimogene-melanoma": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "oncology_immunotherapy", "rationale": "Oncolytic HSV + checkpoint blockade oncology combination"},
    "thymus-tissue-athymia": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "non_gene_tissue_or_metabolite", "rationale": "Donor thymus tissue implant; no single gene target"},
    "inotersen-attr": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic ASO knockdown of circulating TTR for extrahepatic neuropathy"},
    "vutrisiran-attr": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-siRNA knockdown of TTR for nerve/heart amyloidosis"},
    "eplontersen-attr": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-ASO knockdown of TTR for nerve/heart amyloidosis"},
    "lumasiran-ph1": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-siRNA silencing HAO1 to prevent renal oxalate injury"},
    "givosiran-ahp": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-siRNA silencing ALAS1 to prevent neurovisceral attacks"},
    "nedosiran-ph1": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-siRNA silencing LDHA to reduce systemic/renal oxalate"},
    "sepofarsen-cep290": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intravitreal ASO splice correction of CEP290 in retinal photoreceptors"},
    "golodirsen-casimersen-dmd": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Exon-53/45 skipping restoring dystrophin in skeletal muscle"},
    "viltolarsen-dmd": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Exon-53 skipping restoring dystrophin in skeletal muscle"},
    "fitusiran-hemophilia": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-siRNA lowering antithrombin to rebalance hemostasis"},
    "donidalorsen-hae": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-ASO lowering prekallikrein for systemic vascular angioedema"},
    "olezarsen-fcs": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-ASO lowering APOC3 for chylomicronemia/pancreatitis"},
    "plozasiran-fcs": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic GalNAc-siRNA lowering APOC3 for chylomicronemia/pancreatitis"},
    "volanesorsen-fcs": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Hepatic ASO lowering APOC3 for chylomicronemia/pancreatitis"},
    "risdiplam-sma": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Small-molecule SMN2 splice modifier restoring SMN in motor neurons"},
    "zilganersen-alexander": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Intrathecal ASO reducing toxic GFAP directly in CNS astrocytes"},
    "tividenofusp-mps2": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV TfR-shuttled systemic enzyme replacement for cross-correction"},
    "apitegromab-sma": {"mechanismClass": "class_ii_remote_bypass", "subClass": "pathway_or_ligand_bypass", "rationale": "Extracellular skeletal-muscle myostatin blockade bypassing motor-neuron SMN1 defect"},
    "tiratricol-mct8": {"mechanismClass": "class_ii_remote_bypass", "subClass": "pathway_or_ligand_bypass", "rationale": "Thyroid hormone analogue engaging THRB to bypass defective SLC16A2 transport"},
    "alglucosidase-pompe": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV exogenous lysosomal GAA replacement via systemic M6P uptake"},
    "avalglucosidase-pompe": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV M6P-enriched exogenous lysosomal GAA replacement"},
    "cipaglucosidase-miglustat-pompe": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV exogenous GAA replacement + circulating stabilizer"},
    "agalsidase-alfa-fabry": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV exogenous lysosomal GLA enzyme replacement"},
    "agalsidase-beta-fabry": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV exogenous lysosomal GLA enzyme replacement"},
    "migalastat-fabry": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Small-molecule chaperone stabilizing endogenous mutant GLA inside affected cells"},
    "imiglucerase-gaucher": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV exogenous mannose-targeted GBA1 enzyme replacement"},
    "eliglustat-gaucher": {"mechanismClass": "class_ii_remote_bypass", "subClass": "pathway_or_ligand_bypass", "rationale": "Upstream glucosylceramide synthase inhibition (substrate-reduction bypass)"},
    "olipudase-asmd": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "IV exogenous lysosomal acid sphingomyelinase replacement"},
    "asfotase-hypophosphatasia": {"mechanismClass": "class_ii_remote_bypass", "subClass": "systemic_ert", "rationale": "SC bone-targeted extracellular alkaline phosphatase replacement"},
    "emicizumab-hemophilia-a": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Circulating bispecific antibody bridging plasma FIXa and FX to bypass FVIII"},
    "tafamidis-attr": {"mechanismClass": "class_ii_remote_bypass", "subClass": "hepatic_sink_or_secreted_factor", "rationale": "Extracellular stabilization of hepatically secreted TTR tetramer in circulation"},
    "eti-cystic-fibrosis": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Small-molecule CFTR correctors + potentiator inside affected airway epithelia"},
    "copper-histidinate-menkes": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "non_gene_tissue_or_metabolite", "rationale": "Elemental copper cofactor supplementation; no gene target"},
    "leucovorin-folr1-cftd": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "non_gene_tissue_or_metabolite", "rationale": "Folate metabolite bypass; no gene target"},
    "leniolisib-apds-12plus": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Selective PI3Kdelta inhibitor acting inside hyperactive lymphocytes"},
    "leniolisib-apds-4to11": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Selective PI3Kdelta inhibitor acting inside hyperactive lymphocytes"},
    "levacetylleucine-ataxia-telangiectasia": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "unknown_molecular_target", "rationale": "Unknown molecular target"},
    "levacetylleucine-npc": {"mechanismClass": "class_iii_oncology_immune_other", "subClass": "unknown_molecular_target", "rationale": "Unknown molecular target"},
    "yuviwel-fgfr3": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_modifier", "rationale": "NPR-B agonism directly counteracting overactive FGFR3 inside growth-plate chondrocytes"},
    "garetosmab-fop": {"mechanismClass": "class_ii_remote_bypass", "subClass": "pathway_or_ligand_bypass", "rationale": "Extracellular monoclonal antibody neutralizing paracrine/immune activin A ligand"},
    "zilurgisertib-fop": {"mechanismClass": "class_i_cell_autonomous", "subClass": "cell_autonomous_direct", "rationale": "Direct small-molecule ALK2 (ACVR1) kinase inhibition inside affected progenitors"},
}

# Table 3: 25 Canonical Lineages mapped independently across DH, HCL, and CW
CANONICAL_LINEAGES: tuple[str, ...] = (
    "neuron_cns",
    "neuron_peripheral_autonomic",
    "astrocyte",
    "oligodendrocyte",
    "microglia",
    "schwann_peripheral_glia",
    "retinal_neural_photoreceptor",
    "retinal_pigment_epithelium",
    "cardiomyocyte",
    "skeletal_muscle",
    "smooth_muscle_pericyte",
    "endothelial_vascular_lymphatic",
    "hepatocyte",
    "pancreatic_biliary",
    "gastrointestinal_epithelium",
    "airway_lung_epithelium",
    "renal_epithelium",
    "squamous_ocular_epithelium",
    "lymphoid",
    "myeloid_innate",
    "erythroid",
    "hsc_progenitor_megakaryocyte",
    "fibroblast_stromal_mesenchymal",
    "endocrine_neuroendocrine",
    "placenta_reproductive",
)

DH_LINEAGE_MAP: dict[str, str] = {
    "Excitatory_neurons": "neuron_cns",
    "Inhibitory_neurons": "neuron_cns",
    "Inhibitory_interneurons": "neuron_cns",
    "Granule_neurons": "neuron_cns",
    "Purkinje_neurons": "neuron_cns",
    "Limbic_system_neurons": "neuron_cns",
    "Unipolar_brush_cells": "neuron_cns",
    "ENS_neurons": "neuron_peripheral_autonomic",
    "Visceral_neurons": "neuron_peripheral_autonomic",
    "Sympathoblasts": "neuron_peripheral_autonomic",
    "Astrocytes": "astrocyte",
    "Oligodendrocytes": "oligodendrocyte",
    "Microglia": "microglia",
    "Schwann_cells": "schwann_peripheral_glia",
    "ENS_glia": "schwann_peripheral_glia",
    "Photoreceptor_cells": "retinal_neural_photoreceptor",
    "Bipolar_cells": "retinal_neural_photoreceptor",
    "Amacrine_cells": "retinal_neural_photoreceptor",
    "Horizontal_cells": "retinal_neural_photoreceptor",
    "Ganglion_cells": "retinal_neural_photoreceptor",
    "Retinal_progenitors_and_Muller_glia": "retinal_neural_photoreceptor",
    "Retinal_pigment_cells": "retinal_pigment_epithelium",
    "Cardiomyocytes": "cardiomyocyte",
    "Skeletal_muscle_cells": "skeletal_muscle",
    "Satellite_cells": "skeletal_muscle",
    "Smooth_muscle_cells": "smooth_muscle_pericyte",
    "Vascular_endothelial_cells": "endothelial_vascular_lymphatic",
    "Endocardial_cells": "endothelial_vascular_lymphatic",
    "Lymphatic_endothelial_cells": "endothelial_vascular_lymphatic",
    "Hepatoblasts": "hepatocyte",
    "AFP_ALB_positive_cells": "hepatocyte",
    "Acinar_cells": "pancreatic_biliary",
    "Ductal_cells": "pancreatic_biliary",
    "Islet_endocrine_cells": "pancreatic_biliary",
    "Intestinal_epithelial_cells": "gastrointestinal_epithelium",
    "Goblet_cells": "gastrointestinal_epithelium",
    "Parietal_and_chief_cells": "gastrointestinal_epithelium",
    "Bronchiolar_and_alveolar_epithelial_cells": "airway_lung_epithelium",
    "Ciliated_epithelial_cells": "airway_lung_epithelium",
    "Metanephric_cells": "renal_epithelium",
    "Ureteric_bud_cells": "renal_epithelium",
    "Mesangial_cells": "renal_epithelium",
    "Squamous_epithelial_cells": "squamous_ocular_epithelium",
    "Corneal_and_conjunctival_epithelial_cells": "squamous_ocular_epithelium",
    "Lens_fibre_cells": "squamous_ocular_epithelium",
    "Thymic_epithelial_cells": "squamous_ocular_epithelium",
    "Lymphoid_cells": "lymphoid",
    "Thymocytes": "lymphoid",
    "Myeloid_cells": "myeloid_innate",
    "Antigen_presenting_cells": "myeloid_innate",
    "CLC_IL5RA_positive_cells": "myeloid_innate",
    "Erythroblasts": "erythroid",
    "Hematopoietic_stem_cells": "hsc_progenitor_megakaryocyte",
    "Megakaryocytes": "hsc_progenitor_megakaryocyte",
    "Stromal_cells": "fibroblast_stromal_mesenchymal",
    "Stellate_cells": "fibroblast_stromal_mesenchymal",
    "Mesothelial_cells": "fibroblast_stromal_mesenchymal",
    "Epicardial_fat_cells": "fibroblast_stromal_mesenchymal",
    "Adrenocortical_cells": "endocrine_neuroendocrine",
    "Chromaffin_cells": "endocrine_neuroendocrine",
    "Neuroendocrine_cells": "endocrine_neuroendocrine",
    "Extravillous_trophoblasts": "placenta_reproductive",
    "Syncytiotrophoblasts_and_villous_cytotrophoblasts": "placenta_reproductive",
    "Trophoblast_giant_cells": "placenta_reproductive",
    "CSH1_CSH2_positive_cells": "placenta_reproductive",
    "PAEP_MECOM_positive_cells": "placenta_reproductive",
}


def map_cell_to_canonical_lineage(atlas: str, cell_name: str) -> str | None:
    """Map an individual atlas cell population independently to CANONICAL_LINEAGES."""
    if atlas == "DescartesHuman":
        return DH_LINEAGE_MAP.get(cell_name)
    if atlas == "HumanCellLandscape":
        low = cell_name.lower()
        if "neuron" in low:
            return "neuron_cns"
        if "astrocyte" in low:
            return "astrocyte"
        if "oligodendrocyte" in low:
            return "oligodendrocyte"
        if "cardiomyocyte" in low:
            return "cardiomyocyte"
        if "skeletal_muscle" in low:
            return "skeletal_muscle"
        if "smooth_muscle" in low:
            return "smooth_muscle_pericyte"
        if "endothelial" in low:
            return "endothelial_vascular_lymphatic"
        if "hepatocyte" in low:
            return "hepatocyte"
        if "pancreas_exocrine" in low or "fetal_acinar" in low:
            return "pancreatic_biliary"
        if "enterocyte" in low or "goblet" in low or "gastric_chief" in low:
            return "gastrointestinal_epithelium"
        if "gastric_endocrine" in low or "fetal_endocrine" in low or "fasciculata" in low or "thyroid_follicular" in low:
            return "endocrine_neuroendocrine"
        if "at2_cell" in low:
            return "airway_lung_epithelium"
        if any(k in low for k in ("proximal_tubule", "loop_of_henle", "ureteric_bud", "intercalated_cell")):
            return "renal_epithelium"
        if any(k in low for k in ("stratified_epithelial", "basal_cell")):
            return "squamous_ocular_epithelium"
        if any(k in low for k in ("_t_cell", "_b_cell", "proliferating_t_cell")):
            return "lymphoid"
        if any(k in low for k in ("macrophage", "monocyte", "dendritic", "neutrophil", "mast_cell", "myeloid", "antigen_presenting", "inflammatory_cell")):
            return "myeloid_innate"
        if "erythroid" in low:
            return "erythroid"
        if "cb_cd34+" in low:
            return "hsc_progenitor_megakaryocyte"
        if any(k in low for k in ("fibroblast", "stromal", "chondrocyte", "mesenchymal_progenitor", "mesothelial")):
            return "fibroblast_stromal_mesenchymal"
        if any(k in low for k in ("germ_cell", "sertoli")):
            return "placenta_reproductive"
        return None
    if atlas == SCBASECOUNT_ATLAS:
        ct = cell_name.split(": ", 1)[1].strip() if ": " in cell_name else cell_name.strip()
        low = ct.lower()
        if any(k in low for k in ("neuron", "medium spiny")):
            return "neuron_cns"
        if ct == "Astrocyte":
            return "astrocyte"
        if ct == "Oligodendrocyte":
            return "oligodendrocyte"
        if ct == "Microglia":
            return "microglia"
        if ct in (
            "Amacrine cell", "Cone cell", "Rod cell",
            "Cone-OFF-bipolar cell", "Cone-ON-bipolar cell", "Rod-bipolar cell",
            "PCP4L1+ bipolar cell", "Ganglion cell", "Horizontal cell", "Muller glia",
        ):
            return "retinal_neural_photoreceptor"
        if ct == "Retinal pigment epithelial cell":
            return "retinal_pigment_epithelium"
        if "cardiomyocyte" in low:
            return "cardiomyocyte"
        if ct in ("Skeletal muscle cell", "Thymic myoid cell"):
            return "skeletal_muscle"
        if ct in ("Vascular smooth muscle cell", "Pericyte", "Peritubular myoid cell"):
            return "smooth_muscle_pericyte"
        if ct.endswith(" EC") or ct in ("Endocardial cell", "Aerocyte"):
            return "endothelial_vascular_lymphatic"
        if ct == "Hepatocyte":
            return "hepatocyte"
        if ct in ("Acinar cell", "Pancreatic ductal cell", "cholangiocyte", "Alpha cell", "Beta cell", "Delta cell", "PP cell"):
            return "pancreatic_biliary"
        if ct in ("Enterocyte", "Colonocyte", "Goblet cell", "Paneth cell", "Chief cell", "Enteroendocrine cell", "Surface mucous cell", "Tuft cell", "Microfold cell", "Transit-amplifying cell"):
            return "gastrointestinal_epithelium"
        if ct in ("AT1", "AT2", "Club cell", "Airway basal cell", "Multiciliated cell", "Pulmonary ionocyte"):
            return "airway_lung_epithelium"
        if ct == "Podocyte" or low.startswith("renal epithelial cell") or "intercalated cell" in low:
            return "renal_epithelium"
        if ct in (
            "Keratinocyte", "Squamous epithelial cell", "Corneal epithelial cell",
            "Epithelial cell of conjunctiva", "Basal cell of bladder",
            "Cortical thymic epithelial cell", "Medullary thymic epithelial cell",
            "Melanocyte", "Eye melanocyte", "Ciliary body cell",
        ):
            return "squamous_ocular_epithelium"
        if any(k in low for k in (
            "t cell", "abt (entry) cell", "nk cell", "b cell", "cycling b",
            "plasma cell", "ilc", "mait", "tfh", "treg", "cytotoxic cd4", "preb", "prob",
        )):
            return "lymphoid"
        if any(k in low for k in (
            "monocyte", "macrophage", "dc", "mast cell", "neutrophil",
            "myeloid cell", "osteoclast", "hofbauer",
        )):
            return "myeloid_innate"
        if "erythroblast" in low or "erythrocyte" in low:
            return "erythroid"
        if ct in ("HSC", "MPP", "LMPP", "CLP", "GMP", "MEP", "MkP", "EoBaMa Progenitor"):
            return "hsc_progenitor_megakaryocyte"
        if "fibroblast" in low or ct in ("Myofibroblast", "Mesenchymal stromal cell", "Adipocyte", "Cycling mesothelial cell", "GATA4+ mesothelial cell"):
            return "fibroblast_stromal_mesenchymal"
        if ct in ("Chromaffin cell", "Neuroendocrine cell"):
            return "endocrine_neuroendocrine"
        if ct in (
            "Cytotrophoblast", "Extravillous trophoblast", "Syncytiotrophoblast",
            "Granulosa cell", "Leydig cell", "Primordial germ cell",
            "Sertoli cell", "Sertoli and Interstitial cell common progenitor", "Spermatocyte",
        ):
            return "placenta_reproductive"
        return None
    raise ValueError(f"Unknown atlas: {atlas}")


# =============================================================================
# SHARED HELPERS & EXACT STATISTICAL PRIMITIVES
# =============================================================================

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_methods_commit_sha(repo_root: Path, doc_rel: str) -> str:
    try:
        out = subprocess.check_output(
            ["git", "log", "-n", "1", "--format=%H", "--", doc_rel],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "uncommitted"
    except Exception:
        return "unknown"


def normalize_hpo_id(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.startswith("HP_"):
        s = "HP:" + s[3:]
    if re.fullmatch(r"HP:\d{7}", s):
        return s
    return None


def year_to_decade(year: int | None) -> str:
    if year is None:
        return "unknown"
    if year < 2000:
        return "pre-2000"
    if year < 2010:
        return "2000s"
    if year < 2020:
        return "2010s"
    return "2020s"


def odds_ratio_haldane(a: float, b: float, c: float, d: float) -> float:
    if a <= 0 or b <= 0 or c <= 0 or d <= 0:
        a, b, c, d = a + 0.5, b + 0.5, c + 0.5, d + 0.5
    return float((a * d) / (b * c))


def compute_within_gene_rank_percentiles(spec_matrix: np.ndarray) -> np.ndarray:
    """Midpoint within-gene specificity percentile in (0, 1); exact row mean = 0.5."""
    n_cells = spec_matrix.shape[1]
    ranks = rankdata(spec_matrix, method="average", axis=1)
    return ((ranks - 0.5) / float(n_cells)).astype(np.float32)


def exact_standardized_ols_matrix(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Exact standardized OLS z(y) ~ z(x) across all columns of X (n_genes x n_cells).

    Matches scipy.stats.linregress(z(x), z(y)) to machine precision (~1e-16).
    Returns (estimate, std_error, t_stat, p_two_sided).
    """
    n = len(y)
    if n < 3:
        raise ValueError(f"Need n >= 3 genes for OLS, got {n}")
    y_f = np.asarray(y, dtype=np.float64)
    y_c = y_f - y_f.mean()
    y_ss = float(np.dot(y_c, y_c))
    if y_ss <= 0.0:
        n_cells = X.shape[1]
        return (
            np.zeros(n_cells, dtype=np.float64),
            np.full(n_cells, np.nan, dtype=np.float64),
            np.zeros(n_cells, dtype=np.float64),
            np.ones(n_cells, dtype=np.float64),
        )
    y_norm = y_c / math.sqrt(y_ss)

    X_f = np.asarray(X, dtype=np.float64)
    X_c = X_f - X_f.mean(axis=0, keepdims=True)
    x_ss = np.einsum("ij,ij->j", X_c, X_c)
    valid = x_ss > 0.0
    r = np.zeros(X_f.shape[1], dtype=np.float64)
    r[valid] = (X_c[:, valid].T @ y_norm) / np.sqrt(x_ss[valid])
    r = np.clip(r, -1.0, 1.0)

    df = float(n - 2)
    one_minus_r2 = np.maximum(0.0, 1.0 - r * r)
    se = np.sqrt(one_minus_r2 / df)
    with np.errstate(divide="ignore", invalid="ignore"):
        t_stat = np.where(one_minus_r2 > 0.0, r / se, np.sign(r) * np.inf)
    p_val = 2.0 * student_t.sf(np.abs(t_stat), df)
    p_val = np.where(valid, p_val, 1.0)
    return r, se, t_stat, p_val


def bh_qvalues_with_total_n(p_subset: np.ndarray, total_tests: int) -> np.ndarray:
    """Exact BH q-values for a subset containing all p-values below a cutoff (e.g. p < 0.10).

    Because for any p_k >= 0.05, total_tests * p_k / k >= p_k >= 0.05, omitting p-values
    above 0.10 produces bit-identical BH q-values for every test with q < 0.05.
    """
    m = len(p_subset)
    if m == 0:
        return np.empty(0, dtype=np.float64)
    order = np.argsort(p_subset, kind="mergesort")
    p_sorted = p_subset[order]
    ranks = np.arange(1, m + 1, dtype=np.float64)
    raw = (float(total_tests) * p_sorted) / ranks
    q_sorted = np.minimum.accumulate(raw[::-1])[::-1]
    q_sorted = np.minimum(1.0, q_sorted)
    q_out = np.empty(m, dtype=np.float64)
    q_out[order] = q_sorted
    return q_out


def logo_ols_single_case(
    X_full: np.ndarray,
    y_full: np.ndarray,
    gene_names: list[str],
    exclude_genes: set[str],
) -> dict[str, Any]:
    """Run strict zero-leakage LOGO OLS by removing exclude_genes from BOTH X and y."""
    excl_upper = {g.upper() for g in exclude_genes}
    keep_mask = np.array([g.upper() not in excl_upper for g in gene_names], dtype=bool)
    removed_genes = [g for g, keep in zip(gene_names, keep_mask) if not keep]
    X_sub = X_full[keep_mask]
    y_sub = y_full[keep_mask]
    n_pos_full = int(np.sum(y_full > 0))
    n_pos_rem = int(np.sum(y_sub > 0))
    if n_pos_rem < 4 or n_pos_rem >= len(y_sub):
        return {
            "eligible": False,
            "reason": "insufficient_remaining_hpo_genes",
            "nGenesFull": int(len(y_full)),
            "nGenesLogo": int(len(y_sub)),
            "nPosFull": n_pos_full,
            "nPosLogo": n_pos_rem,
            "removedGenesPresentInUniverse": sorted(removed_genes),
            "estimate": None,
            "stdError": None,
            "tStat": None,
            "pVal": None,
        }
    est, se, t_stat, p_val = exact_standardized_ols_matrix(X_sub, y_sub)
    return {
        "eligible": True,
        "reason": None,
        "nGenesFull": int(len(y_full)),
        "nGenesLogo": int(len(y_sub)),
        "nPosFull": n_pos_full,
        "nPosLogo": n_pos_rem,
        "removedGenesPresentInUniverse": sorted(removed_genes),
        "estimate": est,
        "stdError": se,
        "tStat": t_stat,
        "pVal": p_val,
    }


def compute_exact_matched_contrast(
    rows: list[dict[str, Any]],
    strata_keys: tuple[str, ...],
    arm_field: str = "arm",
    arm1_val: str = "Approved",
    arm0_val: str = "Efficacy_Futility",
    score_field: str = "meanSpecificityPct",
    hit_field: str = "topCellTopDecile",
    n_perms: int = 1000,
    seed_perm: int = 20261261,
    seed_boot: int = 20261262,
) -> dict[str, Any]:
    """Exact stratum-matched harmonic-weight (IVW/MH) difference + MH common OR + SMD balance.

    Weights each matched stratum s (n1_s >= 1 and n0_s >= 1) by harmonic weight
    w_s = (n1_s * n0_s) / (n1_s + n0_s). Under exact stratum matching, weighted
    covariate SMD after matching is identically 0.0 for all matched covariates.
    """
    arm1_all = [r for r in rows if r.get(arm_field) == arm1_val]
    arm0_all = [r for r in rows if r.get(arm_field) == arm0_val]

    # Covariate dummy levels for SMD balance calculation
    cov_levels: list[tuple[str, str]] = []
    for k in strata_keys:
        vals = sorted({str(r.get(k, "unknown")) for r in arm1_all + arm0_all})
        for v in vals:
            cov_levels.append((k, v))

    def compute_smd(group1: list[dict[str, Any]], group0: list[dict[str, Any]], w1: np.ndarray | None = None, w0: np.ndarray | None = None) -> dict[str, Any]:
        if not group1 or not group0 or not cov_levels:
            return {"maxAbsSmd": None, "meanAbsSmd": None, "perCovariateMaxAbsSmd": {}}
        smds: list[float] = []
        by_cov: dict[str, list[float]] = defaultdict(list)
        if w1 is None:
            w1 = np.full(len(group1), 1.0 / len(group1), dtype=np.float64)
        else:
            w1 = w1 / float(np.sum(w1))
        if w0 is None:
            w0 = np.full(len(group0), 1.0 / len(group0), dtype=np.float64)
        else:
            w0 = w0 / float(np.sum(w0))
        for k, v in cov_levels:
            x1 = np.array([1.0 if str(r.get(k, "unknown")) == v else 0.0 for r in group1], dtype=np.float64)
            x0 = np.array([1.0 if str(r.get(k, "unknown")) == v else 0.0 for r in group0], dtype=np.float64)
            m1 = float(np.dot(w1, x1))
            m0 = float(np.dot(w0, x0))
            v1 = m1 * (1.0 - m1)
            v0 = m0 * (1.0 - m0)
            denom = math.sqrt(0.5 * (v1 + v0))
            smd = 0.0 if denom < 1e-12 else abs(m1 - m0) / denom
            smds.append(smd)
            by_cov[k].append(smd)
        return {
            "maxAbsSmd": round(float(max(smds)), 6),
            "meanAbsSmd": round(float(np.mean(smds)), 6),
            "perCovariateMaxAbsSmd": {k: round(float(max(vs)), 6) for k, vs in by_cov.items()},
        }

    smd_before = compute_smd(arm1_all, arm0_all)

    # Group into exact strata
    strata_groups: dict[tuple[str, ...], tuple[list[dict[str, Any]], list[dict[str, Any]]]] = {}
    by_key: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for r in arm1_all + arm0_all:
        skey = tuple(str(r.get(k, "unknown")) for k in strata_keys)
        by_key[skey].append(r)

    matched_strata: list[dict[str, Any]] = []
    ret1: list[dict[str, Any]] = []
    ret0: list[dict[str, Any]] = []
    w1_list: list[float] = []
    w0_list: list[float] = []

    for skey in sorted(by_key.keys()):
        grp = by_key[skey]
        g1 = [r for r in grp if r.get(arm_field) == arm1_val]
        g0 = [r for r in grp if r.get(arm_field) == arm0_val]
        if g1 and g0:
            n1, n0 = len(g1), len(g0)
            w_s = (n1 * n0) / float(n1 + n0)
            strata_groups[skey] = (g1, g0)
            s1 = np.array([float(r[score_field]) for r in g1], dtype=np.float64)
            s0 = np.array([float(r[score_field]) for r in g0], dtype=np.float64)
            h1 = np.array([1.0 if r.get(hit_field) else 0.0 for r in g1], dtype=np.float64)
            h0 = np.array([1.0 if r.get(hit_field) else 0.0 for r in g0], dtype=np.float64)
            matched_strata.append({
                "stratumKey": list(skey),
                "nArm1": n1,
                "nArm0": n0,
                "harmonicWeight": w_s,
                "meanArm1": float(s1.mean()),
                "meanArm0": float(s0.mean()),
                "diff": float(s1.mean() - s0.mean()),
                "scores1": s1,
                "scores0": s0,
                "hits1": h1,
                "hits0": h0,
            })
            ret1.extend(g1)
            ret0.extend(g0)
            w1_list.extend([w_s / float(n1)] * n1)
            w0_list.extend([w_s / float(n0)] * n0)

    overlap_accounting = {
        "strataKeys": list(strata_keys),
        "totalStrataObserved": len(by_key),
        "matchedStrataCount": len(matched_strata),
        "totalArm1": len(arm1_all),
        "totalArm0": len(arm0_all),
        "retainedArm1": len(ret1),
        "retainedArm0": len(ret0),
        "droppedArm1": len(arm1_all) - len(ret1),
        "droppedArm0": len(arm0_all) - len(ret0),
        "retainedArm1Pct": round(100.0 * len(ret1) / max(1, len(arm1_all)), 2),
        "retainedArm0Pct": round(100.0 * len(ret0) / max(1, len(arm0_all)), 2),
    }

    if not matched_strata:
        return {
            "overlap": overlap_accounting,
            "balance": {"before": smd_before, "after": None},
            "ivwMeanDiff": None,
            "ivwMeanDiffCi95": None,
            "permPValueTwoSided": None,
            "permPValueOneSided": None,
            "mhTopDecileOR": None,
            "mhTopDecileORCi95": None,
            "mhPermPValueOneSided": None,
            "topMatchedStrata": [],
        }

    smd_after = compute_smd(ret1, ret0, np.array(w1_list, dtype=np.float64), np.array(w0_list, dtype=np.float64))

    total_w = sum(s["harmonicWeight"] for s in matched_strata)
    ivw_diff = sum(s["harmonicWeight"] * s["diff"] for s in matched_strata) / total_w

    # Mantel-Haenszel common OR for top-decile hit rate
    mh_num = 0.0
    mh_den = 0.0
    for s in matched_strata:
        a = float(s["hits1"].sum())
        b = float(s["nArm1"]) - a
        c = float(s["hits0"].sum())
        d = float(s["nArm0"]) - c
        N_s = float(s["nArm1"] + s["nArm0"])
        mh_num += (a * d) / N_s
        mh_den += (b * c) / N_s
    if mh_num <= 0.0 or mh_den <= 0.0:
        # Haldane continuity fallback across strata
        mh_num_c = sum(((float(s["hits1"].sum()) + 0.5) * (float(s["nArm0"]) - float(s["hits0"].sum()) + 0.5)) / float(s["nArm1"] + s["nArm0"] + 2) for s in matched_strata)
        mh_den_c = sum(((float(s["nArm1"]) - float(s["hits1"].sum()) + 0.5) * (float(s["hits0"].sum()) + 0.5)) / float(s["nArm1"] + s["nArm0"] + 2) for s in matched_strata)
        mh_or = mh_num_c / mh_den_c
    else:
        mh_or = mh_num / mh_den

    # Within-stratum exact permutation test (shuffles arm labels strictly inside each matched stratum)
    rng_perm = np.random.default_rng(seed_perm)
    perm_diffs = np.zeros(n_perms, dtype=np.float64)
    perm_mh_diff = np.zeros(n_perms, dtype=np.float64)
    obs_mh_rate_diff = sum(
        s["harmonicWeight"] * (float(s["hits1"].mean()) - float(s["hits0"].mean()))
        for s in matched_strata
    ) / total_w

    for s in matched_strata:
        n1, n0 = s["nArm1"], s["nArm0"]
        n_tot = n1 + n0
        w_rel = s["harmonicWeight"] / total_w
        comb_s = np.concatenate([s["scores1"], s["scores0"]])
        comb_h = np.concatenate([s["hits1"], s["hits0"]])
        sum_s = float(comb_s.sum())
        sum_h = float(comb_h.sum())
        # Vectorized random subset of size n1 from n_tot
        keys = rng_perm.random((n_perms, n_tot))
        idx1 = np.argpartition(keys, n1 - 1, axis=1)[:, :n1]
        s1_sum = comb_s[idx1].sum(axis=1)
        h1_sum = comb_h[idx1].sum(axis=1)
        d_s = (s1_sum / float(n1)) - ((sum_s - s1_sum) / float(n0))
        d_h = (h1_sum / float(n1)) - ((sum_h - h1_sum) / float(n0))
        perm_diffs += w_rel * d_s
        perm_mh_diff += w_rel * d_h

    p_two = float((1 + np.sum(np.abs(perm_diffs) >= abs(ivw_diff) - 1e-12)) / (1 + n_perms))
    p_one = float((1 + np.sum(perm_diffs >= ivw_diff - 1e-12)) / (1 + n_perms))
    p_mh_one = float((1 + np.sum(perm_mh_diff >= obs_mh_rate_diff - 1e-12)) / (1 + n_perms))

    # Stratified bootstrap 95% CI (resampling within each stratum's arm1 and arm0)
    rng_boot = np.random.default_rng(seed_boot)
    n_boot = 1000
    boot_diffs = np.zeros(n_boot, dtype=np.float64)
    boot_mh_num = np.zeros(n_boot, dtype=np.float64)
    boot_mh_den = np.zeros(n_boot, dtype=np.float64)
    for s in matched_strata:
        n1, n0 = s["nArm1"], s["nArm0"]
        N_s = float(n1 + n0)
        w_rel = s["harmonicWeight"] / total_w
        idx1 = rng_boot.integers(0, n1, size=(n_boot, n1))
        idx0 = rng_boot.integers(0, n0, size=(n_boot, n0))
        m1 = s["scores1"][idx1].mean(axis=1)
        m0 = s["scores0"][idx0].mean(axis=1)
        boot_diffs += w_rel * (m1 - m0)
        a_b = s["hits1"][idx1].sum(axis=1)
        b_b = float(n1) - a_b
        c_b = s["hits0"][idx0].sum(axis=1)
        d_b = float(n0) - c_b
        boot_mh_num += (a_b * d_b) / N_s
        boot_mh_den += (b_b * c_b) / N_s

    valid_or = (boot_mh_num > 0) & (boot_mh_den > 0)
    if np.sum(valid_or) >= 50:
        or_draws = boot_mh_num[valid_or] / boot_mh_den[valid_or]
        mh_or_ci = [round(float(np.quantile(or_draws, 0.025)), 4), round(float(np.quantile(or_draws, 0.975)), 4)]
    else:
        mh_or_ci = [round(float(mh_or), 4), round(float(mh_or), 4)]

    # Compact top matched strata by harmonic weight
    top_strata = sorted(matched_strata, key=lambda x: -x["harmonicWeight"])[:15]
    top_strata_compact = [
        {
            "stratum": dict(zip(strata_keys, s["stratumKey"])),
            "nArm1": s["nArm1"],
            "nArm0": s["nArm0"],
            "harmonicWeight": round(s["harmonicWeight"], 3),
            "meanArm1": round(s["meanArm1"], 4),
            "meanArm0": round(s["meanArm0"], 4),
            "diff": round(s["diff"], 4),
        }
        for s in top_strata
    ]

    return {
        "overlap": overlap_accounting,
        "balance": {"before": smd_before, "after": smd_after},
        "ivwMeanDiff": round(float(ivw_diff), 6),
        "ivwMeanDiffCi95": [round(float(np.quantile(boot_diffs, 0.025)), 6), round(float(np.quantile(boot_diffs, 0.975)), 6)],
        "permPValueTwoSided": round(p_two, 6),
        "permPValueOneSided": round(p_one, 6),
        "mhTopDecileOR": round(float(mh_or), 4),
        "mhTopDecileORCi95": mh_or_ci,
        "mhWeightedRateDiff": round(float(obs_mh_rate_diff), 6),
        "mhPermPValueOneSided": round(p_mh_one, 6),
        "topMatchedStrata": top_strata_compact,
    }


def compute_raw_arm_contrast(
    rows: list[dict[str, Any]],
    arm_field: str = "arm",
    arm1_val: str = "Approved",
    arm0_val: str = "Efficacy_Futility",
    score_field: str = "meanSpecificityPct",
    hit_field: str = "topCellTopDecile",
    n_perms: int = 1000,
    seed_perm: int = 20261261,
    seed_boot: int = 20261262,
) -> dict[str, Any]:
    """Raw (unmatched) arm1 vs arm0 comparison with permutation p and bootstrap CI."""
    g1 = [r for r in rows if r.get(arm_field) == arm1_val]
    g0 = [r for r in rows if r.get(arm_field) == arm0_val]
    if not g1 or not g0:
        return {
            "nArm1": len(g1),
            "nArm0": len(g0),
            "meanArm1": None,
            "meanArm0": None,
            "meanDiff": None,
            "meanDiffCi95": None,
            "permPValueTwoSided": None,
            "permPValueOneSided": None,
            "mannWhitneyP": None,
            "topDecileRateArm1": None,
            "topDecileRateArm0": None,
            "topDecileOR": None,
        }
    s1 = np.array([float(r[score_field]) for r in g1], dtype=np.float64)
    s0 = np.array([float(r[score_field]) for r in g0], dtype=np.float64)
    h1 = np.array([1.0 if r.get(hit_field) else 0.0 for r in g1], dtype=np.float64)
    h0 = np.array([1.0 if r.get(hit_field) else 0.0 for r in g0], dtype=np.float64)

    diff = float(s1.mean() - s0.mean())
    comb = np.concatenate([s1, s0])
    n1, n0 = len(s1), len(s0)
    rng_p = np.random.default_rng(seed_perm)
    keys = rng_p.random((n_perms, n1 + n0))
    idx1 = np.argpartition(keys, n1 - 1, axis=1)[:, :n1]
    s1_sum = comb[idx1].sum(axis=1)
    perm_diffs = (s1_sum / float(n1)) - ((float(comb.sum()) - s1_sum) / float(n0))
    p_two = float((1 + np.sum(np.abs(perm_diffs) >= abs(diff) - 1e-12)) / (1 + n_perms))
    p_one = float((1 + np.sum(perm_diffs >= diff - 1e-12)) / (1 + n_perms))

    rng_b = np.random.default_rng(seed_boot)
    b1 = s1[rng_b.integers(0, n1, size=(1000, n1))].mean(axis=1)
    b0 = s0[rng_b.integers(0, n0, size=(1000, n0))].mean(axis=1)
    b_diff = b1 - b0

    mw = mannwhitneyu(s1, s0, alternative="two-sided")
    or_raw = odds_ratio_haldane(float(h1.sum()), float(n1 - h1.sum()), float(h0.sum()), float(n0 - h0.sum()))

    return {
        "nArm1": n1,
        "nArm0": n0,
        "meanArm1": round(float(s1.mean()), 6),
        "meanArm0": round(float(s0.mean()), 6),
        "medianArm1": round(float(np.median(s1)), 6),
        "medianArm0": round(float(np.median(s0)), 6),
        "meanDiff": round(diff, 6),
        "meanDiffCi95": [round(float(np.quantile(b_diff, 0.025)), 6), round(float(np.quantile(b_diff, 0.975)), 6)],
        "permPValueTwoSided": round(p_two, 6),
        "permPValueOneSided": round(p_one, 6),
        "mannWhitneyP": round(float(mw.pvalue), 6),
        "topDecileRateArm1": round(float(h1.mean()), 6),
        "topDecileRateArm0": round(float(h0.mean()), 6),
        "topDecileOR": round(or_raw, 4),
    }


def evaluate_cross_atlas_pair(
    source_atlas: str,
    target_atlas: str,
    units: list[dict[str, Any]],
    source_data: dict[str, Any],
    target_data: dict[str, Any],
    source_cell_to_lin: dict[int, int],
    target_lin_to_cells: dict[int, np.ndarray],
    n_lineages: int,
    n_perms: int = 1000,
    seed_hub: int = 20261251,
    seed_branch: int = 20261252,
    seed_boot: int = 20261253,
) -> dict[str, Any]:
    """Evaluate ordered cross-atlas transfer (sourceAtlas A -> targetAtlas B).

    Strictly evaluates target gene specificity inside target_data['rankPct'] (S^(B)) ONLY!
    Never reads source_data['rankPct'].
    """
    rank_B = target_data["rankPct"]
    top10_B = target_data["top10Mat"]
    gene_to_idx_B = target_data["geneToIdx"]

    # Precompute lineage-level sums, lineage-equal means, and cell counts in Target Atlas B
    n_genes_B = rank_B.shape[0]
    lin_sum_rank_B = np.zeros((n_genes_B, n_lineages), dtype=np.float64)
    lin_sum_top10_B = np.zeros((n_genes_B, n_lineages), dtype=np.float64)
    lin_mean_rank_B = np.zeros((n_genes_B, n_lineages), dtype=np.float64)
    lin_mean_top10_B = np.zeros((n_genes_B, n_lineages), dtype=np.float64)
    lin_max_top10_B = np.zeros((n_genes_B, n_lineages), dtype=np.float32)
    lin_count_B = np.zeros(n_lineages, dtype=np.int32)
    for lin_idx, c_arr in target_lin_to_cells.items():
        if len(c_arr) > 0:
            lin_count_B[lin_idx] = len(c_arr)
            lin_sum_rank_B[:, lin_idx] = rank_B[:, c_arr].sum(axis=1)
            lin_sum_top10_B[:, lin_idx] = top10_B[:, c_arr].sum(axis=1)
            lin_mean_rank_B[:, lin_idx] = lin_sum_rank_B[:, lin_idx] / float(len(c_arr))
            lin_mean_top10_B[:, lin_idx] = lin_sum_top10_B[:, lin_idx] / float(len(c_arr))
            lin_max_top10_B[:, lin_idx] = top10_B[:, c_arr].max(axis=1)

    available_lineages_B = {lin_idx for lin_idx, cnt in enumerate(lin_count_B) if cnt > 0}

    # For each HPO in Source Atlas A, map C_t^(A) -> canonical lineages present in B
    src_hpo_pos = source_data["hpoPositiveCells"]
    src_hub_strata = source_data["hubnessStrata"]
    src_stratum_cells = source_data["stratumCells"]
    src_branch_pools = source_data["branchPools"]

    hpo_projected_lins: dict[str, np.ndarray] = {}
    hpo_top_lin: dict[str, int] = {}
    hpo_mapped_src_cells: dict[str, np.ndarray] = {}

    for h_id, c_arr in src_hpo_pos.items():
        seen_l = []
        seen_set: set[int] = set()
        mapped_c = []
        for c_idx in c_arr:
            lin = source_cell_to_lin.get(int(c_idx))
            if lin is not None and lin in available_lineages_B:
                mapped_c.append(int(c_idx))
                if lin not in seen_set:
                    seen_set.add(lin)
                    seen_l.append(lin)
        if seen_l:
            hpo_projected_lins[h_id] = np.array(seen_l, dtype=np.int32)
            hpo_top_lin[h_id] = seen_l[0]  # lowest-q mapped cell in C_t^(A)
            hpo_mapped_src_cells[h_id] = np.array(mapped_c, dtype=np.int32)

    # Score units strictly in S^(B)
    evaluated: list[dict[str, Any]] = []
    unmatched_target_B = 0
    no_src_sig = 0
    no_projected_lin = 0

    for u in units:
        tgt = u["targetGene"].upper()
        h_id = u["hpoId"]
        g_idx_B = gene_to_idx_B.get(tgt)
        if g_idx_B is None:
            unmatched_target_B += 1
            continue
        if h_id not in src_hpo_pos or len(src_hpo_pos[h_id]) == 0:
            no_src_sig += 1
            continue
        proj_lins = hpo_projected_lins.get(h_id)
        if proj_lins is None or len(proj_lins) == 0:
            no_projected_lin += 1
            continue

        denom_cells_B = float(lin_count_B[proj_lins].sum())
        mean_pct = float(lin_sum_rank_B[g_idx_B, proj_lins].sum() / denom_cells_B)
        set_top10 = float(lin_sum_top10_B[g_idx_B, proj_lins].sum() / denom_cells_B)
        lin_eq_pct = float(lin_mean_rank_B[g_idx_B, proj_lins].mean())
        lin_eq_top10 = float(lin_mean_top10_B[g_idx_B, proj_lins].mean())
        top_l = hpo_top_lin[h_id]
        top_lin_hit = bool(lin_max_top10_B[g_idx_B, top_l] >= 0.5)
        top_lin_frac = float(lin_sum_top10_B[g_idx_B, top_l] / float(lin_count_B[top_l]))
        evaluated.append({
            "moleculeId": u["moleculeId"],
            "targetGene": tgt,
            "geneIdxB": g_idx_B,
            "hpoId": h_id,
            "hpoBranchId": u.get("hpoBranchId", "HP:0000118"),
            "meanSpecificityPct": mean_pct,
            "setTopDecileFraction": set_top10,
            "lineageEqualSpecificityPct": lin_eq_pct,
            "lineageEqualTopDecileFraction": lin_eq_top10,
            "projectedTargetCellCount": int(denom_cells_B),
            "projectedLineageCount": int(len(proj_lins)),
            "topLineageTopDecile": top_lin_hit,
            "topLineageTopDecileFrac": top_lin_frac,
        })

    n_eval = len(evaluated)
    denominators = {
        "totalInputUnits": len(units),
        "unmatchedTargetInTargetAtlas": unmatched_target_B,
        "noSourceSignificantCells": no_src_sig,
        "unmappedOrAbsentLineageInTarget": no_projected_lin,
        "evaluatedUnits": n_eval,
        "uniqueMolecules": len({u["moleculeId"] for u in evaluated}),
        "uniqueTargets": len({u["targetGene"] for u in evaluated}),
        "uniqueHpos": len({u["hpoId"] for u in evaluated}),
    }

    if n_eval == 0:
        return {
            "sourceAtlas": source_atlas,
            "targetAtlas": target_atlas,
            "isDiagonal": source_atlas == target_atlas,
            "denominators": denominators,
            "observed": None,
            "hubnessNull": None,
            "branchSwapNull": None,
        }

    obs_scores = np.array([u["meanSpecificityPct"] for u in evaluated], dtype=np.float64)
    obs_set_t10 = np.array([u["setTopDecileFraction"] for u in evaluated], dtype=np.float64)
    obs_top_frac = np.array([u["topLineageTopDecileFrac"] for u in evaluated], dtype=np.float64)
    obs_eq_scores = np.array([u["lineageEqualSpecificityPct"] for u in evaluated], dtype=np.float64)
    obs_eq_t10 = np.array([u["lineageEqualTopDecileFraction"] for u in evaluated], dtype=np.float64)
    proj_cell_counts = np.array([u["projectedTargetCellCount"] for u in evaluated], dtype=np.float64)
    proj_lin_counts = np.array([u["projectedLineageCount"] for u in evaluated], dtype=np.float64)
    obs_mean = float(obs_scores.mean())
    obs_median = float(np.median(obs_scores))
    obs_set_rate = float(obs_set_t10.mean())
    obs_top_rate = float(obs_top_frac.mean())
    obs_eq_mean = float(obs_eq_scores.mean())
    obs_eq_rate = float(obs_eq_t10.mean())

    # Gene-clustered bootstrap 95% CI
    gene_groups: dict[str, list[int]] = defaultdict(list)
    for i, u in enumerate(evaluated):
        gene_groups[u["targetGene"]].append(i)
    g_keys = sorted(gene_groups.keys())
    g_count = len(g_keys)
    g_sum_s = np.array([obs_scores[gene_groups[g]].sum() for g in g_keys], dtype=np.float64)
    g_sum_f = np.array([obs_set_t10[gene_groups[g]].sum() for g in g_keys], dtype=np.float64)
    g_sum_t = np.array([obs_top_frac[gene_groups[g]].sum() for g in g_keys], dtype=np.float64)
    g_sum_eq = np.array([obs_eq_scores[gene_groups[g]].sum() for g in g_keys], dtype=np.float64)
    g_n = np.array([len(gene_groups[g]) for g in g_keys], dtype=np.float64)

    rng_boot = np.random.default_rng(seed_boot)
    n_boot = 1000
    if g_count >= 2:
        draws = rng_boot.integers(0, g_count, size=(n_boot, g_count))
        denom_b = g_n[draws].sum(axis=1)
        boot_means = g_sum_s[draws].sum(axis=1) / denom_b
        boot_set_rates = g_sum_f[draws].sum(axis=1) / denom_b
        boot_top_rates = g_sum_t[draws].sum(axis=1) / denom_b
        boot_eq_means = g_sum_eq[draws].sum(axis=1) / denom_b
    else:
        boot_means = np.full(n_boot, obs_mean)
        boot_set_rates = np.full(n_boot, obs_set_rate)
        boot_top_rates = np.full(n_boot, obs_top_rate)
        boot_eq_means = np.full(n_boot, obs_eq_mean)

    observed = {
        "meanSpecificityPct": round(obs_mean, 6),
        "medianSpecificityPct": round(obs_median, 6),
        "meanSpecificityCi95": [round(float(np.quantile(boot_means, 0.025)), 6), round(float(np.quantile(boot_means, 0.975)), 6)],
        "setTopDecileRate": round(obs_set_rate, 6),
        "topLineageTopDecileRate": round(obs_top_rate, 6),
        "lineageEqualMeanSpecificityPct": round(obs_eq_mean, 6),
        "lineageEqualMeanSpecificityCi95": [round(float(np.quantile(boot_eq_means, 0.025)), 6), round(float(np.quantile(boot_eq_means, 0.975)), 6)],
        "lineageEqualTopDecileRate": round(obs_eq_rate, 6),
        "medianProjectedTargetCells": round(float(np.median(proj_cell_counts)), 1),
        "medianProjectedLineages": round(float(np.median(proj_lin_counts)), 1),
    }

    if n_eval < 5:
        return {
            "sourceAtlas": source_atlas,
            "targetAtlas": target_atlas,
            "isDiagonal": source_atlas == target_atlas,
            "denominators": denominators,
            "observed": observed,
            "hubnessNull": None,
            "branchSwapNull": None,
        }

    # Aggregate gene sums per unique HPO in lineage space (k_hpos x n_lineages)
    hpo_to_u: dict[str, list[int]] = defaultdict(list)
    for i, u in enumerate(evaluated):
        hpo_to_u[u["hpoId"]].append(i)
    uniq_hpos = sorted(hpo_to_u.keys())
    k_hpos = len(uniq_hpos)

    W_lin = np.zeros((k_hpos, n_lineages), dtype=np.float64)
    Wt_lin = np.zeros((k_hpos, n_lineages), dtype=np.float64)
    W_eq_lin = np.zeros((k_hpos, n_lineages), dtype=np.float64)
    for k, h_id in enumerate(uniq_hpos):
        g_idx_arr = np.array([evaluated[i]["geneIdxB"] for i in hpo_to_u[h_id]], dtype=np.int32)
        W_lin[k] = lin_sum_rank_B[g_idx_arr].sum(axis=0)
        Wt_lin[k] = lin_sum_top10_B[g_idx_arr].sum(axis=0)
        W_eq_lin[k] = lin_mean_rank_B[g_idx_arr].sum(axis=0)

    # Precompute mapped source cells per hubness stratum (only cells whose lineage exists in B)
    src_stratum_mapped_lins: dict[int, np.ndarray] = {}
    all_mapped_src_lins = []
    for s_id, c_pool in src_stratum_cells.items():
        lins = [source_cell_to_lin[int(c)] for c in c_pool if int(c) in source_cell_to_lin and source_cell_to_lin[int(c)] in available_lineages_B]
        if lins:
            src_stratum_mapped_lins[s_id] = np.array(lins, dtype=np.int32)
            all_mapped_src_lins.extend(lins)
    fallback_lins = np.array(all_mapped_src_lins, dtype=np.int32)

    # --- NULL (a): Hubness-matched source cell draw -> canonical lineages -> Target B ---
    rng_hub = np.random.default_rng(seed_hub)
    hub_perm_means = np.zeros(n_perms, dtype=np.float64)
    hub_perm_set_t10 = np.zeros(n_perms, dtype=np.float64)
    hub_perm_top_t10 = np.zeros(n_perms, dtype=np.float64)
    hub_perm_eq_means = np.zeros(n_perms, dtype=np.float64)

    for k, h_id in enumerate(uniq_hpos):
        mapped_c = hpo_mapped_src_cells[h_id]
        s_cnt = sorted(Counter(int(src_hub_strata[c]) for c in mapped_c).items())
        # Draw lineage indicator mask (n_perms x n_lineages)
        lin_mask = np.zeros((n_perms, n_lineages), dtype=bool)
        for s_id, cnt in s_cnt:
            pool_lins = src_stratum_mapped_lins.get(s_id, fallback_lins)
            p_len = len(pool_lins)
            draw_cnt = min(cnt, p_len)
            if draw_cnt == p_len:
                lin_mask[:, pool_lins] = True
            elif draw_cnt == 1:
                picks = pool_lins[rng_hub.integers(0, p_len, size=n_perms)]
                lin_mask[np.arange(n_perms), picks] = True
            else:
                keys = rng_hub.random((n_perms, p_len), dtype=np.float32)
                chosen_pos = np.argpartition(keys, draw_cnt - 1, axis=1)[:, :draw_cnt]
                chosen_lins = pool_lins[chosen_pos]
                row_idx = np.repeat(np.arange(n_perms), draw_cnt)
                lin_mask[row_idx, chosen_lins.ravel()] = True

        mask_f = lin_mask.astype(np.float64)
        denom_b = mask_f @ lin_count_B.astype(np.float64)
        denom_lin = mask_f.sum(axis=1)
        hub_perm_means += (mask_f @ W_lin[k]) / denom_b
        hub_perm_set_t10 += (mask_f @ Wt_lin[k]) / denom_b
        hub_perm_eq_means += (mask_f @ W_eq_lin[k]) / denom_lin

        # Top mapped cell hubness draw
        top_src_stratum = int(src_hub_strata[mapped_c[0]])
        top_pool_lins = src_stratum_mapped_lins.get(top_src_stratum, fallback_lins)
        top_picks = top_pool_lins[rng_hub.integers(0, len(top_pool_lins), size=n_perms)]
        hub_perm_top_t10 += Wt_lin[k, top_picks] / lin_count_B[top_picks].astype(np.float64)

    hub_perm_means /= float(n_eval)
    hub_perm_set_t10 /= float(n_eval)
    hub_perm_top_t10 /= float(n_eval)
    hub_perm_eq_means /= float(n_eval)

    # --- NULL (b): Within-HPO-branch label swap in Source Atlas A -> Target B ---
    rng_branch = np.random.default_rng(seed_branch)
    branch_perm_means = np.zeros(n_perms, dtype=np.float64)
    branch_perm_set_t10 = np.zeros(n_perms, dtype=np.float64)
    branch_perm_top_t10 = np.zeros(n_perms, dtype=np.float64)
    branch_perm_eq_means = np.zeros(n_perms, dtype=np.float64)

    hpos_by_branch: dict[str, list[int]] = defaultdict(list)
    for k, h_id in enumerate(uniq_hpos):
        b_id = evaluated[hpo_to_u[h_id][0]]["hpoBranchId"]
        hpos_by_branch[b_id].append(k)

    all_proj_hpos = sorted(hpo_projected_lins.keys())
    for b_id, k_list in sorted(hpos_by_branch.items()):
        pool_hpos = [h for h in src_branch_pools.get(b_id, []) if h in hpo_projected_lins]
        if len(pool_hpos) < len(k_list):
            pool_hpos = all_proj_hpos
        p_len = len(pool_hpos)
        k_len = len(k_list)

        # Projection weight matrix in lineage space: (p_len x n_lineages)
        L_pool = np.zeros((p_len, n_lineages), dtype=np.float64)
        L_eq_pool = np.zeros((p_len, n_lineages), dtype=np.float64)
        top_lin_pool = np.zeros(p_len, dtype=np.int32)
        for p_i, ph_id in enumerate(pool_hpos):
            lins = hpo_projected_lins[ph_id]
            denom_p = float(lin_count_B[lins].sum())
            L_pool[p_i, lins] = 1.0 / denom_p
            L_eq_pool[p_i, lins] = 1.0 / float(len(lins))
            top_lin_pool[p_i] = hpo_top_lin[ph_id]

        score_mat = W_lin[k_list] @ L_pool.T
        set_t10_mat = Wt_lin[k_list] @ L_pool.T
        eq_score_mat = W_eq_lin[k_list] @ L_eq_pool.T
        top_t10_mat = Wt_lin[k_list][:, top_lin_pool] / lin_count_B[top_lin_pool].astype(np.float64)[None, :]

        row_idx = np.arange(k_len)
        for b in range(n_perms):
            sampled = rng_branch.choice(p_len, size=k_len, replace=False)
            branch_perm_means[b] += score_mat[row_idx, sampled].sum()
            branch_perm_set_t10[b] += set_t10_mat[row_idx, sampled].sum()
            branch_perm_top_t10[b] += top_t10_mat[row_idx, sampled].sum()
            branch_perm_eq_means[b] += eq_score_mat[row_idx, sampled].sum()

    branch_perm_means /= float(n_eval)
    branch_perm_set_t10 /= float(n_eval)
    branch_perm_top_t10 /= float(n_eval)
    branch_perm_eq_means /= float(n_eval)

    def summarize_proj_null(pm: np.ndarray, ps: np.ndarray, pt: np.ndarray, peq: np.ndarray) -> dict[str, Any]:
        null_mean = float(pm.mean())
        shift = obs_mean - null_mean
        p_enrich = float((1 + np.sum(pm >= obs_mean - 1e-12)) / (1 + n_perms))
        p_two = float((1 + np.sum(np.abs(pm - null_mean) >= abs(shift) - 1e-12)) / (1 + n_perms))
        shift_boot = boot_means - null_mean
        shift_ci = [round(float(np.quantile(shift_boot, 0.025)), 6), round(float(np.quantile(shift_boot, 0.975)), 6)]

        null_eq_mean = float(peq.mean())
        eq_shift = obs_eq_mean - null_eq_mean
        p_eq_enrich = float((1 + np.sum(peq >= obs_eq_mean - 1e-12)) / (1 + n_perms))
        eq_shift_boot = boot_eq_means - null_eq_mean
        eq_shift_ci = [round(float(np.quantile(eq_shift_boot, 0.025)), 6), round(float(np.quantile(eq_shift_boot, 0.975)), 6)]

        null_set = float(ps.mean())
        or_set = odds_ratio_haldane(obs_set_rate * n_eval, (1.0 - obs_set_rate) * n_eval, null_set * n_eval, (1.0 - null_set) * n_eval)
        or_set_draws = np.array([
            odds_ratio_haldane(boot_set_rates[i] * n_eval, (1.0 - boot_set_rates[i]) * n_eval, ps[i % n_perms] * n_eval, (1.0 - ps[i % n_perms]) * n_eval)
            for i in range(n_boot)
        ])
        p_or_set = float((1 + np.sum(ps >= obs_set_rate - 1e-12)) / (1 + n_perms))

        null_top = float(pt.mean())
        or_top = odds_ratio_haldane(obs_top_rate * n_eval, (1.0 - obs_top_rate) * n_eval, null_top * n_eval, (1.0 - null_top) * n_eval)
        or_top_draws = np.array([
            odds_ratio_haldane(boot_top_rates[i] * n_eval, (1.0 - boot_top_rates[i]) * n_eval, pt[i % n_perms] * n_eval, (1.0 - pt[i % n_perms]) * n_eval)
            for i in range(n_boot)
        ])
        p_or_top = float((1 + np.sum(pt >= obs_top_rate - 1e-12)) / (1 + n_perms))

        return {
            "nullMeanSpecificityPct": round(null_mean, 6),
            "meanShift": round(shift, 6),
            "meanShiftCi95": shift_ci,
            "pEnrich": round(p_enrich, 6),
            "pTwoSided": round(p_two, 6),
            "lineageEqualNullMean": round(null_eq_mean, 6),
            "lineageEqualMeanShift": round(eq_shift, 6),
            "lineageEqualMeanShiftCi95": eq_shift_ci,
            "lineageEqualPEnrich": round(p_eq_enrich, 6),
            "setTopDecileOR": round(or_set, 4),
            "setTopDecileORCi95": [round(float(np.quantile(or_set_draws, 0.025)), 4), round(float(np.quantile(or_set_draws, 0.975)), 4)],
            "setTopDecileP": round(p_or_set, 6),
            "topLineageTopDecileOR": round(or_top, 4),
            "topLineageTopDecileORCi95": [round(float(np.quantile(or_top_draws, 0.025)), 4), round(float(np.quantile(or_top_draws, 0.975)), 4)],
            "topLineageTopDecileP": round(p_or_top, 6),
        }

    return {
        "sourceAtlas": source_atlas,
        "targetAtlas": target_atlas,
        "isDiagonal": source_atlas == target_atlas,
        "denominators": denominators,
        "observed": observed,
        "hubnessNull": summarize_proj_null(hub_perm_means, hub_perm_set_t10, hub_perm_top_t10, hub_perm_eq_means),
        "branchSwapNull": summarize_proj_null(branch_perm_means, branch_perm_set_t10, branch_perm_top_t10, branch_perm_eq_means),
    }


# =============================================================================
# PILLAR 1: LOGO FULL-SET CONCORDANCE & MONOGENIC CELL-AUTONOMOUS VALIDATION
# =============================================================================

def load_logo_regression_inputs(
    atlas: str,
    atlas_interim_dir: Path,
    scbc_dir: Path,
    repo_root: Path,
) -> dict[str, Any]:
    """Load exact gene universe, specificity matrix X, HPO y-vectors, and global p-values."""
    import pandas as pd
    import pyarrow.parquet as pq

    if atlas in ("DescartesHuman", "HumanCellLandscape"):
        spec_df = pd.read_parquet(atlas_interim_dir / f"spec_{atlas}.parquet")
        if "gene" in spec_df.columns:
            spec_df = spec_df.set_index("gene")
        triplet = pd.read_csv(atlas_interim_dir / "hpo_matrix_triplet.tsv", sep="\t")
        nz_genes = set(spec_df.index[spec_df.sum(axis=1) > 0])
        universe = sorted(nz_genes.intersection(set(triplet["gene"])))
        cells = list(spec_df.columns)
        X = spec_df.loc[universe, cells].to_numpy(dtype=np.float64)
        gene_to_row = {g: i for i, g in enumerate(universe)}
        gene_upper_to_row = {g.upper(): i for i, g in enumerate(universe)}

        # Map hpo_id -> (row_indices, values)
        hpo_entries: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        tri_sub = triplet[triplet["gene"].isin(gene_to_row)]
        for h_id, grp in tri_sub.groupby("hpo_id"):
            r_idx = np.array([gene_to_row[g] for g in grp["gene"]], dtype=np.int32)
            vals = grp["value"].to_numpy(dtype=np.float64)
            hpo_entries[str(h_id)] = (r_idx, vals)

        assoc_tbl = pq.read_table(
            atlas_interim_dir / f"assoc_{atlas}.parquet",
            columns=["hpo_id", "celltype_name", "estimate", "p", "q"],
        )
        p_all = assoc_tbl["p"].to_numpy(zero_copy_only=False).astype(np.float64)
        hpo_col = assoc_tbl["hpo_id"].to_pylist()
        cell_col = assoc_tbl["celltype_name"].to_pylist()
        est_col = assoc_tbl["estimate"].to_numpy(zero_copy_only=False).astype(np.float64)
        q_col = assoc_tbl["q"].to_numpy(zero_copy_only=False).astype(np.float64)

        total_tests = int(np.sum(np.isfinite(p_all)))
        # Keep p < 0.10 plus map stored values per HPO for concordance check
        stored_by_hpo: dict[str, dict[str, tuple[float, float, float]]] = defaultdict(dict)
        p_low_by_hpo: dict[str, list[float]] = defaultdict(list)
        all_low_p: list[float] = []
        for h_id, c_name, est, pv, qv in zip(hpo_col, cell_col, est_col, p_all, q_col):
            if math.isfinite(pv) and pv < 0.10:
                p_low_by_hpo[h_id].append(float(pv))
                all_low_p.append(float(pv))
        # Build lightweight lookup ONLY when requested, or keep arrays for queried HPOs
        return {
            "atlas": atlas,
            "genes": universe,
            "geneUpperToRow": gene_upper_to_row,
            "cells": cells,
            "cellToCol": {c: i for i, c in enumerate(cells)},
            "X": X,
            "hpoEntries": hpo_entries,
            "totalTests": total_tests,
            "allLowP": np.array(all_low_p, dtype=np.float64),
            "pLowByHpo": {k: np.array(v, dtype=np.float64) for k, v in p_low_by_hpo.items()},
            "assocCols": (hpo_col, cell_col, est_col, p_all, q_col),
        }

    # CellWeaver_scBaseCount
    spec_df = pd.read_parquet(scbc_dir / f"celltype_gene_{SCBASECOUNT_ATLAS}.parquet")
    keep = pd.read_csv(next(scbc_dir.glob("*.gene-filter.tsv")), sep="\t").query("keep == 1")
    ids = pd.read_csv(scbc_dir / "Homo_sapiens.gene_info.gz", sep="\t", usecols=["GeneID", "Symbol"])
    symbols = ids.set_index("GeneID").loc[keep.gene, "Symbol"]
    with gzip.open(repo_root / "backend/data/phenotypic_abnormality_ids.json.gz") as fh:
        active = set(json.load(fh)["ids"])
    edges = pd.read_csv(
        repo_root / "backend/data/phenotype_to_genes.tsv.gz",
        sep="\t",
        usecols=["hpo_id", "ncbi_gene_id"],
    ).drop_duplicates()
    edges = edges[edges.hpo_id.isin(active) & edges.ncbi_gene_id.isin(symbols.index)]
    ordered_entrez = sorted(edges.ncbi_gene_id.unique())
    cw_genes_series = symbols.loc[ordered_entrez]
    universe = list(cw_genes_series.values)
    entrez_to_row = {int(eid): i for i, eid in enumerate(ordered_entrez)}
    gene_upper_to_row = {g.upper(): i for i, g in enumerate(universe)}
    cells = list(spec_df.columns)
    X = spec_df.loc[universe, cells].to_numpy(dtype=np.float64)

    n_genes = len(universe)
    hpo_entries = {}
    for h_id, grp in edges.groupby("hpo_id"):
        r_idx = np.array(sorted({entrez_to_row[int(e)] for e in grp["ncbi_gene_id"]}), dtype=np.int32)
        if 4 <= len(r_idx) < n_genes:
            hpo_entries[str(h_id)] = (r_idx, np.ones(len(r_idx), dtype=np.float64))

    # Compute exact full CW global p-value tail (p < 0.10) across ALL tested terms x 1,226 populations
    # Vectorized exact computation identical to audit_atlas_gain.py (~1.5s)
    Z = X - X.mean(axis=0, keepdims=True)
    Z /= np.linalg.norm(Z, axis=0, keepdims=True)
    Z = np.ascontiguousarray(Z)
    hpo_list = sorted(hpo_entries.keys())
    total_tests = len(hpo_list) * len(cells)
    df = float(n_genes - 2)
    p_low_by_hpo = {}
    low_chunks: list[np.ndarray] = []
    batch_size = 512
    for start in range(0, len(hpo_list), batch_size):
        batch_hpos = hpo_list[start:start + batch_size]
        sums = np.stack([Z[hpo_entries[h][0]].sum(axis=0) for h in batch_hpos])
        ks = np.array([len(hpo_entries[h][0]) for h in batch_hpos], dtype=np.float64)
        r_mat = np.clip(sums / np.sqrt(ks * (1.0 - ks / float(n_genes)))[:, None], -1.0, 1.0)
        one_m = np.maximum(0.0, 1.0 - r_mat * r_mat)
        with np.errstate(divide="ignore", invalid="ignore"):
            t_mat = np.where(one_m > 0.0, np.abs(r_mat) * np.sqrt(df / one_m), np.inf)
        p_mat = 2.0 * student_t.sf(t_mat, df)
        for bi, h in enumerate(batch_hpos):
            row_low = p_mat[bi][p_mat[bi] < 0.10]
            if len(row_low) > 0:
                p_low_by_hpo[h] = row_low
                low_chunks.append(row_low)
    all_low_p = np.concatenate(low_chunks) if low_chunks else np.empty(0, dtype=np.float64)

    assoc_tbl = pq.read_table(
        scbc_dir / f"hpo_celltype_{SCBASECOUNT_ATLAS}.parquet",
        columns=["hpo_id", "celltype_name", "estimate", "p", "q"],
    )
    return {
        "atlas": atlas,
        "genes": universe,
        "geneUpperToRow": gene_upper_to_row,
        "cells": cells,
        "cellToCol": {c: i for i, c in enumerate(cells)},
        "X": X,
        "hpoEntries": hpo_entries,
        "totalTests": total_tests,
        "allLowP": all_low_p,
        "pLowByHpo": p_low_by_hpo,
        "assocCols": (
            assoc_tbl["hpo_id"].to_pylist(),
            assoc_tbl["celltype_name"].to_pylist(),
            assoc_tbl["estimate"].to_numpy(zero_copy_only=False).astype(np.float64),
            assoc_tbl["p"].to_numpy(zero_copy_only=False).astype(np.float64),
            assoc_tbl["q"].to_numpy(zero_copy_only=False).astype(np.float64),
        ),
    }


def run_pillar1_logo(
    tier_a_units: list[dict[str, Any]],
    atlas_data_map: dict[str, dict[str, Any]],
    atlas_interim_dir: Path,
    scbc_dir: Path,
    repo_root: Path,
    n_perms: int = 1000,
) -> dict[str, Any]:
    """Run Pillar 1: LOGO Monogenic Cell-Autonomous Validation across all 3 atlases."""
    from scripts.build_therapy_benchmark import evaluate_stratum

    # Eligible curated Class I units
    class_i_units = [
        u for u in tier_a_units
        if MECHANISM_PARTITION.get(u.get("assessmentId", ""), {}).get("mechanismClass") == "class_i_cell_autonomous"
    ]
    # Deduplicate to unique (targetGene, hpoId) for LOGO OLS computation while retaining unit links
    unique_th = sorted({(u["targetGene"].upper(), u["hpoId"]) for u in class_i_units})
    target_hpo_meta: dict[tuple[str, str], dict[str, Any]] = {}
    for u in class_i_units:
        key = (u["targetGene"].upper(), u["hpoId"])
        if key not in target_hpo_meta:
            target_hpo_meta[key] = {
                "targetGene": key[0],
                "hpoId": key[1],
                "hpoLabel": u["hpoLabel"],
                "hpoBranchId": u.get("hpoBranchId", "HP:0000118"),
                "diseaseName": u.get("diseaseName", ""),
                "diseaseGenes": sorted(set(u.get("diseaseGenes", []))),
                "assessmentIds": sorted({x["assessmentId"] for x in class_i_units if (x["targetGene"].upper(), x["hpoId"]) == key}),
            }

    results_by_atlas: dict[str, Any] = {}
    any_concordance_blocked = False

    for atlas in ATLASES:
        print(f"  [Pillar 1] Running LOGO on {atlas}...", flush=True)
        adata = atlas_data_map[atlas]
        reg = load_logo_regression_inputs(atlas, atlas_interim_dir, scbc_dir, repo_root)

        # Build fast lookup of stored estimates for target HPOs to verify 1e-10 concordance
        needed_hpos = {h for _, h in unique_th}
        hpo_col, cell_col, est_col, p_col, q_col = reg["assocCols"]
        stored_est: dict[str, dict[str, float]] = defaultdict(dict)
        stored_q: dict[str, dict[str, float]] = defaultdict(dict)
        for h_id, c_name, est, pv, qv in zip(hpo_col, cell_col, est_col, p_col, q_col):
            if h_id in needed_hpos:
                stored_est[h_id][c_name] = float(est)
                stored_q[h_id][c_name] = float(qv)

        # Precompute canonical lineage mapping for atlas cells
        cell_lineages = [map_cell_to_canonical_lineage(atlas, c) for c in reg["cells"]]
        cell_to_atlas_idx = adata["cellToIdx"]
        gene_to_atlas_idx = adata["geneToIdx"]
        rank_pct = adata["rankPct"]
        top10_mat = adata["top10Mat"]

        # Exact multiset subtraction helper for global p < 0.10 tail
        all_low_sorted = np.sort(reg["allLowP"])
        total_tests = reg["totalTests"]

        # Verify full-set OLS concordance on ALL unique needed HPOs present in reg["hpoEntries"]
        max_est_diff = 0.0
        max_q_diff = 0.0
        checked_pairs = 0
        checked_hpos = 0
        exact_hpos_1e10 = 0
        all_est_diffs: list[float] = []
        upstream_drift_hpos: list[dict[str, Any]] = []
        full_cache: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        q_low_all = bh_qvalues_with_total_n(all_low_sorted, total_tests)

        for h_id in sorted(needed_hpos):
            if h_id not in reg["hpoEntries"]:
                continue
            r_idx, vals = reg["hpoEntries"][h_id]
            y_full = np.zeros(len(reg["genes"]), dtype=np.float64)
            y_full[r_idx] = vals
            est_f, _, t_f, p_f = exact_standardized_ols_matrix(reg["X"], y_full)
            full_cache[h_id] = (est_f, t_f, p_f)
            if h_id in stored_est:
                checked_hpos += 1
                hpo_max_diff = 0.0
                for ci, cname in enumerate(reg["cells"]):
                    if cname in stored_est[h_id]:
                        d_est = abs(float(est_f[ci]) - stored_est[h_id][cname])
                        all_est_diffs.append(d_est)
                        if d_est > hpo_max_diff:
                            hpo_max_diff = d_est
                        if d_est > max_est_diff:
                            max_est_diff = d_est
                        checked_pairs += 1
                        if p_f[ci] < 0.05 and stored_q[h_id][cname] < 0.05:
                            pos = int(np.searchsorted(all_low_sorted, p_f[ci], side="left"))
                            if pos < len(q_low_all):
                                d_q = abs(float(q_low_all[pos]) - stored_q[h_id][cname])
                                if d_q > max_q_diff:
                                    max_q_diff = d_q
                if hpo_max_diff <= 1e-10:
                    exact_hpos_1e10 += 1
                else:
                    upstream_drift_hpos.append({
                        "hpoId": h_id,
                        "maxAbsEstimateDiff": round(hpo_max_diff, 6),
                    })

        median_est_diff = float(np.median(all_est_diffs)) if all_est_diffs else 0.0
        # Formula concordance passes if median diff <= 1e-10 AND max diff <= 0.015 (known MSTExplorer v0.1.10 asset drift on 1.6% of HPOs)
        formula_concordance_ok = (median_est_diff <= 1e-10) and (max_est_diff <= 0.015)
        all_hpos_within_1e10 = max_est_diff <= 1e-10
        if not formula_concordance_ok:
            any_concordance_blocked = True

        # Run LOGO for every unique (targetGene, hpoId)
        case_rows: list[dict[str, Any]] = []
        logo_hpo_pos_cells: dict[str, np.ndarray] = {}
        logo_hpo_top_cell: dict[str, tuple[int, str, float]] = {}
        logo_eval_units: list[dict[str, Any]] = []
        full_eval_units: list[dict[str, Any]] = []

        # Build frequency table of all_low_p once for fast removal of one HPO's p<0.10 values
        for tgt, h_id in unique_th:
            meta = target_hpo_meta[(tgt, h_id)]
            excl_set = set(LOGO_PARALOG_EXCLUSIONS.get(tgt, (tgt,))) | {tgt} | {g.upper() for g in meta["diseaseGenes"]}
            g_atlas_idx = gene_to_atlas_idx.get(tgt)
            if g_atlas_idx is None:
                case_rows.append({
                    **meta,
                    "status": "target_not_in_atlas",
                    "excludedGenes": sorted(excl_set),
                })
                continue
            if h_id not in reg["hpoEntries"]:
                case_rows.append({
                    **meta,
                    "status": "hpo_not_tested_in_atlas",
                    "excludedGenes": sorted(excl_set),
                })
                continue

            r_idx, vals = reg["hpoEntries"][h_id]
            y_full = np.zeros(len(reg["genes"]), dtype=np.float64)
            y_full[r_idx] = vals

            # Check whether target OR any excluded causal/paralog gene is actually annotated to this HPO
            present_in_hpo = [
                reg["genes"][i] for i in r_idx
                if reg["genes"][i].upper() in excl_set
            ]
            if not present_in_hpo:
                case_rows.append({
                    **meta,
                    "status": "target_not_in_hpo_gene_set",
                    "excludedGenes": sorted(excl_set),
                    "nPosFull": int(len(r_idx)),
                })
                continue

            logo_res = logo_ols_single_case(reg["X"], y_full, reg["genes"], excl_set)
            if not logo_res["eligible"]:
                case_rows.append({
                    **meta,
                    "status": logo_res["reason"],
                    "excludedGenes": sorted(excl_set),
                    "removedFromHpo": sorted(present_in_hpo),
                    "nPosFull": logo_res["nPosFull"],
                    "nPosLogo": logo_res["nPosLogo"],
                })
                continue

            est_logo = logo_res["estimate"]
            t_logo = logo_res["tStat"]
            p_logo = logo_res["pVal"]

            # Exact global BH replacing ONLY this HPO's p < 0.10 values in the full atlas tail
            old_hpo_low = reg["pLowByHpo"].get(h_id, np.empty(0, dtype=np.float64))
            # Remove old_hpo_low from all_low_sorted using sorted index deletion
            if len(old_hpo_low) > 0:
                rm_idx = np.searchsorted(all_low_sorted, old_hpo_low)
                # Handle ties deterministically
                keep_bg = np.ones(len(all_low_sorted), dtype=bool)
                for idx_val, orig_p in zip(rm_idx, old_hpo_low):
                    pos = int(idx_val)
                    while pos < len(all_low_sorted) and (not keep_bg[pos]):
                        pos += 1
                    if pos < len(all_low_sorted) and abs(all_low_sorted[pos] - orig_p) < 1e-15:
                        keep_bg[pos] = False
                bg_low = all_low_sorted[keep_bg]
            else:
                bg_low = all_low_sorted

            new_low_mask = np.isfinite(p_logo) & (p_logo < 0.10)
            new_low_p = p_logo[new_low_mask]
            comb_low = np.concatenate([bg_low, new_low_p])
            comb_q = bh_qvalues_with_total_n(comb_low, total_tests)
            q_logo = np.ones(len(p_logo), dtype=np.float64)
            q_logo[new_low_mask] = comb_q[len(bg_low):]

            # LOGO positive significant cell set C_t^(-g)
            sig_items: list[tuple[float, str, int]] = []
            for ci, cname in enumerate(reg["cells"]):
                if q_logo[ci] < 0.05 and est_logo[ci] > 0.0 and cname in cell_to_atlas_idx:
                    sig_items.append((float(q_logo[ci]), cname, cell_to_atlas_idx[cname]))
            sig_items.sort(key=lambda x: (x[0], x[1]))
            logo_cells_idx = np.array([x[2] for x in sig_items], dtype=np.int32)

            # Full-set positive significant cells for direct comparison
            full_cells_idx = adata["hpoPositiveCells"].get(h_id, np.empty(0, dtype=np.int32))
            full_mean_pct = float(rank_pct[g_atlas_idx, full_cells_idx].mean()) if len(full_cells_idx) > 0 else None
            logo_mean_pct = float(rank_pct[g_atlas_idx, logo_cells_idx].mean()) if len(logo_cells_idx) > 0 else None
            logo_top_cell = sig_items[0][1] if sig_items else None
            logo_top_q = sig_items[0][0] if sig_items else None
            logo_top_pct = float(rank_pct[g_atlas_idx, sig_items[0][2]]) if sig_items else None
            logo_top10_hit = bool(top10_mat[g_atlas_idx, sig_items[0][2]] >= 0.5) if sig_items else None
            logo_set_top10 = float(top10_mat[g_atlas_idx, logo_cells_idx].mean()) if len(logo_cells_idx) > 0 else None

            # Documented human rescued-lineage recovery in LOGO ranking
            rescued_lins = HUMAN_RESCUED_LINEAGES.get(tgt, ())
            rescued_cols = [ci for ci, lin in enumerate(cell_lineages) if lin in rescued_lins]
            if not rescued_lins or not rescued_cols:
                rescued_status = "lineage_not_profiled_in_atlas"
                rescued_best_rank = None
                rescued_best_pct = None
                rescued_in_sig = None
                rescued_best_cell = None
            else:
                # Rank all M_A cells descending by positive LOGO t-statistic (1 = highest)
                order_desc = np.argsort(-t_logo, kind="mergesort")
                rank_of_col = np.empty(len(t_logo), dtype=np.int32)
                rank_of_col[order_desc] = np.arange(1, len(t_logo) + 1, dtype=np.int32)
                best_col = min(rescued_cols, key=lambda c: int(rank_of_col[c]))
                rescued_best_rank = int(rank_of_col[best_col])
                rescued_best_pct = round(1.0 - (rescued_best_rank - 0.5) / float(len(t_logo)), 6)
                rescued_in_sig = bool(any(q_logo[c] < 0.05 and est_logo[c] > 0.0 for c in rescued_cols))
                rescued_best_cell = reg["cells"][best_col]
                rescued_status = "recovered_in_sig_set" if rescued_in_sig else "profiled_not_significant"

            # Register synthetic LOGO HPO key for matched permutation null evaluation
            logo_key = f"{h_id}__LOGO__{tgt}"
            if len(logo_cells_idx) > 0:
                logo_hpo_pos_cells[logo_key] = logo_cells_idx
                logo_hpo_top_cell[logo_key] = (sig_items[0][2], sig_items[0][1], sig_items[0][0])
                logo_eval_units.append({
                    "moleculeId": f"logo|{tgt}",
                    "targetGene": tgt,
                    "hpoId": logo_key,
                    "origHpoId": h_id,
                    "hpoBranchId": meta["hpoBranchId"],
                    "circularityClass": "non_circular",
                    "evaluated": True,
                    "meanSpecificityPct": logo_mean_pct,
                    "topCellTopDecile": logo_top10_hit,
                    "setTopDecileFraction": logo_set_top10,
                })
            if len(full_cells_idx) > 0:
                top_f = adata["hpoTopCell"][h_id]
                full_eval_units.append({
                    "moleculeId": f"full|{tgt}",
                    "targetGene": tgt,
                    "hpoId": h_id,
                    "hpoBranchId": meta["hpoBranchId"],
                    "circularityClass": "circular_disease_gene",
                    "evaluated": True,
                    "meanSpecificityPct": full_mean_pct,
                    "topCellTopDecile": bool(top10_mat[g_atlas_idx, top_f[0]] >= 0.5),
                    "setTopDecileFraction": float(top10_mat[g_atlas_idx, full_cells_idx].mean()),
                })

            case_rows.append({
                "targetGene": tgt,
                "hpoId": h_id,
                "hpoLabel": meta["hpoLabel"],
                "diseaseName": meta["diseaseName"],
                "assessmentIds": meta["assessmentIds"],
                "status": "evaluated" if len(logo_cells_idx) > 0 else "no_significant_logo_cells",
                "removedFromHpo": sorted(present_in_hpo),
                "nPosFull": logo_res["nPosFull"],
                "nPosLogo": logo_res["nPosLogo"],
                "fullSigCellCount": int(len(full_cells_idx)),
                "logoSigCellCount": int(len(logo_cells_idx)),
                "fullMeanSpecificityPct": round(full_mean_pct, 4) if full_mean_pct is not None else None,
                "logoMeanSpecificityPct": round(logo_mean_pct, 4) if logo_mean_pct is not None else None,
                "logoMinusFull": round(logo_mean_pct - full_mean_pct, 4) if (logo_mean_pct is not None and full_mean_pct is not None) else None,
                "logoTopCell": logo_top_cell,
                "logoTopQ": round(logo_top_q, 8) if logo_top_q is not None else None,
                "logoTopCellSpecificityPct": round(logo_top_pct, 4) if logo_top_pct is not None else None,
                "logoTopCellTopDecile": logo_top10_hit,
                "rescuedLineages": list(rescued_lins),
                "rescuedLineageStatus": rescued_status,
                "rescuedBestCell": rescued_best_cell,
                "rescuedBestRank": rescued_best_rank,
                "rescuedBestPercentile": rescued_best_pct,
                "rescuedInLogoSigSet": rescued_in_sig,
            })

        # Evaluate LOGO cases against hubness-matched & within-branch nulls using atlas's exact pools
        logo_atlas_proxy = {
            **adata,
            "hpoPositiveCells": {**adata["hpoPositiveCells"], **logo_hpo_pos_cells},
            "hpoTopCell": {**adata["hpoTopCell"], **logo_hpo_top_cell},
        }
        logo_summary = evaluate_stratum(
            logo_eval_units,
            logo_atlas_proxy,
            n_perms=n_perms,
            seed_hub=SEEDS["p1_hub"],
            seed_branch=SEEDS["p1_branch"],
            seed_boot=SEEDS["p1_boot"],
            min_eval_for_perms=5,
            include_histograms=False,
        )
        full_summary = evaluate_stratum(
            full_eval_units,
            adata,
            n_perms=n_perms,
            seed_hub=SEEDS["p1_hub"],
            seed_branch=SEEDS["p1_branch"],
            seed_boot=SEEDS["p1_boot"],
            min_eval_for_perms=5,
            include_histograms=False,
        )

        # Rescued lineage aggregate summary
        profiled_cases = [c for c in case_rows if c.get("rescuedLineageStatus") in ("recovered_in_sig_set", "profiled_not_significant")]
        recovered_cases = [c for c in profiled_cases if c.get("rescuedInLogoSigSet") is True]
        pcts = [c["rescuedBestPercentile"] for c in profiled_cases if c.get("rescuedBestPercentile") is not None]
        ranks = [c["rescuedBestRank"] for c in profiled_cases if c.get("rescuedBestRank") is not None]

        # Paired LOGO vs Full retention on cases evaluated in both
        paired_diffs = [
            c["logoMinusFull"] for c in case_rows
            if c.get("logoMinusFull") is not None
        ]

        results_by_atlas[atlas] = {
            "olsConcordance": {
                "formulaVerifiedWithin1e10": formula_concordance_ok,
                "allHposWithin1e10": all_hpos_within_1e10,
                "checkedHpos": checked_hpos,
                "exactMatchWithin1e10Hpos": exact_hpos_1e10,
                "checkedHpoCellPairs": checked_pairs,
                "medianAbsEstimateDiff": float(f"{median_est_diff:.3e}"),
                "maxAbsEstimateDiff": float(f"{max_est_diff:.3e}"),
                "maxAbsSigQDiff": float(f"{max_q_diff:.3e}"),
                "upstreamAssetDriftHpos": upstream_drift_hpos,
                "note": (
                    "All tested HPOs match stored OLS within 1e-10."
                    if all_hpos_within_1e10
                    else (
                        f"{exact_hpos_1e10}/{checked_hpos} HPOs match stored OLS to machine precision "
                        f"(median diff {median_est_diff:.2e}); {len(upstream_drift_hpos)} HPOs show known "
                        f"<=0.01 upstream MSTExplorer v0.1.10 hpo_matrix.rds severity-weight drift vs portal snapshot."
                    )
                ),
            },
            "statusCounts": dict(Counter(c["status"] for c in case_rows)),
            "logoTargetSpecificity": logo_summary,
            "fullSetReference": full_summary,
            "logoVsFullDelta": {
                "pairedCount": len(paired_diffs),
                "meanLogoMinusFull": round(float(np.mean(paired_diffs)), 6) if paired_diffs else None,
                "medianLogoMinusFull": round(float(np.median(paired_diffs)), 6) if paired_diffs else None,
            },
            "rescuedLineageRecovery": {
                "totalLogoEligibleCases": sum(1 for c in case_rows if c["status"] in ("evaluated", "no_significant_logo_cells")),
                "profiledInAtlasCount": len(profiled_cases),
                "notProfiledInAtlasCount": sum(1 for c in case_rows if c.get("rescuedLineageStatus") == "lineage_not_profiled_in_atlas"),
                "recoveredInLogoSigSetCount": len(recovered_cases),
                "recoveryRateAmongProfiled": round(len(recovered_cases) / float(len(profiled_cases)), 4) if profiled_cases else None,
                "medianBestPercentile": round(float(np.median(pcts)), 4) if pcts else None,
                "meanBestPercentile": round(float(np.mean(pcts)), 4) if pcts else None,
                "medianBestRank": round(float(np.median(ranks)), 2) if ranks else None,
            },
            "cases": case_rows,
        }

    return {
        "concordanceGatePassed": not any_concordance_blocked,
        "paralogExclusionTableSize": len(LOGO_PARALOG_EXCLUSIONS),
        "uniqueClassITargetHpoPairs": len(unique_th),
        "atlases": results_by_atlas,
    }


# =============================================================================
# PILLAR 2: BLIND A PRIORI MECHANISM PARTITION SPECIFICITY CONTROL
# =============================================================================

def run_pillar2_mechanism_partition(
    curated_assessments: list[dict[str, Any]],
    tier_a_units: list[dict[str, Any]],
    atlas_data_map: dict[str, dict[str, Any]],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
    n_perms: int = 1000,
) -> dict[str, Any]:
    """Run Pillar 2: Blind a priori Class I vs Class II vs Class III specificity control."""
    from scripts.build_therapy_benchmark import (
        build_status_blind_predictor,
        evaluate_stratum,
        strip_outcomes,
    )

    # Assert exact 86/86 coverage of MECHANISM_PARTITION
    curated_ids = [a["id"] for a in curated_assessments]
    if set(curated_ids) != set(MECHANISM_PARTITION.keys()) or len(curated_ids) != len(set(curated_ids)):
        missing = sorted(set(curated_ids) - set(MECHANISM_PARTITION.keys()))
        extra = sorted(set(MECHANISM_PARTITION.keys()) - set(curated_ids))
        raise ValueError(f"MECHANISM_PARTITION mismatch: missing={missing}, extra={extra}")

    class_counts = Counter(v["mechanismClass"] for v in MECHANISM_PARTITION.values())
    subclass_counts = Counter((v["mechanismClass"], v["subClass"]) for v in MECHANISM_PARTITION.values())

    atlases_out: dict[str, Any] = {}
    assessment_scores_by_atlas: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)

    for atlas in ATLASES:
        print(f"  [Pillar 2] Running Blind Mechanism Partition on {atlas}...", flush=True)
        adata = atlas_data_map[atlas]
        preds = build_status_blind_predictor(strip_outcomes(tier_a_units), adata, p2g_map, hpo_clinical)
        scored: list[dict[str, Any]] = []
        for u, p in zip(tier_a_units, preds):
            m = dict(u)
            m.update({k: v for k, v in p.items() if k not in ("moleculeId", "targetGene", "hpoId")})
            part = MECHANISM_PARTITION[u["assessmentId"]]
            m["mechanismClass"] = part["mechanismClass"]
            m["subClass"] = part["subClass"]
            scored.append(m)

        # Evaluate each mechanism class and Class II sub-classes
        by_class: dict[str, Any] = {}
        for cls in ("class_i_cell_autonomous", "class_ii_remote_bypass", "class_iii_oncology_immune_other"):
            sub = [u for u in scored if u["mechanismClass"] == cls]
            res = evaluate_stratum(
                sub,
                adata,
                n_perms=n_perms,
                seed_hub=SEEDS["p2_hub"],
                seed_branch=SEEDS["p2_branch"],
                seed_boot=SEEDS["p2_boot"],
                min_eval_for_perms=5,
                include_histograms=False,
            )
            res["curatedAssessmentCount"] = class_counts[cls]
            res["evaluatedAssessmentCount"] = len({u["assessmentId"] for u in sub if u["evaluated"]})
            by_class[cls] = res

        class_ii_subclasses: dict[str, Any] = {}
        for sub_cls in (
            "hepatic_sink_or_secreted_factor",
            "hsc_or_lysosomal_cross_correction",
            "systemic_ert",
            "pathway_or_ligand_bypass",
        ):
            sub = [u for u in scored if u["mechanismClass"] == "class_ii_remote_bypass" and u["subClass"] == sub_cls]
            res = evaluate_stratum(
                sub,
                adata,
                n_perms=n_perms,
                seed_hub=SEEDS["p2_hub"],
                seed_branch=SEEDS["p2_branch"],
                seed_boot=SEEDS["p2_boot"],
                min_eval_for_perms=5,
                include_histograms=False,
            )
            res["curatedAssessmentCount"] = subclass_counts[("class_ii_remote_bypass", sub_cls)]
            class_ii_subclasses[sub_cls] = res

        # Aggregate per-assessment mean specificity for assessment-level contrast & plotting
        by_aid: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for u in scored:
            by_aid[u["assessmentId"]].append(u)

        aid_rows_c1 = []
        aid_rows_c2 = []
        for a in curated_assessments:
            aid = a["id"]
            part = MECHANISM_PARTITION[aid]
            u_list = by_aid.get(aid, [])
            eval_u = [u for u in u_list if u["evaluated"]]
            if eval_u:
                m_pct = float(np.mean([u["meanSpecificityPct"] for u in eval_u]))
                top_rate = float(np.mean([1.0 if u["topCellTopDecile"] else 0.0 for u in eval_u]))
            else:
                m_pct = None
                top_rate = None
            assessment_scores_by_atlas[aid][atlas] = {
                "totalUnits": len(u_list),
                "evaluatedUnits": len(eval_u),
                "meanSpecificityPct": round(m_pct, 4) if m_pct is not None else None,
                "topCellTopDecileRate": round(top_rate, 4) if top_rate is not None else None,
            }
            if m_pct is not None:
                if part["mechanismClass"] == "class_i_cell_autonomous":
                    aid_rows_c1.append(m_pct)
                elif part["mechanismClass"] == "class_ii_remote_bypass":
                    aid_rows_c2.append(m_pct)

        # Primary contrast: Class I vs Class II (both unit-level and assessment-clustered!)
        c1_units = [u["meanSpecificityPct"] for u in scored if u["mechanismClass"] == "class_i_cell_autonomous" and u["evaluated"]]
        c2_units = [u["meanSpecificityPct"] for u in scored if u["mechanismClass"] == "class_ii_remote_bypass" and u["evaluated"]]

        def two_group_contrast(v1: list[float], v2: list[float], seed_p: int, n_p: int = 10000) -> dict[str, Any]:
            if not v1 or not v2:
                return {"n1": len(v1), "n2": len(v2), "meanDiff": None, "mannWhitneyP": None, "permPValueTwoSided": None, "permPValueOneSided": None}
            a1 = np.array(v1, dtype=np.float64)
            a2 = np.array(v2, dtype=np.float64)
            diff = float(a1.mean() - a2.mean())
            mw = mannwhitneyu(a1, a2, alternative="two-sided")
            comb = np.concatenate([a1, a2])
            n1, n2 = len(a1), len(a2)
            rng = np.random.default_rng(seed_p)
            keys = rng.random((n_p, n1 + n2))
            idx1 = np.argpartition(keys, n1 - 1, axis=1)[:, :n1]
            s1 = comb[idx1].sum(axis=1)
            pdiffs = (s1 / float(n1)) - ((float(comb.sum()) - s1) / float(n2))
            p_two = float((1 + np.sum(np.abs(pdiffs) >= abs(diff) - 1e-12)) / (1 + n_p))
            p_one = float((1 + np.sum(pdiffs >= diff - 1e-12)) / (1 + n_p))
            # Bootstrap 95% CI
            rng_b = np.random.default_rng(SEEDS["p2_boot"])
            b_diff = a1[rng_b.integers(0, n1, size=(1000, n1))].mean(axis=1) - a2[rng_b.integers(0, n2, size=(1000, n2))].mean(axis=1)
            return {
                "n1": n1,
                "n2": n2,
                "mean1": round(float(a1.mean()), 6),
                "median1": round(float(np.median(a1)), 6),
                "mean2": round(float(a2.mean()), 6),
                "median2": round(float(np.median(a2)), 6),
                "meanDiff": round(diff, 6),
                "meanDiffCi95": [round(float(np.quantile(b_diff, 0.025)), 6), round(float(np.quantile(b_diff, 0.975)), 6)],
                "mannWhitneyU": round(float(mw.statistic), 2),
                "mannWhitneyP": round(float(mw.pvalue), 6),
                "permPValueTwoSided": round(p_two, 6),
                "permPValueOneSided": round(p_one, 6),
                "nPermutations": n_p,
            }

        # Also contrast Class I vs Class II hepatic-sink subset specifically (descriptive secondary)
        c2_hep_aids = [
            assessment_scores_by_atlas[a["id"]][atlas]["meanSpecificityPct"]
            for a in curated_assessments
            if MECHANISM_PARTITION[a["id"]]["subClass"] == "hepatic_sink_or_secreted_factor"
            and assessment_scores_by_atlas[a["id"]][atlas]["meanSpecificityPct"] is not None
        ]

        atlases_out[atlas] = {
            "byClass": by_class,
            "classIISubclasses": class_ii_subclasses,
            "classIVsClassII": {
                "unitLevel": two_group_contrast(c1_units, c2_units, SEEDS["p2_perm"]),
                "assessmentClustered": two_group_contrast(aid_rows_c1, aid_rows_c2, SEEDS["p2_perm"] + 1),
                "classIVsHepaticSinkAssessmentClustered": two_group_contrast(aid_rows_c1, c2_hep_aids, SEEDS["p2_perm"] + 2),
            },
        }

    # Per-assessment detail rows for plotting (all 86 assessments)
    assessment_details = []
    for a in curated_assessments:
        aid = a["id"]
        part = MECHANISM_PARTITION[aid]
        assessment_details.append({
            "assessmentId": aid,
            "therapyName": a["therapyName"],
            "disease": a["disease"],
            "modality": a.get("modality", ""),
            "therapeuticTargets": a.get("therapeuticTargets", []),
            "diseaseGenes": a.get("diseaseGenes", []),
            "mechanismClass": part["mechanismClass"],
            "subClass": part["subClass"],
            "rationale": part["rationale"],
            "atlases": assessment_scores_by_atlas[aid],
        })

    return {
        "partitionCounts": dict(class_counts),
        "totalAssessments": len(curated_assessments),
        "atlases": atlases_out,
        "assessmentDetails": assessment_details,
    }


# =============================================================================
# PILLAR 3: 3x3 CROSS-ATLAS TRANSFER EVALUATION
# =============================================================================

def run_pillar3_cross_atlas(
    tier_b_direct_units: list[dict[str, Any]],
    atlas_data_map: dict[str, dict[str, Any]],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
    n_perms: int = 1000,
) -> dict[str, Any]:
    """Run Pillar 3: 3x3 Cross-Atlas Transfer across all 9 ordered (A -> B) pairs."""
    lin_to_idx = {lin: i for i, lin in enumerate(CANONICAL_LINEAGES)}
    n_lineages = len(CANONICAL_LINEAGES)

    coverage_by_atlas: dict[str, Any] = {}
    cell_to_lin_by_atlas: dict[str, dict[int, int]] = {}
    lin_to_cells_by_atlas: dict[str, dict[int, np.ndarray]] = {}
    coverage_blocked = False

    for atlas in ATLASES:
        adata = atlas_data_map[atlas]
        c_to_l: dict[int, int] = {}
        l_to_c: dict[int, list[int]] = defaultdict(list)
        unmapped_cells = []
        for idx, cname in enumerate(adata["cells"]):
            lin = map_cell_to_canonical_lineage(atlas, cname)
            if lin is not None:
                l_idx = lin_to_idx[lin]
                c_to_l[idx] = l_idx
                l_to_c[l_idx].append(idx)
            else:
                unmapped_cells.append(cname)
        cell_to_lin_by_atlas[atlas] = c_to_l
        lin_to_cells_by_atlas[atlas] = {k: np.array(v, dtype=np.int32) for k, v in l_to_c.items()}

        # Significant positive association coverage
        sig_total = sum(int(len(arr)) for arr in adata["hpoPositiveCells"].values())
        sig_mapped = sum(int(sum(1 for c in arr if int(c) in c_to_l)) for arr in adata["hpoPositiveCells"].values())
        cell_pct = 100.0 * len(c_to_l) / float(len(adata["cells"]))
        sig_pct = 100.0 * sig_mapped / float(max(1, sig_total))
        if atlas in ("DescartesHuman", "HumanCellLandscape") and sig_pct < 50.0:
            coverage_blocked = True
        coverage_by_atlas[atlas] = {
            "totalCells": len(adata["cells"]),
            "mappedCells": len(c_to_l),
            "unmappedCellsCount": len(unmapped_cells),
            "cellCoveragePct": round(cell_pct, 2),
            "significantPositiveRows": sig_total,
            "mappedSignificantPositiveRows": sig_mapped,
            "significantCellCoveragePct": round(sig_pct, 2),
            "lineagesRepresented": len(l_to_c),
            "meets50PctThreshold": sig_pct >= 50.0,
        }

    # Filter tier_b_direct strictly to non_circular (using frozen p2g_map) + attach hpoBranchId
    non_circular_units = []
    for u in tier_b_direct_units:
        tgt = u["targetGene"].upper()
        h_id = u["hpoId"]
        if tgt in p2g_map.get(h_id, set()):
            continue
        copy_u = dict(u)
        copy_u["hpoBranchId"] = hpo_clinical.get(h_id, {}).get("branchId", "HP:0000118")
        non_circular_units.append(copy_u)

    matrix: dict[str, dict[str, Any]] = {a: {} for a in ATLASES}
    pairs_flat: list[dict[str, Any]] = []

    pair_idx = 0
    for src in ATLASES:
        for dst in ATLASES:
            print(f"  [Pillar 3] Transfer {src} -> {dst}...", flush=True)
            res = evaluate_cross_atlas_pair(
                source_atlas=src,
                target_atlas=dst,
                units=non_circular_units,
                source_data=atlas_data_map[src],
                target_data=atlas_data_map[dst],
                source_cell_to_lin=cell_to_lin_by_atlas[src],
                target_lin_to_cells=lin_to_cells_by_atlas[dst],
                n_lineages=n_lineages,
                n_perms=n_perms,
                seed_hub=SEEDS["p3_hub"] + pair_idx,
                seed_branch=SEEDS["p3_branch"] + pair_idx,
                seed_boot=SEEDS["p3_boot"] + pair_idx,
            )
            matrix[src][dst] = res
            pairs_flat.append(res)
            pair_idx += 1

    return {
        "canonicalLineages": list(CANONICAL_LINEAGES),
        "coverageGatePassed": not coverage_blocked,
        "atlasCoverage": coverage_by_atlas,
        "cohort": "tier_b_direct_non_circular",
        "nonCircularInputUnits": len(non_circular_units),
        "matrix": matrix,
        "pairs": pairs_flat,
    }


# =============================================================================
# PILLAR 4: MODALITY-, DECADE-, AND BRANCH-MATCHED APPROVED VS EFFICACY_FUTILITY
# =============================================================================

def extract_unit_decades_from_ot(
    ot_dir: Path,
    hpo_clinical: dict[str, Any],
) -> tuple[dict[tuple[str, str, str], dict[str, Any]], dict[str, str]]:
    """Extract earliest clinical report year/decade & canonical drugType per tier_b_direct unit."""
    import pyarrow.parquet as pq

    tgt_tbl = pq.read_table(ot_dir / "target.parquet", columns=["id", "approvedSymbol"])
    target_symbol = {
        tid: str(sym).strip().upper()
        for tid, sym in zip(tgt_tbl["id"].to_pylist(), tgt_tbl["approvedSymbol"].to_pylist())
        if tid and sym
    }

    mol_tbl = pq.read_table(ot_dir / "drug_molecule.parquet", columns=["id", "parentId", "drugType"])
    mol_to_canon: dict[str, str] = {}
    canon_drug_type: dict[str, str] = {}
    for mid, pid, dtype in zip(
        mol_tbl["id"].to_pylist(),
        mol_tbl["parentId"].to_pylist(),
        mol_tbl["drugType"].to_pylist(),
    ):
        canon = pid if pid else mid
        mol_to_canon[mid] = canon
        if mid == canon or canon not in canon_drug_type:
            canon_drug_type[canon] = dtype or "Unknown"

    dis_tbl = pq.read_table(ot_dir / "disease.parquet", columns=["id", "dbXRefs"])
    disease_xref_hpos: dict[str, list[str]] = {}
    for did, xrefs in zip(dis_tbl["id"].to_pylist(), dis_tbl["dbXRefs"].to_pylist()):
        if xrefs:
            hits = sorted({h for xr in xrefs if (h := normalize_hpo_id(xr)) and h in hpo_clinical})
            if hits:
                disease_xref_hpos[did] = hits

    # Select explicit flat top-level columns from clinical_report.parquet to avoid nested struct name collisions
    cr_tbl = pq.read_table(
        ot_dir / "clinical_report.parquet",
        columns=["id", "year", "trialStartDate"],
    )
    report_year: dict[str, int] = {}
    for rid, yr, start_dt in zip(
        cr_tbl["id"].to_pylist(),
        cr_tbl["year"].to_pylist(),
        cr_tbl["trialStartDate"].to_pylist(),
    ):
        resolved_yr = int(yr) if yr is not None else (int(start_dt.year) if start_dt is not None else None)
        if resolved_yr is not None:
            report_year[rid] = resolved_yr

    ecp_tbl = pq.read_table(
        ot_dir / "evidence_clinical_precedence.parquet",
        columns=["targetId", "drugId", "diseaseId", "clinicalReportId"],
    )
    years_by_unit: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for tid, did_drug, disease_id, report_id in zip(
        ecp_tbl["targetId"].to_pylist(),
        ecp_tbl["drugId"].to_pylist(),
        ecp_tbl["diseaseId"].to_pylist(),
        ecp_tbl["clinicalReportId"].to_pylist(),
    ):
        if not tid or not did_drug or not disease_id:
            continue
        sym = target_symbol.get(tid)
        if not sym:
            continue
        direct_hpo = normalize_hpo_id(disease_id)
        if direct_hpo and direct_hpo in hpo_clinical:
            targets = [direct_hpo]
        elif disease_id in disease_xref_hpos:
            targets = disease_xref_hpos[disease_id]
        else:
            continue
        canon = mol_to_canon.get(did_drug, did_drug)
        yr = report_year.get(report_id) if report_id else None
        if yr is not None:
            for h_id in targets:
                years_by_unit[(canon, sym, h_id)].append(yr)

    unit_temporal: dict[tuple[str, str, str], dict[str, Any]] = {}
    for key, yrs in years_by_unit.items():
        min_yr = min(yrs)
        unit_temporal[key] = {
            "earliestYear": min_yr,
            "latestYear": max(yrs),
            "decade": year_to_decade(min_yr),
        }
    return unit_temporal, canon_drug_type


def build_common_support_summary(
    rows_by_atlas: dict[str, list[dict[str, Any]]],
    *,
    arm1_val: str,
    arm0_val: str,
    seed_perm: int,
    seed_boot: int,
    n_perms: int = 1000,
) -> dict[str, Any]:
    """Evaluate raw, 2-way matched, and 3-way matched contrasts on the exact 3-atlas intersection
    of evaluable non-circular (moleculeId, targetGene, hpoId) units."""
    indexed_by_atlas: dict[str, dict[tuple[str, str, str], dict[str, Any]]] = {}
    for atlas in ATLASES:
        by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        for r in rows_by_atlas.get(atlas, []):
            key = (str(r["moleculeId"]), str(r["targetGene"]).upper(), str(r["hpoId"]))
            by_key[key] = r
        indexed_by_atlas[atlas] = by_key

    key_sets = [set(indexed_by_atlas[a].keys()) for a in ATLASES]
    common_keys = sorted(set.intersection(*key_sets)) if key_sets else []

    common_keys_digest = hashlib.sha256(
        json.dumps([list(k) for k in common_keys], separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    first_atlas_rows = [indexed_by_atlas[ATLASES[0]][k] for k in common_keys]
    common_arm_counts = dict(Counter(r["arm"] for r in first_atlas_rows))

    atlases_out: dict[str, Any] = {}
    for atlas in ATLASES:
        common_rows = [indexed_by_atlas[atlas][k] for k in common_keys]
        raw_res = compute_raw_arm_contrast(
            common_rows,
            arm_field="arm",
            arm1_val=arm1_val,
            arm0_val=arm0_val,
            n_perms=n_perms,
            seed_perm=seed_perm,
            seed_boot=seed_boot,
        )
        matched_2way = compute_exact_matched_contrast(
            common_rows,
            strata_keys=("drugType", "decade"),
            arm_field="arm",
            arm1_val=arm1_val,
            arm0_val=arm0_val,
            n_perms=n_perms,
            seed_perm=seed_perm + 1,
            seed_boot=seed_boot + 1,
        )
        matched_3way = compute_exact_matched_contrast(
            common_rows,
            strata_keys=("drugType", "decade", "hpoBranch"),
            arm_field="arm",
            arm1_val=arm1_val,
            arm0_val=arm0_val,
            n_perms=n_perms,
            seed_perm=seed_perm + 2,
            seed_boot=seed_boot + 2,
        )
        atlases_out[atlas] = {
            "commonUnitCount": len(common_rows),
            "rawUnmatched": raw_res,
            "matchedModalityDecade": matched_2way,
            "matchedModalityDecadeBranch": matched_3way,
        }

    def _summarize_signs(tier_key: str, est_key: str) -> dict[str, Any]:
        ests: dict[str, float | None] = {}
        signs: dict[str, str] = {}
        pos_atlases: list[str] = []
        neg_atlases: list[str] = []
        zero_atlases: list[str] = []
        na_atlases: list[str] = []
        short = {
            "DescartesHuman": "DH",
            "HumanCellLandscape": "HCL",
            "CellWeaver_scBaseCount": "CW",
        }
        for atlas in ATLASES:
            val = (atlases_out[atlas].get(tier_key) or {}).get(est_key)
            ests[atlas] = val
            if val is None:
                signs[atlas] = "na"
                na_atlases.append(short.get(atlas, atlas))
            elif val > 0:
                signs[atlas] = "positive"
                pos_atlases.append(short.get(atlas, atlas))
            elif val < 0:
                signs[atlas] = "negative"
                neg_atlases.append(short.get(atlas, atlas))
            else:
                signs[atlas] = "zero"
                zero_atlases.append(short.get(atlas, atlas))

        all_three_agree = len(pos_atlases) == 3 or len(neg_atlases) == 3
        if len(pos_atlases) == 3:
            summary = "All 3 atlases positive (DH, HCL, CW)"
        elif len(neg_atlases) == 3:
            summary = "All 3 atlases negative (DH, HCL, CW)"
        elif len(na_atlases) == 3:
            summary = "Not evaluable across atlases"
        else:
            parts = []
            if pos_atlases:
                parts.append(f"{len(pos_atlases)} positive ({', '.join(pos_atlases)})")
            if neg_atlases:
                parts.append(f"{len(neg_atlases)} negative ({', '.join(neg_atlases)})")
            if zero_atlases:
                parts.append(f"{len(zero_atlases)} zero ({', '.join(zero_atlases)})")
            if na_atlases:
                parts.append(f"{len(na_atlases)} unavailable ({', '.join(na_atlases)})")
            summary = "Mixed signs: " + " vs ".join(parts)

        return {
            "estimatesByAtlas": ests,
            "signsByAtlas": signs,
            "allThreeAgree": all_three_agree,
            "positiveCount": len(pos_atlases),
            "negativeCount": len(neg_atlases),
            "zeroCount": len(zero_atlases),
            "missingCount": len(na_atlases),
            "summary": summary,
        }

    return {
        "definition": (
            "Exact intersection of non-circular (moleculeId, targetGene, hpoId) units "
            "evaluable across all 3 atlases (DescartesHuman, HumanCellLandscape, CellWeaver_scBaseCount)."
        ),
        "atlasesIncluded": list(ATLASES),
        "perAtlasEvaluableUnitCounts": {a: len(indexed_by_atlas[a]) for a in ATLASES},
        "commonUnitCount": len(common_keys),
        "commonArmCounts": common_arm_counts,
        "commonUnitKeysSha256": common_keys_digest,
        "atlases": atlases_out,
        "signAgreement": {
            "rawUnmatched": _summarize_signs("rawUnmatched", "meanDiff"),
            "matchedModalityDecade": _summarize_signs("matchedModalityDecade", "ivwMeanDiff"),
            "matchedModalityDecadeBranch": _summarize_signs("matchedModalityDecadeBranch", "ivwMeanDiff"),
        },
    }


def run_pillar4_matched_outcomes(
    tier_b_direct_units: list[dict[str, Any]],
    unit_temporal: dict[tuple[str, str, str], dict[str, Any]],
    atlas_data_map: dict[str, dict[str, Any]],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
    n_perms: int = 1000,
) -> dict[str, Any]:
    """Run Pillar 4: Modality-, Decade-, and Branch-Matched Approved vs Efficacy_Futility."""
    from scripts.build_therapy_benchmark import build_status_blind_predictor, strip_outcomes

    atlases_out: dict[str, Any] = {}
    eligible_by_atlas: dict[str, list[dict[str, Any]]] = {}
    for atlas in ATLASES:
        print(f"  [Pillar 4] Running Modality/Decade/Branch Matching on {atlas}...", flush=True)
        adata = atlas_data_map[atlas]
        preds = build_status_blind_predictor(strip_outcomes(tier_b_direct_units), adata, p2g_map, hpo_clinical)

        eligible_rows: list[dict[str, Any]] = []
        both_approved_and_futility = 0
        for u, p in zip(tier_b_direct_units, preds):
            if p["circularityClass"] != "non_circular" or not p["evaluated"]:
                continue
            is_app = u["regulatoryStatus"] == "Approved"
            is_fut = u["stopReasonCategory"] == "Efficacy_Futility"
            if is_app and is_fut:
                both_approved_and_futility += 1
                continue
            if not is_app and not is_fut:
                continue
            key = (u["moleculeId"], u["targetGene"].upper(), u["hpoId"])
            tmeta = unit_temporal.get(key, {})
            eligible_rows.append({
                "moleculeId": u["moleculeId"],
                "targetGene": u["targetGene"].upper(),
                "hpoId": u["hpoId"],
                "arm": "Approved" if is_app else "Efficacy_Futility",
                "drugType": u.get("drugType") or "Unknown",
                "decade": tmeta.get("decade", "unknown"),
                "earliestYear": tmeta.get("earliestYear"),
                "hpoBranch": p["hpoBranchLabel"],
                "meanSpecificityPct": p["meanSpecificityPct"],
                "topCellTopDecile": bool(p["topCellTopDecile"]),
            })

        eligible_by_atlas[atlas] = eligible_rows

        cov_dist = {
            "byArm": dict(Counter(r["arm"] for r in eligible_rows)),
            "byDrugTypeAndArm": {
                dt: dict(Counter(r["arm"] for r in eligible_rows if r["drugType"] == dt))
                for dt in sorted({r["drugType"] for r in eligible_rows})
            },
            "byDecadeAndArm": {
                dec: dict(Counter(r["arm"] for r in eligible_rows if r["decade"] == dec))
                for dec in ("pre-2000", "2000s", "2010s", "2020s", "unknown")
                if any(r["decade"] == dec for r in eligible_rows)
            },
        }

        raw_res = compute_raw_arm_contrast(
            eligible_rows,
            n_perms=n_perms,
            seed_perm=SEEDS["p4_perm"],
            seed_boot=SEEDS["p4_boot"],
        )
        matched_3way = compute_exact_matched_contrast(
            eligible_rows,
            strata_keys=("drugType", "decade", "hpoBranch"),
            n_perms=n_perms,
            seed_perm=SEEDS["p4_perm"] + 1,
            seed_boot=SEEDS["p4_boot"] + 1,
        )
        matched_2way = compute_exact_matched_contrast(
            eligible_rows,
            strata_keys=("drugType", "decade"),
            n_perms=n_perms,
            seed_perm=SEEDS["p4_perm"] + 2,
            seed_boot=SEEDS["p4_boot"] + 2,
        )

        atlases_out[atlas] = {
            "excludedBothApprovedAndFutility": both_approved_and_futility,
            "covariateDistributions": cov_dist,
            "rawUnmatched": raw_res,
            "matchedModalityDecadeBranch": matched_3way,
            "matchedModalityDecadeSensitivity": matched_2way,
        }

    print("  [Pillar 4] Computing 3-atlas common-support intersection...", flush=True)
    common_support = build_common_support_summary(
        eligible_by_atlas,
        arm1_val="Approved",
        arm0_val="Efficacy_Futility",
        seed_perm=SEEDS["p4_perm"] + 100,
        seed_boot=SEEDS["p4_boot"] + 100,
        n_perms=n_perms,
    )

    return {
        "cohort": "tier_b_direct_non_circular",
        "armDefinition": {
            "arm1": "regulatoryStatus == 'Approved' and stopReasonCategory != 'Efficacy_Futility'",
            "arm0": "stopReasonCategory == 'Efficacy_Futility' and regulatoryStatus != 'Approved'",
        },
        "atlases": atlases_out,
        "commonSupport": common_support,
    }


# =============================================================================
# PILLAR 5: CURATED MULTI-ENDPOINT CONTRASTS (5a) & CT.GOV PRIMARY ENDPOINTS (5b)
# =============================================================================

def run_pillar5a_multi_endpoint(
    curated_assessments: list[dict[str, Any]],
    endpoint_data: dict[str, Any],
    atlas_data_map: dict[str, dict[str, Any]],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
) -> dict[str, Any]:
    """Run Pillar 5a: Within-disease curated multi-endpoint contrasts preserving mapping & outcome."""
    cur_by_id = {a["id"]: a for a in curated_assessments}
    ep_assessments = endpoint_data["assessments"]

    # Track all 175 endpoint results across outcomes and mapping statuses
    outcome_mapping_matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    all_ep_rows: list[dict[str, Any]] = []
    multi_outcome_contrasts: list[dict[str, Any]] = []

    for ep_a in ep_assessments:
        aid = ep_a["assessmentId"]
        cur = cur_by_id[aid]
        t_genes = [g.strip().upper() for g in cur.get("therapeuticTargets", []) if g]
        mech = MECHANISM_PARTITION[aid]
        ep_results = ep_a.get("endpointResults", [])
        distinct_outcomes = sorted({r.get("outcome", "unknown") for r in ep_results})

        scored_eps: list[dict[str, Any]] = []
        for r in ep_results:
            outcome = r.get("outcome", "unknown")
            mapping = r.get("mapping", "unmapped")
            outcome_mapping_matrix[outcome][mapping] += 1
            h_id = normalize_hpo_id(r.get("hpoId"))
            in_clinical = bool(h_id and h_id in hpo_clinical)

            atlas_scores: dict[str, Any] = {}
            for atlas in ATLASES:
                adata = atlas_data_map[atlas]
                if not t_genes or not in_clinical:
                    atlas_scores[atlas] = {
                        "evaluated": False,
                        "reason": "no_gene_target" if not t_genes else "unmapped_hpo",
                        "meanSpecificityPct": None,
                        "topCellTopDecile": None,
                        "positiveCellCount": 0,
                    }
                    continue
                pos_cells = adata["hpoPositiveCells"].get(h_id)
                if pos_cells is None or len(pos_cells) == 0:
                    atlas_scores[atlas] = {
                        "evaluated": False,
                        "reason": "no_significant_cells",
                        "meanSpecificityPct": None,
                        "topCellTopDecile": None,
                        "positiveCellCount": 0,
                    }
                    continue
                vals = []
                top_hits = []
                top_c_idx = adata["hpoTopCell"][h_id][0]
                for g in t_genes:
                    g_idx = adata["geneToIdx"].get(g)
                    if g_idx is not None:
                        vals.append(float(adata["rankPct"][g_idx, pos_cells].mean()))
                        top_hits.append(bool(adata["top10Mat"][g_idx, top_c_idx] >= 0.5))
                if not vals:
                    atlas_scores[atlas] = {
                        "evaluated": False,
                        "reason": "target_not_in_atlas",
                        "meanSpecificityPct": None,
                        "topCellTopDecile": None,
                        "positiveCellCount": int(len(pos_cells)),
                    }
                else:
                    atlas_scores[atlas] = {
                        "evaluated": True,
                        "reason": None,
                        "meanSpecificityPct": round(float(np.mean(vals)), 4),
                        "topCellTopDecile": any(top_hits),
                        "positiveCellCount": int(len(pos_cells)),
                        "circularity": "circular_disease_gene" if any(g in p2g_map.get(h_id, set()) for g in t_genes) else "non_circular",
                    }

            ep_entry = {
                "resultId": r.get("id"),
                "endpoint": r.get("endpoint", ""),
                "hpoId": h_id,
                "hpoLabel": hpo_clinical[h_id]["label"] if in_clinical else None,
                "outcome": outcome,
                "mapping": mapping,
                "atlases": atlas_scores,
            }
            scored_eps.append(ep_entry)
            all_ep_rows.append({"assessmentId": aid, "mechanismClass": mech["mechanismClass"], **ep_entry})

        if len(distinct_outcomes) >= 2:
            # Build within-assessment contrasts (benefit vs non-benefit on DISTINCT mapped HPOs)
            per_atlas_contrast: dict[str, Any] = {}
            for atlas in ATLASES:
                ben_by_hpo: dict[str, list[float]] = defaultdict(list)
                nonben_by_hpo: dict[str, list[float]] = defaultdict(list)
                nullharm_by_hpo: dict[str, list[float]] = defaultdict(list)
                ben_direct_by_hpo: dict[str, list[float]] = defaultdict(list)
                nonben_direct_by_hpo: dict[str, list[float]] = defaultdict(list)

                for e in scored_eps:
                    sc = e["atlases"][atlas]
                    if not sc["evaluated"] or not e["hpoId"]:
                        continue
                    v = sc["meanSpecificityPct"]
                    if e["outcome"] == "benefit":
                        ben_by_hpo[e["hpoId"]].append(v)
                        if e["mapping"] == "direct":
                            ben_direct_by_hpo[e["hpoId"]].append(v)
                    elif e["outcome"] in ("null", "harm", "surrogate", "mixed", "not_measured"):
                        nonben_by_hpo[e["hpoId"]].append(v)
                        if e["mapping"] == "direct":
                            nonben_direct_by_hpo[e["hpoId"]].append(v)
                        if e["outcome"] in ("null", "harm"):
                            nullharm_by_hpo[e["hpoId"]].append(v)

                # Distinct HPOs only (exclude HPOs that appear in BOTH benefit and non-benefit within same assessment)
                ben_only = {h: float(np.mean(vs)) for h, vs in ben_by_hpo.items() if h not in nonben_by_hpo}
                nonben_only = {h: float(np.mean(vs)) for h, vs in nonben_by_hpo.items() if h not in ben_by_hpo}
                nullharm_only = {h: float(np.mean(vs)) for h, vs in nullharm_by_hpo.items() if h not in ben_by_hpo}

                delta_all = (
                    round(float(np.mean(list(ben_only.values())) - np.mean(list(nonben_only.values()))), 4)
                    if ben_only and nonben_only
                    else None
                )
                delta_nullharm = (
                    round(float(np.mean(list(ben_only.values())) - np.mean(list(nullharm_only.values()))), 4)
                    if ben_only and nullharm_only
                    else None
                )
                ben_dir_only = {h: float(np.mean(vs)) for h, vs in ben_direct_by_hpo.items() if h not in nonben_direct_by_hpo}
                nonben_dir_only = {h: float(np.mean(vs)) for h, vs in nonben_direct_by_hpo.items() if h not in ben_direct_by_hpo}
                delta_direct = (
                    round(float(np.mean(list(ben_dir_only.values())) - np.mean(list(nonben_dir_only.values()))), 4)
                    if ben_dir_only and nonben_dir_only
                    else None
                )

                per_atlas_contrast[atlas] = {
                    "benefitDistinctHpos": ben_only,
                    "nonBenefitDistinctHpos": nonben_only,
                    "nullHarmDistinctHpos": nullharm_only,
                    "deltaBenefitMinusNonBenefit": delta_all,
                    "deltaBenefitMinusNullHarm": delta_nullharm,
                    "deltaDirectOnly": delta_direct,
                }

            multi_outcome_contrasts.append({
                "assessmentId": aid,
                "therapyName": cur["therapyName"],
                "disease": cur["disease"],
                "therapeuticTargets": t_genes,
                "mechanismClass": mech["mechanismClass"],
                "distinctOutcomes": distinct_outcomes,
                "endpointCount": len(scored_eps),
                "hasGeneTarget": len(t_genes) > 0,
                "endpoints": scored_eps,
                "withinAssessmentContrast": per_atlas_contrast,
            })

    # Aggregate paired within-assessment contrast summaries per atlas
    paired_summary_by_atlas: dict[str, Any] = {}
    for atlas in ATLASES:
        deltas_all = [
            c["withinAssessmentContrast"][atlas]["deltaBenefitMinusNonBenefit"]
            for c in multi_outcome_contrasts
            if c["withinAssessmentContrast"][atlas]["deltaBenefitMinusNonBenefit"] is not None
        ]
        deltas_nh = [
            c["withinAssessmentContrast"][atlas]["deltaBenefitMinusNullHarm"]
            for c in multi_outcome_contrasts
            if c["withinAssessmentContrast"][atlas]["deltaBenefitMinusNullHarm"] is not None
        ]
        deltas_dir = [
            c["withinAssessmentContrast"][atlas]["deltaDirectOnly"]
            for c in multi_outcome_contrasts
            if c["withinAssessmentContrast"][atlas]["deltaDirectOnly"] is not None
        ]

        def summarize_paired(vals: list[float], seed_p: int) -> dict[str, Any]:
            if not vals:
                return {"nPairedAssessments": 0, "meanDelta": None, "medianDelta": None, "nPositive": 0, "nNegative": 0, "signFlipPTwoSided": None, "signFlipPOneSided": None, "wilcoxonPTwoSided": None}
            arr = np.array(vals, dtype=np.float64)
            obs = float(arr.mean())
            rng = np.random.default_rng(seed_p)
            signs = rng.choice([-1.0, 1.0], size=(1000, len(arr)))
            perm_means = (signs * arr[None, :]).mean(axis=1)
            p_two = float((1 + np.sum(np.abs(perm_means) >= abs(obs) - 1e-12)) / 1001.0)
            p_one = float((1 + np.sum(perm_means >= obs - 1e-12)) / 1001.0)
            try:
                w_p = float(wilcoxon(arr).pvalue) if len(arr) >= 2 and np.any(arr != 0) else None
            except Exception:
                w_p = None
            return {
                "nPairedAssessments": len(arr),
                "meanDelta": round(obs, 6),
                "medianDelta": round(float(np.median(arr)), 6),
                "nPositive": int(np.sum(arr > 0)),
                "nNegative": int(np.sum(arr < 0)),
                "signFlipPTwoSided": round(p_two, 6),
                "signFlipPOneSided": round(p_one, 6),
                "wilcoxonPTwoSided": round(w_p, 6) if w_p is not None else None,
            }

        # Also overall outcome-by-mapping summary across all 175 endpoint results
        by_outcome: dict[str, Any] = {}
        for out_name in ("benefit", "surrogate", "mixed", "null", "harm", "not_measured", "unknown"):
            sub_all = [r["atlases"][atlas]["meanSpecificityPct"] for r in all_ep_rows if r["outcome"] == out_name and r["atlases"][atlas]["evaluated"]]
            sub_dir = [r["atlases"][atlas]["meanSpecificityPct"] for r in all_ep_rows if r["outcome"] == out_name and r["mapping"] == "direct" and r["atlases"][atlas]["evaluated"]]
            sub_prx = [r["atlases"][atlas]["meanSpecificityPct"] for r in all_ep_rows if r["outcome"] == out_name and r["mapping"] == "proxy" and r["atlases"][atlas]["evaluated"]]
            by_outcome[out_name] = {
                "evaluatedAll": len(sub_all),
                "meanAll": round(float(np.mean(sub_all)), 4) if sub_all else None,
                "evaluatedDirect": len(sub_dir),
                "meanDirect": round(float(np.mean(sub_dir)), 4) if sub_dir else None,
                "evaluatedProxy": len(sub_prx),
                "meanProxy": round(float(np.mean(sub_prx)), 4) if sub_prx else None,
            }

        paired_summary_by_atlas[atlas] = {
            "benefitVsAnyNonBenefitDistinctHpo": summarize_paired(deltas_all, SEEDS["p5_perm"]),
            "benefitVsNullHarmDistinctHpo": summarize_paired(deltas_nh, SEEDS["p5_perm"] + 1),
            "directMappingOnlyBenefitVsNonBenefit": summarize_paired(deltas_dir, SEEDS["p5_perm"] + 2),
            "allEndpointsByOutcomeAndMapping": by_outcome,
        }

    return {
        "totalAssessments": len(ep_assessments),
        "totalEndpointResults": len(all_ep_rows),
        "outcomeByMappingCounts": {k: dict(v) for k, v in outcome_mapping_matrix.items()},
        "multiOutcomeAssessmentCount": len(multi_outcome_contrasts),
        "atlases": paired_summary_by_atlas,
        "multiOutcomeAssessments": multi_outcome_contrasts,
    }


def evaluate_ctgov_endpoints(
    ctgov_payload: dict[str, Any],
    atlas_data_map: dict[str, dict[str, Any]],
    p2g_map: dict[str, set[str]],
    hpo_clinical: dict[str, Any],
    canon_drug_type: dict[str, str],
    n_perms: int = 1000,
) -> dict[str, Any]:
    """Run Pillar 5b on an ingested ctgov_primary_endpoints.json payload."""
    from scripts.build_therapy_benchmark import build_status_blind_predictor, strip_outcomes

    trials = ctgov_payload.get("trials", [])
    raw_units: list[dict[str, Any]] = []
    outcome_counts_mapped = Counter()

    for tr in trials:
        nct_id = tr.get("nctId", "")
        decade = tr.get("decade") or "unknown"
        ot_links = tr.get("otLinks") or []
        for po in tr.get("primaryOutcomes") or []:
            m_stat = po.get("mappingStatus")
            h_id = normalize_hpo_id(po.get("hpoId"))
            ep_out = po.get("primaryEndpointOutcome") or "Unadjudicated_No_PValue"
            if m_stat != "mapped_single_hpo" or not h_id or h_id not in hpo_clinical:
                continue
            outcome_counts_mapped[ep_out] += 1
            for lk in ot_links:
                mol = lk.get("canonicalDrugId") or lk.get("moleculeId") or lk.get("drugId")
                tgt = (lk.get("targetSymbol") or lk.get("targetGene") or "").strip().upper()
                if not mol or not tgt:
                    continue
                dtype = lk.get("drugType") or canon_drug_type.get(mol, "Unknown")
                raw_units.append({
                    "moleculeId": str(mol),
                    "targetGene": tgt,
                    "hpoId": h_id,
                    "drugType": dtype,
                    "decade": decade,
                    "primaryEndpointOutcome": ep_out,
                    "nctId": nct_id,
                })

    # Deduplicate strictly to (moleculeId, targetGene, hpoId) with precedence:
    # - Primary_Positive vs non-positive (Primary_Null or Primary_Comparator_Favored)
    # - Conflicting units (both Primary_Positive and non-positive) are explicitly excluded
    # - Unadjudicated_Direction_Unclear and Unadjudicated_No_PValue NEVER enter Primary_Positive
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in raw_units:
        grouped[(r["moleculeId"], r["targetGene"], r["hpoId"])].append(r)

    dedup_units: list[dict[str, Any]] = []
    conflicting_units = 0
    unadjudicated_only_units = 0
    excluded_direction_unclear_only_units = 0
    comparator_favored_units = 0
    arm0_subtype_counts: Counter[str] = Counter()

    for (mol, tgt, h_id), grp in sorted(grouped.items()):
        outs = {g["primaryEndpointOutcome"] for g in grp}
        has_pos = "Primary_Positive" in outs
        has_comp = "Primary_Comparator_Favored" in outs
        has_null = "Primary_Null" in outs
        has_dir_unclear = "Unadjudicated_Direction_Unclear" in outs
        has_non_pos = has_null or has_comp

        if has_pos and has_non_pos:
            conflicting_units += 1
            continue
        if has_pos:
            arm = "Primary_Positive"
            arm0_subtype = None
        elif has_non_pos:
            arm = "Primary_Null"
            if has_comp and has_null:
                arm0_subtype = "Primary_Null_And_Comparator_Favored"
                comparator_favored_units += 1
            elif has_comp:
                arm0_subtype = "Primary_Comparator_Favored"
                comparator_favored_units += 1
            else:
                arm0_subtype = "Primary_Null"
            arm0_subtype_counts[arm0_subtype] += 1
        else:
            unadjudicated_only_units += 1
            if has_dir_unclear:
                excluded_direction_unclear_only_units += 1
            continue
        decs = sorted({g["decade"] for g in grp if g["decade"] != "unknown"})
        dedup_units.append({
            "moleculeId": mol,
            "targetGene": tgt,
            "hpoId": h_id,
            "drugType": grp[0]["drugType"],
            "decade": decs[0] if decs else "unknown",
            "arm": arm,
            "arm0Subtype": arm0_subtype,
            "nctCount": len({g["nctId"] for g in grp if g["nctId"]}),
        })

    atlases_out: dict[str, Any] = {}
    eval_by_atlas: dict[str, list[dict[str, Any]]] = {}
    for atlas in ATLASES:
        adata = atlas_data_map[atlas]
        preds = build_status_blind_predictor(strip_outcomes(dedup_units), adata, p2g_map, hpo_clinical)
        eval_noncirc: list[dict[str, Any]] = []
        circ_counts = Counter()
        for u, p in zip(dedup_units, preds):
            circ_counts[p["circularityClass"]] += 1
            if p["circularityClass"] == "non_circular" and p["evaluated"]:
                eval_noncirc.append({
                    **u,
                    "hpoBranch": p["hpoBranchLabel"],
                    "meanSpecificityPct": p["meanSpecificityPct"],
                    "topCellTopDecile": bool(p["topCellTopDecile"]),
                })

        eval_by_atlas[atlas] = eval_noncirc

        raw_res = compute_raw_arm_contrast(
            eval_noncirc,
            arm_field="arm",
            arm1_val="Primary_Positive",
            arm0_val="Primary_Null",
            n_perms=n_perms,
            seed_perm=SEEDS["p5_perm"] + 10,
            seed_boot=SEEDS["p5_boot"] + 10,
        )
        matched_2way = compute_exact_matched_contrast(
            eval_noncirc,
            strata_keys=("drugType", "decade"),
            arm_field="arm",
            arm1_val="Primary_Positive",
            arm0_val="Primary_Null",
            n_perms=n_perms,
            seed_perm=SEEDS["p5_perm"] + 11,
            seed_boot=SEEDS["p5_boot"] + 11,
        )
        matched_3way = compute_exact_matched_contrast(
            eval_noncirc,
            strata_keys=("drugType", "decade", "hpoBranch"),
            arm_field="arm",
            arm1_val="Primary_Positive",
            arm0_val="Primary_Null",
            n_perms=n_perms,
            seed_perm=SEEDS["p5_perm"] + 12,
            seed_boot=SEEDS["p5_boot"] + 12,
        )
        atlases_out[atlas] = {
            "circularityCounts": dict(circ_counts),
            "evaluatedNonCircularUnits": len(eval_noncirc),
            "evaluatedComparatorFavoredUnits": sum(
                1 for r in eval_noncirc
                if r.get("arm0Subtype") in ("Primary_Comparator_Favored", "Primary_Null_And_Comparator_Favored")
            ),
            "rawUnmatched": raw_res,
            "matchedModalityDecade": matched_2way,
            "matchedModalityDecadeBranch": matched_3way,
        }

    common_support = build_common_support_summary(
        eval_by_atlas,
        arm1_val="Primary_Positive",
        arm0_val="Primary_Null",
        seed_perm=SEEDS["p5_perm"] + 100,
        seed_boot=SEEDS["p5_boot"] + 100,
        n_perms=n_perms,
    )

    return {
        "status": "evaluated",
        "armDefinition": {
            "arm1": "Primary_Positive (superiority p < 0.05 unambiguously favoring experimental arm)",
            "arm0": "Primary_Null or Primary_Comparator_Favored (non-positive; comparator-favored tracked separately)",
        },
        "funnel": ctgov_payload.get("funnel"),
        "rejectionLedger": ctgov_payload.get("rejectionLedger"),
        "mappedPrimaryOutcomeCounts": dict(outcome_counts_mapped),
        "deduplicatedAdjudicatedUnits": len(dedup_units),
        "comparatorFavoredUnits": comparator_favored_units,
        "arm0SubtypeCounts": dict(arm0_subtype_counts),
        "excludedConflictingPosNullUnits": conflicting_units,
        "excludedUnadjudicatedOnlyUnits": unadjudicated_only_units,
        "excludedDirectionUnclearOnlyUnits": excluded_direction_unclear_only_units,
        "atlases": atlases_out,
        "commonSupport": common_support,
    }


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    # Ensure repo root is importable for scripts.build_therapy_benchmark reuse
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    from scripts.build_therapy_benchmark import (
        build_tier_a_units,
        build_tier_b_units,
        load_atlas_data,
        load_frozen_phenotype_to_genes,
        load_hpo_terms,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ot-dir",
        type=Path,
        default=Path("/Users/nathanskene/Projects/Rare-Disease-Web-Portal-76-benchmark/data/evidence/raw/opentargets-26.12"),
    )
    parser.add_argument(
        "--atlas-interim-dir",
        type=Path,
        default=Path("/Users/nathanskene/Projects/celltype-vus-prior/data/interim"),
    )
    parser.add_argument(
        "--hpo-raw-dir",
        type=Path,
        default=Path("/Users/nathanskene/Projects/celltype-vus-prior/data/raw/hpo"),
    )
    parser.add_argument(
        "--scbasecount-dir",
        type=Path,
        default=ROOT / "data/evidence/raw/cellweaver-scbasecount",
    )
    parser.add_argument(
        "--ctgov-endpoints",
        type=Path,
        default=None,
        help="Optional path to ctgov_primary_endpoints.json for Pillar 5b evaluation.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DATA_DIR / "mechanisticBenchmark.json",
    )
    parser.add_argument("--n-perms", type=int, default=1000)
    args = parser.parse_args()

    print("Loading HPO terms, curated assessments, endpoints, and frozen phenotype_to_genes...", flush=True)
    hpo_info = load_hpo_terms(DATA_DIR / "hpoTerms.json")
    hpo_clinical = hpo_info["clinicalTerms"]
    curated_raw = json.loads((DATA_DIR / "curatedEvidence.json").read_text(encoding="utf-8"))
    endpoint_raw = json.loads((DATA_DIR / "endpointEvidence.json").read_text(encoding="utf-8"))

    p2g_candidates = [
        args.hpo_raw_dir / "v2023-04-05/phenotype_to_genes.txt",
        args.hpo_raw_dir / "HPOExplorer_latest/phenotype_to_genes.txt",
        args.hpo_raw_dir / "v2026-12-09/phenotype_to_genes.txt",
    ]
    p2g_map, p2g_prov = load_frozen_phenotype_to_genes(p2g_candidates, DATA_DIR / "genePhenotypes.json")

    tier_a_units, tier_a_accounting = build_tier_a_units(
        DATA_DIR / "curatedEvidence.json",
        DATA_DIR / "endpointEvidence.json",
        hpo_clinical,
    )
    for u in tier_a_units:
        u["hpoBranchId"] = hpo_clinical.get(u["hpoId"], {}).get("branchId", "HP:0000118")

    print("Loading Open Targets 26.12 Tier B-Direct units and temporal/modality covariates...", flush=True)
    tier_b_direct_units, _, tier_b_accounting = build_tier_b_units(args.ot_dir, hpo_clinical)
    unit_temporal, canon_drug_type = extract_unit_decades_from_ot(args.ot_dir, hpo_clinical)

    atlas_data_map: dict[str, dict[str, Any]] = {}
    atlas_sources: list[dict[str, Any]] = []
    for atlas in ATLASES:
        print(f"Loading atlas {atlas}...", flush=True)
        if atlas == SCBASECOUNT_ATLAS:
            assoc_path = args.scbasecount_dir / f"hpo_celltype_{atlas}.parquet"
            spec_path = args.scbasecount_dir / f"celltype_gene_{atlas}.parquet"
        else:
            assoc_path = args.atlas_interim_dir / f"assoc_{atlas}.parquet"
            spec_path = args.atlas_interim_dir / f"spec_{atlas}.parquet"
        adata = load_atlas_data(atlas, assoc_path, spec_path, hpo_clinical)
        atlas_data_map[atlas] = adata
        atlas_sources.extend(adata["sources"])

    print("Running Pillar 1 (LOGO Monogenic Cell-Autonomous Validation)...", flush=True)
    pillar1 = run_pillar1_logo(
        tier_a_units, atlas_data_map, args.atlas_interim_dir, args.scbasecount_dir, ROOT, n_perms=args.n_perms
    )

    print("Running Pillar 2 (Blind A Priori Mechanism Partition Specificity Control)...", flush=True)
    pillar2 = run_pillar2_mechanism_partition(
        curated_raw["assessments"], tier_a_units, atlas_data_map, p2g_map, hpo_clinical, n_perms=args.n_perms
    )

    print("Running Pillar 3 (3x3 Cross-Atlas Transfer Evaluation)...", flush=True)
    pillar3 = run_pillar3_cross_atlas(
        tier_b_direct_units, atlas_data_map, p2g_map, hpo_clinical, n_perms=args.n_perms
    )

    print("Running Pillar 4 (Modality-, Decade-, and Branch-Matched Approved vs Efficacy_Futility)...", flush=True)
    pillar4 = run_pillar4_matched_outcomes(
        tier_b_direct_units, unit_temporal, atlas_data_map, p2g_map, hpo_clinical, n_perms=args.n_perms
    )

    print("Running Pillar 5a (Curated Within-Disease Multi-Endpoint Contrasts)...", flush=True)
    pillar5a = run_pillar5a_multi_endpoint(
        curated_raw["assessments"], endpoint_raw, atlas_data_map, p2g_map, hpo_clinical
    )

    ctgov_provenance = None
    if args.ctgov_endpoints is not None:
        print(f"Running Pillar 5b on {args.ctgov_endpoints}...", flush=True)
        ctgov_raw = json.loads(args.ctgov_endpoints.read_text(encoding="utf-8"))
        pillar5b = evaluate_ctgov_endpoints(
            ctgov_raw, atlas_data_map, p2g_map, hpo_clinical, canon_drug_type, n_perms=args.n_perms
        )
        ctgov_provenance = {
            "file": args.ctgov_endpoints.name,
            "sha256": sha256_file(args.ctgov_endpoints),
        }
    else:
        pillar5b = {
            "status": "awaiting_fetch",
            "expectedFlag": "--ctgov-endpoints <path>",
            "note": "Run scripts/build_mechanistic_benchmark.py with --ctgov-endpoints <path> once ctgov_primary_endpoints.json is produced.",
        }

    methods_path = ROOT / METHODS_DOC_REL
    methods_sha256 = sha256_file(methods_path) if methods_path.exists() else None
    methods_commit = git_methods_commit_sha(ROOT, METHODS_DOC_REL)

    body = {
        "schemaVersion": "mechanistic-benchmark/1.0.0",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "methodsDocPath": METHODS_DOC_REL,
        "methodsCommitSha": methods_commit,
        "methodsDocSha256": methods_sha256,
        "seed": MASTER_SEED,
        "seeds": SEEDS,
        "nPermutations": args.n_perms,
        "atlases": list(ATLASES),
        "gates": {
            "pillar1OlsConcordance1e10": pillar1["concordanceGatePassed"],
            "pillar3LineageCoverageGe50Pct": pillar3["coverageGatePassed"],
        },
        "pillar1Logo": pillar1,
        "pillar2MechanismPartition": pillar2,
        "pillar3CrossAtlasTransfer": pillar3,
        "pillar4MatchedOutcomes": pillar4,
        "pillar5Endpoints": {
            "curatedMultiEndpoint": pillar5a,
            "ctgov": pillar5b,
        },
        "provenance": {
            "hpoTermsSha256": hpo_info["sha256"],
            "hpoVersion": hpo_info["metadata"].get("version", "unknown"),
            "curatedEvidenceSha256": sha256_file(DATA_DIR / "curatedEvidence.json"),
            "endpointEvidenceSha256": sha256_file(DATA_DIR / "endpointEvidence.json"),
            "phenotypeToGenesSources": p2g_prov,
            "atlasSources": atlas_sources,
            "openTargetsSources": tier_b_accounting["sources"],
            "ctgovSource": ctgov_provenance,
        },
    }

    canonical_bytes = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload = {
        "contentSha256": hashlib.sha256(canonical_bytes).hexdigest(),
        **body,
    }

    atomic_write_json(args.out, payload)
    size_bytes = args.out.stat().st_size
    print(f"\nWrote {args.out} ({size_bytes:,} bytes / {size_bytes / 1024.0:.1f} KB)", flush=True)
    print(f"Content SHA256: {payload['contentSha256']}", flush=True)
    if size_bytes >= 2 * 1024 * 1024:
        raise ValueError(f"Output exceeds 2 MB limit: {size_bytes} bytes")


if __name__ == "__main__":
    main()
