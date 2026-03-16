"""PDF parser for PCAP-31-03 exam questions using pdfplumber."""
from __future__ import annotations
import re
import json
from pathlib import Path
from typing import Optional

# ── Section keyword classifier ────────────────────────────────────────────────

SECTION_KEYWORDS = {
    "Module/Pakete": [
        "module", "package", "import", "__init__", "namespace",
        "from ", " as ", ".pyc", "cpython", "__name__", "__file__",
        "sys.path", "pip", "__all__", "reload", "subpackage",
        "services.cpython", "dir(", "help("
    ],
    "Exceptions": [
        "exception", "except", "try:", "raise", "finally", "traceback",
        "error", "valueerror", "typeerror", "indexerror", "keyerror",
        "attributeerror", "stopiteration", "baseexception", "errno",
        "zerodivision", "nameerror", "runtimeerror", "oserror",
        "ioerror", "importerror", "assertionerror", "overflowerror",
        "except:", "try/except", "else:" ,
    ],
    "Strings": [
        "string", "str(", "split(", "join(", "format(", "upper()",
        "lower()", "find(", "replace(", "encode(", "decode(",
        "strip(", "lstrip(", "rstrip(", "startswith(", "endswith(",
        "ord(", "chr(", "isalpha(", "isdigit(", "len(", "slice",
        "\"", "f\"", "f'", ".format(", "%s", "%d", "index(",
        "count(", "in \"", "in '",
    ],
    "OOP": [
        "class ", "self.", "__init__", "object", "inherit", "super(",
        "method", "instance", "subclass", "override", "polymorphism",
        "encapsulation", "abstraction", "__str__", "__repr__",
        "__eq__", "__lt__", "__add__", "__len__", "hasattr(",
        "getattr(", "setattr(", "isinstance(", "issubclass(",
        "property", "@staticmethod", "@classmethod", "mro(",
        "__bases__", "__class__", "constructor", "__dict__",
    ],
}


def classify_section(question_text: str, answer_texts: list[str]) -> str:
    """Classify a question into one of 5 PCAP sections by keyword matching."""
    combined = (question_text + " " + " ".join(answer_texts)).lower()

    scores = {section: 0 for section in SECTION_KEYWORDS}
    for section, keywords in SECTION_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in combined:
                scores[section] += 1

    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "Diverses"
    return best


# ── PDF extraction ────────────────────────────────────────────────────────────

QUESTION_HEADER = re.compile(r"^Question\s+(\d+)\s*[—\-–]\s*Question\s+(\d+)\.?$")
ANSWER_OPTION   = re.compile(r"^([A-E])\.\s+(.+)$")
CORRECT_ANSWER  = re.compile(r"^Correct Answer:\s*(.+)$")


def _parse_lines(lines: list[str]) -> list[dict]:
    """Parse raw text lines into question dicts."""
    questions = []
    i = 0

    while i < len(lines):
        line = lines[i].strip()
        m = QUESTION_HEADER.match(line)
        if not m:
            i += 1
            continue

        q_number = int(m.group(1))
        q_id     = int(m.group(2))
        i += 1

        # Collect everything until next question header or end
        text_lines   = []
        answer_opts  = {}   # letter -> text
        correct_raw  = None

        while i < len(lines):
            raw = lines[i]
            stripped = raw.strip()

            # Stop at next question
            if QUESTION_HEADER.match(stripped):
                break

            # Correct Answer line
            ca = CORRECT_ANSWER.match(stripped)
            if ca:
                correct_raw = ca.group(1).strip()
                i += 1
                break

            # Answer option
            ao = ANSWER_OPTION.match(stripped)
            if ao:
                letter = ao.group(1)
                text   = ao.group(2).strip()
                # Continuation lines (no letter prefix) get appended
                i += 1
                while i < len(lines):
                    nxt = lines[i].strip()
                    if (ANSWER_OPTION.match(nxt) or
                            CORRECT_ANSWER.match(nxt) or
                            QUESTION_HEADER.match(nxt) or
                            nxt == ""):
                        break
                    text += " " + nxt
                    i += 1
                answer_opts[letter] = text
                continue

            # Question text line
            if stripped:
                text_lines.append(stripped)
            i += 1

        if not correct_raw or not answer_opts or not text_lines:
            continue

        question_text = "\n".join(text_lines).strip()
        correct_letters = [c.strip() for c in correct_raw.split(",")]
        multi = len(correct_letters) > 1

        answers = [{"letter": k, "text": v}
                   for k, v in sorted(answer_opts.items())]

        answer_texts = [a["text"] for a in answers]
        section = classify_section(question_text, answer_texts)

        questions.append({
            "q_number": q_number,
            "q_id":     q_id,
            "text":     question_text,
            "section":  section,
            "answers":  answers,
            "correct":  ",".join(correct_letters),
            "multi":    multi,
        })

    return questions


def parse_pdf(pdf_path: str | Path) -> list[dict]:
    """Extract all questions from the PCAP PDF. Returns list of question dicts."""
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("pdfplumber is required: pip3 install pdfplumber")

    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    raw_lines = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                raw_lines.extend(text.split("\n"))

    return _parse_lines(raw_lines)


# ── Import into DB ────────────────────────────────────────────────────────────

def import_pdf_to_db(pdf_path: str | Path, force: bool = False) -> int:
    """Parse PDF and insert all questions into SQLite. Returns count inserted."""
    from src.db.database import init_db, insert_question, question_count

    init_db()

    if not force and question_count() > 0:
        print(f"DB already has {question_count()} questions. Use force=True to re-import.")
        return 0

    questions = parse_pdf(pdf_path)
    for q in questions:
        insert_question(
            q_number=q["q_number"],
            q_id=q["q_id"],
            text=q["text"],
            section=q["section"],
            answers=q["answers"],
            correct=q["correct"],
            multi=q["multi"],
        )

    count = question_count()
    print(f"✓ Imported {count} questions into DB")
    return count


# ── CLI test ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    from pathlib import Path

    pdf = Path(sys.argv[1]) if len(sys.argv) > 1 else \
          Path(__file__).parent.parent.parent / "PCAP_191_Zertifizierungs_prüfung.pdf"

    print(f"Parsing: {pdf}")
    questions = parse_pdf(pdf)
    print(f"\nParsed {len(questions)} questions\n")

    # Section distribution
    sections: dict[str, int] = {}
    for q in questions:
        sections[q["section"]] = sections.get(q["section"], 0) + 1

    print("Section distribution:")
    total = len(questions)
    for sec, cnt in sorted(sections.items(), key=lambda x: -x[1]):
        pct = cnt / total * 100
        print(f"  {sec:<20} {cnt:3d}  ({pct:.1f}%)")

    print("\nFirst 3 questions:")
    for q in questions[:3]:
        print(f"\n  Q{q['q_number']} [{q['section']}]")
        print(f"  {q['text'][:80]}...")
        for a in q["answers"]:
            mark = " ✓" if a["letter"] in q["correct"] else ""
            print(f"    {a['letter']}. {a['text']}{mark}")
        print(f"  Correct: {q['correct']}  multi={q['multi']}")

    # Import to DB
    print("\nImporting to DB...")
    import_pdf_to_db(pdf, force=True)
