"""Full human allelic architecture, proteome topology, dosage regions, paralogs, and 3-atlas delivery loaders."""
from __future__ import annotations

import bisect
import csv
import gzip
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from scripts.mechanism_alleles import AA, REVIEW, stop_exon
from scripts.priority.variants import POSITIVE, linked_ids

HGVS_CDNA = re.compile(r"(NM_\d+\.\d+)\(([^)]+)\):c\.(\d+)")
HGVS_PROT = re.compile(r"\(p\.([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2}|fs|Ter|\*|=|\?|del|dup|ins)")
HGVS_SPLICE = re.compile(r":c\.\d+[+-]([12])[^0-9]")
HGVS_SNV_TER = re.compile(r"(NM_\d+\.\d+)\(([^)]+)\):c\.(\d+)([ACGT])>([ACGT]) \(p\.([A-Z][a-z]{2})(\d+)Ter\)")

# Canonical human pathogenic repeat-expansion loci (complements ClinVar Microsatellite,
# which omits several major STR loci including C9orf72, ATXN1, ATXN3, RFC1, CNBP).
CANONICAL_REPEAT_GENES: frozenset[str] = frozenset({
    "HTT", "C9orf72", "DMPK", "CNBP", "ATXN1", "ATXN2", "ATXN3", "ATXN7", "ATXN8OS", "ATXN10",
    "FMR1", "FXN", "AR", "RFC1", "NOTCH2NLC", "PABPN1", "CSTB", "PPP2R2B", "TBP", "ATN1",
    "FGF14", "JPH3", "NOP56", "BEAN1", "DAB1", "MARCHF6", "SAMD12", "STARD7", "TNRC6A",
    "RAPGEF2", "YEATS2", "AFF2", "CBL", "DIP2B", "GIPC1", "LRP12", "NUTM2B-AS1", "RILPL1",
})

UPPER_TAIL_REGULATORY_GENES: frozenset[str] = frozenset({
    "CHD2", "MECP2", "PMP22", "SNCA", "APP", "PLP1", "SHANK3", "RAI1", "UBE3A", "FOXC1",
})


def parse_mondo_isa(path: Path):
    """Build MONDO is_a ancestor lookup without lexical or broad/narrow conflation."""
    parents = defaultdict(set)
    cur = None
    with path.open() as f:
        for line in f:
            line = line.rstrip()
            if line == "[Term]":
                cur = None
            elif line.startswith("id: "):
                cur = line[4:].strip()
            elif cur and line.startswith("is_a: "):
                p = line[6:].split()[0]
                if p.startswith("MONDO:"):
                    parents[cur].add(p)
    cache: dict[str, set[str]] = {}

    def ancestors(node: str) -> set[str]:
        if node in cache:
            return cache[node]
        seen, stack = set(), list(parents.get(node, ()))
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x)
                stack.extend(parents.get(x, ()))
        cache[node] = seen
        return seen

    return parents, ancestors


