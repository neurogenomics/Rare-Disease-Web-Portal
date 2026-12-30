/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Layout } from 'antd';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import { downloadData } from '../lib/evidenceModel';
import { readRelease } from '../lib/priorityCensus';
import {
    DELIVERY_LABELS,
    GATE_LABELS,
    filterBiologicsRows,
    parseIndexRows,
    summarizeByModality,
    toBiologicsCsv,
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

function ExplorerBody({ manifest, rows, codons, validation }) {
    const [params, setParams] = useSearchParams();
    const tab = params.get('tab') || 'strata';
    const q = params.get('q') || '';
    const modality = params.get('modality') || '';
    const gate = params.get('gate') || '';
    const delivery = params.get('delivery') || '';
    const route = params.get('route') || '';
    const unoccupiedOnly = params.get('unoccupied') === '1';
    const paralogOnly = params.get('paralog') === '1';

    const classMap = useMemo(
        () => new Map((manifest.biologicClasses || []).map((c) => [c.id, c])),
        [manifest]
    );
    const filtered = useMemo(
        () => filterBiologicsRows(rows, { q, modality, gate, delivery, route, unoccupiedOnly, paralogOnly }),
        [rows, q, modality, gate, delivery, route, unoccupiedOnly, paralogOnly]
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
                ].map(([v, label]) => <div key={label}><b>{typeof v === 'number' ? num(v) : v}</b>{label}</div>)}
            </div>

            <div className="pc-line">
                {[
                    ['strata', 'Biologic Matrix & Strata'],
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
                        <label>
                            <input type="checkbox" checked={unoccupiedOnly} onChange={(e) => update({ unoccupied: e.target.checked ? '1' : '' })} />
                            {' '}Disease-scoped Open Targets unoccupied only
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
                const [rawRows, codons, validation] = await Promise.all([
                    readRelease(manifest, 'index.json', c.signal, ROOT),
                    readRelease(manifest, 'codons.json', c.signal, ROOT),
                    readRelease(manifest, 'validation.json', c.signal, ROOT),
                ]);
                const rows = parseIndexRows(rawRows);
                if (!c.signal.aborted) setState({ manifest, rows, codons, validation });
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
