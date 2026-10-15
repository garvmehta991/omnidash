#!/usr/bin/env python3
"""
Comprehensive Quant Interview Puzzles Ingester
Pulls and unifies:
1. Xinfeng Zhou's Green Book (147 problems) from quant_interview_trainer
2. Brainstellar Quantitative & Logic Puzzles (100 problems) from BrainStellar
3. Frederick Mosteller's Fifty Challenging Problems in Probability (50 problems) from probability-mosteller
4. High-frequency HFT interview classics (Quadeye, Tower, Jane Street, Graviton)
"""

import json
import os
import re
import urllib.request

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEST_FILE = os.path.join(PROJECT_ROOT, "data", "seed", "quant_puzzles.json")

def clean_latex(text):
    if not text:
        return ""
    # Normalize linebreaks
    text = text.replace("\r\n", "\n")
    # Clean common latex macros
    text = re.sub(r"\\emph\{([^}]+)\}", r"*\1*", text)
    text = re.sub(r"\\textbf\{([^}]+)\}", r"**\1**", text)
    text = re.sub(r"\\textsf\{([^}]+)\}", r"\1", text)
    text = re.sub(r"\\texttt\{([^}]+)\}", r"`\1`", text)
    text = re.sub(r"\\que\{[0-9]+\}", r"<br>• ", text)
    text = re.sub(r"\\ans\{[0-9]+\}", r"<br><strong>Part:</strong> ", text)
    text = re.sub(r"\\solution\{[0-9]*\}", r"<br><strong>Solution:</strong><br>", text)
    text = re.sub(r"\\annotate\{[^\}]+\}", "", text)
    text = re.sub(r"\\label\{[^\}]+\}", "", text)
    text = re.sub(r"\\ref\{[^\}]+\}", "Eq", text)
    text = re.sub(r"\\pageref\{[^\}]+\}", "", text)
    return text.strip()

def fetch_green_book():
    print("[1/3] Fetching Xinfeng Zhou's Green Book (147 problems)...")
    url = "https://raw.githubusercontent.com/ellenzishanli/quant_interview_trainer/main/data/problems.js"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req).read().decode("utf-8")

    pattern = re.compile(
        r"title:\s*\"([^\"]+)\",\s*"
        r"(?:difficulty:\s*\"([^\"]+)\",\s*)?"
        r"(?:tags:\s*\[([^\]]*)\],\s*)?"
        r"statement:\s*\"(.*?)\",\s*"
        r"(?:hint:\s*\"(.*?)\",\s*)?"
        r"solution:\s*\"(.*?)\",\s*"
        r"(?:keyIdea:\s*\"(.*?)\")?",
        re.DOTALL
    )

    matches = pattern.findall(raw)
    puzzles = []
    for m in matches:
        title = m[0].strip()
        difficulty = m[1].strip() if m[1] else "medium"
        tags_raw = m[2].strip() if m[2] else ""
        tags = [t.strip().strip('"\'') for t in tags_raw.split(",") if t.strip()]
        statement = m[3].replace('\\"', '"').replace('\\n', '\n').strip()
        hint = m[4].replace('\\"', '"').replace('\\n', '\n').strip() if m[4] else ""
        sol = m[5].replace('\\"', '"').replace('\\n', '\n').strip()
        key_idea = m[6].replace('\\"', '"').replace('\\n', '\n').strip() if m[6] else ""

        full_sol = sol
        if key_idea:
            full_sol += f"<br><br><strong>Key Interview Takeaway:</strong> {key_idea}"

        cat = "Brainteasers & Logic"
        if any(t in ["probability", "conditional probability", "random walk", "bayes", "expected value"] for t in tags):
            cat = "Probability & Expectation"
        elif any(t in ["stochastic", "calculus", "martingale", "brownian"] for t in tags):
            cat = "Stochastic Calculus & Martingales"
        elif any(t in ["game theory", "backward induction", "strategy"] for t in tags):
            cat = "Game Theory & Strategy"
        elif any(t in ["finance", "options", "black scholes", "arbitrage"] for t in tags):
            cat = "Quantitative Finance & Derivatives"

        puzzles.append({
            "title": title,
            "category": cat,
            "company": "Quadeye / Jane Street / Green Book",
            "source": "Xinfeng Zhou: Green Book",
            "difficulty": difficulty,
            "tags": tags,
            "question": statement,
            "solution": full_sol,
            "hint": hint,
            "key_idea": key_idea
        })
    print(f" -> Parsed {len(puzzles)} Green Book problems.")
    return puzzles

