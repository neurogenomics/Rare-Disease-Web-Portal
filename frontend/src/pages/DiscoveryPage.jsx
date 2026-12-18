/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Breadcrumb, ConfigProvider, Drawer, Layout } from 'antd';
import { buildExplorerHref } from '../lib/evidenceNavigation';
import CustomHeader from '../components/utilities/Header';
import CustomFooter from '../components/utilities/Footer';
import { downloadData, formatQ } from '../lib/evidenceModel';
import { modalities } from '../lib/modalityModel';
import {
  ATLASES,
  CLINVAR_SCOPE,
  DEFAULT_DISCOVERY_QUERY,
  DISCOVERY_PRESETS,
  VARIANT_CLASS_LABELS,
  discoveryToCsv,
  discoveryToJson,
  getClinvarClassBreakdown,
  getTopAssociatedCells,
  parseDiscoveryParams,
  queryDiscovery,
  serializeDiscoveryParams,
} from '../lib/discoveryModel';
import '../styles/discovery.css';

const PAGE_SIZE = 50;
const jsonCache = new Map();

function fetchCachedJson(url) {
  if (!jsonCache.has(url)) {
    const req = fetch(url)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status} for ${url}`);
        return res.json();
      })
      .catch(err => {
        jsonCache.delete(url);
        throw err;
      });
    jsonCache.set(url, req);
  }
  return jsonCache.get(url);
}

const DOSAGE_LABELS = {
  0: '0 · No evidence',
  1: '1 · Little evidence',
  2: '2 · Emerging evidence',
  3: '3 · Sufficient evidence',
  30: '30 · Autosomal recessive',
  40: '40 · Dosage sensitivity unlikely',
};

function dosageText(score) {
  if (score == null) return 'Unassessed';
  return DOSAGE_LABELS[score] || String(score);
}

function gatePillClass(gate) {
  if (!gate) return 'disc-pill disc-pill--unknown';
  if (gate.status === 'supported') return 'disc-pill disc-pill--supported';
  if (gate.status === 'contradicted') return 'disc-pill disc-pill--contradicted';
  if (gate.directionConcern || gate.dosageCaution) return 'disc-pill disc-pill--concern';
  return 'disc-pill disc-pill--unknown';
}

function gateShortStatus(gate) {
  if (!gate) return 'unknown';
  if (gate.status === 'supported') return 'supported';
  if (gate.status === 'contradicted') return 'contradicted';
  if (gate.directionConcern) return 'concern (unknown)';
  if (gate.dosageCaution) return 'caution (unknown)';
  return 'unknown';
}

function buildReciprocalLinks(row, query) {
  const ctx = new URLSearchParams();
  if (row.gene) ctx.set('gene', row.gene);
  if (query.hpo) ctx.set('hpo', query.hpo);
  if (query.atlas) ctx.set('atlas', query.atlas);
  if (query.cell) ctx.set('cell', query.cell);

  const links = [];
  if (query.hpo) {
    const p = new URLSearchParams(ctx);
    p.set('jump', query.hpo);
    if (query.atlas) p.set('db_type', query.atlas);
    links.push({ label: `Phenotype explorer (${query.hpo})`, to: `/phenotype?${p}`, internal: true });
  }
  if (query.cell && query.atlas) {
    const p = new URLSearchParams(ctx);
    p.set('jump', query.cell);
    p.set('db_type', query.atlas);
    links.push({ label: `Cell explorer (${query.cell})`, to: `/celltype?${p}`, internal: true });
  }
  if (row.ncbiGeneId) {
    const p = new URLSearchParams(ctx);
    p.set('jump', row.ncbiGeneId);
    if (query.atlas) p.set('db_type', query.atlas);
    links.push({ label: `Gene explorer (${row.gene})`, to: `/gene?${p}`, internal: true });
  }
  if (row.inPanel) {
    const vp = new URLSearchParams(ctx);
    vp.set('tab', 'variants');
    links.push({ label: 'Evidence: Variants tab', to: `/evidence?${vp}`, internal: true });

    const mp = new URLSearchParams(ctx);
    mp.set('tab', 'modalities');
    links.push({ label: 'Evidence: Modalities tab', to: `/evidence?${mp}`, internal: true });
  }
  const bm = new URLSearchParams();
  if (row.gene) bm.set('q', row.gene);
  if (query.atlas) bm.set('atlas', query.atlas);
  links.push({ label: `Therapy benchmark (${row.gene})`, to: `/benchmark?${bm}`, internal: true });
  if (row.ncbiGeneId) {
    links.push({
      label: `NCBI Gene (${row.ncbiGeneId}) ↗`,
      href: `https://www.ncbi.nlm.nih.gov/gene/${encodeURIComponent(row.ncbiGeneId)}`,
      internal: false,
    });
  }
  links.push({
    label: 'ClinVar gene search ↗',
    href: `https://www.ncbi.nlm.nih.gov/clinvar/?term=${encodeURIComponent(row.gene)}[gene]`,
    internal: false,
  });
  return links;
}

