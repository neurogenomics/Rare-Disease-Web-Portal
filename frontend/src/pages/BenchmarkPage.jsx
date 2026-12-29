/* eslint-disable react/prop-types */
import { useEffect, useId, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ConfigProvider } from 'antd';
import CustomHeader from '../components/utilities/Header.jsx';
import CustomFooter from '../components/utilities/Footer.jsx';
import MechanisticValidationTab from '../components/benchmark/MechanisticValidationTab.jsx';
import {
  parseCrossAtlasMetric,
  mechanisticToCsv,
  buildMechanisticExportJson,
} from '../lib/mechanisticBenchmarkModel.js';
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

const ATLAS_COMPACT_LABELS = {
  DescartesHuman: 'Descartes',
  HumanCellLandscape: 'HCL',
  CellWeaver_scBaseCount: 'scBaseCount',
};

const ATLAS_COLORS = {
  DescartesHuman: '#6366f1',
  HumanCellLandscape: '#0ea5e9',
  CellWeaver_scBaseCount: '#7c3aed',
};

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

function negLog10Q(q) {
  if (q == null || !Number.isFinite(Number(q))) return 0;
  const num = Number(q);
  if (num <= 0) return 30;
  if (num >= 1) return 0;
  return Math.min(30, Math.max(0, -Math.log10(num)));
}

/* =========================================================================
 * Publication-Grade SVG Chart 1: Permutation Null Distribution Histogram
 * ========================================================================= */
function NullHistogramChart({ title, subtitle, observed, nullStats, nPerms }) {
  const uid = useId().replace(/:/g, '');
  if (!observed || !nullStats || !nullStats.distribution) {
    return (
      <div className="bm-null-panel">
        <div className="bm-null-head">
          <h3>{title}</h3>
          <p className="bm-null-subtitle">{subtitle}</p>
        </div>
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
  const xMin = Math.min(minEdge, obsVal) - 0.018;
  const xMax = Math.max(maxEdge, obsVal) + 0.018;
  const span = Math.max(xMax - xMin, 0.02);
  const maxCount = Math.max(...counts, 1);

  const W = 480;
  const H = 220;
  const padL = 38;
  const padR = 18;
  const padT = 40;
  const padB = 42;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const yScale = c => padT + plotH - (c / maxCount) * plotH;

  const q025X = xScale(dist.q025);
  const q975X = xScale(dist.q975);
  const nullX = xScale(nullMean);
  const obsX = xScale(obsVal);
  const isPos = nullStats.meanShift >= 0;
  const obsColor = isPos ? '#15803d' : '#b91c1c';
  const obsBg = isPos ? '#dcfce7' : '#fee2e2';

  // Smooth contour polyline along bin midpoints
  const contourPoints = counts.map((c, i) => {
    const xm = (xScale(edges[i]) + xScale(edges[i + 1])) / 2;
    return `${xm.toFixed(1)},${yScale(c).toFixed(1)}`;
  });
  const areaPath = counts.length
    ? `M ${xScale(edges[0]).toFixed(1)},${(padT + plotH).toFixed(1)} L ${contourPoints.join(' L ')} L ${xScale(edges[counts.length]).toFixed(1)},${(padT + plotH).toFixed(1)} Z`
    : '';

  const yTicks = [0, Math.round(maxCount / 2), maxCount];
  const xTicks = [xMin + span * 0.12, xMin + span * 0.37, xMin + span * 0.63, xMin + span * 0.88];

  // Prevent null & observed badge overlap — keep null pill cleanly above tallest bar
  const closeLabels = Math.abs(obsX - nullX) < 92;
  const obsBadgeY = closeLabels ? padT - 26 : padT - 20;
  const nullLabelY = padT - 10;
  const clampedObsX = Math.min(Math.max(obsX, padL + 44), W - padR - 44);
  const clampedNullX = Math.min(Math.max(nullX, padL + 40), W - padR - 40);

  return (
    <div className="bm-null-panel">
      <div className="bm-null-head">
        <div>
          <h3>{title}</h3>
          <p className="bm-null-subtitle">{subtitle}</p>
        </div>
        <span className={`bm-delta-chip ${isPos ? 'is-pos' : 'is-neg'}`}>
          {formatShift(nullStats.meanShift)}
        </span>
      </div>
      <div className="bm-svg-wrap">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="bm-svg-chart"
          role="img"
          aria-label={`${title}: observed ${formatPct(obsVal)} vs null mean ${formatPct(nullMean)}`}
        >
          <defs>
            <linearGradient id={`bm-bar-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#7c3aed" stopOpacity="0.82" />
              <stop offset="100%" stopColor="#a78bfa" stopOpacity="0.32" />
            </linearGradient>
            <linearGradient id={`bm-area-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8b5cf6" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#8b5cf6" stopOpacity="0.02" />
            </linearGradient>
            <filter id={`bm-glow-${uid}`} x="-40%" y="-20%" width="180%" height="140%">
              <feGaussianBlur stdDeviation="2.2" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Horizontal dashed gridlines & Y ticks */}
          {yTicks.map((yt, idx) => {
            const y = yScale(yt);
            return (
              <g key={idx}>
                <line
                  x1={padL}
                  y1={y}
                  x2={W - padR}
                  y2={y}
                  stroke={yt === 0 ? '#cbd5e1' : '#e2e8f0'}
                  strokeWidth={yt === 0 ? '1.1' : '0.9'}
                  strokeDasharray={yt === 0 ? undefined : '3 3'}
                />
                <text x={padL - 7} y={y + 3.5} textAnchor="end" className="bm-svg-tick">
                  {yt}
                </text>
              </g>
            );
          })}

          {/* 95% null interval band */}
          <rect
            x={q025X}
            y={padT}
            width={Math.max(1, q975X - q025X)}
            height={plotH}
            rx="3"
            fill="#ede9fe"
            opacity="0.7"
          >
            <title>95% Permutation Null Interval: {formatPct(dist.q025)} – {formatPct(dist.q975)}</title>
          </rect>
          <line x1={q025X} y1={padT} x2={q025X} y2={padT + plotH} stroke="#c4b5fd" strokeWidth="1" strokeDasharray="2 2" />
          <line x1={q975X} y1={padT} x2={q975X} y2={padT + plotH} stroke="#c4b5fd" strokeWidth="1" strokeDasharray="2 2" />

          {/* Smooth area fill */}
          {areaPath && <path d={areaPath} fill={`url(#bm-area-${uid})`} />}

          {/* Rounded histogram bars */}
          {counts.map((c, i) => {
            const x0 = xScale(edges[i]);
            const x1 = xScale(edges[i + 1]);
            const y = yScale(c);
            const h = Math.max(0, padT + plotH - y);
            const w = Math.max(1.5, x1 - x0 - 1.5);
            return (
              <rect
                key={i}
                className="bm-svg-bar"
                x={x0 + 0.75}
                y={y}
                width={w}
                height={h}
                rx="2"
                fill={`url(#bm-bar-${uid})`}
              >
                <title>
                  Null bin {formatPct(edges[i])}–{formatPct(edges[i + 1])}: {c} of {nPerms.toLocaleString()} permutations
                </title>
              </rect>
            );
          })}

          {/* Null mean line */}
          <line x1={nullX} y1={padT - 2} x2={nullX} y2={padT + plotH} stroke="#475569" strokeWidth="1.5" strokeDasharray="4 3" />
          <g transform={`translate(${clampedNullX}, ${nullLabelY})`}>
            <rect x="-36" y="-8" width="72" height="14" rx="7" fill="#f1f5f9" stroke="#cbd5e1" strokeWidth="0.7" />
            <text x="0" y="2.5" textAnchor="middle" className="bm-svg-null-lbl">
              Null {formatPct(nullMean)}
            </text>
          </g>

          {/* Glowing Observed marker */}
          <line
            x1={obsX}
            y1={padT - 2}
            x2={obsX}
            y2={padT + plotH}
            stroke={obsColor}
            strokeWidth="2.6"
            filter={`url(#bm-glow-${uid})`}
          >
            <title>
              Observed Mean Specificity: {formatPct(obsVal)} (Δ {formatShift(nullStats.meanShift)}, p = {formatPValue(nullStats.pEnrich, nPerms)})
            </title>
          </line>
          <circle cx={obsX} cy={padT + 2} r="3.5" fill={obsColor} stroke="#ffffff" strokeWidth="1.5" />
          <g transform={`translate(${clampedObsX}, ${obsBadgeY})`}>
            <rect x="-40" y="-8" width="80" height="17" rx="8.5" fill={obsBg} stroke={obsColor} strokeWidth="0.9" />
            <text x="0" y="3.5" textAnchor="middle" fontSize="10" fontWeight="700" fill={obsColor} className="bm-svg-num">
              Obs {formatPct(obsVal)}
            </text>
          </g>

          {/* X-axis ticks */}
          {xTicks.map((t, idx) => (
            <g key={idx}>
              <line x1={xScale(t)} y1={padT + plotH} x2={xScale(t)} y2={padT + plotH + 4} stroke="#94a3b8" />
              <text x={xScale(t)} y={padT + plotH + 17} textAnchor="middle" className="bm-svg-tick">
                {formatPct(t)}
              </text>
            </g>
          ))}
          <text x={padL + plotW / 2} y={H - 7} textAnchor="middle" className="bm-svg-axis-title">
            Mean Within-Gene Target Specificity Percentile
          </text>
        </svg>
      </div>
      <div className="bm-null-stats">
        <div>
          <span>Mean Shift Δ (95% CI)</span>
          <strong>
            {formatShift(nullStats.meanShift)} ({formatShift(nullStats.meanShiftCi95?.[0], 1)} to {formatShift(nullStats.meanShiftCi95?.[1], 1)})
          </strong>
        </div>
        <div>
          <span>Empirical p (enrich)</span>
          <strong>{formatPValue(nullStats.pEnrich, nPerms)}</strong>
        </div>
        <div>
          <span>Top-Cell Top-10% OR</span>
          <strong>{formatOR(nullStats.topCellTopDecileOR, nullStats.topCellTopDecileORCi95)}</strong>
        </div>
        <div>
          <span>Set Top-10% OR (p)</span>
          <strong>{formatOR(nullStats.setTopDecileOR)} ({formatPValue(nullStats.setTopDecileP, nPerms)})</strong>
        </div>
      </div>
    </div>
  );
}

/* =========================================================================
 * Publication-Grade SVG Chart 2: Stratification Forest Plot
 * ========================================================================= */
function StratificationForestPlot({ rows, nullKind, nPerms = 1000 }) {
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
  const xMin = Math.min(...allVals, -0.05) - 0.025;
  const xMax = Math.max(...allVals, 0.05) + 0.025;
  const span = Math.max(xMax - xMin, 0.1);

  const rowH = 34;
  const padL = 220;
  const padR = 158;
  const padT = 26;
  const padB = 34;
  const W = 820;
  const H = padT + plottable.length * rowH + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const zeroX = xScale(0);
  const tickValues = [xMin + span * 0.12, 0, xMax - span * 0.12];

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <svg viewBox={`0 0 ${W} ${H}`} className="bm-svg-chart" role="img" aria-label="Stratified mean specificity percentile shift forest plot">
        {/* Orientation cues */}
        <text x={Math.max(padL + 6, zeroX - 8)} y={padT - 10} textAnchor="end" className="bm-svg-cue">
          ← Depleted
        </text>
        <text x={Math.min(W - padR - 6, zeroX + 8)} y={padT - 10} textAnchor="start" className="bm-svg-cue is-pos">
          Enriched →
        </text>

        {/* Alternating row bands */}
        {plottable.map((r, idx) => (
          <rect
            key={`band-${r.key}`}
            x={0}
            y={padT + idx * rowH}
            width={W}
            height={rowH}
            fill={idx % 2 === 0 ? '#faf9ff' : '#ffffff'}
          />
        ))}

        {/* Vertical subtle gridlines */}
        {tickValues.map((tv, i) => (
          <line
            key={`grid-${i}`}
            x1={xScale(tv)}
            y1={padT}
            x2={xScale(tv)}
            y2={H - padB}
            stroke={tv === 0 ? '#64748b' : '#e2e8f0'}
            strokeWidth={tv === 0 ? '1.4' : '0.9'}
            strokeDasharray={tv === 0 ? '4 3' : '2 3'}
          />
        ))}

        {plottable.map((r, idx) => {
          const y = padT + idx * rowH + rowH / 2;
          const n = r[nullKind];
          const cx = xScale(n.meanShift);
          const loX = xScale(n.meanShiftCi95?.[0] ?? n.meanShift);
          const hiX = xScale(n.meanShiftCi95?.[1] ?? n.meanShift);
          const sig = n.qBh != null && n.qBh < 0.05;
          const color = n.meanShift >= 0
            ? (sig ? '#15803d' : '#16a34a')
            : (sig ? '#b91c1c' : '#dc2626');
          const lbl = r.label.length > 26 ? `${r.label.slice(0, 25)}…` : r.label;
          return (
            <g key={r.key} className="bm-svg-row">
              <title>
                {r.label} (n={r.denominators.evaluatedUnits}/{r.denominators.totalUnits}): Δ {formatShift(n.meanShift)} [95% CI {formatShift(n.meanShiftCi95?.[0], 1)} to {formatShift(n.meanShiftCi95?.[1], 1)}], p={formatPValue(n.pEnrich, nPerms)}, q_BH={formatPValue(n.qBh, nPerms)}, OR={formatOR(n.topCellTopDecileOR)}
              </title>
              <text x={padL - 12} y={y + 4} textAnchor="end" className="bm-svg-row-lbl">
                {lbl} <tspan className="bm-svg-row-n">(n={r.denominators.evaluatedUnits})</tspan>
              </text>
              {/* CI whisker */}
              <line x1={loX} y1={y} x2={hiX} y2={y} stroke={color} strokeWidth="2.2" strokeLinecap="round" opacity="0.85" />
              <line x1={loX} y1={y - 5} x2={loX} y2={y + 5} stroke={color} strokeWidth="1.6" strokeLinecap="round" />
              <line x1={hiX} y1={y - 5} x2={hiX} y2={y + 5} stroke={color} strokeWidth="1.6" strokeLinecap="round" />
              {/* Point estimate */}
              {sig && <circle cx={cx} cy={y} r="8" fill={color} opacity="0.16" />}
              <circle cx={cx} cy={y} r={sig ? 5.2 : 4.2} fill={sig ? color : '#ffffff'} stroke={color} strokeWidth="2.2" />
              {/* Right tabular readout */}
              <text x={W - padR + 12} y={y + 4} className="bm-svg-val" fill={sig ? '#0f172a' : '#475569'} fontWeight={sig ? '700' : '500'}>
                {formatShift(n.meanShift)}{sig ? ' *' : ''}
                {n.qBh != null && (
                  <tspan className="bm-svg-row-n"> · q={formatPValue(n.qBh, nPerms)}</tspan>
                )}
              </text>
            </g>
          );
        })}

        {/* Baseline & X-axis ticks */}
        <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#cbd5e1" strokeWidth="1.1" />
        {tickValues.map((tv, i) => (
          <g key={i}>
            <line x1={xScale(tv)} y1={H - padB} x2={xScale(tv)} y2={H - padB + 4} stroke="#94a3b8" />
            <text x={xScale(tv)} y={H - 12} textAnchor="middle" className="bm-svg-tick">
              {tv === 0 ? '0.0 pp' : formatShift(tv, 1)}
            </text>
          </g>
        ))}
        <text x={padL + plotW / 2} y={H - 1} textAnchor="middle" className="bm-svg-axis-title">
          Mean Specificity Percentile Shift vs Matched Null (percentage points, 95% CI; * q_BH &lt; 0.05)
        </text>
      </svg>
    </div>
  );
}

/* =========================================================================
 * Publication-Grade SVG Chart 3: VUS Shift Forest Plot (Design A & Design D)
 * ========================================================================= */
function VusShiftForestPlot({ items, ariaLabel, nPerms = 1000 }) {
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
  const xMin = Math.min(...allVals, -0.04) - 0.018;
  const xMax = Math.max(...allVals, 0.06) + 0.018;
  const span = Math.max(xMax - xMin, 0.08);

  const rowH = 34;
  const padL = 248;
  const padR = 158;
  const padT = 26;
  const padB = 34;
  const W = 820;
  const H = padT + plottable.length * rowH + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const zeroX = xScale(0);
  const tickValues = [xMin + span * 0.12, 0, xMax - span * 0.12];

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <svg viewBox={`0 0 ${W} ${H}`} className="bm-svg-chart" role="img" aria-label={ariaLabel}>
        <text x={Math.max(padL + 6, zeroX - 8)} y={padT - 10} textAnchor="end" className="bm-svg-cue">
          ← Null / Depleted
        </text>
        <text x={Math.min(W - padR - 6, zeroX + 8)} y={padT - 10} textAnchor="start" className="bm-svg-cue is-pos">
          Enriched →
        </text>

        {plottable.map((item, idx) => (
          <rect
            key={`band-${item.id}`}
            x={0}
            y={padT + idx * rowH}
            width={W}
            height={rowH}
            fill={item.isNegativeControl ? '#fffbeb' : idx % 2 === 0 ? '#faf9ff' : '#ffffff'}
          />
        ))}

        {tickValues.map((tv, i) => (
          <line
            key={`g-${i}`}
            x1={xScale(tv)}
            y1={padT}
            x2={xScale(tv)}
            y2={H - padB}
            stroke={tv === 0 ? '#64748b' : '#e2e8f0'}
            strokeWidth={tv === 0 ? '1.4' : '0.9'}
            strokeDasharray={tv === 0 ? '4 3' : '2 3'}
          />
        ))}

        {plottable.map((item, idx) => {
          const y = padT + idx * rowH + rowH / 2;
          const cx = xScale(item.shift);
          const loX = xScale(item.ci95?.[0] ?? item.shift);
          const hiX = xScale(item.ci95?.[1] ?? item.shift);
          const sig = item.p1s != null && item.p1s < 0.05;
          const color = item.isNegativeControl
            ? '#b45309'
            : item.scopeKind === 'umbrella_ndd' || item.scopeKind === 'umbrella_epi'
              ? (item.shift >= 0 ? '#7c3aed' : '#b91c1c')
              : item.shift >= 0
                ? (sig ? '#15803d' : '#16a34a')
                : '#b91c1c';
          const shortLbl = item.label.length > 31 ? `${item.label.slice(0, 30)}…` : item.label;
          return (
            <g key={item.id} className="bm-svg-row">
              <title>
                {item.label} (n={item.n} genes): Δ {formatShift(item.shift)} [95% CI {formatShift(item.ci95?.[0], 1)} to {formatShift(item.ci95?.[1], 1)}], p={formatPValue(item.p1s, nPerms)}
              </title>
              <text x={padL - 12} y={y + 4} textAnchor="end" className="bm-svg-row-lbl" fontWeight={item.isNegativeControl ? '700' : '500'}>
                {shortLbl} <tspan className="bm-svg-row-n">(n={item.n})</tspan>
              </text>
              <line x1={loX} y1={y} x2={hiX} y2={y} stroke={color} strokeWidth="2.2" strokeLinecap="round" opacity="0.85" />
              <line x1={loX} y1={y - 5} x2={loX} y2={y + 5} stroke={color} strokeWidth="1.6" strokeLinecap="round" />
              <line x1={hiX} y1={y - 5} x2={hiX} y2={y + 5} stroke={color} strokeWidth="1.6" strokeLinecap="round" />
              {sig && !item.isNegativeControl && <circle cx={cx} cy={y} r="8" fill={color} opacity="0.16" />}
              <circle cx={cx} cy={y} r={sig ? 5.2 : 4.2} fill={sig ? color : '#ffffff'} stroke={color} strokeWidth="2.2" />
              <text x={W - padR + 12} y={y + 4} className="bm-svg-val" fill={sig ? '#0f172a' : '#475569'} fontWeight={sig ? '700' : '500'}>
                {formatShift(item.shift)}{sig ? ' *' : ''}
                {item.p1s != null && <tspan className="bm-svg-row-n"> · p={formatPValue(item.p1s, nPerms)}</tspan>}
              </text>
            </g>
          );
        })}

        <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#cbd5e1" strokeWidth="1.1" />
        {tickValues.map((tv, i) => (
          <g key={i}>
            <line x1={xScale(tv)} y1={H - padB} x2={xScale(tv)} y2={H - padB + 4} stroke="#94a3b8" />
            <text x={xScale(tv)} y={H - 12} textAnchor="middle" className="bm-svg-tick">
              {tv === 0 ? '0.0 pp' : formatShift(tv, 1)}
            </text>
          </g>
        ))}
        <text x={padL + plotW / 2} y={H - 1} textAnchor="middle" className="bm-svg-axis-title">
          Gene-Level Mean Specificity Percentile Shift vs Matched Null (95% CI; * one-sided p &lt; 0.05)
        </text>
      </svg>
    </div>
  );
}

