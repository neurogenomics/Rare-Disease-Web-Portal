"""Versioned scope rules. No case labels or named genes determine the result."""
from dataclasses import asdict, dataclass
from collections import defaultdict

CLAIMS = ("mechanism", "direction_dosage", "stage_window", "exposure_delivery",
          "endpoint_measurability", "incremental_value")
LOSS = {"loss of function", "haploinsufficiency"}
TOXIC = {"gain of function", "dominant negative", "toxic gain of function", "toxic RNA", "dosage gain"}
DIRECTION = {"restore": LOSS, "lower": TOXIC, "repair": LOSS | TOXIC, "bypass": set()}
REJECT = {"refuted", "disputed", "Refuted Evidence", "Disputed Evidence", "No Known Disease Relationship"}


@dataclass(frozen=True)
class Route:
    action: str
    id: str
    platform: str
    direction: str
    requires: str
    test: str


def registry():
    routes = []

    def register(action, direction, rows):
        for name, platform, requires, test in rows:
            routes.append(Route(action, name, platform, direction, requires, test))

    register("increase_productive_rna", "restore", [
        ("unproductive-splicing", "aso-upregulation", "usefulRNA spliceBrake", "Measure diverted precursor and functional yield"),
        ("upstream-orf", "aso-upregulation", "usefulRNA uORF", "Confirm inhibitory translation in the expressed isoform"),
        ("utr-regulation", "aso-upregulation", "usefulRNA activeUTR", "Check active repression and alternative polyadenylation"),
        ("regulatory-rna", "aso-upregulation", "intactLocus regulator", "Measure cis regulation, specificity and upper dose tail")])
    register("stabilise_rna_or_translation", "restore", [
        ("stabilisation", "aso-upregulation", "usefulRNA", "Measure transcript half-life, activity and mutant co-amplification"),
        ("translation-enhancement", "aso-upregulation", "usefulRNA", "Measure functional protein, localisation and selectivity")])
    register("restore_locus_expression", "restore", [
        ("activation", "epigenetic-reactivation", "intactLocus", "Verify activation, neighbouring genes and dose tails"),
        ("unsilencing", "epigenetic-reactivation", "silentCopy", "Verify cell-specific imprinting or X inactivation"),
        ("paralog-splicing", "aso-splice-correction", "paralog", "Verify compensating product in the required cells")])
    register("repair_rna_processing_or_coding", "repair", [
        ("splice-correction", "aso-splice-correction", "mutantRNA spliceDefect", "Show productive isoform and function"),
        ("exon-skipping", "aso-exon-skipping", "mutantRNA dispensableExon", "Show in-frame product retains function"),
        ("transcript-editing", "rna-editing", "mutantRNA editableRNA", "Check edit products, bystanders and redosing"),
        ("trans-splicing", "rna-editing", "mutantRNA repairJunction", "Measure intended junction and full product")])
    register("rescue_premature_termination", "restore", [
        ("suppressor-trna", "stop-readthrough", "mutantRNA prematureStop", "Test amino acid identity and natural stops"),
        ("readthrough-drug", "stop-readthrough", "mutantRNA prematureStop", "Check residual transcript and readthrough activity")])
    register("reduce_harmful_rna", "lower", [
        ("rnase-h", "aso-knockdown", "harmfulRNA reserve", "Establish mutant reduction and healthy reserve"),
        ("sirna", "aso-knockdown", "harmfulRNA reserve", "Measure cytoplasmic engagement and healthy reserve"),
        ("mutant-selective", "allele-selective", "harmfulRNA discrimination", "Confirm allele discrimination and phasing"),
        ("repeat-rna", "allele-selective", "harmfulRNA repeat", "Separate toxic RNA, translated products and loss")])
    register("suppress_and_restore", "lower", [
        ("silence-replace", "aso-knockdown+aav-addition", "harmfulRNA coDelivery", "Check both components and harm from either alone")])
    register("supply_new_coding_capacity", "restore", [
        ("single-vector", "aav-addition", "cassette", "Check complete cassette, integrity and controlled expression"),
        ("split-vector", "dual-aav", "reconstitution", "Verify co-delivery and reconstituted product"),
        ("hsc-addition", "lentiviral-hsc", "engraftment", "Establish compartment access and engraftment"),
        ("mrna", "mrna-replacement", "functionalIsoform", "Verify translation, persistence and repeat access"),
        ("nonviral-addition", "nonviral-dna", "functionalIsoform", "Verify nuclear access, expression and persistence")])
    register("change_genomic_sequence", "repair", [
        ("base", "base-editing", "baseContext", "Assess full haplotype, unintended products and useful fraction"),
        ("prime", "prime-editing", "primeContext", "Assess intended repair and competing products"),
        ("genome-repair", "nuclease-editing", "repairContext", "Verify functional genomic rescue and structural safety")])
    register("change_genomic_sequence", "lower", [
        ("disruption", "nuclease-editing", "disruptableAllele reserve", "Establish permanent suppression safety")])
    register("change_protein_abundance_or_activity", "restore", [
        ("enzyme", "protein-replacement", "replaceableProtein uptake", "Demonstrate delivery, uptake and restored activity"),
        ("folding", "small-molecule", "residualProtein", "Distinguish trafficking, stability and function"),
        ("protein-stabiliser", "small-molecule", "residualProtein", "Verify useful stabilised protein and no toxic accumulation"),
        ("potentiator", "small-molecule", "residualProtein", "Demonstrate selective restoration of activity")])
    register("change_protein_abundance_or_activity", "lower", [
        ("proteasomal-degradation", "small-molecule", "toxicProtein", "Establish selective intracellular degradation"),
        ("lysosomal-routing", "antibody-biologic", "accessibleProtein", "Verify extracellular or membrane target removal"),
        ("antagonist", "small-molecule", "toxicProtein", "Measure inhibition and residual physiological function")])
    register("bypass_or_replace_cell_function", "bypass", [
        ("substrate-reduction", "substrate-reduction", "pathway", "Verify compensating flux and organ rescue"),
        ("metabolic", "hormone-metabolite", "pathway", "Verify tissue availability and metabolic compensation"),
        ("cell-therapy", "cell-replacement", "engraftment", "Verify durable cell function and tissue integration"),
        ("remote-depot", "lentiviral-hsc", "crossCorrection", "Verify secretion, transport, recipient uptake and activity"),
        ("pathway-antibody", "antibody-biologic", "pathway", "Demonstrate downstream functional rescue"),
        ("modifier-silencing", "aso-knockdown", "pathway", "Identify modifier, intervention site and benefit"),
        ("repurposing", "small-molecule", "pathway", "Compare against established treatment and off-target effects")])
    # Additional platforms are appended to preserve historical column identifiers.
    register("supply_new_coding_capacity", "restore", [
        ("retroviral-hsc", "retroviral-hsc", "engraftment retroviralSuitability", "Check haematopoietic correction and insertional risk"),
        ("local-viral", "local-non-aav", "localTissue viralSuitability", "Verify local access, persistence and repeat treatment"),
        ("corrected-tissue", "ex-vivo-tissue", "graftableTissue correctedCells", "Check graft survival, functional area and durability")])
    register("bypass_or_replace_cell_function", "bypass", [
        ("modifier-sirna", "sirna-modifier", "pathway accessibleModifier", "Confirm modifier knockdown and downstream benefit"),
        ("pathway-agonist", "agonist-biologic", "pathway responsiveReceptor", "Confirm receptor response and functional compensation")])
    if len(routes) != len({r.id for r in routes}):
        raise ValueError("Duplicate route")
    return tuple(routes)


