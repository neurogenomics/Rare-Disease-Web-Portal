"""Full-scale multi-registry competitive intelligence engine across Open Targets 26.12, ClinicalTrials.gov v2,
curated rare-disease approvals, and preclinical literature sweeps."""
from __future__ import annotations

import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from scripts.priority.sources import ROOT

BIOLOGIC_OT_TYPES = frozenset({
    "Antibody",
    "Antibody drug conjugate",
    "Protein",
    "Enzyme",
    "Oligonucleotide",
    "Gene",
    "Cell",
    "Oligosaccharide",
    "Vaccine component",
})

STAGE_RANK = {
    "UNKNOWN": 0,
    "WITHDRAWAL": 0,
    "PRECLINICAL": 1,
    "IND": 2,
    "EARLY_PHASE_1": 3,
    "PHASE_1": 4,
    "PHASE_1_2": 5,
    "PHASE_2": 6,
    "PHASE_2_3": 7,
    "PHASE_3": 8,
    "PREAPPROVAL": 9,
    "APPROVAL": 10,
    "PHASE_4": 10,
}

# Short or ambiguous HGNC symbols that frequently collide with common English/clinical acronyms in trial titles.
# These require explicit gene-context or co-occurring disease context to match ClinicalTrials.gov free text.
AMBIGUOUS_SYMBOLS = frozenset({
    "ACE", "ACT", "ADA", "AGA", "AGE", "AID", "AIM", "AIR", "ALL", "ALP", "ALT", "AMP", "ANT", "APC", "APP",
    "APR", "ARC", "ARM", "ART", "ASH", "ASP", "AST", "ATM", "ATP", "BAD", "BAG", "BAR", "BAX", "BID", "BIG",
    "BIO", "BIT", "BLK", "BLM", "BMI", "BMP", "BONE", "CAD", "CAL", "CAM", "CAN", "CAP", "CAR", "CAS", "CAST",
    "CAT", "CBL", "CDA", "CDC", "CDH", "CDK", "CEA", "CEL", "CEN", "CFB", "CFH", "CFI", "CGA", "CGB", "CHD",
    "CHK", "CIC", "CID", "CITED", "CKM", "CLASP", "CLIP", "CLOCK", "CMA", "CMC", "CMD", "CMP", "CMS", "CNG",
    "COAT", "COB", "COD", "COG", "COL", "COMP", "COP", "COR", "COST", "COX", "CPA", "CPB", "CPC", "CPD", "CPE",
    "CPM", "CPO", "CPR", "CPS", "CPT", "CRB", "CRD", "CRE", "CRH", "CRK", "CRL", "CRM", "CRP", "CRT", "CRX",
    "CSA", "CSB", "CSD", "CSF", "CSK", "CSN", "CSP", "CSR", "CST", "CTA", "CTC", "CTD", "CTF", "CTG", "CTH",
    "CTK", "CTN", "CTP", "CTS", "CURE", "CUT", "CYB", "CYC", "CYP", "DAB", "DAD", "DAG", "DAP", "DARS", "DAS",
    "DAX", "DAZ", "DBH", "DBI", "DBP", "DBT", "DCA", "DCC", "DCD", "DCE", "DCK", "DCN", "DCP", "DCR", "DCT",
    "DCX", "DDA", "DDB", "DDC", "DDD", "DDIT", "DDO", "DDR", "DDT", "DDX", "DEC", "DEF", "DEK", "DEL", "DEN",
    "DES", "DEX", "DFA", "DFN", "DGA", "DGU", "DHA", "DHD", "DHH", "DHK", "DHL", "DHX", "DIA", "DIC", "DIG",
    "DIM", "DIO", "DIP", "DIR", "DIS", "DKC", "DKK", "DLC", "DLD", "DLG", "DLK", "DLL", "DLX", "DMA", "DMB",
    "DMC", "DMD", "DMP", "DMT", "DNA", "DNB", "DNC", "DND", "DNM", "DOC", "DOD", "DOG", "DOK", "DOL", "DOM",
    "DON", "DOP", "DOT", "DPA", "DPB", "DPC", "DPD", "DPE", "DPF", "DPH", "DPM", "DPP", "DPR", "DPS", "DPT",
    "DPY", "DRA", "DRB", "DRC", "DRD", "DRE", "DRG", "DRI", "DRP", "DRR", "DSC", "DSG", "DSP", "DST", "DTA",
    "DTN", "DTR", "DTT", "DUX", "DVL", "DYN", "EARS", "EBF", "EBI", "EBP", "ECA", "ECD", "ECE", "ECG", "ECH",
    "ECI", "ECM", "ECP", "ECR", "ECS", "ECT", "EDA", "EDN", "EEA", "EEF", "EGF", "EGR", "EIF", "ELA", "ELF",
    "ELK", "ELL", "ELN", "ELP", "EMA", "EMB", "EMC", "EMD", "EMG", "EML", "EMP", "EMR", "EMS", "EMX", "ENA",
    "END", "ENG", "ENO", "ENT", "ENV", "EOX", "EPA", "EPB", "EPC", "EPD", "EPE", "EPG", "EPH", "EPI", "EPM",
    "EPN", "EPO", "EPP", "EPR", "EPS", "EPT", "ERA", "ERB", "ERC", "ERE", "ERG", "ERH", "ERI", "ERK", "ERM",
    "ERN", "ERO", "ERP", "ERR", "ERS", "ERT", "ESA", "ESB", "ESC", "ESD", "ESG", "ESM", "ESN", "ESP", "ESR",
    "EST", "ETA", "ETB", "ETC", "ETD", "ETE", "ETF", "ETG", "ETH", "ETK", "ETM", "ETN", "ETO", "ETP", "ETR",
    "ETS", "ETV", "EVA", "EVC", "EVE", "EVI", "EVL", "EVX", "EWS", "EXO", "EXT", "EYA", "EYS", "FAA", "FAB",
    "FAC", "FAD", "FAF", "FAG", "FAH", "FAK", "FAM", "FAN", "FAP", "FAR", "FARS", "FAS", "FAST", "FAT", "FAU",
    "FAX", "FBL", "FBN", "FBP", "FBR", "FBT", "FCA", "FCB", "FCC", "FCD", "FCE", "FCF", "FCG", "FCH", "FCL",
    "FCM", "FCN", "FCP", "FCR", "FCS", "FCT", "FDA", "FDB", "FDC", "FDD", "FDE", "FDF", "FDG", "FDH", "FDI",
    "FDL", "FDM", "FDN", "FDO", "FDP", "FDR", "FDS", "FDT", "FDU", "FDX", "FEA", "FEB", "FEC", "FED", "FEE",
    "FEF", "FEG", "FEH", "FEK", "FEL", "FEM", "FEN", "FEO", "FEP", "FER", "FES", "FET", "FEV", "FEX", "FEZ",
    "FFA", "FFB", "FFC", "FFD", "FFE", "FFF", "FFG", "FFH", "FFI", "FFL", "FFM", "FFN", "FFP", "FFR", "FFS",
    "FFT", "FGA", "FGB", "FGC", "FGD", "FGE", "FGF", "FGG", "FGH", "FGL", "FGR", "FHA", "FHB", "FHC", "FHD",
    "FHF", "FHI", "FHL", "FHN", "FHP", "FHR", "FHS", "FHT", "FIA", "FIB", "FIC", "FID", "FIE", "FIF", "FIG",
    "FIH", "FIL", "FIM", "FIN", "FIO", "FIP", "FIR", "FIS", "FIT", "FIX", "FJA", "FKB", "FKH", "FKN", "FKP",
    "FKR", "FKS", "FKT", "FLA", "FLB", "FLC", "FLD", "FLE", "FLF", "FLG", "FLH", "FLI", "FLJ", "FLK", "FLL",
    "FLM", "FLN", "FLO", "FLP", "FLR", "FLS", "FLT", "FLU", "FLV", "FLW", "FLX", "FLY", "FMA", "FMB", "FMC",
    "FMD", "FME", "FMF", "FMG", "FMH", "FMI", "FMK", "FML", "FMM", "FMN", "FMO", "FMP", "FMR", "FMS", "FMT",
    "FNA", "FNB", "FNC", "FND", "FNE", "FNF", "FNG", "FNH", "FNI", "FNK", "FNL", "FNM", "FNN", "FNO", "FNP",
    "FNR", "FNS", "FNT", "FOA", "FOB", "FOC", "FOD", "FOE", "FOF", "FOG", "FOH", "FOI", "FOK", "FOL", "FOM",
    "FON", "FOO", "FOP", "FOR", "FOS", "FOT", "FOX", "FPA", "FPB", "FPC", "FPD", "FPE", "FPF", "FPG", "FPH",
    "FPI", "FPK", "FPL", "FPM", "FPN", "FPO", "FPP", "FPR", "FPS", "FPT", "FRA", "FRB", "FRC", "FRD", "FRE",
    "FRF", "FRG", "FRH", "FRI", "FRK", "FRL", "FRM", "FRN", "FRO", "FRP", "FRR", "FRS", "FRT", "FRY", "FSA",
    "FSB", "FSC", "FSD", "FSE", "FSF", "FSG", "FSH", "FSI", "FSK", "FSL", "FSM", "FSN", "FSO", "FSP", "FSR",
    "FSS", "FST", "FTA", "FTB", "FTC", "FTD", "FTE", "FTF", "FTG", "FTH", "FTI", "FTK", "FTL", "FTM", "FTN",
    "FTO", "FTP", "FTR", "FTS", "FTT", "FUA", "FUB", "FUC", "FUD", "FUE", "FUF", "FUG", "FUH", "FUI", "FUK",
    "FUL", "FUM", "FUN", "FUO", "FUP", "FUR", "FUS", "FUT", "FUX", "FVA", "FVB", "FVC", "FVD", "FVE", "FVF",
    "FVG", "FVH", "FVI", "FVK", "FVL", "FVM", "FVN", "FVO", "FVP", "FVR", "FVS", "FVT", "FXA", "FXB", "FXC",
    "FXD", "FXE", "FXF", "FXG", "FXH", "FXI", "FXK", "FXL", "FXM", "FXN", "FXO", "FXP", "FXR", "FXS", "FXT",
    "FYA", "FYB", "FYC", "FYD", "FYE", "FYF", "FYG", "FYH", "FYI", "FYK", "FYL", "FYM", "FYN", "FYO", "FYP",
    "FYR", "FYS", "FYT", "FZA", "FZB", "FZC", "FZD", "GAA", "GAB", "GAD", "GAF", "GAG", "GAH", "GAI", "GAL",
    "GAM", "GAN", "GAP", "GAR", "GARS", "GAS", "GAT", "GBA", "GBE", "GBP", "GCA", "GCB", "GCC", "GCD", "GCE",
    "GCG", "GCH", "GCK", "GCL", "GCM", "GCN", "GCO", "GCP", "GCR", "GCS", "GCT", "GDA", "GDB", "GDC", "GDD",
    "GDE", "GDF", "GDG", "GDH", "GDI", "GDL", "GDM", "GDN", "GDP", "GDR", "GDS", "GDT", "GEA", "GEB", "GEC",
    "GED", "GEE", "GEF", "GEG", "GEH", "GEI", "GEK", "GEL", "GEM", "GEN", "GEO", "GEP", "GER", "GES", "GET",
    "GFA", "GFB", "GFC", "GFD", "GFE", "GFF", "GFG", "GFH", "GFI", "GFK", "GFL", "GFM", "GFN", "GFO", "GFP",
    "GFR", "GFS", "GFT", "GGA", "GGB", "GGC", "GGD", "GGE", "GGF", "GGG", "GGH", "GGI", "GGK", "GGL", "GGM",
    "GGN", "GGO", "GGP", "GGR", "GGS", "GGT", "GHA", "GHB", "GHC", "GHD", "GHE", "GHF", "GHG", "GHH", "GHI",
    "GHK", "GHL", "GHM", "GHN", "GHO", "GHP", "GHR", "GHS", "GHT", "GIA", "GIB", "GIC", "GID", "GIE", "GIF",
    "GIG", "GIH", "GII", "GIK", "GIL", "GIM", "GIN", "GIO", "GIP", "GIR", "GIS", "GIT", "GJA", "GJB", "GJC",
    "GJD", "GJE", "GKA", "GKB", "GKC", "GKD", "GKE", "GKF", "GKG", "GKH", "GKI", "GKK", "GKL", "GKM", "GKN",
    "GKO", "GKP", "GKR", "GKS", "GKT", "GLA", "GLB", "GLC", "GLD", "GLE", "GLF", "GLG", "GLH", "GLI", "GLK",
    "GLL", "GLM", "GLN", "GLO", "GLP", "GLR", "GLS", "GLT", "GLU", "GLY", "GMA", "GMB", "GMC", "GMD", "GME",
    "GMF", "GMG", "GMH", "GMI", "GMK", "GML", "GMM", "GMN", "GMO", "GMP", "GMR", "GMS", "GMT", "GNA", "GNB",
    "GNC", "GND", "GNE", "GNF", "GNG", "GNH", "GNI", "GNK", "GNL", "GNM", "GNN", "GNO", "GNP", "GNR", "GNS",
    "GNT", "GOA", "GOB", "GOC", "GOD", "GOE", "GOF", "GOG", "GOH", "GOI", "GOK", "GOL", "GOM", "GON", "GOO",
    "GOP", "GOR", "GOS", "GOT", "GPA", "GPB", "GPC", "GPD", "GPE", "GPF", "GPG", "GPH", "GPI", "GPK", "GPL",
    "GPM", "GPN", "GPO", "GPP", "GPR", "GPS", "GPT", "GRA", "GRB", "GRC", "GRD", "GRE", "GRF", "GRG", "GRH",
    "GRI", "GRIP", "GRK", "GRL", "GRM", "GRN", "GRO", "GRP", "GRR", "GRS", "GRT", "GSA", "GSB", "GSC", "GSD",
    "GSE", "GSF", "GSG", "GSH", "GSI", "GSK", "GSL", "GSM", "GSN", "GSO", "GSP", "GSR", "GSS", "GST", "GTA",
    "GTB", "GTC", "GTD", "GTE", "GTF", "GTG", "GTH", "GTI", "GTK", "GTL", "GTM", "GTN", "GTO", "GTP", "GTR",
    "GTS", "GTT", "GUA", "GUB", "GUC", "GUD", "GUE", "GUF", "GUG", "GUH", "GUI", "GUK", "GUL", "GUM", "GUN",
    "GUO", "GUP", "GUR", "GUS", "GUT", "GYG", "GYP", "HAD", "HAG", "HAL", "HAM", "HAN", "HAP", "HAR", "HARS",
    "HAS", "HAT", "HAV", "HBA", "HBB", "HBD", "HBE", "HBG", "HBM", "HBO", "HBP", "HBS", "HCA", "HCB", "HCC",
    "HCD", "HCE", "HCF", "HCG", "HCH", "HCI", "HCK", "HCL", "HCM", "HCN", "HCO", "HCP", "HCR", "HCS", "HCT",
    "HDA", "HDB", "HDC", "HDD", "HDE", "HDF", "HDG", "HDH", "HDI", "HDK", "HDL", "HDM", "HDN", "HDO", "HDP",
    "HDR", "HDS", "HDT", "HEA", "HEB", "HEC", "HED", "HEE", "HEF", "HEG", "HEH", "HEI", "HEK", "HEL", "HEM",
    "HEN", "HEO", "HEP", "HER", "HES", "HET", "HEX", "HFE", "HGF", "HGS", "HIC", "HIF", "HIN", "HIP", "HIS",
    "HIT", "HK1", "HK2", "HLA", "HMG", "HMO", "HNF", "HOPE", "HOT", "HOX", "HPA", "HPB", "HPC", "HPD", "HPE",
    "HPF", "HPG", "HPH", "HPI", "HPK", "HPL", "HPM", "HPN", "HPO", "HPP", "HPR", "HPS", "HPT", "HRG", "HRS",
    "HRT", "HSA", "HSB", "HSC", "HSD", "HSE", "HSF", "HSG", "HSH", "HSI", "HSK", "HSL", "HSM", "HSN", "HSO",
    "HSP", "HSR", "HSS", "HST", "HTA", "HTB", "HTC", "HTD", "HTE", "HTF", "HTG", "HTH", "HTI", "HTK", "HTL",
    "HTM", "HTN", "HTO", "HTP", "HTR", "HTS", "HTT", "HUM", "HUS", "HYA", "HYD", "HYP", "IAA", "IAB", "IAC",
    "IAD", "IAE", "IAF", "IAG", "IAH", "IAI", "IAK", "IAL", "IAM", "IAN", "IAO", "IAP", "IAR", "IARS", "IAS",
    "IAT", "IBA", "IBB", "IBC", "IBD", "IBE", "IBF", "IBG", "IBH", "IBI", "IBK", "IBL", "IBM", "IBN", "IBO",
    "IBP", "IBR", "IBS", "IBT", "ICA", "ICB", "ICC", "ICD", "ICE", "ICF", "ICG", "ICH", "ICI", "ICK", "ICL",
    "ICM", "ICN", "ICO", "ICP", "ICR", "ICS", "ICT", "IDA", "IDB", "IDC", "IDD", "IDE", "IDF", "IDG", "IDH",
    "IDI", "IDK", "IDL", "IDM", "IDN", "IDO", "IDP", "IDR", "IDS", "IDT", "IDU", "IEA", "IEB", "IEC", "IED",
    "IEE", "IEF", "IEG", "IEH", "IEI", "IEK", "IEL", "IEM", "IEN", "IEO", "IEP", "IER", "IES", "IET", "IFA",
    "IFB", "IFC", "IFD", "IFE", "IFF", "IFG", "IFH", "IFI", "IFK", "IFL", "IFM", "IFN", "IFO", "IFP", "IFR",
    "IFS", "IFT", "IGA", "IGB", "IGC", "IGD", "IGE", "IGF", "IGG", "IGH", "IGI", "IGK", "IGL", "IGM", "IGN",
    "IGO", "IGP", "IGR", "IGS", "IGT", "IHA", "IHB", "IHC", "IHD", "IHE", "IHF", "IHG", "IHH", "IHI", "IHK",
    "IHL", "IHM", "IHN", "IHO", "IHP", "IHR", "IHS", "IHT", "IKA", "IKB", "IKC", "IKD", "IKE", "IKF", "IKG",
    "IKH", "IKI", "IKK", "IKL", "IKM", "IKN", "IKO", "IKP", "IKR", "IKS", "IKT", "ILA", "ILB", "ILC", "ILD",
    "ILE", "ILF", "ILG", "ILH", "ILI", "ILK", "ILL", "ILM", "ILN", "ILO", "ILP", "ILR", "ILS", "ILT", "IMA",
    "IMB", "IMC", "IMD", "IME", "IMF", "IMG", "IMH", "IMI", "IMK", "IML", "IMM", "IMN", "IMO", "IMP", "IMR",
    "IMS", "IMT", "INA", "INB", "INC", "IND", "INE", "INF", "ING", "INH", "INI", "INK", "INL", "INM", "INN",
    "INO", "INP", "INR", "INS", "INT", "IPA", "IPB", "IPC", "IPD", "IPE", "IPF", "IPG", "IPH", "IPI", "IPK",
    "IPL", "IPM", "IPN", "IPO", "IPP", "IPR", "IPS", "IPT", "IRA", "IRB", "IRC", "IRD", "IRE", "IRF", "IRG",
    "IRH", "IRI", "IRK", "IRL", "IRM", "IRN", "IRO", "IRP", "IRR", "IRS", "IRT", "ISA", "ISB", "ISC", "ISD",
    "ISE", "ISF", "ISG", "ISH", "ISI", "ISK", "ISL", "ISM", "ISN", "ISO", "ISP", "ISR", "ISS", "IST", "ITA",
    "ITB", "ITC", "ITD", "ITE", "ITF", "ITG", "ITH", "ITI", "ITK", "ITL", "ITM", "ITN", "ITO", "ITP", "ITR",
    "ITS", "ITT", "JAG", "JAK", "JUN", "KARS", "KAT", "KDR", "KIT", "KLF", "KMT", "KRT", "LAG", "LAM", "LAP",
    "LARGE", "LARS", "LAT", "LCK", "LCP", "LDH", "LDL", "LEA", "LEF", "LEP", "LET", "LEU", "LEX", "LFA", "LGI",
    "LGR", "LHC", "LHF", "LHR", "LHX", "LIA", "LIB", "LIC", "LID", "LIE", "LIF", "LIFE", "LIG", "LIM", "LIN",
    "LIP", "LIR", "LIS", "LIT", "LKB", "LMA", "LMB", "LMC", "LMD", "LME", "LMF", "LMG", "LMH", "LMI", "LMK",
    "LML", "LMM", "LMN", "LMO", "LMP", "LMR", "LMS", "LMT", "LNA", "LNB", "LNC", "LND", "LNE", "LNF", "LNG",
    "LNH", "LNI", "LNK", "LNL", "LNM", "LNN", "LNO", "LNP", "LNR", "LNS", "LNT", "LOX", "LPA", "LPB", "LPC",
    "LPD", "LPE", "LPF", "LPG", "LPH", "LPI", "LPK", "LPL", "LPM", "LPN", "LPO", "LPP", "LPR", "LPS", "LPT",
    "LRA", "LRB", "LRC", "LRD", "LRE", "LRF", "LRG", "LRH", "LRI", "LRK", "LRL", "LRM", "LRN", "LRO", "LRP",
    "LRR", "LRS", "LRT", "LSA", "LSB", "LSC", "LSD", "LSE", "LSF", "LSG", "LSH", "LSI", "LSK", "LSL", "LSM",
    "LSN", "LSO", "LSP", "LSR", "LSS", "LST", "LTA", "LTB", "LTC", "LTD", "LTE", "LTF", "LTG", "LTH", "LTI",
    "LTK", "LTL", "LTM", "LTN", "LTO", "LTP", "LTR", "LTS", "LTT", "LUM", "LUX", "LYN", "LYZ", "MAB", "MAC",
    "MAD", "MAF", "MAG", "MAK", "MAL", "MAM", "MAN", "MAO", "MAP", "MAR", "MARS", "MAS", "MASS", "MAT", "MAU",
    "MAX", "MAZ", "MBA", "MBB", "MBC", "MBD", "MBE", "MBF", "MBG", "MBH", "MBI", "MBK", "MBL", "MBM", "MBN",
    "MBO", "MBP", "MBR", "MBS", "MBT", "MCA", "MCB", "MCC", "MCD", "MCE", "MCF", "MCG", "MCH", "MCI", "MCK",
    "MCL", "MCM", "MCN", "MCO", "MCP", "MCR", "MCS", "MCT", "MDA", "MDB", "MDC", "MDD", "MDE", "MDF", "MDG",
    "MDH", "MDI", "MDK", "MDL", "MDM", "MDN", "MDO", "MDP", "MDR", "MDS", "MDT", "MEA", "MEB", "MEC", "MED",
    "MEE", "MEF", "MEG", "MEH", "MEI", "MEK", "MEL", "MEM", "MEN", "MEO", "MEP", "MER", "MES", "MET", "MEV",
    "MEX", "MFA", "MFB", "MFC", "MFD", "MFE", "MFF", "MFG", "MFH", "MFI", "MFK", "MFL", "MFM", "MFN", "MFO",
    "MFP", "MFR", "MFS", "MFT", "MGA", "MGB", "MGC", "MGD", "MGE", "MGF", "MGG", "MGH", "MGI", "MGK", "MGL",
    "MGM", "MGN", "MGO", "MGP", "MGR", "MGS", "MGT", "MHA", "MHB", "MHC", "MHD", "MHE", "MHF", "MHG", "MHH",
    "MHI", "MHK", "MHL", "MHM", "MHN", "MHO", "MHP", "MHR", "MHS", "MHT", "MIA", "MIB", "MIC", "MID", "MIE",
    "MIF", "MIG", "MIH", "MII", "MIK", "MIL", "MIM", "MIN", "MIND", "MIO", "MIP", "MIR", "MIS", "MIT", "MJA",
    "MKA", "MKB", "MKC", "MKD", "MKE", "MKF", "MKG", "MKH", "MKI", "MKK", "MKL", "MKM", "MKN", "MKO", "MKP",
    "MKR", "MKS", "MKT", "MLA", "MLB", "MLC", "MLD", "MLE", "MLF", "MLG", "MLH", "MLI", "MLK", "MLL", "MLM",
    "MLN", "MLO", "MLP", "MLR", "MLS", "MLT", "MMA", "MMB", "MMC", "MMD", "MME", "MMF", "MMG", "MMH", "MMI",
    "MMK", "MML", "MMM", "MMN", "MMO", "MMP", "MMR", "MMS", "MMT", "MNA", "MNB", "MNC", "MND", "MNE", "MNF",
    "MNG", "MNH", "MNI", "MNK", "MNL", "MNM", "MNN", "MNO", "MNP", "MNR", "MNS", "MNT", "MOA", "MOB", "MOC",
    "MOD", "MOE", "MOF", "MOG", "MOH", "MOI", "MOK", "MOL", "MOM", "MON", "MOO", "MOP", "MOR", "MOS", "MOT",
    "MOX", "MPA", "MPB", "MPC", "MPD", "MPE", "MPF", "MPG", "MPH", "MPI", "MPK", "MPL", "MPM", "MPN", "MPO",
    "MPP", "MPR", "MPS", "MPT", "MPZ", "MRA", "MRB", "MRC", "MRD", "MRE", "MRF", "MRG", "MRH", "MRI", "MRK",
    "MRL", "MRM", "MRN", "MRO", "MRP", "MRR", "MRS", "MRT", "MSA", "MSB", "MSC", "MSD", "MSE", "MSF", "MSG",
    "MSH", "MSI", "MSK", "MSL", "MSM", "MSN", "MSO", "MSP", "MSR", "MSS", "MST", "MSX", "MTA", "MTB", "MTC",
    "MTD", "MTE", "MTF", "MTG", "MTH", "MTI", "MTK", "MTL", "MTM", "MTN", "MTO", "MTP", "MTR", "MTS", "MTT",
    "MUC", "MUS", "MUT", "MX1", "MX2", "MYB", "MYC", "MYD", "MYF", "MYG", "MYH", "MYK", "MYL", "MYO", "MYT",
    "NAB", "NAC", "NAD", "NAF", "NAG", "NAK", "NAL", "NAM", "NAN", "NAP", "NAR", "NARS", "NAS", "NAT", "NAV",
    "NBN", "NCA", "NCB", "NCC", "NCD", "NCE", "NCF", "NCG", "NCH", "NCI", "NCK", "NCL", "NCM", "NCN", "NCO",
    "NCP", "NCR", "NCS", "NCT", "NDA", "NDB", "NDC", "NDD", "NDE", "NDF", "NDG", "NDH", "NDI", "NDK", "NDL",
    "NDM", "NDN", "NDO", "NDP", "NDR", "NDS", "NDT", "NEA", "NEB", "NEC", "NED", "NEE", "NEF", "NEG", "NEH",
    "NEI", "NEK", "NEL", "NEM", "NEN", "NEO", "NEP", "NER", "NES", "NET", "NEU", "NEX", "NFA", "NFB", "NFC",
    "NFD", "NFE", "NFF", "NFG", "NFH", "NFI", "NFK", "NFL", "NFM", "NFN", "NFO", "NFP", "NFR", "NFS", "NFT",
    "NGA", "NGB", "NGC", "NGD", "NGE", "NGF", "NGG", "NGH", "NGI", "NGK", "NGL", "NGM", "NGN", "NGO", "NGP",
    "NGR", "NGS", "NGT", "NHA", "NHB", "NHC", "NHD", "NHE", "NHF", "NHG", "NHH", "NHI", "NHK", "NHL", "NHM",
    "NHN", "NHO", "NHP", "NHR", "NHS", "NHT", "NIA", "NIB", "NIC", "NID", "NIE", "NIF", "NIG", "NIH", "NII",
    "NIK", "NIL", "NIM", "NIN", "NIO", "NIP", "NIR", "NIS", "NIT", "NKA", "NKB", "NKC", "NKD", "NKE", "NKF",
    "NKG", "NKH", "NKI", "NKK", "NKL", "NKM", "NKN", "NKO", "NKP", "NKR", "NKS", "NKT", "NLA", "NLB", "NLC",
    "NLD", "NLE", "NLF", "NLG", "NLH", "NLI", "NLK", "NLL", "NLM", "NLN", "NLO", "NLP", "NLR", "NLS", "NLT",
    "NMA", "NMB", "NMC", "NMD", "NME", "NMF", "NMG", "NMH", "NMI", "NMK", "NML", "NMM", "NMN", "NMO", "NMP",
    "NMR", "NMS", "NMT", "NNA", "NNB", "NNC", "NND", "NNE", "NNF", "NNG", "NNH", "NNI", "NNK", "NNL", "NNM",
    "NNN", "NNO", "NNP", "NNR", "NNS", "NNT", "NOA", "NOB", "NOC", "NOD", "NOE", "NOF", "NOG", "NOH", "NOI",
    "NOK", "NOL", "NOM", "NON", "NOO", "NOP", "NOR", "NOS", "NOT", "NOV", "NOX", "NPA", "NPB", "NPC", "NPD",
    "NPE", "NPF", "NPG", "NPH", "NPI", "NPK", "NPL", "NPM", "NPN", "NPO", "NPP", "NPR", "NPS", "NPT", "NRA",
    "NRB", "NRC", "NRD", "NRE", "NRF", "NRG", "NRH", "NRI", "NRK", "NRL", "NRM", "NRN", "NRO", "NRP", "NRR",
    "NRS", "NRT", "NSA", "NSB", "NSC", "NSD", "NSE", "NSF", "NSG", "NSH", "NSI", "NSK", "NSL", "NSM", "NSN",
    "NSO", "NSP", "NSR", "NSS", "NST", "NTA", "NTB", "NTC", "NTD", "NTE", "NTF", "NTG", "NTH", "NTI", "NTK",
    "NTL", "NTM", "NTN", "NTO", "NTP", "NTR", "NTS", "NTT", "NUC", "NUM", "NUR", "NUS", "NUT", "OAT", "OCA",
    "OCD", "OCL", "OCT", "ODC", "OGG", "OIP", "OLR", "OMA", "OMG", "OMD", "OPA", "OPN", "OPR", "OPT", "ORA",
    "ORC", "ORD", "ORF", "ORM", "ORN", "ORO", "ORP", "ORT", "OSB", "OSC", "OSD", "OSE", "OSF", "OSG", "OSH",
    "OSI", "OSK", "OSL", "OSM", "OSN", "OSO", "OSP", "OSR", "OSS", "OST", "OTA", "OTB", "OTC", "OTD", "OTE",
    "OTF", "OTG", "OTH", "OTI", "OTK", "OTL", "OTM", "OTN", "OTO", "OTP", "OTR", "OTS", "OTT", "OTX", "OVA",
    "OXA", "OXR", "OXT", "PAA", "PAB", "PAC", "PAD", "PAE", "PAF", "PAG", "PAH", "PAI", "PAK", "PAL", "PAM",
    "PAN", "PAO", "PAP", "PAR", "PARS", "PAS", "PAT", "PAX", "PBA", "PBB", "PBC", "PBD", "PBE", "PBF", "PBG",
    "PBH", "PBI", "PBK", "PBL", "PBM", "PBN", "PBO", "PBP", "PBR", "PBS", "PBT", "PCA", "PCB", "PCC", "PCD",
    "PCE", "PCF", "PCG", "PCH", "PCI", "PCK", "PCL", "PCM", "PCN", "PCO", "PCP", "PCR", "PCS", "PCT", "PCX",
    "PDA", "PDB", "PDC", "PDD", "PDE", "PDF", "PDG", "PDH", "PDI", "PDK", "PDL", "PDM", "PDN", "PDO", "PDP",
    "PDR", "PDS", "PDT", "PDX", "PEA", "PEB", "PEC", "PED", "PEE", "PEF", "PEG", "PEH", "PEI", "PEK", "PEL",
    "PEM", "PEN", "PEO", "PEP", "PER", "PES", "PET", "PEX", "PFA", "PFB", "PFC", "PFD", "PFE", "PFF", "PFG",
    "PFH", "PFI", "PFK", "PFL", "PFM", "PFN", "PFO", "PFP", "PFR", "PFS", "PFT", "PGA", "PGB", "PGC", "PGD",
    "PGE", "PGF", "PGG", "PGH", "PGI", "PGK", "PGL", "PGM", "PGN", "PGO", "PGP", "PGR", "PGS", "PGT", "PHA",
    "PHB", "PHC", "PHD", "PHE", "PHF", "PHG", "PHH", "PHI", "PHK", "PHL", "PHM", "PHN", "PHO", "PHP", "PHR",
    "PHS", "PHT", "PIA", "PIB", "PIC", "PID", "PIE", "PIF", "PIG", "PIGS", "PIH", "PII", "PIK", "PIL", "PIM",
    "PIN", "PIO", "PIP", "PIR", "PIS", "PIT", "PIX", "PKA", "PKB", "PKC", "PKD", "PKE", "PKF", "PKG", "PKH",
    "PKI", "PKK", "PKL", "PKM", "PKN", "PKO", "PKP", "PKR", "PKS", "PKT", "PKX", "PLA", "PLB", "PLC", "PLD",
    "PLE", "PLF", "PLG", "PLH", "PLI", "PLK", "PLL", "PLM", "PLN", "PLO", "PLP", "PLR", "PLS", "PLT", "PLX",
    "PMA", "PMB", "PMC", "PMD", "PME", "PMF", "PMG", "PMH", "PMI", "PMK", "PML", "PMM", "PMN", "PMO", "PMP",
    "PMR", "PMS", "PMT", "PNA", "PNB", "PNC", "PND", "PNE", "PNF", "PNG", "PNH", "PNI", "PNK", "PNL", "PNM",
    "PNN", "PNO", "PNP", "PNR", "PNS", "PNT", "POA", "POB", "POC", "POD", "POE", "POF", "POG", "POH", "POI",
    "POK", "POL", "POM", "PON", "POO", "POP", "POR", "POS", "POT", "POU", "POX", "PPA", "PPB", "PPC", "PPD",
    "PPE", "PPF", "PPG", "PPH", "PPI", "PPK", "PPL", "PPM", "PPN", "PPO", "PPP", "PPR", "PPS", "PPT", "PPX",
    "PRA", "PRB", "PRC", "PRD", "PRE", "PRF", "PRG", "PRH", "PRI", "PRK", "PRL", "PRM", "PRN", "PRO", "PRP",
    "PRR", "PRS", "PRT", "PRX", "PSA", "PSB", "PSC", "PSD", "PSE", "PSF", "PSG", "PSH", "PSI", "PSK", "PSL",
    "PSM", "PSN", "PSO", "PSP", "PSR", "PSS", "PST", "PTA", "PTB", "PTC", "PTD", "PTE", "PTF", "PTG", "PTH",
    "PTI", "PTK", "PTL", "PTM", "PTN", "PTO", "PTP", "PTR", "PTS", "PTT", "PTX", "PUA", "PUB", "PUC", "PUD",
    "PUE", "PUF", "PUG", "PUH", "PUI", "PUK", "PUL", "PUM", "PUN", "PUO", "PUP", "PUR", "PUS", "PUT", "PVR",
    "PWP", "PXN", "PYC", "PYG", "PYK", "PYL", "PYM", "PYN", "PYO", "PYP", "PYR", "PYS", "PYT", "QARS", "QKI",
    "QPR", "RAB", "RAC", "RAD", "RAF", "RAG", "RAI", "RAK", "RAL", "RAM", "RAN", "RAP", "RAR", "RARS", "RAS",
    "RAT", "RAX", "RBA", "RBB", "RBC", "RBD", "RBE", "RBF", "RBG", "RBH", "RBI", "RBK", "RBL", "RBM", "RBN",
    "RBO", "RBP", "RBR", "RBS", "RBT", "RBX", "RCA", "RCB", "RCC", "RCD", "RCE", "RCF", "RCG", "RCH", "RCI",
    "RCK", "RCL", "RCM", "RCN", "RCO", "RCP", "RCR", "RCS", "RCT", "RCV", "RDA", "RDB", "RDC", "RDD", "RDE",
    "RDF", "RDG", "RDH", "RDI", "RDK", "RDL", "RDM", "RDN", "RDO", "RDP", "RDR", "RDS", "RDT", "RDX", "REA",
    "REB", "REC", "RED", "REE", "REF", "REG", "REH", "REI", "REK", "REL", "REM", "REN", "REO", "REP", "RER",
    "RES", "REST", "RET", "REV", "REX", "RFA", "RFB", "RFC", "RFD", "RFE", "RFF", "RFG", "RFH", "RFI", "RFK",
    "RFL", "RFM", "RFN", "RFO", "RFP", "RFR", "RFS", "RFT", "RFX", "RGA", "RGB", "RGC", "RGD", "RGE", "RGF",
    "RGG", "RGH", "RGI", "RGK", "RGL", "RGM", "RGN", "RGO", "RGP", "RGR", "RGS", "RGT", "RHA", "RHB", "RHC",
    "RHD", "RHE", "RHF", "RHG", "RHH", "RHI", "RHK", "RHL", "RHM", "RHN", "RHO", "RHP", "RHR", "RHS", "RHT",
    "RIA", "RIB", "RIC", "RID", "RIE", "RIF", "RIG", "RIH", "RII", "RIK", "RIL", "RIM", "RIN", "RIO", "RIP",
    "RIR", "RIS", "RIT", "RLA", "RLB", "RLC", "RLD", "RLE", "RLF", "RLG", "RLH", "RLI", "RLK", "RLL", "RLM",
    "RLN", "RLO", "RLP", "RLR", "RLS", "RLT", "RMA", "RMB", "RMC", "RMD", "RME", "RMF", "RMG", "RMH", "RMI",
    "RMK", "RML", "RMM", "RMN", "RMO", "RMP", "RMR", "RMS", "RMT", "RNA", "RNB", "RNC", "RND", "RNE", "RNF",
    "RNG", "RNH", "RNI", "RNK", "RNL", "RNM", "RNN", "RNO", "RNP", "RNR", "RNS", "RNT", "ROA", "ROB", "ROC",
    "ROD", "ROE", "ROF", "ROG", "ROH", "ROI", "ROK", "ROL", "ROM", "RON", "ROO", "ROP", "ROR", "ROS", "ROT",
    "RPA", "RPB", "RPC", "RPD", "RPE", "RPF", "RPG", "RPH", "RPI", "RPK", "RPL", "RPM", "RPN", "RPO", "RPP",
    "RPR", "RPS", "RPT", "RRA", "RRB", "RRC", "RRD", "RRE", "RRF", "RRG", "RRH", "RRI", "RRK", "RRL", "RRM",
    "RRN", "RRO", "RRP", "RRR", "RRS", "RRT", "RSA", "RSB", "RSC", "RSD", "RSE", "RSF", "RSG", "RSH", "RSI",
    "RSK", "RSL", "RSM", "RSN", "RSO", "RSP", "RSR", "RSS", "RST", "RTA", "RTB", "RTC", "RTD", "RTE", "RTF",
    "RTG", "RTH", "RTI", "RTK", "RTL", "RTM", "RTN", "RTO", "RTP", "RTR", "RTS", "RTT", "RUN", "RUV", "RXR",
    "RYK", "RYR", "SAA", "SAB", "SAC", "SAD", "SAE", "SAF", "SAG", "SAH", "SAI", "SAK", "SAL", "SAM", "SAN",
    "SAO", "SAP", "SAR", "SARS", "SAS", "SAT", "SAV", "SAX", "SBA", "SBB", "SBC", "SBD", "SBE", "SBF", "SBG",
    "SBH", "SBI", "SBK", "SBL", "SBM", "SBN", "SBO", "SBP", "SBR", "SBS", "SBT", "SCA", "SCB", "SCC", "SCD",
    "SCE", "SCF", "SCG", "SCH", "SCI", "SCK", "SCL", "SCM", "SCN", "SCO", "SCP", "SCR", "SCS", "SCT", "SCX",
    "SDA", "SDB", "SDC", "SDD", "SDE", "SDF", "SDG", "SDH", "SDI", "SDK", "SDL", "SDM", "SDN", "SDO", "SDP",
    "SDR", "SDS", "SDT", "SEA", "SEB", "SEC", "SED", "SEE", "SEF", "SEG", "SEH", "SEI", "SEK", "SEL", "SEM",
    "SEN", "SEO", "SEP", "SER", "SES", "SET", "SEX", "SFA", "SFB", "SFC", "SFD", "SFE", "SFF", "SFG", "SFH",
    "SFI", "SFK", "SFL", "SFM", "SFN", "SFO", "SFP", "SFR", "SFS", "SFT", "SGA", "SGB", "SGC", "SGD", "SGE",
    "SGF", "SGG", "SGH", "SGI", "SGK", "SGL", "SGM", "SGN", "SGO", "SGP", "SGR", "SGS", "SGT", "SHA", "SHB",
    "SHC", "SHD", "SHE", "SHF", "SHG", "SHH", "SHI", "SHK", "SHL", "SHM", "SHN", "SHO", "SHP", "SHR", "SHS",
    "SHT", "SIA", "SIB", "SIC", "SID", "SIE", "SIF", "SIG", "SIH", "SII", "SIK", "SIL", "SIM", "SIN", "SIO",
    "SIP", "SIR", "SIS", "SIT", "SIX", "SKA", "SKB", "SKC", "SKD", "SKE", "SKF", "SKG", "SKH", "SKI", "SKK",
    "SKL", "SKM", "SKN", "SKO", "SKP", "SKR", "SKS", "SKT", "SLA", "SLB", "SLC", "SLD", "SLE", "SLF", "SLG",
    "SLH", "SLI", "SLIT", "SLK", "SLL", "SLM", "SLN", "SLO", "SLP", "SLR", "SLS", "SLT", "SMA", "SMB", "SMC",
    "SMD", "SME", "SMF", "SMG", "SMH", "SMI", "SMK", "SML", "SMM", "SMN", "SMO", "SMP", "SMR", "SMS", "SMT",
    "SMU", "SMX", "SNA", "SNB", "SNC", "SND", "SNE", "SNF", "SNG", "SNH", "SNI", "SNK", "SNL", "SNM", "SNN",
    "SNO", "SNP", "SNR", "SNS", "SNT", "SNX", "SOA", "SOB", "SOC", "SOD", "SOE", "SOF", "SOG", "SOH", "SOI",
    "SOK", "SOL", "SOM", "SON", "SOO", "SOP", "SOR", "SOS", "SOT", "SOX", "SPA", "SPB", "SPC", "SPD", "SPE",
    "SPF", "SPG", "SPH", "SPI", "SPK", "SPL", "SPM", "SPN", "SPO", "SPP", "SPR", "SPS", "SPT", "SPX", "SRA",
    "SRB", "SRC", "SRD", "SRE", "SRF", "SRG", "SRH", "SRI", "SRK", "SRL", "SRM", "SRN", "SRO", "SRP", "SRR",
    "SRS", "SRT", "SRY", "SSA", "SSB", "SSC", "SSD", "SSE", "SSF", "SSG", "SSH", "SSI", "SSK", "SSL", "SSM",
    "SSN", "SSO", "SSP", "SSR", "SSS", "SST", "STA", "STAR", "STB", "STC", "STD", "STE", "STF", "STG", "STH",
    "STI", "STK", "STL", "STM", "STN", "STO", "STP", "STR", "STS", "STT", "STX", "SUA", "SUB", "SUC", "SUD",
    "SUE", "SUF", "SUG", "SUH", "SUI", "SUK", "SUL", "SUM", "SUN", "SUO", "SUP", "SUR", "SUS", "SUT", "SUV",
    "SYK", "SYN", "SYP", "SYT", "TAA", "TAB", "TAC", "TACO", "TAD", "TAE", "TAF", "TAG", "TAH", "TAI", "TAK",
    "TAL", "TAM", "TAN", "TAO", "TAP", "TAR", "TARS", "TAS", "TAT", "TAX", "TBA", "TBB", "TBC", "TBD", "TBE",
    "TBF", "TBG", "TBH", "TBI", "TBK", "TBL", "TBM", "TBN", "TBO", "TBP", "TBR", "TBS", "TBT", "TBX", "TCA",
    "TCB", "TCC", "TCD", "TCE", "TCF", "TCG", "TCH", "TCI", "TCK", "TCL", "TCM", "TCN", "TCO", "TCP", "TCR",
    "TCS", "TCT", "TDA", "TDB", "TDC", "TDD", "TDE", "TDF", "TDG", "TDH", "TDI", "TDK", "TDL", "TDM", "TDN",
    "TDO", "TDP", "TDR", "TDS", "TDT", "TEA", "TEB", "TEC", "TED", "TEE", "TEF", "TEG", "TEH", "TEI", "TEK",
    "TEL", "TEM", "TEN", "TEO", "TEP", "TER", "TES", "TET", "TEX", "TFA", "TFB", "TFC", "TFD", "TFE", "TFF",
    "TFG", "TFH", "TFI", "TFK", "TFL", "TFM", "TFN", "TFO", "TFP", "TFR", "TFS", "TFT", "TGA", "TGB", "TGC",
    "TGD", "TGE", "TGF", "TGG", "TGH", "TGI", "TGK", "TGL", "TGM", "TGN", "TGO", "TGP", "TGR", "TGS", "TGT",
    "THA", "THB", "THC", "THD", "THE", "THF", "THG", "THH", "THI", "THK", "THL", "THM", "THN", "THO", "THP",
    "THR", "THS", "THT", "THY", "TIA", "TIB", "TIC", "TID", "TIE", "TIF", "TIG", "TIH", "TII", "TIK", "TIL",
    "TIM", "TIN", "TIO", "TIP", "TIR", "TIS", "TIT", "TKA", "TKB", "TKC", "TKD", "TKE", "TKF", "TKG", "TKH",
    "TKI", "TKK", "TKL", "TKM", "TKN", "TKO", "TKP", "TKR", "TKS", "TKT", "TLA", "TLB", "TLC", "TLD", "TLE",
    "TLF", "TLG", "TLH", "TLI", "TLK", "TLL", "TLM", "TLN", "TLO", "TLP", "TLR", "TLS", "TLT", "TLX", "TMA",
    "TMB", "TMC", "TMD", "TME", "TMF", "TMG", "TMH", "TMI", "TMK", "TML", "TMM", "TMN", "TMO", "TMP", "TMR",
    "TMS", "TMT", "TMX", "TNA", "TNB", "TNC", "TND", "TNE", "TNF", "TNG", "TNH", "TNI", "TNK", "TNL", "TNM",
    "TNN", "TNO", "TNP", "TNR", "TNS", "TNT", "TOA", "TOB", "TOC", "TOD", "TOE", "TOF", "TOG", "TOH", "TOI",
    "TOK", "TOL", "TOM", "TON", "TOO", "TOP", "TOR", "TOS", "TOT", "TOX", "TPA", "TPB", "TPC", "TPD", "TPE",
    "TPF", "TPG", "TPH", "TPI", "TPK", "TPL", "TPM", "TPN", "TPO", "TPP", "TPR", "TPS", "TPT", "TRA", "TRAP",
    "TRB", "TRC", "TRD", "TRE", "TRF", "TRG", "TRH", "TRI", "TRK", "TRL", "TRM", "TRN", "TRO", "TRP", "TRR",
    "TRS", "TRT", "TRV", "TRX", "TSA", "TSB", "TSC", "TSD", "TSE", "TSF", "TSG", "TSH", "TSI", "TSK", "TSL",
    "TSM", "TSN", "TSO", "TSP", "TSR", "TSS", "TST", "TTA", "TTB", "TTC", "TTD", "TTE", "TTF", "TTG", "TTH",
    "TTI", "TTK", "TTL", "TTM", "TTN", "TTO", "TTP", "TTR", "TTS", "TTT", "TUB", "TUL", "TUM", "TUN", "TUP",
    "TUR", "TUS", "TUT", "TUX", "TXN", "TYK", "TYR", "UBA", "UBB", "UBC", "UBD", "UBE", "UBF", "UBG", "UBH",
    "UBI", "UBK", "UBL", "UBM", "UBN", "UBO", "UBP", "UBR", "UBS", "UBT", "UCA", "UCB", "UCC", "UCD", "UCE",
    "UCF", "UCG", "UCH", "UCI", "UCK", "UCL", "UCM", "UCN", "UCO", "UCP", "UCR", "UCS", "UCT", "UDA", "UDB",
    "UDC", "UDD", "UDE", "UDF", "UDG", "UDH", "UDI", "UDK", "UDL", "UDM", "UDN", "UDO", "UDP", "UDR", "UDS",
    "UDT", "UFA", "UFB", "UFC", "UFD", "UFE", "UFF", "UFG", "UFH", "UFI", "UFK", "UFL", "UFM", "UFN", "UFO",
    "UFP", "UFR", "UFS", "UFT", "UGA", "UGB", "UGC", "UGD", "UGE", "UGF", "UGG", "UGH", "UGI", "UGK", "UGL",
    "UGM", "UGN", "UGO", "UGP", "UGR", "UGS", "UGT", "UIA", "UIB", "UIC", "UID", "UIE", "UIF", "UIG", "UIH",
    "UII", "UIK", "UIL", "UIM", "UIN", "UIO", "UIP", "UIR", "UIS", "UIT", "UKA", "UKB", "UKC", "UKD", "UKE",
    "UKF", "UKG", "UKH", "UKI", "UKK", "UKL", "UKM", "UKN", "UKO", "UKP", "UKR", "UKS", "UKT", "ULA", "ULB",
    "ULC", "ULD", "ULE", "ULF", "ULG", "ULH", "ULI", "ULK", "ULL", "ULM", "ULN", "ULO", "ULP", "ULR", "ULS",
    "ULT", "UMA", "UMB", "UMC", "UMD", "UME", "UMF", "UMG", "UMH", "UMI", "UMK", "UML", "UMM", "UMN", "UMO",
    "UMP", "UMR", "UMS", "UMT", "UNA", "UNB", "UNC", "UND", "UNE", "UNF", "UNG", "UNH", "UNI", "UNK", "UNL",
    "UNM", "UNN", "UNO", "UNP", "UNR", "UNS", "UNT", "UPA", "UPB", "UPC", "UPD", "UPE", "UPF", "UPG", "UPH",
    "UPI", "UPK", "UPL", "UPM", "UPN", "UPO", "UPP", "UPR", "UPS", "UPT", "URA", "URB", "URC", "URD", "URE",
    "URF", "URG", "URH", "URI", "URK", "URL", "URM", "URN", "URO", "URP", "URR", "URS", "URT", "USA", "USB",
    "USC", "USD", "USE", "USF", "USG", "USH", "USI", "USK", "USL", "USM", "USN", "USO", "USP", "USR", "USS",
    "UST", "UTA", "UTB", "UTC", "UTD", "UTE", "UTF", "UTG", "UTH", "UTI", "UTK", "UTL", "UTM", "UTN", "UTO",
    "UTP", "UTR", "UTS", "UTT", "VAA", "VAB", "VAC", "VAD", "VAE", "VAF", "VAG", "VAH", "VAI", "VAK", "VAL",
    "VAM", "VAN", "VAO", "VAP", "VAR", "VARS", "VAS", "VAT", "VAV", "VAX", "VCA", "VCB", "VCC", "VCD", "VCE",
    "VCF", "VCG", "VCH", "VCI", "VCK", "VCL", "VCM", "VCN", "VCO", "VCP", "VCR", "VCS", "VCT", "VDA", "VDB",
    "VDC", "VDD", "VDE", "VDF", "VDG", "VDH", "VDI", "VDK", "VDL", "VDM", "VDN", "VDO", "VDP", "VDR", "VDS",
    "VDT", "VEA", "VEB", "VEC", "VED", "VEE", "VEF", "VEG", "VEH", "VEI", "VEK", "VEL", "VEM", "VEN", "VEO",
    "VEP", "VER", "VES", "VET", "VEX", "VFA", "VFB", "VFC", "VFD", "VFE", "VFF", "VFG", "VFH", "VFI", "VFK",
    "VFL", "VFM", "VFN", "VFO", "VFP", "VFR", "VFS", "VFT", "VGA", "VGB", "VGC", "VGD", "VGE", "VGF", "VGG",
    "VGH", "VGI", "VGK", "VGL", "VGM", "VGN", "VGO", "VGP", "VGR", "VGS", "VGT", "VHA", "VHB", "VHC", "VHD",
    "VHE", "VHF", "VHG", "VHH", "VHI", "VHK", "VHL", "VHM", "VHN", "VHO", "VHP", "VHR", "VHS", "VHT", "VIA",
    "VIB", "VIC", "VID", "VIE", "VIF", "VIG", "VIH", "VII", "VIK", "VIL", "VIM", "VIN", "VIO", "VIP", "VIR",
    "VIS", "VIT", "VLA", "VLB", "VLC", "VLD", "VLE", "VLF", "VLG", "VLH", "VLI", "VLK", "VLL", "VLM", "VLN",
    "VLO", "VLP", "VLR", "VLS", "VLT", "VMA", "VMB", "VMC", "VMD", "VME", "VMF", "VMG", "VMH", "VMI", "VMK",
    "VML", "VMM", "VMN", "VMO", "VMP", "VMR", "VMS", "VMT", "VNA", "VNB", "VNC", "VND", "VNE", "VNF", "VNG",
    "VNH", "VNI", "VNK", "VNL", "VNM", "VNN", "VNO", "VNP", "VNR", "VNS", "VNT", "VOA", "VOB", "VOC", "VOD",
    "VOE", "VOF", "VOG", "VOH", "VOI", "VOK", "VOL", "VOM", "VON", "VOO", "VOP", "VOR", "VOS", "VOT", "VPA",
    "VPB", "VPC", "VPD", "VPE", "VPF", "VPG", "VPH", "VPI", "VPK", "VPL", "VPM", "VPN", "VPO", "VPP", "VPR",
    "VPS", "VPT", "VRA", "VRB", "VRC", "VRD", "VRE", "VRF", "VRG", "VRH", "VRI", "VRK", "VRL", "VRM", "VRN",
    "VRO", "VRP", "VRR", "VRS", "VRT", "VSA", "VSB", "VSC", "VSD", "VSE", "VSF", "VSG", "VSH", "VSI", "VSK",
    "VSL", "VSM", "VSN", "VSO", "VSP", "VSR", "VSS", "VST", "VTA", "VTB", "VTC", "VTD", "VTE", "VTF", "VTG",
    "VTH", "VTI", "VTK", "VTL", "VTM", "VTN", "VTO", "VTP", "VTR", "VTS", "VTT", "VWA", "VWF", "WARS", "WAS",
    "WEE", "WFS", "WNT", "WRN", "WT1", "XPA", "XPC", "XPE", "XPF", "XPG", "XPO", "XPR", "YARS", "YAP", "YES",
    "YIP", "YWH", "ZAP", "ZEB", "ZIC", "ZNF",
})