/* =========================================================================
 * Publication-Grade SVG Chart 4: 3-Atlas Temporal Hold-Out Comparison Bars
 * ========================================================================= */
function VusThreeAtlasComparisonChart({ vusData, cutoffId, activeAtlas, onSelectAtlas, nullMode, nPerms }) {
  const classes = [
    { key: 'class_i_new_genes', label: 'Class (i) New Genes' },
    { key: 'class_ii_new_disease', label: 'Class (ii) New Disease' },
    { key: 'class_iii_new_phenotype_existing_disease', label: 'Class (iii) New Phenotype' },
  ];

  const groups = classes.map(cls => {
    const entries = ATLAS_OPTIONS.map(opt => {
      const s = vusData?.designA_temporalHoldout?.[opt.id]?.cutoffs?.[cutoffId]?.[cls.key];
      if (!s) return null;
      const shift = nullMode === 'branch' ? s.withinBranchNull?.shiftGeneBranch : s.shiftGeneHub;
      const ci95 = nullMode === 'branch' ? s.withinBranchNull?.shiftGeneBranchCi95 : s.shiftGeneHubCi95;
      const p1s = nullMode === 'branch' ? s.withinBranchNull?.pBranchGene1s : s.pHubGene1s;
      if (shift == null || !Number.isFinite(Number(shift))) return null;
      return {
        atlasId: opt.id,
        atlasShort: ATLAS_COMPACT_LABELS[opt.id] || opt.shortLabel,
        shift: Number(shift),
        ci95,
        p1s,
        n: s.nGenesEvaluated,
        color: ATLAS_COLORS[opt.id] || '#7c3aed',
      };
    }).filter(Boolean);
    return { ...cls, entries };
  }).filter(g => g.entries.length > 0);

  if (!groups.length) return null;

  const allVals = [0];
  groups.forEach(g => g.entries.forEach(e => {
    allVals.push(e.shift);
    if (Array.isArray(e.ci95)) allVals.push(e.ci95[0], e.ci95[1]);
  }));
  const xMin = Math.min(...allVals, 0) - 0.008;
  const xMax = Math.max(...allVals, 0.05) + 0.014;
  const span = Math.max(xMax - xMin, 0.06);

  const barH = 18;
  const barGap = 5;
  const groupGap = 16;
  const padL = 170;
  const padR = 148;
  const padT = 22;
  const padB = 34;
  const W = 820;

  let curY = padT;
  const layout = groups.map(g => {
    const startY = curY;
    const h = g.entries.length * barH + Math.max(0, g.entries.length - 1) * barGap;
    curY += h + groupGap;
    return { ...g, startY, h };
  });
  const H = curY - groupGap + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + ((v - xMin) / span) * plotW;
  const zeroX = xScale(0);
  const ticks = [0, xMax * 0.35, xMax * 0.7].filter((v, i, arr) => i === 0 || Math.abs(v - arr[i - 1]) > 0.008);

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <div className="bm-chart-legend-row">
        <span className="bm-chart-legend-title">3-Atlas Hold-Out Comparison ({nullMode === 'branch' ? 'Δ Branch' : 'Δ Hub'})</span>
        <div className="bm-chart-legend-items">
          {ATLAS_OPTIONS.map(opt => (
            <button
              key={opt.id}
              type="button"
              className={`bm-legend-pill ${activeAtlas === opt.id ? 'is-active' : ''}`}
              onClick={() => onSelectAtlas(opt.id)}
            >
              <i className="bm-dot" style={{ background: ATLAS_COLORS[opt.id] }} />
              {opt.shortLabel}
            </button>
          ))}
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="bm-svg-chart" role="img" aria-label="Three-atlas temporal hold-out specificity shift comparison">
        {ticks.map((tv, i) => (
          <line
            key={i}
            x1={xScale(tv)}
            y1={padT - 6}
            x2={xScale(tv)}
            y2={H - padB}
            stroke={tv === 0 ? '#64748b' : '#e2e8f0'}
            strokeWidth={tv === 0 ? '1.3' : '0.9'}
            strokeDasharray={tv === 0 ? undefined : '3 3'}
          />
        ))}

        {layout.map(g => (
          <g key={g.key}>
            <text x={padL - 12} y={g.startY + g.h / 2 + 4} textAnchor="end" className="bm-svg-row-lbl" fontWeight="600">
              {g.label}
            </text>
            {g.entries.map((e, idx) => {
              const y = g.startY + idx * (barH + barGap);
              const isSelected = e.atlasId === activeAtlas;
              const bx = e.shift >= 0 ? zeroX : xScale(e.shift);
              const bw = Math.max(2, Math.abs(xScale(e.shift) - zeroX));
              const loX = xScale(e.ci95?.[0] ?? e.shift);
              const hiX = xScale(e.ci95?.[1] ?? e.shift);
              const textX = Math.max(hiX, xScale(e.shift)) + 8;
              return (
                <g
                  key={e.atlasId}
                  className="bm-svg-interactive"
                  onClick={() => onSelectAtlas(e.atlasId)}
                  style={{ cursor: 'pointer' }}
                >
                  <title>
                    {g.label} · {e.atlasId} (n={e.n} genes): {formatShift(e.shift)} [95% CI {formatShift(e.ci95?.[0], 1)} to {formatShift(e.ci95?.[1], 1)}], p={formatPValue(e.p1s, nPerms)}. Click to inspect atlas.
                  </title>
                  <rect
                    x={bx}
                    y={y}
                    width={bw}
                    height={barH}
                    rx="4"
                    fill={e.color}
                    opacity={isSelected ? '0.94' : '0.45'}
                    stroke={isSelected ? '#2e1065' : 'none'}
                    strokeWidth={isSelected ? '1.1' : '0'}
                  />
                  {/* Whisker */}
                  <line x1={loX} y1={y + barH / 2} x2={hiX} y2={y + barH / 2} stroke="#0f172a" strokeWidth="1.4" opacity={isSelected ? '0.85' : '0.45'} />
                  <line x1={loX} y1={y + 4} x2={loX} y2={y + barH - 4} stroke="#0f172a" strokeWidth="1.2" opacity={isSelected ? '0.85' : '0.45'} />
                  <line x1={hiX} y1={y + 4} x2={hiX} y2={y + barH - 4} stroke="#0f172a" strokeWidth="1.2" opacity={isSelected ? '0.85' : '0.45'} />
                  <text
                    x={Math.min(textX, W - padR + 10)}
                    y={y + barH / 2 + 4}
                    className="bm-svg-val"
                    fill={isSelected ? '#0f172a' : '#64748b'}
                    fontWeight={isSelected ? '700' : '500'}
                  >
                    {formatShift(e.shift)} <tspan className="bm-svg-row-n">({e.atlasShort})</tspan>
                  </text>
                </g>
              );
            })}
          </g>
        ))}

        <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="#cbd5e1" strokeWidth="1.1" />
        {ticks.map((tv, i) => (
          <g key={i}>
            <line x1={xScale(tv)} y1={H - padB} x2={xScale(tv)} y2={H - padB + 4} stroke="#94a3b8" />
            <text x={xScale(tv)} y={H - 12} textAnchor="middle" className="bm-svg-tick">
              {tv === 0 ? '0.0 pp' : formatShift(tv, 1)}
            </text>
          </g>
        ))}
        <text x={padL + plotW / 2} y={H - 1} textAnchor="middle" className="bm-svg-axis-title">
          Click any atlas bar to inspect full hold-out tables · Error bars show 95% bootstrap CI
        </text>
      </svg>
    </div>
  );
}

