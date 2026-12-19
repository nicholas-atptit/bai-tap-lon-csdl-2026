import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { DASH, day, int, num, signed, tone } from "./components";

export interface Candle {
  TradeDate: string;
  OpenPrice: number | null;
  HighPrice: number | null;
  LowPrice: number | null;
  ClosePrice: number | null;
  Volume: number | null;
  ChangePct?: number | null;
}

const PRICE_H = 300;
const VOLUME_H = 70;
const GAP = 14;
const AXIS_R = 58;
const AXIS_B = 22;
const HEIGHT = PRICE_H + GAP + VOLUME_H + AXIS_B;
const compact = new Intl.NumberFormat("vi-VN", { notation: "compact", maximumFractionDigits: 1 });

/** Candlestick and volume chart (hand-written SVG). Hover or use the arrow keys to read one session. */
export function CandleChart({ rows, label }: { rows: Candle[]; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(880);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(([entry]) => setWidth(Math.max(360, Math.floor(entry.contentRect.width))));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  const data = rows.filter((r): r is Candle & { OpenPrice: number; HighPrice: number; LowPrice: number; ClosePrice: number } =>
    r.OpenPrice !== null && r.HighPrice !== null && r.LowPrice !== null && r.ClosePrice !== null);
  if (!data.length) return <p className="state">Không có dữ liệu giá trong khoảng này.</p>;
  const at = hover === null ? data.length - 1 : Math.min(hover, data.length - 1);
  const row = data[at];
  const low = Math.min(...data.map((r) => r.LowPrice));
  const high = Math.max(...data.map((r) => r.HighPrice));
  const pad = (high - low || 1) * 0.04;
  const top = high + pad;
  const span = top - (low - pad);
  const maxVolume = Math.max(1, ...data.map((r) => r.Volume ?? 0));
  const plot = width - AXIS_R;
  const slot = plot / data.length;
  const body = Math.max(1, Math.min(14, slot * 0.7));
  const x = (i: number) => slot * i + slot / 2;
  const y = (v: number) => ((top - v) / span) * PRICE_H;
  const volumeBase = PRICE_H + GAP + VOLUME_H;
  const ticks = [0.05, 0.275, 0.5, 0.725, 0.95].map((f) => low - pad + span * f);
  const dateTicks = [...new Set([0, 0.25, 0.5, 0.75, 1].map((f) => Math.round((data.length - 1) * f)))];
  function onKey(e: KeyboardEvent) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    setHover(Math.max(0, Math.min(data.length - 1, at + (e.key === "ArrowLeft" ? -1 : 1))));
  }
  return (
    <figure className="chart" ref={box}>
      <output className="ohlc" aria-live="polite" data-testid="chart-readout">
        <b>{day(row.TradeDate)}</b>
        <span>Mở {num(row.OpenPrice)}</span><span>Cao {num(row.HighPrice)}</span><span>Thấp {num(row.LowPrice)}</span><span>Đóng {num(row.ClosePrice)}</span>
        <span className={tone(row.ChangePct)}>{row.ChangePct === null || row.ChangePct === undefined ? DASH : `${signed(row.ChangePct)}%`}</span>
        <span>KL {int(row.Volume)}</span>
      </output>
      <svg width={width} height={HEIGHT} viewBox={`0 0 ${width} ${HEIGHT}`} role="img" tabIndex={0} onKeyDown={onKey}
        aria-label={`${label}: ${data.length} phiên từ ${day(data[0].TradeDate)} đến ${day(data[data.length - 1].TradeDate)}. Dùng phím mũi tên trái, phải để đọc giá trị.`}
        onPointerLeave={() => setHover(null)}
        onPointerMove={(e) => {
          const b = e.currentTarget.getBoundingClientRect();
          setHover(Math.max(0, Math.min(data.length - 1, Math.floor((e.clientX - b.left) / slot))));
        }}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={0} x2={plot} y1={y(t)} y2={y(t)} />
            <text x={plot + 6} y={y(t) + 4}>{num(t, high >= 1000 ? 0 : 2)}</text>
          </g>
        ))}
        {data.map((r, i) => {
          const up = r.ClosePrice >= r.OpenPrice;
          const h = ((r.Volume ?? 0) / maxVolume) * VOLUME_H;
          return (
            <g key={r.TradeDate} className={up ? "candle up" : "candle down"}>
              <line x1={x(i)} x2={x(i)} y1={y(r.HighPrice)} y2={y(r.LowPrice)} />
              <rect x={x(i) - body / 2} width={body} y={y(Math.max(r.OpenPrice, r.ClosePrice))} height={Math.max(1, Math.abs(y(r.OpenPrice) - y(r.ClosePrice)))} />
              <rect className="volume" x={x(i) - body / 2} width={body} y={volumeBase - h} height={h} />
            </g>
          );
        })}
        <text x={plot + 6} y={PRICE_H + GAP + 10}>{compact.format(maxVolume)}</text>
        {dateTicks.map((i) => (
          <text key={i} x={x(i)} y={HEIGHT - 6} textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"}>{day(data[i].TradeDate)}</text>
        ))}
        {hover !== null && <line className="cursor" x1={x(at)} x2={x(at)} y1={0} y2={volumeBase} />}
      </svg>
    </figure>
  );
}
