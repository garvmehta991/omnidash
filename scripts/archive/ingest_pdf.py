#!/usr/bin/env python3
"""
Automated Quant Book & Interview Notes PDF Ingester
Scans /home/insan/quant_books/ for any PDFs (e.g. Green Book, Heard on the Street, personal notes),
extracts problems and solutions via pdftotext, and appends them to quant_puzzles.json.
"""

import os
import sys
import json
import re
import subprocess

BOOKS_DIR = "/home/insan/quant_books"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PUZZLES_FILE = os.path.join(PROJECT_ROOT, "data", "seed", "quant_puzzles.json")


def load_existing_puzzles():
    if os.path.exists(PUZZLES_FILE):
        try:
            with open(PUZZLES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_puzzles(puzzles):
    with open(PUZZLES_FILE, "w", encoding="utf-8") as f:
        json.dump(puzzles, f, indent=2, ensure_ascii=False)


def extract_text_from_pdf(pdf_path):
    txt_path = pdf_path + ".txt"
    try:
        subprocess.run(["pdftotext", "-layout", pdf_path, txt_path], check=True, capture_output=True)
        with open(txt_path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
        if os.path.exists(txt_path):
            os.remove(txt_path)
        return text
    except Exception as e:
        print(f"Error reading PDF {pdf_path}: {e}")
        return ""


def parse_pdf_text_into_problems(text, source_name):
    """
    Heuristic regex parser for textbooks with Problem / Question / Solution patterns.
    """
    problems = []
    chunks = re.split(r"\n(?=(?:Problem|Question|Puzzle)\s+[0-9]+(?:\.[0-9]+)?[:\.\s])", text, flags=re.IGNORECASE)

    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk or len(chunk) < 40:
            continue

        header_match = re.match(r"^(?:Problem|Question|Puzzle)\s+([0-9]+(?:\.[0-9]+)?[:\.\s]*[^\n]*)", chunk, re.IGNORECASE)
        if not header_match:
            continue

        raw_header = header_match.group(0).strip()
        body = chunk[len(raw_header):].strip()

        sol_match = re.search(r"\n(?:Solution|Answer)[:\s]", body, re.IGNORECASE)
        if sol_match:
            q_text = body[:sol_match.start()].strip()
            s_text = body[sol_match.end():].strip()
        else:
            q_text = body
            s_text = "See textbook full derivation."

        if len(q_text) < 20:
            continue

        title = raw_header[:60]
        problems.append({
            "title": title,
            "category": "Probability & Expectation",
            "company": "Quant Interview",
            "source": f"PDF: {source_name}",
            "difficulty": "medium",
            "tags": ["pdf-import", source_name.lower().replace(".pdf", "")],
            "question": q_text[:1500].replace("\n", " ").strip(),
            "solution": s_text[:3000].replace("\n", "<br>").strip(),
            "hint": "",
            "key_idea": ""
        })

    return problems


def scan_and_ingest():
    if not os.path.exists(BOOKS_DIR):
        os.makedirs(BOOKS_DIR, exist_ok=True)

    pdf_files = [f for f in os.listdir(BOOKS_DIR) if f.lower().endswith(".pdf")]
    if not pdf_files:
        print(f"No PDF files found in {BOOKS_DIR}.")
        print("Drop any quant book (e.g. Green_Book.pdf) into that folder and re-run this script.")
        return 0

    existing = load_existing_puzzles()
    existing_titles = {re.sub(r'[^a-z0-9]', '', p['title'].lower()) for p in existing}

    added = 0
    for pdf in pdf_files:
        full_path = os.path.join(BOOKS_DIR, pdf)
        print(f"Processing: {pdf}...")
        raw_text = extract_text_from_pdf(full_path)
        if not raw_text:
            continue

        extracted = parse_pdf_text_into_problems(raw_text, pdf)
        print(f"  -> Found {len(extracted)} problem blocks in {pdf}.")

        for prob in extracted:
            norm = re.sub(r'[^a-z0-9]', '', prob['title'].lower())
            if norm not in existing_titles:
                existing_titles.add(norm)
                prob["id"] = len(existing) + 1
                existing.append(prob)
                added += 1

    if added > 0:
        save_puzzles(existing)
        print(f"\nSuccessfully added {added} new problems! Total now: {len(existing)}.")
    else:
        print("\nAll problems from these PDFs are already present in the database.")

    return added


if __name__ == "__main__":
    scan_and_ingest()
