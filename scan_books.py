"""
电子书扫描 - Scan E:/电子书汇总/ and extract metadata
"""
import os, json, hashlib, re, sys
from datetime import datetime
from pathlib import Path

EBOOK_DIR = "E:/电子书汇总"
SUPPORTED_EXT = {'.pdf', '.epub', '.mobi', '.azw3', '.djvu', '.fb2', '.txt'}

def parse_zlibrary_filename(filename):
    name, _ = os.path.splitext(filename)
    source = ""
    name_clean = name
    source_match = re.search(r'\(([^)]*)\)\s*$', name)
    if source_match:
        candidate = source_match.group(1)
        if 'Library' in candidate or 'zlibrary' in candidate.lower() or '1lib' in candidate:
            source = candidate
            name_clean = name[:source_match.start()].strip()
    author = ""
    title = name_clean
    author_match = re.search(r'\(([^()]+)\)\s*$', name_clean)
    if author_match:
        author = author_match.group(1).strip()
        title = name_clean[:author_match.start()].strip()
    title = title.rstrip('\\uff08\\uff08\\uff0c, ')
    return title, author, source

def format_size(s):
    if s < 1024: return f"{s} B"
    if s < 1048576: return f"{s/1024:.1f} KB"
    if s < 1073741824: return f"{s/1048576:.1f} MB"
    return f"{s/1073741824:.1f} GB"

def extract_pdf(fp):
    import fitz
    doc = fitz.open(fp)
    m = doc.metadata
    pages = doc.page_count
    doc.close()
    return {
        "title": (m.get("title") or "").strip(),
        "author": (m.get("author") or "").strip(),
        "subject": (m.get("subject") or "").strip(),
        "pages": pages,
    }

def extract_epub(fp):
    import ebooklib
    from ebooklib import epub
    book = epub.read_epub(fp)
    dc = "http://purl.org/dc/elements/1.1/"
    md = book.metadata.get(dc, {})
    pages = 0
    for item in book.get_items():
        if item.get_type() == ebooklib.ITEM_DOCUMENT:
            try:
                pages += len(item.get_content().decode("utf-8","ignore")) // 3000
            except: pass
    return {
        "title": md.get("title",[[""]])[0][0],
        "author": md.get("creator",[[""]])[0][0],
        "publisher": md.get("publisher",[[""]])[0][0],
        "date": md.get("date",[[""]])[0][0],
        "language": md.get("language",[[""]])[0][0],
        "identifier": md.get("identifier",[[""]])[0][0],
        "pages": pages or 1,
    }

def get_year(d):
    m = re.match(r'(\d{4})', d)
    return m.group(1) if m else ''
def main():
    books = []
    errors = []
    d = Path(EBOOK_DIR)
    if not d.exists():
        print(json.dumps({"error": f"Directory not found: {EBOOK_DIR}"}))
        return
    for fp in sorted(d.rglob("*")):
        if not fp.is_file(): continue
        ext = fp.suffix.lower()
        if ext not in SUPPORTED_EXT: continue
        try:
            fname = fp.name
            fstr = str(fp)
            st = fp.stat()
            tp, ap, src = parse_zlibrary_filename(fname)
            meta = {}
            if ext == ".pdf":
                meta = extract_pdf(fstr)
            elif ext == ".epub":
                meta = extract_epub(fstr)
            title = meta.get("title") or tp or fname
            author = meta.get("author") or ap or ""
            pub = meta.get("publisher", "")
            year = get_year(meta.get("date","")) or ""
            lang = meta.get("language", "")
            pages = meta.get("pages", 0)
            if len(title) < 3 and tp: title = tp
            if not author: author = ap
            bid = hashlib.sha256(os.path.relpath(fstr, EBOOK_DIR).encode()).hexdigest()[:12]
            books.append({
                "id": bid, "filename": fname, "filepath": fstr,
                "title": title, "author": author,
                "publisher": pub or "", "year": year,
                "isbn": meta.get("identifier", ""),
                "pages": pages, "language": lang or "",
                "format": ext.upper().lstrip("."),
                "size": st.st_size, "size_display": format_size(st.st_size),
                "source": src or "", "notes": "", "auto_extracted": True,
            })
        except Exception as e:
            errors.append(f"{fp.name}: {e}")
    print(json.dumps({"books": books, "errors": errors}))

if __name__ == "__main__":
    main()