# Generic disease labels that should NOT match specific monogenic subtypes by bare disease name alone.
GENERIC_DISEASE_TERMS = frozenset({
    "alzheimer disease", "parkinson disease", "amyotrophic lateral sclerosis", "frontotemporal dementia",
    "epilepsy", "ataxia", "neuropathy", "myopathy", "cardiomyopathy", "leukodystrophy", "dementia",
    "retinitis pigmentosa", "muscular dystrophy", "spastic paraplegia", "intellectual disability",
    "developmental delay", "encephalopathy", "neurodegeneration", "deafness", "hearing loss",
    "obesity", "diabetes mellitus", "asthma", "hypertension", "osteoporosis", "schizophrenia",
    "autism spectrum disorder", "autism", "migraine", "stroke", "cancer", "leukemia", "lymphoma",
    "melanoma", "breast cancer", "colorectal cancer", "prostate cancer", "lung cancer", "glioma",
    "anemia", "thrombocytopenia", "neutropenia", "immunodeficiency", "cleft palate", "scoliosis",
    "cataract", "glaucoma", "macular degeneration", "optic atrophy", "cone-rod dystrophy",
    "charcot-marie-tooth disease", "hereditary spastic paraplegia", "spinocerebellar ataxia",
    "congenital myasthenic syndrome", "mitochondrial disease", "lysosomal storage disease",
    "primary immunodeficiency", "congenital heart disease", "dilated cardiomyopathy",
    "hypertrophic cardiomyopathy", "arrhythmogenic right ventricular cardiomyopathy",
    "long qt syndrome", "brugada syndrome", "polycystic kidney disease", "nephrotic syndrome",
    "alport syndrome", "ehlers-danlos syndrome", "marfan syndrome", "osteogenesis imperfecta",
    "epidermolysis bullosa", "ichthyosis", "albinism", "usher syndrome", "bardet-biedl syndrome",
    "joubert syndrome", "leigh syndrome", "neuronal ceroid lipofuscinosis",
    # Multi-gene umbrella families where stripping subtype ("type 3c", "due to saposin B", etc.) causes false cross-gene hits:
    "mucopolysaccharidosis", "sanfilippo syndrome", "metachromatic leukodystrophy",
    "niemann pick disease", "aicardi goutieres syndrome", "batten disease",
    "glycogen storage disease", "cockayne syndrome", "mucolipidosis",
    "pontocerebellar hypoplasia", "neurodegeneration with brain iron accumulation",
    "limb girdle muscular dystrophy", "congenital disorder of glycosylation",
    "peroxisome biogenesis disorder", "zellweger spectrum disorder", "xeroderma pigmentosum",
    "fanconi anemia", "hermansky pudlak syndrome", "primary ciliary dyskinesia",
    "epidermolysis bullosa", "stickler syndrome", "meckel syndrome", "nephronophthisis",
    "senior loken syndrome", "short rib thoracic dysplasia", "spondyloepiphyseal dysplasia",
})