ROUTES = registry()
ROUTE_MAP = {item.id: item for item in ROUTES}
STATES = {"?": "unknown", "v": "variant class lead", "-": "disputed or unsupported association", "!": "conflict", "x": "contradicted",
          "h": "direction hypothesis", "r": "reviewed prerequisites", "b": "bypass hypothesis"}


def classify(route, mechanism, facts, conflict=False):
    """Facts are scoped observations, never inferred from gene constraint, length or frequency."""
    if conflict:
        return "!"
    needed = route.requires.split()
    if any(facts.get(k) is False for k in needed):
        return "x"
    if route.direction == "bypass":
        return "b" if all(facts.get(k) is True for k in needed) else "?"
    if mechanism not in DIRECTION[route.direction]:
        return "?"
    if route.direction == "repair" and not any(facts.get(k) is True for k in needed):
        return "?"
    if mechanism == "toxic RNA" and route.id in {
            "antagonist", "proteasomal-degradation", "lysosomal-routing", "silence-replace"}:
        return "?"
    if mechanism == "dosage gain" and route.id in {"mutant-selective", "silence-replace"}:
        return "r" if all(facts.get(k) is True for k in needed) else "?"
    gated = ({"accessibleProtein", "toxicProtein"}
             if mechanism == "dosage gain" and route.id in {"rnase-h", "sirna"}
             else {"reserve", "accessibleProtein", "toxicProtein"})
    if route.direction == "lower" and any(facts.get(k) is not True for k in needed if k in gated):
        return "?"
    if "replaceableProtein" in needed and not facts.get("replaceableProtein"):
        return "?"
    return "r" if all(facts.get(k) is True for k in needed) else "h"


