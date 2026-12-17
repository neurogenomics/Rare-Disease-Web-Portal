/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ConfigProvider } from 'antd';
import CustomHeader from '../components/utilities/Header.jsx';
import CustomFooter from '../components/utilities/Footer.jsx';
import {
  ATLAS_OPTIONS,
  COHORT_OPTIONS,
  CIRCULARITY_OPTIONS,
  STRAT_DIMENSIONS,
  NULL_OPTIONS,
  VUS_CUTOFF_OPTIONS,
  VUS_GENCC_EXCL_OPTIONS,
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
  getVusDesignARows,
  getVusLoeufQuartileRows,
  getVusDesignBData,
  getVusDesignDRows,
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
            fill="#ede9fe"
            opacity="0.85"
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
                fill="#8b5cf6"
                opacity="0.62"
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

function VusShiftForestPlot({ items, ariaLabel }) {
  const plottable = (items || []).filter(item => item?.shift != null && Number.isFinite(Number(item.shift)));
  if (!plottable.length) {
    return <p className="bm-control-note">No plottable strata available for this selection.</p>;
  }
  const allVals = [0];
  plottable.forEach(item => {
    allVals.push(item.shift);
    if (Array.isArray(item.ci95) && item.ci95.length === 2) {
      if (Number.isFinite(item.ci95[0])) allVals.push(item.ci95[0]);
      if (Number.isFinite(item.ci95[1])) allVals.push(item.ci95[1]);
    }
  });
  const xMin = Math.min(...allVals, -0.04) - 0.015;
  const xMax = Math.max(...allVals, 0.06) + 0.015;
  const span = Math.max(xMax - xMin, 0.08);

  const rowH = 32;
  const padL = 225;
  const padR = 115;
  const padT = 16;
  const padB = 28;
  const W = 780;
  const H = padT + plottable.length * rowH + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const zeroX = xScale(0);
  const tickValues = [xMin + span * 0.1, 0, xMax - span * 0.1];

  return (
    <div className="bm-svg-wrap" style={{ marginBottom: 14 }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label={ariaLabel}>
        <line x1={zeroX} y1={padT - 6} x2={zeroX} y2={H - padB} stroke="#8c8c8c" strokeDasharray="4 3" strokeWidth="1.2" />
        {plottable.map((item, idx) => {
          const y = padT + idx * rowH + rowH / 2;
          const cx = xScale(item.shift);
          const loX = xScale(item.ci95?.[0] ?? item.shift);
          const hiX = xScale(item.ci95?.[1] ?? item.shift);
          const sig = item.p1s != null && item.p1s < 0.05;
          const color = item.isNegativeControl
            ? '#8c8c8c'
            : item.shift >= 0
              ? (sig ? '#237804' : '#52c41a')
              : '#cf1322';
          const shortLbl = item.label.length > 30 ? `${item.label.slice(0, 29)}…` : item.label;
          return (
            <g key={item.id}>
              {item.isNegativeControl && (
                <rect x={padL} y={y - rowH / 2 + 2} width={plotW} height={rowH - 4} fill="#fffbe6" opacity="0.7" />
              )}
              <text x={padL - 10} y={y + 4} textAnchor="end" fontSize="12" fill="#262626" fontWeight={item.isNegativeControl ? '600' : '400'}>
                {shortLbl} (n={item.n})
              </text>
              <line x1={loX} y1={y} x2={hiX} y2={y} stroke={color} strokeWidth="2" />
              <line x1={loX} y1={y - 4} x2={loX} y2={y + 4} stroke={color} strokeWidth="1.5" />
              <line x1={hiX} y1={y - 4} x2={hiX} y2={y + 4} stroke={color} strokeWidth="1.5" />
              <circle cx={cx} cy={y} r={sig ? 5 : 4} fill={color} />
              <text x={W - padR + 8} y={y + 4} fontSize="11.5" fill="#434343" fontWeight={sig ? '600' : '400'}>
                {formatShift(item.shift)} {sig ? '*' : ''}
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

function VusPriorPanel({ vusData, vusError, atlas, onAtlasChange, cutoffId, onCutoffChange, genccExclId, onGenccExclChange }) {
  const [vusNullMode, setVusNullMode] = useState('hub');
  const isScbc = atlas === 'CellWeaver_scBaseCount';
  const effectiveNullMode = vusNullMode;

  if (vusError) {
    return (
      <div className="bm-status-banner" role="alert">
        <strong>Unable to load prospective VUS prior validation summary:</strong> {vusError}
      </div>
    );
  }
  if (!vusData) {
    return (
      <div className="bm-status-banner" role="status">
        Loading prospective disease-gene &amp; VUS prior validation summary…
      </div>
    );
  }

  const atlasMeta = vusData.designA_temporalHoldout?.[atlas];
  const designARows = getVusDesignARows(vusData, atlas, cutoffId);
  const loeufRows = getVusLoeufQuartileRows(vusData, atlas, cutoffId);
  const designB = getVusDesignBData(vusData, atlas, genccExclId);
  const designDRows = getVusDesignDRows(vusData, atlas);

  const classI = designARows.find(r => r.key === 'class_i_new_genes')?.stats;
  const negCtrl = designB.tiers.find(t => t.key === 'negative_control')?.stats;
  const limitedTier = designB.tiers.find(t => t.key === 'limited_vus_proxy')?.stats;
  const strongTier = designB.tiers.find(t => t.key === 'strong_definitive')?.stats;
  const doseTests = designB.doseResponseTests;
  const ciprianiStrict = designDRows.find(r => r.cohort === 'cipriani_2025_geneburdenrd' && r.subset === 'triaged_unseen_strict')?.stats;
  const nPerms = vusData.statisticalMethod?.freezeProvenance?.n_perms || 1000;
  const freeze = vusData.statisticalMethod?.freezeProvenance || {};

  const pickShift = stats => (
    effectiveNullMode === 'branch' && stats?.withinBranchNull
      ? {
          shift: stats.withinBranchNull.shiftGeneBranch,
          ci95: stats.withinBranchNull.shiftGeneBranchCi95,
          p1s: stats.withinBranchNull.pBranchGene1s,
        }
      : {
          shift: stats?.shiftGeneHub,
          ci95: stats?.shiftGeneHubCi95,
          p1s: stats?.pHubGene1s,
        }
  );

  const designAPlotItems = designARows.map(row => ({
    id: row.key,
    label: row.shortLabel,
    n: row.stats.nGenesEvaluated,
    ...pickShift(row.stats),
  }));

  const loeufPlotItems = loeufRows.map(row => ({
    id: row.key,
    label: row.label,
    n: row.stats.nGenesEvaluated,
    ...pickShift(row.stats),
  }));

  const designBPlotItems = designB.tiers.map(tier => ({
    id: tier.key,
    label: tier.shortLabel,
    n: tier.stats.nGenesEvaluated,
    ...pickShift(tier.stats),
    isNegativeControl: tier.isNegativeControl,
  }));

  const designDPlotItems = designDRows.map(row => ({
    id: row.id,
    label: `${row.study.split('(')[0].trim()}: ${row.label.split('(')[0].trim()}`,
    n: row.stats.nGenesEvaluated,
    ...pickShift(row.stats),
  }));

  if (!atlasMeta) {
    return (
      <>
        <section className="bm-controls" aria-label="Prospective VUS validation controls">
          <div className="bm-control-group">
            <span className="bm-control-label">Single-Cell Atlas</span>
            <div className="bm-segmented" role="group" aria-label="Select atlas for VUS validation">
              {ATLAS_OPTIONS.map(opt => (
                <button
                  key={opt.id}
                  type="button"
                  className="bm-seg-btn"
                  aria-pressed={atlas === opt.id}
                  onClick={() => onAtlasChange(opt.id)}
                >
                  {opt.shortLabel}
                </button>
              ))}
            </div>
          </div>
        </section>
        <section className="bm-card" role="status">
          <div className="bm-card-head">
            <div>
              <h2>{atlas} Prospective VUS Validation Snapshot Pending</h2>
              <p>
                {atlas === 'CellWeaver_scBaseCount'
                  ? 'CellWeaver scBaseCount (1,226 whole-body organ × fine cell-type populations across 26.1M cells from Arc Institute scBaseCount) is pre-wired in the UI and will populate automatically once Phase 2 prospective VUS benchmark runs are published.'
                  : `No prospective VUS validation snapshot is published yet for ${atlas}.`}
              </p>
            </div>
            <span className="bm-pill-tag is-purple">Phase 2 Ready</span>
          </div>
          <div className="bm-hero-actions">
            <button type="button" className="bm-btn is-primary" onClick={() => onAtlasChange('DescartesHuman')}>
              View DescartesHuman
            </button>
            <button type="button" className="bm-btn" onClick={() => onAtlasChange('HumanCellLandscape')}>
              View HumanCellLandscape
            </button>
          </div>
        </section>
      </>
    );
  }

  return (
    <>
      {/* Controls */}
      <section className="bm-controls" aria-label="Prospective VUS validation controls">
        <div className="bm-control-group">
          <span className="bm-control-label">Single-Cell Atlas</span>
          <div className="bm-segmented" role="group" aria-label="Select atlas for VUS validation">
            {ATLAS_OPTIONS.map(opt => (
              <button
                key={opt.id}
                type="button"
                className="bm-seg-btn"
                aria-pressed={atlas === opt.id}
                onClick={() => onAtlasChange(opt.id)}
              >
                {opt.shortLabel}
              </button>
            ))}
          </div>
          {atlasMeta && (
            <span className="bm-control-note">
              {atlasMeta.nAtlasGenes.toLocaleString()} genes × {atlasMeta.nAtlasCells} cells · {atlasMeta.nTermsSigPos.toLocaleString()} / {atlasMeta.nTermsTested.toLocaleString()} HPO terms with |C<sub>t</sub>| &gt; 0
            </span>
          )}
        </div>

        <div className="bm-control-group">
          <span className="bm-control-label">Design (a) Temporal Freeze Cutoff</span>
          <div className="bm-segmented" role="group" aria-label="Select temporal freeze cutoff">
            {VUS_CUTOFF_OPTIONS.map(opt => (
              <button
                key={opt.id}
                type="button"
                className="bm-seg-btn"
                aria-pressed={cutoffId === opt.id}
                onClick={() => onCutoffChange(opt.id)}
              >
                {opt.shortLabel}
              </button>
            ))}
          </div>
          <span className="bm-control-note">
            {VUS_CUTOFF_OPTIONS.find(c => c.id === cutoffId)?.description}
          </span>
        </div>

        <div className="bm-control-group">
          <span className="bm-control-label">Design (b) GenCC Exclusion Set</span>
          <div className="bm-segmented" role="group" aria-label="Select GenCC frozen-gene exclusion set">
            {VUS_GENCC_EXCL_OPTIONS.map(opt => (
              <button
                key={opt.id}
                type="button"
                className="bm-seg-btn"
                aria-pressed={genccExclId === opt.id}
                onClick={() => onGenccExclChange(opt.id)}
              >
                {opt.shortLabel}
              </button>
            ))}
          </div>
          <span className="bm-control-note">
            {VUS_GENCC_EXCL_OPTIONS.find(c => c.id === genccExclId)?.description}
          </span>
        </div>
        <div className="bm-control-group">
          <span className="bm-control-label">Forest Plot Null Calibration</span>
          <div className="bm-segmented" role="group" aria-label="Select null model for VUS forest plots">
            <button
              type="button"
              className="bm-seg-btn"
              aria-pressed={effectiveNullMode === 'hub'}
              onClick={() => setVusNullMode('hub')}
            >
              Hubness-Matched (Δ Hub)
            </button>
            <button
              type="button"
              className="bm-seg-btn"
              aria-pressed={effectiveNullMode === 'branch'}
              onClick={() => setVusNullMode('branch')}
            >
              Within-Branch (Δ Branch)
            </button>
          </div>
          <span className="bm-control-note">
            Both Δ Hubness, cell-baseline-controlled Δ Branch, and within-cell fixed-effects FE OR are shown in all tables below.
          </span>
        </div>
      </section>

      {/* Top KPI Summary Cards */}
      <section className="bm-kpi-grid" aria-label="Prospective VUS validation summary metrics">
        <div className="bm-kpi">
          <span className="bm-kpi-label">Design (a) Class (i) Unseen Genes</span>
          <span className={`bm-kpi-val ${classI && classI.shiftGeneHub >= 0 ? 'is-pos' : 'is-neg'}`}>
            {formatShift(isScbc ? classI?.withinBranchNull?.shiftGeneBranch : classI?.shiftGeneHub)}
          </span>
          <span className="bm-kpi-sub">
            {isScbc
              ? `Δ Branch (Δ Hub ${formatShift(classI?.shiftGeneHub)}) · n=${classI?.nGenesEvaluated ?? '—'} · p=${formatPValue(classI?.withinBranchNull?.pBranchGene1s, nPerms)} · FE OR ${formatOR(classI?.topDecile?.feOr, classI?.topDecile?.feOrCi95)}`
              : `n=${classI?.nGenesEvaluated ?? '—'} new genes · p=${formatPValue(classI?.pHubGene1s, nPerms)} · Top-10% FE OR ${formatOR(classI?.topDecile?.feOr, classI?.topDecile?.feOrCi95)}`}
          </span>
        </div>

        <div className="bm-kpi">
          <span className="bm-kpi-label">Design (b) Built-In Negative Control</span>
          <span className="bm-kpi-val">
            {isScbc
              ? formatShift(negCtrl?.withinBranchNull?.shiftGeneBranch)
              : formatShift(negCtrl?.shiftGeneHub)}
          </span>
          <span className="bm-kpi-sub">
            {isScbc
              ? `Cell-baseline Δ Branch (n=${negCtrl?.nGenesEvaluated ?? '—'}, p=${formatPValue(negCtrl?.withinBranchNull?.pBranchGene1s, nPerms)} NS) · FE OR ${formatOR(negCtrl?.topDecile?.feOr)} · Coarse Δ Hub ${formatShift(negCtrl?.shiftGeneHub)} reflects 42-tissue organ baseline`
              : `Refuted/Disputed/No Known (n=${negCtrl?.nGenesEvaluated ?? '—'}) · Null calibrated (2-sided t p=${doseTests ? Number(doseTests.neg_control_vs_zero_ttest_2s).toFixed(3) : '—'})`}
          </span>
        </div>

        <div className="bm-kpi">
          <span className="bm-kpi-label">
            {isScbc ? 'Design (b) FE OR Dose-Response (Neg → Strong)' : 'Design (b) Limited (VUS Proxy) vs Neg. Ctrl'}
          </span>
          <span className={`bm-kpi-val ${isScbc ? 'is-pos' : (doseTests && doseTests.limited_minus_neg_control_shift >= 0 ? 'is-pos' : 'is-neg')}`}>
            {isScbc
              ? `${Number(negCtrl?.topDecile?.feOr ?? 0).toFixed(2)} → ${Number(strongTier?.topDecile?.feOr ?? 0).toFixed(2)}`
              : formatShift(doseTests?.limited_minus_neg_control_shift)}
          </span>
          <span className="bm-kpi-sub">
            {isScbc
              ? `FE OR rises monotonically: Neg ${Number(negCtrl?.topDecile?.feOr ?? 0).toFixed(2)} → Limited ${Number(limitedTier?.topDecile?.feOr ?? 0).toFixed(2)} → Strong ${Number(strongTier?.topDecile?.feOr ?? 0).toFixed(2)} · Δ Branch: ${formatShift(negCtrl?.withinBranchNull?.shiftGeneBranch)} → ${formatShift(strongTier?.withinBranchNull?.shiftGeneBranch)}`
              : `Limited Δ=${formatShift(limitedTier?.shiftGeneHub)} (n=${limitedTier?.nGenesEvaluated ?? '—'}) · MWU p=${formatPValue(doseTests?.p_limited_gt_neg_control_mwu_1s, 100000)} · JT trend p=${formatPValue(doseTests?.p_jt_1s, 100000)}`}
          </span>
        </div>

        <div className="bm-kpi">
          <span className="bm-kpi-label">Design (d) Focal Organ Burden (Cipriani 2025)</span>
          <span className={`bm-kpi-val ${ciprianiStrict ? (ciprianiStrict.shiftGeneHub >= 0 ? 'is-pos' : 'is-neg') : ''}`}>
            {formatShift(ciprianiStrict?.shiftGeneHub)}
          </span>
          <span className="bm-kpi-sub">
            n={ciprianiStrict?.nGenesEvaluated ?? '—'} unseen 100kGP genes ({atlas}) · p={formatPValue(ciprianiStrict?.pHubGene1s, nPerms)} · FE OR {formatOR(ciprianiStrict?.topDecile?.feOr)}
          </span>
        </div>
      </section>

      {/* Design (a): Temporal Hold-Out */}
      <section className="bm-card" aria-label="Design A temporal hold-out validation">
        <div className="bm-card-head">
          <div>
            <h2>Design (a): Temporal HPO Hold-Out ({VUS_CUTOFF_OPTIONS.find(c => c.id === cutoffId)?.shortLabel})</h2>
            <p>
              Tests whether cell types <em>C<sub>t</sub></em> inferred strictly from pre-cutoff HPO annotations predict cell-type specificity for genuinely unseen post-cutoff disease genes (Class i), known genes linked to new diseases (Class ii), and new phenotypes on known diseases (Class iii).
            </p>
          </div>
          <span className="bm-pill-tag is-green">{atlas} · Zero-Leakage Audit</span>
        </div>

        <VusShiftForestPlot items={designAPlotItems} ariaLabel="Design A temporal hold-out gene-level specificity shifts" />

        <div className="bm-table-wrap">
          <table className="bm-table">
            <thead>
              <tr>
                <th>Hold-Out Class</th>
                <th className="num">Genes Eval / Total</th>
                <th className="num">Pairs Eval</th>
                <th className="num">Obs Mean %</th>
                <th className="num">Δ Hubness (95% CI)</th>
                <th className="num">p (Hub 1s)</th>
                <th className="num">Δ Branch (95% CI)</th>
                <th className="num">p (Branch 1s)</th>
                <th className="num">Top-10% FE OR (95% CI)</th>
              </tr>
            </thead>
            <tbody>
              {designARows.map(row => {
                const s = row.stats;
                const wb = s.withinBranchNull;
                const td = s.topDecile;
                return (
                  <tr key={row.key}>
                    <td>
                      <strong>{row.label}</strong>{' '}
                      <span className={`bm-pill-tag ${row.badgeClass}`}>{row.badge}</span>
                      <div className="bm-control-note">{row.description}</div>
                    </td>
                    <td className="num">{s.nGenesEvaluated.toLocaleString()} / {s.nGenesTotal.toLocaleString()}</td>
                    <td className="num">{s.nPairsEvaluated.toLocaleString()}</td>
                    <td className="num">{formatPct(s.obsGeneMeanPct)}</td>
                    <td className="num">
                      <strong>{formatShift(s.shiftGeneHub)}</strong> ({formatShift(s.shiftGeneHubCi95?.[0], 1)}..{formatShift(s.shiftGeneHubCi95?.[1], 1)})
                    </td>
                    <td className="num">{formatPValue(s.pHubGene1s, nPerms)}</td>
                    <td className="num">
                      {wb?.shiftGeneBranch != null
                        ? `${formatShift(wb.shiftGeneBranch)} (${formatShift(wb.shiftGeneBranchCi95?.[0], 1)}..${formatShift(wb.shiftGeneBranchCi95?.[1], 1)})`
                        : '—'}
                    </td>
                    <td className="num">{wb?.pBranchGene1s != null ? formatPValue(wb.pBranchGene1s, nPerms) : '—'}</td>
                    <td className="num">{formatOR(td?.feOr, td?.feOrCi95)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* LOEUF Quartile Sensitivity Sub-section */}
        <div className="bm-subsection">
          <div className="bm-card-head" style={{ marginBottom: 10 }}>
            <div>
              <h3>Orthogonality to Sequence Constraint: Class (i) Stratified by gnomAD v4.1 LOEUF Quartile</h3>
              <p>
                Less-constrained genes (Q2–Q4, higher LOEUF) exhibit stronger cell-type specificity shifts than ultra-constrained Q1 genes (often ubiquitously expressed chromatin/housekeeping genes), demonstrating orthogonal value where constraint-only filters have weaker signal.
              </p>
            </div>
            <span className="bm-pill-tag is-blue">Class (i) New Genes · {atlas}</span>
          </div>

          <VusShiftForestPlot items={loeufPlotItems} ariaLabel="Class i new genes specificity shift by LOEUF quartile" />

          <div className="bm-table-wrap">
            <table className="bm-table">
              <thead>
                <tr>
                  <th>LOEUF Quartile</th>
                  <th className="num">Genes Eval</th>
                  <th className="num">Obs Mean %</th>
                  <th className="num">Δ Hubness (95% CI)</th>
                  <th className="num">p (Hub 1s)</th>
                  <th className="num">Δ Branch</th>
                  <th className="num">Top-10% FE OR (95% CI)</th>
                </tr>
              </thead>
              <tbody>
                {loeufRows.map(row => (
                  <tr key={row.key}>
                    <td>
                      <strong>{row.label}</strong>
                      <div className="bm-control-note">{row.note}</div>
                    </td>
                    <td className="num">{row.stats.nGenesEvaluated}</td>
                    <td className="num">{formatPct(row.stats.obsGeneMeanPct)}</td>
                    <td className="num">
                      <strong>{formatShift(row.stats.shiftGeneHub)}</strong> ({formatShift(row.stats.shiftGeneHubCi95?.[0], 1)}..{formatShift(row.stats.shiftGeneHubCi95?.[1], 1)})
                    </td>
                    <td className="num">{formatPValue(row.stats.pHubGene1s, nPerms)}</td>
                    <td className="num">{formatShift(row.stats.withinBranchNull?.shiftGeneBranch)}</td>
                    <td className="num">{formatOR(row.stats.topDecile?.feOr, row.stats.topDecile?.feOrCi95)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Design (b): GenCC Dose-Response & Negative Control */}
      <section className="bm-card" aria-label="Design B GenCC dose-response and built-in negative control">
        <div className="bm-card-head">
          <div>
            <h2>Design (b): GenCC Validity Dose-Response &amp; Built-In Negative Control</h2>
            <p>
              Strictly excludes frozen HPO genes and tests whether cell-type specificity tracks curated gene–disease validity across mutually exclusive GenCC tiers: <em>Refuted / Disputed / No Known</em> (built-in negative control ≈ 0) &lt; <em>Limited</em> (VUS-gene proxy) &lt; <em>Moderate</em> &lt; <em>Strong / Definitive</em>.
            </p>
          </div>
          <span className={`bm-pill-tag ${isScbc ? 'is-purple' : 'is-green'}`}>
            {isScbc ? `${atlas} · Cell-Baseline Δ Branch & FE OR Calibrated` : `${atlas} · Negative Control Verified`}
          </span>
        </div>

        {isScbc && (
          <div className="bm-status-banner" role="note" style={{ marginBottom: 14 }}>
            <strong>1,226-population whole-body calibration note:</strong> In <code>CellWeaver_scBaseCount</code> (42 tissues, 1,226 fine populations), the coarse <strong>Δ Hubness</strong> null draws random cells across unrelated tissues, creating a baseline organ-composition offset even for Refuted/Disputed genes (+5.96 pp). Controlling for organ/cell baseline via the <strong>within-HPO-branch null (Δ Branch = +1.43 pp, p = 0.079 NS)</strong> and <strong>within-cell fixed-effects top-decile FE OR (1.12 in Negative Control → 1.39 Limited → 1.60 Strong/Definitive)</strong> restores clean negative-control calibration and monotonic validity scaling.
          </div>
        )}

        {doseTests && (
          <div className="bm-vus-trend-bar">
            <div>
              <span>Jonckheere-Terpstra Monotonic Trend</span>
              <strong>AUC = {Number(doseTests.jt_auc).toFixed(3)} (p = {formatPValue(doseTests.p_jt_1s, 100000)})</strong>
            </div>
            <div>
              <span>Spearman Rank Correlation</span>
              <strong>ρ = {Number(doseTests.spearman_rho).toFixed(3)} (p = {formatPValue(doseTests.p_spearman_1s, 100000)})</strong>
            </div>
            <div>
              <span>Limited (VUS Proxy) − Negative Control</span>
              <strong>{formatShift(doseTests.limited_minus_neg_control_shift)} (MWU p = {formatPValue(doseTests.p_limited_gt_neg_control_mwu_1s, 100000)})</strong>
            </div>
            <div>
              <span>Strong/Definitive − Negative Control</span>
              <strong>{formatShift(doseTests.strong_minus_neg_control_shift)} (MWU p = {formatPValue(doseTests.p_strong_gt_neg_control_mwu_1s, 100000)})</strong>
            </div>
            <div>
              <span>Negative Control vs Zero (Calibration)</span>
              <strong>t-test p = {Number(doseTests.neg_control_vs_zero_ttest_2s).toFixed(3)} · Wilcoxon p = {Number(doseTests.neg_control_vs_zero_wilcoxon_2s).toFixed(3)}</strong>
            </div>
          </div>
        )}

        <VusShiftForestPlot items={designBPlotItems} ariaLabel="Design B GenCC validity tier dose-response specificity shift" />

        <div className="bm-table-wrap">
          <table className="bm-table">
            <thead>
              <tr>
                <th>GenCC Exclusive Tier</th>
                <th className="num">Genes Eval / Total</th>
                <th className="num">Pairs Eval</th>
                <th className="num">Obs Mean %</th>
                <th className="num">Δ Hubness (95% CI)</th>
                <th className="num">p (Hub 1s)</th>
                <th className="num">Δ Branch</th>
                <th className="num">Top-10% FE OR (95% CI)</th>
              </tr>
            </thead>
            <tbody>
              {designB.tiers.map(tier => {
                const s = tier.stats;
                return (
                  <tr key={tier.key} className={tier.isNegativeControl ? 'bm-row-negctrl' : ''}>
                    <td>
                      <strong>{tier.label}</strong>{' '}
                      <span className={`bm-pill-tag ${tier.badgeClass}`}>{tier.badge}</span>
                    </td>
                    <td className="num">{s.nGenesEvaluated} / {s.nGenesTotal}</td>
                    <td className="num">{s.nPairsEvaluated.toLocaleString()}</td>
                    <td className="num">{formatPct(s.obsGeneMeanPct)}</td>
                    <td className="num">
                      <strong>{formatShift(s.shiftGeneHub)}</strong> ({formatShift(s.shiftGeneHubCi95?.[0], 1)}..{formatShift(s.shiftGeneHubCi95?.[1], 1)})
                    </td>
                    <td className="num">{formatPValue(s.pHubGene1s, nPerms)}</td>
                    <td className="num">{formatShift(s.withinBranchNull?.shiftGeneBranch)}</td>
                    <td className="num">{formatOR(s.topDecile?.feOr, s.topDecile?.feOrCi95)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Design (d): Expression-Unbiased Discovery Lists */}
      <section className="bm-card" aria-label="Design D expression-unbiased statistical discovery cohorts">
        <div className="bm-card-head">
          <div>
            <h2>Design (d): Expression-Unbiased Rare-Variant &amp; De Novo Discovery Lists</h2>
            <p>
              Evaluates statistically discovered gene sets strictly excluding all {vusData.designD_statisticalDiscovery?.strictFrozenGenesExcluded?.toLocaleString()} frozen HPO genes. Shows honestly where <strong>focal organ-specific HPO mappings</strong> (Cipriani 2025 100kGP in DescartesHuman: +5.45 pp, p=0.006) succeed versus where <strong>broad umbrella NDD/epilepsy lists</strong> (popEVE 2025, Kaplanis 2020 DeNovoWEST, Epi25) mapped to coarse terms like <code>HP:0001249</code> or <code>HP:0001250</code> show atlas-dependent, diluted, or null/negative shifts.
            </p>
          </div>
          <span className="bm-pill-tag is-purple">{atlas} · Honest Boundary Scope</span>
        </div>

        <VusShiftForestPlot items={designDPlotItems} ariaLabel="Design D expression-unbiased discovery cohort specificity shifts" />

        <div className="bm-table-wrap">
          <table className="bm-table">
            <thead>
              <tr>
                <th>Study &amp; Discovery List</th>
                <th>Phenotype Mapping Scope</th>
                <th className="num">Genes Eval / Total</th>
                <th className="num">HPO Terms</th>
                <th className="num">Obs Mean %</th>
                <th className="num">Δ Hubness (95% CI)</th>
                <th className="num">p (Hub 1s)</th>
                <th className="num">Top-10% FE OR</th>
              </tr>
            </thead>
            <tbody>
              {designDRows.map(row => {
                const s = row.stats;
                const isFocal = row.scopeKind === 'focal_organ';
                return (
                  <tr key={row.id}>
                    <td>
                      <strong>{row.study}</strong>
                      <div className="bm-control-note">{row.label}</div>
                    </td>
                    <td>
                      <span className={`bm-pill-tag ${isFocal ? 'is-green' : 'is-warn'}`}>
                        {row.scopeLabel}
                      </span>
                    </td>
                    <td className="num">{s.nGenesEvaluated} / {s.nGenesTotal}</td>
                    <td className="num">{s.nTermsEvaluated}</td>
                    <td className="num">{formatPct(s.obsGeneMeanPct)}</td>
                    <td className="num">
                      <strong>{formatShift(s.shiftGeneHub)}</strong> ({formatShift(s.shiftGeneHubCi95?.[0], 1)}..{formatShift(s.shiftGeneHubCi95?.[1], 1)})
                    </td>
                    <td className="num">{formatPValue(s.pHubGene1s, nPerms)}</td>
                    <td className="num">{formatOR(s.topDecile?.feOr, s.topDecile?.feOrCi95)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <details className="bm-vus-provenance-details">
          <summary>Source table provenance &amp; SHA-256 checksums ({Object.keys(vusData.designD_statisticalDiscovery?.provenance || {}).length} cohorts)</summary>
          <ul className="bm-vus-list">
            {Object.entries(vusData.designD_statisticalDiscovery?.provenance || {}).map(([key, p]) => (
              <li key={key}>
                <strong>{p.citation}</strong> — <a href={p.source_url} target="_blank" rel="noreferrer">source file ↗</a>{' '}
                (<code>sha256:{String(p.sha256 || '').slice(0, 16)}…</code>)
              </li>
            ))}
          </ul>
        </details>
      </section>

      {/* Stage 2 Next Step (Genomics England Genepy_GEL_V3) & Limitations */}
      <section className="bm-card" aria-label="Next-step individual-level validation and limitations">
        <div className="bm-next-step-callout">
          <div>
            <span className="bm-pill-tag is-blue">Stage 2 Roadmap · Individual-Level Cohort Testing</span>
            <h3>Next Step: Individual-Level Rare-Variant Evaluation via Genomics England <code>Genepy_GEL_V3</code></h3>
            <p>
              Stage 1 validates the cell-type specificity prior at the gene–phenotype level across public temporal hold-outs, GenCC validity tiers (with built-in negative control), and published rare-variant burden tables. The planned Stage 2 evaluation tests whether combining cell-type specificity with individual-level rare-variant pathogenicity scores improves diagnostic VUS and novel disease-gene prioritization in Genomics England using the <code>Genepy_GEL_V3</code> gene-level rare-variant burden matrix (followed by UK Biobank RAP replication when available).
            </p>
          </div>
          <div className="bm-hero-actions">
            <Link className="bm-btn is-primary" to="/discover">Open Genome-Wide Discovery →</Link>
            <Link className="bm-btn" to="/evidence">Curated Evidence Workbench →</Link>
          </div>
        </div>

        <div className="bm-subsection">
          <h3>Explicit Methodological Limitations &amp; Provenance</h3>
          <ul className="bm-vus-list">
            {(vusData.limitations || []).map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
          <div className="bm-provenance" style={{ marginTop: 12 }}>
            <span>Preregistered Plan: <code>{vusData.preregisteredPlan}</code></span>
            <span>Frozen Union: <code>{freeze.v2024_08_13_conservative_union_genes?.toLocaleString()} genes</code></span>
            <span>v2026-12-09 Direct: <code>{freeze.v2026_12_09_direct_genes?.toLocaleString()} genes</code></span>
            <span>Replicates: <code>{freeze.n_perms} perms / {freeze.n_boot} boot</code></span>
            <span>Seed: <code>{freeze.rng_seed}</code></span>
            <span>Summary SHA-256: <code>{String(vusData.sha256 || '').slice(0, 16)}…</code></span>
          </div>
        </div>
      </section>
    </>
  );
}

function ScBaseCountComparisonPanel({ scbcData, scbcLoading, onSwitchTab, onSelectAtlas }) {
  const [newlyMode, setNewlyMode] = useState('shared');
  const [selectedExampleHpo, setSelectedExampleHpo] = useState('HP:0001250');

  if (scbcLoading) {
    return (
      <div className="bm-status-banner" role="status">
        Loading CellWeaver scBaseCount comparison snapshot (<code>scbasecountComparison.json</code>)…
      </div>
    );
  }

  if (scbcData) {
    const identity = scbcData.atlasIdentity || {};
    const primary = scbcData.primaryPortalComparison || {};
    const matched = scbcData.matchedFreezeSensitivityComparison || {};
    const existing = scbcData.existingAtlases || {};
    const union3 = primary.union_three_atlases || {};
    const shared = primary.shared_tested_hpos_apples_to_apples || {};
    const newly = primary.newly_celltyped_hpo_phenotypes || {};
    const ols = scbcData.olsVerification || {};
    const mappingAudit = scbcData.geneMappingAudit || {};
    const examples = Array.isArray(primary.resolution_gain_examples) ? primary.resolution_gain_examples : [];
    const activeExample = examples.find(ex => ex.hpo_id === selectedExampleHpo) || examples[0] || null;
    const branchMap = newlyMode === 'shared'
      ? (newly.by_organ_branch_shared_tested || {})
      : (newly.by_organ_branch_all || {});
    const branchEntries = Object.entries(branchMap).sort((a, b) => b[1] - a[1]);
    const maxBranchCount = Math.max(...branchEntries.map(([, c]) => c), 1);
    const newlyExamples = newlyMode === 'shared'
      ? (newly.top_30_examples_shared_tested || [])
      : (newly.top_30_examples_all || []);
    const tissues = Object.entries(primary.tissue_population_summary || {})
      .map(([tissue, stats]) => ({ tissue, ...stats }))
      .sort((a, b) => (b.total_pos_associations || 0) - (a.total_pos_associations || 0));

    return (
      <>
        <section className="bm-kpi-grid" aria-label="scBaseCount atlas comparison metrics">
          <div className="bm-kpi">
            <span className="bm-kpi-label">CellWeaver scBaseCount Populations</span>
            <span className="bm-kpi-val">{(identity.totalPopulations ?? primary.total_populations ?? 1226).toLocaleString()}</span>
            <span className="bm-kpi-sub">
              {((identity.totalCells ?? 26091947) / 1e6).toFixed(1)}M cells · {identity.uniqueTissues ?? 42} tissues · {identity.uniqueFineCellTypes ?? 211} fine cell types
            </span>
          </div>
          <div className="bm-kpi">
            <span className="bm-kpi-label">Newly Cell-Typed HPO Phenotypes</span>
            <span className="bm-kpi-val is-pos">+{(newly.total_newly_celltyped ?? 791).toLocaleString()}</span>
            <span className="bm-kpi-sub">
              {(newly.shared_tested_in_descartes_or_hcl_with_zero_pos_there ?? 628).toLocaleString()} shared-tested (0 pos in DH/HCL) + {(newly.not_tested_in_descartes_or_hcl ?? 163).toLocaleString()} newly tested
            </span>
          </div>
          <div className="bm-kpi">
            <span className="bm-kpi-label">3-Atlas Phenotype Union (q &lt; 0.05)</span>
            <span className="bm-kpi-val is-pos">{(union3.hpo_terms_with_pos_sig_union_3_atlases ?? 10362).toLocaleString()}</span>
            <span className="bm-kpi-sub">
              Up from {(union3.hpo_terms_with_pos_sig_descartes_or_hcl ?? 9571).toLocaleString()} in DH+HCL · {(union3.total_populations_across_3_atlases ?? 1427).toLocaleString()} populations across 3 atlases
            </span>
          </div>
          <div className="bm-kpi">
            <span className="bm-kpi-label">Significant Associations (q &lt; 0.05)</span>
            <span className="bm-kpi-val">{(primary.positive_sig_pairs ?? 366732).toLocaleString()}</span>
            <span className="bm-kpi-sub">
              Positive pairs (+{(primary.negative_sig_pairs ?? 21388).toLocaleString()} negative) · {(identity.auditedKeep1Genes ?? 18577).toLocaleString()} keep=1 genes · OLS verified {ols.portal_active_min_genes4?.passed ? '✓' : '—'}
            </span>
          </div>
        </section>

        {/* Cross-Atlas Coverage Comparison */}
        <section className="bm-card" aria-label="Cross-atlas coverage comparison">
          <div className="bm-card-head">
            <div>
              <h2>3-Atlas Coverage &amp; Apples-to-Apples Comparison</h2>
              <p>
                Compares <strong>CellWeaver_scBaseCount</strong> (<code>{identity.releaseName || 'audited-human-fine-20261029-r6'}</code>) against <strong>DescartesHuman</strong> and <strong>HumanCellLandscape</strong> on both full portal HPOs and the {(shared.n_shared_tested_hpos ?? 7270).toLocaleString()} HPO terms tested across all three atlases.
              </p>
            </div>
            <div className="bm-hero-actions">
              <button
                type="button"
                className="bm-btn is-primary"
                onClick={() => {
                  onSelectAtlas('CellWeaver_scBaseCount');
                  onSwitchTab('therapy');
                }}
              >
                Inspect in Therapy Benchmark →
              </button>
              <button
                type="button"
                className="bm-btn"
                onClick={() => {
                  onSelectAtlas('CellWeaver_scBaseCount');
                  onSwitchTab('vus-prior');
                }}
              >
                Inspect in VUS Prior →
              </button>
              <Link className="bm-btn" to="/discover?atlas=CellWeaver_scBaseCount&hpo=HP%3A0001638">
                Query in Discovery →
              </Link>
            </div>
          </div>

          <div className="bm-table-wrap">
            <table className="bm-table">
              <thead>
                <tr>
                  <th>Atlas / Union</th>
                  <th className="num">Cell Populations</th>
                  <th className="num">Tested HPO Terms</th>
                  <th className="num">HPOs with |C<sub>t</sub>| &gt; 0</th>
                  <th className="num">Shared-Tested Pos HPOs (n={(shared.n_shared_tested_hpos ?? 7270).toLocaleString()})</th>
                  <th className="num">Positive Sig Pairs</th>
                  <th className="num">Negative Sig Pairs</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>DescartesHuman</strong> <span className="bm-pill-tag">Fetal · 15 organs</span></td>
                  <td className="num">{(existing.DescartesHuman?.total_populations ?? 77).toLocaleString()}</td>
                  <td className="num">{(existing.DescartesHuman?.tested_hpo_terms ?? 11014).toLocaleString()}</td>
                  <td className="num">{(existing.DescartesHuman?.hpo_terms_with_pos_sig ?? 7336).toLocaleString()}</td>
                  <td className="num">{(shared.DescartesHuman_pos_hpos ?? 5355).toLocaleString()} ({(((shared.DescartesHuman_pos_hpos ?? 5355) / (shared.n_shared_tested_hpos || 1)) * 100).toFixed(1)}%)</td>
                  <td className="num">{(existing.DescartesHuman?.positive_sig_pairs ?? 19201).toLocaleString()}</td>
                  <td className="num">{(existing.DescartesHuman?.negative_sig_pairs ?? 728).toLocaleString()}</td>
                </tr>
                <tr>
                  <td><strong>HumanCellLandscape</strong> <span className="bm-pill-tag">Fetal/Adult</span></td>
                  <td className="num">{(existing.HumanCellLandscape?.total_populations ?? 124).toLocaleString()}</td>
                  <td className="num">{(existing.HumanCellLandscape?.tested_hpo_terms ?? 10959).toLocaleString()}</td>
                  <td className="num">{(existing.HumanCellLandscape?.hpo_terms_with_pos_sig ?? 9042).toLocaleString()}</td>
                  <td className="num">{(shared.HumanCellLandscape_pos_hpos ?? 6251).toLocaleString()} ({(((shared.HumanCellLandscape_pos_hpos ?? 6251) / (shared.n_shared_tested_hpos || 1)) * 100).toFixed(1)}%)</td>
                  <td className="num">{(existing.HumanCellLandscape?.positive_sig_pairs ?? 26377).toLocaleString()}</td>
                  <td className="num">{(existing.HumanCellLandscape?.negative_sig_pairs ?? 208).toLocaleString()}</td>
                </tr>
                <tr>
                  <td><strong>Descartes + HCL Union</strong> <span className="bm-pill-tag">Baseline 2 Atlases</span></td>
                  <td className="num">{(existing.DescartesHuman_plus_HumanCellLandscape_union?.total_populations ?? 201).toLocaleString()}</td>
                  <td className="num">{(existing.DescartesHuman_plus_HumanCellLandscape_union?.tested_hpo_terms_union ?? 11028).toLocaleString()}</td>
                  <td className="num">{(existing.DescartesHuman_plus_HumanCellLandscape_union?.hpo_terms_with_pos_sig_union ?? 9571).toLocaleString()}</td>
                  <td className="num">{(shared.Descartes_or_HCL_pos_hpos ?? 6599).toLocaleString()} ({(((shared.Descartes_or_HCL_pos_hpos ?? 6599) / (shared.n_shared_tested_hpos || 1)) * 100).toFixed(1)}%)</td>
                  <td className="num">—</td>
                  <td className="num">—</td>
                </tr>
                <tr>
                  <td><strong>CellWeaver_scBaseCount</strong> <span className="bm-pill-tag is-purple">Live · 42 Tissues</span></td>
                  <td className="num"><strong>{(primary.total_populations ?? 1226).toLocaleString()}</strong></td>
                  <td className="num">{(primary.tested_hpo_terms ?? 7438).toLocaleString()}</td>
                  <td className="num"><strong>{(primary.hpo_terms_with_pos_sig ?? 7336).toLocaleString()}</strong></td>
                  <td className="num"><strong>{(shared.CellWeaver_scBaseCount_pos_hpos ?? 7170).toLocaleString()} ({(((shared.CellWeaver_scBaseCount_pos_hpos ?? 7170) / (shared.n_shared_tested_hpos || 1)) * 100).toFixed(1)}%)</strong></td>
                  <td className="num"><strong>{(primary.positive_sig_pairs ?? 366732).toLocaleString()}</strong></td>
                  <td className="num">{(primary.negative_sig_pairs ?? 21388).toLocaleString()}</td>
                </tr>
                <tr>
                  <td><strong>3-Atlas Portal Union</strong> <span className="bm-pill-tag is-green">+{(newly.total_newly_celltyped ?? 791).toLocaleString()} HPOs</span></td>
                  <td className="num"><strong>{(union3.total_populations_across_3_atlases ?? 1427).toLocaleString()}</strong></td>
                  <td className="num">11,191</td>
                  <td className="num"><strong>{(union3.hpo_terms_with_pos_sig_union_3_atlases ?? 10362).toLocaleString()}</strong></td>
                  <td className="num"><strong>{(shared.union_3_atlases_pos_hpos ?? 7226).toLocaleString()} ({(((shared.union_3_atlases_pos_hpos ?? 7226) / (shared.n_shared_tested_hpos || 1)) * 100).toFixed(1)}%)</strong></td>
                  <td className="num">—</td>
                  <td className="num">—</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div className="bm-provenance" style={{ marginTop: 12 }}>
            <span>Matched 2024-07-10 zero-leakage freeze sensitivity: <code>{(matched.hpo_terms_with_pos_sig ?? 10009).toLocaleString()} / {(matched.tested_hpo_terms ?? 11025).toLocaleString()}</code> pos HPOs (3-atlas union: <code>{(matched.union_three_atlases?.hpo_terms_with_pos_sig_union_3_atlases ?? 10467).toLocaleString()}</code>)</span>
            <span>Gene mapping audit: <code>{(mappingAudit.mapped_keep_1_count ?? 18577).toLocaleString()} / {(mappingAudit.gene_filter_keep_1_rows ?? 18577).toLocaleString()}</code> mapped (0 unmapped)</span>
            <span>OLS max abs error: <code>{ols.portal_active_min_genes4?.max_abs_err_p != null ? Number(ols.portal_active_min_genes4.max_abs_err_p).toExponential(1) : '<1e-12'}</code></span>
          </div>
        </section>

        {/* Resolution Gain Showcase */}
        {examples.length > 0 && activeExample && (
          <section className="bm-card" aria-label="Cellular resolution gain across flagship clinical phenotypes">
            <div className="bm-card-head">
              <div>
                <h2>Fine-Lineage Resolution Gains Across Flagship Clinical Phenotypes</h2>
                <p>
                  Side-by-side top positively associated cell types (<em>q</em> &lt; 0.05) showing how 1,226 organ × fine populations resolve specific cortical neuron layers, ventricular cardiomyocytes, retinal rods/cones, inner-ear/cochlear, intestinal epithelial, and renal lineages.
                </p>
              </div>
              <span className="bm-pill-tag is-purple">{examples.length} Flagship Phenotypes</span>
            </div>

            <div className="bm-dim-tabs" role="group" aria-label="Select flagship phenotype example">
              {examples.map(ex => (
                <button
                  key={ex.hpo_id}
                  type="button"
                  className="bm-dim-btn"
                  aria-pressed={activeExample.hpo_id === ex.hpo_id}
                  onClick={() => setSelectedExampleHpo(ex.hpo_id)}
                >
                  {ex.hpo_name} ({ex.hpo_id})
                </button>
              ))}
            </div>

            <div className="bm-scbc-grid">
              {[
                { key: 'DescartesHuman', title: 'DescartesHuman (77 fetal)', rows: activeExample.DescartesHuman?.top_5 || [], count: activeExample.DescartesHuman?.n_pos_sig ?? 0 },
                { key: 'HumanCellLandscape', title: 'HumanCellLandscape (124)', rows: activeExample.HumanCellLandscape?.top_5 || [], count: activeExample.HumanCellLandscape?.n_pos_sig ?? 0 },
                { key: 'CellWeaver_scBaseCount', title: 'CellWeaver scBaseCount (1,226)', rows: (activeExample.CellWeaver_scBaseCount?.top_10 || []).slice(0, 6), count: activeExample.CellWeaver_scBaseCount?.n_pos_sig ?? 0 },
              ].map(col => (
                <div key={col.key} className="bm-scbc-tile">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, marginBottom: 8 }}>
                    <h3 style={{ margin: 0 }}>{col.title}</h3>
                    <span className={`bm-pill-tag ${col.key === 'CellWeaver_scBaseCount' ? 'is-purple' : ''}`}>
                      {col.count} pos cells
                    </span>
                  </div>
                  {col.rows.length > 0 ? (
                    <ul style={{ margin: 0, paddingLeft: 16, fontSize: 12.5, display: 'grid', gap: 4 }}>
                      {col.rows.map((r, i) => (
                        <li key={`${col.key}-${r.cell}-${i}`}>
                          <Link to={`/celltype?cell=${encodeURIComponent(r.cell)}&jump=${encodeURIComponent(r.cell)}&atlas=${encodeURIComponent(col.key)}&db_type=${encodeURIComponent(col.key)}`}>
                            {r.cell.replaceAll('_', ' ')}
                          </Link>{' '}
                          <span className="bm-control-note">
                            (q={r.q === 0 ? '0' : Number(r.q).toExponential(1)}, β={Number(r.estimate).toFixed(3)})
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="bm-control-note">No positive q &lt; 0.05 cells in this atlas.</p>
                  )}
                  <div style={{ marginTop: 10 }}>
                    <Link
                      to={`/phenotype?hpo=${encodeURIComponent(activeExample.hpo_id)}&jump=${encodeURIComponent(activeExample.hpo_id)}&atlas=${encodeURIComponent(col.key)}&db_type=${encodeURIComponent(col.key)}`}
                      style={{ fontSize: 12 }}
                    >
                      Open {activeExample.hpo_id} in Phenotype Explorer →
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Newly Cell-Typed HPO Phenotypes */}
        <section className="bm-card" aria-label="Newly cell-typed HPO phenotypes">
          <div className="bm-card-head">
            <div>
              <h2>Newly Cell-Typed HPO Phenotypes (+{(newly.total_newly_celltyped ?? 791).toLocaleString()} Terms)</h2>
              <p>
                Clinical HPO terms gaining significant positive cell-type enrichment (<em>q</em> &lt; 0.05) in <code>CellWeaver_scBaseCount</code> where neither DescartesHuman nor HumanCellLandscape had a significant association.
              </p>
            </div>
            <div className="bm-segmented" role="group" aria-label="Filter newly cell-typed HPO scope">
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={newlyMode === 'shared'}
                onClick={() => setNewlyMode('shared')}
              >
                Shared-Tested Only ({(newly.shared_tested_in_descartes_or_hcl_with_zero_pos_there ?? 628).toLocaleString()})
              </button>
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={newlyMode === 'all'}
                onClick={() => setNewlyMode('all')}
              >
                All Newly Cell-Typed ({(newly.total_newly_celltyped ?? 791).toLocaleString()})
              </button>
            </div>
          </div>

          {branchEntries.length > 0 && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '6px 18px', marginBottom: 16 }}>
              {branchEntries.slice(0, 12).map(([branch, cnt]) => (
                <div key={branch} style={{ fontSize: 12.5 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                    <span>{branch}</span>
                    <strong>{cnt}</strong>
                  </div>
                  <div style={{ height: 6, borderRadius: 4, background: '#ede9fe', overflow: 'hidden' }}>
                    <div style={{ width: `${(cnt / maxBranchCount) * 100}%`, height: '100%', background: '#7c3aed' }} />
                  </div>
                </div>
              ))}
            </div>
          )}

          {newlyExamples.length > 0 && (
            <div className="bm-table-wrap">
              <table className="bm-table">
                <thead>
                  <tr>
                    <th>HPO Phenotype</th>
                    <th>Organ Branch</th>
                    <th className="num">Genes</th>
                    <th className="num">Pos Populations</th>
                    <th>Top CellWeaver scBaseCount Population</th>
                    <th className="num">Lowest q</th>
                  </tr>
                </thead>
                <tbody>
                  {newlyExamples.map(row => {
                    const top = row.top_populations?.[0];
                    return (
                      <tr key={row.hpo_id}>
                        <td>
                          <Link to={`/phenotype?hpo=${encodeURIComponent(row.hpo_id)}&jump=${encodeURIComponent(row.hpo_id)}&atlas=CellWeaver_scBaseCount&db_type=CellWeaver_scBaseCount`}>
                            <strong>{row.hpo_name}</strong>
                          </Link>
                          <div className="bm-control-note">{row.hpo_id}{row.tested_in_descartes_or_hcl ? ' · 0 pos in DH/HCL' : ' · newly tested'}</div>
                        </td>
                        <td>{row.organ_branch || '—'}</td>
                        <td className="num">{row.n_genes_in_term ?? '—'}</td>
                        <td className="num">{row.n_pos_populations_scbasecount ?? '—'}</td>
                        <td>
                          {top ? (
                            <Link to={`/celltype?cell=${encodeURIComponent(top.cell)}&jump=${encodeURIComponent(top.cell)}&atlas=CellWeaver_scBaseCount&db_type=CellWeaver_scBaseCount`}>
                              {top.cell}
                            </Link>
                          ) : '—'}
                        </td>
                        <td className="num">{top ? (top.q === 0 ? '0' : Number(top.q).toExponential(2)) : '—'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* 42-Tissue Coverage */}
        {tissues.length > 0 && (
          <section className="bm-card" aria-label="42-tissue CellWeaver scBaseCount coverage">
            <div className="bm-card-head">
              <div>
                <h2>Whole-Body Tissue Coverage ({tissues.length} Tissues · {(identity.totalPopulations ?? 1226).toLocaleString()} Populations)</h2>
                <p>
                  Every single tissue and all 1,226 organ × fine cell-type populations carry at least one significant positive rare-disease HPO association (<em>q</em> &lt; 0.05).
                </p>
              </div>
              <span className="bm-pill-tag is-green">100% Populations Active</span>
            </div>
            <div className="bm-table-wrap">
              <table className="bm-table">
                <thead>
                  <tr>
                    <th>Tissue Group</th>
                    <th className="num">Fine Populations</th>
                    <th className="num">Active Pos Populations</th>
                    <th className="num">Total Positive HPO Associations (q &lt; 0.05)</th>
                  </tr>
                </thead>
                <tbody>
                  {tissues.map(row => (
                    <tr key={row.tissue}>
                      <td><strong>{row.tissue.replaceAll('_', ' ')}</strong></td>
                      <td className="num">{row.total_populations?.toLocaleString() ?? '—'}</td>
                      <td className="num">{row.pos_sig_populations?.toLocaleString() ?? '—'}</td>
                      <td className="num">{row.total_pos_associations?.toLocaleString() ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </>
    );
  }

  return (
    <section className="bm-card" aria-label="CellWeaver scBaseCount new cell types readiness">
      <div className="bm-card-head">
        <div>
          <h2>scBaseCount New Cell Types · 3rd Atlas Expansion Slot</h2>
          <p>
            Pre-wired for Phase 2 publication of <code>/data/evidence/scbasecountComparison.json</code>, comparing the Arc Institute harmonized <strong>CellWeaver_scBaseCount</strong> whole-body atlas (<strong>1,226 organ × fine cell-type populations across 26.1M cells</strong>) against DescartesHuman (77 fetal cell types) and HumanCellLandscape (124 fetal/adult cell types).
          </p>
        </div>
        <span className="bm-pill-tag is-purple">Phase 2 Slot · Ready</span>
      </div>

      <div className="bm-scbc-grid">
        <div className="bm-scbc-tile">
          <h3>1. Newly Unlocked Organ &amp; Fine Lineages</h3>
          <p>
            Highlights adult and rare-tissue populations (retinal, cochlear, renal tubular, peripheral nerve, endocrine, and hematologic subtypes) absent from legacy fetal/coarse atlases.
          </p>
        </div>
        <div className="bm-scbc-tile">
          <h3>2. Newly Covered HPO Phenotypes</h3>
          <p>
            Tracks HPO clinical phenotypes gaining significant positive cell-type associations (<em>q</em> &lt; 0.05) where DescartesHuman and HCL previously had |<em>C<sub>t</sub></em>| = 0.
          </p>
        </div>
        <div className="bm-scbc-tile">
          <h3>3. Status-Blind &amp; VUS Benchmark Delta</h3>
          <p>
            Evaluates therapy-target enrichment and prospective temporal/GenCC/burden VUS shifts side-by-side under identical hubness-matched and within-HPO-branch null models.
          </p>
        </div>
      </div>

      <div className="bm-next-step-callout" style={{ marginTop: 18 }}>
        <div>
          <span className="bm-pill-tag is-blue">3rd Atlas Pre-Wired Across Portal</span>
          <h3>Automatic Hydration Once Phase 2 Snapshots Publish</h3>
          <p>
            <code>CellWeaver_scBaseCount</code> is already wired into the Phenotype, Cell Type, Gene, Gene Browser, Discovery, and Benchmark atlas selectors. Publishing <code>scbasecountComparison.json</code> and the Phase 2 expression/association snapshots will populate this tab with zero UI rework.
          </p>
        </div>
        <div className="bm-hero-actions">
          <button
            type="button"
            className="bm-btn is-primary"
            onClick={() => {
              onSelectAtlas('DescartesHuman');
              onSwitchTab('therapy');
            }}
          >
            Inspect Live Therapy Benchmark →
          </button>
          <Link className="bm-btn" to="/discover">Open Discovery Query Builder →</Link>
        </div>
      </div>
    </section>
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
  const [vusData, setVusData] = useState(null);
  const [vusError, setVusError] = useState(null);
  const [scbcData, setScbcData] = useState(null);
  const [scbcLoading, setScbcLoading] = useState(true);
  const [vusCutoff, setVusCutoff] = useState(VUS_CUTOFF_OPTIONS[0].id);
  const [vusGenccExcl, setVusGenccExcl] = useState(VUS_GENCC_EXCL_OPTIONS[0].id);
  const [copiedUrl, setCopiedUrl] = useState(false);

  useEffect(() => {
    document.title = 'Therapy & VUS Prior Benchmark · Rare Disease Celltyping Portal';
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
    fetch('/data/evidence/vusPriorSummary.json')
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(json => {
        if (!cancelled) setVusData(json);
      })
      .catch(err => {
        if (!cancelled) setVusError(err.message || 'Unable to load VUS prior validation summary');
      });
    fetch('/data/evidence/scbasecountComparison.json')
      .then(res => (res.ok ? res.json() : null))
      .then(json => {
        if (!cancelled) {
          setScbcData(json);
          setScbcLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setScbcData(null);
          setScbcLoading(false);
        }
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
    <div className="bm-page">
      <CustomHeader activePageKey="benchmark" />
      <main className="bm-main">
        {/* Hero */}
        <section className="bm-hero">
          <div className="bm-hero-top">
            <div>
              <div className="bm-kicker">Empirical Validation · Preregistered Protocol</div>
              <h1>Therapy &amp; Prospective VUS Benchmark</h1>
              <p>
                Evaluates whether cell types positively associated with an HPO clinical phenotype (<em>C<sub>t</sub></em>, <em>q</em> &lt; 0.05) show enriched expression specificity for therapeutic target genes and unseen post-freeze rare-disease genes—computed strictly status-blind, deduplicated to <code>(molecule, target, HPO)</code>, separated by circularity, and calibrated against 1,000 hubness-matched and within-HPO-branch permutations.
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
          <div className="bm-hero-stats" aria-label="Benchmark overview">
            <div className="bm-hero-stat">
              <strong>3 Atlases Wired</strong>
              <span>DescartesHuman · HCL · CellWeaver scBaseCount</span>
            </div>
            <div className="bm-hero-stat">
              <strong>{nPerms.toLocaleString()} Permutations</strong>
              <span>Hubness-matched &amp; within-HPO-branch nulls</span>
            </div>
            <div className="bm-hero-stat">
              <strong>{fullDenom?.totalUnits ? fullDenom.totalUnits.toLocaleString() : 'Tier A + B'}</strong>
              <span>Deduplicated clinical (molecule, target, HPO) units</span>
            </div>
            <div className="bm-hero-stat">
              <strong>Stage 1 Suite</strong>
              <span>Temporal HPO · GenCC neg. control · Burden cohorts</span>
            </div>
          </div>
        </section>

        {/* Top-level Benchmark Tabs */}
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
            <span className="bm-pill-tag is-green">Live · Stage 1 Suite</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={state.tab === 'scbasecount'}
            className="bm-page-tab"
            onClick={() => updateState({ tab: 'scbasecount' })}
          >
            scBaseCount New Cell Types
            <span className={`bm-pill-tag ${scbcData ? 'is-green' : 'is-purple'}`}>
              {scbcData ? 'Live · 1,226 Populations' : 'Phase 2 Ready · 26.1M Cells'}
            </span>
          </button>
        </nav>

        {state.tab === 'therapy' && error && (
          <div className="bm-status-banner" role="alert">
            <strong>Unable to load benchmark data:</strong> {error}
          </div>
        )}

        {state.tab === 'therapy' && !data && !error && (
          <div className="bm-status-banner" role="status">
            Loading status-blind benchmark snapshot…
          </div>
        )}

        {/* TAB 2: Prospective Disease-Gene & VUS Prior Validation */}
        {state.tab === 'vus-prior' && (
          <VusPriorPanel
            vusData={vusData}
            vusError={vusError}
            atlas={state.atlas}
            onAtlasChange={atlas => updateState({ atlas })}
            cutoffId={vusCutoff}
            onCutoffChange={setVusCutoff}
            genccExclId={vusGenccExcl}
            onGenccExclChange={setVusGenccExcl}
          />
        )}

        {/* TAB 3: scBaseCount New Cell Types */}
        {state.tab === 'scbasecount' && (
          <ScBaseCountComparisonPanel
            scbcData={scbcData}
            scbcLoading={scbcLoading}
            onSwitchTab={tab => updateState({ tab })}
            onSelectAtlas={atlas => updateState({ atlas })}
          />
        )}

        {/* TAB 1: Status-Blind Therapy Benchmark */}
        {state.tab === 'therapy' && data && (
          <>
            {/* Compact Collapsible Disclosure of Prior Biased ttd_check.R Findings */}
            <details className="bm-disclosure">
              <summary>
                <span>
                  Methodological disclosure: Why this replaces the prior row-level <code>ttd_check.R</code> analysis (<code>docs/statistical-audit.md</code> #1–#3)
                </span>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  {invariance?.verified && (
                    <span className="bm-pill-tag is-green">
                      Status-Blindness Invariance Verified ✓ ({invariance.testedUnits.toLocaleString()} units)
                    </span>
                  )}
                  <span className="bm-disclosure-toggle">Expand details ▾</span>
                </span>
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

            {/* Graceful Pending Notice for Pre-Wired 3rd Atlas */}
            {!data.atlases?.[state.atlas] ? (
              <section className="bm-card" role="status">
                <div className="bm-card-head">
                  <div>
                    <h2>{state.atlas} Therapy Benchmark Snapshot Pending</h2>
                    <p>
                      {state.atlas === 'CellWeaver_scBaseCount'
                        ? 'CellWeaver scBaseCount (1,226 whole-body organ × fine cell-type populations across 26.1M cells from Arc Institute scBaseCount) is pre-wired in the UI and awaiting Phase 2 status-blind benchmark publication.'
                        : `No therapy benchmark snapshot is published yet for ${state.atlas}.`}
                    </p>
                  </div>
                  <span className="bm-pill-tag is-purple">Phase 2 Ready</span>
                </div>
                <div className="bm-hero-actions">
                  <button type="button" className="bm-btn is-primary" onClick={() => updateState({ atlas: 'DescartesHuman' })}>
                    View DescartesHuman
                  </button>
                  <button type="button" className="bm-btn" onClick={() => updateState({ atlas: 'HumanCellLandscape' })}>
                    View HumanCellLandscape
                  </button>
                  <button type="button" className="bm-btn" onClick={() => updateState({ tab: 'scbasecount' })}>
                    Open scBaseCount New Cell Types Tab →
                  </button>
                </div>
              </section>
            ) : (
            <>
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
                      background: '#7c3aed',
                    }}
                    title={`Non-Circular: ${fullDenom.circularityCounts?.non_circular}`}
                  />
                  <div
                    style={{
                      width: `${((fullDenom.circularityCounts?.circular_disease_gene || 0) / denomTotal) * 100}%`,
                      background: '#c084fc',
                    }}
                    title={`Circular Disease Gene: ${fullDenom.circularityCounts?.circular_disease_gene}`}
                  />
                  <div
                    style={{
                      width: `${((fullDenom.circularityCounts?.unmatched_target || 0) / denomTotal) * 100}%`,
                      background: '#cbd5e1',
                    }}
                    title={`Unmatched Target: ${fullDenom.circularityCounts?.unmatched_target}`}
                  />
                </div>
                <div className="bm-denom-legend">
                  <span><i className="bm-dot" style={{ background: '#7c3aed' }} />Non-Circular: {(fullDenom.circularityCounts?.non_circular || 0).toLocaleString()}</span>
                  <span><i className="bm-dot" style={{ background: '#c084fc' }} />Circular Disease Gene: {(fullDenom.circularityCounts?.circular_disease_gene || 0).toLocaleString()}</span>
                  <span><i className="bm-dot" style={{ background: '#cbd5e1' }} />Unmatched Target (absent from atlas): {(fullDenom.circularityCounts?.unmatched_target || 0).toLocaleString()}</span>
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
                            {links.discoverHref && (
                              <div className="bm-control-note">
                                <Link to={links.discoverHref}>Discover query →</Link>
                              </div>
                            )}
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
          </>
        )}
      </main>
      <CustomFooter />
    </div>
    </ConfigProvider>
  );
}