def decode_stop_codon(seq: str, utr5_len: int, cdna_pos: int, ref_nt: str, alt_nt: str) -> str | None:
    """Decode exact stop codon (TGA/TAG/TAA) from MANE RNA transcript sequence with ref-base verification."""
    tx_pos0 = utr5_len + cdna_pos - 1
    cod_start = utr5_len + ((cdna_pos - 1) // 3) * 3
    if tx_pos0 < 0 or cod_start + 3 > len(seq) or seq[tx_pos0] != ref_nt:
        return None
    wt_cod = seq[cod_start:cod_start + 3]
    offset = (cdna_pos - 1) % 3
    mut_cod = wt_cod[:offset] + alt_nt + wt_cod[offset + 1:]
    return mut_cod if mut_cod in ("TGA", "TAG", "TAA") else None


def load_gnomad(path: Path) -> dict[str, dict]:
    out = {}
    with path.open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("mane_select") != "true" and row["gene"] in out:
                continue

            def flt(k: str) -> float | None:
                v = row.get(k, "")
                if v in ("", "NA", "NaN", "None", None):
                    return None
                try:
                    return float(v)
                except ValueError:
                    return None

            out[row["gene"]] = dict(
                lof_obs=flt("lof.obs"), lof_exp=flt("lof.exp"),
                lof_oe=flt("lof.oe"), loeuf=flt("lof.oe_ci.upper"),
                lof_mu=flt("lof.mu"), mis_mu=flt("mis.mu"), lof_possible=flt("lof.possible"),
                pLI=flt("lof.pLI"), pRec=flt("lof.pRec"), pNull=flt("lof.pNull"),
                lof_z=flt("lof.z_score"), mis_oe=flt("mis.oe"), mis_z=flt("mis.z_score"),
                mis_pphen_oe=flt("mis_pphen.oe"),
            )
    return out


def load_collins(path: Path) -> dict[str, dict]:
    out = {}
    with gzip.open(path, "rt") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            g = row.get("#gene") or row.get("gene") or next(iter(row.values()))
            try:
                out[g] = dict(pHaplo=float(row["pHaplo"]), pTriplo=float(row["pTriplo"]))
            except (ValueError, KeyError):
                pass
    return out


def load_clingen_dosage(gene_path: Path, region_path: Path, gff_path: Path) -> tuple[dict, dict, dict]:
    gene_dose = {}
    with gene_path.open() as f:
        lines = (line for line in f if not line.startswith("#") or line.startswith("#Gene Symbol"))
        for r in csv.DictReader(lines, delimiter="\t"):
            g = r["#Gene Symbol"]

            def sc(val: str) -> int:
                try:
                    return int(val)
                except (ValueError, TypeError):
                    return -9

            gene_dose[g] = dict(
                hi=sc(r["Haploinsufficiency Score"]),
                ts=sc(r["Triplosensitivity Score"]),
                hi_did=r["Haploinsufficiency Disease ID"],
                ts_did=r["Triplosensitivity Disease ID"],
            )

    mane_coords = {}
    with gzip.open(gff_path, "rt") as f:
        for line in f:
            if "\tgene\t" not in line:
                continue
            chrom, _, _, a, b, _, _, _, attrs = line.split("\t")
            m = re.search(r"gene_name=([^;]+)", attrs) or re.search(r"gene=([^;]+)", attrs)
            if m:
                mane_coords[m[1]] = (chrom, int(a), int(b))

    reg_hi3: dict[str, list[str]] = defaultdict(list)
    reg_ts3: dict[str, list[str]] = defaultdict(list)
    with region_path.open() as f:
        lines = (line for line in f if not line.startswith("#") or line.startswith("#ISCA ID"))
        for r in csv.DictReader(lines, delimiter="\t"):
            loc = r.get("Genomic Location", "")
            m = re.match(r"(chr[\dXY]+):([\d,]+)-([\d,]+)", loc.replace(" ", ""))
            if not m:
                continue
            ch, ra, rb = m[1], int(m[2].replace(",", "")), int(m[3].replace(",", ""))
            hi, ts, name = r.get("Haploinsufficiency Score", ""), r.get("Triplosensitivity Score", ""), r.get("ISCA Region Name", "")
            isca = r["#ISCA ID"]
            for g in set(re.findall(r"includes ([A-Z0-9-]+)", name)):
                if hi == "3":
                    reg_hi3[g].append(isca)
                if ts == "3":
                    reg_ts3[g].append(isca)
            if (rb - ra) <= 3_000_000 and (hi == "3" or ts == "3"):
                for g, (gc, ga, gb) in mane_coords.items():
                    if gc == ch and ga <= rb and gb >= ra:
                        if hi == "3" and isca not in reg_hi3[g]:
                            reg_hi3[g].append(isca)
                        if ts == "3" and isca not in reg_ts3[g]:
                            reg_ts3[g].append(isca)
    return gene_dose, dict(reg_hi3), dict(reg_ts3)


def load_uniprot_biologics(path: Path, mane: dict) -> dict[str, dict]:
    csv.field_size_limit(5_000_000)
    out = {}
    with gzip.open(path, "rt") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            g = row["Gene Names (primary)"].strip()
            hgnc_ids = [x.strip() for x in row["HGNC"].split(";") if x.strip()]
            m = mane.get(g)
            if m and hgnc_ids and m["HGNC_ID"] not in hgnc_ids:
                continue
            sub = row["Subunit structure"] or ""
            loc = row["Subcellular location [CC]"] or ""
            sig = row["Signal peptide"] or ""
            tm = row["Transmembrane"] or ""
            topo = row["Topological domain"] or ""
            kw = row["Keywords"] or ""
            cp = [x.strip() for x in (row["ComplexPortal"] or "").split(";") if x.strip()]
            length = int(row["Length"]) if row["Length"].isdigit() else 0

            is_homomer = int(bool(re.search(
                r"\bhomo(?:dimer|trimer|tetramer|pentamer|hexamer|heptamer|octamer|multimer|oligomer|polymer)\b|"
                r"\bself-associat|\bforms?\s+(?:a\s+)?homomer", sub, re.I)))
            is_heteromer = int(bool(re.search(
                r"\bhetero(?:dimer|trimer|tetramer|pentamer|hexamer|multimer|oligomer)\b|"
                r"\bpart of (?:a |the ).{0,40}complex\b|\bcomponent of\b|\bsubunit\b", sub, re.I)))
            is_monomer = int(bool(re.search(r"\bmonomer\b", sub, re.I)) and not is_homomer and not is_heteromer)

            n_tm = len(re.findall(r"\bTRANSMEM\s+\d+", tm))
            kw_list = [x.strip() for x in kw.split(";") if x.strip()]
            kw_set = {x.lower() for x in kw_list}
            has_signal = int("SIGNAL " in sig or "signal" in kw_set)
            is_secreted = int("secreted" in kw_set or bool(re.search(r"\bSecreted\b", loc)))
            is_membrane = int(n_tm > 0 or "Cell membrane" in loc or "Plasma membrane" in loc or "gpi-anchor" in kw_set)
            is_plasma_membrane = int("Cell membrane" in loc or "Plasma membrane" in loc or "gpi-anchor" in kw_set)
            is_lysosomal = int("lysosome" in kw_set or "Lysosome" in loc)
            ecd_aa = sum(int(m_ec[2]) - int(m_ec[1]) + 1
                         for m_ec in re.finditer(r'TOPO_DOM\s+(\d+)\.\.(\d+);\s*/note="Extracellular"', topo))

            out[g] = dict(
                entry=row["Entry"], length=length,
                is_homomer=is_homomer, is_heteromer=is_heteromer, is_monomer=is_monomer,
                n_complexportal=len(cp),
                has_signal=has_signal, n_tm=n_tm, ecd_aa=ecd_aa,
                has_ecd=int(ecd_aa >= 20 or (is_plasma_membrane and has_signal and n_tm == 0)),
                is_secreted=is_secreted, is_membrane=is_membrane, is_plasma_membrane=is_plasma_membrane,
                is_lysosomal=is_lysosomal,
                is_channel=int(bool(kw_set & {"ion channel", "voltage-gated channel", "ligand-gated ion channel"})),
                is_kinase=int(bool(kw_set & {"kinase", "serine/threonine-protein kinase", "tyrosine-protein kinase"})),
                is_receptor=int(bool(kw_set & {"receptor", "g-protein coupled receptor"})),
                is_tf=int(bool(kw_set & {"transcription regulation", "dna-binding"})),
                is_enzyme=int(bool(kw_set & {"hydrolase", "transferase", "oxidoreductase", "ligase", "lyase", "isomerase", "protease", "glycosidase"})),
                is_structural=int(bool(kw_set & {"collagen", "cytoskeleton", "microtubule", "actin-binding", "extracellular matrix", "keratin", "myosin"})),
            )
    return out


def load_hgnc_paralogs(path: Path, max_family_size: int = 20) -> dict[str, list[dict]]:
    """Build tight human paralog compensation map (HGNC protein-coding gene groups, size 2..max_family_size)."""
    group_members: dict[tuple[str, str], set[str]] = defaultdict(set)
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("status") != "Approved" or row.get("locus_group") != "protein-coding gene":
                continue
            sym = row["symbol"]
            gids = [x.strip() for x in (row.get("gene_group_id") or "").split("|") if x.strip()]
            gnms = [x.strip() for x in (row.get("gene_group") or "").split("|") if x.strip()]
            for gid, gnm in zip(gids, gnms):
                group_members[(gid, gnm)].add(sym)

    paralogs: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for (_, gnm), members in group_members.items():
        if 2 <= len(members) <= max_family_size:
            for g in members:
                for p in members - {g}:
                    paralogs[g][p].add(gnm)
    return {
        g: [dict(gene=p, groups=sorted(gnms)[:2]) for p, gnms in sorted(pmap.items())]
        for g, pmap in paralogs.items()
    }


def load_three_atlas_topology(discovery_bundle: Path) -> dict[str, dict]:
    """Compute true primary-organ specificity (argmax top-3 mean in CellWeaver), compartment percentiles,
    and fetal-vs-adult developmental shift (HumanCellLandscape & DescartesHuman)."""
    genes_list = []
    atlases = {}
    with gzip.open(discovery_bundle, "rt") as f:
        for line in f:
            item = json.loads(line)
            if item["path"] == "discovery/genes.json":
                genes_list = [g["g"] for g in json.loads(item["content"])["genes"]]
            elif item["path"].startswith("discovery/expression_"):
                name = item["path"].split("expression_")[1].replace(".json", "")
                atlases[name] = json.loads(item["content"])

    cw, hcl, desc = atlases["CellWeaver_scBaseCount"], atlases["HumanCellLandscape"], atlases["DescartesHuman"]
    cw_cdf, hcl_cdf, desc_cdf = cw["cdf"], hcl["cdf"], desc["cdf"]

    org_idxs: dict[str, list[int]] = defaultdict(list)
    comp_idxs: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(cw["cells"]):
        org = c.split(":")[0].strip()
        cl = c.lower()
        if org == "Brain":
            if "microglia" in cl:
                org_idxs["Brain_Microglia"].append(i)
                comp_idxs["brain_microglia"].append(i)
            else:
                org_idxs["Brain_CNS"].append(i)
                if any(k in cl for k in ("neuron", "astrocyte", "oligodendrocyte")):
                    comp_idxs["brain_neural"].append(i)
        elif org in ("Eye", "Retina"):
            org_idxs["Eye_Retina"].append(i)
            comp_idxs["eye_retina"].append(i)
        elif org == "Liver":
            org_idxs["Liver"].append(i)
            if "hepatocyte" in cl:
                comp_idxs["liver_hep"].append(i)
        elif org in ("Blood", "Bone marrow", "Spleen", "Lymph node", "Thymus"):
            org_idxs["Hematopoietic_Immune"].append(i)
            if any(k in cl for k in ("hsc", "stem", "monocyte", "macrophage", "b cell", "t cell")):
                comp_idxs["hematopoietic"].append(i)
        elif org in ("Heart", "Skeletal muscle", "Muscle"):
            org_idxs["Heart_Muscle"].append(i)
            if "cardiomyocyte" in cl:
                comp_idxs["heart_cardio"].append(i)
        elif org == "Kidney":
            org_idxs["Kidney"].append(i)
        else:
            org_idxs["Other_Somatic"].append(i)

    hcl_fetal = [i for i, c in enumerate(hcl["cells"]) if c.startswith("Fetal_")]
    hcl_adult = [i for i, c in enumerate(hcl["cells"]) if c.startswith("Adult_")]
    desc_neural = [i for i, c in enumerate(desc["cells"]) if any(k in c.lower() for k in ("neuron", "purkinje", "astrocyte", "oligodendrocyte", "microglia", "retinal", "ganglion"))]

    def peak_pct(arr, cdf, idxs):
        if not arr or not idxs:
            return 0.0
        return max((bisect.bisect_right(cdf[i], arr[i]) / len(cdf[i]) for i in idxs if arr[i] is not None and arr[i] > 0), default=0.0)

    out = {}
    for gi, g in enumerate(genes_list):
        row_cw, row_hcl, row_desc = cw["s"][gi], hcl["s"][gi], desc["s"][gi]
        primary_org, top_spec = "Unmapped_Atlas", 0.0
        if row_cw:
            scores = {}
            for org, idxs in org_idxs.items():
                vals = sorted((row_cw[i] for i in idxs if row_cw[i] is not None), reverse=True)
                scores[org] = sum(vals[:3]) / max(1, min(3, len(vals)))
            top_org, top_spec = max(scores.items(), key=lambda kv: kv[1])
            primary_org = "Ubiquitous_Broad" if top_spec < 25 else top_org

        fetal_p = peak_pct(row_hcl, hcl_cdf, hcl_fetal)
        adult_p = peak_pct(row_hcl, hcl_cdf, hcl_adult)
        out[g] = dict(
            primaryOrg=primary_org,
            primarySpec=round(top_spec, 1),
            liverHepPct=round(peak_pct(row_cw, cw_cdf, comp_idxs["liver_hep"]), 3),
            brainNeuralPct=round(peak_pct(row_cw, cw_cdf, comp_idxs["brain_neural"]), 3),
            brainMicrogliaPct=round(peak_pct(row_cw, cw_cdf, comp_idxs["brain_microglia"]), 3),
            eyeRetinaPct=round(peak_pct(row_cw, cw_cdf, comp_idxs["eye_retina"]), 3),
            hematopoieticPct=round(peak_pct(row_cw, cw_cdf, comp_idxs["hematopoietic"]), 3),
            heartCardioPct=round(peak_pct(row_cw, cw_cdf, comp_idxs["heart_cardio"]), 3),
            fetalMaxPct=round(fetal_p, 3),
            adultMaxPct=round(adult_p, 3),
            fetalExcess=round(fetal_p - adult_p, 3),
            descFetalNeuralPct=round(peak_pct(row_desc, desc_cdf, desc_neural), 3),
        )
    return out


def extract_full_clinvar_architecture(
    variant_summary_path: Path,
    gff_path: Path,
    rna_fna_path: Path,
    ds: dict,
    mane: dict,
    nf_genes: dict,
    blocks: dict,
) -> tuple[dict, dict, dict, dict, set]:
    """Single-pass ClinVar GRCh38 extraction with 100% MANE FASTA stop-codon decoding,
    1D missense clustering, NMD vs escape geometry, structural del/dup, and repeat detection."""
    aliases = {k: v["entity"] for k, v in ds.items()}

    # Precompute MANE CDS bp lengths and transcript exon counts
    cds_bp: Counter[str] = Counter()
    with gzip.open(gff_path, "rt") as f:
        for line in f:
            if "\tCDS\t" in line:
                m = re.search(r"Parent=rna-(NM_\d+\.\d+);", line)
                if m:
                    x = line.split("\t")
                    cds_bp[m[1]] += int(x[4]) - int(x[3]) + 1
    gene_aa_len = {g: max(1, cds_bp[m["RefSeq_nuc"]] // 3) for g, m in mane.items() if cds_bp[m["RefSeq_nuc"]]}
    tx_exon_count: dict[str, int] = {}
    for (t, _), bl in blocks.items():
        cnt = len(set(bl))
        if cnt > tx_exon_count.get(t, 0):
            tx_exon_count[t] = cnt
    gene_exon_count = {g: tx_exon_count.get(m["RefSeq_nuc"], 0) for g, m in mane.items()}

    # Load MANE RNA FASTA sequences keyed by base accession
    rna_seq: dict[str, str] = {}
    cur_acc, buf = None, []
    with gzip.open(rna_fna_path, "rt") as f:
        for line in f:
            if line.startswith(">"):
                if cur_acc:
                    rna_seq[cur_acc] = "".join(buf)
                cur_acc = line[1:].split()[0].split(".")[0]
                buf = []
            else:
                buf.append(line.strip().upper())
        if cur_acc:
            rna_seq[cur_acc] = "".join(buf)

    utr5 = {}
    for g, d in nf_genes.items():
        rr = d.get("rnaRegulation") or {}
        if rr.get("maneTranscript") and rr.get("utr5LengthBp") is not None:
            utr5[g] = (rr["maneTranscript"].split(".")[0], int(rr["utr5LengthBp"]))

    def new_bucket():
        return dict(
            n_total=0, n_plof_nmd=0, n_plof_escape=0, n_plof_unknown_nmd=0,
            n_nonsense=0, n_frameshift=0, n_splice=0, n_missense=0, n_inframe=0,
            n_cnv_del=0, n_cnv_dup=0, n_repeat=0,
            n_abe=0, n_cbe=0,
            ptc_codons=Counter(), ptc_pairs=Counter(),
            mis_pos=[], trunc_pos=[], mis_keys=Counter(), nmd_exons=set(),
        )

    by_gene: dict[str, dict] = defaultdict(new_bucket)
    by_pair: dict[tuple[str, str], dict] = defaultdict(new_bucket)
    global_ptc = dict(
        codons=Counter(), pairs=Counter(),
        codon_genes=defaultdict(set), pair_genes=defaultdict(set),
        nmd_by_codon=Counter(), esc_by_codon=Counter(),
    )
    clinvar_repeat_genes: set[str] = set()

    with gzip.open(variant_summary_path, "rt") as stream:
        idx = {k: i for i, k in enumerate(next(stream).rstrip().split("\t"))}
        i_asm, i_sig, i_rev, i_ori = idx["Assembly"], idx["ClinicalSignificance"], idx["ReviewStatus"], idx["OriginSimple"]
        i_typ, i_gen, i_nam, i_chr = idx["Type"], idx["GeneSymbol"], idx["Name"], idx["Chromosome"]
        i_pos, i_ref, i_alt, i_phe, i_hgnc = idx["PositionVCF"], idx["ReferenceAlleleVCF"], idx["AlternateAlleleVCF"], idx["PhenotypeIDS"], idx["HGNC_ID"]

        for line in stream:
            if "\tGRCh38\t" not in line:
                continue
            f = line.rstrip("\n").split("\t")
            if f[i_asm] != "GRCh38" or f[i_sig] not in POSITIVE or f[i_rev] not in REVIEW:
                continue
            if f[i_ori] not in ("germline", "germline/somatic"):
                continue
            g = f[i_gen]
            m = mane.get(g)
            if not m or (f[i_hgnc] not in ("-", "") and f[i_hgnc] != m["HGNC_ID"]):
                continue

            vtype, name, chrom, pos_s = f[i_typ], f[i_nam], f[i_chr], f[i_pos]
            vclass, nmd_state, aa_pos, ex_num = None, None, None, None
            is_abe, is_cbe = False, False
            decoded_stop, decoded_raa = None, None

            rep_m = re.search(r"[ACGT]{3,}\[(\d+)\]", name) if vtype == "Microsatellite" else None
            if rep_m and int(rep_m[1]) >= 15 and "fs)" not in name:
                vclass = "repeat"
                clinvar_repeat_genes.add(g)
            elif vtype == "copy number loss":
                vclass = "cnv_del"
            elif vtype == "copy number gain":
                vclass = "cnv_dup"
            elif vtype == "Duplication" and not HGVS_PROT.search(name):
                vclass = "cnv_dup"
            elif vtype == "Deletion" and not HGVS_PROT.search(name) and not HGVS_SPLICE.search(name):
                vclass = "cnv_del"
            elif HGVS_SPLICE.search(name):
                vclass, nmd_state = "splice", "nmd"
            else:
                pm = HGVS_PROT.search(name)
                cm = HGVS_CDNA.search(name)
                if not pm:
                    continue
                ref_aa, pos_aa_s, alt_aa = pm.groups()
                aa_pos = int(pos_aa_s)
                if alt_aa in ("Ter", "*") or alt_aa == "fs":
                    vclass = "nonsense" if alt_aa in ("Ter", "*") else "frameshift"
                    if cm and pos_s.isdigit():
                        mane_tx = m["RefSeq_nuc"]
                        if mane_tx.split(".")[0] == cm[1].split(".")[0]:
                            blist = blocks.get((mane_tx, chrom), [])
                            ex_num = stop_exon(blist, int(pos_s), int(cm[3]))
                            nmd_state = "nmd" if ex_num is not None else ("escape" if blist else "unknown")
                        else:
                            nmd_state = "unknown"
                    else:
                        nmd_state = "unknown"
                    # Exact FASTA stop-codon decoding for nonsense SNVs
                    if vclass == "nonsense" and vtype == "single nucleotide variant":
                        tm = HGVS_SNV_TER.fullmatch(name)
                        uinfo = utr5.get(g)
                        if tm and uinfo and uinfo[0] == tm[1].split(".")[0]:
                            seq = rna_seq.get(uinfo[0], "")
                            decoded_stop = decode_stop_codon(seq, uinfo[1], int(tm[3]), tm[4], tm[5])
                            if decoded_stop:
                                decoded_raa = tm[6]
                                global_ptc["codons"][decoded_stop] += 1
                                global_ptc["codon_genes"][decoded_stop].add(g)
                                global_ptc["pairs"][(decoded_raa, decoded_stop)] += 1
                                global_ptc["pair_genes"][(decoded_raa, decoded_stop)].add(g)
                                if nmd_state == "nmd":
                                    global_ptc["nmd_by_codon"][decoded_stop] += 1
                                elif nmd_state == "escape":
                                    global_ptc["esc_by_codon"][decoded_stop] += 1
                elif alt_aa in ("del", "dup", "ins"):
                    vclass = "inframe"
                elif alt_aa in AA and ref_aa in AA and alt_aa != ref_aa:
                    vclass = "missense"
                else:
                    continue

            if vtype == "single nucleotide variant":
                pair_nt = (f[i_ref], f[i_alt])
                is_abe = pair_nt in (("G", "A"), ("C", "T"))
                is_cbe = pair_nt in (("A", "G"), ("T", "C"))

            entities = set()
            for seg in f[i_phe].split("|"):
                ids = linked_ids(seg)
                for pref in ("OMIM:", "MONDO:", "ORPHA:"):
                    ks = [k for k in ids if k.startswith(pref)]
                    if len(ks) == 1:
                        entities.add(aliases.get(ks[0], ks[0]))
                        break

            targets = [by_gene[g]]
            if len(entities) == 1:
                targets.append(by_pair[(g, next(iter(entities)))])

            for b in targets:
                b["n_total"] += 1
                if is_abe:
                    b["n_abe"] += 1
                if is_cbe:
                    b["n_cbe"] += 1
                if vclass in ("nonsense", "frameshift", "splice"):
                    b["n_" + vclass] += 1
                    if nmd_state == "nmd":
                        b["n_plof_nmd"] += 1
                        if ex_num is not None:
                            b["nmd_exons"].add(ex_num)
                    elif nmd_state == "escape":
                        b["n_plof_escape"] += 1
                    else:
                        b["n_plof_unknown_nmd"] += 1
                    if aa_pos is not None:
                        b["trunc_pos"].append(aa_pos)
                    if decoded_stop:
                        b["ptc_codons"][decoded_stop] += 1
                        b["ptc_pairs"][f"{decoded_raa}->{decoded_stop}"] += 1
                elif vclass == "missense":
                    b["n_missense"] += 1
                    if aa_pos is not None:
                        b["mis_pos"].append(aa_pos)
                        b["mis_keys"][aa_pos] += 1
                elif vclass in ("inframe", "cnv_del", "cnv_dup", "repeat"):
                    b["n_" + vclass] += 1

    def summarize(b: dict, aa_len: int, n_exons: int) -> dict:
        n_plof = b["n_nonsense"] + b["n_frameshift"] + b["n_splice"]
        n_mis = b["n_missense"]
        n_cnv = b["n_cnv_del"] + b["n_cnv_dup"]
        denom = n_plof + n_mis
        mp = sorted(p / aa_len for p in b["mis_pos"] if 0 < p <= aa_len * 1.1)
        if len(mp) >= 2:
            mean_v = sum(mp) / len(mp)
            mis_std = math.sqrt(sum((x - mean_v) ** 2 for x in mp) / len(mp))
            q25 = mp[int(0.25 * (len(mp) - 1))]
            q75 = mp[int(0.75 * (len(mp) - 1))]
            mis_iqr = q75 - q25
            j, best_w = 0, 0
            for i in range(len(mp)):
                while mp[i] - mp[j] > 0.10:
                    j += 1
                best_w = max(best_w, i - j + 1)
            mis_win10 = best_w / len(mp)
            cs = sorted(b["mis_keys"].values(), reverse=True)
            mis_top1 = cs[0] / len(mp)
            mis_top3 = sum(cs[:3]) / len(mp)
            mis_uniq = len(cs) / len(mp)
        else:
            mis_std = mis_iqr = mis_win10 = mis_top1 = mis_top3 = mis_uniq = None

        tp = sorted(p / aa_len for p in b["trunc_pos"] if 0 < p <= aa_len * 1.1)
        trunc_med = tp[len(tp) // 2] if tp else None
        return dict(
            n_total=b["n_total"], n_plof=n_plof, n_plof_nmd=b["n_plof_nmd"],
            n_plof_escape=b["n_plof_escape"], n_nonsense=b["n_nonsense"],
            n_frameshift=b["n_frameshift"], n_splice=b["n_splice"],
            n_missense=n_mis, n_inframe=b["n_inframe"],
            n_cnv_del=b["n_cnv_del"], n_cnv_dup=b["n_cnv_dup"], n_repeat=b["n_repeat"],
            n_nmd_exons=len(b["nmd_exons"]), exon_count=n_exons,
            exon_ineligible_for_stop_series=(0 < n_exons <= 2),
            n_abe=b["n_abe"], n_cbe=b["n_cbe"],
            ptc_codons=dict(b["ptc_codons"]),
            ptc_top_pairs=dict(b["ptc_pairs"].most_common(5)),
            plof_frac=(n_plof / denom) if denom > 0 else None,
            missense_frac=(n_mis / denom) if denom > 0 else None,
            nmd_escape_ratio=(b["n_plof_escape"] / (b["n_plof_nmd"] + b["n_plof_escape"])) if (b["n_plof_nmd"] + b["n_plof_escape"]) > 0 else None,
            cnv_dup_ratio=(b["n_cnv_dup"] / n_cnv) if n_cnv > 0 else None,
            mis_std=mis_std, mis_iqr=mis_iqr, mis_win10=mis_win10,
            mis_top1=mis_top1, mis_top3=mis_top3, mis_uniq_ratio=mis_uniq,
            trunc_med_pos=trunc_med,
        )

    gene_sum = {g: summarize(b, gene_aa_len.get(g, 500), gene_exon_count.get(g, 0)) for g, b in by_gene.items()}
    pair_sum = {k: summarize(b, gene_aa_len.get(k[0], 500), gene_exon_count.get(k[0], 0)) for k, b in by_pair.items()}
    return gene_sum, pair_sum, gene_aa_len, global_ptc, clinvar_repeat_genes | CANONICAL_REPEAT_GENES
