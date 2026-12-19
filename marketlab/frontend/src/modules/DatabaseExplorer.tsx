import { useState } from "react";
import { qs } from "../api";
import { Async, DataTable, ExportButtons, Pager, Panel, Tabs, Technical, cell, int, type Sort } from "../components";
import { useApi } from "../useApi";

const TABS = [
  { id: "tables", label: "Bảng dữ liệu" },
  { id: "erd", label: "Sơ đồ và quan hệ" },
];

interface TableSummary { TableName: string; Category: string; RowsEstimate: number; ColumnCount: number; Description: string | null }
interface Relationship { ConstraintName: string; ChildTable: string; ChildColumns: string; ParentTable: string; ParentColumns: string; IsOptional: number }
interface Detail {
  table: TableSummary;
  columns: { ColumnName: string; DataType: string; IsNullable: boolean; IsIdentity: boolean; DefaultDefinition: string | null; IsPrimaryKey: number; ReferencesColumn: string | null }[];
  indexes: Record<string, unknown>[];
  constraints: { ConstraintName: string; ConstraintType: string; Definition: string }[];
  referenced_by: Relationship[];
  candidate_keys: string[]; functional_dependencies: string[]; normalization_note: string;
}

const CATEGORIES = ["Nghiệp vụ", "Vận hành", "Tạm và ứng dụng"];

