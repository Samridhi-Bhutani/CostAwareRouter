"""Document extraction, chunking and indexing.

Formats: PDF (pypdf, page-level metadata), TXT, CSV and XLSX (openpyxl). Tabular files are split
into row groups; every row-group chunk repeats the sheet name and the column headers so a chunk
is interpretable on its own. Units that appear in headers (%, ₹, crore …) are preserved verbatim.

Duplicate ingestion is prevented with a SHA-256 hash of the file bytes: the first 16 hex
characters are the document ID, and re-uploading identical bytes returns the existing record.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..config import get_settings
from ..database import DocumentRecord, session_scope
from . import vector_store
from .chunking import chunk_text

log = logging.getLogger("router.ingestion")

SUPPORTED = {".pdf": "PDF", ".txt": "TXT", ".csv": "CSV", ".xlsx": "XLSX"}


class IngestionError(ValueError):
    pass


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def doc_id_for(data: bytes) -> str:
    return file_hash(data)[:16]


# ----------------------------------------------------------------------------- extraction
def _extract_pdf(data: bytes) -> List[Dict[str, str]]:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    pages = []
    for i, page in enumerate(reader.pages):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append({"text": text, "locator": f"Page {i + 1}", "kind": "page"})
    return pages


def _rows_to_chunks(rows: List[List[str]], header: List[str], label: str, rows_per_chunk: int) -> List[Dict[str, str]]:
    out = []
    head = " | ".join(h.strip() for h in header)
    for start in range(0, len(rows), rows_per_chunk):
        group = rows[start:start + rows_per_chunk]
        lines = [" | ".join(str(c).strip() for c in r) for r in group if any(str(c).strip() for c in r)]
        if not lines:
            continue
        first, last = start + 2, start + 1 + len(group)       # spreadsheet-style row numbers (header = row 1)
        body = f"{label}\nColumns: {head}\n" + "\n".join(lines)
        out.append({"text": body, "locator": f"{label}, rows {first}-{last}", "kind": "rows"})
    return out


def _extract_csv(data: bytes, rows_per_chunk: int) -> List[Dict[str, str]]:
    text = data.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [r for r in csv.reader(io.StringIO(text), dialect) if r]
    if not rows:
        return []
    return _rows_to_chunks(rows[1:], rows[0], "CSV", rows_per_chunk)


def _extract_xlsx(data: bytes, rows_per_chunk: int) -> List[Dict[str, str]]:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out: List[Dict[str, str]] = []
    for ws in wb.worksheets:
        rows = [["" if c is None else str(c) for c in r] for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(x.strip() for x in r)]
        if not rows:
            continue
        out.extend(_rows_to_chunks(rows[1:], rows[0], f"Sheet '{ws.title}'", rows_per_chunk))
    wb.close()
    return out


def extract_sections(filename: str, data: bytes) -> Tuple[str, List[Dict[str, str]]]:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise IngestionError(f"Unsupported file type '{ext}'. Supported: PDF, CSV, XLSX, TXT.")
    rpc = get_settings().rows_per_chunk
    try:
        if ext == ".pdf":
            sections = _extract_pdf(data)
        elif ext == ".csv":
            sections = _extract_csv(data, rpc)
        elif ext == ".xlsx":
            sections = _extract_xlsx(data, rpc)
        else:
            sections = [{"text": data.decode("utf-8", errors="replace"), "locator": "Text", "kind": "text"}]
    except IngestionError:
        raise
    except Exception as exc:   # noqa: BLE001
        raise IngestionError(f"Could not read {SUPPORTED[ext]} file: {exc}") from exc
    if not any(s["text"].strip() for s in sections):
        raise IngestionError("No extractable text was found (scanned PDFs need OCR, which is not supported).")
    return SUPPORTED[ext], sections


def chunk_sections(sections: List[Dict[str, str]]) -> List[Dict[str, str]]:
    s = get_settings()
    total = sum(len(x["text"]) for x in sections)
    size, overlap = (s.chunk_size, s.chunk_overlap) if total > s.short_doc_char_limit else \
        (s.short_doc_chunk_size, s.short_doc_chunk_overlap)
    out = []
    for sec in sections:
        if sec["kind"] == "rows":
            out.append({"text": sec["text"], "locator": sec["locator"]})
            continue
        parts = chunk_text(sec["text"], chunk_size=size, overlap=overlap)
        for j, part in enumerate(parts):
            loc = sec["locator"] if sec["kind"] == "page" else f"Section {len(out) + 1}"
            out.append({"text": part, "locator": loc})
    return out


# ----------------------------------------------------------------------------- indexing
def index_document(*, filename: str, data: bytes, collection: str, title: Optional[str] = None,
                   source_url: str = "", publisher: str = "", publication_date: str = "",
                   source_type: str = "user_upload", sections: Optional[List[Dict[str, str]]] = None) -> Dict[str, object]:
    """Extracts, chunks, embeds and stores one document. Idempotent on identical bytes."""
    digest = file_hash(data)
    doc_id = digest[:16]
    if vector_store.count_where(collection, {"doc_id": doc_id}) > 0:
        rec = _record(doc_id)
        return {"doc_id": doc_id, "duplicate": True, "chunk_count": vector_store.count_where(collection, {"doc_id": doc_id}),
                "filename": rec.get("filename", filename) if rec else filename, "collection": collection}

    ftype = SUPPORTED.get(Path(filename).suffix.lower(), "TXT")
    _save_record(doc_id, filename, title, ftype, collection, source_url, publisher, publication_date,
                 len(data), status="INDEXING")
    try:
        if sections is None:
            ftype, sections = extract_sections(filename, data)
        chunks = chunk_sections(sections)
        if not chunks:
            raise IngestionError("The document produced no chunks.")
        uploaded = dt.datetime.now().isoformat(timespec="seconds")
        ids, texts, metas = [], [], []
        for i, ch in enumerate(chunks):
            cid = f"{doc_id}-{i:04d}"
            ids.append(cid)
            texts.append(ch["text"])
            metas.append({"doc_id": doc_id, "doc_name": filename, "doc_title": title or filename,
                          "chunk_id": cid, "chunk_index": i, "locator": ch["locator"], "source_type": source_type,
                          "collection": collection, "publication_date": publication_date or "",
                          "upload_date": uploaded, "file_hash": digest, "source_url": source_url or "",
                          "publisher": publisher or "", "file_type": ftype})
        vector_store.upsert_chunks(collection, ids, texts, metas)
        _save_record(doc_id, filename, title, ftype, collection, source_url, publisher, publication_date,
                     len(data), status="INDEXED", chunk_count=len(ids))
        return {"doc_id": doc_id, "duplicate": False, "chunk_count": len(ids), "filename": filename,
                "collection": collection, "file_type": ftype, "sample_chunks": texts[:3]}
    except Exception as exc:
        _save_record(doc_id, filename, title, ftype, collection, source_url, publisher, publication_date,
                     len(data), status="FAILED", error=str(exc))
        raise


def _save_record(doc_id, filename, title, ftype, collection, url, publisher, pub_date, size, status,
                 chunk_count=0, error=None) -> None:
    with session_scope() as s:
        if s is None:
            return
        rec = s.get(DocumentRecord, doc_id) or DocumentRecord(id=doc_id)
        rec.filename, rec.title, rec.file_type, rec.collection = filename, title or filename, ftype, collection
        rec.source_url, rec.publisher, rec.publication_date = url, publisher, pub_date
        rec.size_bytes, rec.status, rec.chunk_count, rec.error = size, status, chunk_count, error
        s.merge(rec)


def _record(doc_id: str) -> Optional[Dict[str, object]]:
    with session_scope() as s:
        if s is None:
            return None
        rec = s.get(DocumentRecord, doc_id)
        return None if rec is None else {"filename": rec.filename, "status": rec.status}


def delete_document(doc_id: str) -> Dict[str, object]:
    removed = 0
    record_removed = False
    for coll in ("user_docs",):
        removed += vector_store.delete_where(coll, {"doc_id": doc_id})
    with session_scope() as s:
        if s is not None:
            rec = s.get(DocumentRecord, doc_id)
            if rec is not None and rec.collection == "user_docs":
                s.delete(rec)
                record_removed = True
    return {"doc_id": doc_id, "chunks_removed": removed, "record_removed": record_removed}


def is_user_document_indexed(name_or_id: str) -> bool:
    key = (name_or_id or "").strip()
    if not key:
        return False
    if vector_store.count_where("user_docs", {"doc_id": key}) > 0:
        return True
    return vector_store.count_where("user_docs", {"doc_name": key}) > 0


def resolve_user_doc_ids(names_or_ids: List[str]) -> List[str]:
    ids = []
    coll = vector_store.get_collection("user_docs")
    for key in names_or_ids:
        key = (key or "").strip()
        if not key:
            continue
        if vector_store.count_where("user_docs", {"doc_id": key}) > 0:
            ids.append(key)
            continue
        got = coll.get(where={"doc_name": key}, include=["metadatas"], limit=1)
        if got.get("metadatas"):
            ids.append(got["metadatas"][0]["doc_id"])
    return sorted(set(ids))


# ----------------------------------------------------------------------------- RBI knowledge base
def _rbi_sections(base: Path, entry: Dict[str, str]) -> Tuple[str, bytes, List[Dict[str, str]]]:
    """Prefers the official PDF (page-level locators); falls back to the extracted .txt."""
    txt_path = base / entry["filename"]
    pdf_path = txt_path.with_suffix(".pdf")
    txt = txt_path.read_text(encoding="utf-8", errors="ignore") if txt_path.exists() else ""
    if pdf_path.exists():
        data = pdf_path.read_bytes()
        try:
            pages = _extract_pdf(data)
            if sum(len(p["text"]) for p in pages) >= 0.5 * max(1, len(txt)):
                return pdf_path.name, data, pages
        except Exception as exc:   # noqa: BLE001
            log.info("PDF extraction failed for %s (%s); using .txt", pdf_path.name, exc)
    if not txt:
        raise IngestionError(f"No readable file for {entry['filename']}")
    return txt_path.name, txt.encode("utf-8"), [{"text": txt, "locator": "Text", "kind": "text"}]


def sync_rbi_knowledge_base() -> Dict[str, object]:
    """Indexes every manifest entry that is missing or changed; removes chunks of documents no
    longer in the manifest. Healthy documents are left untouched."""
    base = Path(get_settings().rbi_kb_dir)
    manifest_path = base / "manifest.json"
    if not manifest_path.exists():
        return {"healthy": False, "error": f"manifest.json not found in {base}", "documents": 0}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    coll = vector_store.get_collection("rbi_kb")
    stored = coll.get(include=["metadatas"])
    stored_ids_by_doc: Dict[str, List[str]] = {}
    for cid, meta in zip(stored.get("ids", []), stored.get("metadatas", [])):
        stored_ids_by_doc.setdefault((meta or {}).get("doc_id", ""), []).append(cid)

    keep, indexed, skipped, failed = set(), [], [], []
    for entry in manifest:
        try:
            fname, data, sections = _rbi_sections(base, entry)
        except Exception as exc:   # noqa: BLE001
            failed.append({"filename": entry.get("filename"), "error": str(exc)})
            continue
        did = doc_id_for(data)
        keep.add(did)
        if did in stored_ids_by_doc:
            skipped.append(fname)
            _save_record(did, fname, entry.get("title"), Path(fname).suffix[1:].upper(), "rbi_kb", entry.get("url", ""),
                         "Reserve Bank of India", entry.get("date", ""), len(data), "INDEXED",
                         chunk_count=len(stored_ids_by_doc[did]))
            continue
        try:
            index_document(filename=fname, data=data, collection="rbi_kb", title=entry.get("title"),
                           source_url=entry.get("url", ""), publisher="Reserve Bank of India",
                           publication_date=entry.get("date", ""), source_type="rbi_knowledge_base",
                           sections=sections)
            indexed.append(fname)
        except Exception as exc:   # noqa: BLE001
            failed.append({"filename": fname, "error": str(exc)})
    orphans = [d for d in stored_ids_by_doc if d not in keep]
    for d in orphans:
        coll.delete(ids=stored_ids_by_doc[d])
    return {"healthy": not failed, "documents": len(manifest), "indexed": indexed, "skipped": len(skipped),
            "failed": failed, "orphans_removed": len(orphans), "chunks": coll.count()}