function CargoBudgetBar({ cargo }) {
  if (!cargo || cargo.cdsBp == null) {
    return <p className="disc-meta-sub">Canonical CDS length is unavailable (genomic span is never substituted).</p>;
  }
  const cap = Math.max(1, cargo.capacityBp || 4700);
  const cds = cargo.cdsBp;
  const overhead = cargo.overheadBp || 0;
  const total = cargo.totalBp ?? (cds + overhead);
  const scaleMax = Math.max(cap, total);
  const cdsPct = Math.min(100, (cds / scaleMax) * 100);
  const ohPct = Math.min(100 - cdsPct, (overhead / scaleMax) * 100);
  const over = total > cap;

  return (
    <div className="disc-cargo-bar-wrap">
      <div
        className="disc-cargo-bar"
        role="img"
        aria-label={`CDS ${cds} bp plus ${overhead} bp overhead = ${total} bp against ${cap} bp capacity`}
      >
        <div className={`disc-cargo-cds${over ? ' is-over' : ''}`} style={{ width: `${cdsPct}%` }} />
        <div className={`disc-cargo-overhead${over ? ' is-over' : ''}`} style={{ width: `${ohPct}%` }} />
      </div>
      <div className="disc-cargo-legend">
        <span>CDS: <strong>{cds.toLocaleString()} bp</strong>{cargo.transcript ? ` (${cargo.transcript})` : ''}</span>
        <span>Overhead: <strong>{overhead.toLocaleString()} bp</strong></span>
        <span>
          Total: <strong>{total.toLocaleString()} bp</strong> / {cap.toLocaleString()} bp
          {' '}({cargo.headroomBp >= 0 ? `${cargo.headroomBp.toLocaleString()} bp headroom` : `exceeds by ${Math.abs(cargo.headroomBp).toLocaleString()} bp`})
        </span>
      </div>
    </div>
  );
}

function HpoPicker({ value, hpoTerms, onSelect }) {
  const [text, setText] = useState(value || '');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!value) {
      setText('');
      setError('');
    } else {
      const label = hpoTerms?.[value]?.label;
      setText(label ? `${value} · ${label}` : value);
      setError('');
    }
  }, [value, hpoTerms]);

  const suggestions = useMemo(() => {
    const q = text.trim().toLowerCase();
    if (!q || !hpoTerms) return [];
    const results = [];
    for (const [id, term] of Object.entries(hpoTerms)) {
      if (term.obsolete || term.isPhenotypicAbnormality !== true) continue;
      if (
        id.toLowerCase().includes(q)
        || term.label.toLowerCase().includes(q)
        || term.synonyms?.some(s => s.toLowerCase().includes(q))
      ) {
        results.push([id, term.label]);
        if (results.length >= 40) break;
      }
    }
    return results;
  }, [text, hpoTerms]);

  const applyValue = raw => {
    const trimmed = raw.trim();
    if (!trimmed) {
      onSelect('');
      setError('');
      return;
    }
    const idPrefix = trimmed.split(/\s+·\s+/)[0].toUpperCase();
    if (hpoTerms?.[idPrefix] && !hpoTerms[idPrefix].obsolete) {
      onSelect(idPrefix);
      setError('');
      return;
    }
    const lower = trimmed.toLowerCase();
    const exact = Object.entries(hpoTerms || {}).find(
      ([id, term]) => !term.obsolete && term.isPhenotypicAbnormality === true && (
        id.toLowerCase() === lower
        || term.label.toLowerCase() === lower
        || term.synonyms?.some(s => s.toLowerCase() === lower)
      ),
    );
    if (exact) {
      onSelect(exact[0]);
      setError('');
    } else {
      setError('Choose a suggested HPO term or enter an exact HP:0000000 identifier.');
    }
  };

  return (
    <div className="disc-field">
      <label htmlFor="disc-hpo-input">Phenotype (HPO term, optional for all indexed genes)</label>
      <div className="disc-hpo-row">
        <input
          id="disc-hpo-input"
          list="disc-hpo-datalist"
          value={text}
          placeholder="Search HPO name or HP:0001250"
          autoComplete="off"
          onChange={e => {
            const val = e.target.value;
            setText(val);
            setError('');
            const idPart = val.split(/\s+·\s+/)[0].toUpperCase();
            if (/^HP:\d{7}$/.test(idPart) && hpoTerms?.[idPart]) {
              onSelect(idPart);
            } else if (!val.trim()) {
              onSelect('');
            }
          }}
          onKeyDown={e => {
            if (e.key === 'Enter') {
              e.preventDefault();
              applyValue(text);
            }
          }}
        />
        <button type="button" className="disc-small-btn" onClick={() => applyValue(text)} aria-label="Apply HPO filter">
          Apply
        </button>
        {value && (
          <button type="button" className="disc-small-btn" onClick={() => onSelect('')} aria-label="Clear HPO filter">
            ✕
          </button>
        )}
      </div>
      <datalist id="disc-hpo-datalist">
        {suggestions.map(([id, label]) => (
          <option key={id} value={`${id} · ${label}`} />
        ))}
      </datalist>
      {error && <span className="disc-meta-sub" role="status">{error}</span>}
    </div>
  );
}

