from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Dict, Any, List

from flask import Flask, request, jsonify
from flask_cors import CORS

from utils import search_keyword

app = Flask(__name__)
CORS(app)

# --- Paths (works with your SD/ structure) ---
# app.py is in SD/Scripts/app.py, so SD is one level up
SD_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = SD_ROOT / "data"              # <- your PDFs folder (per screenshot)
UPLOAD_DIR = SD_ROOT / "backend_uploads" # <- uploaded PDFs live here

UPLOAD_DIR.mkdir(exist_ok=True)

# in-memory mapping: docId -> filepath
uploaded_docs: Dict[str, str] = {}


@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "dataDir": str(DATA_DIR),
        "uploadDir": str(UPLOAD_DIR),
        "pdfCountInData": len(list(DATA_DIR.glob("*.pdf"))) if DATA_DIR.exists() else 0
    })


# ---------- Upload + single-doc search (already used by UI) ----------

@app.post("/api/upload")
def upload_pdf():
    if "file" not in request.files:
        return jsonify({"error": "No file provided (field name must be 'file')"}), 400

    f = request.files["file"]
    if not f or f.filename == "":
        return jsonify({"error": "Empty filename"}), 400

    if not f.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Only PDF files allowed"}), 400

    doc_id = str(uuid.uuid4())
    saved_path = UPLOAD_DIR / f"{doc_id}.pdf"
    f.save(saved_path)

    uploaded_docs[doc_id] = str(saved_path)

    return jsonify({"docId": doc_id, "storedName": saved_path.name})


@app.post("/api/search")
def search_one():
    data = request.get_json(silent=True) or {}
    doc_id = (data.get("docId") or "").strip()
    keyword = (data.get("keyword") or "").strip()

    if not doc_id or not keyword:
        return jsonify({"error": "Missing docId or keyword"}), 400

    path = uploaded_docs.get(doc_id)
    if not path or not os.path.exists(path):
        return jsonify({"error": "Document not found. Upload again."}), 404

    results = search_keyword(path, keyword)

    return jsonify({
        "mode": "single",
        "docId": doc_id,
        "keyword": keyword,
        "count": len(results),
        "results": results
    })


# ---------- NEW: search all PDFs in SD/data at once ----------

@app.post("/api/search_all")
def search_all():
    data = request.get_json(silent=True) or {}
    keyword = (data.get("keyword") or "").strip()
    context_chars = int(data.get("contextChars", 60))
    max_results = int(data.get("maxResults", 500))  # safety limit
    dedupe = bool(data.get("dedupe", True))

    if not keyword:
        return jsonify({"error": "Missing keyword"}), 400

    if not DATA_DIR.exists():
        return jsonify({"error": f"Data folder not found: {DATA_DIR}"}), 404

    pdfs = sorted(DATA_DIR.glob("*.pdf"))
    if not pdfs:
        return jsonify({"error": f"No PDFs found in: {DATA_DIR}"}), 404

    all_results: List[Dict[str, Any]] = []
    seen = set()

    for pdf in pdfs:
        try:
            matches = search_keyword(str(pdf), keyword, context_chars=context_chars)
            for m in matches:
                # add full file path context
                m["file"] = pdf.name

                if dedupe:
                    key = (m["file"], m["page"], m["snippet"])
                    if key in seen:
                        continue
                    seen.add(key)

                all_results.append(m)

                if len(all_results) >= max_results:
                    break
        except Exception as e:
            # keep going even if one PDF fails
            all_results.append({
                "file": pdf.name,
                "page": -1,
                "snippet": f"[ERROR reading PDF: {e}]"
            })

        if len(all_results) >= max_results:
            break

    return jsonify({
        "mode": "all",
        "keyword": keyword,
        "scannedFiles": len(pdfs),
        "returned": len(all_results),
        "results": all_results
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