def data_strata(disease, gene, links):
    """Each independently asserted subset stays scoped. The unstratified record always abstains."""
    groups = defaultdict(list)
    for a in links:
        groups[a.get("inheritance") or "unspecified"].append(a)
    if not groups:
        groups["unspecified"] = []
    for inheritance, records in sorted(groups.items()):
        rejected = [r for r in records if r.get("confidence") in REJECT]
        ids = [r["id"] for r in records]
        conflict = bool(rejected) and any(
            r.get("confidence") in {"Strong", "Moderate", "Definitive", "Supportive", "strong", "definitive", "moderate"}
            for r in records)
        prefix = f"{disease}/{gene or '-'}/"
        base = dict(gene=gene, inheritance=inheritance, assertions=ids)
        yield dict(base, id=prefix + "context/" + inheritance, mechanism=None,
                   conflict=conflict, disputed=bool(rejected), support="unresolved", consequence=None)
        for r in records:
            if r in rejected:
                continue
            mechanism = None
            if r["source"] == "G2P" and r["confidence"] in ("definitive", "strong", "moderate"):
                mechanism = r["mechanism"]
            if r["source"] == "ORPHA" and r["role"].startswith("Disease-causing germline"):
                mechanism = next((m for m in LOSS | TOXIC if f"({m})" in r["role"]), None)
            if mechanism in LOSS | TOXIC:
                yield dict(base, id=prefix + r["source"] + "/" + r["id"],
                           mechanism=mechanism, conflict=bool(rejected), assertions=[r["id"]],
                           reviewConflicts=r.get("reviewConflicts", []), hgnc=r.get("hgnc"),
                           support=r.get("support", "disease association"), consequence=r.get("consequence"),
                           variantTypes=r.get("variantTypes", ""), modifier=r.get("modifier", ""))


def evaluate(s, route):
    if s["conflict"] or s.get("reviewConflicts"):
        return "!"
    if s.get("disputed"):
        return "-"
    facts = s.get("facts", {})
    state = classify(route, s["mechanism"], facts)
    if state in ("x", "r", "b"):
        return state
    # A loss annotation alone says nothing about the presence of a rescuable molecule.
    requirements = set(route.requires.split())
    types = s.get("variantTypes", "")
    if "prematureStop" in requirements:
        return "v" if state == "h" and "stop_gained" in types else "?"
    if "spliceDefect" in requirements and s["mechanism"] in DIRECTION[route.direction] and "splice" in types:
        return "v"
    if "residualProtein" in requirements and not facts.get("residualProtein"):
        return "v" if "missense_variant" in types and state == "h" else "?"
    if requirements & {"intactLocus", "usefulRNA"}:
        if (s["inheritance"] != "monoallelic_autosomal" or "mosaic" in s.get("modifier", "")
                or "imprinted" in s.get("modifier", "") or "restricted" in s.get("modifier", "")
                or s.get("consequence") not in {"absent gene product", "decreased gene product level"}):
            return "?"
    if requirements & {"retroviralSuitability", "localTissue", "graftableTissue"}:
        return "?"
    if requirements & {"repeat", "silentCopy", "paralog"}:
        return "?"
    return state


def matrix(stratum, routes=ROUTES):
    return "".join(evaluate(stratum, route) for route in routes)


def schema():
    return dict(routes=[asdict(r) for r in ROUTES], states=STATES, claims=CLAIMS)
