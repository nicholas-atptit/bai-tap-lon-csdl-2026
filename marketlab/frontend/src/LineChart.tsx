import { useEffect, useRef, useState } from "react";
import { num } from "./components";

export interface Series { name: string; points: { x: string; y: number }[] }

const HEIGHT = 260;
const AXIS_R = 62;
const AXIS_B = 22;
export const COLORS = ["#1b5fb8", "#b45309", "#0b7a53", "#7c3aed", "#c0362c"];

/** Line chart for one or several series that share the same dates. */
export function LineChart({ series, label }: { series: Series[]; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(860);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(([entry]) => setWidth(Math.max(360, Math.floor(entry.contentRect.width))));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  const dates = series[0]?.points.map((p) => p.x) ?? [];
  if (!dates.length) return <p className="state">No observations in this range.</p>;
  const values = series.flatMap((s) => s.points.map((p) => p.y));
  const low = Math.min(...values), high = Math.max(...values);
  const pad = (high - low || 1) * 0.05;
  const plot = width - AXIS_R;
  const x = (i: number) => (dates.length === 1 ? plot / 2 : (i / (dates.length - 1)) * plot);
  const y = (v: number) => ((high + pad - v) / (high - low + 2 * pad)) * HEIGHT;
  const at = hover === null ? dates.length - 1 : Math.min(hover, dates.length - 1);
  const ticks = [0.08, 0.36, 0.64, 0.92].map((f) => low - pad + (high - low + 2 * pad) * f);
  return (
    <figure className="chart" ref={box}>
      <output className="ohlc" aria-live="polite">
        <b>{dates[at]}</b>
        {series.map((s, i) => <span key={s.name}><i style={{ background: COLORS[i] }} className="swatch" />{s.name} {num(s.points[at]?.y)}</span>)}
      </output>
      <svg width={width} height={HEIGHT + AXIS_B} viewBox={`0 0 ${width} ${HEIGHT + AXIS_B}`} role="img"
        aria-label={`${label}: ${dates.length} sessions from ${dates[0]} to ${dates[dates.length - 1]}`}
        onPointerLeave={() => setHover(null)}
        onPointerMove={(e) => {
          const b = e.currentTarget.getBoundingClientRect();
          setHover(Math.max(0, Math.min(dates.length - 1, Math.round(((e.clientX - b.left) / plot) * (dates.length - 1)))));
        }}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={0} x2={plot} y1={y(t)} y2={y(t)} />
            <text x={plot + 6} y={y(t) + 4}>{num(t, high >= 1000 ? 0 : 1)}</text>
          </g>
        ))}
        {series.map((s, i) => (
          <polyline key={s.name} fill="none" stroke={COLORS[i]} strokeWidth="1.6" points={s.points.map((p, j) => `${x(j)},${y(p.y)}`).join(" ")} />
        ))}
        {[0, 0.5, 1].map((f) => {
          const i = Math.round((dates.length - 1) * f);
          return <text key={f} x={x(i)} y={HEIGHT + 16} textAnchor={f === 0 ? "start" : f === 1 ? "end" : "middle"}>{dates[i]}</text>;
        })}
        {hover !== null && <line className="cursor" x1={x(at)} x2={x(at)} y1={0} y2={HEIGHT} />}
      </svg>
    </figure>
  );
}
