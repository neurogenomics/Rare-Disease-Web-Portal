/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Layout } from 'antd';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import { downloadData } from '../lib/evidenceModel';
import { readRelease } from '../lib/priorityCensus';
import {
    COMMERCIAL_ARCHETYPE_LABELS,
    COMMERCIAL_SCALE_LABELS,
    COMPETITION_TIER_LABELS,
    DELIVERY_LABELS,
    GATE_LABELS,
    ONSET_WINDOW_LABELS,
    PAYER_TI_LABELS,
    PILOT_ARCHITECTURE_LABELS,
    PK_ARCHETYPE_LABELS,
    PK_COMPETITION_LABELS,
    PK_MODALITY_LABELS,
    PK_SAFETY_LABELS,
    SAFETY_MIRROR_LABELS,
    filterBiologicsRows,
    filterProtectiveKoRows,
    parseIndexRows,
    summarizeByModality,
    toBiologicsCsv,
    toProtectiveKoCsv,
} from '../lib/biologicsPrioritisation';
import '../styles/priorityCensus.css';

const ROOT = import.meta.env.BASE_URL + 'data/biologics/';
const PAGE_SIZE = 25;
const num = (n) => (typeof n === 'number' ? n.toLocaleString('en-GB') : '—');
const pct = (v) => (typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : '—');