export default function DiscoveryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const query = useMemo(() => parseDiscoveryParams(searchParams), [searchParams]);

  const [genesData, setGenesData] = useState(null);
  const [hpoGenesData, setHpoGenesData] = useState(null);
  const [hpoTermsData, setHpoTermsData] = useState(null);
  const [atlasIndexData, setAtlasIndexData] = useState(null);
  const [expressionSnapshot, setExpressionData] = useState(null);
  const expressionData = expressionSnapshot?.metadata?.atlas === query.atlas ? expressionSnapshot : null;
  const [associations, setAssociations] = useState(null);
  const associationRows = associations?.hpo_id === query.hpo ? associations.rows : null;
  const [loadingCore, setLoadingCore] = useState(true);
  const [loadingExpr, setLoadingExpr] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [page, setPage] = useState(1);
  const [copyStatus, setCopyStatus] = useState('');

  useEffect(() => {
    document.title = 'Rare Disease Celltyping Portal · Gene Discovery';
  }, []);

  useEffect(() => {
    let active = true;
    setLoadingCore(true);
    setLoadError('');
    Promise.all([
      fetchCachedJson('/data/evidence/discovery/genes.json'),
      fetchCachedJson('/data/evidence/discovery/hpoGenes.json'),
      fetchCachedJson('/data/evidence/hpoTerms.json'),
      fetchCachedJson('/data/evidence/atlasIndex.json'),
    ])
      .then(([genes, hpoGenes, hpoTerms, atlasIndex]) => {
        if (!active) return;
        setGenesData(genes);
        setHpoGenesData(hpoGenes);
        setHpoTermsData(hpoTerms);
        setAtlasIndexData(atlasIndex);
        setLoadingCore(false);
      })
      .catch(err => {
        if (!active) return;
        setLoadError(err.message || 'Unable to load discovery datasets.');
        setLoadingCore(false);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setLoadingExpr(true);
    fetchCachedJson(`/data/evidence/discovery/expression_${query.atlas}.json`)
      .then(data => {
        if (!active) return;
        setExpressionData(data);
        setLoadingExpr(false);
      })
      .catch(() => {
        if (!active) return;
        setExpressionData(null);
        setLoadingExpr(false);
      });
    return () => { active = false; };
  }, [query.atlas]);

  useEffect(() => {
    let active = true;
    const entry = query.hpo ? atlasIndexData?.phenotypes?.[query.hpo] : null;
    const assocFile = query.atlas === 'CellWeaver_scBaseCount' ? entry?.scbasecountFile : entry?.file;
    if (!assocFile || !entry.atlases[query.atlas]) {
      setAssociations(null);
      return undefined;
    }
    fetchCachedJson(assocFile)
      .then(data => {
        if (!active) return;
        setAssociations(Array.isArray(data?.rows) ? data : null);
      })
      .catch(() => {
        if (!active) return;
        setAssociations(null);
      });
    return () => { active = false; };
  }, [query.hpo, query.atlas, atlasIndexData]);

  useEffect(() => {
    setPage(1);
  }, [
    query.hpo,
    query.atlas,
    query.cell,
    query.minPercentile,
    query.modalityId,
    query.aavCapacityBp,
    query.cassetteOverheadBp,
    query.variantClass,
    query.minStars,
    query.panelOnly,
    query.cargoFilter,
    query.dosageFilter,
    query.cellFilter,
    query.variantFilter,
    query.search,
  ]);

  const updateQuery = (updates, replace = false) => {
    const next = { ...query, ...updates };
    if (updates.atlas && updates.atlas !== query.atlas && !Object.hasOwn(updates, 'cell')) {
      next.cell = '';
    }
    setSearchParams(serializeDiscoveryParams(next), { replace });
  };

  const applyPreset = preset => {
    setSearchParams(serializeDiscoveryParams(preset.query));
  };

  const topCells = useMemo(
    () => getTopAssociatedCells(associationRows, query.atlas, 8),
    [associationRows, query.atlas],
  );

  const atlasCells = useMemo(() => expressionData?.cells || [], [expressionData]);

  const result = useMemo(() => {
    if (!genesData || !hpoGenesData) {
      return {
        query,
        modality: modalities[0],
        rows: [],
        counts: { universeGenes: 0, hpoMatchedGenes: 0, evaluated: 0, supported: 0, insufficient_evidence: 0, contradicted: 0 },
        clinvarScope: CLINVAR_SCOPE,
      };
    }
    return queryDiscovery({ genesData, hpoGenesData, expressionData, query });
  }, [genesData, hpoGenesData, expressionData, query]);

  const selectedRow = useMemo(() => {
    if (!query.gene) return null;
    const upper = query.gene.toUpperCase();
    return result.rows.find(r => r.gene.toUpperCase() === upper) || null;
  }, [query.gene, result.rows]);

  const totalPages = Math.max(1, Math.ceil(result.rows.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageRows = useMemo(
    () => result.rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [result.rows, safePage],
  );

  const hpoLabel = query.hpo ? (hpoTermsData?.terms?.[query.hpo]?.label || query.hpo) : null;

  const copyShareUrl = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopyStatus('Share URL copied.');
    } catch {
      setCopyStatus('Copy failed — copy the URL from your browser address bar.');
    }
    setTimeout(() => setCopyStatus(''), 3500);
  };

  const exportCsv = () => {
    const slug = (query.hpo || 'indexed-genes').replace(':', '_');
    downloadData(`discovery-${slug}-${query.modalityId}.csv`, discoveryToCsv(result.rows, query), 'text/csv;charset=utf-8');
  };

  const exportJson = () => {
    const slug = (query.hpo || 'indexed-genes').replace(':', '_');
    downloadData(`discovery-${slug}-${query.modalityId}.json`, discoveryToJson(result, genesData?.metadata?.counts || {}));
  };

  const activePresetId = useMemo(() => {
    const currentStr = serializeDiscoveryParams({ ...query, gene: '' }).toString();
    const match = DISCOVERY_PRESETS.find(p => serializeDiscoveryParams(p.query).toString() === currentStr);
    return match?.id || null;
  }, [query]);

  const atlasLabel = a => ({
    DescartesHuman: 'DescartesHuman (77 fetal cells)',
    HumanCellLandscape: 'HumanCellLandscape (124 fetal/adult cells)',
    CellWeaver_scBaseCount: 'CellWeaver scBaseCount (1,226 populations · 26.1M cells)',
  }[a] || a);

  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: '#7c3aed',
          colorLink: '#6d28d9',
          colorLinkHover: '#7c3aed',
          borderRadius: 10,
        },
      }}
    >
    <Layout className="disc-page">
      <CustomHeader activePageKey="discover" />
      <main className="disc-main">
        <Breadcrumb
          items={[
            { title: <Link to="/">Home</Link> },
            { title: 'Gene Discovery' },
          ]}
        />

        <section className="disc-card disc-card--hero">
          <div className="disc-hero">
            <div>
              <span className="disc-eyebrow">Phenotype and therapeutic target genes</span>
              <h1>Discovery Query Builder</h1>
              <p>
                Filter across {genesData ? genesData.metadata.counts.totalGenes.toLocaleString() : '5,200+'} HPO and therapeutic-target genes by phenotype, single-cell atlas specificity, ClinVar germline variant class, canonical CDS cargo budget, curated mechanism, and ClinGen dosage sensitivity.
              </p>
            </div>
            <div className="disc-hero-stats" aria-label="Dataset coverage">
              <div className="disc-stat-row">
                <strong>{genesData ? genesData.metadata.counts.totalGenes.toLocaleString() : '—'}</strong>
                <span>Indexed genes ({genesData?.metadata?.counts?.panelGenes || 103} curated panel)</span>
              </div>
              <div className="disc-stat-row">
                <strong>{hpoGenesData ? hpoGenesData.metadata.hpoCount.toLocaleString() : '—'}</strong>
                <span>Active clinical HPO terms</span>
              </div>
              <div className="disc-stat-row">
                <strong>{result.rows.length.toLocaleString()}</strong>
                <span>Matching genes in current query</span>
              </div>
            </div>
          </div>
          <details className="disc-disclosure">
            <summary>
              <span>Epistemic boundaries &amp; 3-state gate rules (gene-scoped ClinVar, lexicographic ranking)</span>
            </summary>
            <div className="disc-disclosure-body">
              <strong>Epistemic boundaries:</strong> Missing or uncurated evidence stays <strong>unknown</strong> (never promoted to supported or contradicted). ClinVar assertions are strictly gene-scoped (<span className="disc-mono">{CLINVAR_SCOPE}</span>); zero ClinVar LoF records never proves LoF cannot cause disease. Ordering is strictly lexicographic with no fabricated probabilities.
            </div>
          </details>
        </section>

        <section className="disc-card" aria-label="Quick discovery presets">
          <div className="disc-presets">
            <span className="disc-presets-label">Presets:</span>
            {DISCOVERY_PRESETS.map(preset => (
              <button
                key={preset.id}
                type="button"
                className={`disc-preset-btn${activePresetId === preset.id ? ' is-active' : ''}`}
                title={preset.description}
                onClick={() => applyPreset(preset)}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </section>

        <section className="disc-card" aria-label="Query controls">
          <div className="disc-controls-grid">
            <HpoPicker
              value={query.hpo}
              hpoTerms={hpoTermsData?.terms}
              onSelect={hpo => updateQuery({ hpo, gene: '' })}
            />

            <div className="disc-field">
              <label htmlFor="disc-modality">Modality family (22 families)</label>
              <select
                id="disc-modality"
                value={query.modalityId}
                onChange={e => updateQuery({ modalityId: e.target.value })}
              >
                {modalities.map(m => (
                  <option key={m.id} value={m.id}>{m.label}</option>
                ))}
              </select>
            </div>

            <div className="disc-field">
              <label htmlFor="disc-atlas">Single-cell atlas</label>
              <select
                id="disc-atlas"
                value={query.atlas}
                onChange={e => updateQuery({ atlas: e.target.value, cell: '' })}
              >
                {ATLASES.map(a => (
                  <option key={a} value={a}>
                    {atlasLabel(a)}
                  </option>
                ))}
              </select>
            </div>

            <div className="disc-field">
              <label htmlFor="disc-cell">Target cell type ({loadingExpr ? 'loading…' : `${atlasCells.length} cells`})</label>
              <select
                id="disc-cell"
                value={query.cell}
                onChange={e => updateQuery({ cell: e.target.value })}
              >
                <option value="">Any cell (cell gate unknown)</option>
                {atlasCells.map(cell => (
                  <option key={cell} value={cell}>{cell}</option>
                ))}
              </select>
            </div>

            <div className="disc-field">
              <label htmlFor="disc-min-pct">Min cell specificity percentile ({query.minPercentile}th)</label>
              <input
                id="disc-min-pct"
                type="number"
                min={0}
                max={100}
                step={5}
                value={query.minPercentile}
                onChange={e => updateQuery({ minPercentile: Number(e.target.value) || 0 })}
              />
            </div>

            <div className="disc-field">
              <label htmlFor="disc-vclass">ClinVar P/LP variant class (gene-scoped)</label>
              <select
                id="disc-vclass"
                value={query.variantClass}
                onChange={e => updateQuery({ variantClass: e.target.value })}
              >
                {Object.entries(VARIANT_CLASS_LABELS).map(([k, lbl]) => (
                  <option key={k} value={k}>{lbl}</option>
                ))}
              </select>
            </div>

            <div className="disc-field">
              <label htmlFor="disc-stars">ClinVar min review stars</label>
              <select
                id="disc-stars"
                value={query.minStars}
                onChange={e => updateQuery({ minStars: Number(e.target.value) })}
              >
                <option value={0}>Any review status (0+ stars)</option>
                <option value={1}>Criteria provided (1+ stars)</option>
                <option value={2}>Multiple submitters / expert panel (2+ stars)</option>
              </select>
            </div>

            <div className="disc-field">
              <label htmlFor="disc-search">Filter gene, NCBI ID, or OMIM/ORPHA</label>
              <input
                id="disc-search"
                type="search"
                value={query.search}
                placeholder="e.g. SCN1A, 6323, OMIM:607208"
                onChange={e => updateQuery({ search: e.target.value }, true)}
              />
            </div>

            <div className="disc-field">
              <label htmlFor="disc-aav-cap">AAV capacity (bp)</label>
              <input
                id="disc-aav-cap"
                type="number"
                min={500}
                max={50000}
                step={100}
                value={query.aavCapacityBp}
                onChange={e => updateQuery({ aavCapacityBp: Number(e.target.value) || 4700 })}
              />
            </div>

            <div className="disc-field">
              <label htmlFor="disc-overhead">Cassette overhead (bp)</label>
              <input
                id="disc-overhead"
                type="number"
                min={0}
                max={20000}
                step={100}
                value={query.cassetteOverheadBp}
                onChange={e => updateQuery({ cassetteOverheadBp: Math.max(0, Number(e.target.value) || 0) })}
              />
            </div>

            <div className="disc-field">
              <label htmlFor="disc-cargo-filter">Cargo gate filter</label>
              <select
                id="disc-cargo-filter"
                value={query.cargoFilter}
                onChange={e => updateQuery({ cargoFilter: e.target.value })}
              >
                <option value="all">All cargo states</option>
                <option value="supported">Supported (fits budget)</option>
                <option value="unknown">Unknown (missing CDS / non-AAV)</option>
                <option value="contradicted">Contradicted (exceeds budget)</option>
              </select>
            </div>

            <div className="disc-field">
              <label htmlFor="disc-dosage-filter">ClinGen dosage gate filter</label>
              <select
                id="disc-dosage-filter"
                value={query.dosageFilter}
                onChange={e => updateQuery({ dosageFilter: e.target.value })}
              >
                <option value="all">All dosage states</option>
                <option value="supported">Supported (score 40)</option>
                <option value="unknown">Unknown (0 / 1 / 2 / 30 / unassessed)</option>
                <option value="contradicted">Contradicted (score 3 risk)</option>
              </select>
            </div>
          </div>

          {!loadingExpr && !expressionData && (
            <div className="disc-notice disc-notice--atlas" role="status">
              <strong>{query.atlas} expression snapshot unavailable:</strong>{' '}
              The cell context is unknown. Other filters still use the available gene evidence.
            </div>
          )}

          {query.hpo && (
            <div className="disc-top-cells">
              <div className="disc-top-cells-head">
                <span>
                  Top positively associated <strong>{query.atlas}</strong> cells (<em>q</em> &lt; 0.05) for <strong>{query.hpo} · {hpoLabel}</strong>:
                </span>
                <Link to={buildExplorerHref('phenotype', query.hpo, {atlas:query.atlas, cell:query.cell || ''})}>View in phenotype explorer →</Link>
                {query.hpo === 'HP:0001638' && (
                  <button type="button" className="disc-small-btn" onClick={() => updateQuery({ hpo: 'HP:0005110' })}>
                    Switch to Atrial fibrillation (HP:0005110)
                  </button>
                )}
                {query.hpo === 'HP:0005110' && (
                  <button type="button" className="disc-small-btn" onClick={() => updateQuery({ hpo: 'HP:0001638' })}>
                    Switch to Cardiomyopathy (HP:0001638)
                  </button>
                )}
              </div>
              {topCells.length > 0 ? (
                <div className="disc-chip-row">
                  <button
                    type="button"
                    className={`disc-cell-chip${!query.cell ? ' is-selected' : ''}`}
                    onClick={() => updateQuery({ cell: '', cellFilter: 'all' })}
                  >
                    Any cell
                  </button>
                  {topCells.map(item => (
                    <button
                      key={item.cell}
                      type="button"
                      className={`disc-cell-chip${query.cell === item.cell ? ' is-selected' : ''}`}
                      onClick={() => updateQuery({ cell: item.cell })}
                    >
                      <span>{item.cell}</span>
                      <small>q={formatQ(item.q)}</small>
                    </button>
                  ))}
                </div>
              ) : (
                <p className="disc-meta-sub">{associationRows && atlasIndexData?.phenotypes?.[query.hpo]?.atlases[query.atlas]
                  ? 'No positive association at q < 0.05 in these rows.'
                  : 'Association rows unavailable for this phenotype and atlas.'}</p>
              )}
            </div>
          )}

          <div className="disc-subbar">
            <div className="disc-toggle-group">
              <label className="disc-checkbox">
                <input
                  type="checkbox"
                  checked={query.panelOnly}
                  onChange={e => updateQuery({ panelOnly: e.target.checked })}
                />
                <span>Curated 103-gene panel only</span>
              </label>
              <label className="disc-checkbox">
                <input
                  type="checkbox"
                  checked={query.cellFilter === 'supported'}
                  disabled={!query.cell}
                  onChange={e => updateQuery({ cellFilter: e.target.checked ? 'supported' : 'all' })}
                />
                <span>Require cell gate supported</span>
              </label>
              <label className="disc-checkbox">
                <input
                  type="checkbox"
                  checked={query.variantFilter === 'supported'}
                  onChange={e => updateQuery({ variantFilter: e.target.checked ? 'supported' : 'all' })}
                />
                <span>Require ClinVar P/LP match</span>
              </label>
            </div>
            <div className="disc-actions">
              <button type="button" className="disc-small-btn" onClick={copyShareUrl}>Copy Share URL</button>
              <button type="button" className="disc-small-btn" onClick={exportCsv} disabled={!result.rows.length}>Export CSV ↓</button>
              <button type="button" className="disc-small-btn" onClick={exportJson} disabled={!result.rows.length}>Export JSON ↓</button>
              <button type="button" className="disc-small-btn" onClick={() => setSearchParams(serializeDiscoveryParams(DEFAULT_DISCOVERY_QUERY))}>Reset</button>
              {copyStatus && <span className="disc-status-msg" role="status">{copyStatus}</span>}
            </div>
          </div>
        </section>

        <section className="disc-card" aria-label="Discovery results">
          {loadError ? (
            <div className="disc-notice" role="alert">Failed to load discovery snapshots: {loadError}</div>
          ) : loadingCore ? (
            <p role="status">Loading gene discovery index…</p>
          ) : (
            <>
              <div className="disc-results-head">
                <div>
                  <h2>
                    {result.rows.length.toLocaleString()} gene{result.rows.length === 1 ? '' : 's'}
                    {query.hpo ? ` · ${query.hpo} (${hpoLabel})` : ' · All indexed genes'}
                  </h2>
                  <p className="disc-meta-sub">
                    Modality: <strong>{result.modality.label}</strong> · Lexicographic order: fewest contradicted gates → most supported gates → cell percentile → ClinVar P/LP count → CDS length → gene symbol.
                  </p>
                </div>
                <div className="disc-summary-pills">
                  <span className="disc-pill disc-pill--supported">All 6 supported: {result.counts.supported}</span>
                  <span className="disc-pill disc-pill--unknown">Partial / unknown: {result.counts.insufficient_evidence}</span>
                  <span className="disc-pill disc-pill--contradicted">Contradicted gate: {result.counts.contradicted}</span>
                </div>
              </div>

              {result.rows.length === 0 ? (
                <p className="disc-meta-sub">No genes match the current combination of filters. Try relaxing a gate filter or clearing the search box.</p>
              ) : (
                <>
                  <div className="disc-table-wrap">
                    <table className="disc-table">
                      <thead>
                        <tr>
                          <th>Gene</th>
                          <th>6-Gate Ledger</th>
                          <th>Cell Context{query.cell ? ` (${query.cell})` : ''}</th>
                          <th>ClinVar P/LP (gene-scoped)</th>
                          <th>Canonical CDS</th>
                          <th>ClinGen HI / TS</th>
                          <th>gnomAD LOEUF</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {pageRows.map(row => (
                          <tr key={row.gene} className={selectedRow?.gene === row.gene ? 'is-selected' : undefined}>
                            <td>
                              <div className="disc-gene-cell">
                                <button
                                  type="button"
                                  className="disc-gene-btn"
                                  onClick={() => updateQuery({ gene: row.gene })}
                                >
                                  {row.gene}
                                </button>
                                <span className="disc-meta-sub">
                                  {row.ncbiGeneId ? `NCBI:${row.ncbiGeneId}` : 'ID unavailable'} · {row.diseases.length} disease{row.diseases.length === 1 ? '' : 's'}
                                </span>
                                {row.inPanel && <span className="disc-panel-tag">Curated panel</span>}
                              </div>
                            </td>
                            <td>
                              <div className="disc-gate-strip">
                                {[
                                  ['Pheno', row.gates.phenotypeGene],
                                  ['Cell', row.gates.cellContext],
                                  ['Var', row.gates.variantClass],
                                  ['Cargo', row.gates.cargo],
                                  ['Mech', row.gates.mechanism],
                                  ['Dosage', row.gates.dosageSafety],
                                ].map(([shortLbl, g]) => (
                                  <span key={shortLbl} className={gatePillClass(g)} title={`${g.label}: ${g.reason}`}>
                                    {shortLbl}: {gateShortStatus(g)}
                                  </span>
                                ))}
                              </div>
                            </td>
                            <td className="disc-num">
                              {row.gates.cellContext.percentile != null ? (
                                <>
                                  <strong>{row.gates.cellContext.percentile.toFixed(1)}th pct</strong>
                                  <div className="disc-meta-sub">spec {row.gates.cellContext.specificity.toFixed(4)}</div>
                                </>
                              ) : (
                                <span className="disc-meta-sub">{query.cell ? 'Absent in atlas' : 'Select cell'}</span>
                              )}
                            </td>
                            <td className="disc-num">
                              <strong>{row.gates.variantClass.matchedCount.toLocaleString()}</strong>
                              <div className="disc-meta-sub">
                                total P/LP {row.gates.variantClass.totalPlp.toLocaleString()} · VUS {row.gates.variantClass.totalVus.toLocaleString()}
                              </div>
                            </td>
                            <td className="disc-num">
                              {row.cdsBp != null ? (
                                <>
                                  <strong>{row.cdsBp.toLocaleString()} bp</strong>
                                  <div className="disc-meta-sub">
                                    {row.gates.cargo.appliesToModality && row.gates.cargo.headroomBp != null
                                      ? row.gates.cargo.headroomBp >= 0
                                        ? `+${row.gates.cargo.headroomBp.toLocaleString()} bp left`
                                        : `${row.gates.cargo.headroomBp.toLocaleString()} bp over`
                                      : (row.transcript || 'canonical')}
                                  </div>
                                </>
                              ) : (
                                <span className="disc-meta-sub">Unknown</span>
                              )}
                            </td>
                            <td className="disc-num">
                              <div>HI: <strong>{row.hiScore ?? '—'}</strong></div>
                              <div>TS: <strong>{row.tsScore ?? '—'}</strong></div>
                            </td>
                            <td className="disc-num">
                              {row.gnomad?.loeuf != null ? (
                                <>
                                  <strong>{row.gnomad.loeuf.toFixed(2)}</strong>
                                  <div className="disc-meta-sub">pLI {row.gnomad.pli != null ? row.gnomad.pli.toFixed(2) : '—'}</div>
                                </>
                              ) : (
                                <span className="disc-meta-sub">—</span>
                              )}
                            </td>
                            <td>
                              <button
                                type="button"
                                className="disc-small-btn"
                                onClick={() => updateQuery({ gene: row.gene })}
                              >
                                Ledger →
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="disc-mobile-list">
                    {pageRows.map(row => (
                      <article
                        key={row.gene}
                        className={`disc-mobile-card${selectedRow?.gene === row.gene ? ' is-selected' : ''}`}
                      >
                        <div className="disc-mobile-top">
                          <div>
                            <button
                              type="button"
                              className="disc-gene-btn"
                              onClick={() => updateQuery({ gene: row.gene })}
                            >
                              {row.gene}
                            </button>
                            <div className="disc-meta-sub">
                              {row.ncbiGeneId ? `NCBI:${row.ncbiGeneId}` : 'ID unavailable'} · {row.diseases.length} disease{row.diseases.length === 1 ? '' : 's'}
                            </div>
                          </div>
                          <button
                            type="button"
                            className="disc-small-btn"
                            onClick={() => updateQuery({ gene: row.gene })}
                          >
                            Ledger →
                          </button>
                        </div>
                        <div className="disc-gate-strip">
                          {[
                            ['Pheno', row.gates.phenotypeGene],
                            ['Cell', row.gates.cellContext],
                            ['Var', row.gates.variantClass],
                            ['Cargo', row.gates.cargo],
                            ['Mech', row.gates.mechanism],
                            ['Dosage', row.gates.dosageSafety],
                          ].map(([shortLbl, g]) => (
                            <span key={shortLbl} className={gatePillClass(g)}>
                              {shortLbl}: {gateShortStatus(g)}
                            </span>
                          ))}
                        </div>
                        <div className="disc-mobile-metrics">
                          <span>Cell: <strong>{row.gates.cellContext.percentile != null ? `${row.gates.cellContext.percentile.toFixed(1)}th pct` : '—'}</strong></span>
                          <span>ClinVar P/LP: <strong>{row.gates.variantClass.matchedCount.toLocaleString()}</strong></span>
                          <span>CDS: <strong>{row.cdsBp != null ? `${row.cdsBp.toLocaleString()} bp` : 'Unknown'}</strong></span>
                          <span>HI/TS: <strong>{row.hiScore ?? '—'} / {row.tsScore ?? '—'}</strong></span>
                        </div>
                      </article>
                    ))}
                  </div>

                  {totalPages > 1 && (
                    <div className="disc-pagination">
                      <span>
                        Showing {((safePage - 1) * PAGE_SIZE + 1).toLocaleString()}–{Math.min(safePage * PAGE_SIZE, result.rows.length).toLocaleString()} of {result.rows.length.toLocaleString()} genes
                      </span>
                      <div className="disc-actions">
                        <button
                          type="button"
                          className="disc-small-btn"
                          disabled={safePage <= 1}
                          onClick={() => setPage(p => Math.max(1, p - 1))}
                        >
                          ← Previous
                        </button>
                        <span>Page {safePage} / {totalPages}</span>
                        <button
                          type="button"
                          className="disc-small-btn"
                          disabled={safePage >= totalPages}
                          onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                        >
                          Next →
                        </button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </section>
      </main>

      <Drawer
        title={selectedRow ? `${selectedRow.gene} · Gate Ledger (${result.modality.label})` : 'Gate Ledger'}
        open={Boolean(selectedRow)}
        onClose={() => updateQuery({ gene: '' })}
        width={Math.min(560, typeof window !== 'undefined' ? window.innerWidth - 24 : 560)}
      >
        {selectedRow && (
          <div>
            <section className="disc-drawer-section">
              <h3>6-Gate Evaluation Ledger</h3>
              <div className="disc-ledger">
                {Object.values(selectedRow.gates).map(g => (
                  <div key={g.id} className="disc-ledger-row">
                    <div className="disc-ledger-row-head">
                      <strong>{g.label}</strong>
                      <span className={gatePillClass(g)}>{gateShortStatus(g)}</span>
                    </div>
                    <p>{g.reason}</p>
                  </div>
                ))}
              </div>
            </section>

            <section className="disc-drawer-section">
              <h3>Canonical CDS Cargo Budget</h3>
              <CargoBudgetBar cargo={selectedRow.gates.cargo} />
            </section>

            <section className="disc-drawer-section">
              <h3>ClinVar GRCh38 Germline Summary</h3>
              <p className="disc-meta-sub">
                Scope: <span className="disc-mono">{selectedRow.clinvarScope}</span>. Counts are gene-level germline assertions and are never assigned to the selected HPO phenotype.
              </p>
              <p style={{ marginTop: 6, fontSize: 13 }}>
                P/LP: <strong>{selectedRow.gates.variantClass.totalPlp.toLocaleString()}</strong>
                {' · '}VUS: <strong>{selectedRow.gates.variantClass.totalVus.toLocaleString()}</strong>
                {' · '}Conflicting: <strong>{selectedRow.gates.variantClass.totalConf.toLocaleString()}</strong>
              </p>
              <table className="disc-mini-table">
                <thead>
                  <tr>
                    <th>Variant class</th>
                    <th>P/LP (&gt;={query.minStars}★)</th>
                    <th>VUS (all)</th>
                  </tr>
                </thead>
                <tbody>
                  {getClinvarClassBreakdown(selectedRow.clinvar, query.minStars).map(item => (
                    <tr key={item.key}>
                      <td>{item.label}</td>
                      <td className="disc-num">{item.plp.toLocaleString()}</td>
                      <td className="disc-num">{item.vus.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {selectedRow.gates.variantClass.sampleVariationIds.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <div className="disc-meta-sub" style={{ marginBottom: 4 }}>Top sample ClinVar P/LP Variation IDs:</div>
                  <div className="disc-link-grid">
                    {selectedRow.gates.variantClass.sampleVariationIds.map(vid => (
                      <a
                        key={vid}
                        className="disc-ext-link disc-mono"
                        href={`https://www.ncbi.nlm.nih.gov/clinvar/variation/${encodeURIComponent(vid)}/`}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        VCV/ID {vid} ↗
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </section>

            <section className="disc-drawer-section">
              <h3>ClinGen Dosage &amp; gnomAD v4.1 Constraint</h3>
              <p className="disc-meta-sub" style={{ marginBottom: 8 }}>
                Constraint statistics are evolutionary context only and never establish variant mechanism or treatment direction.
              </p>
              <table className="disc-mini-table">
                <tbody>
                  <tr>
                    <th>ClinGen Haploinsufficiency (HI)</th>
                    <td>{dosageText(selectedRow.hiScore)}</td>
                  </tr>
                  <tr>
                    <th>ClinGen Triplosensitivity (TS)</th>
                    <td>{dosageText(selectedRow.tsScore)}</td>
                  </tr>
                  <tr>
                    <th>gnomAD v4.1 LOEUF</th>
                    <td>{selectedRow.gnomad?.loeuf != null ? selectedRow.gnomad.loeuf.toFixed(4) : 'Unavailable'}</td>
                  </tr>
                  <tr>
                    <th>gnomAD v4.1 pLI</th>
                    <td>{selectedRow.gnomad?.pli != null ? selectedRow.gnomad.pli.toFixed(4) : 'Unavailable'}</td>
                  </tr>
                  <tr>
                    <th>gnomAD v4.1 Missense Z</th>
                    <td>{selectedRow.gnomad?.misZ != null ? selectedRow.gnomad.misZ.toFixed(4) : 'Unavailable'}</td>
                  </tr>
                  <tr>
                    <th>HPO Disease IDs</th>
                    <td className="disc-mono">{selectedRow.diseases.length ? selectedRow.diseases.slice(0, 12).join(', ') + (selectedRow.diseases.length > 12 ? ` (+${selectedRow.diseases.length - 12} more)` : '') : 'None in HPO export'}</td>
                  </tr>
                </tbody>
              </table>
            </section>

            <section className="disc-drawer-section">
              <h3>Reciprocal Context-Preserving Links</h3>
              {!selectedRow.inPanel && (
                <p className="disc-meta-sub" style={{ marginBottom: 8 }}>
                  {selectedRow.gene} is outside the 103-gene curated Evidence Workbench panel; gene explorer and external NCBI/ClinVar links remain available below.
                </p>
              )}
              <div className="disc-link-grid">
                {buildReciprocalLinks(selectedRow, query).map(link => (
                  link.internal ? (
                    <Link key={link.label} className="disc-ext-link" to={link.to}>{link.label}</Link>
                  ) : (
                    <a
                      key={link.label}
                      className="disc-ext-link"
                      href={link.href}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {link.label}
                    </a>
                  )
                ))}
              </div>
            </section>
          </div>
        )}
      </Drawer>

      <CustomFooter />
    </Layout>
    </ConfigProvider>
  );
}