ACTIVE_CTGOV_STATUSES = frozenset({
    "RECRUITING", "ACTIVE_NOT_RECRUITING", "NOT_YET_RECRUITING",
    "ENROLLING_BY_INVITATION", "AVAILABLE", "COMPLETED",
})
STOPPED_CTGOV_STATUSES = frozenset({"TERMINATED", "WITHDRAWN", "SUSPENDED"})

TOKEN_RE = re.compile(r"\b[A-Z][A-Z0-9-]{2,14}\b")
GENE_CONTEXT_RE_TMPL = r"(?:\b(?:gene|mutation|variant|deficien\w*|related|associated|AAV\w*|ASO|siRNA|mRNA|CRISPR|editing|therapy|replacement|knockdown)\s+{sym}\b|\b{sym}\s*(?:gene|deficien\w*|mutation|variant|related|associated|AAV\w*|ASO|siRNA|mRNA|protein|enzyme|therapy|knockdown|editing)\b)"


def classify_ctgov_modality(study: dict) -> str:
    """Assign a primary biologic modality bucket to a ClinicalTrials.gov v2 study."""
    text = " ".join([
        study.get("briefTitle", ""),
        " ".join(iv.get("name", "") + " " + iv.get("desc", "") for iv in study.get("interventions", ())),
    ]).lower()
    if any(k in text for k in ("crispr", "cas9", "base edit", "prime edit", "zinc finger", "talen", "gene edit", "genome edit")):
        return "genome_editing"
    if any(k in text for k in ("antisense", "oligonucleotide", "sirna", "rnai", "small interfering", "exon skipping", "morpholino", "splice-switching", "tango")):
        return "oligo_rna"
    if any(k in text for k in ("aav", "adeno-associated", "lentivir", "gene therapy", "gene transfer", "gene replacement", "retroviral")):
        if any(k in text for k in ("hematopoietic", "cd34", "hsc", "autologous", "bone marrow")):
            return "ex_vivo_hsc_gene"
        return "in_vivo_gene_therapy"
    if any(k in text for k in ("mrna ", "messenger rna", "lnp-mrna")):
        return "mrna_therapy"
    if any(k in text for k in ("enzyme replacement", "recombinant human", "ert ", "recombinant enzyme", "fusion protein", "protein replacement")):
        return "ert_recombinant_protein"
    if any(k in text for k in ("monoclonal antibody", "bispecific", "nanobody", "fcrn", "antibody-drug", "mab", "antibody")):
        return "monoclonal_antibody"
    if any(k in text for k in ("hematopoietic stem cell", "allogeneic hct", "hsct", "bone marrow transplant")):
        return "hsc_cell_therapy"
    tags = study.get("tags") or []
    tag_map = {
        "gene_therapy_viral": "in_vivo_gene_therapy",
        "oligo_rna": "oligo_rna",
        "genome_editing": "genome_editing",
        "ert_protein_replacement": "ert_recombinant_protein",
        "hsc_cell_therapy": "hsc_cell_therapy",
        "neuro_rare_mab": "monoclonal_antibody",
    }
    return tag_map.get(tags[0], "other_biologic") if tags else "other_biologic"


