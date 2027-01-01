"""Extract allele observations. No patient, therapeutic or assay labels are loaded."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re

from scripts.priority.sources import ROOT, CACHE, digest, verify
from scripts.priority.variants import POSITIVE, SOURCE, linked_ids

RAW = CACHE.parent
STORE = CACHE / "mechanisms"
MANE = RAW / "MANE.GRCh38.v1.5.summary.txt.gz"
GFF = RAW / "MANE.GRCh38.v1.5.refseq_genomic.gff.gz"
DOSAGE = RAW / "clingen-dosage-GRCh38.tsv"
SCV = STORE / "scv.gz"
GLOF = STORE / "glof.parquet"
LOCK = Path(__file__).with_name("mechanism-inputs.json")
AA = dict(zip("Ala Arg Asn Asp Cys Gln Glu Gly His Ile Leu Lys Met Phe Pro Ser Thr Trp Tyr Val".split(),
              "ARNDCQEGHILKMFPSTWYV"))
HGVS = re.compile(r"(NM_\d+\.\d+)\(([^)]+)\):c\.(\d+)[ACGT]>[ACGT] \(p\.([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2})\)")
REVIEW = {"reviewed by expert panel","practice guideline",
          "criteria provided, multiple submitters, no conflicts","criteria provided, single submitter"}


def checked():
    base = verify()
    extra = json.loads(LOCK.read_text())
    for p in (GFF, DOSAGE, SCV, GLOF):
        if digest(p) != extra[p.name]["sha256"]:
            raise ValueError("Unverified input: "+p.name)
    return dict(sources=extra, baseline=base["inputs"][str(SOURCE.relative_to(ROOT))]["sha256"],
                code=digest(Path(__file__)))


def genes():
    with gzip.open(MANE,"rt") as f:
        return {r["symbol"]:r for r in csv.DictReader(f,delimiter="\t") if r["MANE_status"]=="MANE Select"}


def read_glof(path):
    import duckdb
    sql = "SELECT VARIANTKEY,LABEL,ENSG,GENE_SYMBOL,AA_POSITION,PROTEIN_REF,PROTEIN_ALT FROM read_parquet(?)"
    return duckdb.execute(sql,[str(path)]).fetchall()


def annotations(mane):
    labels = defaultdict(set)
    for key,label,ens,gene,pos,ref,alt in read_glof(GLOF):
        if mane.get(gene,{}).get("Ensembl_Gene","").split(".")[0] == ens:
            labels[key,gene,f"{ref}{pos}{alt}"].add(label)
    return {key:next(iter(v)) for key,v in labels.items() if len(v)==1}


def exons():
    table = defaultdict(list)
    with gzip.open(GFF,"rt") as f:
        for line in f:
            if "\texon\t" not in line:
                continue
            chrom,_,_,a,b,_,strand,_,attrs = line.split("\t")
            match = re.search(r"Parent=rna-(NM_\d+\.\d+);",attrs)
            if match:
                table[match[1],chrom.removeprefix("chr")].append((int(a),int(b),strand))
    return table


def stop_exon(blocks, pos, cdna):
    """Return exon number only for an internal stop well before the final junction."""
    if len(blocks)<2 or cdna <= 150 or len({b[2] for b in blocks}) != 1:
        return None
    neg = blocks[0][2]=="-"
    ordered = sorted(set(blocks), reverse=neg)
    for i,(a,b,_) in enumerate(ordered[:-1]):
        if a <= pos <= b:
            remaining = (pos-a if neg else b-pos)+sum(y-x+1 for x,y,_ in ordered[i+1:-1])
            # Conservatively allow for the two other bases of the stop codon.
            return i+1 if remaining-2>55 and b-a+1<=407 else None
    return None


def classify_truncating_nmd_context(blocks, pos, cdna, kind="prematureStop"):
    """Classify NMD vs persistent truncation context for premature stops and frameshifts."""
    if kind not in ("prematureStop", "frameshift"):
        return {"status": "unknown", "exon": None, "reason": "unsupported_variant_kind"}
    if not blocks or pos is None or len({b[2] for b in blocks}) != 1:
        return {"status": "unknown", "exon": None, "reason": "missing_or_inconsistent_exon_blocks"}
    neg = blocks[0][2] == "-"
    ordered = sorted(set(blocks), reverse=neg)
    hit = next(((i, a, b) for i, (a, b, _) in enumerate(ordered) if a <= pos <= b), None)
    if hit is None:
        return {"status": "unknown", "exon": None, "reason": "position_outside_exons"}
    i, a, b = hit
    exon_num = i + 1
    exon_len = b - a + 1
    if len(ordered) == 1:
        return {"status": "nmd_escape_persistent_truncation", "exon": 1, "reason": "single_exon_gene"}
    if i == len(ordered) - 1:
        return {"status": "nmd_escape_persistent_truncation", "exon": exon_num, "reason": "last_exon"}
    if cdna is not None and cdna <= 150:
        return {"status": "nmd_escape_persistent_truncation", "exon": exon_num, "reason": "start_proximal_cdna_le_150"}
    remaining = (pos - a if neg else b - pos) + sum(y - x + 1 for x, y, _ in ordered[i + 1:-1])
    margin = 2 if kind == "prematureStop" else 0
    if remaining - margin <= 55:
        return {"status": "nmd_escape_persistent_truncation", "exon": exon_num, "reason": "within_55nt_of_final_junction"}
    if exon_len > 407:
        return {"status": "nmd_escape_persistent_truncation", "exon": exon_num, "reason": "long_exon_gt_407bp"}
    if cdna is None:
        return {"status": "unknown", "exon": exon_num, "reason": "missing_cdna_position"}
    reason = "internal_stop_nmd_eligible" if kind == "prematureStop" else "internal_frameshift_nmd_eligible"
    return {"status": "nmd_predicted", "exon": exon_num, "reason": reason}


def slots(raw):
    result = {}
    for segment in raw.split("|"):
        ids = linked_ids(segment)
        cuis = re.findall(r"(?:^|,)\s*MedGen:(C\d+)(?=,|$)",segment)
        if ids and len(cuis)==1:
            c = cuis[0]
            result[c] = ids if c not in result else []
    return {k:v for k,v in result.items() if v}


def candidates(mane, labels, blocks, counts):
    variants = {}
    with gzip.open(SOURCE,"rt") as stream:
        index = {k:i for i,k in enumerate(next(stream).rstrip().split("\t"))}
        for line in stream:
            counts["variantRows"] += 1
            if "\tGRCh38\t" not in line:
                continue
            fields = line.rstrip("\n").split("\t")
            def get(name):
                return fields[index[name]]
            if get("OriginSimple")!="germline" or get("ClinicalSignificance") not in POSITIVE:
                continue
            if get("ReviewStatus") not in REVIEW or get("Type") != "single nucleotide variant":
                continue
            counts["reviewedPathogenicSNVs"] += 1
            gene = get("GeneSymbol")
            m = mane.get(gene)
            match = HGVS.fullmatch(get("Name"))
            if not m or not match or match[2]!=gene or m["HGNC_ID"]!=get("HGNC_ID") or m["RefSeq_nuc"]!=match[1]:
                continue
            tx,_,c,ref,n,alt = match.groups()
            if ref not in AA or (int(c)-1)//3+1!=int(n):
                continue
            chrom = get("Chromosome")
            if get("ChromosomeAccession") != m["GRCh38_chr"]:
                continue
            pos = get("PositionVCF")
            key = "-".join([chrom,pos,get("ReferenceAlleleVCF"),get("AlternateAlleleVCF")])
            if not pos.isdigit() or not re.fullmatch(r"[\dXY]+-\d+-[ACGT]-[ACGT]",key):
                continue
            exon = None
            if alt == "Ter":
                exon = stop_exon(blocks.get((tx,chrom),[]),int(pos),int(c))
                if exon is None:
                    counts["stopNotEligible"] += 1
                    continue
                label,protein = "stop_candidate",AA[ref]+n+"*"
            elif alt in AA and alt!=ref:
                protein = AA[ref]+n+AA[alt]
                label = labels.get((key,gene,protein))
                if label not in ("LOF","GOF"):
                    counts["noDirectionalLabel"] += 1
                    continue
            else:
                continue
            counts["identity."+label] += 1
            vid = get("VariationID")
            if vid in variants:
                raise ValueError("Duplicate GRCh38 VariationID "+vid)
            variants[vid] = dict(variation=vid,allele=get("#AlleleID"),key=key,gene=gene,hgnc=m["HGNC_ID"],
                                 transcript=tx,protein=protein,label=label,exon=exon,
                                 slots=slots(get("PhenotypeIDS")),multi="|" in get("PhenotypeIDS"),
                                 submissions=set(get("SCVsForAggregateGermlineClassification").split("|")))
    return variants


def consider(v, fields):
    """Only a contributing, reviewed submission for this variant and one matching MedGen concept."""
    vid,sig,_,_,_,reported,review,_,origin,_,accession,gene,_,_,_,contributes = fields
    cui = reported.partition(":")[0]
    if not (vid==v["variation"] and cui in v["slots"] and "|" not in reported and ";" not in reported
            and gene in ("-",v["gene"]) and contributes=="yes"
            and accession.split(".")[0] in v["submissions"] and "somatic" not in origin.lower()):
        return None
    if sig in POSITIVE and review in REVIEW:
        return cui,accession,True
    if sig not in POSITIVE and sig not in ("-","not provided"):
        return cui,accession,False
    return None


def extract(inputs):
    counts = Counter()
    mane = genes()
    variants = candidates(mane,annotations(mane),exons(),counts)
    assertions = defaultdict(list)
    with gzip.open(SCV,"rt") as f:
        for line in f:
            if line.startswith("#VariationID\t"):
                header = line.strip().split("\t")
                if len(header)!=16 or header[5]!="ReportedPhenotypeInfo" or header[10]!="SCV":
                    raise ValueError("Changed submission schema")
                break
        else:
            raise ValueError("Missing submission schema")
        for line in f:
            counts["submissionRows"] += 1
            vid = line.split("\t",1)[0]
            if vid in variants:
                hit = consider(variants[vid],line.rstrip("\n").split("\t"))
                if hit:
                    cui,accession,good = hit
                    assertions[vid,cui].append((accession,good))
    out = []
    for (vid,cui),hits in sorted(assertions.items()):
        if not all(good for _,good in hits):
            counts["withheldSubmissionSets"] += 1
            continue
        v = variants[vid]
        row = {k:x for k,x in v.items() if k not in ("slots","submissions")}
        out.append(dict(row,cui=cui,diseases=v["slots"][cui],sources=sorted({a for a,_ in hits})))
        counts["scoped."+v["label"]] += 1
        counts["scopedMulti"] += int(v["multi"])
    if not out:
        raise ValueError("No scoped allele evidence")
    return dict(inputs=inputs,counts=counts,records=out)


def load():
    key = checked()
    cache = STORE/"observations.json"
    if cache.exists():
        data = json.loads(cache.read_text())
        if data["inputs"]==key:
            return data
    result = extract(key)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,sort_keys=True,separators=(",",":")))
    tmp.replace(cache)
    return result


if __name__=="__main__":
    print(load()["counts"])
