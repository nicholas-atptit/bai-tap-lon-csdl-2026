import { useEffect, useState } from "react";
import { Async, day, when } from "./components";
import { Ctx } from "./context";
import { DataManagement } from "./modules/DataManagement";
import { DatabaseExplorer } from "./modules/DatabaseExplorer";
import { MarketData } from "./modules/MarketData";
import { Overview } from "./modules/Overview";
import { SqlLab } from "./modules/SqlLab";
import type { Health, Reference } from "./types";
import { useApi } from "./useApi";

const MODULES = [
  { id: "overview", label: "Tổng quan", page: Overview },
  { id: "market", label: "Dữ liệu thị trường", page: MarketData },
  { id: "data", label: "Quản lý dữ liệu", page: DataManagement },
  { id: "explorer", label: "Khám phá cơ sở dữ liệu", page: DatabaseExplorer },
  { id: "lab", label: "Thực hành SQL", page: SqlLab },
] as const;

/** "#/market/instrument/FPT" -> {module:"market", tab:"instrument", arg:"FPT"} */
export const readHash = () => {
  const [module, tab = "", arg = ""] = window.location.hash.replace(/^#\/?/, "").split("/");
  return { module: MODULES.find((m) => m.id === module)?.id ?? "overview", tab, arg: decodeURIComponent(arg) };
};

function Status() {
  const health = useApi<Health>("/api/health");
  const refresh = health.refresh;
  useEffect(() => {
    const timer = setInterval(refresh, 30_000);
    return () => clearInterval(timer);
  }, [refresh]);
  if (health.status === "error") return <span className="conn down" role="status">● Không kết nối được cơ sở dữ liệu</span>;
  if (health.status !== "success") return <span className="conn">● Đang kết nối…</span>;
  const f = health.data.freshness;
  return (
    <span className="conn-group" role="status">
      <span className="note">Dữ liệu cuối phiên đến <b data-testid="last-session">{day(f.LastSession)}</b> · đồng bộ gần nhất {when(f.LastSuccessAt)}</span>
      <span className="conn up">● SQL Server: {health.data.database}</span>
    </span>
  );
}

export function App() {
  const [route, setRoute] = useState(readHash);
  const reference = useApi<Reference>("/api/reference");
  useEffect(() => {
    const on = () => setRoute(readHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const active = MODULES.find((m) => m.id === route.module)!;
  const Page = active.page;
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark" aria-hidden="true">ML</span><strong>MarketLab</strong></div>
        <nav aria-label="Phân hệ">
          {MODULES.map((m) => (
            <a key={m.id} href={`#/${m.id}`} aria-current={m.id === route.module ? "page" : undefined}>{m.label}</a>
          ))}
        </nav>
        <p className="sidebar-foot">Microsoft SQL Server<br />PTIT · Hệ quản trị cơ sở dữ liệu</p>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <h1>{active.label}</h1>
          <Status />
        </header>
        <main>
          <Async res={reference}>
            {(data) => (
              <Ctx.Provider value={{ ...data, reload: reference.refresh }}>
                <Page key={route.module} tab={route.tab} arg={route.arg} />
              </Ctx.Provider>
            )}
          </Async>
        </main>
        <footer>
          Bài tập lớn của Lương Minh Quân và Phùng Quốc Khánh Nam. Dữ liệu thị trường lấy từ API công khai của DNSE và VNDIRECT, chỉ dùng
          cục bộ cho học tập; quyền phân phối lại chưa được xác lập. Không phải khuyến nghị đầu tư.
        </footer>
      </div>
    </div>
  );
}
