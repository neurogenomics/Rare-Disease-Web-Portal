#!/usr/bin/env python3
"""Unit and snapshot integration tests for scripts/build_discovery_index.py."""

import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_discovery_index as bdi  # noqa: E402


class TestBuildDiscoveryIndex(unittest.TestCase):
    def test_delta_encode_decode_roundtrip(self):
        values = [0, 3, 4, 15, 100, 5284]
        encoded = bdi.delta_encode(values)
        self.assertEqual(encoded, [0, 3, 1, 11, 85, 5184])
        self.assertEqual(bdi.delta_decode(encoded), values)
        self.assertEqual(bdi.delta_encode([]), [])
        self.assertEqual(bdi.delta_decode([]), [])

    def test_clinvar_classification_and_stars(self):
        self.assertEqual(bdi.classify_clinvar_significance("Pathogenic"), "pathogenic_or_likely_pathogenic")
        self.assertEqual(bdi.classify_clinvar_significance("Pathogenic/Likely pathogenic"), "pathogenic_or_likely_pathogenic")
        self.assertEqual(bdi.classify_clinvar_significance("Uncertain significance"), "vus")
        self.assertEqual(bdi.classify_clinvar_significance("Conflicting classifications of pathogenicity"), "conflicting")
        self.assertIsNone(bdi.classify_clinvar_significance("Benign"))
        self.assertIsNone(bdi.classify_clinvar_significance("Likely benign"))

        self.assertEqual(bdi.clinvar_review_stars("practice guideline"), 4)
        self.assertEqual(bdi.clinvar_review_stars("reviewed by expert panel"), 3)
        self.assertEqual(bdi.clinvar_review_stars("criteria provided, multiple submitters, no conflicts"), 2)
        self.assertEqual(bdi.clinvar_review_stars("criteria provided, single submitter"), 1)
        self.assertEqual(bdi.clinvar_review_stars("no assertion criteria provided"), 0)

    def test_clinvar_variant_class_rules(self):
        self.assertEqual(
            bdi.classify_clinvar_variant("single nucleotide variant", "NM_001.1(SCN1A):c.100C>T (p.Arg34Ter)", 100, 100),
            "plof",
        )
        self.assertEqual(
            bdi.classify_clinvar_variant("Deletion", "NM_001.1(SCN1A):c.100_101del (p.Arg34fs)", 100, 101),
            "plof",
        )
        self.assertEqual(
            bdi.classify_clinvar_variant("single nucleotide variant", "NM_001.1(SCN1A):c.200+1G>A", 200, 200),
            "splice",
        )
        self.assertEqual(
            bdi.classify_clinvar_variant("single nucleotide variant", "NM_001.1(MYH7):c.1207C>T (p.Arg403Trp)", 300, 300),
            "missense",
        )
        self.assertEqual(
            bdi.classify_clinvar_variant("Deletion", "NM_001.1(CFTR):c.1521_1523del (p.Phe508del)", 400, 402),
            "inframe",
        )
        self.assertEqual(
            bdi.classify_clinvar_variant("copy number loss", "GRCh38/hg38 2q24.3(chr2:165900000-166100000)x1", 165900000, 166100000),
            "structural_cnv",
        )
        self.assertEqual(
            bdi.classify_clinvar_variant("Deletion", "NM_001.1(DMD):c.100_300del", 100, 300),
            "structural_cnv",
        )
        self.assertEqual(
            bdi.classify_clinvar_variant("single nucleotide variant", "NM_001.1(ABC):c.99C>T (p.Gly33=)", 99, 99),
            "other",
        )

    def test_mane_cds_excludes_stop_and_avoids_patch_double_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            summary = tdir / "MANE.GRCh38.v1.5.summary.txt.gz"
            gff = tdir / "MANE.GRCh38.v1.5.refseq_genomic.gff.gz"
            with gzip.open(summary, "wt", encoding="utf-8") as f:
                f.write("#NCBI_GeneID\tEnsembl_Gene\tHGNC_ID\tsymbol\tname\tRefSeq_nuc\tRefSeq_prot\tEnsembl_nuc\tEnsembl_prot\tMANE_status\tGRCh38_chr\tchr_start\tchr_end\tchr_strand\n")
                f.write("GeneID:1\tENSG1\tHGNC:1\tGENEA\tGene A\tNM_000001.1\tNP_000001.1\tENST000001.1\tENSP000001.1\tMANE Select\tchr1\t1\t1000\t+\n")
                f.write("GeneID:2\tENSG2\tHGNC:2\tGENEB\tGene B\tNM_000002.1\tNP_000002.1\tENST000002.1\tENSP000002.1\tMANE Plus Clinical\tchr1\t1\t1000\t+\n")
            with gzip.open(gff, "wt", encoding="utf-8") as f:
                # Primary placement: 300 + 603 = 903 bp (minus 3 bp stop = 900 bp)
                f.write("chr1\tBestRefSeq\tmRNA\t1\t1000\t.\t+\t.\tID=rna-NM_000001.1;Name=NM_000001.1\n")
                f.write("chr1\tBestRefSeq\tCDS\t101\t400\t.\t+\t0\tID=cds-1;Parent=rna-NM_000001.1\n")
                f.write("chr1\tBestRefSeq\tCDS\t501\t1103\t.\t+\t0\tID=cds-1;Parent=rna-NM_000001.1\n")
                # Fix patch duplicate placement for same RefSeq accession must NOT be double counted
                f.write("chr1_fix\tBestRefSeq\tmRNA\t1\t1000\t.\t+\t.\tID=rna-NM_000001.1-2;Name=NM_000001.1\n")
                f.write("chr1_fix\tBestRefSeq\tCDS\t101\t400\t.\t+\t0\tID=cds-2;Parent=rna-NM_000001.1-2\n")

            cds, xcheck = bdi.parse_mane_cds(
                summary,
                gff,
                panel_variant_index={"GENEA": {"reference": {"canonicalTranscript": {"codingBasesExcludingStop": 900, "id": "ENST000001"}}}},
            )
            self.assertEqual(cds["GENEA"]["cdsBp"], 900)
            self.assertNotIn("GENEB", cds)
            self.assertEqual(xcheck["exactMatches"], 1)
            self.assertEqual(xcheck["mismatches"], [])

    def test_clinvar_germline_aggregation_stamps_scope_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            clinvar = Path(tmp) / "variant_summary.txt.gz"
            header = "\t".join([
                "#AlleleID", "Type", "Name", "GeneID", "GeneSymbol", "HGNC_ID",
                "ClinicalSignificance", "ClinSigSimple", "LastEvaluated", "RS# (dbSNP)",
                "nsv/esv (dbVar)", "RCVaccession", "PhenotypeIDS", "PhenotypeList",
                "Origin", "OriginSimple", "Assembly", "ChromosomeAccession", "Chromosome",
                "Start", "Stop", "ReferenceAllele", "AlternateAllele", "Cytogenetic",
                "ReviewStatus", "NumberSubmitters", "Guidelines", "TestedInGTR", "OtherIDs",
                "SubmitterCategories", "VariationID", "PositionVCF", "ReferenceAlleleVCF",
                "AlternateAlleleVCF", "SomaticClinicalImpact", "SomaticClinicalImpactLastEvaluated",
                "ReviewStatusClinicalImpact", "Oncogenicity", "OncogenicityLastEvaluated",
                "ReviewStatusOncogenicity", "SCVsForAggregateGermlineClassification",
                "SCVsForAggregateSomaticClinicalImpact", "SCVsForAggregateOncogenicityClassification",
            ])
            def row(sym, vid, asm, origin, sig, rev, vtype, name, scv="SCV1"):
                cols = ["-"] * 43
                cols[1] = vtype
                cols[2] = name
                cols[4] = sym
                cols[6] = sig
                cols[15] = origin
                cols[16] = asm
                cols[19] = "100"
                cols[20] = "100"
                cols[24] = rev
                cols[30] = vid
                cols[40] = scv
                return "\t".join(cols)

            with gzip.open(clinvar, "wt", encoding="utf-8") as f:
                f.write(header + "\n")
                # Valid GRCh38 germline 2-star pLoF
                f.write(row("SCN1A", "10", "GRCh38", "germline", "Pathogenic", "criteria provided, multiple submitters, no conflicts", "single nucleotide variant", "NM_001.1(SCN1A):c.10C>T (p.Gln4Ter)") + "\n")
                # Duplicate VariationID should be ignored
                f.write(row("SCN1A", "10", "GRCh38", "germline", "Pathogenic", "criteria provided, multiple submitters, no conflicts", "single nucleotide variant", "NM_001.1(SCN1A):c.10C>T (p.Gln4Ter)") + "\n")
                # GRCh37 should be excluded
                f.write(row("SCN1A", "11", "GRCh37", "germline", "Pathogenic", "reviewed by expert panel", "single nucleotide variant", "NM_001.1(SCN1A):c.20C>T (p.Gln7Ter)") + "\n")
                # Somatic-only should be excluded
                f.write(row("SCN1A", "12", "GRCh38", "somatic", "Pathogenic", "criteria provided, single submitter", "single nucleotide variant", "NM_001.1(SCN1A):c.30C>T (p.Gln10Ter)") + "\n")
                # VUS missense
                f.write(row("SCN1A", "13", "GRCh38", "germline", "Uncertain significance", "criteria provided, single submitter", "single nucleotide variant", "NM_001.1(SCN1A):c.40G>A (p.Arg14His)") + "\n")

            agg, stats = bdi.parse_clinvar_summary(clinvar, {"SCN1A"})
            self.assertEqual(stats["matchedGermlineVariants"], 2)
            rec = agg["SCN1A"]
            self.assertEqual(rec["scope"], "gene_scoped_clinvar_not_phenotype_assigned")
            self.assertEqual(rec["plp"]["t"], 1)
            self.assertEqual(rec["plp"]["s2"], 1)
            self.assertEqual(rec["plp"]["c"][bdi.VARIANT_CLASS_IDX["plof"]], 1)
            self.assertEqual(rec["vus"]["t"], 1)
            self.assertEqual(rec["ids"], ["10"])

    def test_atlas_expression_cdf_and_zero_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            atlas_path = Path(tmp) / "celltype_gene_DescartesHuman.json"
            rows = [
                {"gene": "G0", "celltype": "CellA", "expression_specificity": 0.0},
                {"gene": "G1", "celltype": "CellA", "expression_specificity": 0.25},
                {"gene": "G2", "celltype": "CellA", "expression_specificity": 0.75},
                {"gene": "BG", "celltype": "CellA", "expression_specificity": 0.50},
            ]
            atlas_path.write_text(json.dumps(rows), encoding="utf-8")
            out = bdi.parse_atlas_expression(atlas_path, "DescartesHuman", ["G0", "G1", "G2", "MISSING"], {"G0": 0, "G1": 1, "G2": 2, "MISSING": 3})
            self.assertEqual(out["cells"], ["CellA"])
            self.assertEqual(out["s"][0], [0])
            self.assertEqual(out["s"][1], [2500])
            self.assertEqual(out["s"][2], [7500])
            self.assertIsNone(out["s"][3])
            self.assertEqual(out["metadata"]["totalAtlasGenes"], 4)
            self.assertEqual(out["metadata"]["matchedDiscoveryGenes"], 3)
            self.assertEqual(len(out["cdf"][0]), bdi.CDF_STEPS + 1)
            self.assertEqual(out["cdf"][0][0], 0.0)
            self.assertEqual(out["cdf"][0][-1], 7500.0)

    def test_published_discovery_snapshots_meet_invariants_and_size_budget(self):
        disc_dir = ROOT / "frontend/public/data/evidence/discovery"
        genes_path = disc_dir / "genes.json"
        hpo_path = disc_dir / "hpoGenes.json"
        dh_path = disc_dir / "expression_DescartesHuman.json"
        hcl_path = disc_dir / "expression_HumanCellLandscape.json"
        for path in (genes_path, hpo_path, dh_path, hcl_path):
            self.assertTrue(path.exists(), f"Missing built discovery snapshot: {path}")

        total_uncompressed = sum(p.stat().st_size for p in (genes_path, hpo_path, dh_path, hcl_path))
        total_gzipped = sum(len(gzip.compress(p.read_bytes(), compresslevel=9, mtime=0)) for p in (genes_path, hpo_path, dh_path, hcl_path))
        self.assertLess(total_uncompressed, 12_000_000, f"Uncompressed {total_uncompressed} >= 12 MB")
        self.assertLess(total_gzipped, 3_000_000, f"Gzipped {total_gzipped} >= 3 MB")

        genes_data = json.loads(genes_path.read_text(encoding="utf-8"))
        self.assertGreater(len(genes_data["genes"]), 5000)
        self.assertEqual(genes_data["metadata"]["clinvarScope"], "gene_scoped_clinvar_not_phenotype_assigned")
        by_sym = {item["g"]: item for item in genes_data["genes"]}
        self.assertEqual(by_sym["SCN1A"]["cds"], 6027)
        self.assertTrue(by_sym["SCN1A"]["p"])
        self.assertEqual(by_sym["SCN1A"]["cv"]["scope"], "gene_scoped_clinvar_not_phenotype_assigned")
        # At least some genes legitimately lack MANE CDS and must remain null
        self.assertTrue(any(item["cds"] is None for item in genes_data["genes"]))

        scbc_path = disc_dir / "expression_CellWeaver_scBaseCount.json"
        self.assertTrue(scbc_path.exists(), f"Missing CellWeaver_scBaseCount discovery snapshot: {scbc_path}")
        scbc_gz = len(gzip.compress(scbc_path.read_bytes(), compresslevel=9, mtime=0))
        self.assertLess(scbc_gz, 5_000_000, f"CellWeaver_scBaseCount expression gzipped {scbc_gz} >= 5 MB")
        scbc_data = json.loads(scbc_path.read_text(encoding="utf-8"))
        self.assertEqual(scbc_data["metadata"]["atlas"], "CellWeaver_scBaseCount")
        self.assertEqual(scbc_data["metadata"]["cellCount"], 1226)
        self.assertEqual(len(scbc_data["cells"]), 1226)
        self.assertEqual(len(scbc_data["cdf"]), 1226)
        self.assertGreater(scbc_data["metadata"]["matchedDiscoveryGenes"], 5000)


if __name__ == "__main__":
    unittest.main()
