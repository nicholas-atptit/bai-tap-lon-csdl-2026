"""Database Explorer: read-only metadata and table browsing. Table and column names are only ever taken from
the catalogue query results, so nothing from the request is spliced into SQL."""
from __future__ import annotations

from .db import Db
from .design import TABLES
from .errors import ApiError

COLUMNS_SQL = """
SELECT c.column_id AS Position, c.name AS ColumnName,
  CASE WHEN t.name IN ('varchar','char','nvarchar','nchar')
       THEN CONCAT(t.name, '(', CASE WHEN c.max_length = -1 THEN 'max' WHEN t.name LIKE 'n%' THEN CONVERT(varchar, c.max_length / 2) ELSE CONVERT(varchar, c.max_length) END, ')')
       WHEN t.name = 'decimal' THEN CONCAT('decimal(', c.precision, ',', c.scale, ')')
       WHEN t.name = 'datetime2' THEN CONCAT('datetime2(', c.scale, ')')
       ELSE t.name END AS DataType,
  c.is_nullable AS IsNullable, c.is_identity AS IsIdentity, dc.definition AS DefaultDefinition,
  CASE WHEN pk.column_id IS NULL THEN 0 ELSE 1 END AS IsPrimaryKey,
  (SELECT TOP (1) CONCAT(OBJECT_SCHEMA_NAME(f.referenced_object_id), '.', OBJECT_NAME(f.referenced_object_id), '(', COL_NAME(f.referenced_object_id, f.referenced_column_id), ')')
     FROM sys.foreign_key_columns f WHERE f.parent_object_id = c.object_id AND f.parent_column_id = c.column_id) AS ReferencesColumn
FROM sys.columns c
JOIN sys.types t ON t.user_type_id = c.user_type_id
LEFT JOIN sys.default_constraints dc ON dc.object_id = c.default_object_id
LEFT JOIN (SELECT ic.object_id, ic.column_id FROM sys.index_columns ic JOIN sys.indexes i ON i.object_id = ic.object_id AND i.index_id = ic.index_id WHERE i.is_primary_key = 1) pk
  ON pk.object_id = c.object_id AND pk.column_id = c.column_id
WHERE c.object_id = OBJECT_ID(?)
ORDER BY c.column_id
"""

INDEXES_SQL = """
SELECT i.name AS IndexName, i.type_desc AS IndexType, i.is_primary_key AS IsPrimaryKey, i.is_unique AS IsUnique,
  i.is_unique_constraint AS IsUniqueConstraint, i.filter_definition AS FilterDefinition,
  STRING_AGG(CASE WHEN ic.is_included_column = 0 THEN c.name END, ', ') WITHIN GROUP (ORDER BY ic.key_ordinal, ic.index_column_id) AS KeyColumns,
  STRING_AGG(CASE WHEN ic.is_included_column = 1 THEN c.name END, ', ') WITHIN GROUP (ORDER BY ic.key_ordinal, ic.index_column_id) AS IncludedColumns
FROM sys.indexes i
JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
WHERE i.object_id = OBJECT_ID(?) AND i.name IS NOT NULL
GROUP BY i.name, i.type_desc, i.is_primary_key, i.is_unique, i.is_unique_constraint, i.filter_definition, i.index_id
ORDER BY i.index_id
"""

CONSTRAINTS_SQL = """
SELECT name AS ConstraintName, 'CHECK' AS ConstraintType, definition AS Definition FROM sys.check_constraints WHERE parent_object_id = OBJECT_ID(?)
UNION ALL
SELECT d.name, 'DEFAULT', CONCAT(COL_NAME(d.parent_object_id, d.parent_column_id), ' = ', d.definition) FROM sys.default_constraints d WHERE d.parent_object_id = OBJECT_ID(?)
UNION ALL
SELECT f.name, 'FOREIGN KEY', CONCAT('(', STRING_AGG(COL_NAME(fc.parent_object_id, fc.parent_column_id), ', ') WITHIN GROUP (ORDER BY fc.constraint_column_id),
       ') -> ', OBJECT_SCHEMA_NAME(f.referenced_object_id), '.', OBJECT_NAME(f.referenced_object_id), ' (',
       STRING_AGG(COL_NAME(fc.referenced_object_id, fc.referenced_column_id), ', ') WITHIN GROUP (ORDER BY fc.constraint_column_id), ')')
FROM sys.foreign_keys f JOIN sys.foreign_key_columns fc ON fc.constraint_object_id = f.object_id
WHERE f.parent_object_id = OBJECT_ID(?) GROUP BY f.name, f.parent_object_id, f.referenced_object_id
ORDER BY ConstraintType, ConstraintName
"""

