"""Builds a clean source ZIP (no node_modules, build output, runtime storage, uploads or secrets).

    python scripts/package_zip.py            -> cost-aware-ai-router.zip in the repository root
"""
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "cost-aware-ai-router.zip"
INCLUDE_DIRS = ["src", "backend", "local_documents", "scripts", "docs", "results"]
INCLUDE_FILES = ["package.json", "package-lock.json", "tsconfig.json", "vite.config.ts", "tailwind.config.js",
                 "postcss.config.js", "index.html", "README.md", "CALIBRATION.md", "PROJECT_HISTORY.md", ".env.example", ".gitignore",
                 "pytest.ini", "start_all.bat", "start_backend.bat", "start_frontend.bat", "start_mysql_service.bat"]
EXCLUDE_DIRS = {"__pycache__", "node_modules", ".git", ".pytest_cache", "storage", "uploads", ".venv", "venv", "dist"}
EXCLUDE_SUFFIX = {".pyc", ".sqlite3"}


def main():
    n = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for f in INCLUDE_FILES:
            if (ROOT / f).exists():
                z.write(ROOT / f, f)
                n += 1
        for d in INCLUDE_DIRS:
            for root, dirs, files in os.walk(ROOT / d):
                dirs[:] = [x for x in dirs if x not in EXCLUDE_DIRS]
                for name in files:
                    p = Path(root) / name
                    if p.suffix in EXCLUDE_SUFFIX or name == ".env":
                        continue
                    z.write(p, p.relative_to(ROOT).as_posix())
                    n += 1
        # Ship the cached external pages so the offline fallback works on first run (public RBI/FBIL page text).
        cache = ROOT / "backend" / "storage" / "external_cache"
        if cache.exists():
            for p in cache.glob("*.json"):
                z.write(p, p.relative_to(ROOT).as_posix())
                n += 1
        z.writestr("local_documents/uploads/.gitkeep", "")
    print(f"Wrote {OUT} ({n} files, {OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