function downloadCsv(filename, text) {
    const blob = new Blob([text], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
}

function StratumDetail({ detail, classMap }) {
    return (
        <div>
            <h2>{detail.gene} · {detail.disease}</h2>
            <p>{detail.entity} · Families: {detail.families.join(', ') || 'Unresolved'} · Modes: {detail.modes.join(', ')}</p>
            <p>
                <strong>Zero-leakage M2 posteriors ({detail.probSource}):</strong>{' '}
                P(LoF)={pct(detail.posteriors.lof)} · P(GoF)={pct(detail.posteriors.gof)} · P(DN)={pct(detail.posteriors.dn)}
                {' · '}Route: <strong>{detail.safetyRoute.label}</strong>
            </p>
            <p>
                <strong>Delivery &amp; Topology:</strong> {DELIVERY_LABELS[detail.deliveryTier] || detail.deliveryTier}
                {' · '}CDS {num(detail.allelic.cdsBp)} bp ({detail.allelic.exonCount} exons
                {detail.allelic.exonIneligibleForStopSeries ? ', ≤2-exon stop-series ineligible' : ''})
                {' · '}ClinVar P/LP: {num(detail.allelic.nTotal)} (NMD {num(detail.allelic.nNmd)}, escape {num(detail.allelic.nNmdEscape)}, splice {num(detail.allelic.nSplice)}, missense {num(detail.allelic.nMissense)})
            </p>
            {!!Object.entries(detail.gates).filter(([, v]) => v).length && (
                <section>
                    <h3>Active Biophysical Safety Gates</h3>
                    <ul>
                        {Object.entries(detail.gates).filter(([, v]) => v).map(([k]) => (
                            <li key={k}>{GATE_LABELS[k] || k}</li>
                        ))}
                    </ul>
                </section>
            )}
            <section>
                <h3>Eligible Biologic Classes ({detail.eligibleModalities.length})</h3>
                <p>{detail.eligibleModalities.length
                    ? detail.eligibleModalities.map((id) => classMap.get(id)?.label || id).join(' · ')
                    : 'No direct biologic class cleared all safety gates — review guarded notes and pathway bypass.'}</p>
                {!!detail.guardedNotes.length && (
                    <ul>
                        {detail.guardedNotes.map((note, idx) => <li key={idx}><strong>Guarded:</strong> {note}</li>)}
                    </ul>
                )}
            </section>
            {detail.competition && (
                <section>
                    <h3>Multi-Registry Competitive Landscape</h3>
                    <p>
                        <strong>Status:</strong> {COMPETITION_TIER_LABELS[detail.competition.tier] || detail.competition.tier}
                        {detail.competition.activeBiologicModalities?.length
                            ? ` · Active biologic classes: ${detail.competition.activeBiologicModalities.join(', ')}`
                            : ''}
                    </p>
                    {!!detail.competition.otExactApproved?.length && (
                        <p><strong>Approved (OT 26.12):</strong> {detail.competition.otExactApproved.map((d) => `${d.name} (${d.type})`).join(', ')}</p>
                    )}
                    {!!detail.competition.otExactBiologicActive?.length && (
                        <p><strong>Clinical Biologics (OT 26.12):</strong> {detail.competition.otExactBiologicActive.map((d) => `${d.name} [${d.type}, ${d.stage}]`).join(', ')}</p>
                    )}
                    {!!detail.competition.ctgovActiveBiologic?.length && (
                        <ul>
                            {detail.competition.ctgovActiveBiologic.slice(0, 5).map((t) => (
                                <li key={t.nctId}>
                                    <strong>{t.nctId}</strong> ({t.modality}, {(t.phases || []).join('/') || 'NA'}, {t.status}) — {t.title} [{t.sponsor}]
                                </li>
                            ))}
                        </ul>
                    )}
                    {!!detail.competition.otAdjacentTargetActive?.length && (
                        <p><strong>Adjacent-indication drugs on same target:</strong> {detail.competition.otAdjacentTargetActive.map((d) => `${d.name} (${d.type}, ${d.stage})`).join(', ')}</p>
                    )}
                    {!!detail.competition.otDiseasePathwayActive?.length && (
                        <p><strong>Same-disease pathway competitors:</strong> {detail.competition.otDiseasePathwayActive.map((d) => `${d.name} (${d.type}, ${d.stage})`).join(', ')}</p>
                    )}
                    {detail.competition.epmcPreclinical && (
                        <p><strong>Europe PMC preclinical biologic sweep:</strong> {num(detail.competition.epmcPreclinical.preclinicalHits)} hits</p>
                    )}
                    {detail.competition.nihReporterPreclinical && (
                        <p>
                            <strong>NIH RePORTER preclinical grants (FY2021–2026):</strong>{' '}
                            {num(detail.competition.nihReporterPreclinical.activeGrants)} active / {num(detail.competition.nihReporterPreclinical.totalGrants)} total
                            {detail.competition.nihReporterPreclinical.topGrants?.[0]?.title
                                ? ` · ${detail.competition.nihReporterPreclinical.topGrants[0].title}`
                                : ''}
                        </p>
                    )}
                    {detail.competition.fdaOrphanDesignations && (
                        <p>
                            <strong>FDA Orphan Drug Designations (1983–2026):</strong>{' '}
                            {num(detail.competition.fdaOrphanDesignations.activeExactCount)} active exact ({num(detail.competition.fdaOrphanDesignations.exactCount)} total exact, {num(detail.competition.fdaOrphanDesignations.adjacentCount)} adjacent)
                            {detail.competition.fdaOrphanDesignations.topExact?.[0]
                                ? ` · ${detail.competition.fdaOrphanDesignations.topExact[0].product} [${detail.competition.fdaOrphanDesignations.topExact[0].date}, ${detail.competition.fdaOrphanDesignations.topExact[0].status}]`
                                : ''}
                        </p>
                    )}
                    {detail.competition.epmcPatents && (
                        <p>
                            <strong>Europe PMC SRC:PAT patents (EPO/WIPO/USPTO):</strong>{' '}
                            {num(detail.competition.epmcPatents.patentHits)} hits
                        </p>
                    )}
                </section>
            )}
            {detail.translationalReadiness && (
                <section>
                    <h3>Go-to-GMP Translational Readiness Audit (6 Independent Gates)</h3>
                    <ul>
                        <li><strong>Cell-type &amp; vector match:</strong> {detail.translationalReadiness.cellTypeVectorNote}</li>
                        <li><strong>CRIM / ADA immunogenicity:</strong> {detail.translationalReadiness.crimNote}</li>
                        <li><strong>Isoform / splicing risk:</strong> {detail.translationalReadiness.isoformNote}</li>
                        <li><strong>Target-engagement biomarker:</strong> {detail.translationalReadiness.biomarkerNote}</li>
                        <li><strong>Preclinical model &amp; conservation:</strong> {detail.translationalReadiness.preclinicalModelNote}</li>
                        <li><strong>5-registry stealth &amp; IP check:</strong> {detail.translationalReadiness.stealthCompetitionNote}</li>
                    </ul>
                </section>
            )}
            {detail.commercialPotential && (
                <section>
                    <h3>Commercial Potential, Health-System Burden &amp; Rare-to-Common Pilot Audit</h3>
                    <p>
                        <strong>Strategic Archetype:</strong>{' '}
                        {COMMERCIAL_ARCHETYPE_LABELS[detail.commercialPotential.commercialArchetype] || detail.commercialPotential.commercialArchetype}
                        {' — '}{detail.commercialPotential.commercialRationale}
                    </p>
                    <ul>
                        <li>
                            <strong>Pillar 1 · Addressable Developed-Market Cohort (900M):</strong>{' '}
                            {COMMERCIAL_SCALE_LABELS[detail.commercialPotential.patientPopulation?.commercialScaleTier] || detail.commercialPotential.patientPopulation?.commercialScaleTier}
                            {' · '}Addressable range: {num(detail.commercialPotential.patientPopulation?.addressableDevMktRange?.[0])}–{num(detail.commercialPotential.patientPopulation?.addressableDevMktRange?.[2])} (mid {num(detail.commercialPotential.patientPopulation?.addressableDevMktMid)})
                            {' · '}Diagnosed source: {detail.commercialPotential.patientPopulation?.diagnosedSource}
                            {detail.commercialPotential.patientPopulation?.geneticSymptomaticDevMktMid != null
                                ? ` · Genetic equilibrium mid: ${num(detail.commercialPotential.patientPopulation.geneticSymptomaticDevMktMid)} (${detail.commercialPotential.patientPopulation.underdiagnosisStatus})`
                                : ''}
                        </li>
                        <li>
                            <strong>Pillar 2 · Health-System Economic Burden:</strong>{' '}
                            {detail.commercialPotential.healthSystemBurden?.burdenArchetypeLabel}
                            {' · '}Per-patient benchmark: ${num(detail.commercialPotential.healthSystemBurden?.perPatientAnnualUsdRange?.[0])}–${num(detail.commercialPotential.healthSystemBurden?.perPatientAnnualUsdRange?.[2])}/yr
                            {' · '}QALY horizon: {detail.commercialPotential.healthSystemBurden?.qalyHorizonTier}
                            {' · '}Aggregate dev-mkt burden: ${detail.commercialPotential.healthSystemBurden?.aggregateAnnualBurdenMidUsdM}M/yr (SoC unmet-adjusted: ${detail.commercialPotential.healthSystemBurden?.unmetAdjustedBurdenMidUsdM}M/yr; {detail.commercialPotential.healthSystemBurden?.socUnmetNeedStatus})
                            {' · '}HPO severity: {num(detail.commercialPotential.healthSystemBurden?.hpoProfoundCount)} profound / {num(detail.commercialPotential.healthSystemBurden?.hpoSevereCount)} severe (top-5 mean {detail.commercialPotential.healthSystemBurden?.hpoTop5MeanSeverity ?? '—'})
                        </li>
                        <li>
                            <strong>Pillar 3 · Rare-to-Common Secondary Pilot ({detail.commercialPotential.commonDiseasePilot?.geneticBridgeTier}):</strong>{' '}
                            {PILOT_ARCHITECTURE_LABELS[detail.commercialPotential.commonDiseasePilot?.pilotArchitecture] || detail.commercialPotential.commonDiseasePilot?.pilotArchitecture}
                            {detail.commercialPotential.commonDiseasePilot?.leadCommonDisease
                                ? ` · Lead same-organ common disease: ${detail.commercialPotential.commonDiseasePilot.leadCommonDisease} (~${detail.commercialPotential.commonDiseasePilot.leadCommonDevMktPatientsM}M dev-mkt)`
                                : ''}
                            {' · '}Direction: {detail.commercialPotential.commonDiseasePilot?.directionalConcordance}
                            {detail.commercialPotential.commonDiseasePilot?.biobankCircularityFlag ? ' · Biobank Mendelian-ascertainment caution' : ''}
                            {' · '}Pilot speed: {detail.commercialPotential.commonDiseasePilot?.pilotSpeedAdvantage}
                            {' · '}Orphan pricing trap: {detail.commercialPotential.commonDiseasePilot?.orphanPricingTrap}
                        </li>
                    </ul>
                    {detail.commercialPotential.commonDiseasePilot?.commonSubpopulationBridge && (
                        <p><strong>Genetically stratified common subpopulation bridge:</strong> {detail.commercialPotential.commonDiseasePilot.commonSubpopulationBridge}</p>
                    )}
                    {!!detail.commercialPotential.commonDiseasePilot?.sameOrganCommonLinks?.length && (
                        <p>
                            <strong>Same-organ common-disease genetic links (OT 26.12):</strong>{' '}
                            {detail.commercialPotential.commonDiseasePilot.sameOrganCommonLinks.map((x) => (
                                `${x.name} [${x.l2g != null ? `L2G=${x.l2g}` : ''}${x.l2g != null && x.exwasScore != null ? ', ' : ''}${x.exwasScore != null ? `ExWAS=${x.exwasScore} ${x.exwasDirTrait || ''}` : ''}]`
                            )).join(' · ')}
                        </p>
                    )}
                    {!!detail.commercialPotential.commonDiseasePilot?.complexOrPathwayPartnerLinks?.length && (
                        <p>
                            <strong>Complex / Reactome partner common-disease links (indirect):</strong>{' '}
                            {detail.commercialPotential.commonDiseasePilot.complexOrPathwayPartnerLinks.map((x) => (
                                `${x.partnerGene} → ${x.name} (${x.l2g != null ? `L2G=${x.l2g}` : `ExWAS=${x.exwasScore}`})`
                            )).join(' · ')}
                        </p>
                    )}
                    {!!detail.commercialPotential.commonDiseasePilot?.crossOrganCommonLinks?.length && (
                        <p>
                            <strong>Cross-organ pleiotropic GWAS links (safety / off-organ watch only):</strong>{' '}
                            {detail.commercialPotential.commonDiseasePilot.crossOrganCommonLinks.map((x) => `${x.name} (L2G=${x.l2g ?? '—'})`).join(' · ')}
                        </p>
                    )}
                    {detail.commercialPotential.phenomeLaws && (
                        <div>
                            <h4>Generalised Phenome-Wide Translational Laws (Laws 7–12)</h4>
                            <ul>
                                <li><strong>Law 7 · Protective-Mimetic (Inverse Knockout):</strong> {detail.commercialPotential.phenomeLaws.law7ProtectiveMimetic?.verdict}{detail.commercialPotential.phenomeLaws.law7ProtectiveMimetic?.protectiveTargets?.length ? ` (${detail.commercialPotential.phenomeLaws.law7ProtectiveMimetic.protectiveTargets.map((t) => `${t.name}${t.oddsRatio ? ` OR=${t.oddsRatio}` : ''}`).join('; ')})` : ''}</li>
                                <li><strong>Law 8 · Mendelian On-Target Safety Mirror:</strong> {SAFETY_MIRROR_LABELS[detail.commercialPotential.phenomeLaws.law8OnTargetSafetyMirror?.knockdownSafetyMirror] || detail.commercialPotential.phenomeLaws.law8OnTargetSafetyMirror?.knockdownSafetyMirror} — {detail.commercialPotential.phenomeLaws.law8OnTargetSafetyMirror?.note}{detail.commercialPotential.phenomeLaws.law8OnTargetSafetyMirror?.crossOrganLiabilityWarnings?.length ? ` · Warnings: ${detail.commercialPotential.phenomeLaws.law8OnTargetSafetyMirror.crossOrganLiabilityWarnings.join('; ')}` : ''}</li>
                                <li><strong>Law 9 · Payer &amp; Therapeutic-Index Compression:</strong> {PAYER_TI_LABELS[detail.commercialPotential.phenomeLaws.law9PayerAndTiCompression?.status] || detail.commercialPotential.phenomeLaws.law9PayerAndTiCompression?.status} — {detail.commercialPotential.phenomeLaws.law9PayerAndTiCompression?.note}</li>
                                <li><strong>Law 10 · Chronic-SoC Gene-Therapy Adoption Trap:</strong> {detail.commercialPotential.phenomeLaws.law10GeneTherapyAdoptionTrap?.status} — {detail.commercialPotential.phenomeLaws.law10GeneTherapyAdoptionTrap?.note}</li>
                                <li><strong>Law 11 · Same-Gene Opposite-Mechanism Trap:</strong> {detail.commercialPotential.phenomeLaws.law11DualMechanismGeneTrap?.sameGeneOppositeMechanisms ? 'FLAGGED' : 'Clear'} — {detail.commercialPotential.phenomeLaws.law11DualMechanismGeneTrap?.note}</li>
                                <li><strong>Law 12 · Surrogate Biomarker &amp; Pre-Symptomatic Window:</strong> {detail.commercialPotential.phenomeLaws.law12SurrogateAndScreeningPath?.presymptomaticWindowPath} ({(detail.commercialPotential.phenomeLaws.law12SurrogateAndScreeningPath?.fluidSurrogateSources || []).join(', ') || 'no fluid surrogate'}) — {detail.commercialPotential.phenomeLaws.law12SurrogateAndScreeningPath?.note}</li>
                            </ul>
                        </div>
                    )}
                    <p><small>{detail.commercialPotential.commonDiseasePilot?.publicReleaseCaveat}</small></p>
                </section>
            )}
            {detail.enriched && (
                <section>
                    <h3>Epidemiology, Structural Biophysics &amp; Translational Expression</h3>
                    <p>
                        <strong>Orphadata clinical onset &amp; prevalence:</strong>{' '}
                        {ONSET_WINDOW_LABELS[detail.enriched.orphadata?.onsetWindow] || detail.enriched.orphadata?.onsetWindow || 'Unmapped'}
                        {detail.enriched.orphadata?.prevalenceClass ? ` · Point prevalence: ${detail.enriched.orphadata.prevalenceClass}` : ''}
                    </p>
                    <p>
                        <strong>Human structural, constraint &amp; cellular metrics:</strong>{' '}
                        GeneBayes s_het={detail.enriched.shetPostMean ?? '—'}
                        {' · '}gnomAD RMC min O/E={detail.enriched.rmcMinOe ?? '—'}
                        {' · '}CCRs max={detail.enriched.ccrMaxPct ?? '—'}
                        {' · '}AlphaMissense={detail.enriched.alphaMissenseMean ?? '—'}
                        {' · '}Sanger CRISPR={detail.enriched.crisprEssentialFrac != null ? pct(detail.enriched.crisprEssentialFrac) : '—'}
                        {' · '}ComplexPortal={num(detail.enriched.cpComplexCount)} (copy={num(detail.enriched.cpMaxSubunitCopy)})
                        {' · '}PDB={num(detail.enriched.nPdbStructures)} · N-glyco={num(detail.enriched.nGlycosylation)} · MaveDB DMS={num(detail.enriched.mavedbDmsCount)}
                    </p>
                    <p>
                        <strong>GTEx v10, HPA 155-cell scRNA &amp; CSF/Olink assays:</strong>{' '}
                        Brain/Heart/Liver TPM={detail.enriched.gtexBrainMaxTpm ?? '—'}/{detail.enriched.gtexHeartMaxTpm ?? '—'}/{detail.enriched.gtexLiverTpm ?? '—'}
                        {detail.enriched.scPrimaryBrainCell ? ` · HPA scRNA peak=${detail.enriched.scPrimaryBrainCell} (${detail.enriched.scPrimaryBrainNcpm ?? '—'} nCPM; Microglia=${detail.enriched.scMicroglia ?? 0}, Oligo=${detail.enriched.scOligodendrocyte ?? 0})` : ''}
                        {detail.enriched.csfProteomeVerified ? ' · Human CSF QC-verified' : ''}
                        {detail.enriched.olinkAssayAvailable ? ` · Olink ${detail.enriched.olinkId} (${detail.enriched.olinkPctBelowLod}%<LOD)` : ''}
                        {detail.enriched.hpaPlasmaVerified
                            ? ` · HPA MS/IM plasma (${detail.enriched.hpaBloodMsPgL ? `${num(detail.enriched.hpaBloodMsPgL)} pg/L` : 'IM'})`
                            : ''}
                    </p>
                    <p>
                        <strong>GENCODE v47 isoforms &amp; Stoke TANGO poison exons:</strong>{' '}
                        {num(detail.enriched.gencodeCodingIsoforms)} coding / {num(detail.enriched.gencodeNmdTranscripts)} NMD / {num(detail.enriched.gencodeRetainedIntrons)} RI
                        {' · '}TANGO NMD events={num(detail.enriched.tangoNmdEvents)}{detail.enriched.tangoChxValidated ? ' (CHX-validated)' : ''}
                        {detail.enriched.mouseProteinIdentityPct != null ? ` · Mouse protein identity=${detail.enriched.mouseProteinIdentityPct}%` : ''}
                    </p>
                </section>
            )}
            {detail.crossSpecies && (
                <section>
                    <h3>6-Species Cross-Species Perturbation Atlas (MGI/MPO, IMPC, ZFIN, Rat, Fly, Worm, Yeast)</h3>
                    <p>
                        <strong>Mouse Null KO:</strong>{' '}
                        {detail.crossSpecies.hasMouseKoData
                            ? `Hom=${num(detail.crossSpecies.koHomPhenoCount)} MP terms · Het=${num(detail.crossSpecies.koHetPhenoCount)} MP terms · IMPC=${detail.crossSpecies.impcViability} · Unbiased IMPC GP=${num(detail.crossSpecies.impcUnbiasedHomCount || 0)} Hom/${num(detail.crossSpecies.impcUnbiasedHetCount || 0)} Het · Hom lethal=${detail.crossSpecies.koHomLethal ? 'Yes' : 'No'}`
                            : 'No MGI/IMPC mouse knockout data'}
                        {' · '}
                        <strong>Other model species:</strong> ZFIN={num(detail.crossSpecies.zfinPhenoCount)} · Rat={num(detail.crossSpecies.ratPhenoCount || 0)} · Fly={num(detail.crossSpecies.flyPhenoCount || 0)} · Worm={num(detail.crossSpecies.wormPhenoCount || 0)} · Yeast={num(detail.crossSpecies.yeastPhenoCount || 0)}
                    </p>
                    <p>
                        <strong>Propagated KO organ phenocopy:</strong>{' '}
                        {[
                            detail.crossSpecies.mpNeurodegen && 'Neurodegeneration (MP:0002229)',
                            detail.crossSpecies.mpMicrogliaGliosis && 'Microglia/Gliosis',
                            detail.crossSpecies.mpMyelin && 'Myelin/Demyelination',
                            detail.crossSpecies.mpLysosome && 'Lysosome/Lipofuscin',
                            detail.crossSpecies.mpSeizure && 'Seizures',
                            detail.crossSpecies.mpAtaxia && 'Ataxia',
                            detail.crossSpecies.mpCardio && 'Cardiovascular',
                            detail.crossSpecies.mpHematopoietic && 'Hematopoietic',
                        ].filter(Boolean).join(' · ') || 'No flagged neuro/myelin/microglia/organ branch'}
                    </p>
                    {!!detail.crossSpecies.sampleKoPhenotypes?.length && (
                        <p><strong>Sample KO phenotypes:</strong> {detail.crossSpecies.sampleKoPhenotypes.join('; ')}</p>
                    )}
                    {detail.crossSpecies.tgWtOverexpToxicity && (
                        <p role="alert">
                            <strong>Mouse WT Transgenic Overexpression Toxicity Alert:</strong>{' '}
                            {num(detail.crossSpecies.tgWtOverexpPhenoCount)} MP terms ({(detail.crossSpecies.sampleTgWtPhenotypes || []).join('; ')}) — enforce upper dosage ceiling before AAV/CRISPRa upregulation.
                        </p>
                    )}
                </section>
            )}
            <section>
                <h3>Six Independent Non-Collapsed Claims</h3>
                <ul>
                    {Object.entries(detail.claims).map(([k, c]) => (
                        <li key={k}>
                            <strong>{k}</strong>: {c.status}{c.conflict ? ' (conflict)' : ''} — {c.note}
                        </li>
                    ))}
                </ul>
            </section>
            {!!detail.paralogs.length && (
                <section>
                    <h3>HGNC Tight Paralog Candidates ({detail.paralogs.length})</h3>
                    <ul>
                        {detail.paralogs.map((p) => (
                            <li key={p.gene}>
                                <strong>{p.gene}</strong> ({p.groups.join('; ')})
                                {p.hasNmdSpliceIsoform ? ' · GENCODE NMD/RI isoform present (paralog-splice screenable)' : ''}
                            </li>
                        ))}
                    </ul>
                </section>
            )}
            {!!detail.pathwayNeighbors?.length && (
                <section>
                    <h3>Drugged Reactome Pathway-Bypass Neighbors ({detail.pathwayNeighbors.length})</h3>
                    <ul>
                        {detail.pathwayNeighbors.map((n) => (
                            <li key={n.gene}>
                                <strong>{n.gene}</strong> ({(n.drugTypes || []).join(', ')}) — {(n.pathways || []).join('; ')}
                                {n.directionCaution ? ` · Caution: ${n.directionCaution}` : ''}
                            </li>
                        ))}
                    </ul>
                </section>
            )}
            <details>
                <summary>Dosage, constraint &amp; exact PTC codon record</summary>
                <pre>{JSON.stringify({
                    dosageConstraint: detail.dosageConstraint,
                    uniprot: detail.uniprot,
                    ptcCodons: detail.allelic.ptcCodons,
                    topology: detail.topology,
                }, null, 2)}</pre>
            </details>
        </div>
    );
}

function ProtectiveKoDetail({ rec }) {
    const ep = rec.expressionProfile || {};
    const art = rec.artifacts || {};
    return (
        <div>
            <h2>{rec.gene} · {rec.leadTrait}</h2>
            <p>
                {rec.approvedName} ({rec.locus}) · <strong>{PK_ARCHETYPE_LABELS[rec.pkArchetype] || rec.pkArchetype}</strong>
            </p>
            <p>
                <strong>Evidence Tier:</strong> {rec.evidenceTier} · <strong>Domain:</strong> {rec.primaryDomainLabel}
                {' · '}Score {rec.leadScore} (p ≈ 1e{rec.leadPValueExponent}{rec.leadEffect ? `, ${rec.leadEffect}` : ''})
                {' · '}PTV mask: {rec.ptvSupported ? 'Yes' : 'Missense/combined only'} · Cohorts: {num(rec.cohortCount)} ({(rec.protectiveProjects || []).join(', ') || 'unspecified'})
            </p>
            <p>
                <strong>Inhibitor / Knockdown Modality:</strong>{' '}
                {PK_MODALITY_LABELS[rec.primaryInhibitorModality] || rec.primaryInhibitorModality}
                {' · '}All eligible: {(rec.eligibleInhibitorModalities || []).map((m) => PK_MODALITY_LABELS[m] || m).join(' · ')}
            </p>
            <p><strong>Biophysical Routing Rationale:</strong> {rec.modalityRationale}</p>
            <p>
                <strong>Human/Mouse/CRISPR Safety Mirror (Law 8):</strong>{' '}
                {PK_SAFETY_LABELS[rec.safetyVerdict] || rec.safetyVerdict}
                {' · '}In Mendelian census: {rec.inMendelianCensus ? `Yes (${(rec.mendelianFamilies || []).join(', ') || 'mapped'})` : 'No (benign-KO genome outside rare catalog)'}
                {' · '}LOEUF={rec.gnomadLoeuf ?? '—'} · s_het={rec.shetPostMean ?? '—'} · CRISPR essential={rec.crisprCoreEssential ? 'Yes' : 'No'} · Mouse Hom-KO lethal={rec.mouseKoHomLethal ? 'Yes' : 'No'}
                {rec.mouseProteinIdentityPct != null ? ` · Mouse identity=${rec.mouseProteinIdentityPct}%` : ''}
            </p>
            {!!art.reasons?.length && (
                <section>
                    <h3>Artifact &amp; Confounder Exclusions Triggered</h3>
                    <ul>
                        {art.reasons.map((reason, idx) => <li key={idx}><strong>Excluded:</strong> {reason}</li>)}
                    </ul>
                </section>
            )}
            {!!rec.severeSafetyWarnings?.length && (
                <section>
                    <h3>Severe On-Target Toxicity Warnings</h3>
                    <ul>
                        {rec.severeSafetyWarnings.map((w, idx) => <li key={idx}><strong>Block:</strong> {w}</li>)}
                    </ul>
                </section>
            )}
            {!!rec.moderateSafetyWarnings?.length && (
                <section>
                    <h3>Moderate Safety / Pleiotropy Monitoring</h3>
                    <ul>
                        {rec.moderateSafetyWarnings.map((w, idx) => <li key={idx}>{w}</li>)}
                    </ul>
                </section>
            )}
            <section>
                <h3>Protective ExWAS &amp; Fine-Mapped Common GWAS L2G Evidence</h3>
                {!!rec.clinicalProtectHits?.length && (
                    <p>
                        <strong>Clinical protective ExWAS:</strong>{' '}
                        {rec.clinicalProtectHits.map((h) => `${h.disease} (score=${h.score}, 1e${h.pValueExponent}${h.oddsRatio != null ? `, OR=${h.oddsRatio}` : h.beta != null ? `, beta=${h.beta}` : ''})`).join(' · ')}
                    </p>
                )}
                {!!rec.surrogateProtectHits?.length && (
                    <p>
                        <strong>Validated surrogate biomarker ExWAS:</strong>{' '}
                        {rec.surrogateProtectHits.map((h) => `${h.trait} (score=${h.score}, 1e${h.pValueExponent}, beta=${h.beta})`).join(' · ')}
                    </p>
                )}
                {!!rec.concordantGwasL2g?.length && (
                    <p>
                        <strong>Concordant common GWAS L2G ≥ 0.50:</strong>{' '}
                        {rec.concordantGwasL2g.map((h) => `${h.disease} (L2G=${h.l2gScore})`).join(' · ')}
                    </p>
                )}
            </section>
            <section>
                <h3>2026 Multi-Registry Competition &amp; Commercial Profile</h3>
                <p>
                    <strong>Competition status:</strong> {PK_COMPETITION_LABELS[rec.competitionStatus] || rec.competitionStatus}
                    {' · '}OT 26.12 approved/active: {num(rec.otApprovedCount)}/{num(rec.otActiveClinicalCount)}
                    {' · '}CT.gov v2 active/total: {num(rec.ctgovActiveCount)}/{num(rec.ctgovTotalCount)}
                    {' · '}EPMC patents: {num(rec.epmcPatentHits)}
                </p>
                {!!rec.leadPrograms?.length && (
                    <p><strong>Lead clinical/approved programs:</strong> {rec.leadPrograms.join(' · ')}</p>
                )}
                <p>
                    <strong>Commercial / Law 9 Payer Tier:</strong> {rec.payerTier} · {rec.marketAnchor}
                    {rec.biomarkerAssays?.length ? ` · Target-engagement assays: ${rec.biomarkerAssays.join(', ')}` : ''}
                </p>
                <p>
                    <strong>Expression &amp; Topology:</strong> GTEx liver {ep.gtexLiverTpm ?? '—'} TPM · HPA liver {ep.hpaLiverNtpm ?? '—'} nTPM · HPA hepatocyte {ep.scHepatocyteNcpm ?? '—'} nCPM
                    {ep.hpaTopEnrichedTissue ? ` · Top HPA tissue: ${ep.hpaTopEnrichedTissue}` : ''}
                    {ep.uniprotEcdAa ? ` · ECD ${ep.uniprotEcdAa} aa` : ''}
                </p>
            </section>
        </div>
    );
}

function ExplorerBody({ manifest, rows, codons, validation, protectiveKo }) {
    const [params, setParams] = useSearchParams();
    const tab = params.get('tab') || 'strata';
    const q = params.get('q') || '';
    const modality = params.get('modality') || '';
    const gate = params.get('gate') || '';
    const delivery = params.get('delivery') || '';
    const route = params.get('route') || '';
    const competitionTier = params.get('comp') || '';
    const onsetWindow = params.get('onset') || '';
    const commercialArchetype = params.get('comm') || '';
    const commercialScaleTier = params.get('scale') || '';
    const pilotArchitecture = params.get('pilot') || '';
    const hasCommonBridgeOnly = params.get('cbridge') === '1';
    const highUnderdiagnosisOnly = params.get('underdiag') === '1';
    const protectiveMimeticOnly = params.get('pmim') === '1';
    const cleanKoMirrorOnly = params.get('cleanko') === '1';
    const excludeDualMechTrap = params.get('nodual') === '1';
    const payerTiStatus = params.get('payti') || '';
    const unoccupiedOnly = params.get('unoccupied') === '1';
    const strictWhiteSpaceOnly = params.get('ws') === '1';
    const mouseNeuroPhenocopyOnly = params.get('mpneuro') === '1';
    const excludeWtOverexpTox = params.get('notgtox') === '1';
    const plasmaVerifiedOnly = params.get('plasma') === '1';
    const csfOrOlinkOnly = params.get('csfolink') === '1';
    const tangoPoisonExonOnly = params.get('tango') === '1';
    const clearFdaOddOnly = params.get('nofda') === '1';
    const dmsAssayOnly = params.get('dms') === '1';
    const paralogOnly = params.get('paralog') === '1';
    // Protective-KO tab filters
    const pkQ = params.get('pkq') || '';
    const pkArch = params.get('pkarch') || '';
    const pkSafety = params.get('pksaf') || '';
    const pkMod = params.get('pkmod') || '';
    const pkDomain = params.get('pkdom') || '';
    const pkComp = params.get('pkcomp') || '';
    const pkWsOnly = params.get('pkws') === '1';
    const pkNonMendOnly = params.get('pknm') === '1';
    const pkPtvOnly = params.get('pkptv') === '1';
    const pkBioOnly = params.get('pkbio') === '1';
    const pkNoArt = params.get('pknoart') === '1';

    const pkRows = useMemo(() => protectiveKo?.genes || [], [protectiveKo]);
    const pkFiltered = useMemo(
        () => filterProtectiveKoRows(pkRows, {
            q: pkQ, archetype: pkArch, safety: pkSafety, modality: pkMod, domain: pkDomain,
            competition: pkComp, whiteSpaceOnly: pkWsOnly, nonMendelianOnly: pkNonMendOnly,
            ptvOnly: pkPtvOnly, biologicOnly: pkBioOnly, excludeArtifacts: pkNoArt,
        }),
        [pkRows, pkQ, pkArch, pkSafety, pkMod, pkDomain, pkComp, pkWsOnly, pkNonMendOnly, pkPtvOnly, pkBioOnly, pkNoArt]
    );
    const pkPage = Math.min(
        Math.max(0, Math.trunc(Number(params.get('pkpage')) || 0)),
        Math.max(0, Math.ceil(pkFiltered.length / PAGE_SIZE) - 1)
    );
    const pkSelected = pkFiltered.find((r) => r.gene === params.get('pkgene')) || pkFiltered[0] || null;
    const pkDomains = useMemo(
        () => [...new Map(pkRows.map((r) => [r.primaryDomain, r.primaryDomainLabel])).entries()].sort((a, b) => a[1].localeCompare(b[1])),
        [pkRows]
    );

    const classMap = useMemo(
        () => new Map((manifest.biologicClasses || []).map((c) => [c.id, c])),
        [manifest]
    );
    const filtered = useMemo(
        () => filterBiologicsRows(rows, {
            q, modality, gate, delivery, route, competitionTier, onsetWindow,
            commercialArchetype, commercialScaleTier, pilotArchitecture, hasCommonBridgeOnly, highUnderdiagnosisOnly,
            protectiveMimeticOnly, cleanKoMirrorOnly, excludeDualMechTrap, payerTiStatus,
            unoccupiedOnly, strictWhiteSpaceOnly, mouseNeuroPhenocopyOnly, excludeWtOverexpTox,
            plasmaVerifiedOnly, csfOrOlinkOnly, tangoPoisonExonOnly, clearFdaOddOnly, dmsAssayOnly, paralogOnly,
        }),
        [rows, q, modality, gate, delivery, route, competitionTier, onsetWindow, commercialArchetype, commercialScaleTier, pilotArchitecture, hasCommonBridgeOnly, highUnderdiagnosisOnly, protectiveMimeticOnly, cleanKoMirrorOnly, excludeDualMechTrap, payerTiStatus, unoccupiedOnly, strictWhiteSpaceOnly, mouseNeuroPhenocopyOnly, excludeWtOverexpTox, plasmaVerifiedOnly, csfOrOlinkOnly, tangoPoisonExonOnly, clearFdaOddOnly, dmsAssayOnly, paralogOnly]
    );
    const modalitySummary = useMemo(
        () => summarizeByModality(filtered, manifest.biologicClasses || []),
        [filtered, manifest]
    );
    const page = Math.min(
        Math.max(0, Math.trunc(Number(params.get('page')) || 0)),
        Math.max(0, Math.ceil(filtered.length / PAGE_SIZE) - 1)
    );
    const selected = filtered.find((r) => r.id === params.get('item')) || (filtered.length === 1 ? filtered[0] : null);
    const [shardCache, setShardCache] = useState(null);

    function update(nextValues) {
        const next = new URLSearchParams(params);
        for (const [k, v] of Object.entries({ item: '', page: '', ...nextValues })) {
            if (v) next.set(k, String(v));
            else next.delete(k);
        }
        setParams(next, { replace: 'q' in nextValues });
    }

    const shardFile = selected?.shard;
    useEffect(() => {
        if (!shardFile) return;
        const c = new AbortController();
        setShardCache(null);
        readRelease(manifest, shardFile, c.signal, ROOT)
            .then((records) => { if (!c.signal.aborted) setShardCache({ shardFile, records }); })
            .catch(() => { if (!c.signal.aborted) setShardCache({ shardFile, error: true }); });
        return () => c.abort();
    }, [manifest, shardFile]);

    const detail = selected && shardCache?.shardFile === shardFile
        ? (shardCache.records?.[selected.gene] || []).find((x) => x.id === selected.id)
        : null;

    const cv = validation.oofMechanismCV || {};
    const clin = validation.clinicalValidation72Mendelian || {};

    return (
        <>
            <div className="pc-stats">
                {[
                    [manifest.counts.strata, 'Genome-wide strata'],
                    [manifest.counts.genes, 'Mendelian genes'],
                    [cv.all?.['dominant negative']?.auroc?.toFixed(3) || '—', 'Zero-leakage DN AUROC'],
                    [num(codons.totalVerifiedNonsenseSnvs), 'FASTA-verified PTC SNVs'],
                    ...(protectiveKo?.summary ? [[`${num(protectiveKo.summary.totalCandidateGenes)} (${protectiveKo.summary.nonMendelianSharePct}% non-Mendelian)`, 'Whole-genome protective-KO genes']] : []),
                ].map(([v, label]) => <div key={label}><b>{typeof v === 'number' ? num(v) : v}</b>{label}</div>)}
            </div>

            <div className="pc-line">
                {[
                    ['strata', 'Biologic Matrix & Strata'],
                    ['protective', `Whole-Genome Protective Knockouts (${num(pkRows.length)})`],
                    ['codons', 'Cross-Disease PTC Codon Platforms'],
                    ['validation', 'Zero-Leakage CV & 72-Therapy Audit'],
                ].map(([k, label]) => (
                    <button key={k} aria-pressed={tab === k} onClick={() => update({ tab: k })}>{label}</button>
                ))}
            </div>

            {tab === 'strata' && (
                <>
                    <div className="pc-filters">
                        <label>Gene, disease or MONDO<input type="search" value={q} onChange={(e) => update({ q: e.target.value })} /></label>
                        <label>Biologic class
                            <select value={modality} onChange={(e) => update({ modality: e.target.value })}>
                                <option value="">All 17 biologic classes</option>
                                {modalitySummary.map((c) => (
                                    <option key={c.id} value={c.id}>{c.label} ({num(c.total)})</option>
                                ))}
                            </select>
                        </label>
                        <label>Safety gate
                            <select value={gate} onChange={(e) => update({ gate: e.target.value })}>
                                <option value="">All safety states</option>
                                {Object.entries(GATE_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Delivery tier
                            <select value={delivery} onChange={(e) => update({ delivery: e.target.value })}>
                                <option value="">All delivery tiers</option>
                                {Object.entries(DELIVERY_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Competitive occupancy
                            <select value={competitionTier} onChange={(e) => update({ comp: e.target.value })}>
                                <option value="">All competition tiers</option>
                                {Object.entries(COMPETITION_TIER_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>
                            <input type="checkbox" checked={strictWhiteSpaceOnly} onChange={(e) => update({ ws: e.target.checked ? '1' : '' })} />
                            {' '}Strict white space only (0 OT 26.12 + CT.gov + curated hits)
                        </label>
                        <label>
                            <input type="checkbox" checked={mouseNeuroPhenocopyOnly} onChange={(e) => update({ mpneuro: e.target.checked ? '1' : '' })} />
                            {' '}Mouse KO neuro / microglia / myelin / lysosome phenocopy
                        </label>
                        <label>
                            <input type="checkbox" checked={excludeWtOverexpTox} onChange={(e) => update({ notgtox: e.target.checked ? '1' : '' })} />
                            {' '}Exclude mouse WT overexpression toxicity
                        </label>
                        <label>Clinical onset window (Orphadata)
                            <select value={onsetWindow} onChange={(e) => update({ onset: e.target.value })}>
                                <option value="">All onset windows</option>
                                {Object.entries(ONSET_WINDOW_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Commercial archetype
                            <select value={commercialArchetype} onChange={(e) => update({ comm: e.target.value })}>
                                <option value="">All commercial archetypes</option>
                                {Object.entries(COMMERCIAL_ARCHETYPE_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Developed-market patient scale
                            <select value={commercialScaleTier} onChange={(e) => update({ scale: e.target.value })}>
                                <option value="">All patient scales</option>
                                {Object.entries(COMMERCIAL_SCALE_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Rare-to-common pilot architecture
                            <select value={pilotArchitecture} onChange={(e) => update({ pilot: e.target.value })}>
                                <option value="">All pilot architectures</option>
                                {Object.entries(PILOT_ARCHITECTURE_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>
                            <input type="checkbox" checked={hasCommonBridgeOnly} onChange={(e) => update({ cbridge: e.target.checked ? '1' : '' })} />
                            {' '}Verified same-organ common-disease pilot bridge
                        </label>
                        <label>
                            <input type="checkbox" checked={highUnderdiagnosisOnly} onChange={(e) => update({ underdiag: e.target.checked ? '1' : '' })} />
                            {' '}High AD genetic under-diagnosis upside
                        </label>
                        <label>Payer &amp; TI compression (Law 9)
                            <select value={payerTiStatus} onChange={(e) => update({ payti: e.target.value })}>
                                <option value="">All payer/TI tiers</option>
                                {Object.entries(PAYER_TI_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>
                            <input type="checkbox" checked={protectiveMimeticOnly} onChange={(e) => update({ pmim: e.target.checked ? '1' : '' })} />
                            {' '}Protective-mimetic inverse knockout (Law 7)
                        </label>
                        <label>
                            <input type="checkbox" checked={cleanKoMirrorOnly} onChange={(e) => update({ cleanko: e.target.checked ? '1' : '' })} />
                            {' '}Clean human KO safety mirror (Law 8)
                        </label>
                        <label>
                            <input type="checkbox" checked={excludeDualMechTrap} onChange={(e) => update({ nodual: e.target.checked ? '1' : '' })} />
                            {' '}Exclude same-gene dual-mechanism trap (Law 11)
                        </label>
                        <label>
                            <input type="checkbox" checked={plasmaVerifiedOnly} onChange={(e) => update({ plasma: e.target.checked ? '1' : '' })} />
                            {' '}HPA plasma-verified protein
                        </label>
                        <label>
                            <input type="checkbox" checked={csfOrOlinkOnly} onChange={(e) => update({ csfolink: e.target.checked ? '1' : '' })} />
                            {' '}CSF / UKB-PPP Olink 3072 assay ready
                        </label>
                        <label>
                            <input type="checkbox" checked={tangoPoisonExonOnly} onChange={(e) => update({ tango: e.target.checked ? '1' : '' })} />
                            {' '}Stoke TANGO poison-exon NMD substrate
                        </label>
                        <label>
                            <input type="checkbox" checked={clearFdaOddOnly} onChange={(e) => update({ nofda: e.target.checked ? '1' : '' })} />
                            {' '}Clear of active FDA Orphan Drug Designation
                        </label>
                        <label>
                            <input type="checkbox" checked={dmsAssayOnly} onChange={(e) => update({ dms: e.target.checked ? '1' : '' })} />
                            {' '}Has MaveDB DMS assay
                        </label>
                        <label>
                            <input type="checkbox" checked={paralogOnly} onChange={(e) => update({ paralog: e.target.checked ? '1' : '' })} />
                            {' '}Has tight HGNC paralog
                        </label>
                    </div>

                    <div className="pc-line">
                        <span>{num(filtered.length)} matching strata</span>
                        <button onClick={() => setParams({})}>Clear filters</button>
                        <button disabled={!filtered.length} onClick={() => downloadCsv('biologics-strata.csv', toBiologicsCsv(filtered))}>Export CSV</button>
                        <button disabled={!filtered.length} onClick={() => downloadData('biologics-strata.json', { version: manifest.version, rows: filtered })}>Export JSON</button>
                    </div>

                    <div className="pc-panels">
                        <aside>
                            {filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((r) => (
                                <button key={r.id} aria-pressed={r.id === selected?.id} onClick={() => update({ item: r.id, page })}>
                                    <strong>{r.gene}</strong> · {r.disease}
                                    <small>
                                        P(LoF/GoF/DN) {pct(r.pLof)}/{pct(r.pGof)}/{pct(r.pDn)} · {r.modalities.length} classes · {r.activeGates.length} gates
                                    </small>
                                </button>
                            ))}
                            <div className="pc-line">
                                <button disabled={!page} onClick={() => update({ page: page - 1 })}>Previous</button>
                                <span>{filtered.length ? page + 1 : 0} / {Math.ceil(filtered.length / PAGE_SIZE)}</span>
                                <button disabled={(page + 1) * PAGE_SIZE >= filtered.length} onClick={() => update({ page: page + 1 })}>Next</button>
                            </div>
                        </aside>
                        <article>
                            {!selected ? (
                                <>
                                    <h2>{filtered.length ? 'Select a gene–disease stratum' : 'No matching strata'}</h2>
                                    <p>Each stratum reports calibrated zero-leakage mechanism posteriors, six non-negotiable biophysical safety gates, eligible biologic classes across direct/codon/paralog layers, and six independent claims.</p>
                                </>
                            ) : shardCache?.error ? (
                                <p role="alert">Unable to verify shard checksum for this stratum.</p>
                            ) : !detail ? (
                                <p>Loading verified stratum record…</p>
                            ) : (
                                <StratumDetail detail={detail} classMap={classMap} />
                            )}
                        </article>
                    </div>
                </>
            )}

            {tab === 'protective' && (
                <section>
                    <h2>Whole-Genome Benign-Knockout &amp; Protective-ExWAS Discovery Engine (~20,000 GRCh38 Genes)</h2>
                    <p>
                        Closes the Mendelian-only blind spot by scanning all ~20,000 human protein-coding genes in Open Targets 26.12
                        aggregated ExWAS + fine-mapped L2G (zero raw SNP GWAS summary stats), scrubbing upstream sign-inversion,
                        NMR-to-neoplasm, bioelectrical-impedance, and synonymous-mask bugs, and auditing every target through
                        Law 8 human/mouse/CRISPR safety, LD-hitchhiker/cis-assay/RBC/CHIP guards, inhibitor modality routing, and
                        2026 ClinicalTrials.gov v2 + Open Targets competition.
                    </p>
                    {protectiveKo?.summary && (
                        <div className="pc-stats">
                            <div><b>{num(protectiveKo.summary.archetypes?.PK1_WhiteSpace_Clean_Biologic_BenignKO || 0)}</b>PK1 White-Space Biologic / GalNAc-siRNA</div>
                            <div><b>{num(protectiveKo.summary.archetypes?.PK2_WhiteSpace_Clean_SmallMol_BenignKO || 0)}</b>PK2 White-Space Small-Mol / PROTAC</div>
                            <div><b>{num(protectiveKo.summary.archetypes?.PK3_Clinical_GoldStandard_Validated || 0)}</b>PK3 Clinical Gold Standards</div>
                            <div><b>{num(protectiveKo.summary.archetypes?.PK5_Blocked_Toxicity_or_Artifact || 0)}</b>PK5 Blocked (Toxicity / Artifact)</div>
                        </div>
                    )}
                    <div className="pc-filters">
                        <label>Gene, trait or drug<input type="search" value={pkQ} onChange={(e) => update({ pkq: e.target.value, pkgene: '', pkpage: '' })} /></label>
                        <label>Strategic archetype
                            <select value={pkArch} onChange={(e) => update({ pkarch: e.target.value, pkgene: '', pkpage: '' })}>
                                <option value="">All 5 protective-KO archetypes</option>
                                {Object.entries(PK_ARCHETYPE_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Inhibitor modality
                            <select value={pkMod} onChange={(e) => update({ pkmod: e.target.value, pkgene: '', pkpage: '' })}>
                                <option value="">All inhibitor modalities</option>
                                {Object.entries(PK_MODALITY_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Safety verdict (Law 8)
                            <select value={pkSafety} onChange={(e) => update({ pksaf: e.target.value, pkgene: '', pkpage: '' })}>
                                <option value="">All safety verdicts</option>
                                {Object.entries(PK_SAFETY_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>Disease domain
                            <select value={pkDomain} onChange={(e) => update({ pkdom: e.target.value, pkgene: '', pkpage: '' })}>
                                <option value="">All domains</option>
                                {pkDomains.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>2026 Competition status
                            <select value={pkComp} onChange={(e) => update({ pkcomp: e.target.value, pkgene: '', pkpage: '' })}>
                                <option value="">All competition tiers</option>
                                {Object.entries(PK_COMPETITION_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                            </select>
                        </label>
                        <label>
                            <input type="checkbox" checked={pkWsOnly} onChange={(e) => update({ pkws: e.target.checked ? '1' : '', pkgene: '', pkpage: '' })} />
                            {' '}Strict white space only
                        </label>
                        <label>
                            <input type="checkbox" checked={pkNonMendOnly} onChange={(e) => update({ pknm: e.target.checked ? '1' : '', pkgene: '', pkpage: '' })} />
                            {' '}Non-Mendelian genome only (missed by rare catalogs)
                        </label>
                        <label>
                            <input type="checkbox" checked={pkBioOnly} onChange={(e) => update({ pkbio: e.target.checked ? '1' : '', pkgene: '', pkpage: '' })} />
                            {' '}Biologic / GalNAc-siRNA eligible only
                        </label>
                        <label>
                            <input type="checkbox" checked={pkPtvOnly} onChange={(e) => update({ pkptv: e.target.checked ? '1' : '', pkgene: '', pkpage: '' })} />
                            {' '}Strict PTV / pLoF mask supported
                        </label>
                        <label>
                            <input type="checkbox" checked={pkNoArt} onChange={(e) => update({ pknoart: e.target.checked ? '1' : '', pkgene: '', pkpage: '' })} />
                            {' '}Hide LD / cis-assay / RBC / CHIP artifacts
                        </label>
                    </div>
                    <div className="pc-line">
                        <span>{num(pkFiltered.length)} matching protective-KO genes</span>
                        <button onClick={() => setParams({ tab: 'protective' })}>Clear filters</button>
                        <button disabled={!pkFiltered.length} onClick={() => downloadCsv('whole-genome-protective-knockouts.csv', toProtectiveKoCsv(pkFiltered))}>Export CSV</button>
                        <button disabled={!pkFiltered.length} onClick={() => downloadData('whole-genome-protective-knockouts.json', { version: manifest.version, genes: pkFiltered })}>Export JSON</button>
                    </div>
                    <div className="pc-panels">
                        <aside>
                            {pkFiltered.slice(pkPage * PAGE_SIZE, (pkPage + 1) * PAGE_SIZE).map((r) => (
                                <button key={r.gene} aria-pressed={r.gene === pkSelected?.gene} onClick={() => update({ tab: 'protective', pkgene: r.gene, pkpage: pkPage })}>
                                    <strong>{r.gene}</strong> · {r.leadTrait}
                                    <small>
                                        {r.pkArchetype.slice(0, 3)} · {PK_MODALITY_LABELS[r.primaryInhibitorModality] || r.primaryInhibitorModality} · 1e{r.leadPValueExponent} · {r.strictWhiteSpace ? 'White space' : r.competitionStatus.replaceAll('_', ' ')}
                                    </small>
                                </button>
                            ))}
                            <div className="pc-line">
                                <button disabled={!pkPage} onClick={() => update({ tab: 'protective', pkpage: pkPage - 1 })}>Previous</button>
                                <span>{pkFiltered.length ? pkPage + 1 : 0} / {Math.ceil(pkFiltered.length / PAGE_SIZE)}</span>
                                <button disabled={(pkPage + 1) * PAGE_SIZE >= pkFiltered.length} onClick={() => update({ tab: 'protective', pkpage: pkPage + 1 })}>Next</button>
                            </div>
                        </aside>
                        <article>
                            {pkSelected ? (
                                <ProtectiveKoDetail rec={pkSelected} />
                            ) : (
                                <p>No matching whole-genome protective-KO genes.</p>
                            )}
                        </article>
                    </div>
                </section>
            )}

            {tab === 'codons' && (
                <section>
                    <h2>Cross-Disease PTC Stop-Codon Platform Cohorts ({num(codons.totalVerifiedNonsenseSnvs)} SNVs)</h2>
                    <p>100% sequence-verified against MANE GRCh38 v1.5 RNA transcripts. Single suppressor tRNAs (Gln→UAG, Arg→UGA) and ADAR exact-WT Trp-PTC editors (UGG←UAG/UGA) span thousands of Mendelian genes.</p>
                    <div className="pc-stats">
                        {Object.entries(codons.byCodon || {}).map(([st, info]) => (
                            <div key={st}>
                                <b>{num(info.variants)} ({pct(info.share)})</b>
                                {st} across {num(info.genes)} genes (NMD {num(info.nmdCompetent)})
                            </div>
                        ))}
                    </div>
                    <ul>
                        {(codons.topPlatforms || []).map((p) => (
                            <li key={p.label}>
                                <strong>{p.label}</strong>: {num(p.variants)} variants ({pct(p.share)}) across {num(p.genes)} genes
                                {p.adarExactWt ? ' · ADAR A-to-I exact-WT Trp restoration' : ''}
                            </li>
                        ))}
                    </ul>
                </section>
            )}

            {tab === 'validation' && (
                <section>
                    <h2>Zero-Leakage 5-Fold Gene-Grouped CV (2,447 Withheld G2P, Zero GLOF)</h2>
                    <ul>
                        {['all', 'monoallelicAD', 'evidenceOnly'].map((sub) => (
                            <li key={sub}>
                                <strong>{sub}:</strong>{' '}
                                {Object.entries(cv[sub] || {}).map(([cls, m]) => (
                                    `${cls} AUROC ${m.auroc} / AUPRC ${m.auprc} / ECE ${m.ece}`
                                )).join(' · ')}
                            </li>
                        ))}
                    </ul>
                    <p>
                        <strong>Asymmetric DN Safety Gate (P(DN) ≥ 0.15):</strong> flags {num(cv.dnSafetyGateAt015?.flagged)} / {num(cv.dnSafetyGateAt015?.total)},
                        recovers {num(cv.dnSafetyGateAt015?.dnRecall)} / {num(cv.dnSafetyGateAt015?.dnTotal)} DN diseases, and catches{' '}
                        {num(cv.dnSafetyGateAt015?.catchesM1WrongDN)} / {num(cv.dnSafetyGateAt015?.m1WrongDNTotal)} of M1 PR #87&apos;s active wrong-direction DN errors.
                    </p>
                    <h3>72 Mendelian Curated Human Therapies Alignment</h3>
                    <ul>
                        <li>Antibody / Bispecific / Agonist Secreted or ECD ≥ 20aa: {clin.mabSecretedOrEcd}/{clin.mabTotal}</li>
                        <li>Recombinant ERT Lysosomal or Secreted: {clin.ertLysosomalOrSecreted}/{clin.ertTotal}</li>
                        <li>Ex Vivo HSC CellWeaver Hem/Micro ≥ 90th pct: {clin.hscHemOrMicro90Pct}/{clin.hscTotal}</li>
                        <li>Non-selective Knockdown ASO/siRNA WT Reserve (LOEUF ≥ 0.44 &amp; pHaplo &lt; 0.86): {clin.kdAsoSiRnaWtReserveOk}/{clin.kdAsoSiRnaTotal}</li>
                        <li>Canonical Paralog Archetypes (HGNC tight family ≤ 20): {clin.paralogArchetypeHits}/{clin.paralogArchetypeTotal}</li>
                        <li>Non-causal Pathway/Paralog/Cofactor Therapies (missed by gene-only screens): {clin.nonCausalOrBypass}/{clin.mendelianTotal}</li>
                    </ul>
                    {validation.competitionSummary && (
                        <>
                            <h3>Full-Scale Multi-Registry Competitive Landscape</h3>
                            <p>
                                Cross-referenced across Open Targets 26.12 ({num(Object.values(validation.competitionSummary.openTargets2612DrugTypes || {}).reduce((a, b) => a + b, 0))} molecules)
                                {' '}and ClinicalTrials.gov v2 ({num(validation.competitionSummary.ctgovBiologics?.totalStudies)} interventional biologic/genetic trials):
                            </p>
                            <ul>
                                {Object.entries(validation.competitionSummary.tiers || {}).map(([k, v]) => (
                                    <li key={k}><strong>{COMPETITION_TIER_LABELS[k] || k}:</strong> {num(v)} strata</li>
                                ))}
                            </ul>
                        </>
                    )}
                    {validation.crossSpeciesSummary && (
                        <>
                            <h3>Mammalian Phenotype Ontology (MGI/MPO), IMPC &amp; ZFIN Cross-Species Audit</h3>
                            <ul>
                                <li>Strata with unbiased Mouse Null KO data: {num(validation.crossSpeciesSummary.strataCoverage?.hasMouseKoData)}</li>
                                <li>Strata with Mouse Hom-KO lethality: {num(validation.crossSpeciesSummary.strataCoverage?.koHomLethal)}</li>
                                <li>Strata with Mouse KO neurodegeneration / microglia / myelin / lysosome: {num(validation.crossSpeciesSummary.strataCoverage?.mpNeurodegen)} / {num(validation.crossSpeciesSummary.strataCoverage?.mpMicrogliaGliosis)} / {num(validation.crossSpeciesSummary.strataCoverage?.mpMyelin)} / {num(validation.crossSpeciesSummary.strataCoverage?.mpLysosome)}</li>
                                <li>Strata with Mouse WT Transgenic Overexpression Toxicity: {num(validation.crossSpeciesSummary.strataCoverage?.tgWtOverexpToxicity)}</li>
                                <li>Strata with ZFIN zebrafish mutant phenotypes: {num(validation.crossSpeciesSummary.strataCoverage?.zfinPhenoPositive)}</li>
                            </ul>
                        </>
                    )}
                    {validation.enrichedAtlasesSummary && (
                        <>
                            <h3>Enriched Structural, Essentiality, Epidemiology &amp; 6-Species Atlases</h3>
                            <ul>
                                <li>Orphadata clinical onset window / prevalence: {num(validation.enrichedAtlasesSummary.strataCoverage?.orphadataOnset)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.orphadataPrevalence)} strata</li>
                                <li>Sanger CRISPR essentiality / DeepMind AlphaMissense / ComplexPortal: {num(validation.enrichedAtlasesSummary.strataCoverage?.sangerCrispr)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.alphaMissense)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.complexPortal)} strata</li>
                                <li>GTEx v10 bulk tissues / HPA 155-cell scRNA / HPA plasma-verified: {num(validation.enrichedAtlasesSummary.strataCoverage?.gtexV10 || validation.enrichedAtlasesSummary.strataCoverage?.gtexV8)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.hpaSingleCellTropism)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.hpaPlasmaVerified)} strata</li>
                                <li>GeneBayes s_het / gnomAD RMC breakpoints / CCRs v2: {num(validation.enrichedAtlasesSummary.strataCoverage?.geneBayesShet)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.regionalMissenseConstraint)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.ccrsV2)} strata</li>
                                <li>GENCODE v47 isoforms / Stoke TANGO poison exons / UKB-PPP Olink 3072 / Yang CSF proteome: {num(validation.enrichedAtlasesSummary.strataCoverage?.gencodeV47Isoforms)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.tangoPoisonExons)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.ukbPppOlink3072)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.yangCsfProteome)} strata</li>
                                <li>IMPC unbiased mouse GP / AGR Rat-Fly-Worm-Yeast / MaveDB DMS / Reactome drugged bypass / Active FDA ODD: {num(validation.enrichedAtlasesSummary.strataCoverage?.impcUnbiasedGP)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.agrRatFlyWormYeast)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.mavedbDms)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.reactomeDruggedBypass)} / {num(validation.enrichedAtlasesSummary.strataCoverage?.fdaActiveExactOdd)} strata</li>
                            </ul>
                        </>
                    )}
                    {validation.commercialPilotSummary && (
                        <>
                            <h3>Commercial Potential, Health-System Burden &amp; Rare-to-Common Pilot Summary</h3>
                            <ul>
                                <li>HPO clinical severity matched: {num(validation.commercialPilotSummary.strataCoverage?.hpoSeverityMatched)} strata</li>
                                <li>Same-organ common-disease pilot bridge (OT 26.12): {num(validation.commercialPilotSummary.strataCoverage?.hasSameOrganCommonBridge)} strata</li>
                                <li>High AD genetic under-diagnosis upside (gnomAD lof.mu / GeneBayes s_het): {num(validation.commercialPilotSummary.strataCoverage?.highUnderdiagnosisUpsideAD)} strata</li>
                                <li>Biobank Mendelian-ascertainment circularity flagged: {num(validation.commercialPilotSummary.strataCoverage?.biobankCircularityFlagged)} strata</li>
                                {validation.commercialPilotSummary.phenomeLaws?.flags && (
                                    <li>
                                        Phenome-wide Laws 7–12 flags: protective-mimetic={num(validation.commercialPilotSummary.phenomeLaws.flags.protectiveMimeticSignal)} · cross-organ liability warnings={num(validation.commercialPilotSummary.phenomeLaws.flags.crossOrganLiabilityWarning)} · chronic-SoC GT adoption traps={num(validation.commercialPilotSummary.phenomeLaws.flags.geneTherapyChronicSocTrap)} · same-gene dual-mechanism traps={num(validation.commercialPilotSummary.phenomeLaws.flags.sameGeneDualMechanismTrap)} · fluid surrogate paths={num(validation.commercialPilotSummary.phenomeLaws.flags.hasFluidSurrogatePath)}
                                    </li>
                                )}
                                {Object.entries(validation.commercialPilotSummary.archetypes || {}).map(([k, v]) => (
                                    <li key={k}><strong>{COMMERCIAL_ARCHETYPE_LABELS[k] || k}:</strong> {num(v)} strata</li>
                                ))}
                            </ul>
                        </>
                    )}
                    {validation.protectiveKoSummary && (
                        <>
                            <h3>Whole-Genome Protective-KO Discovery Audit (~20,000 Protein-Coding Genes)</h3>
                            <ul>
                                <li>Extracted clean protective-KO candidate genes: {num(validation.protectiveKoSummary.totalCandidateGenes)} ({validation.protectiveKoSummary.nonMendelianSharePct}% outside Mendelian census)</li>
                                <li>Clean Benign Human KOs: {num(validation.protectiveKoSummary.cleanBenignKoCount)} ({validation.protectiveKoSummary.cleanBenignNonMendelianSharePct}% outside Mendelian census)</li>
                                <li>Upstream OT 26.12 bugs scrubbed: {num(validation.protectiveKoSummary.upstreamScrubbedArtifacts?.counts?.ageAtDiagnosisSignInversion)} Age-diagnosed sign inversions · {num(validation.protectiveKoSummary.upstreamScrubbedArtifacts?.counts?.bioelectricalImpedanceMappedToSkeletal)} bioelectrical-impedance skeletal mis-maps · {num(validation.protectiveKoSummary.upstreamScrubbedArtifacts?.counts?.nmrLipidMappedToNeoplasm)} NMR-to-neoplasm mis-maps · {num(validation.protectiveKoSummary.upstreamScrubbedArtifacts?.counts?.synonymousNegativeControlMask)} synonymous negative-control masks</li>
                                {Object.entries(validation.protectiveKoSummary.archetypes || {}).map(([k, v]) => (
                                    <li key={k}><strong>{PK_ARCHETYPE_LABELS[k] || k}:</strong> {num(v)} genes</li>
                                ))}
                            </ul>
                        </>
                    )}
                    <p><strong>GWAS Governance:</strong> {manifest.gwasGovernance?.policy}</p>
                </section>
            )}

            <p>Research prioritisation audit only. Release {manifest.version} over mechanisms {manifest.mechanismsBaseline}.</p>
        </>
    );
}

export default function BiologicsPrioritisation() {
    const [state, setState] = useState(null);
    useEffect(() => {
        const c = new AbortController();
        fetch(ROOT + 'manifest.json', { signal: c.signal })
            .then((r) => { if (!r.ok) throw new Error('Missing release'); return r.json(); })
            .then(async (manifest) => {
                const [rawRows, codons, validation, protectiveKo] = await Promise.all([
                    readRelease(manifest, 'index.json', c.signal, ROOT),
                    readRelease(manifest, 'codons.json', c.signal, ROOT),
                    readRelease(manifest, 'validation.json', c.signal, ROOT),
                    manifest.hashes?.['protective_ko.json']
                        ? readRelease(manifest, 'protective_ko.json', c.signal, ROOT)
                        : Promise.resolve(null),
                ]);
                const rows = parseIndexRows(rawRows);
                if (!c.signal.aborted) setState({ manifest, rows, codons, validation, protectiveKo });
            })
            .catch(() => { if (!c.signal.aborted) setState(false); });
        return () => c.abort();
    }, []);

    return (
        <Layout>
            <CustomHeader />
            <main className="pc-page">
                <p>
                    <Link to="/prioritize/opportunities">UK DRI opportunities</Link> ·{' '}
                    <Link to="/prioritize/mechanisms">Mechanism groups</Link> ·{' '}
                    <Link to="/prioritize/census">Rare disease census</Link>
                </p>
                <h1>All-Biologic Rare-Variant Prioritisation</h1>
                {state ? (
                    <ExplorerBody {...state} />
                ) : state === false ? (
                    <p role="alert">No verified local biologics prioritisation release is published. Build locally with <code>python -m scripts.biologics.build</code>.</p>
                ) : (
                    <p>Verifying biologics release…</p>
                )}
            </main>
            <CustomFooter />
        </Layout>
    );
}
