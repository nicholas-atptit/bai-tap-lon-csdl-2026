import { useState } from "react";
import { qs } from "../api";
import { Async, DASH, DataTable, Empty, Panel, Stat, Technical, day, int, num, pct, stored, tone, vn, when } from "../components";
import { useReference } from "../context";
import { LineChart } from "../LineChart";
import type { SyncJob } from "../types";
import { useApi } from "../useApi";

interface Mover { Ticker: string; ExchangeCode: string; ClosePrice: number; ReturnPct: number | null; Volume: number }
interface OverviewData {
  counts: { Instruments: number; Observations: number; TradingDays: number; FirstDate: string | null; LastDate: string | null; InstrumentsWithData: number };
  coverage: { Observed: number | null; Expected: number | null };
  indexes: { IndexCode: string; IndexName: string; TradeDate: string; CloseValue: number; ReturnPct: number | null }[];
  sectors: { Sector: string; Instruments: number; AverageDailyReturnPct: number | null; Advancers: number; Decliners: number; TotalVolume: number }[];
  gainers: Mover[]; losers: Mover[];
  recent_imports: { BatchId: number; DatasetCode: string; Channel: string; SourceLabel: string; Status: string; RowsAccepted: number; RowsRejected: number; CreatedAt: string }[];
  latest_sync: SyncJob | null;
}

function IndexChart() {
  const { indexes } = useReference();
  const [code, setCode] = useState("VNINDEX");
  const [months, setMonths] = useState(12);
  const all = useApi<{ rows: { TradeDate: string; ClosePrice: number }[] }>(`/api/market/index-history${qs({ code })}`);
  return (
    <Panel title="Chỉ số thị trường" actions={
      <>
        <select aria-label="Chỉ số" value={code} onChange={(e) => setCode(e.target.value)}>
          {indexes.map((i) => <option key={i.IndexCode} value={i.IndexCode}>{i.IndexName}</option>)}
        </select>
        <span className="segmented">
          {[[3, "3 tháng"], [12, "1 năm"], [120, "Tất cả"]].map(([m, label]) => (
            <button key={label} type="button" aria-pressed={months === m} onClick={() => setMonths(Number(m))}>{label}</button>
          ))}
        </span>
      </>
    }>
      <Async res={all}>{(d) => {
        const from = new Date(d.rows.at(-1)?.TradeDate ?? 0);
        from.setMonth(from.getMonth() - months);
        const rows = d.rows.filter((r) => new Date(r.TradeDate) >= from);
        return <LineChart label={`Giá trị đóng cửa ${code}`} series={[{ name: code, points: rows.map((r) => ({ x: r.TradeDate, y: r.ClosePrice })) }]} />;
      }}</Async>
    </Panel>
  );
}

const moverColumns = [
  { key: "Ticker", label: "Mã", render: (m: Mover) => <a href={`#/market/instrument/${m.Ticker}`}>{m.Ticker}</a> },
  { key: "ExchangeCode", label: "Sàn" },
  { key: "ClosePrice", label: "Đóng cửa", numeric: true, render: (m: Mover) => num(m.ClosePrice) },
  { key: "ReturnPct", label: "Thay đổi", numeric: true, render: (m: Mover) => <span className={tone(m.ReturnPct)}>{pct(m.ReturnPct)}</span> },
  { key: "Volume", label: "Khối lượng", numeric: true, render: (m: Mover) => int(m.Volume) },
];

