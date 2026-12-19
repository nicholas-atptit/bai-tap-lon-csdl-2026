"""Zips what a lecturer needs to rebuild and run MarketLab: source, SQL scripts with the genuine data, the demo
CSV, the report and the slides.  Personal study notes are left out.  The result holds provider data, so it is written
outside the repository and must not be published.

Run:  uv run --no-project python scripts/make_package.py <output.zip>
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP_FILES = ["README.md", "Start-MarketLab.ps1", ".gitignore"]
FOLDERS = ["backend", "frontend", "database", "tests", "docs", "evidence", "deliverables/sql", "deliverables/demo",
           "deliverables/report"]
FILES = ["scripts/export_sql.py", "scripts/verify_live.py", "deliverables/presentation/MarketLab_ThuyetTrinh.pptx",
         "deliverables/presentation/MarketLab_ThuyetTrinh.pdf"]
SKIP = {"node_modules", ".venv", "__pycache__", ".pytest_cache", "dist", "logs"}


def members() -> list[Path]:
    found = [ROOT / name for name in TOP_FILES + FILES]
    for folder in FOLDERS:
        found += [p for p in (ROOT / folder).rglob("*") if p.is_file() and not SKIP & set(p.relative_to(ROOT).parts)
                  and not p.name.startswith(".env") and p.suffix != ".tsbuildinfo"]
    return sorted(set(found) - {ROOT / "docs" / "COMPARISON.md"})        # the team's own notes


def main() -> None:
    target = Path(sys.argv[1]).resolve()
    if ROOT.parent in target.parents:
        raise SystemExit("Write the package outside the repository: it contains provider data.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in members():
            archive.write(path, Path("marketlab") / path.relative_to(ROOT))
    print(f"{target}: {len(members())} files, {target.stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