RELATIONSHIPS_SQL = """
SELECT f.name AS ConstraintName,
  CONCAT(OBJECT_SCHEMA_NAME(f.parent_object_id), '.', OBJECT_NAME(f.parent_object_id)) AS ChildTable,
  STRING_AGG(COL_NAME(fc.parent_object_id, fc.parent_column_id), ', ') WITHIN GROUP (ORDER BY fc.constraint_column_id) AS ChildColumns,
  CONCAT(OBJECT_SCHEMA_NAME(f.referenced_object_id), '.', OBJECT_NAME(f.referenced_object_id)) AS ParentTable,
  STRING_AGG(COL_NAME(fc.referenced_object_id, fc.referenced_column_id), ', ') WITHIN GROUP (ORDER BY fc.constraint_column_id) AS ParentColumns,
  MAX(CONVERT(int, col.is_nullable)) AS IsOptional
FROM sys.foreign_keys f
JOIN sys.foreign_key_columns fc ON fc.constraint_object_id = f.object_id
JOIN sys.columns col ON col.object_id = fc.parent_object_id AND col.column_id = fc.parent_column_id
GROUP BY f.name, f.parent_object_id, f.referenced_object_id
ORDER BY ChildTable, ParentTable
"""

TABLES_SQL = """
SELECT CONCAT(s.name, '.', t.name) AS TableName,
  (SELECT SUM(p.rows) FROM sys.partitions p WHERE p.object_id = t.object_id AND p.index_id IN (0, 1)) AS RowsEstimate,
  (SELECT COUNT(*) FROM sys.columns c WHERE c.object_id = t.object_id) AS ColumnCount,
  CONVERT(nvarchar(600), e.value) AS Description
FROM sys.tables t
JOIN sys.schemas s ON s.schema_id = t.schema_id
LEFT JOIN sys.extended_properties e ON e.class = 1 AND e.major_id = t.object_id AND e.minor_id = 0 AND e.name = 'MS_Description'
ORDER BY s.name, t.name
"""


CATEGORY_LABELS = {"Business": "Nghiệp vụ", "Operational": "Vận hành", "Staging and application": "Tạm và ứng dụng", "Other": "Khác"}


def table_list(db: Db) -> list[dict]:
    rows = db.query("reader", TABLES_SQL)
    for row in rows:
        category = TABLES.get(row["TableName"], ("Other", [], [], ""))[0]
        row["Category"] = CATEGORY_LABELS.get(category, category)
    return rows


def _known(db: Db, name: str) -> str:
    """Return the catalogue spelling of a table name, or raise. Only this value reaches SQL text."""
    for row in db.query("reader", TABLES_SQL):
        if row["TableName"].lower() == name.lower():
            return row["TableName"]
    raise ApiError(404, "TABLE_NOT_FOUND", "Không tìm thấy bảng.")


def table_detail(db: Db, name: str) -> dict:
    name = _known(db, name)
    category, keys, dependencies, note = TABLES.get(name, ("Other", [], [], ""))
    summary = next(r for r in table_list(db) if r["TableName"] == name)
    return {"table": summary, "columns": db.query("reader", COLUMNS_SQL, (name,)),
            "indexes": db.query("reader", INDEXES_SQL, (name,)),
            "constraints": db.query("reader", CONSTRAINTS_SQL, (name, name, name)),
            "referenced_by": [r for r in db.query("reader", RELATIONSHIPS_SQL) if r["ParentTable"] == name],
            "candidate_keys": keys, "functional_dependencies": dependencies, "normalization_note": note}


def table_rows(db: Db, name: str, search: str | None, column: str | None, sort: str | None, desc: bool,
               page: int, page_size: int) -> dict:
    name = _known(db, name)
    columns = db.query("reader", COLUMNS_SQL, (name,))
    names = {c["ColumnName"].lower(): c["ColumnName"] for c in columns}

    def quoted(requested: str) -> str:
        if requested.lower() not in names:
            raise ApiError(422, "UNKNOWN_COLUMN", "Không tìm thấy cột.")
        return "[" + names[requested.lower()] + "]"

    schema, table = name.split(".")
    where, params = "", []
    if search:
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_").replace("[", "\\[") + "%"
        targets = [quoted(column)] if column else ["[" + c["ColumnName"] + "]" for c in columns]
        where = " WHERE " + " OR ".join(f"CONVERT(nvarchar(4000), {t}, 126) LIKE ? ESCAPE '\\'" for t in targets)
        params = [pattern] * len(targets)
    keys = [c["ColumnName"] for c in columns if c["IsPrimaryKey"]] or [columns[0]["ColumnName"]]
    order = [f"{quoted(sort)} {'DESC' if desc else 'ASC'}"] if sort else []
    order += [f"[{k}]" for k in keys if not sort or k.lower() != sort.lower()]
    source = f"FROM [{schema}].[{table}]{where}"
    total = db.query("reader", f"SELECT COUNT_BIG(*) AS n {source}", params)[0]["n"]
    rows = db.query("reader", f"SELECT * {source} ORDER BY {', '.join(order)} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
                    [*params, (page - 1) * page_size, page_size])
    return {"columns": [c["ColumnName"] for c in columns], "rows": rows, "total": total, "page": page, "page_size": page_size}


def relationships(db: Db) -> list[dict]:
    return db.query("reader", RELATIONSHIPS_SQL)
