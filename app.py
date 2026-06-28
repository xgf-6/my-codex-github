"""
电子书汇总 - E-book Catalog Application
Scan, display and manage e-book metadata from E:/电子书汇总/
"""

import os
import json
import hashlib
import re
from datetime import datetime
from pathlib import Path
from flask import Flask, jsonify, request, render_template

app = Flask(__name__)
EBOOK_DIR = "E:/电子书汇总"
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
LIBRARY_FILE = os.path.join(DATA_DIR, "library.json")
os.makedirs(DATA_DIR, exist_ok=True)

def parse_zlibrary_filename(filename):
    name, _ = os.path.splitext(filename)
    source = ""
    name_clean = name
    source_match = re.search(r"\(([^)]*)\)\s*$", name)
    if source_match:
        candidate = source_match.group(1)
        if "Library" in candidate or "zlibrary" in candidate.lower() or "1lib" in candidate:
            source = candidate
            name_clean = name[:source_match.start()].strip()
    author = ""
    title = name_clean
    author_match = re.search(r"\(([^()]+)\)\s*$", name_clean)
    if author_match:
        author = author_match.group(1).strip()
        title = name_clean[:author_match.start()].strip()
    title = title.rstrip("\uff08\uff08\uff0c, ")
    return title, author, source


def format_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"


def extract_pdf_metadata(filepath):
    try:
        import fitz
        doc = fitz.open(filepath)
        meta = doc.metadata
        doc.close()
        title = (meta.get("title") or "").strip()
        author = (meta.get("author") or "").strip()
        subject = (meta.get("subject") or "").strip()
        keywords = (meta.get("keywords") or "").strip()
        creator = (meta.get("creator") or "").strip()
        try:
            doc2 = fitz.open(filepath)
            pages = doc2.page_count
            doc2.close()
        except:
            pages = 0
        return {"title": title, "author": author, "subject": subject,
                "keywords": keywords, "creator": creator, "pages": pages}
    except Exception as e:
        return {"error": str(e)}


def extract_epub_metadata(filepath):
    try:
        import ebooklib
        from ebooklib import epub
        book = epub.read_epub(filepath)
        dc_ns = "http://purl.org/dc/elements/1.1/"
        dc_meta = book.metadata.get(dc_ns, {})
        title = dc_meta.get("title", [[""]])[0][0]
        author = dc_meta.get("creator", [[""]])[0][0]
        publisher = dc_meta.get("publisher", [[""]])[0][0]
        date_str = dc_meta.get("date", [[""]])[0][0]
        language = dc_meta.get("language", [[""]])[0][0]
        identifier = dc_meta.get("identifier", [[""]])[0][0]
        pages = 0
        for item in book.get_items():
            if item.get_type() == ebooklib.ITEM_DOCUMENT:
                try:
                    content = item.get_content()
                    text = content.decode("utf-8", errors="ignore")
                    pages += len(text) // 3000
                except:
                    pass
        if pages == 0:
            pages = 1
        return {"title": title, "author": author, "publisher": publisher,
                "date": date_str, "language": language,
                "identifier": identifier, "pages": pages}
    except Exception as e:
        return {"error": str(e)}


def get_book_year(meta_extracted):
    date_str = meta_extracted.get("date", "")
    if date_str:
        match = re.match(r"(\d{4})", date_str)
        if match:
            return match.group(1)
    return ""