function Rows({ name, columns }: { name: string; columns: string[] }) {
  const [filter, setFilter] = useState({ search: "", column: "" });
  const [sort, setSort] = useState<Sort | undefined>();
  const [page, setPage] = useState(1);
  const data = useApi<{ columns: string[]; rows: Record<string, unknown>[]; total: number; page_size: number }>(
    `/api/db/tables/${name}/rows${qs({ ...filter, sort: sort?.key, desc: sort?.desc, page })}`);
  return (
    <Panel title="Nội dung bảng" actions={<ExportButtons url={(f) => `/api/db/tables/${name}/export${qs({ ...filter, format: f })}`} testId="export-table" />}>
      <div className="toolbar">
        <label className="field grow">Tìm kiếm
          <input type="search" value={filter.search} maxLength={100} aria-label="Tìm dòng" onChange={(e) => { setFilter({ ...filter, search: e.target.value }); setPage(1); }} />
        </label>
        <label className="field">Trong cột
          <select value={filter.column} onChange={(e) => { setFilter({ ...filter, column: e.target.value }); setPage(1); }}>
            <option value="">Tất cả cột</option>
            {columns.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
      </div>
      <Async res={data}>{(d) => (
        <>
          <DataTable testId="table-rows" rows={d.rows} sort={sort} onSort={(s) => { setSort(s); setPage(1); }} empty="Không có dòng khớp."
            columns={d.columns.map((c) => ({ key: c, label: c, render: (r: Record<string, unknown>) => cell(r[c]) }))} />
          <Pager total={d.total} page={page} pageSize={d.page_size} onPage={setPage} />
        </>
      )}</Async>
    </Panel>
  );
}

function TableDetail({ name }: { name: string }) {
  const data = useApi<Detail>(`/api/db/tables/${name}`);
  return (
    <Async res={data}>{(d) => (
      <>
        <Panel title={d.table.TableName} testId="table-detail" note={`${d.table.Category} · ${int(d.table.RowsEstimate)} dòng · ${d.table.ColumnCount} cột`}>
          <p>{d.table.Description}</p>
          <DataTable testId="columns" rows={d.columns} columns={[
            { key: "ColumnName", label: "Cột", render: (c) => <><code>{c.ColumnName}</code>{c.IsPrimaryKey ? <span className="tag">PK</span> : null}{c.ReferencesColumn ? <span className="tag">FK</span> : null}</> },
            { key: "DataType", label: "Kiểu dữ liệu" },
            { key: "IsNullable", label: "Null", render: (c) => (c.IsNullable ? "cho phép" : "NOT NULL") },
            { key: "DefaultDefinition", label: "Mặc định", render: (c) => c.DefaultDefinition ?? (c.IsIdentity ? "IDENTITY" : "—") },
            { key: "ReferencesColumn", label: "Tham chiếu" },
          ]} />
        </Panel>
        <Panel title="Khóa và chuẩn hóa">
          <dl className="facts facts-wide">
            <dt>Khóa dự tuyển</dt><dd data-testid="candidate-keys">{d.candidate_keys.join(" · ")}</dd>
            <dt>Phụ thuộc hàm</dt><dd>{d.functional_dependencies.map((f) => <div key={f}><code>{f}</code></div>)}</dd>
            <dt>Dạng chuẩn 3</dt><dd>{d.normalization_note}</dd>
          </dl>
        </Panel>
        <Panel title="Ràng buộc">
          <DataTable testId="constraints" rows={d.constraints} empty="Chỉ có khóa chính." columns={[
            { key: "ConstraintType", label: "Loại" }, { key: "ConstraintName", label: "Tên" },
            { key: "Definition", label: "Định nghĩa", render: (c) => <code className="wrap">{c.Definition}</code> },
          ]} />
        </Panel>
        <Panel title="Chỉ mục">
          <DataTable testId="indexes" rows={d.indexes} columns={[
            { key: "IndexName", label: "Chỉ mục" }, { key: "IndexType", label: "Loại" }, { key: "IsUnique", label: "Duy nhất" },
            { key: "KeyColumns", label: "Cột khóa" }, { key: "IncludedColumns", label: "Cột kèm theo" }, { key: "FilterDefinition", label: "Điều kiện lọc" },
          ]} />
        </Panel>
        {d.referenced_by.length > 0 && (
          <Panel title="Được tham chiếu bởi">
            <DataTable rows={d.referenced_by} columns={[{ key: "ChildTable", label: "Bảng" }, { key: "ChildColumns", label: "Cột" }, { key: "ConstraintName", label: "Khóa ngoại" }]} />
          </Panel>
        )}
        <Rows key={name} name={name} columns={d.columns.map((c) => c.ColumnName)} />
      </>
    )}</Async>
  );
}

function Tables({ selected }: { selected: string }) {
  const data = useApi<{ tables: TableSummary[] }>("/api/db/tables");
  return (
    <Async res={data}>{(d) => (
      <div className="split split-explorer">
        <Panel title="Danh sách bảng">
          {CATEGORIES.map((category) => {
            const tables = d.tables.filter((t) => t.Category === category);
            return (
              <div key={category}>
                <h3>{category} ({tables.length})</h3>
                <div className="list">
                  {tables.map((t) => (
                    <button key={t.TableName} type="button" aria-pressed={t.TableName === selected}
                      onClick={() => { window.location.hash = `#/explorer/tables/${t.TableName}`; }}>
                      <span>{t.TableName}</span><small>{int(t.RowsEstimate)}</small>
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </Panel>
        <div><TableDetail key={selected} name={selected} /></div>
      </div>
    )}</Async>
  );
}

function Diagrams() {
  const data = useApi<{ relationships: Relationship[] }>("/api/db/tables");
  const [which, setWhich] = useState("conceptual");
  return (
    <>
      <Panel title="Sơ đồ thực thể – liên kết (ERD)" actions={
        <span className="segmented">
          {[["conceptual", "Mức khái niệm"], ["physical-market", "Vật lý: giá"], ["physical-reference", "Vật lý: danh mục và chỉ số"], ["physical-operations", "Vật lý: vận hành"]].map(([id, label]) => (
            <button key={id} type="button" aria-pressed={which === id} onClick={() => setWhich(id)}>{label}</button>
          ))}
        </span>
      }>
        <div className="erd"><img src={`/erd-${which}.svg`} alt={`Sơ đồ ERD ${which}`} data-testid="erd" /></div>
        <p className="note">Ký hiệu chân quạ: gạch đứng là “một”, ba nhánh là “nhiều”, vòng tròn là không bắt buộc.</p>
      </Panel>
      <Panel title="Khóa ngoại trong cơ sở dữ liệu">
        <Async res={data}>{(d) => (
          <DataTable testId="relationships" rows={d.relationships} columns={[
            { key: "ChildTable", label: "Phía nhiều" }, { key: "ChildColumns", label: "Khóa ngoại" },
            { key: "ParentTable", label: "Phía một" }, { key: "ParentColumns", label: "Khóa được tham chiếu" },
            { key: "IsOptional", label: "Tham gia", render: (r) => (r.IsOptional ? "tùy chọn" : "bắt buộc") },
          ]} />
        )}</Async>
      </Panel>
      <Panel title="Vì sao thiết kế đạt dạng chuẩn 3">
        <ul>
          <li><b>1NF:</b> mỗi cột chỉ chứa một giá trị; thành phần chỉ số là các dòng của <code>IndexSnapshotMember</code>, không phải danh sách trong một ô.</li>
          <li><b>2NF:</b> ở bảng có khóa ghép, mọi cột không khóa phụ thuộc vào toàn bộ khóa (ví dụ giá cần đủ tập dữ liệu, mã và ngày).</li>
          <li><b>3NF:</b> không cột không khóa nào quyết định cột không khóa khác: tên doanh nghiệp chỉ ở <code>Instrument</code>, tên ngành chỉ ở <code>Industry</code>,
            tiền tệ và biên độ chỉ ở <code>Exchange</code>; tỷ suất và tổng được tính bằng view và hàm chứ không lưu.</li>
        </ul>
      </Panel>
    </>
  );
}

export function DatabaseExplorer({ tab, arg }: { tab: string; arg: string }) {
  const active = TABS.some((t) => t.id === tab) ? tab : "tables";
  return (
    <>
      <Tabs base="explorer" tabs={TABS} active={active} />
      {active === "tables" ? <Tables selected={arg || "dbo.DailyPrice"} /> : <Diagrams />}
      <Technical><p>Siêu dữ liệu đọc từ <code>sys.tables</code>, <code>sys.columns</code>, <code>sys.indexes</code>, <code>sys.foreign_keys</code> và các
        catalog ràng buộc CHECK, DEFAULT. Trình duyệt chỉ gửi tên, được đối chiếu với catalog; không nhận câu lệnh SQL.</p></Technical>
    </>
  );
}
