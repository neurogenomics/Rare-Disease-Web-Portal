/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import CustomHeader from '../components/utilities/Header.jsx';
import CustomFooter from '../components/utilities/Footer.jsx';
import {
  ATLAS_OPTIONS,
  COHORT_OPTIONS,
  CIRCULARITY_OPTIONS,
  STRAT_DIMENSIONS,
  NULL_OPTIONS,
  humanLabel,
  parseBenchmarkParams,
  serializeBenchmarkParams,
  getCohortResult,
  getOverallStratum,
  getStratificationRows,
  getDrilldownSource,
  filterDrilldownRows,
  buildBenchmarkDeepLinks,
  formatPct,
  formatShift,
  formatPValue,
  formatOR,
  drilldownToCsv,
  buildBenchmarkExportJson,
} from '../lib/benchmarkModel.js';
import '../styles/benchmark.css';

const PAGE_SIZE = 25;

function triggerDownload(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function NullHistogramChart({ title, subtitle, observed, nullStats, nPerms }) {
  if (!observed || !nullStats || !nullStats.distribution) {
    return (
      <div className="bm-null-panel">
        <h3>{title}</h3>
        <p className="bm-null-subtitle">{subtitle}</p>
        <p className="bm-control-note">Fewer than 5 evaluated units in this partition; permutation null omitted.</p>
      </div>
    );
  }
  const dist = nullStats.distribution;
  const edges = dist.binEdges || [];
  const counts = dist.binCounts || [];
  const obsVal = observed.meanSpecificityPct;
  const nullMean = nullStats.nullMeanSpecificityPct;
  const minEdge = edges.length ? edges[0] : Math.min(obsVal, nullMean) - 0.05;
  const maxEdge = edges.length ? edges[edges.length - 1] : Math.max(obsVal, nullMean) + 0.05;
  const xMin = Math.min(minEdge, obsVal) - 0.015;
  const xMax = Math.max(maxEdge, obsVal) + 0.015;
  const span = Math.max(xMax - xMin, 0.02);
  const maxCount = Math.max(...counts, 1);

  const W = 440;
  const H = 175;
  const padL = 36;
  const padR = 16;
  const padT = 22;
  const padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const yScale = c => padT + plotH - (c / maxCount) * plotH;

  const q025X = xScale(dist.q025);
  const q975X = xScale(dist.q975);
  const nullX = xScale(nullMean);
  const obsX = xScale(obsVal);
  const ticks = [xMin + span * 0.1, xMin + span * 0.5, xMin + span * 0.9];

  return (
    <div className="bm-null-panel">
      <h3>{title}</h3>
      <p className="bm-null-subtitle">{subtitle}</p>
      <div className="bm-svg-wrap">
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" height="175" role="img" aria-label={`${title}: observed ${formatPct(obsVal)} vs null mean ${formatPct(nullMean)}`}>
          {/* 95% null interval shading */}
          <rect
            x={q025X}
            y={padT}
            width={Math.max(1, q975X - q025X)}
            height={plotH}
            fill="#e6f4ff"
            opacity="0.7"
          />
          {/* Permutation histogram bars */}
          {counts.map((c, i) => {
            const x0 = xScale(edges[i]);
            const x1 = xScale(edges[i + 1]);
            const y = yScale(c);
            return (
              <rect
                key={i}
                x={x0}
                y={y}
                width={Math.max(1, x1 - x0 - 1)}
                height={padT + plotH - y}
                fill="#8c9fb8"
                opacity="0.85"
              />
            );
          })}
          {/* Axis baseline */}
          <line x1={padL} y1={padT + plotH} x2={W - padR} y2={padT + plotH} stroke="#bfbfbf" strokeWidth="1" />
          {/* Null mean line */}
          <line x1={nullX} y1={padT} x2={nullX} y2={padT + plotH} stroke="#595959" strokeWidth="1.5" strokeDasharray="4 3" />
          <text x={Math.min(Math.max(nullX, padL + 28), W - padR - 28)} y={padT - 6} textAnchor="middle" fontSize="10" fill="#595959">
            Null {formatPct(nullMean)}
          </text>
          {/* Observed line */}
          <line x1={obsX} y1={padT - 2} x2={obsX} y2={padT + plotH} stroke={nullStats.meanShift >= 0 ? '#237804' : '#a8071a'} strokeWidth="2.5" />
          <text
            x={Math.min(Math.max(obsX, padL + 36), W - padR - 36)}
            y={padT + 11}
            textAnchor="middle"
            fontSize="10.5"
            fontWeight="700"
            fill={nullStats.meanShift >= 0 ? '#237804' : '#a8071a'}
          >
            Obs {formatPct(obsVal)}
          </text>
          {/* X-axis ticks */}
          {ticks.map((t, idx) => (
            <g key={idx}>
              <line x1={xScale(t)} y1={padT + plotH} x2={xScale(t)} y2={padT + plotH + 4} stroke="#8c8c8c" />
              <text x={xScale(t)} y={H - 10} textAnchor="middle" fontSize="10" fill="#595959">
                {formatPct(t)}
              </text>
            </g>
          ))}
        </svg>
      </div>
      <div className="bm-null-stats">
        <div>
          <span>Mean Shift Δ (95% CI)</span>
          <strong>
            {formatShift(nullStats.meanShift)} ({formatShift(nullStats.meanShiftCi95?.[0])} to {formatShift(nullStats.meanShiftCi95?.[1])})
          </strong>
        </div>
        <div>
          <span>Empirical Permutation p (enrich)</span>
          <strong>{formatPValue(nullStats.pEnrich, nPerms)}</strong>
        </div>
        <div>
          <span>Top-Cell Top-Decile OR (95% CI)</span>
          <strong>{formatOR(nullStats.topCellTopDecileOR, nullStats.topCellTopDecileORCi95)}</strong>
        </div>
        <div>
          <span>Set Top-Decile OR (p)</span>
          <strong>{formatOR(nullStats.setTopDecileOR)} (p={formatPValue(nullStats.setTopDecileP, nPerms)})</strong>
        </div>
      </div>
    </div>
  );
}

function StratificationForestPlot({ rows, nullKind }) {
  const plottable = rows.filter(r => r[nullKind] != null);
  if (!plottable.length) {
    return <p className="bm-control-note">No strata with ≥5 evaluated units to plot under this filter.</p>;
  }
  const allVals = [0];
  plottable.forEach(r => {
    const n = r[nullKind];
    allVals.push(n.meanShift);
    if (Array.isArray(n.meanShiftCi95)) {
      allVals.push(n.meanShiftCi95[0], n.meanShiftCi95[1]);
    }
  });
  const xMin = Math.min(...allVals, -0.05) - 0.02;
  const xMax = Math.max(...allVals, 0.05) + 0.02;
  const span = Math.max(xMax - xMin, 0.1);

  const rowH = 30;
  const padL = 195;
  const padR = 105;
  const padT = 18;
  const padB = 28;
  const W = 780;
  const H = padT + plottable.length * rowH + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const zeroX = xScale(0);
  const tickValues = [xMin + span * 0.1, 0, xMax - span * 0.1];

  return (
    <div className="bm-svg-wrap" style={{ marginBottom: 14 }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label="Stratified mean specificity percentile shift forest plot">
        {/* Zero reference line */}
        <line x1={zeroX} y1={padT - 6} x2={zeroX} y2={H - padB} stroke="#8c8c8c" strokeDasharray="4 3" strokeWidth="1.2" />
        {plottable.map((r, idx) => {
          const y = padT + idx * rowH + rowH / 2;
          const n = r[nullKind];
          const cx = xScale(n.meanShift);
          const loX = xScale(n.meanShiftCi95?.[0] ?? n.meanShift);
          const hiX = xScale(n.meanShiftCi95?.[1] ?? n.meanShift);
          const sig = n.qBh != null && n.qBh < 0.05;
          const color = n.meanShift >= 0 ? (sig ? '#237804' : '#52c41a') : (sig ? '#a8071a' : '#cf1322');
          return (
            <g key={r.key}>
              <text x={padL - 10} y={y + 4} textAnchor="end" fontSize="12" fill="#262626">
                {r.label.length > 26 ? `${r.label.slice(0, 25)}…` : r.label} (n={r.denominators.evaluatedUnits})
              </text>
              <line x1={loX} y1={y} x2={hiX} y2={y} stroke={color} strokeWidth="2" />
              <line x1={loX} y1={y - 4} x2={loX} y2={y + 4} stroke={color} strokeWidth="1.5" />
              <line x1={hiX} y1={y - 4} x2={hiX} y2={y + 4} stroke={color} strokeWidth="1.5" />
              <circle cx={cx} cy={y} r={sig ? 5 : 4} fill={color} />
              <text x={W - padR + 8} y={y + 4} fontSize="11.5" fill="#434343" fontWeight={sig ? '600' : '400'}>
                {formatShift(n.meanShift)} {sig ? '*' : ''}
              </text>
            </g>
          );
        })}
        <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#d9d9d9" />
        {tickValues.map((tv, i) => (
          <g key={i}>
            <line x1={xScale(tv)} y1={H - padB} x2={xScale(tv)} y2={H - padB + 4} stroke="#8c8c8c" />
            <text x={xScale(tv)} y={H - 8} textAnchor="middle" fontSize="10.5" fill="#595959">
              {formatShift(tv, 1)}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

function circularityBadgeClass(circ) {
  if (circ === 'non_circular') return 'bm-pill-tag is-blue';
  if (circ === 'circular_disease_gene') return 'bm-pill-tag is-purple';
  return 'bm-pill-tag';
}

function regulatoryBadgeClass(status) {
  if (status === 'Approved') return 'bm-pill-tag is-green';
  if (status === 'Withdrawn') return 'bm-pill-tag is-danger';
  return 'bm-pill-tag';
}

function stopBadgeClass(stop) {
  if (stop === 'Efficacy_Futility') return 'bm-pill-tag is-danger';
  if (stop === 'Safety_Toxicity') return 'bm-pill-tag is-warn';
  if (stop === 'Commercial_Recruitment') return 'bm-pill-tag';
  return 'bm-pill-tag';
}

export default function BenchmarkPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const state = useMemo(() => parseBenchmarkParams(searchParams), [searchParams]);

  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [copiedUrl, setCopiedUrl] = useState(false);

  useEffect(() => {
    document.title = 'Status-Blind Therapy Benchmark · Rare Disease Celltyping Portal';
    let cancelled = false;
    fetch('/data/evidence/therapyBenchmark.json')
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(json => {
        if (!cancelled) setData(json);
      })
      .catch(err => {
        if (!cancelled) setError(err.message || 'Unable to load benchmark snapshot');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const updateState = patch => {
    const next = { ...state, ...patch };
    if (patch.cohort && patch.cohort !== 'tier_a_curated' && next.stratDim === 'mechanismMode') {
      next.stratDim = 'regulatoryStatus';
    }
    if (!Object.hasOwn(patch, 'page')) {
      next.page = 1;
    }
    setSearchParams(serializeBenchmarkParams(next), { replace: true });
  };

  const cohortResult = useMemo(() => getCohortResult(data, state), [data, state]);
  const overall = useMemo(() => getOverallStratum(data, state), [data, state]);
  const stratRows = useMemo(() => getStratificationRows(data, state), [data, state]);
  const rawDrilldown = useMemo(() => getDrilldownSource(data, state.cohort), [data, state.cohort]);
  const filteredRows = useMemo(() => filterDrilldownRows(rawDrilldown, state), [rawDrilldown, state]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE));
  const safePage = Math.min(state.page, totalPages);
  const pageRows = useMemo(
    () => filteredRows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [filteredRows, safePage],
  );

  const handleCopyShareUrl = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopiedUrl(true);
      setTimeout(() => setCopiedUrl(false), 2000);
    } catch {
      setCopiedUrl(false);
    }
  };

  const handleExportCsv = () => {
    const csv = drilldownToCsv(filteredRows, state.atlas);
    triggerDownload(`therapy-benchmark-${state.cohort}-${state.atlas}-${state.circularity}.csv`, csv, 'text/csv;charset=utf-8');
  };

  const handleExportJson = () => {
    const obj = buildBenchmarkExportJson(data, state, filteredRows);
    triggerDownload(
      `therapy-benchmark-${state.cohort}-${state.atlas}-${state.circularity}.json`,
      JSON.stringify(obj, null, 2) + '\n',
      'application/json;charset=utf-8',
    );
  };

  const denom = overall?.denominators;
  const obs = overall?.observed;
  const hubNull = overall?.hubnessNull;
  const branchNull = overall?.branchSwapNull;
  const nPerms = overall?.nPermutations || 1000;
  const invariance = cohortResult?.statusBlindnessInvariance;
  const atlasSummary = data?.atlases?.[state.atlas]?.atlasSummary;

  // Denominator proportions for full-cohort bar (from overall.all when viewing all or selected partition)
  const fullDenom = cohortResult?.overall?.all?.denominators || denom;
  const denomTotal = Math.max(fullDenom?.totalUnits || 1, 1);

  return (
    <div className="bm-page">
      <CustomHeader activePageKey="benchmark" />
      <main className="bm-main">
        {/* Hero */}
        <section className="bm-hero">
          <div className="bm-hero-top">
            <div>
              <div className="bm-kicker">Empirical Validation · Preregistered Protocol</div>
              <h1>Status-Blind Therapy Benchmark</h1>
              <p>
                Evaluates whether cell types positively associated with an HPO clinical phenotype (<em>C<sub>t</sub></em>, <em>q</em> &lt; 0.05) show enriched expression specificity for therapeutic target genes tested for that phenotype—computed strictly status-blind, deduplicated to <code>(molecule, target, HPO)</code>, separated by circularity, and calibrated against 1,000 hubness-matched and within-HPO-branch permutations.
              </p>
            </div>
            <div className="bm-hero-actions">
              <button type="button" className="bm-btn" onClick={handleCopyShareUrl}>
                {copiedUrl ? 'Link copied ✓' : 'Copy share link'}
              </button>
              <button type="button" className="bm-btn" onClick={handleExportCsv} disabled={!data}>
                Export CSV ({filteredRows.length.toLocaleString()})
              </button>
              <button type="button" className="bm-btn is-primary" onClick={handleExportJson} disabled={!data}>
                Export JSON
              </button>
            </div>
          </div>
        </section>

        {/* Top-level Benchmark Tabs (including Phase 2 VUS Prior Validation Slot) */}
        <nav className="bm-page-tabs" role="tablist" aria-label="Benchmark modules">
          <button
            type="button"
            role="tab"
            aria-selected={state.tab === 'therapy'}
            className="bm-page-tab"
            onClick={() => updateState({ tab: 'therapy' })}
          >
            Status-Blind Therapy Benchmark
            <span className="bm-pill-tag is-green">Live · Issue #76</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={state.tab === 'vus-prior'}
            className="bm-page-tab"
            onClick={() => updateState({ tab: 'vus-prior' })}
          >
            Prospective Disease-Gene &amp; VUS Prior Validation
            <span className="bm-pill-tag is-blue">Phase 2 Slot</span>
          </button>
        </nav>

        {error && (
          <div className="bm-status-banner" role="alert">
            <strong>Unable to load benchmark data:</strong> {error}
          </div>
        )}

        {!data && !error && (
          <div className="bm-status-banner" role="status">
            Loading status-blind benchmark snapshot…
          </div>
        )}

        {/* TAB 2: Phase 2 Prospective Disease-Gene & VUS Prior Validation Slot */}
        {state.tab === 'vus-prior' && (
          <section className="bm-card" aria-label="Prospective Disease-Gene and VUS Prior Validation">
            <div className="bm-card-head">
              <div>
                <h2>Prospective Disease-Gene &amp; VUS Prior Validation</h2>
                <p>
                  Dedicated validation slot for integrating prospective disease-gene discovery and VUS cell-type prior evidence (<code>vus_prior_portal_summary.json</code>) across both <code>DescartesHuman</code> and <code>HumanCellLandscape</code>.
                </p>
              </div>
              <span className="bm-pill-tag is-blue">Phase 2 Integration Ready</span>
            </div>
            <p className="bm-control-note" style={{ marginBottom: 12 }}>
              This tab separates retrospective therapeutic-target alignment from prospective genetic discovery validation. Once the frozen Stage 1 VUS validation summary is landed in Phase 2, its within-gene shift curves, negative-control checks, and LOEUF-stratified results will mount directly into the three panels below.
            </p>
            <div className="bm-slot-grid">
              <div className="bm-slot-card">
                <h3>Design (a): Temporal HPO Hold-Out</h3>
                <p>
                  Freeze cut-offs <code>v2023-04-05 → v2026-12-09</code> and conservative post-<code>2024-07-10</code>, separating Class (i) entirely new genes to HPO (zero circularity), Class (ii) known genes linked to a new disease, and Class (iii) new phenotypes on known disease-gene pairs, stratified by gnomAD v4.1 LOEUF deciles.
                </p>
              </div>
              <div className="bm-slot-card">
                <h3>Design (b): GenCC Evidence-Tier Dose-Response</h3>
                <p>
                  Strictly excludes frozen HPO genes and tests the monotonic cell-specificity gradient across GenCC validity tiers: <em>Refuted / Disputed / No Known</em> (built-in negative control, expected ≈ 0) &lt; <em>Limited</em> (VUS-gene proxy) &lt; <em>Moderate</em> &lt; <em>Strong / Definitive</em>.
                </p>
              </div>
              <div className="bm-slot-card">
                <h3>Design (d): Expression-Unbiased Discovery Lists</h3>
                <p>
                  Tests statistically discovered gene sets from expression-unbiased rare-variant burden and de novo enrichment cohorts against HPO-matched <em>C<sub>t</sub></em> with hubness-matched and within-HPO-branch permutation nulls.
                </p>
              </div>
            </div>
          </section>
        )}

        {/* TAB 1: Status-Blind Therapy Benchmark */}
        {state.tab === 'therapy' && data && (
          <>
            {/* Explicit Disclosure of Prior Biased ttd_check.R Findings */}
            <details className="bm-disclosure" open>
              <summary>
                <span>
                  Methodological disclosure: Why this replaces the prior row-level <code>ttd_check.R</code> analysis (<code>docs/statistical-audit.md</code> #1–#3)
                </span>
                {invariance?.verified && (
                  <span className="bm-pill-tag is-green">
                    Programmatic Status-Blindness Invariance Verified ✓ ({invariance.testedUnits.toLocaleString()} units)
                  </span>
                )}
              </summary>
              <div className="bm-disclosure-grid">
                {(data.priorAuditDisclosure?.findings || []).map(item => (
                  <div className="bm-disclosure-item" key={item.id}>
                    <h3>{item.title}</h3>
                    <p>{item.summary}</p>
                    <p className="bm-fix">Correction: {item.correction}</p>
                  </div>
                ))}
              </div>
            </details>

            {/* Interactive Controls */}
            <section className="bm-controls" aria-label="Benchmark view controls">
              <div className="bm-control-group">
                <span className="bm-control-label">Single-Cell Atlas</span>
                <div className="bm-segmented" role="group" aria-label="Select atlas">
                  {ATLAS_OPTIONS.map(opt => (
                    <button
                      key={opt.id}
                      type="button"
                      className="bm-seg-btn"
                      aria-pressed={state.atlas === opt.id}
                      onClick={() => updateState({ atlas: opt.id })}
                    >
                      {opt.shortLabel}
                    </button>
                  ))}
                </div>
                {atlasSummary && (
                  <span className="bm-control-note">
                    {atlasSummary.genes.toLocaleString()} genes × {atlasSummary.cells} cell types · {atlasSummary.positiveHpos.toLocaleString()} HPOs with |C<sub>t</sub>| &gt; 0
                  </span>
                )}
              </div>

              <div className="bm-control-group">
                <span className="bm-control-label">Clinical Cohort</span>
                <div className="bm-segmented" role="group" aria-label="Select cohort">
                  {COHORT_OPTIONS.map(opt => (
                    <button
                      key={opt.id}
                      type="button"
                      className="bm-seg-btn"
                      aria-pressed={state.cohort === opt.id}
                      onClick={() => updateState({ cohort: opt.id })}
                    >
                      {opt.shortLabel}
                    </button>
                  ))}
                </div>
                <span className="bm-control-note">
                  {COHORT_OPTIONS.find(c => c.id === state.cohort)?.description}
                </span>
              </div>

              <div className="bm-control-group">
                <span className="bm-control-label">Circularity Partition</span>
                <div className="bm-segmented" role="group" aria-label="Select circularity partition">
                  {CIRCULARITY_OPTIONS.map(opt => (
                    <button
                      key={opt.id}
                      type="button"
                      className="bm-seg-btn"
                      aria-pressed={state.circularity === opt.id}
                      onClick={() => updateState({ circularity: opt.id })}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
                <span className="bm-control-note">
                  {CIRCULARITY_OPTIONS.find(c => c.id === state.circularity)?.description}
                </span>
              </div>
            </section>

            {/* Denominator Accounting Bar */}
            {fullDenom && (
              <section className="bm-denom-card" aria-label="Full cohort denominator accounting">
                <div className="bm-denom-header">
                  <strong>
                    Full Cohort Denominator ({state.atlas} · {COHORT_OPTIONS.find(c => c.id === state.cohort)?.shortLabel}): {fullDenom.totalUnits.toLocaleString()} deduplicated <code>(molecule, target, HPO)</code> units
                  </strong>
                  <span>
                    Active partition ({humanLabel(state.circularity)}): <strong>{denom?.evaluatedUnits?.toLocaleString() || 0}</strong> evaluated / {denom?.totalUnits?.toLocaleString() || 0} in partition
                  </span>
                </div>
                <div className="bm-denom-bar" role="img" aria-label="Circularity and coverage breakdown bar">
                  <div
                    style={{
                      width: `${((fullDenom.circularityCounts?.non_circular || 0) / denomTotal) * 100}%`,
                      background: '#1677ff',
                    }}
                    title={`Non-Circular: ${fullDenom.circularityCounts?.non_circular}`}
                  />
                  <div
                    style={{
                      width: `${((fullDenom.circularityCounts?.circular_disease_gene || 0) / denomTotal) * 100}%`,
                      background: '#722ed1',
                    }}
                    title={`Circular Disease Gene: ${fullDenom.circularityCounts?.circular_disease_gene}`}
                  />
                  <div
                    style={{
                      width: `${((fullDenom.circularityCounts?.unmatched_target || 0) / denomTotal) * 100}%`,
                      background: '#bfbfbf',
                    }}
                    title={`Unmatched Target: ${fullDenom.circularityCounts?.unmatched_target}`}
                  />
                </div>
                <div className="bm-denom-legend">
                  <span><i className="bm-dot" style={{ background: '#1677ff' }} />Non-Circular: {(fullDenom.circularityCounts?.non_circular || 0).toLocaleString()}</span>
                  <span><i className="bm-dot" style={{ background: '#722ed1' }} />Circular Disease Gene: {(fullDenom.circularityCounts?.circular_disease_gene || 0).toLocaleString()}</span>
                  <span><i className="bm-dot" style={{ background: '#bfbfbf' }} />Unmatched Target (absent from atlas): {(fullDenom.circularityCounts?.unmatched_target || 0).toLocaleString()}</span>
                  <span>In-atlas with no significant positive cells (|C<sub>t</sub>|=0): {(fullDenom.noSignificantCellsUnits || 0).toLocaleString()}</span>
                  {state.cohort === 'tier_a_curated' && (
                    <span>
                      Tier A curated scope: {data.cohortAccounting?.tier_a_curated?.curatedAssessments} assessments · {data.cohortAccounting?.tier_a_curated?.scopedEndpointResults} scoped results ({data.cohortAccounting?.tier_a_curated?.assessmentsWithoutGeneTarget} non-gene-target interventions tracked separately)
                    </span>
                  )}
                </div>
              </section>
            )}

            {/* Primary KPI Cards */}
            <section className="bm-kpi-grid" aria-label="Primary benchmark metrics">
              <div className="bm-kpi">
                <span className="bm-kpi-label">Evaluated Units</span>
                <span className="bm-kpi-val">{denom?.evaluatedUnits?.toLocaleString() || 0}</span>
                <span className="bm-kpi-sub">
                  {denom?.uniqueMolecules?.toLocaleString() || 0} molecules · {denom?.uniqueTargets?.toLocaleString() || 0} targets · {denom?.uniqueHpos?.toLocaleString() || 0} HPOs
                </span>
              </div>
              <div className="bm-kpi">
                <span className="bm-kpi-label">Observed Mean Specificity</span>
                <span className="bm-kpi-val">{formatPct(obs?.meanSpecificityPct)}</span>
                <span className="bm-kpi-sub">
                  Gene-clustered 95% CI: {formatPct(obs?.meanSpecificityCi95?.[0])} – {formatPct(obs?.meanSpecificityCi95?.[1])} (uniform baseline 50.0%)
                </span>
              </div>
              <div className="bm-kpi">
                <span className="bm-kpi-label">Shift vs Hubness Null (Δ)</span>
                <span className={`bm-kpi-val ${hubNull ? (hubNull.meanShift >= 0 ? 'is-pos' : 'is-neg') : ''}`}>
                  {formatShift(hubNull?.meanShift)}
                </span>
                <span className="bm-kpi-sub">
                  p = {formatPValue(hubNull?.pEnrich, nPerms)} · Top-10% OR {formatOR(hubNull?.topCellTopDecileOR, hubNull?.topCellTopDecileORCi95)}
                </span>
              </div>
              <div className="bm-kpi">
                <span className="bm-kpi-label">Shift vs HPO-Branch Null (Δ)</span>
                <span className={`bm-kpi-val ${branchNull ? (branchNull.meanShift >= 0 ? 'is-pos' : 'is-neg') : ''}`}>
                  {formatShift(branchNull?.meanShift)}
                </span>
                <span className="bm-kpi-sub">
                  p = {formatPValue(branchNull?.pEnrich, nPerms)} · Top-10% OR {formatOR(branchNull?.topCellTopDecileOR, branchNull?.topCellTopDecileORCi95)}
                </span>
              </div>
            </section>

            {/* Permutation Null Distribution Plots */}
            <section className="bm-card" aria-label="Matched permutation null distributions">
              <div className="bm-card-head">
                <div>
                  <h2>Matched Permutation Null Distributions ({nPerms.toLocaleString()} replicates)</h2>
                  <p>
                    Observed mean within-gene target specificity percentile in <em>C<sub>t</sub></em> compared against (a) hubness-matched random cell sets of exact size |<em>C<sub>t</sub></em>| and (b) within-HPO-branch label swaps preserving organ-system structure and HPO clustering.
                  </p>
                </div>
                <span className="bm-pill-tag">{state.atlas} · {humanLabel(state.circularity)}</span>
              </div>
              <div className="bm-null-grid">
                <NullHistogramChart
                  title="Null (a): Hubness-Matched Random Cell Sets"
                  subtitle="Exact cell-set size |C_t| matched on cell-type hubness quintiles (seed 20261215)."
                  observed={obs}
                  nullStats={hubNull}
                  nPerms={nPerms}
                />
                <NullHistogramChart
                  title="Null (b): Within-HPO-Branch Label Swap"
                  subtitle="HPO terms permuted within their top-level HP:0000118 organ-system branch (seed 20261216)."
                  observed={obs}
                  nullStats={branchNull}
                  nPerms={nPerms}
                />
              </div>
            </section>

            {/* Stratified Outcome / Phase / Stop-Reason / Endpoint Analysis */}
            <section className="bm-card" aria-label="Stratified clinical outcome analysis">
              <div className="bm-card-head">
                <div>
                  <h2>Stratified Analysis by Separate Clinical Outcome Dimensions</h2>
                  <p>
                    Regulatory status, clinical phase, trial status, stop reason category, endpoint outcome, and mapping level are kept strictly separate—never collapsed into a binary failed/nonfailed label.
                  </p>
                </div>
                <div className="bm-segmented" role="group" aria-label="Select null model for forest plot">
                  {NULL_OPTIONS.map(opt => (
                    <button
                      key={opt.id}
                      type="button"
                      className="bm-seg-btn"
                      aria-pressed={state.nullKind === opt.id}
                      onClick={() => updateState({ nullKind: opt.id })}
                    >
                      {opt.id === 'hubnessNull' ? 'Hubness Null' : 'HPO-Branch Null'}
                    </button>
                  ))}
                </div>
              </div>

              <div className="bm-dim-tabs" role="group" aria-label="Select stratification dimension">
                {STRAT_DIMENSIONS.filter(d => !d.tierAOnly || state.cohort === 'tier_a_curated').map(dim => (
                  <button
                    key={dim.id}
                    type="button"
                    className="bm-dim-btn"
                    aria-pressed={state.stratDim === dim.id}
                    onClick={() => updateState({ stratDim: dim.id })}
                  >
                    {dim.label}
                  </button>
                ))}
              </div>

              <StratificationForestPlot rows={stratRows} nullKind={state.nullKind} />

              <div className="bm-table-wrap">
                <table className="bm-table">
                  <thead>
                    <tr>
                      <th>Stratum</th>
                      <th className="num">Eval / Total</th>
                      <th className="num">Mean Spec. %</th>
                      <th className="num">Δ Hubness (95% CI)</th>
                      <th className="num">p / q<sub>BH</sub> (Hub)</th>
                      <th className="num">Δ Branch</th>
                      <th className="num">p / q<sub>BH</sub> (Branch)</th>
                      <th className="num">Top-Cell Top-10% OR (95% CI)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stratRows.map(row => {
                      const o = row.observed;
                      const hn = row.hubnessNull;
                      const bn = row.branchSwapNull;
                      const activeNull = row[state.nullKind] || hn;
                      return (
                        <tr key={row.key}>
                          <td><strong>{row.label}</strong></td>
                          <td className="num">
                            {row.denominators.evaluatedUnits.toLocaleString()} / {row.denominators.totalUnits.toLocaleString()}
                          </td>
                          <td className="num">{formatPct(o?.meanSpecificityPct)}</td>
                          <td className="num">
                            {hn
                              ? `${formatShift(hn.meanShift)} (${formatShift(hn.meanShiftCi95?.[0], 1)}..${formatShift(hn.meanShiftCi95?.[1], 1)})`
                              : 'N < 5'}
                          </td>
                          <td className="num">
                            {hn ? `${formatPValue(hn.pEnrich, nPerms)} / ${formatPValue(hn.qBh, nPerms)}` : '—'}
                          </td>
                          <td className="num">{bn ? formatShift(bn.meanShift) : 'N < 5'}</td>
                          <td className="num">
                            {bn ? `${formatPValue(bn.pEnrich, nPerms)} / ${formatPValue(bn.qBh, nPerms)}` : '—'}
                          </td>
                          <td className="num">
                            {activeNull ? formatOR(activeNull.topCellTopDecileOR, activeNull.topCellTopDecileORCi95) : '—'}
                          </td>
                        </tr>
                      );
                    })}
                    {!stratRows.length && (
                      <tr>
                        <td colSpan={8}>No stratified records in this selection.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              {state.cohort !== 'tier_a_curated' && state.stratDim === 'endpointOutcome' && (
                <p className="bm-control-note" style={{ marginTop: 10 }}>
                  Note: Open Targets clinical precedence does not contain adjudicated clinical endpoint measurements, so all Tier B units explicitly report <code>endpointOutcome = Unknown</code> (Audit Finding #2). Switch to <strong>Tier A Curated</strong> to inspect adjudicated <em>Positive / Surrogate / Null / Harmful</em> endpoint strata.
                </p>
              )}
            </section>

            {/* Filterable Drill-Down Table with Deep Links */}
            <section className="bm-card" aria-label="Unit-level drill-down table">
              <div className="bm-card-head">
                <div>
                  <h2>
                    Unit-Level Drill-Down ({filteredRows.length.toLocaleString()} matching {state.cohort === 'tier_a_curated' ? 'Tier A' : 'Tier B-Direct'} units)
                  </h2>
                  <p>
                    Every row is a deduplicated <code>(molecule, target, HPO)</code> unit with portal deep links to the gene, HPO phenotype, top predicted cell type, and curated evidence assessment.
                    {state.cohort === 'tier_b_expanded' && ' (Showing Tier B-Direct drill-down rows for interactive browsing; Tier B-Expanded summary stats above reflect all expanded units.)'}
                    {state.cohort !== 'tier_a_curated' && data.drilldown?.tier_b_direct_truncated && (
                      ` Showing ${data.drilldown.tier_b_direct.length.toLocaleString()} prioritized units of ${data.drilldown.tier_b_direct_total.toLocaleString()} total Tier B-Direct units in the compact browser bundle.`
                    )}
                  </p>
                </div>
              </div>

              <div className="bm-filter-bar">
                <input
                  type="search"
                  placeholder="Search molecule, target gene, HPO ID/term, disease, or cell…"
                  value={state.q}
                  onChange={e => updateState({ q: e.target.value })}
                  aria-label="Search benchmark units"
                />
                <select value={state.reg} onChange={e => updateState({ reg: e.target.value })} aria-label="Filter by regulatory status">
                  <option value="all">Regulatory: All</option>
                  <option value="Approved">Approved</option>
                  <option value="Investigational">Investigational</option>
                  <option value="Withdrawn">Withdrawn</option>
                </select>
                <select value={state.stop} onChange={e => updateState({ stop: e.target.value })} aria-label="Filter by stop reason">
                  <option value="all">Stop Reason: All</option>
                  <option value="Efficacy_Futility">Efficacy / Futility</option>
                  <option value="Safety_Toxicity">Safety / Toxicity</option>
                  <option value="Commercial_Recruitment">Commercial / Recruitment</option>
                  <option value="Unknown">Unknown (Stopped)</option>
                  <option value="Not_Stopped">Not Stopped</option>
                </select>
                <select value={state.endpoint} onChange={e => updateState({ endpoint: e.target.value })} aria-label="Filter by endpoint outcome">
                  <option value="all">Endpoint Outcome: All</option>
                  <option value="Positive">Positive</option>
                  <option value="Surrogate">Surrogate</option>
                  <option value="Null">Null</option>
                  <option value="Harmful">Harmful</option>
                  <option value="Unknown">Unknown</option>
                </select>
                <select value={state.sortBy} onChange={e => updateState({ sortBy: e.target.value })} aria-label="Sort drill-down rows">
                  <option value="meanSpecificityPct">Sort: Mean Specificity %</option>
                  <option value="topCellSpecificityPct">Sort: Top-Cell Specificity %</option>
                  <option value="topCellQ">Sort: Top-Cell q-value</option>
                  <option value="trialCount">Sort: Trial Count</option>
                  <option value="moleculeName">Sort: Molecule</option>
                  <option value="targetGene">Sort: Target Gene</option>
                </select>
                <button
                  type="button"
                  className="bm-btn"
                  onClick={() => updateState({ sortDir: state.sortDir === 'desc' ? 'asc' : 'desc' })}
                  aria-label="Toggle sort direction"
                >
                  {state.sortDir === 'desc' ? '↓ Desc' : '↑ Asc'}
                </button>
                <label className="bm-check-label">
                  <input
                    type="checkbox"
                    checked={state.evalOnly}
                    onChange={e => updateState({ evalOnly: e.target.checked })}
                  />
                  Evaluated only
                </label>
              </div>

              <div className="bm-table-wrap">
                <table className="bm-table">
                  <thead>
                    <tr>
                      <th>Molecule / Intervention</th>
                      <th>Target</th>
                      <th>HPO Phenotype</th>
                      <th>Circularity &amp; Mapping</th>
                      <th>Outcome Fields (Separate)</th>
                      <th>Top Predicted Cell ({state.atlas})</th>
                      <th className="num">Mean Spec. in C<sub>t</sub></th>
                      <th className="num">Top-Cell Spec.</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pageRows.map(row => {
                      const a = row.atlases?.[state.atlas] || {};
                      const links = buildBenchmarkDeepLinks(row, state.atlas);
                      return (
                        <tr key={row.id}>
                          <td>
                            {links.therapyHref ? (
                              <Link to={links.therapyHref}>{row.moleculeName}</Link>
                            ) : (
                              <strong>{row.moleculeName}</strong>
                            )}
                            <div className="bm-control-note">
                              {row.moleculeId} · {row.drugType}
                              {row.mechanismMode && row.mechanismMode !== 'direct_target' && (
                                <> · <span className="bm-pill-tag is-warn">{humanLabel(row.mechanismMode)}</span></>
                              )}
                            </div>
                          </td>
                          <td>
                            {links.geneHref ? <Link to={links.geneHref}>{row.targetGene}</Link> : row.targetGene}
                            {row.diseaseGenes?.length > 0 && !row.diseaseGenes.includes(row.targetGene) && (
                              <div className="bm-control-note">Disease gene: {row.diseaseGenes.join(', ')}</div>
                            )}
                          </td>
                          <td>
                            {links.phenotypeHref ? (
                              <Link to={links.phenotypeHref}>{row.hpoLabel}</Link>
                            ) : (
                              row.hpoLabel
                            )}
                            <div className="bm-control-note">
                              <code>{row.hpoId}</code> · {row.hpoBranchLabel}
                            </div>
                          </td>
                          <td>
                            <span className={circularityBadgeClass(a.circularityClass)}>
                              {humanLabel(a.circularityClass)}
                            </span>
                            <div className="bm-control-note" style={{ marginTop: 4 }}>
                              {humanLabel(row.mappingLevel)}
                            </div>
                          </td>
                          <td>
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                              <span className={regulatoryBadgeClass(row.regulatoryStatus)}>{row.regulatoryStatus}</span>
                              <span className="bm-pill-tag">{row.maxPhase}</span>
                              {row.stopReasonCategory !== 'Not_Stopped' && (
                                <span className={stopBadgeClass(row.stopReasonCategory)}>
                                  Stop: {humanLabel(row.stopReasonCategory)}
                                </span>
                              )}
                              {row.endpointOutcome !== 'Unknown' && (
                                <span className={row.endpointOutcome === 'Positive' ? 'bm-pill-tag is-green' : row.endpointOutcome === 'Harmful' ? 'bm-pill-tag is-danger' : 'bm-pill-tag is-warn'}>
                                  Endpoint: {row.endpointOutcome}
                                </span>
                              )}
                            </div>
                            <div className="bm-control-note" style={{ marginTop: 4 }}>
                              Trial status: {row.trialStatus} · {row.reportCount} report{row.reportCount === 1 ? '' : 's'}
                              {links.nctHrefs.length > 0 && (
                                <> · {links.nctHrefs.map((n, i) => (
                                  <span key={n.id}>
                                    {i > 0 ? ', ' : ''}
                                    <a href={n.href} target="_blank" rel="noreferrer">{n.id}</a>
                                  </span>
                                ))}</>
                              )}
                            </div>
                          </td>
                          <td>
                            {a.topCell ? (
                              <>
                                {links.cellHref ? <Link to={links.cellHref}>{a.topCell}</Link> : a.topCell}
                                <div className="bm-control-note">
                                  |C<sub>t</sub>| = {a.positiveCellCount} · q = {a.topCellQ != null ? Number(a.topCellQ).toExponential(2) : '—'}
                                </div>
                              </>
                            ) : (
                              <span className="bm-control-note">No significant positive cells</span>
                            )}
                          </td>
                          <td className="num">
                            <strong>{formatPct(a.meanSpecificityPct)}</strong>
                          </td>
                          <td className="num">
                            {formatPct(a.topCellSpecificityPct)}
                            {a.topCellTopDecile === true && (
                              <div><span className="bm-pill-tag is-green">Top 10%</span></div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                    {!pageRows.length && (
                      <tr>
                        <td colSpan={8}>No units match the current filters.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              <div className="bm-pagination">
                <span>
                  Page {safePage} of {totalPages} ({filteredRows.length.toLocaleString()} units)
                </span>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    type="button"
                    className="bm-btn"
                    disabled={safePage <= 1}
                    onClick={() => updateState({ page: safePage - 1 })}
                  >
                    ← Previous
                  </button>
                  <button
                    type="button"
                    className="bm-btn"
                    disabled={safePage >= totalPages}
                    onClick={() => updateState({ page: safePage + 1 })}
                  >
                    Next →
                  </button>
                </div>
              </div>
            </section>

            {/* Provenance & Scope Card */}
            <section className="bm-card" aria-label="Provenance and interpretation">
              <div className="bm-card-head">
                <div>
                  <h2>Provenance &amp; Interpretation Scope</h2>
                  <p>{data.metadata?.interpretation}</p>
                </div>
              </div>
              <div className="bm-provenance">
                <span>Protocol: <code>{data.protocolDoc}</code></span>
                <span>Snapshot SHA-256: <code>{data.metadata?.contentSha256?.slice(0, 16)}…</code></span>
                <span>HPO release: <code>{data.provenance?.hpoVersion}</code></span>
                <span>Open Targets: <code>{data.cohortAccounting?.tier_b_opentargets?.openTargetsRelease}</code></span>
                <span>Seeds: <code>hub={data.parameters?.seeds?.hubnessNull}</code>, <code>branch={data.parameters?.seeds?.branchSwapNull}</code></span>
              </div>
            </section>
          </>
        )}
      </main>
      <CustomFooter />
    </div>
  );
}