export function Overview() {
  const data = useApi<OverviewData>("/api/overview");
  return (
    <Async res={data}>{(d) => {
      const c = d.counts;
      const coverage = d.coverage.Expected ? (100 * (d.coverage.Observed ?? 0)) / d.coverage.Expected : null;
      if (!c.Observations) return <Empty>Cơ sở dữ liệu chưa có dữ liệu giá. Mở <a href="#/data/sync">Quản lý dữ liệu → Đồng bộ</a> và chạy đồng bộ.</Empty>;
      return (
        <>
          <div className="stats">
            <Stat id="instruments" label="Mã chứng khoán" value={int(c.Instruments)} hint={`${int(c.InstrumentsWithData)} mã có dữ liệu giá`} />
            <Stat id="observations" label="Quan sát giá theo ngày" value={int(c.Observations)} />
            <Stat id="trading-days" label="Số phiên giao dịch" value={int(c.TradingDays)} hint={`${day(c.FirstDate)} đến ${day(c.LastDate)}`} />
            <Stat id="coverage" label="Độ phủ lịch giao dịch" value={coverage === null ? DASH : `${num(coverage, 2)}%`} hint="phiên có dữ liệu / phiên phải có" />
            <Stat id="latest" label="Phiên mới nhất" value={day(c.LastDate)} hint="dữ liệu cuối ngày, không phải thời gian thực" />
            <Stat id="sync" label="Đồng bộ gần nhất" value={vn(d.latest_sync?.Status)} hint={when(d.latest_sync?.FinishedAt)} />
          </div>
          <div className="stats">
            {d.indexes.map((i) => (
              <div key={i.IndexCode} className="stat">
                <span>{i.IndexName} · {day(i.TradeDate)}</span>
                <strong data-testid={`index-${i.IndexCode}`}>{num(i.CloseValue)}</strong>
                <small className={tone(i.ReturnPct)}>{pct(i.ReturnPct)} trong phiên</small>
              </div>
            ))}
          </div>
          <IndexChart />
          <div className="split split-even">
            <div>
              <Panel title="Tăng mạnh nhất phiên mới nhất"><DataTable testId="gainers" columns={moverColumns} rows={d.gainers} /></Panel>
              <Panel title="Giảm mạnh nhất phiên mới nhất"><DataTable testId="losers" columns={moverColumns} rows={d.losers} /></Panel>
            </div>
            <div>
              <Panel title="Nhóm ngành trong phiên mới nhất" note="Tỷ suất một phiên trung bình của các mã trong từng ngành ICB">
                <DataTable testId="sectors" rows={d.sectors} columns={[
                  { key: "Sector", label: "Ngành" },
                  { key: "Instruments", label: "Số mã", numeric: true },
                  { key: "AverageDailyReturnPct", label: "Trung bình", numeric: true, render: (s) => <span className={tone(s.AverageDailyReturnPct)}>{pct(s.AverageDailyReturnPct)}</span> },
                  { key: "Advancers", label: "Tăng", numeric: true },
                  { key: "Decliners", label: "Giảm", numeric: true },
                ]} />
              </Panel>
              <Panel title="Lần nạp gần đây" actions={<a href="#/data/history">Tất cả lần nạp</a>}>
                <DataTable testId="recent-imports" rows={d.recent_imports} empty="Chưa có lần nạp nào." columns={[
                  { key: "BatchId", label: "Lô", numeric: true },
                  { key: "SourceLabel", label: "Nguồn", render: (r) => stored(r.SourceLabel) },
                  { key: "Status", label: "Trạng thái", render: (r) => vn(r.Status) },
                  { key: "RowsAccepted", label: "Đã nạp", numeric: true },
                  { key: "CreatedAt", label: "Thời điểm", render: (r) => when(r.CreatedAt) },
                ]} />
              </Panel>
            </div>
          </div>
          <Technical>
            <p>Mọi số đếm được tính từ dữ liệu đang lưu mỗi lần tải trang. Mã tăng/giảm và nhóm ngành đọc view <code>dbo.vw_LatestPrice</code> và{" "}
              <code>dbo.vw_IndustryPerformance</code>; độ phủ đọc <code>dbo.vw_InstrumentCoverage</code>; thay đổi chỉ số dùng hàm <code>dbo.fn_ReturnPct</code>.</p>
          </Technical>
        </>
      );
    }}</Async>
  );
}
