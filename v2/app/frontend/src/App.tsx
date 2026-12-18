import { useEffect, useRef, useState } from "react";
import { ErrorBox } from "./components";
import { Ctx } from "./context";
import { CalendarPage, ComparePage, DataPage, ForecastsPage, ImportsPage, MarketPage, OverviewPage, PerformancePage, QualityPage, SqlMapPage, StocksPage } from "./pages";
import type { Dataset } from "./types";
import { useApi } from "./useApi";

const ROUTES = [
  { id: "overview", label: "Tổng quan", page: OverviewPage },
  { id: "data", label: "Quản lý dữ liệu", page: DataPage },
  { id: "stocks", label: "Danh mục cổ phiếu", page: StocksPage },
  { id: "calendar", label: "Lịch giao dịch", page: CalendarPage },
  { id: "market", label: "Thị trường", page: MarketPage },
  { id: "compare", label: "So sánh", page: ComparePage },
  { id: "forecasts", label: "Dự báo", page: ForecastsPage },
  { id: "performance", label: "Hiệu năng mô hình", page: PerformancePage },
  { id: "quality", label: "Chất lượng dữ liệu", page: QualityPage },
  { id: "imports", label: "Lịch sử nhập", page: ImportsPage },
  { id: "sqlmap", label: "Bản đồ SQL", page: SqlMapPage },
] as const;

const routeFromHash = () => {
  const id = window.location.hash.replace(/^#\/?/, "");
  return ROUTES.find((r) => r.id === id)?.id ?? "overview";
};

export function App() {
  const [route, setRoute] = useState<string>(routeFromHash());
  const [datasetId, setDatasetId] = useState<number | null>(null);
  const datasets = useApi<{ items: Dataset[] }>("/v1/datasets");
  useEffect(() => {
    const on = () => setRoute(routeFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  // keep the last good list while a refresh is in flight: otherwise the page (and e.g. an import result) would unmount on every reload
  const lastGood = useRef<Dataset[]>([]);
  if (datasets.status === "success") lastGood.current = datasets.data.items;
  const list = lastGood.current;
  const current = list.find((d) => d.DatasetId === datasetId) ?? list[0];
  const Page = ROUTES.find((r) => r.id === route)!.page;
  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>MarketLab VN30 V2</h1>
          <small>Hệ cơ sở dữ liệu SQL Server — màn hình chỉ đọc kết quả từ view / hàm / thủ tục</small>
        </div>
        {current && (
          <label className="dataset-pick">Dataset
            <select aria-label="Dataset" value={current.DatasetId} onChange={(e) => setDatasetId(Number(e.target.value))}>
              {list.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode}</option>)}
            </select>
            <span className="pill" data-testid="dataset-kind">{current.DataKind}</span>
          </label>
        )}
      </header>
      <nav aria-label="Màn hình" className="tabs">
        {ROUTES.map((r) => (
          <a key={r.id} href={`#/${r.id}`} aria-current={r.id === route ? "page" : undefined}>{r.label}</a>
        ))}
      </nav>
      <main>
        {datasets.status === "error" && <ErrorBox error={datasets.error} />}
        {datasets.status === "success" && !current && <p role="status">Chưa có dataset trong SQL Server.</p>}
        {(datasets.status === "idle" || datasets.status === "loading") && !current && <p className="muted" aria-busy="true">Đang tải danh sách dataset từ SQL Server…</p>}
        {current && (
          <Ctx.Provider value={{ datasets: list, dataset: current, setDatasetId, reload: datasets.refresh }}>
            <Page key={`${route}-${current.DatasetId}`} />
          </Ctx.Provider>
        )}
      </main>
      <footer>
        <small>Dữ liệu trình diễn là MÔ PHỎNG (SYNTHETIC_OWN). Không phải dữ liệu thị trường thật, không phải khuyến nghị đầu tư. Sinh viên: Lương Minh Quân — B24DCKD070 — PTIT.</small>
      </footer>
    </div>
  );
}