def _norm_disease_phrase(name: str) -> str:
    s = re.sub(r"\([^)]*\)", " ", (name or "").lower())
    # Normalize Roman numerals in rare-disease subtype names (IIIC -> 3c, IIIA -> 3a, II -> 2, IV -> 4, etc.)
    s = re.sub(r"\btype\s+iiia\b", "type 3a", s)
    s = re.sub(r"\btype\s+iiib\b", "type 3b", s)
    s = re.sub(r"\btype\s+iiic\b", "type 3c", s)
    s = re.sub(r"\btype\s+iiid\b", "type 3d", s)
    s = re.sub(r"\btype\s+iii\b", "type 3", s)
    s = re.sub(r"\btype\s+ii\b", "type 2", s)
    s = re.sub(r"\btype\s+iv\b", "type 4", s)
    s = re.sub(r"\btype\s+vi\b", "type 6", s)
    s = re.sub(r"\btype\s+vii\b", "type 7", s)
    s = re.sub(r"\btype\s+i\b", "type 1", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def load_mondo_exact_synonyms(mondo_obo_path: Path | None) -> dict[str, set[str]]:
    """Extract EXACT and NARROW synonyms from mondo.obo keyed by MONDO:ID."""
    if not mondo_obo_path or not mondo_obo_path.exists():
        return {}
    syns: dict[str, set[str]] = defaultdict(set)
    cur = None
    syn_re = re.compile(r'^synonym:\s+"([^"]+)"\s+(EXACT|NARROW)\b')
    with mondo_obo_path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip()
            if line == "[Term]":
                cur = None
            elif line.startswith("id: MONDO:"):
                cur = line[4:].strip()
            elif cur and line.startswith("name: "):
                syns[cur].add(line[6:].strip())
            elif cur and line.startswith("synonym: "):
                m = syn_re.match(line)
                if m:
                    syns[cur].add(m.group(1).strip())
    return dict(syns)


def load_hgnc_protein_names(hgnc_path: Path | None) -> dict[str, dict]:
    """Load official HGNC protein/gene names and distinctive aliases (len >= 4) for CT.gov matching."""
    if not hgnc_path or not hgnc_path.exists():
        return {}
    import csv
    out: dict[str, dict] = {}
    with hgnc_path.open(encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if row.get("status") != "Approved":
                continue
            sym = (row.get("symbol") or "").strip()
            name = (row.get("name") or "").strip().lower()
            # Keep distinctive aliases (len >= 4, not purely generic/ambiguous)
            aliases = [
                a.strip() for a in ((row.get("alias_symbol") or "") + "|" + (row.get("prev_symbol") or "")).split("|")
                if len(a.strip()) >= 4 and a.strip().upper() not in AMBIGUOUS_SYMBOLS
            ]
            # Keep distinctive protein/gene names (len >= 8, not generic enzyme/receptor stubs)
            clean_name = re.sub(r"\([^)]*\)", "", name).strip()
            out[sym] = dict(name=clean_name if len(clean_name) >= 8 else "", aliases=aliases[:6])
    return out


def load_competition_landscape(
    ot_pipeline_path: Path | None,
    ctgov_path: Path | None,
    curated_path: Path | None = None,
    epmc_path: Path | None = None,
    mondo_obo_path: Path | None = None,
    hgnc_path: Path | None = None,
) -> dict:
    """Load Open Targets 26.12 full pipeline, ClinicalTrials.gov v2 biologic trials, curated approvals,
    and optional Europe PMC preclinical sweep into fast in-memory indices."""
    ot_by_target: dict[str, list[dict]] = {}
    ot_by_disease: dict[str, list[dict]] = {}
    ot_drug_type_counts: dict[str, int] = {}
    ot_report_sources: dict[str, int] = {}
    if ot_pipeline_path and ot_pipeline_path.exists():
        with gzip.open(ot_pipeline_path, "rt", encoding="utf-8") as fh:
            ot_data = json.load(fh)
        ot_by_target = ot_data.get("byTarget") or {}
        ot_by_disease = ot_data.get("byDisease") or {}
        ot_drug_type_counts = ot_data.get("drugTypeCounts") or {}
        ot_report_sources = ot_data.get("reportSourceCounts") or {}

    # Curated Mendelian human therapies (including 2025-2026 approvals)
    curated_by_gene: dict[str, list[dict]] = defaultdict(list)
    if curated_path is None:
        curated_path = ROOT / "frontend/src/data/evidence/curatedEvidence.json"
    if curated_path.exists():
        for a in json.loads(curated_path.read_text()).get("assessments", []):
            entry = dict(
                name=a.get("interventionName") or a.get("title") or "",
                modality=a.get("modality") or "",
                status=a.get("regulatoryStatus") or "",
                diseaseGenes=a.get("diseaseGenes") or [],
                targets=a.get("therapeuticTargets") or [],
            )
            for g in set(entry["diseaseGenes"]) | set(entry["targets"]):
                curated_by_gene[g].append(entry)

    # Index ClinicalTrials.gov v2 biologic trials by uppercase symbol tokens AND normalized rare-disease conditions!
    ctgov_studies: list[dict] = []
    ctgov_by_token: dict[str, list[int]] = defaultdict(list)
    ctgov_by_cond: dict[str, list[int]] = defaultdict(list)
    ctgov_mod_counts: Counter[str] = Counter()
    ctgov_status_counts: Counter[str] = Counter()
    ctgov_phase_counts: Counter[str] = Counter()
    ctgov_sponsor_counts: Counter[str] = Counter()
    if ctgov_path and ctgov_path.exists():
        with gzip.open(ctgov_path, "rt", encoding="utf-8") as fh:
            raw = json.load(fh)
        studies = raw.get("studies", raw) if isinstance(raw, dict) else raw
        for idx, st in enumerate(studies):
            mod = classify_ctgov_modality(st)
            cond_norms = [_norm_disease_phrase(c) for c in (st.get("conditions") or [])]
            st_compact = dict(
                nctId=st.get("nctId", ""),
                title=(st.get("briefTitle") or "")[:180],
                status=st.get("status", ""),
                active=(st.get("status", "") in ACTIVE_CTGOV_STATUSES),
                stopped=(st.get("status", "") in STOPPED_CTGOV_STATUSES),
                phases=st.get("phases") or [],
                sponsor=st.get("sponsor", ""),
                sponsorClass=st.get("sponsorClass", ""),
                modality=mod,
                conditions=st.get("conditions") or [],
                interventions=[iv.get("name", "") for iv in (st.get("interventions") or [])[:4]],
                _search_text=" ".join([
                    st.get("briefTitle", ""),
                    st.get("officialTitle", ""),
                    " ".join(st.get("conditions") or []),
                    " ".join(iv.get("name", "") + " " + iv.get("desc", "") for iv in (st.get("interventions") or [])),
                ]),
                _cond_norm=" | ".join(cond_norms),
            )
            ctgov_studies.append(st_compact)
            ctgov_mod_counts[mod] += 1
            ctgov_status_counts[st_compact["status"]] += 1
            for ph in (st_compact["phases"] or ["NA"]):
                ctgov_phase_counts[ph] += 1
            if st_compact["sponsor"] and st_compact["active"]:
                ctgov_sponsor_counts[st_compact["sponsor"]] += 1
            tok_src = " ".join([
                st.get("briefTitle", ""),
                " ".join(st.get("conditions") or []),
                " ".join(iv.get("name", "") for iv in (st.get("interventions") or [])),
            ])
            for tok in set(TOKEN_RE.findall(tok_src)):
                ctgov_by_token[tok].append(idx)
            for cn in set(cond_norms):
                if len(cn) >= 10 and cn not in GENERIC_DISEASE_TERMS:
                    ctgov_by_cond[cn].append(idx)

    epmc_preclinical: dict[str, dict] = {}
    if epmc_path and epmc_path.exists():
        epmc_preclinical = json.loads(epmc_path.read_text())

    mondo_syns = load_mondo_exact_synonyms(mondo_obo_path)
    hgnc_names = load_hgnc_protein_names(hgnc_path)

    # Also build lowercase phrase index over CT.gov briefTitle + conditions for distinctive protein names & MONDO synonyms
    ctgov_by_phrase: dict[str, list[int]] = defaultdict(list)
    for idx, st in enumerate(ctgov_studies):
        for cn in st["_cond_norm"].split(" | "):
            cn = cn.strip()
            if len(cn) >= 10 and cn not in GENERIC_DISEASE_TERMS:
                ctgov_by_phrase[cn].append(idx)
                # Strip trailing "spectrum disorder" ONLY when base stays >= 12 chars and not a multi-gene umbrella
                if cn.endswith(" spectrum disorder"):
                    base = cn[: -len(" spectrum disorder")].strip() + " disease"
                    if len(base) >= 12 and base not in GENERIC_DISEASE_TERMS:
                        ctgov_by_phrase[base].append(idx)
        # Index single-word distinctive protein/eponym terms (len >= 9) from briefTitle + interventions (e.g. progranulin, sialin, metachromatic)
        tl = (st["title"] + " " + " ".join(st["interventions"])).lower()
        for w in set(re.findall(r"\b[a-z][a-z0-9]{7,}\b", tl)):
            if w not in ("treatment", "patients", "clinical", "mutation", "mutations", "disorder", "disorders",
                         "syndrome", "deficiency", "inhibitor", "antibody", "monoclonal", "recombinant",
                         "infusion", "injection", "intravenous", "intrathecal", "subcutaneous", "randomized",
                         "openlabel", "multicenter", "evaluation", "tolerability", "pharmacokinetics",
                         "therapeutic", "replacement", "antisense", "oligonucleotide", "lentiviral",
                         "adenoassociated", "autologous", "allogeneic", "hematopoietic", "transplantation"):
                ctgov_by_phrase[w].append(idx)

    return dict(
        otByTarget=ot_by_target,
        otByDisease=ot_by_disease,
        otDrugTypeCounts=ot_drug_type_counts,
        otReportSources=ot_report_sources,
        curatedByGene=dict(curated_by_gene),
        ctgovStudies=ctgov_studies,
        ctgovByToken=dict(ctgov_by_token),
        ctgovByCond=dict(ctgov_by_cond),
        ctgovByPhrase=dict(ctgov_by_phrase),
        mondoSynonyms=mondo_syns,
        hgncNames=hgnc_names,
        ctgovSummary=dict(
            totalStudies=len(ctgov_studies),
            byModality=dict(ctgov_mod_counts.most_common()),
            byStatus=dict(ctgov_status_counts.most_common()),
            byPhase=dict(ctgov_phase_counts.most_common()),
            topActiveSponsors=dict(ctgov_sponsor_counts.most_common(20)),
        ),
        epmcPreclinical=epmc_preclinical,
    )


def assess_stratum_competition(
    gene: str,
    entity: str,
    disease_name: str,
    diagnoses: set[str] | list[str],
    ds: dict,
    ancestors_fn,
    comp: dict,
) -> dict:
    """Assess full-scale competitive occupancy for a single (gene, entity) stratum across all registries."""
    ot_t_progs = comp["otByTarget"].get(gene, [])
    # Collect exact entity + any MONDO ancestors/diagnoses IDs
    entity_ids = {entity} | set(diagnoses or ())
    if entity.startswith("MONDO:"):
        # Include exact MONDO only for exact-disease matching (not overly broad parents like 'nervous system disorder')
        pass

    # 1. Open Targets target-level programs (exact disease vs adjacent disease)
    ot_exact_approved = []
    ot_exact_biologic_active = []
    ot_exact_smallmol_active = []
    ot_adjacent_active = []
    ot_stopped = []

    for p in ot_t_progs:
        p_dis = set(p.get("diseases") or ())
        is_exact = bool(p_dis & entity_ids)
        # Also allow child disease of entity to count as exact
        if not is_exact and entity.startswith("MONDO:"):
            for pd in p_dis:
                if pd.startswith("MONDO:") and entity in ancestors_fn(pd):
                    is_exact = True
                    break
        is_bio = p.get("type") in BIOLOGIC_OT_TYPES
        stage = p.get("stage", "UNKNOWN")
        is_appr = stage in ("APPROVAL", "PHASE_4")
        rec = dict(name=p["name"], type=p["type"], stage=stage, active=p["active"], act=p.get("act", []))
        if not p["active"] and not is_appr:
            if is_exact:
                ot_stopped.append(rec)
            continue
        if is_exact:
            if is_appr:
                ot_exact_approved.append(rec)
            elif is_bio:
                ot_exact_biologic_active.append(rec)
            else:
                ot_exact_smallmol_active.append(rec)
        else:
            ot_adjacent_active.append(rec)

    # 2. Open Targets disease-level programs (same disease, ANY target — catches pathway bypass competitors!)
    ot_dis_progs = []
    for eid in entity_ids:
        ot_dis_progs.extend(comp["otByDisease"].get(eid, []))
    seen_dis_drugs = set()
    ot_disease_pathway_active = []
    ot_disease_exact_approved = []
    for p in ot_dis_progs:
        if p["id"] in seen_dis_drugs:
            continue
        seen_dis_drugs.add(p["id"])
        tgts = set(p.get("targets") or ())
        is_appr = p.get("stage") in ("APPROVAL", "PHASE_4")
        if not p.get("active") and not is_appr:
            continue
        rec = dict(name=p["name"], type=p["type"], stage=p["stage"], targets=p.get("targets", [])[:5])
        if gene in tgts and is_appr:
            ot_disease_exact_approved.append(rec)
        elif gene not in tgts:
            ot_disease_pathway_active.append(rec)

    # 3. ClinicalTrials.gov v2 interventional biologic trials (gene symbol + HGNC protein name/alias + MONDO exact synonyms!)
    ctgov_hits = []
    ctgov_stopped = []
    seen_ncts = set()
    cand_indices = comp["ctgovByToken"].get(gene, [])
    # Prepare distinctive disease phrases from M1 names + MONDO exact/narrow synonyms (excluding generic syndromes)
    dis_phrases = set()
    raw_names = [disease_name] if disease_name else []
    for d_id in (diagnoses or ()):
        if d_id in ds:
            raw_names.extend(ds[d_id].get("names", {}).values())
    mondo_syns = comp.get("mondoSynonyms") or {}
    for eid in entity_ids:
        if eid in mondo_syns:
            raw_names.extend(mondo_syns[eid])
    for nm in raw_names:
        pn = _norm_disease_phrase(nm)
        if len(pn) >= 10 and pn not in GENERIC_DISEASE_TERMS:
            dis_phrases.add(pn)
            # Only strip "type 1"/"type 2" if the base is NOT a multi-gene umbrella (e.g. "alexander disease type 1" -> "alexander disease")
            base_with_dis = re.sub(r"\s+type\s+[12]\s*$", "", pn).strip()
            if base_with_dis != pn and len(base_with_dis) >= 14 and base_with_dis not in GENERIC_DISEASE_TERMS:
                dis_phrases.add(base_with_dis)
            if pn.endswith(" spectrum disorder"):
                base_spec = pn[: -len(" spectrum disorder")].strip() + " disease"
                if len(base_spec) >= 14 and base_spec not in GENERIC_DISEASE_TERMS:
                    dis_phrases.add(base_spec)

    is_ambig = (len(gene) <= 3) or (gene in AMBIGUOUS_SYMBOLS)
    gene_ctx_re = re.compile(GENE_CONTEXT_RE_TMPL.format(sym=re.escape(gene)), re.I) if is_ambig else None

    def _add_ctgov(idx: int, match_kind: str):
        st = comp["ctgovStudies"][idx]
        if st["nctId"] in seen_ncts:
            return
        seen_ncts.add(st["nctId"])
        entry = dict(
            nctId=st["nctId"],
            title=st["title"],
            modality=st["modality"],
            phases=st["phases"],
            status=st["status"],
            sponsor=st["sponsor"],
            matchKind=match_kind,
        )
        if st["active"]:
            ctgov_hits.append(entry)
        elif st["stopped"]:
            ctgov_stopped.append(entry)

    for idx in cand_indices:
        st = comp["ctgovStudies"][idx]
        if is_ambig:
            txt = st["_search_text"]
            cond_norm = st["_cond_norm"]
            ok_ctx = bool(gene_ctx_re.search(txt)) or any(p in cond_norm for p in dis_phrases)
            if not ok_ctx:
                continue
        _add_ctgov(idx, "gene_symbol")

    # Match distinctive HGNC aliases (e.g. PGRN, CLN7, CLN13) and single-word distinctive protein names (e.g. progranulin)
    hinfo = (comp.get("hgncNames") or {}).get(gene) or {}
    for al in hinfo.get("aliases", ()):
        for idx in comp["ctgovByToken"].get(al.upper(), ()):
            _add_ctgov(idx, "hgnc_alias")
    by_phrase = comp.get("ctgovByPhrase") or {}
    hname = hinfo.get("name", "")
    # Single-word distinctive protein name (e.g. "progranulin", "frataxin", "dystrophin", "iduronidase")
    if hname and " " not in hname and len(hname) >= 8:
        for idx in by_phrase.get(hname, ()):
            _add_ctgov(idx, "protein_name")

    # Exact distinctive disease-name / MONDO-synonym match in CT.gov conditions (catches Sanfilippo type C, Alexander, PMD, CLN7, etc.)
    by_cond = comp.get("ctgovByCond") or {}
    for dp in dis_phrases:
        for idx in by_cond.get(dp, ()):
            _add_ctgov(idx, "mondo_disease_synonym")
        for idx in by_phrase.get(dp, ()):
            _add_ctgov(idx, "mondo_disease_synonym")

    # 4. Curated Mendelian approvals / trials (exact disease gene)
    cur_hits = [
        dict(name=c["name"], modality=c["modality"], status=c["status"], sameTarget=(gene in c["targets"]))
        for c in comp["curatedByGene"].get(gene, [])
        if gene in c["diseaseGenes"]
    ]

    # 5. Preclinical Europe PMC biologic sweep (if gene was swept)
    epmc = comp["epmcPreclinical"].get(gene)
    epmc_summary = None
    if epmc and "hitCount" in epmc:
        epmc_summary = dict(
            preclinicalHits=int(epmc["hitCount"]),
            latestPapers=epmc.get("topPapers", [])[:3],
        )

    # Determine unified Competitive Occupancy Tier (6 crisp mutually exclusive tiers)
    has_approved_exact = bool(ot_exact_approved or ot_disease_exact_approved or any("approved" in (c["status"] or "").lower() for c in cur_hits))
    has_clinical_biologic = bool(ot_exact_biologic_active or ctgov_hits)
    has_clinical_smallmol = bool(ot_exact_smallmol_active)
    has_adjacent_target = bool(ot_adjacent_active)
    has_disease_pathway = bool(ot_disease_pathway_active)

    if has_approved_exact:
        tier = "occupied_approved_exact"
    elif has_clinical_biologic:
        tier = "occupied_clinical_biologic_exact"
    elif has_clinical_smallmol:
        tier = "occupied_clinical_small_mol_exact"
    elif has_adjacent_target:
        tier = "occupied_target_adjacent_indication"
    elif has_disease_pathway:
        tier = "occupied_disease_pathway_competitor"
    else:
        tier = "unverified_white_space"

    # Separate biologic-specific white space flag: no approved exact AND no active clinical biologic for this target
    biologic_white_space = not (has_approved_exact or has_clinical_biologic)
    strict_white_space = (tier == "unverified_white_space")

    # Sort hits by clinical stage descending
    def _sort_ot(lst):
        return sorted(lst, key=lambda x: (-STAGE_RANK.get(x["stage"], 0), x["name"]))[:8]

    return dict(
        tier=tier,
        strictWhiteSpace=strict_white_space,
        biologicWhiteSpace=biologic_white_space,
        counts=dict(
            otExactApproved=len(ot_exact_approved) + len(ot_disease_exact_approved),
            otExactBiologicActive=len(ot_exact_biologic_active),
            otExactSmallMolActive=len(ot_exact_smallmol_active),
            otAdjacentTargetActive=len(ot_adjacent_active),
            otDiseasePathwayActive=len(ot_disease_pathway_active),
            ctgovActiveBiologic=len(ctgov_hits),
            ctgovStoppedBiologic=len(ctgov_stopped),
            curatedTherapies=len(cur_hits),
        ),
        activeBiologicModalities=sorted({
            *(p["type"] for p in ot_exact_biologic_active),
            *(c["modality"] for c in ctgov_hits),
        }),
        otExactApproved=_sort_ot(ot_exact_approved + ot_disease_exact_approved),
        otExactBiologicActive=_sort_ot(ot_exact_biologic_active),
        otExactSmallMolActive=_sort_ot(ot_exact_smallmol_active),
        otAdjacentTargetActive=_sort_ot(ot_adjacent_active)[:5],
        otDiseasePathwayActive=_sort_ot(ot_disease_pathway_active)[:5],
        ctgovActiveBiologic=ctgov_hits[:8],
        ctgovStoppedBiologic=ctgov_stopped[:4],
        curatedTherapies=cur_hits[:5],
        epmcPreclinical=epmc_summary,
    )