/* =========================================================================
 * Publication-Grade SVG Chart 5: LOEUF Quartile Lift Column Chart
 * ========================================================================= */
function LoeufLiftBarChart({ rows, nullMode, nPerms }) {
  const uid = useId().replace(/:/g, '');
  if (!rows?.length) return null;

  const items = rows.map(r => {
    const shift = nullMode === 'branch' ? r.stats?.withinBranchNull?.shiftGeneBranch : r.stats?.shiftGeneHub;
    const ci95 = nullMode === 'branch' ? r.stats?.withinBranchNull?.shiftGeneBranchCi95 : r.stats?.shiftGeneHubCi95;
    const p1s = nullMode === 'branch' ? r.stats?.withinBranchNull?.pBranchGene1s : r.stats?.pHubGene1s;
    return {
      key: r.key,
      short: `Q${r.key.replace('.0', '')}`,
      label: r.label,
      n: r.stats?.nGenesEvaluated ?? 0,
      shift: Number(shift ?? 0),
      ci95,
      p1s,
      isUnconstrained: r.key === '3.0' || r.key === '4.0',
    };
  });

  const allVals = [0];
  items.forEach(it => {
    allVals.push(it.shift);
    if (Array.isArray(it.ci95)) allVals.push(it.ci95[0], it.ci95[1]);
  });
  const yMin = Math.min(...allVals, 0) - 0.008;
  const yMax = Math.max(...allVals, 0.06) + 0.016;
  const span = Math.max(yMax - yMin, 0.06);

  const W = 760;
  const H = 235;
  const padL = 56;
  const padR = 24;
  const padT = 32;
  const padB = 46;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const yScale = v => padT + plotH - ((v - yMin) / span) * plotH;
  const zeroY = yScale(0);
  const colW = plotW / items.length;
  const barW = Math.min(76, colW * 0.48);

  const yTicks = [0, 0.02, 0.04, 0.06, 0.08].filter(t => t >= yMin - 0.002 && t <= yMax + 0.002);
  const q3Idx = items.findIndex(it => it.key === '3.0');

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <svg viewBox={`0 0 ${W} ${H}`} className="bm-svg-chart" role="img" aria-label="Class i new genes specificity lift across gnomAD LOEUF quartiles">
        <defs>
          <linearGradient id={`bm-loeuf-hi-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#7c3aed" />
            <stop offset="100%" stopColor="#a78bfa" />
          </linearGradient>
          <linearGradient id={`bm-loeuf-lo-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#64748b" />
            <stop offset="100%" stopColor="#94a3b8" />
          </linearGradient>
        </defs>

        {/* Subtle spotlight for Q3-Q4 less-constrained genes */}
        {q3Idx >= 0 && (
          <g>
            <rect
              x={padL + q3Idx * colW + 4}
              y={padT - 18}
              width={(items.length - q3Idx) * colW - 8}
              height={plotH + 22}
              rx="10"
              fill="#f5f3ff"
              stroke="#ddd6fe"
              strokeWidth="1"
            />
            <text
              x={padL + q3Idx * colW + ((items.length - q3Idx) * colW) / 2}
              y={padT - 5}
              textAnchor="middle"
              fontSize="10.5"
              fontWeight="600"
              fill="#6d28d9"
            >
              Unconstrained Q3–Q4 · Strongest Orthogonal Cell-Type Lift
            </text>
          </g>
        )}

        {/* Horizontal gridlines */}
        {yTicks.map((tv, i) => (
          <g key={i}>
            <line
              x1={padL}
              y1={yScale(tv)}
              x2={W - padR}
              y2={yScale(tv)}
              stroke={tv === 0 ? '#64748b' : '#e2e8f0'}
              strokeWidth={tv === 0 ? '1.3' : '0.9'}
              strokeDasharray={tv === 0 ? undefined : '3 3'}
            />
            <text x={padL - 8} y={yScale(tv) + 3.5} textAnchor="end" className="bm-svg-tick">
              {tv === 0 ? '0 pp' : `+${(tv * 100).toFixed(0)} pp`}
            </text>
          </g>
        ))}

        {/* Columns + CI whiskers */}
        {items.map((it, idx) => {
          const cx = padL + idx * colW + colW / 2;
          const topY = it.shift >= 0 ? yScale(it.shift) : zeroY;
          const barHeight = Math.max(2, Math.abs(yScale(it.shift) - zeroY));
          const loY = yScale(it.ci95?.[0] ?? it.shift);
          const hiY = yScale(it.ci95?.[1] ?? it.shift);
          const sig = it.p1s != null && it.p1s < 0.05;
          return (
            <g key={it.key} className="bm-svg-bar">
              <title>
                {it.label} (n={it.n} genes): Δ {formatShift(it.shift)} [95% CI {formatShift(it.ci95?.[0], 1)} to {formatShift(it.ci95?.[1], 1)}], p={formatPValue(it.p1s, nPerms)}
              </title>
              <rect
                x={cx - barW / 2}
                y={topY}
                width={barW}
                height={barHeight}
                rx="6"
                fill={it.isUnconstrained ? `url(#bm-loeuf-hi-${uid})` : `url(#bm-loeuf-lo-${uid})`}
                opacity={it.key === '1.0' ? '0.68' : '0.92'}
              />
              {/* 95% CI error bar */}
              <line x1={cx} y1={loY} x2={cx} y2={hiY} stroke="#0f172a" strokeWidth="1.7" />
              <line x1={cx - 6} y1={loY} x2={cx + 6} y2={loY} stroke="#0f172a" strokeWidth="1.5" />
              <line x1={cx - 6} y1={hiY} x2={cx + 6} y2={hiY} stroke="#0f172a" strokeWidth="1.5" />
              {/* Value badge above whisker */}
              <text
                x={cx}
                y={Math.min(hiY, topY) - 7}
                textAnchor="middle"
                className="bm-svg-val"
                fill={it.isUnconstrained ? '#5b21b6' : '#0f172a'}
                fontWeight="700"
              >
                {formatShift(it.shift)}{sig ? ' *' : ''}
              </text>
              {/* X-axis quartile label */}
              <text x={cx} y={H - 22} textAnchor="middle" className="bm-svg-row-lbl" fontWeight="700">
                {it.short} {it.key === '1.0' ? '(Constrained)' : it.key === '4.0' ? '(Unconstrained)' : ''}
              </text>
              <text x={cx} y={H - 8} textAnchor="middle" className="bm-svg-tick">
                n={it.n} · p={formatPValue(it.p1s, nPerms)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/* =========================================================================
 * Publication-Grade SVG Chart 6: GenCC Dose-Response Staircase Plot
 * ========================================================================= */
function GenccStaircaseChart({ tiers, nullMode, nPerms }) {
  const uid = useId().replace(/:/g, '');
  if (!tiers?.length) return null;

  const pts = tiers.map(tier => {
    const s = tier.stats;
    const shift = nullMode === 'branch' ? s?.withinBranchNull?.shiftGeneBranch : s?.shiftGeneHub;
    const ci95 = nullMode === 'branch' ? s?.withinBranchNull?.shiftGeneBranchCi95 : s?.shiftGeneHubCi95;
    const p1s = nullMode === 'branch' ? s?.withinBranchNull?.pBranchGene1s : s?.pHubGene1s;
    return {
      key: tier.key,
      shortLabel: tier.shortLabel,
      label: tier.label,
      isNegativeControl: tier.isNegativeControl,
      n: s?.nGenesEvaluated ?? 0,
      shift: Number(shift ?? 0),
      ci95,
      p1s,
      feOr: s?.topDecile?.feOr,
    };
  });

  const allVals = [0];
  pts.forEach(p => {
    allVals.push(p.shift);
    if (Array.isArray(p.ci95)) allVals.push(p.ci95[0], p.ci95[1]);
  });
  const yMin = Math.min(...allVals, -0.03) - 0.014;
  const yMax = Math.max(...allVals, 0.06) + 0.02;
  const span = Math.max(yMax - yMin, 0.08);

  const W = 780;
  const H = 250;
  const padL = 56;
  const padR = 24;
  const padT = 30;
  const padB = 50;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const yScale = v => padT + plotH - ((v - yMin) / span) * plotH;
  const zeroY = yScale(0);
  const stepW = plotW / pts.length;

  // Build staircase step path & area fill
  let stepLineD = '';
  let stepAreaD = '';
  pts.forEach((p, i) => {
    const x0 = padL + i * stepW + 10;
    const x1 = padL + (i + 1) * stepW - 10;
    const y = yScale(p.shift);
    if (i === 0) {
      stepLineD = `M ${x0.toFixed(1)},${y.toFixed(1)} L ${x1.toFixed(1)},${y.toFixed(1)}`;
      stepAreaD = `M ${x0.toFixed(1)},${zeroY.toFixed(1)} L ${x0.toFixed(1)},${y.toFixed(1)} L ${x1.toFixed(1)},${y.toFixed(1)}`;
    } else {
      stepLineD += ` L ${x0.toFixed(1)},${y.toFixed(1)} L ${x1.toFixed(1)},${y.toFixed(1)}`;
      stepAreaD += ` L ${x0.toFixed(1)},${y.toFixed(1)} L ${x1.toFixed(1)},${y.toFixed(1)}`;
    }
    if (i === pts.length - 1) {
      stepAreaD += ` L ${x1.toFixed(1)},${zeroY.toFixed(1)} Z`;
    }
  });

  const yTicks = [-0.04, -0.02, 0, 0.02, 0.04, 0.06, 0.08, 0.1].filter(t => t >= yMin - 0.002 && t <= yMax + 0.002);

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <svg viewBox={`0 0 ${W} ${H}`} className="bm-svg-chart" role="img" aria-label="GenCC validity tier dose-response staircase plot">
        <defs>
          <linearGradient id={`bm-stair-${uid}`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#d97706" stopOpacity="0.12" />
            <stop offset="28%" stopColor="#7c3aed" stopOpacity="0.16" />
            <stop offset="100%" stopColor="#15803d" stopOpacity="0.22" />
          </linearGradient>
        </defs>

        {/* Negative control zone shading */}
        <rect
          x={padL + 2}
          y={padT - 14}
          width={stepW - 4}
          height={plotH + 18}
          rx="8"
          fill="#fffbeb"
          stroke="#fde68a"
          strokeWidth="1"
        />
        <text x={padL + stepW / 2} y={padT - 2} textAnchor="middle" fontSize="10" fontWeight="700" fill="#92400e">
          BUILT-IN NULL CONTROL
        </text>

        {/* Horizontal dashed gridlines & zero line */}
        {yTicks.map((tv, i) => (
          <g key={i}>
            <line
              x1={padL}
              y1={yScale(tv)}
              x2={W - padR}
              y2={yScale(tv)}
              stroke={tv === 0 ? '#475569' : '#e2e8f0'}
              strokeWidth={tv === 0 ? '1.5' : '0.9'}
              strokeDasharray={tv === 0 ? '5 3' : '2 3'}
            />
            <text x={padL - 8} y={yScale(tv) + 3.5} textAnchor="end" className="bm-svg-tick">
              {tv === 0 ? '0 pp' : `${tv > 0 ? '+' : ''}${(tv * 100).toFixed(0)} pp`}
            </text>
          </g>
        ))}

        {/* Staircase area + connecting step line */}
        <path d={stepAreaD} fill={`url(#bm-stair-${uid})`} />
        <path d={stepLineD} fill="none" stroke="#6d28d9" strokeWidth="2.4" strokeLinejoin="round" opacity="0.72" />

        {/* Points, whiskers, and labels */}
        {pts.map((p, idx) => {
          const cx = padL + idx * stepW + stepW / 2;
          const cy = yScale(p.shift);
          const loY = yScale(p.ci95?.[0] ?? p.shift);
          const hiY = yScale(p.ci95?.[1] ?? p.shift);
          const sig = p.p1s != null && p.p1s < 0.05;
          const color = p.isNegativeControl
            ? '#b45309'
            : idx === pts.length - 1
              ? '#15803d'
              : '#7c3aed';
          return (
            <g key={p.key} className="bm-svg-row">
              <title>
                {p.label} (n={p.n} genes): Δ {formatShift(p.shift)} [95% CI {formatShift(p.ci95?.[0], 1)} to {formatShift(p.ci95?.[1], 1)}], p={formatPValue(p.p1s, nPerms)}, FE OR={formatOR(p.feOr)}
              </title>
              <line x1={cx} y1={loY} x2={cx} y2={hiY} stroke={color} strokeWidth="2.2" strokeLinecap="round" />
              <line x1={cx - 6} y1={loY} x2={cx + 6} y2={loY} stroke={color} strokeWidth="1.6" />
              <line x1={cx - 6} y1={hiY} x2={cx + 6} y2={hiY} stroke={color} strokeWidth="1.6" />
              <circle cx={cx} cy={cy} r="9" fill={color} opacity="0.16" />
              <circle cx={cx} cy={cy} r="5.5" fill={color} stroke="#ffffff" strokeWidth="2" />
              <text
                x={cx}
                y={Math.min(hiY, cy) - 8}
                textAnchor="middle"
                className="bm-svg-val"
                fill={color}
                fontWeight="700"
              >
                {formatShift(p.shift)}{sig && !p.isNegativeControl ? ' *' : ''}
              </text>
              <text x={cx} y={H - 24} textAnchor="middle" className="bm-svg-row-lbl" fontWeight={p.isNegativeControl ? '700' : '600'}>
                {p.shortLabel}
              </text>
              <text x={cx} y={H - 9} textAnchor="middle" className="bm-svg-tick">
                n={p.n} · OR {formatOR(p.feOr)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/* =========================================================================
 * Publication-Grade SVG Chart 7: Organ-Branch Horizontal Bar Chart (scBaseCount)
 * ========================================================================= */
function OrganBranchBarChart({ entries, totalCount }) {
  const uid = useId().replace(/:/g, '');
  if (!entries?.length) return null;
  const shown = entries.slice(0, 14);
  const maxVal = Math.max(...shown.map(([, c]) => c), 1);

  const rowH = 26;
  const padL = 232;
  const padR = 96;
  const padT = 10;
  const padB = 26;
  const W = 820;
  const H = padT + shown.length * rowH + padB;
  const plotW = W - padL - padR;
  const xScale = v => padL + (v / maxVal) * plotW;
  const ticks = [0, Math.round(maxVal * 0.33), Math.round(maxVal * 0.67), maxVal];

  return (
    <div className="bm-svg-wrap bm-chart-frame">
      <svg viewBox={`0 0 ${W} ${H}`} className="bm-svg-chart" role="img" aria-label="Newly cell-typed HPO phenotypes by organ system branch">
        <defs>
          <linearGradient id={`bm-org-${uid}`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#6d28d9" />
            <stop offset="100%" stopColor="#8b5cf6" />
          </linearGradient>
        </defs>

        {ticks.map((tv, i) => (
          <g key={i}>
            <line
              x1={xScale(tv)}
              y1={padT}
              x2={xScale(tv)}
              y2={H - padB}
              stroke={tv === 0 ? '#cbd5e1' : '#e2e8f0'}
              strokeWidth={tv === 0 ? '1.1' : '0.9'}
              strokeDasharray={tv === 0 ? undefined : '3 3'}
            />
            <text x={xScale(tv)} y={H - 8} textAnchor="middle" className="bm-svg-tick">
              {tv}
            </text>
          </g>
        ))}

        {shown.map(([branch, cnt], idx) => {
          const y = padT + idx * rowH;
          const bw = Math.max(4, xScale(cnt) - padL);
          const pct = totalCount ? ((100 * cnt) / totalCount).toFixed(1) : null;
          const cleanName = branch.replace(/^Abnormality of (the )?/i, '');
          const shortLbl = cleanName.length > 31 ? `${cleanName.slice(0, 30)}…` : cleanName;
          return (
            <g key={branch} className="bm-svg-bar">
              <title>{branch}: {cnt} newly cell-typed HPO terms{pct ? ` (${pct}%)` : ''}</title>
              <text x={padL - 10} y={y + rowH / 2 + 4} textAnchor="end" className="bm-svg-row-lbl">
                {shortLbl}
              </text>
              <rect
                x={padL}
                y={y + 4}
                width={bw}
                height={rowH - 8}
                rx="4"
                fill={`url(#bm-org-${uid})`}
                opacity={idx < 3 ? '0.96' : '0.78'}
              />
              <text x={padL + bw + 8} y={y + rowH / 2 + 4} className="bm-svg-val" fill="#0f172a" fontWeight="600">
                {cnt} {pct && <tspan className="bm-svg-row-n">({pct}%)</tspan>}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/* =========================================================================
 * TAB 2: Prospective Disease-Gene & VUS Prior Validation
 * ========================================================================= */
function VusPriorPanel({ vusData, vusError, atlas, onAtlasChange, cutoffId, onCutoffChange, genccExclId, onGenccExclChange }) {
  const [params, setParams] = useSearchParams();
  const vusNullMode = params.get('plot') === 'branch' ? 'branch' : 'hub';
  const setVusNullMode = mode => {
    const next = new URLSearchParams(params);
    next.set('plot', mode);
    setParams(next, { replace: true });
  };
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
  const tierSummary = designB.tiers.map(t => `${t.shortLabel} ${formatOR(t.stats.topDecile?.feOr)}`).join(' · ');
  const strongTier = designB.tiers.find(t => t.key === 'strong_definitive')?.stats;
  const doseTests = designB.doseResponseTests;
  const ciprianiStrict = designDRows.find(r => r.cohort === 'cipriani_2025_geneburdenrd' && r.subset === 'triaged_unseen_strict')?.stats;
  const nPerms = vusData.statisticalMethod?.freezeProvenance?.n_perms || 1000;
  const freeze = vusData.statisticalMethod?.freezeProvenance || {};

  const pickShift = stats => (
    effectiveNullMode === 'branch'
      ? {
          shift: stats?.withinBranchNull?.shiftGeneBranch,
          ci95: stats?.withinBranchNull?.shiftGeneBranchCi95,
          p1s: stats?.withinBranchNull?.pBranchGene1s,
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

  const designDPlotItems = designDRows.map(row => ({
    id: row.id,
    label: `${row.study.split('(')[0].trim()}: ${row.label.split('(')[0].trim()}`,
    n: row.stats.nGenesEvaluated,
    scopeKind: row.scopeKind,
    ...pickShift(row.stats),
  }));

  if (!atlasMeta) {
    return (
      <>
        <section className="bm-toolbar" aria-label="Prospective VUS validation controls">
          <div className="bm-toolbar-row">
            <div className="bm-toolbar-group">
              <span className="bm-toolbar-label">Atlas</span>
              <div className="bm-segmented" role="group" aria-label="Select atlas for VUS validation">
                {ATLAS_OPTIONS.map(opt => (
                  <button
                    key={opt.id}
                    type="button"
                    className="bm-seg-btn"
                    aria-pressed={atlas === opt.id}
                    onClick={() => onAtlasChange(opt.id)}
                  >
                    {ATLAS_COMPACT_LABELS[opt.id] || opt.shortLabel}
                  </button>
                ))}
              </div>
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
      {/* Single-Row Unified Control Toolbar */}
      <section className="bm-toolbar" aria-label="Prospective VUS validation controls">
        <div className="bm-toolbar-row">
          <div className="bm-toolbar-group">
            <span className="bm-toolbar-label">Atlas</span>
            <div className="bm-segmented" role="group" aria-label="Select atlas for VUS validation">
              {ATLAS_OPTIONS.map(opt => (
                <button
                  key={opt.id}
                  type="button"
                  className="bm-seg-btn"
                  aria-pressed={atlas === opt.id}
                  onClick={() => onAtlasChange(opt.id)}
                >
                  {ATLAS_COMPACT_LABELS[opt.id] || opt.shortLabel}
                </button>
              ))}
            </div>
          </div>

          <span className="bm-toolbar-divider" aria-hidden="true" />

          <div className="bm-toolbar-group">
            <span className="bm-toolbar-label">Freeze</span>
            <div className="bm-segmented" role="group" aria-label="Select temporal freeze cutoff">
              {VUS_CUTOFF_OPTIONS.map(opt => (
                <button
                  key={opt.id}
                  type="button"
                  className="bm-seg-btn"
                  aria-pressed={cutoffId === opt.id}
                  onClick={() => onCutoffChange(opt.id)}
                >
                  {opt.id.startsWith('v2024') ? 'v2024-08 (Strict)' : 'v2023-04'}
                </button>
              ))}
            </div>
          </div>

          <span className="bm-toolbar-divider" aria-hidden="true" />

          <div className="bm-toolbar-group">
            <span className="bm-toolbar-label">GenCC Excl.</span>
            <div className="bm-segmented" role="group" aria-label="Select GenCC frozen-gene exclusion set">
              {VUS_GENCC_EXCL_OPTIONS.map(opt => (
                <button
                  key={opt.id}
                  type="button"
                  className="bm-seg-btn"
                  aria-pressed={genccExclId === opt.id}
                  onClick={() => onGenccExclChange(opt.id)}
                >
                  {opt.id === 'strict_excl_all_frozen' ? 'Strict (5,193)' : 'v2023+Mat (5,014)'}
                </button>
              ))}
            </div>
          </div>

          <span className="bm-toolbar-divider" aria-hidden="true" />

          <div className="bm-toolbar-group">
            <span className="bm-toolbar-label">Null</span>
            <div className="bm-segmented" role="group" aria-label="Select null model for VUS plots">
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={effectiveNullMode === 'hub'}
                onClick={() => setVusNullMode('hub')}
              >
                Δ Hubness
              </button>
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={effectiveNullMode === 'branch'}
                onClick={() => setVusNullMode('branch')}
              >
                Δ Branch
              </button>
            </div>
          </div>
        </div>
        <div className="bm-toolbar-meta">
          <span>
            <strong>{atlas}</strong>: {atlasMeta.nAtlasGenes.toLocaleString()} genes × {atlasMeta.nAtlasCells} cells · {atlasMeta.nTermsSigPos.toLocaleString()} / {atlasMeta.nTermsTested.toLocaleString()} HPO terms with |C<sub>t</sub>| &gt; 0
          </span>
          <span>
            {VUS_CUTOFF_OPTIONS.find(c => c.id === cutoffId)?.shortLabel} · Plots show {effectiveNullMode === 'branch' ? 'Within-Branch (Δ Branch)' : 'Hubness-Matched (Δ Hub)'}; tables report both.
          </span>
        </div>
      </section>

      {/* Executive KPI Strip */}
      <section className="bm-kpi-grid" aria-label="Gene-level summary">
        {[
          { stats: classI, label: 'Unseen New Genes (Class i)', accent: 'is-violet' },
          { stats: negCtrl, label: 'GenCC Negative Control', accent: 'is-amber', isControl: true },
          { stats: strongTier, label: 'GenCC Strong / Definitive', accent: 'is-emerald' },
          { stats: ciprianiStrict, label: 'Focal Organ Burden (100kGP)', accent: 'is-indigo' },
        ].map(({ stats, label, accent, isControl }) => {
          const picked = pickShift(stats);
          const valClass = isControl ? '' : (picked.shift != null ? (picked.shift >= 0 ? 'is-pos' : 'is-neg') : '');
          return (
            <div className={`bm-kpi ${accent}`} key={label}>
              <span className="bm-kpi-label">{label}</span>
              <span className={`bm-kpi-val ${valClass}`}>{formatShift(picked.shift)}</span>
              <span className="bm-kpi-sub">
                {effectiveNullMode === 'branch' ? 'Δ Branch' : 'Δ Hub'} · n={stats?.nGenesEvaluated ?? '—'} · p={formatPValue(picked.p1s, nPerms)} · FE OR {formatOR(stats?.topDecile?.feOr)}
              </span>
            </div>
          );
        })}
      </section>

      {/* 3-Atlas Hold-Out Comparison Bars */}
      <section className="bm-card" aria-label="Three-atlas temporal hold-out comparison">
        <div className="bm-card-head">
          <div>
            <h2>Cross-Atlas Hold-Out Performance ({VUS_CUTOFF_OPTIONS.find(c => c.id === cutoffId)?.shortLabel})</h2>
            <p>
              Direct side-by-side comparison across all three reference atlases on zero-circularity unseen disease genes (Class i), novel indications (Class ii), and phenotype expansions (Class iii).
            </p>
          </div>
          <span className="bm-pill-tag is-purple">3 Atlases · Zero-Leakage Audit</span>
        </div>
        <VusThreeAtlasComparisonChart
          vusData={vusData}
          cutoffId={cutoffId}
          activeAtlas={atlas}
          onSelectAtlas={onAtlasChange}
          nullMode={effectiveNullMode}
          nPerms={nPerms}
        />
      </section>

      {/* Design (a): Temporal Hold-Out + LOEUF Lift */}
      <section className="bm-card" aria-label="Design A temporal hold-out validation">
        <div className="bm-card-head">
          <div>
            <h2>Design (a): Temporal HPO Hold-Out ({atlas})</h2>
            <p>
              Tests whether cell types <em>C<sub>t</sub></em> inferred strictly from pre-cutoff HPO annotations predict cell-type specificity for genuinely unseen post-cutoff disease genes (Class i), known genes linked to new diseases (Class ii), and new phenotypes on known diseases (Class iii).
            </p>
          </div>
          <span className="bm-pill-tag is-green">{atlas} · Zero-Leakage Audit</span>
        </div>

        <VusShiftForestPlot items={designAPlotItems} ariaLabel="Design A temporal hold-out gene-level specificity shifts" nPerms={nPerms} />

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

        {/* LOEUF Quartile Lift Sub-section */}
        <div className="bm-subsection">
          <div className="bm-card-head" style={{ marginBottom: 10 }}>
            <div>
              <h3>Orthogonality to Sequence Constraint: Class (i) Lift by gnomAD v4.1 LOEUF Quartile</h3>
              <p>
                Less-constrained genes (Q2–Q4, higher LOEUF) exhibit stronger cell-type specificity shifts than ultra-constrained Q1 genes (often ubiquitously expressed chromatin/housekeeping genes), demonstrating orthogonal value where constraint-only filters have weaker signal.
              </p>
            </div>
            <span className="bm-pill-tag is-blue">Class (i) New Genes · {atlas}</span>
          </div>

          <LoeufLiftBarChart rows={loeufRows} nullMode={effectiveNullMode} nPerms={nPerms} />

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

      {/* Design (b): GenCC Dose-Response Staircase & Negative Control */}
      <section className="bm-card" aria-label="Design B GenCC dose-response and built-in negative control">
        <div className="bm-card-head">
          <div>
            <h2>Design (b): GenCC Validity Dose-Response Staircase &amp; Built-In Negative Control</h2>
            <p>
              The selected exclusion rule determines which genes remain in each GenCC tier.
              These comparisons concern gene–disease evidence. Individual variants have not been evaluated here.
            </p>
          </div>
          <span className="bm-pill-tag is-warn">Built-In Null Calibration</span>
        </div>

        <div className="bm-inline-callout" role="note">
          <strong>Fixed-effects odds ratios by tier:</strong> {tierSummary || 'Unavailable'}.{' '}
          <span>
            Negative control: Δ Hub {formatShift(negCtrl?.shiftGeneHub)} · Δ Branch {formatShift(negCtrl?.withinBranchNull?.shiftGeneBranch)}
            {' '}(one-sided p={formatPValue(negCtrl?.withinBranchNull?.pBranchGene1s, nPerms)}) · FE OR {formatOR(negCtrl?.topDecile?.feOr, negCtrl?.topDecile?.feOrCi95)}.
          </span>
          {isScbc && (
            <p className="bm-callout-caveat">
              The control can show residual enrichment. A non-significant shift cannot establish equivalence to zero. Compare both exclusion rules.
            </p>
          )}
        </div>

        {doseTests && (
          <div className="bm-vus-trend-bar">
            <div>
              <span>Jonckheere–Terpstra trend</span>
              <strong>AUC = {Number(doseTests.jt_auc).toFixed(3)} (p = {formatPValue(doseTests.p_jt_1s, 100000)})</strong>
            </div>
            <div>
              <span style={{ whiteSpace: 'nowrap' }}>Spearman Rank <span style={{ textTransform: 'none' }}>ρ</span></span>
              <strong>ρ = {Number(doseTests.spearman_rho).toFixed(3)} (p = {formatPValue(doseTests.p_spearman_1s, 100000)})</strong>
            </div>
            <div>
              <span>Limited (VUS) − Neg Control</span>
              <strong>{formatShift(doseTests.limited_minus_neg_control_shift)} (MWU p = {formatPValue(doseTests.p_limited_gt_neg_control_mwu_1s, 100000)})</strong>
            </div>
            <div>
              <span>Strong/Def − Neg Control</span>
              <strong>{formatShift(doseTests.strong_minus_neg_control_shift)} (MWU p = {formatPValue(doseTests.p_strong_gt_neg_control_mwu_1s, 100000)})</strong>
            </div>
            <div>
              <span>Neg Control vs Zero</span>
              <strong>t p = {Number(doseTests.neg_control_vs_zero_ttest_2s).toFixed(3)} · Wilcoxon p = {Number(doseTests.neg_control_vs_zero_wilcoxon_2s).toFixed(3)}</strong>
            </div>
          </div>
        )}

        <GenccStaircaseChart tiers={designB.tiers} nullMode={effectiveNullMode} nPerms={nPerms} />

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

        <VusShiftForestPlot items={designDPlotItems} ariaLabel="Design D expression-unbiased discovery cohort specificity shifts" nPerms={nPerms} />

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
              Stage 1 evaluates the cell-type specificity prior at the gene–phenotype level across public temporal hold-outs, GenCC validity tiers (with built-in negative control), and published rare-variant burden tables. The planned Stage 2 evaluation tests whether combining cell-type specificity with individual-level rare-variant pathogenicity scores improves diagnostic VUS and novel disease-gene prioritization in Genomics England using the <code>Genepy_GEL_V3</code> gene-level rare-variant burden matrix (followed by UK Biobank RAP replication when available).
            </p>
          </div>
          <div className="bm-hero-actions">
            <Link className="bm-btn is-primary" to="/discover">Open Gene Discovery →</Link>
            <Link className="bm-btn" to="/evidence">Curated Evidence Workbench →</Link>
          </div>
        </div>

        <div className="bm-subsection">
          <h3>Explicit Methodological Limitations &amp; Provenance</h3>
          <ul className="bm-vus-list">
            <li>Rare or developmental populations can be absent. All three atlases omit some noncoding genes.</li>
            <li>The July 2024 association matrix includes 96 genes added after April 2023. Inspect the conservative hold-out before interpreting the earlier cut-off.</li>
            <li>Random cells matched on the number of phenotype associations can still have different baseline specificity. Inspect negative controls for each comparison.</li>
            <li>Broad neurological phenotype results vary across atlases. Gene-level performance does not establish patient-level diagnostic value.</li>
            <li>The downloadable source summary preserves the originating analysis and its interpretation. The control estimates above qualify its calibration claims.</li>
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

/* =========================================================================
 * TAB 3: scBaseCount New Cell Types
 * ========================================================================= */
function ScBaseCountComparisonPanel({ scbcData, scbcLoading, onSwitchTab }) {
  const [newlyMode, setNewlyMode] = useState('shared');
  const [selectedExampleHpo, setSelectedExampleHpo] = useState('HP:0001250');
  const [tissueQuery, setTissueQuery] = useState('');
  const [tissueSort, setTissueSort] = useState('total_pos_associations');

  if (scbcLoading) {
    return (
      <div className="bm-status-banner" role="status">
        Loading CellWeaver scBaseCount comparison snapshot (<code>scbasecountComparison.json</code>)…
      </div>
    );
  }

  if (scbcData?.atlasIdentity && scbcData.primaryPortalComparison?.newly_celltyped_hpo_phenotypes && scbcData.existingAtlases) {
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
    const newlyTotalForMode = newlyMode === 'shared'
      ? newly.shared_tested_in_descartes_or_hcl_with_zero_pos_there
      : newly.total_newly_celltyped;
    const newlyExamples = newlyMode === 'shared'
      ? (newly.top_30_examples_shared_tested || [])
      : (newly.top_30_examples_all || []);

    const allTissues = Object.entries(primary.tissue_population_summary || {})
      .map(([tissue, stats]) => ({ tissue, ...stats }));
    const maxTissueAssoc = Math.max(...allTissues.map(t => t.total_pos_associations || 0), 1);
    const filteredTissues = allTissues
      .filter(t => !tissueQuery.trim() || t.tissue.replaceAll('_', ' ').toLowerCase().includes(tissueQuery.trim().toLowerCase()))
      .sort((a, b) => {
        if (tissueSort === 'tissue') return a.tissue.localeCompare(b.tissue);
        return (b[tissueSort] || 0) - (a[tissueSort] || 0);
      });

    const basePopCount = existing.DescartesHuman_plus_HumanCellLandscape_union?.total_populations || 201;
    const totalPopCount = union3.total_populations_across_3_atlases || 1427;
    const expansionFactor = (totalPopCount / Math.max(basePopCount, 1)).toFixed(1);
    const sharedBasePct = shared.n_shared_tested_hpos && shared.Descartes_or_HCL_pos_hpos != null
      ? ((100 * shared.Descartes_or_HCL_pos_hpos) / shared.n_shared_tested_hpos).toFixed(1)
      : '90.8';
    const sharedUnionPct = shared.n_shared_tested_hpos && shared.union_3_atlases_pos_hpos != null
      ? ((100 * shared.union_3_atlases_pos_hpos) / shared.n_shared_tested_hpos).toFixed(1)
      : '99.4';

    return (
      <>
        {/* Bold 7.1× Expansion Hero Strip */}
        <section className="bm-expansion-strip" aria-label="scBaseCount 7.1x expansion metrics">
          <div className="bm-exp-stat is-highlight">
            <span className="bm-exp-eyebrow">Population Expansion</span>
            <strong>{expansionFactor}×</strong>
            <span className="bm-exp-detail">
              {basePopCount.toLocaleString()} → {totalPopCount.toLocaleString()} populations ({identity.totalCells ? `${(identity.totalCells / 1e6).toFixed(1)}M` : '26.1M'} cells · {identity.uniqueTissues ?? 42} tissues)
            </span>
          </div>
          <div className="bm-exp-stat">
            <span className="bm-exp-eyebrow">Newly Cell-Typed HPOs</span>
            <strong className="is-luminous">+{(newly.total_newly_celltyped?.toLocaleString() ?? '791')}</strong>
            <span className="bm-exp-detail">
              {(newly.shared_tested_in_descartes_or_hcl_with_zero_pos_there?.toLocaleString() ?? '628')} previously 0-hit + {(newly.not_tested_in_descartes_or_hcl?.toLocaleString() ?? '163')} newly tested
            </span>
          </div>
          <div className="bm-exp-stat">
            <span className="bm-exp-eyebrow">Shared HPO Coverage</span>
            <strong>{sharedBasePct}% → {sharedUnionPct}%</strong>
            <span className="bm-exp-detail">
              {(shared.Descartes_or_HCL_pos_hpos?.toLocaleString() ?? '6,599')} → {(shared.union_3_atlases_pos_hpos?.toLocaleString() ?? '7,226')} of {(shared.n_shared_tested_hpos?.toLocaleString() ?? '7,270')} shared HPOs
            </span>
          </div>
          <div className="bm-exp-stat">
            <span className="bm-exp-eyebrow">3-Atlas Phenotype Union</span>
            <strong>{(union3.hpo_terms_with_pos_sig_union_3_atlases?.toLocaleString() ?? '10,362')}</strong>
            <span className="bm-exp-detail">
              Up from {(union3.hpo_terms_with_pos_sig_descartes_or_hcl?.toLocaleString() ?? '9,571')} · {(primary.positive_sig_pairs?.toLocaleString() ?? '—')} pos pairs · OLS {ols.portal_active_min_genes4?.passed ? '✓' : '—'}
            </span>
          </div>
        </section>

        {/* Cross-Atlas Coverage Comparison */}
        <section className="bm-card" aria-label="Cross-atlas coverage comparison">
          <div className="bm-card-head">
            <div>
              <h2>Coverage Across Three Reference Atlases</h2>
              <p>
                Compares <strong>CellWeaver_scBaseCount</strong> (<code>{identity.releaseName || 'unspecified release'}</code>) against <strong>DescartesHuman</strong> and <strong>HumanCellLandscape</strong> on both full portal HPOs and the {(shared.n_shared_tested_hpos?.toLocaleString() ?? '—')} HPO terms tested across all three atlases.
              </p>
            </div>
            <div className="bm-hero-actions">
              <button
                type="button"
                className="bm-btn is-primary"
                onClick={() => onSwitchTab('therapy')}
              >
                Therapy Benchmark →
              </button>
              <button
                type="button"
                className="bm-btn"
                onClick={() => onSwitchTab('vus-prior')}
              >
                VUS Prior →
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
                  <th className="num">Shared-Tested Pos HPOs (n={(shared.n_shared_tested_hpos?.toLocaleString() ?? '—')})</th>
                  <th className="num">Positive Sig Pairs</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>DescartesHuman</strong> <span className="bm-pill-tag">Fetal · 15 organs</span></td>
                  <td className="num">{(existing.DescartesHuman?.total_populations?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(existing.DescartesHuman?.tested_hpo_terms?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(existing.DescartesHuman?.hpo_terms_with_pos_sig?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(shared.DescartesHuman_pos_hpos?.toLocaleString() ?? '—')} ({shared.n_shared_tested_hpos && shared.DescartesHuman_pos_hpos != null ? (100 * shared.DescartesHuman_pos_hpos / shared.n_shared_tested_hpos).toFixed(1) : '—'}%)</td>
                  <td className="num">{(existing.DescartesHuman?.positive_sig_pairs?.toLocaleString() ?? '—')}</td>
                </tr>
                <tr>
                  <td><strong>HumanCellLandscape</strong> <span className="bm-pill-tag">Fetal/Adult</span></td>
                  <td className="num">{(existing.HumanCellLandscape?.total_populations?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(existing.HumanCellLandscape?.tested_hpo_terms?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(existing.HumanCellLandscape?.hpo_terms_with_pos_sig?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(shared.HumanCellLandscape_pos_hpos?.toLocaleString() ?? '—')} ({shared.n_shared_tested_hpos && shared.HumanCellLandscape_pos_hpos != null ? (100 * shared.HumanCellLandscape_pos_hpos / shared.n_shared_tested_hpos).toFixed(1) : '—'}%)</td>
                  <td className="num">{(existing.HumanCellLandscape?.positive_sig_pairs?.toLocaleString() ?? '—')}</td>
                </tr>
                <tr>
                  <td><strong>Descartes + HCL Union</strong> <span className="bm-pill-tag">Baseline 2 Atlases</span></td>
                  <td className="num">{(existing.DescartesHuman_plus_HumanCellLandscape_union?.total_populations?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(existing.DescartesHuman_plus_HumanCellLandscape_union?.tested_hpo_terms_union?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(existing.DescartesHuman_plus_HumanCellLandscape_union?.hpo_terms_with_pos_sig_union?.toLocaleString() ?? '—')}</td>
                  <td className="num">{(shared.Descartes_or_HCL_pos_hpos?.toLocaleString() ?? '—')} ({sharedBasePct}%)</td>
                  <td className="num">—</td>
                </tr>
                <tr className="bm-row-highlight">
                  <td><strong>CellWeaver_scBaseCount</strong> <span className="bm-pill-tag is-purple">Live · 42 Tissues</span></td>
                  <td className="num"><strong>{(primary.total_populations?.toLocaleString() ?? '—')}</strong></td>
                  <td className="num">{(primary.tested_hpo_terms?.toLocaleString() ?? '—')}</td>
                  <td className="num"><strong>{(primary.hpo_terms_with_pos_sig?.toLocaleString() ?? '—')}</strong></td>
                  <td className="num"><strong>{(shared.CellWeaver_scBaseCount_pos_hpos?.toLocaleString() ?? '—')} ({shared.n_shared_tested_hpos && shared.CellWeaver_scBaseCount_pos_hpos != null ? (100 * shared.CellWeaver_scBaseCount_pos_hpos / shared.n_shared_tested_hpos).toFixed(1) : '—'}%)</strong></td>
                  <td className="num"><strong>{(primary.positive_sig_pairs?.toLocaleString() ?? '—')}</strong></td>
                </tr>
                <tr>
                  <td><strong>3-Atlas Portal Union</strong> <span className="bm-pill-tag is-green">+{(newly.total_newly_celltyped?.toLocaleString() ?? '—')} HPOs</span></td>
                  <td className="num"><strong>{(union3.total_populations_across_3_atlases?.toLocaleString() ?? '—')}</strong></td>
                  <td className="num">{((existing.DescartesHuman_plus_HumanCellLandscape_union?.tested_hpo_terms_union || 0) + (newly.not_tested_in_descartes_or_hcl || 0)).toLocaleString()}</td>
                  <td className="num"><strong>{(union3.hpo_terms_with_pos_sig_union_3_atlases?.toLocaleString() ?? '—')}</strong></td>
                  <td className="num"><strong>{(shared.union_3_atlases_pos_hpos?.toLocaleString() ?? '—')} ({sharedUnionPct}%)</strong></td>
                  <td className="num">—</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div className="bm-provenance" style={{ marginTop: 12 }}>
            <span>Matched 2024-07-10 freeze sensitivity: <code>{(matched.hpo_terms_with_pos_sig?.toLocaleString() ?? '—')} / {(matched.tested_hpo_terms?.toLocaleString() ?? '—')}</code> pos HPOs (3-atlas union: <code>{(matched.union_three_atlases?.hpo_terms_with_pos_sig_union_3_atlases?.toLocaleString() ?? '—')}</code>)</span>
            <span>Gene mapping audit: <code>{(mappingAudit.mapped_keep_1_count?.toLocaleString() ?? '—')} / {(mappingAudit.gene_filter_keep_1_rows?.toLocaleString() ?? '—')}</code> mapped</span>
            <span>OLS max abs error: <code>{ols.portal_active_min_genes4?.max_abs_err_p != null ? Number(ols.portal_active_min_genes4.max_abs_err_p).toExponential(1) : '—'}</code></span>
          </div>
        </section>

        {/* Refined 3-Atlas Flagship Resolution Cards with inline -log10(q) strength bars */}
        {examples.length > 0 && activeExample && (
          <section className="bm-card" aria-label="Cellular resolution gain across flagship clinical phenotypes">
            <div className="bm-card-head">
              <div>
                <h2>Fine-Lineage Resolution Gains Across Flagship Clinical Phenotypes</h2>
                <p>
                  Side-by-side top positively associated cell types (<em>q</em> &lt; 0.05) with inline <code>-log10(q)</code> strength bars showing how 1,226 organ × fine populations resolve specific cortical layers, ventricular cardiomyocytes, retinal rods/cones, inner-ear, intestinal, and renal lineages.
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
                { key: 'DescartesHuman', title: 'DescartesHuman', sub: '77 fetal populations', rows: activeExample.DescartesHuman?.top_5 || [], count: activeExample.DescartesHuman?.n_pos_sig ?? 0 },
                { key: 'HumanCellLandscape', title: 'HumanCellLandscape', sub: '124 adult/fetal populations', rows: activeExample.HumanCellLandscape?.top_5 || [], count: activeExample.HumanCellLandscape?.n_pos_sig ?? 0 },
                { key: 'CellWeaver_scBaseCount', title: 'CellWeaver scBaseCount', sub: '1,226 organ × fine populations', rows: (activeExample.CellWeaver_scBaseCount?.top_10 || []).slice(0, 6), count: activeExample.CellWeaver_scBaseCount?.n_pos_sig ?? 0, featured: true },
              ].map(col => {
                const maxStrength = Math.max(...col.rows.map(r => negLog10Q(r.q)), 4);
                return (
                  <div key={col.key} className={`bm-scbc-tile ${col.featured ? 'is-featured' : ''}`}>
                    <div className="bm-scbc-tile-head">
                      <div>
                        <h3>{col.title}</h3>
                        <span className="bm-control-note">{col.sub}</span>
                      </div>
                      <span className={`bm-pill-tag ${col.featured ? 'is-purple' : ''}`}>
                        {col.count} pos
                      </span>
                    </div>
                    {col.rows.length > 0 ? (
                      <ul className="bm-res-list">
                        {col.rows.map((r, i) => {
                          const score = negLog10Q(r.q);
                          const barPct = Math.max(8, Math.min(100, (score / maxStrength) * 100));
                          return (
                            <li key={`${col.key}-${r.cell}-${i}`} className="bm-res-item">
                              <div className="bm-res-row-top">
                                <Link
                                  className="bm-res-cell-link"
                                  to={`/celltype?cell=${encodeURIComponent(r.cell)}&jump=${encodeURIComponent(r.cell)}&atlas=${encodeURIComponent(col.key)}&db_type=${encodeURIComponent(col.key)}`}
                                >
                                  {r.cell.replaceAll('_', ' ')}
                                </Link>
                                <span className="bm-res-metrics">
                                  {r.q === 0 ? 'q=0' : `q=${Number(r.q).toExponential(1)}`} · β={Number(r.estimate).toFixed(2)}
                                </span>
                              </div>
                              <div
                                className="bm-res-bar-track"
                                title={`-log10(q) ≈ ${r.q === 0 ? '>30' : score.toFixed(1)} · β = ${Number(r.estimate).toFixed(3)}`}
                              >
                                <div
                                  className={`bm-res-bar-fill ${col.featured ? 'is-violet' : ''}`}
                                  style={{ width: `${barPct}%` }}
                                />
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    ) : (
                      <p className="bm-control-note">No positive q &lt; 0.05 cells in this atlas.</p>
                    )}
                    <div className="bm-scbc-tile-foot">
                      <Link
                        to={`/phenotype?hpo=${encodeURIComponent(activeExample.hpo_id)}&jump=${encodeURIComponent(activeExample.hpo_id)}&atlas=${encodeURIComponent(col.key)}&db_type=${encodeURIComponent(col.key)}`}
                      >
                        Open {activeExample.hpo_id} in Phenotype Explorer →
                      </Link>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* Organ-Branch Horizontal Bar Chart of Newly Cell-Typed HPOs */}
        <section className="bm-card" aria-label="Newly cell-typed HPO phenotypes">
          <div className="bm-card-head">
            <div>
              <h2>Newly Cell-Typed HPO Phenotypes by Organ Branch (+{(newly.total_newly_celltyped?.toLocaleString() ?? '791')} Terms)</h2>
              <p>
                Clinical HPO terms gaining significant positive cell-type enrichment (<em>q</em> &lt; 0.05) in <code>CellWeaver_scBaseCount</code> where neither DescartesHuman nor HumanCellLandscape had a significant positive association.
              </p>
            </div>
            <div className="bm-segmented" role="group" aria-label="Filter newly cell-typed HPO scope">
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={newlyMode === 'shared'}
                onClick={() => setNewlyMode('shared')}
              >
                Previously tested ({(newly.shared_tested_in_descartes_or_hcl_with_zero_pos_there?.toLocaleString() ?? '—')})
              </button>
              <button
                type="button"
                className="bm-seg-btn"
                aria-pressed={newlyMode === 'all'}
                onClick={() => setNewlyMode('all')}
              >
                All gains ({(newly.total_newly_celltyped?.toLocaleString() ?? '—')})
              </button>
            </div>
          </div>

          <OrganBranchBarChart entries={branchEntries} totalCount={newlyTotalForMode} />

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

        {/* Searchable 42-Tissue Coverage Table */}
        {allTissues.length > 0 && (
          <section className="bm-card" aria-label="42-tissue CellWeaver scBaseCount coverage">
            <div className="bm-card-head">
              <div>
                <h2>Whole-Body Tissue Coverage ({allTissues.length} Tissues · {(identity.totalPopulations?.toLocaleString() ?? '—')} Populations)</h2>
                <p>
                  Every single tissue and all 1,226 organ × fine cell-type populations carry at least one significant positive rare-disease HPO association (<em>q</em> &lt; 0.05).
                </p>
              </div>
              <span className="bm-pill-tag is-green">100% Populations Active</span>
            </div>

            <div className="bm-filter-bar">
              <input
                type="search"
                placeholder="Filter 42 tissues (e.g. brain, heart, kidney, eye, liver)…"
                value={tissueQuery}
                onChange={e => setTissueQuery(e.target.value)}
                aria-label="Filter tissues"
              />
              <select
                value={tissueSort}
                onChange={e => setTissueSort(e.target.value)}
                aria-label="Sort tissue table"
              >
                <option value="total_pos_associations">Sort: Positive HPO Associations</option>
                <option value="total_populations">Sort: Fine Populations</option>
                <option value="tissue">Sort: Tissue Name (A–Z)</option>
              </select>
              <span className="bm-control-note">
                Showing {filteredTissues.length} of {allTissues.length} tissues
              </span>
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
                  {filteredTissues.map(row => {
                    const barW = Math.max(3, ((row.total_pos_associations || 0) / maxTissueAssoc) * 100);
                    return (
                      <tr key={row.tissue}>
                        <td><strong>{row.tissue.replaceAll('_', ' ')}</strong></td>
                        <td className="num">{row.total_populations?.toLocaleString() ?? '—'}</td>
                        <td className="num">{row.pos_sig_populations?.toLocaleString() ?? '—'}</td>
                        <td className="num">
                          <div className="bm-inline-metric-bar">
                            <span>{row.total_pos_associations?.toLocaleString() ?? '—'}</span>
                            <div className="bm-mini-bar-track">
                              <div className="bm-mini-bar-fill" style={{ width: `${barW}%` }} />
                            </div>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {!filteredTissues.length && (
                    <tr>
                      <td colSpan={4}>No tissues match &ldquo;{tissueQuery}&rdquo;.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </>
    );
  }

  return <p role="alert">The CellWeaver comparison snapshot could not be loaded. Reload to retry.</p>;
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

/* =========================================================================
 * MAIN BENCHMARK PAGE
 * ========================================================================= */
export default function BenchmarkPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const baseState = useMemo(() => parseBenchmarkParams(searchParams), [searchParams]);
  const rawTab = searchParams.get('tab');
  const state = useMemo(
    () => (rawTab === 'mechanistic' ? { ...baseState, tab: 'mechanistic' } : baseState),
    [baseState, rawTab],
  );
  const crossAtlasMetric = parseCrossAtlasMetric(searchParams.get('xmetric'));

  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [vusData, setVusData] = useState(null);
  const [vusError, setVusError] = useState(null);
  const [scbcData, setScbcData] = useState(null);
  const [scbcLoading, setScbcLoading] = useState(true);
  const [mechData, setMechData] = useState(null);
  const [mechError, setMechError] = useState(null);
  const selected = (key, options) => options.find(o => o.id === searchParams.get(key))?.id || options[0].id;
  const vusCutoff = selected('freeze', VUS_CUTOFF_OPTIONS);
  const vusGenccExcl = selected('exclusion', VUS_GENCC_EXCL_OPTIONS);
  const setVusOption = (key, value) => {
    const next = new URLSearchParams(searchParams);
    next.set(key, value);
    setSearchParams(next, { replace: true });
  };
  const setVusCutoff = value => setVusOption('freeze', value);
  const setVusGenccExcl = value => setVusOption('exclusion', value);
  const setCrossAtlasMetric = value => setVusOption('xmetric', parseCrossAtlasMetric(value));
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
    fetch('/data/evidence/mechanisticBenchmark.json')
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(json => {
        if (!cancelled) setMechData(json);
      })
      .catch(err => {
        if (!cancelled) setMechError(err.message || 'Unable to load mechanistic benchmark snapshot');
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
    const params = serializeBenchmarkParams({
      ...next,
      tab: next.tab === 'mechanistic' ? 'therapy' : next.tab,
    });
    if (next.tab === 'mechanistic') {
      params.set('tab', 'mechanistic');
    }
    for (const key of ['plot', 'freeze', 'exclusion', 'xmetric']) {
      if (searchParams.has(key)) params.set(key, searchParams.get(key));
    }
    setSearchParams(params, { replace: true });
  };

  const cohortResult = useMemo(() => getCohortResult(data, state), [data, state]);
  const overall = useMemo(() => getOverallStratum(data, state), [data, state]);
  const nonCircOverall = useMemo(() => cohortResult?.overall?.non_circular || null, [cohortResult]);
  const circOverall = useMemo(() => cohortResult?.overall?.circular_disease_gene || null, [cohortResult]);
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
    if (state.tab === 'mechanistic') {
      const csv = mechanisticToCsv(mechData, state.atlas);
      triggerDownload(`mechanistic-benchmark-${state.atlas}.csv`, csv, 'text/csv;charset=utf-8');
      return;
    }
    const csv = drilldownToCsv(filteredRows, state.atlas);
    triggerDownload(`therapy-benchmark-${state.cohort}-${state.atlas}-${state.circularity}.csv`, csv, 'text/csv;charset=utf-8');
  };

  const handleExportJson = () => {
    if (state.tab === 'mechanistic') {
      const obj = buildMechanisticExportJson(mechData, {
        tab: 'mechanistic',
        atlas: state.atlas,
        nullKind: state.nullKind,
        xmetric: crossAtlasMetric,
      });
      triggerDownload(
        `mechanistic-benchmark-${state.atlas}.json`,
        JSON.stringify(obj, null, 2) + '\n',
        'application/json;charset=utf-8',
      );
      return;
    }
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

  const fullDenom = cohortResult?.overall?.all?.denominators || denom;
  const denomTotal = Math.max(fullDenom?.totalUnits || 1, 1);

  const headerCopy = {
    therapy: {
      title: 'Status-Blind Therapy Benchmark',
      sub: 'Compare target-gene cell specificity against 1,000 matched permutations across 3 atlases. Enrichment alone cannot predict treatment response.',
    },
    'vus-prior': {
      title: 'Prospective Disease-Gene & VUS Prior',
      sub: 'Zero-circularity temporal hold-outs, GenCC validity dose-response with null control, and rare-variant discovery cohorts. Variant classification remains untested.',
    },
    scbasecount: {
      title: 'scBaseCount New Cell Types & Resolution',
      sub: 'Whole-body 42-tissue expansion (1,226 populations, 26.1M cells). Separates new coverage from additional positive associations.',
    },
    mechanistic: {
      title: 'Causal & Mechanistic Clinical Trial Benchmark',
      sub: 'Preregistered 5-pillar suite: LOGO monogenic rescue, blind 86/86 mechanism control, 3×3 cross-atlas transfer, modality/decade-matched trials, and posted CT.gov primary endpoints.',
    },
  }[state.tab];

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
          {/* Compact Executive Header (~96px tall) */}
          <section className="bm-exec-header" aria-label="Benchmark overview">
            <div className="bm-exec-left">
              <div className="bm-exec-title-row">
                <span className="bm-kicker">Evidence Benchmark</span>
                <h1>{headerCopy.title}</h1>
              </div>
              <p>{headerCopy.sub}</p>
            </div>
            <div className="bm-hero-actions">
              <button type="button" className="bm-btn bm-btn-dark" onClick={handleCopyShareUrl}>
                {copiedUrl ? 'Copied ✓' : 'Share'}
              </button>
              {state.tab === 'scbasecount' && (
                <Link className="bm-btn is-primary" to="/phenotype">Browse gains →</Link>
              )}
              {(state.tab === 'scbasecount' || state.tab === 'vus-prior') && (
                <a
                  className="bm-btn bm-btn-dark"
                  download
                  href={state.tab === 'scbasecount' ? '/data/evidence/scbasecountComparison.json' : '/data/evidence/vusPriorSummary.json'}
                >
                  Download JSON
                </a>
              )}
              {state.tab === 'therapy' && (
                <>
                  <button type="button" className="bm-btn bm-btn-dark" onClick={handleExportCsv} disabled={!data}>
                    Export CSV ({filteredRows.length.toLocaleString()})
                  </button>
                  <button type="button" className="bm-btn is-primary" onClick={handleExportJson} disabled={!data}>
                    Export JSON
                  </button>
                </>
              )}
              {state.tab === 'mechanistic' && (
                <>
                  <button type="button" className="bm-btn bm-btn-dark" onClick={handleExportCsv} disabled={!mechData}>
                    Export CSV
                  </button>
                  <button type="button" className="bm-btn is-primary" onClick={handleExportJson} disabled={!mechData}>
                    Export JSON
                  </button>
                </>
              )}
            </div>
          </section>

          {/* Sleek 3-Tab Pill Navigation + Inline Methodological Disclosure Pill */}
          <div className="bm-nav-strip">
            <nav className="bm-pill-tabs" role="tablist" aria-label="Benchmark modules">
              <button
                type="button"
                role="tab"
                aria-selected={state.tab === 'therapy'}
                className="bm-pill-tab"
                onClick={() => updateState({ tab: 'therapy' })}
              >
                <span>Status-Blind Therapy Benchmark</span>
                <span className="bm-tab-badge">{nPerms.toLocaleString()} perms</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={state.tab === 'vus-prior'}
                className="bm-pill-tab"
                onClick={() => updateState({ tab: 'vus-prior' })}
              >
                <span>Prospective VUS Prior</span>
                <span className="bm-tab-badge">3 Atlases</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={state.tab === 'scbasecount'}
                className="bm-pill-tab"
                onClick={() => updateState({ tab: 'scbasecount' })}
              >
                <span>scBaseCount New Cell Types</span>
                <span className="bm-tab-badge is-accent">7.1×</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={state.tab === 'mechanistic'}
                className="bm-pill-tab"
                onClick={() => updateState({ tab: 'mechanistic' })}
              >
                <span>Causal &amp; Mechanistic Trials</span>
                <span className="bm-tab-badge is-accent">5 Pillars</span>
              </button>
            </nav>

            {state.tab === 'therapy' && data && (
              <details className="bm-disclosure-pill">
                <summary>
                  <span className="bm-disc-dot" aria-hidden="true" />
                  <span>Methodological Disclosure (<code>docs/statistical-audit.md</code> #1–#3)</span>
                  {invariance?.verified && (
                    <span className="bm-pill-tag is-green">
                      Status-Blind Invariance ✓ ({invariance.testedUnits.toLocaleString()})
                    </span>
                  )}
                  <span className="bm-disclosure-toggle">▾</span>
                </summary>
                <div className="bm-disclosure-popover">
                  <p className="bm-disclosure-intro">
                    Why this status-blind benchmark replaces the prior row-level <code>ttd_check.R</code> analysis:
                  </p>
                  <div className="bm-disclosure-grid">
                    {(data.priorAuditDisclosure?.findings || []).map(item => (
                      <div className="bm-disclosure-item" key={item.id}>
                        <h3>{item.title}</h3>
                        <p>{item.summary}</p>
                        <p className="bm-fix">Correction: {item.correction}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </details>
            )}
          </div>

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

          {/* TAB 2: Prospective VUS Prior */}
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
              onSwitchTab={tab => updateState({ tab, atlas: 'CellWeaver_scBaseCount' })}
            />
          )}

          {/* TAB 4: Causal & Mechanistic Trials (5-Pillar Suite) */}
          {state.tab === 'mechanistic' && (
            <MechanisticValidationTab
              mechData={mechData}
              mechError={mechError}
              atlas={state.atlas}
              onAtlasChange={atlas => updateState({ atlas })}
              nullKind={state.nullKind}
              onNullKindChange={nullKind => updateState({ nullKind })}
              crossAtlasMetric={crossAtlasMetric}
              onCrossAtlasMetricChange={setCrossAtlasMetric}
            />
          )}

          {/* TAB 1: Status-Blind Therapy Benchmark */}
          {state.tab === 'therapy' && data && (
            <>
              {/* Single-Row Unified Control Toolbar */}
              <section className="bm-toolbar" aria-label="Benchmark view controls">
                <div className="bm-toolbar-row">
                  <div className="bm-toolbar-group">
                    <span className="bm-toolbar-label">Atlas</span>
                    <div className="bm-segmented" role="group" aria-label="Select atlas">
                      {ATLAS_OPTIONS.map(opt => (
                        <button
                          key={opt.id}
                          type="button"
                          className="bm-seg-btn"
                          aria-pressed={state.atlas === opt.id}
                          onClick={() => updateState({ atlas: opt.id })}
                        >
                          {ATLAS_COMPACT_LABELS[opt.id] || opt.shortLabel}
                        </button>
                      ))}
                    </div>
                  </div>

                  <span className="bm-toolbar-divider" aria-hidden="true" />

                  <div className="bm-toolbar-group">
                    <span className="bm-toolbar-label">Cohort</span>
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
                  </div>

                  <span className="bm-toolbar-divider" aria-hidden="true" />

                  <div className="bm-toolbar-group">
                    <span className="bm-toolbar-label">Circularity</span>
                    <div className="bm-segmented" role="group" aria-label="Select circularity partition">
                      {CIRCULARITY_OPTIONS.map(opt => (
                        <button
                          key={opt.id}
                          type="button"
                          className="bm-seg-btn"
                          aria-pressed={state.circularity === opt.id}
                          onClick={() => updateState({ circularity: opt.id })}
                        >
                          {opt.id === 'non_circular' ? 'Non-Circular' : opt.id === 'circular_disease_gene' ? 'Circular' : 'All'}
                        </button>
                      ))}
                    </div>
                  </div>

                  <span className="bm-toolbar-divider" aria-hidden="true" />

                  <div className="bm-toolbar-group">
                    <span className="bm-toolbar-label">Null</span>
                    <div className="bm-segmented" role="group" aria-label="Select null model">
                      {NULL_OPTIONS.map(opt => (
                        <button
                          key={opt.id}
                          type="button"
                          className="bm-seg-btn"
                          aria-pressed={state.nullKind === opt.id}
                          onClick={() => updateState({ nullKind: opt.id })}
                        >
                          {opt.id === 'hubnessNull' ? 'Hubness' : 'HPO-Branch'}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
                <div className="bm-toolbar-meta">
                  {atlasSummary && (
                    <span>
                      <strong>{state.atlas}</strong>: {atlasSummary.genes.toLocaleString()} genes × {atlasSummary.cells} cell types · {atlasSummary.positiveHpos.toLocaleString()} HPOs with |C<sub>t</sub>| &gt; 0
                    </span>
                  )}
                  <span>
                    {COHORT_OPTIONS.find(c => c.id === state.cohort)?.description}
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
                      Open scBaseCount coverage Tab →
                    </button>
                  </div>
                </section>
              ) : (
                <>
                  {/* Side-by-Side Executive KPI Comparison Cards (Non-Circular vs Circular) */}
                  <section className="bm-compare-grid" aria-label="Non-Circular versus Circular primary metrics">
                    {[
                      {
                        id: 'non_circular',
                        title: 'Non-Circular Targets',
                        badge: 'Primary · Zero HPO Leakage',
                        badgeClass: 'is-blue',
                        stratum: nonCircOverall,
                      },
                      {
                        id: 'circular_disease_gene',
                        title: 'Circular Disease Genes',
                        badge: 'Positive Benchmark Ceiling',
                        badgeClass: 'is-purple',
                        stratum: circOverall,
                      },
                    ].map(card => {
                      const sObs = card.stratum?.observed;
                      const sDen = card.stratum?.denominators;
                      const sNull = card.stratum?.[state.nullKind] || card.stratum?.hubnessNull;
                      const sAltNull = state.nullKind === 'hubnessNull' ? card.stratum?.branchSwapNull : card.stratum?.hubnessNull;
                      const isActive = state.circularity === card.id;
                      const evalPct = sDen?.totalUnits ? Math.min(100, (100 * (sDen.evaluatedUnits || 0)) / sDen.totalUnits) : 0;
                      return (
                        <div
                          key={card.id}
                          className={`bm-compare-card ${isActive ? 'is-active' : ''}`}
                          onClick={() => updateState({ circularity: card.id })}
                          role="button"
                          tabIndex={0}
                          onKeyDown={e => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault();
                              updateState({ circularity: card.id });
                            }
                          }}
                          aria-pressed={isActive}
                        >
                          <div className="bm-compare-top">
                            <div className="bm-compare-titles">
                              <span className="bm-compare-kicker">{card.title}</span>
                              <span className={`bm-pill-tag ${card.badgeClass}`}>{card.badge}</span>
                            </div>
                            {isActive && <span className="bm-active-dot">Active View</span>}
                          </div>

                          <div className="bm-compare-hero-row">
                            <div className="bm-compare-big">
                              <span className={`bm-kpi-val ${sNull ? (sNull.meanShift >= 0 ? 'is-pos' : 'is-neg') : ''}`}>
                                {formatShift(sNull?.meanShift)}
                              </span>
                              <span className="bm-compare-ci">
                                95% CI {formatShift(sNull?.meanShiftCi95?.[0], 1)} to {formatShift(sNull?.meanShiftCi95?.[1], 1)}
                              </span>
                            </div>
                            <div className="bm-compare-metrics">
                              <div>
                                <span>Observed Mean</span>
                                <strong>{formatPct(sObs?.meanSpecificityPct)}</strong>
                              </div>
                              <div>
                                <span>Top-10% OR</span>
                                <strong>{formatOR(sNull?.topCellTopDecileOR)}</strong>
                              </div>
                              <div>
                                <span>Empirical p</span>
                                <strong>{formatPValue(sNull?.pEnrich, nPerms)}</strong>
                              </div>
                              <div>
                                <span>{state.nullKind === 'hubnessNull' ? 'Δ Branch' : 'Δ Hubness'}</span>
                                <strong>{formatShift(sAltNull?.meanShift)}</strong>
                              </div>
                            </div>
                          </div>

                          <div className="bm-compare-denom">
                            <div className="bm-compare-denom-text">
                              <span>
                                <strong>{(sDen?.evaluatedUnits || 0).toLocaleString()}</strong> / {(sDen?.totalUnits || 0).toLocaleString()} evaluated units ({evalPct.toFixed(0)}%)
                              </span>
                              <span>
                                {(sDen?.uniqueMolecules || 0).toLocaleString()} drugs · {(sDen?.uniqueTargets || 0).toLocaleString()} targets · {(sDen?.uniqueHpos || 0).toLocaleString()} HPOs
                              </span>
                            </div>
                            <div className="bm-mini-bar-track is-wide">
                              <div
                                className={`bm-mini-bar-fill ${card.id === 'circular_disease_gene' ? 'is-orchid' : ''}`}
                                style={{ width: `${evalPct}%` }}
                              />
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </section>

                  {/* Compact Full Cohort Denominator Accounting Strip */}
                  {fullDenom && (
                    <section className="bm-denom-card" aria-label="Full cohort denominator accounting">
                      <div className="bm-denom-header">
                        <strong>
                          Cohort Denominator ({state.atlas} · {COHORT_OPTIONS.find(c => c.id === state.cohort)?.shortLabel}): {fullDenom.totalUnits.toLocaleString()} deduplicated <code>(molecule, target, HPO)</code> units
                        </strong>
                        <span>
                          Active: <strong>{humanLabel(state.circularity)}</strong> ({denom?.evaluatedUnits?.toLocaleString() || 0} / {denom?.totalUnits?.toLocaleString() || 0} evaluated)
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
                        <span><i className="bm-dot" style={{ background: '#cbd5e1' }} />Unmatched Target: {(fullDenom.circularityCounts?.unmatched_target || 0).toLocaleString()}</span>
                        <span>|C<sub>t</sub>|=0 in atlas: {(fullDenom.noSignificantCellsUnits || 0).toLocaleString()}</span>
                        {state.cohort === 'tier_a_curated' && (
                          <span>
                            Tier A scope: {data.cohortAccounting?.tier_a_curated?.curatedAssessments} assessments · {data.cohortAccounting?.tier_a_curated?.scopedEndpointResults} scoped results
                          </span>
                        )}
                      </div>
                    </section>
                  )}

                  {/* Permutation Null Distribution Histograms */}
                  <section className="bm-card" aria-label="Matched permutation null distributions">
                    <div className="bm-card-head">
                      <div>
                        <h2>Matched Permutation Null Distributions ({nPerms.toLocaleString()} replicates)</h2>
                        <p>
                          Observed mean within-gene target specificity percentile in <em>C<sub>t</sub></em> compared against (a) hubness-matched random cell sets of exact size |<em>C<sub>t</sub></em>| and (b) within-HPO-branch label swaps preserving organ-system structure and HPO clustering.
                        </p>
                      </div>
                      <span className="bm-pill-tag is-blue">{state.atlas} · {humanLabel(state.circularity)}</span>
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

                    <StratificationForestPlot rows={stratRows} nullKind={state.nullKind} nPerms={nPerms} />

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
                            const specPct = a.meanSpecificityPct != null ? Math.min(100, Math.max(0, Number(a.meanSpecificityPct) * 100)) : 0;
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
                                  <div className="bm-inline-metric-bar">
                                    <strong>{formatPct(a.meanSpecificityPct)}</strong>
                                    {a.meanSpecificityPct != null && (
                                      <div className="bm-mini-bar-track">
                                        <div className="bm-mini-bar-fill" style={{ width: `${specPct}%` }} />
                                      </div>
                                    )}
                                  </div>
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
