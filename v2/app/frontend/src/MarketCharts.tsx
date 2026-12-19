import { useState } from "react";
import { num } from "./components";

export interface ChartSeries {
  name: string;
  color: string;
  values: (number | null)[]; // null = no observation (a gap in the line), never 0
}

/** Responsive hand-written SVG: line or bar series, keyboard range control, tooltip and a text alternative. */
export function MarketChart({ title, dates, series, bars = false, digits = 2 }: { title: string; dates: string[]; series: ChartSeries[]; bars?: boolean; digits?: number }) {
  const [selected, setSelected] = useState(0);
  if (!dates.length) return <p className="muted">No observations in this range.</p>;
  const index = Math.min(selected, dates.length - 1);
  const width = 760, height = 260, pad = 46;
  const values = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  if (!values.length) return <p className="muted">Not enough observations for “{title}”.</p>;
  const low = bars ? 0 : Math.min(...values);
  const high = Math.max(...values);
  const span = high - low || 1;
  const x = (i: number) => pad + (i * (width - 2 * pad)) / Math.max(1, dates.length - 1);
  const y = (v: number) => height - pad - ((v - low) / span) * (height - 2 * pad);
  const slot = (width - 2 * pad) / dates.length;
  return (
    <figure className="chart" data-testid={`chart-${title}`}>
      <figcaption>
        <h3>{title}</h3>
        <div className="chart-legend">
          {series.map((s) => (
            <span key={s.name}><i style={{ background: s.color }} />{s.name}</span>
          ))}
        </div>
      </figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title}; ${dates.length} observations from ${dates[0]} to ${dates.at(-1)}. Use the slider below to read exact values.`}>
        <title>{title}</title>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={pad} x2={width - pad} y1={y(low + span * f)} y2={y(low + span * f)} stroke="currentColor" strokeOpacity="0.12" />
            <text x={pad - 5} y={y(low + span * f) - 4} textAnchor="end" fontSize="11" fill="currentColor" fillOpacity="0.65">
              {new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(low + span * f)}
            </text>
          </g>
        ))}
        {series.map((s) =>
          bars ? (
            <g key={s.name}>
              {s.values.map((v, i) =>
                v === null ? null : (
                  <rect key={dates[i]} x={x(i) - Math.max(0.4, slot * 0.35)} y={y(v)} width={Math.max(0.8, slot * 0.7)} height={height - pad - y(v)} fill={s.color}>
                    <title>{`${dates[i]} · ${s.name}: ${num(v, digits)}`}</title>
                  </rect>
                ),
              )}
            </g>
          ) : (
            <path
              key={s.name}
              d={s.values.map((v, i) => (v === null ? "" : `${i === 0 || s.values[i - 1] === null ? "M" : "L"}${x(i)},${y(v)}`)).join(" ")}
              stroke={s.color}
              fill="none"
              strokeWidth="2"
            >
              <title>{s.name}</title>
            </path>
          ),
        )}
        <line x1={x(index)} x2={x(index)} y1={pad} y2={height - pad} stroke="currentColor" strokeOpacity="0.45" strokeDasharray="4 3" />
        <text x={pad} y={height - 10} fontSize="12" fill="currentColor" fillOpacity="0.7">{dates[0]}</text>
        <text x={width - pad} y={height - 10} textAnchor="end" fontSize="12" fill="currentColor" fillOpacity="0.7">{dates.at(-1)}</text>
        <rect
          x={pad} y={pad} width={width - 2 * pad} height={height - 2 * pad} fill="transparent"
          onPointerMove={(event) => {
            const box = event.currentTarget.ownerSVGElement!.getBoundingClientRect();
            const viewX = ((event.clientX - box.left) / box.width) * width;
            setSelected(Math.max(0, Math.min(dates.length - 1, Math.round(((viewX - pad) / (width - 2 * pad)) * (dates.length - 1)))));
          }}
        />
      </svg>
      <label className="chart-slider">
        Inspect session · {dates[index]}
        <input aria-label={`${title}: choose an observation`} type="range" min="0" max={dates.length - 1} value={index} onChange={(e) => setSelected(Number(e.target.value))} />
      </label>
      <output className="chart-tooltip" aria-live="polite" data-testid={`tooltip-${title}`}>
        <span>{dates[index]}</span>
        {series.map((s) => (
          <span key={s.name}>{s.name}: {s.values[index] == null ? "not available (gap or short history)" : num(s.values[index]!, digits)}</span>
        ))}
      </output>
    </figure>
  );
}
