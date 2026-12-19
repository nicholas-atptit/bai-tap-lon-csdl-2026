import { useEffect, useRef, useState, type ComponentType } from "react";
import { ErrorBox } from "./components";
import { Ctx } from "./context";
import { CalendarPage, ComparePage, DataPage, ForecastsPage, ImportsPage, MarketPage, OverviewPage, PerformancePage, QualityPage, SqlMapPage, StocksPage } from "./pages";
import {
  CommandCenterPage, DbExplorerPage, FunctionsPage, IndexPerformancePage, IntegrityPage, MarketDataPage, ProceduresPage, QueryLibraryPage, ReportsPage, SyncPage, TransactionalImportPage,
} from "./workstation";
import type { Dataset } from "./types";
import { useApi } from "./useApi";

type Route = { id: string; label: string; page: ComponentType; group: string };

const ROUTES: Route[] = [
  { id: "home", label: "Command center", page: CommandCenterPage, group: "Workspace" },
  { id: "market-data", label: "Market data", page: MarketDataPage, group: "Workspace" },
  { id: "import", label: "Import & export", page: TransactionalImportPage, group: "Workspace" },
  { id: "sync", label: "Synchronization", page: SyncPage, group: "Workspace" },
  { id: "reports", label: "Reports & views", page: ReportsPage, group: "Workspace" },
  { id: "explorer", label: "Database explorer", page: DbExplorerPage, group: "Database engineering" },
  { id: "library", label: "Query library", page: QueryLibraryPage, group: "Database engineering" },
  { id: "procedures", label: "Stored procedures", page: ProceduresPage, group: "Database engineering" },
  { id: "functions", label: "Functions", page: FunctionsPage, group: "Database engineering" },
  { id: "integrity", label: "Integrity & transactions", page: IntegrityPage, group: "Database engineering" },
  { id: "indexes", label: "Index performance", page: IndexPerformancePage, group: "Database engineering" },
  { id: "overview", label: "Research datasets", page: OverviewPage, group: "Research desk" },
  { id: "stocks", label: "Instrument catalogue", page: StocksPage, group: "Research desk" },
  { id: "calendar", label: "Trading calendar", page: CalendarPage, group: "Research desk" },
  { id: "market", label: "Price & volume", page: MarketPage, group: "Research desk" },
  { id: "compare", label: "Compare instruments", page: ComparePage, group: "Research desk" },
  { id: "forecasts", label: "Forecasts", page: ForecastsPage, group: "Research desk" },
  { id: "performance", label: "Model performance", page: PerformancePage, group: "Research desk" },
  { id: "quality", label: "Data quality", page: QualityPage, group: "Research desk" },
  { id: "imports", label: "Import ledger", page: ImportsPage, group: "Research desk" },
  { id: "data", label: "Dataset & CSV import", page: DataPage, group: "Research desk" },
  { id: "sqlmap", label: "UI → SQL map", page: SqlMapPage, group: "Research desk" },
];
const GROUPS = ["Workspace", "Database engineering", "Research desk"];
const DEFAULT_ROUTE = "home";

const routeFromHash = () => {
  const id = window.location.hash.replace(/^#\/?/, "");
  return ROUTES.find((r) => r.id === id)?.id ?? DEFAULT_ROUTE;
};

export function App() {
  const [route, setRoute] = useState<string>(routeFromHash());
  const [datasetId, setDatasetId] = useState<number | null>(null);
  const [theme, setTheme] = useState<string>(() => localStorage.getItem("marketlab.theme") ?? "light");
  const datasets = useApi<{ items: Dataset[] }>("/v1/datasets");
  useEffect(() => {
    const on = () => setRoute(routeFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("marketlab.theme", theme);
  }, [theme]);
  // keep the last good list while a refresh is in flight: otherwise the page (and e.g. an import result) would unmount on every reload
  const lastGood = useRef<Dataset[]>([]);
  if (datasets.status === "success") lastGood.current = datasets.data.items;
  const list = lastGood.current;
  const current = list.find((d) => d.DatasetId === datasetId) ?? list[0];
  const Page = ROUTES.find((r) => r.id === route)!.page;
  const needsDataset = !["home", "market-data", "explorer", "library", "procedures", "functions", "integrity", "indexes", "sqlmap", "sync", "import", "reports"].includes(route);
  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="brand">
          <span className="brand-mark">ML</span>
          <div>
            <strong>MarketLab</strong>
            <small>Market data workstation</small>
          </div>
        </div>
        <nav aria-label="Sections">
          {GROUPS.map((g) => (
            <div key={g} className="nav-group">
              <span className="nav-group-label">{g}</span>
              {ROUTES.filter((r) => r.group === g).map((r) => (
                <a key={r.id} href={`#/${r.id}`} aria-current={r.id === route ? "page" : undefined}>{r.label}</a>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className="muted">SQL Server · Windows auth</span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setTheme(theme === "light" ? "dark" : "light")}>
            {theme === "light" ? "Dark theme" : "Light theme"}
          </button>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div>
            <h1>MarketLab</h1>
            <small>Financial market data management system · Microsoft SQL Server</small>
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
        <main>
          {datasets.status === "error" && <ErrorBox error={datasets.error} />}
          {datasets.status === "success" && !current && <p role="status">No dataset has been registered in SQL Server yet.</p>}
          {(datasets.status === "idle" || datasets.status === "loading") && !current && <p className="muted" aria-busy="true">Loading datasets from SQL Server…</p>}
          {current && (needsDataset || list.length > 0) && (
            <Ctx.Provider value={{ datasets: list, dataset: current, setDatasetId, reload: datasets.refresh }}>
              <Page key={`${route}-${current.DatasetId}`} />
            </Ctx.Provider>
          )}
        </main>
        <footer>
          <small>MarketLab · Database Management Systems course project · student Luong Minh Quan (B24DCKD070), PTIT. Market observations come from a public provider endpoint; provider redistribution rights are not established. Nothing here is investment advice.</small>
        </footer>
      </div>
    </div>
  );
}