def fetch_brainstellar():
    print("[2/3] Fetching Brainstellar Quant & Logic Puzzles (100 problems)...")
    url = "https://raw.githubusercontent.com/rudradesai200/BrainStellar/master/intermediates/puzzles.json"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))

    puzzles = []
    cat_map = {
        "probability": "Probability & Expectation",
        "discrete": "Discrete Math & Combinatorics",
        "strategy": "Game Theory & Strategy",
        "general": "Brainteasers & Logic"
    }

    for item in data:
        raw_cat = item.get("category", "general")
        cat = cat_map.get(raw_cat, "Brainteasers & Logic")
        sol_text = item.get("Solution", "")
        ans_text = item.get("Answer", "")
        full_sol = ""
        if ans_text:
            full_sol += f"<strong>Answer:</strong> {ans_text}<br><br>"
        full_sol += sol_text

        puzzles.append({
            "title": item.get("title", "Quant Puzzle"),
            "category": cat,
            "company": "Tower Research / Quadeye / Brainstellar",
            "source": "Brainstellar / Heard on the Street",
            "difficulty": item.get("difficulty", "medium"),
            "tags": [raw_cat],
            "question": item.get("Question", "").strip(),
            "solution": full_sol.strip(),
            "hint": item.get("Hint", "").strip(),
            "key_idea": ""
        })
    print(f" -> Parsed {len(puzzles)} Brainstellar problems.")
    return puzzles

def fetch_mosteller():
    print("[3/3] Fetching Frederick Mosteller's Fifty Challenging Problems (50 problems)...")
    base = "https://raw.githubusercontent.com/motib/probability-mosteller/master/en/"
    files = ["mos0.tex", "mos1.tex", "mos2.tex"]
    puzzles = []

    for fname in files:
        url = base + fname
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        c = urllib.request.urlopen(req).read().decode("utf-8").replace("\r\n", "\n")
        chunks = c.split("\\begin{prob}")[1:]
        for chunk in chunks:
            if "\\end{prob}" not in chunk:
                continue
            q_part, s_part = chunk.split("\\end{prob}", 1)
            lines = q_part.strip().split("\n")
            title_line = lines[0].strip()
            title = re.sub(r"^\{|\}$|\\annotate\{[^\}]+\}", "", title_line).strip()
            question = "\n".join(lines[1:]).strip()
            solution = s_part.strip()

            puzzles.append({
                "title": f"{title} (Mosteller #{len(puzzles)+1})",
                "category": "Probability & Expectation",
                "company": "Quadeye / Jane Street / Mosteller",
                "source": "Mosteller: 50 Challenging Problems",
                "difficulty": "medium" if len(puzzles) < 25 else "hard",
                "tags": ["probability", "classic", "mosteller"],
                "question": clean_latex(question),
                "solution": clean_latex(solution),
                "hint": "",
                "key_idea": ""
            })
    print(f" -> Parsed {len(puzzles)} Mosteller problems.")
    return puzzles

def main():
    existing = []
    if os.path.exists(DEST_FILE):
        try:
            with open(DEST_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
            print(f"Loaded {len(existing)} existing baseline puzzles.")
        except Exception:
            pass

    gb = fetch_green_book()
    bs = fetch_brainstellar()
    mos = fetch_mosteller()

    # De-duplicate by normalized title
    seen_titles = set()
    combined = []

    # Keep baseline high-frequency questions first
    for p in existing:
        norm = re.sub(r"[^a-z0-9]", "", p["title"].lower())
        if norm not in seen_titles:
            seen_titles.add(norm)
            combined.append(p)

    for p in gb:
        norm = re.sub(r"[^a-z0-9]", "", p["title"].lower())
        if norm not in seen_titles:
            seen_titles.add(norm)
            combined.append(p)

    for p in bs:
        norm = re.sub(r"[^a-z0-9]", "", p["title"].lower())
        if norm not in seen_titles:
            seen_titles.add(norm)
            combined.append(p)

    for p in mos:
        norm = re.sub(r"[^a-z0-9]", "", p["title"].lower())
        if norm not in seen_titles:
            seen_titles.add(norm)
            combined.append(p)

    # Assign sequential IDs
    for idx, p in enumerate(combined, 1):
        p["id"] = idx

    print(f"\nSuccessfully aggregated {len(combined)} unique quant interview puzzles!")
    with open(DEST_FILE, "w", encoding="utf-8") as f:
        json.dump(combined, f, indent=2, ensure_ascii=False)
    print(f"Saved database to {DEST_FILE} ({os.path.getsize(DEST_FILE) / 1024:.1f} KB).")

if __name__ == "__main__":
    main()
