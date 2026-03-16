#!/usr/bin/env python3
"""
PCAP Session Analyzer — Phase 6-4: MCP in Agent Teams
======================================================
Orchestriert 3 Claude-Agents die eine PCAP-Trainer Lernsession auswerten:
  Agent 1 — Question Analyzer:    Liest SQLite, analysiert Schwächen pro Section
  Agent 2 — Explanation Generator: Erklärt falsch beantwortete Fragen (kein MCP)
  Agent 3 — Documentation Agent:  Schreibt Auswertung nach Notion (Notion MCP)

Verwendung:
  python orchestrator.py                    # Letzte Session analysieren
  python orchestrator.py --session-id 3     # Bestimmte Session analysieren
  python orchestrator.py --list-sessions    # Alle Sessions anzeigen
"""

import anthropic
import sqlite3
import json
import argparse
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# .env explizit im selben Ordner wie orchestrator.py suchen
# Path(__file__).parent = der Ordner der diese Datei enthält (pcap-trainer/)
# Damit funktioniert es egal von wo du das Skript startest
load_dotenv(dotenv_path=Path(__file__).parent / ".env")


# ─── Konfiguration ────────────────────────────────────────────────────────────

# __file__ = .../pcap-trainer/orchestrator.py
# .parent  = .../pcap-trainer/
# → data/pcap.db liegt in .../pcap-trainer/data/pcap.db
DB_PATH = Path(__file__).parent / "data" / "pcap.db"
MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 2048

NOTION_MCP = {
    "type": "url",
    "url": "https://mcp.notion.com/mcp",
    "name": "notion-mcp"
}

# Notion-Seite unter der Auswertungen gespeichert werden
# Passe diese ID an — z.B. deine PCAP Lern-App Projektseite
NOTION_PARENT_PAGE_ID = "321c26aa-3bde-817b-a428-cf0a42b3126d"


# ─── Datenbankzugriff ─────────────────────────────────────────────────────────

def get_db_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Datenbank nicht gefunden: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def list_sessions() -> list[dict]:
    """Alle abgeschlossenen Sessions anzeigen."""
    with get_db_connection() as conn:
        rows = conn.execute("""
            SELECT id, mode, started_at, finished_at, score, total, passed
            FROM sessions
            WHERE finished_at IS NOT NULL
            ORDER BY started_at DESC
        """).fetchall()
    return [dict(r) for r in rows]


def get_session_data(session_id: int) -> dict:
    """
    Alle relevanten Daten einer Session laden:
    - Session-Metadaten
    - Antworten pro Section (richtig/falsch/unsicher)
    - Falsch beantwortete Fragen mit Fragetext
    - Flagged Fragen
    - Wrong-Stack Status
    """
    with get_db_connection() as conn:

        # Session-Metadaten
        session = conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()

        if not session:
            raise ValueError(f"Session {session_id} nicht gefunden.")

        session = dict(session)

        # Antworten mit Fragetext joinen
        answers = conn.execute("""
            SELECT
                sa.question_id,
                sa.selected,
                sa.is_correct,
                sa.flagged,
                sa.section,
                q.text AS question_text,
                q.correct AS correct_answer,
                q.answers_json
            FROM session_answers sa
            JOIN questions q ON sa.question_id = q.id
            WHERE sa.session_id = ?
            ORDER BY sa.section, sa.question_id
        """, (session_id,)).fetchall()

        answers = [dict(a) for a in answers]

        # Section-Auswertung aggregieren
        sections = {}
        for a in answers:
            sec = a["section"] or "Unbekannt"
            if sec not in sections:
                sections[sec] = {"total": 0, "correct": 0, "wrong": [], "flagged": []}
            sections[sec]["total"] += 1
            if a["is_correct"]:
                sections[sec]["correct"] += 1
            else:
                sections[sec]["wrong"].append({
                    "question_id": a["question_id"],
                    "question_text": a["question_text"][:200],  # kürzen
                    "selected": a["selected"],
                    "correct_answer": a["correct_answer"],
                    "answers_json": a["answers_json"],
                })
            if a["flagged"]:
                sections[sec]["flagged"].append(a["question_id"])

        # Wrong-Stack: persistente Schwachstellen
        wrong_stack = conn.execute("""
            SELECT ws.question_id, ws.times_wrong, ws.correct_streak, q.text, q.section
            FROM wrong_stack ws
            JOIN questions q ON ws.question_id = q.id
            ORDER BY ws.times_wrong DESC
            LIMIT 10
        """).fetchall()

        return {
            "session": session,
            "sections": sections,
            "wrong_stack": [dict(w) for w in wrong_stack],
            "total_answers": len(answers),
        }


# ─── Agent 1: Question Analyzer ───────────────────────────────────────────────

def run_agent_1_analyzer(session_data: dict) -> dict:
    """
    Analysiert die Session-Daten und erstellt eine strukturierte Bewertung.
    Kein MCP — direkter Python-Zugriff auf SQLite-Daten.
    Output: JSON mit Schwächen, Stärken, Prioritäten.
    """
    print("\n🔍 Agent 1: Question Analyzer läuft...")

    client = anthropic.Anthropic()

    system_prompt = """Du bist ein präziser Lernfortschritts-Analyzer für Python-Zertifizierungsprüfungen.
Du analysierst Prüfungsergebnisse und identifizierst konkrete Schwachstellen.
Antworte NUR mit einem validen JSON-Objekt — kein Markdown, keine Erklärungen davor oder danach.
Das JSON-Schema ist exakt vorgegeben."""

    user_prompt = f"""Analysiere diese PCAP-31-03 Lernsession und erstelle eine strukturierte Auswertung.

SESSION-DATEN:
{json.dumps(session_data, ensure_ascii=False, indent=2)}

Erstelle ein JSON mit exakt dieser Struktur:
{{
  "session_summary": {{
    "mode": "string (exam/learn)",
    "score_percent": "float (0-100)",
    "passed": "boolean",
    "date": "string"
  }},
  "section_analysis": [
    {{
      "section": "string",
      "score_percent": "float",
      "correct": "integer",
      "total": "integer",
      "status": "string (stark/mittel/schwach)",
      "priority": "integer (1=höchste Priorität)"
    }}
  ],
  "critical_weaknesses": [
    {{
      "question_id": "integer",
      "question_text": "string (max 150 Zeichen)",
      "correct_answer": "string",
      "why_important": "string (1 Satz)"
    }}
  ],
  "persistent_problem_areas": [
    {{
      "question_id": "integer",
      "section": "string",
      "times_wrong": "integer",
      "text_preview": "string"
    }}
  ],
  "top_recommendation": "string (konkrete nächste Lernmaßnahme, 1-2 Sätze)"
}}

Maximale critical_weaknesses: 5 (die wichtigsten).
Maximale persistent_problem_areas: 5 (aus wrong_stack, höchste times_wrong zuerst)."""

    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}]
    )

    raw = response.content[0].text.strip()

    # JSON-Fences entfernen falls vorhanden
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    analysis = json.loads(raw)
    print(f"   ✅ Analyse abgeschlossen — Score: {analysis['session_summary']['score_percent']:.1f}%")
    return analysis


# ─── Agent 2: Explanation Generator ───────────────────────────────────────────

def run_agent_2_explainer(analysis: dict, session_data: dict) -> dict:
    """
    Generiert Erklärungen für die kritischen Schwachstellen.
    Intentionell KEIN MCP — zeigt Kontrast zu Agent 1 und 3.
    Reines Reasoning über Python-Konzepte.
    """
    print("\n📚 Agent 2: Explanation Generator läuft...")

    if not analysis.get("critical_weaknesses"):
        print("   ℹ️  Keine kritischen Schwachstellen — Agent 2 übersprungen.")
        return {"explanations": [], "study_plan": "Keine kritischen Schwachstellen gefunden. Weiter mit dem nächsten Bereich."}

    client = anthropic.Anthropic()

    system_prompt = """Du bist ein erfahrener Python-Dozent der sich auf PCAP-31-03 Zertifizierung spezialisiert hat.
Du erklärst falsch beantwortete Fragen klar, präzise und lernfördernd.
Deine Erklärungen sind auf deutsch, konkret und mit kurzen Code-Beispielen wo sinnvoll.
Antworte NUR mit einem validen JSON-Objekt."""

    weaknesses = analysis["critical_weaknesses"]
    section_analysis = analysis["section_analysis"]

    user_prompt = f"""Erstelle Lernhilfen für diese falsch beantworteten PCAP-Fragen.

KRITISCHE SCHWACHSTELLEN:
{json.dumps(weaknesses, ensure_ascii=False, indent=2)}

SECTION-ÜBERSICHT:
{json.dumps(section_analysis, ensure_ascii=False, indent=2)}

TOP EMPFEHLUNG DES ANALYZERS:
{analysis.get('top_recommendation', '')}

Erstelle JSON mit exakt dieser Struktur:
{{
  "explanations": [
    {{
      "question_id": "integer",
      "concept": "string (welches Python-Konzept steckt dahinter)",
      "explanation": "string (klare Erklärung, 2-4 Sätze)",
      "example": "string (kurzes Code-Beispiel oder null)",
      "memory_hook": "string (Merkhilfe in 1 Satz)"
    }}
  ],
  "study_plan": "string (konkreter 3-Schritte Lernplan für die schwächsten Bereiche, max 200 Zeichen)"
}}"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}]
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    explanations = json.loads(raw)
    print(f"   ✅ {len(explanations.get('explanations', []))} Erklärungen generiert.")
    return explanations


# ─── Agent 3: Documentation Agent ─────────────────────────────────────────────

def run_agent_3_documenter(analysis: dict, explanations: dict, session_data: dict) -> str:
    """
    Schreibt eine strukturierte Auswertung nach Notion.
    Verwendet Notion MCP Server — einziger Agent mit externem Tool-Zugriff.
    """
    print("\n📝 Agent 3: Documentation Agent läuft...")

    client = anthropic.Anthropic()

    session = session_data["session"]
    date_str = session.get("started_at", "Unbekannt")[:10]

    system_prompt = f"""Du bist ein Dokumentations-Agent der Lernauswertungen in Notion schreibt.
Du hast Zugriff auf Notion über MCP-Tools.
Erstelle eine neue Notion-Seite unter der Parent-Page mit ID: {NOTION_PARENT_PAGE_ID}
Der Seitenname soll sein: "📊 Session-Auswertung {date_str}"
Schreibe die Auswertung klar strukturiert auf Deutsch.
Bestätige am Ende mit: DONE:<notion_page_url>"""

    content = f"""SESSION-AUSWERTUNG ZUM DOKUMENTIEREN:

ANALYSE:
{json.dumps(analysis, ensure_ascii=False, indent=2)}

ERKLÄRUNGEN:
{json.dumps(explanations, ensure_ascii=False, indent=2)}

Erstelle eine Notion-Seite mit folgender Struktur:
1. Titel: "📊 Session-Auswertung {date_str}"
2. Übersicht (Score, Modus, Bestanden/Nicht bestanden)
3. Section-Auswertung als Tabelle
4. Kritische Schwachstellen mit Erklärungen
5. Persistente Problemfelder (Wrong-Stack)
6. Lernplan für die nächste Session

Schreibe die Seite jetzt in Notion."""

    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": content}],
        mcp_servers=[NOTION_MCP]
    )

    # MCP tool_use Blöcke und finalen Text extrahieren
    notion_url = None
    final_text = ""

    for block in response.content:
        if block.type == "text":
            final_text = block.text
            if "DONE:" in final_text:
                notion_url = final_text.split("DONE:")[-1].strip()
        elif block.type == "tool_use":
            print(f"   🔧 MCP-Tool aufgerufen: {block.name}")

    if notion_url:
        print(f"   ✅ Notion-Seite erstellt: {notion_url}")
    else:
        print("   ✅ Notion-Dokumentation abgeschlossen.")

    return notion_url or final_text


# ─── Orchestrator ─────────────────────────────────────────────────────────────

def run(session_id: int | None = None) -> None:
    """Hauptfunktion — orchestriert alle 3 Agents sequenziell."""

    print("=" * 60)
    print("  PCAP Session Analyzer — Phase 6-4")
    print("=" * 60)

    # Session bestimmen
    if session_id is None:
        sessions = list_sessions()
        if not sessions:
            print("❌ Keine abgeschlossenen Sessions in der Datenbank.")
            return
        session_id = sessions[0]["id"]
        print(f"\n📋 Analysiere letzte Session (ID: {session_id})")
    else:
        print(f"\n📋 Analysiere Session ID: {session_id}")

    # Daten laden
    print("\n💾 Lade Session-Daten aus SQLite...")
    session_data = get_session_data(session_id)

    s = session_data["session"]
    print(f"   Modus: {s['mode']} | Score: {s['score']}/{s['total']} | Bestanden: {'Ja' if s['passed'] else 'Nein'}")

    # Agent 1
    analysis = run_agent_1_analyzer(session_data)

    # Agent 2
    explanations = run_agent_2_explainer(analysis, session_data)

    # Agent 3
    notion_url = run_agent_3_documenter(analysis, explanations, session_data)

    # Zusammenfassung
    print("\n" + "=" * 60)
    print("  ✅ Analyse abgeschlossen")
    print("=" * 60)
    print(f"\n  Score:      {analysis['session_summary']['score_percent']:.1f}%")
    print(f"  Bestanden:  {'Ja ✅' if analysis['session_summary']['passed'] else 'Nein ❌'}")
    print(f"\n  Schwächste Sections:")
    for sec in sorted(analysis["section_analysis"], key=lambda x: x["score_percent"])[:3]:
        print(f"    • {sec['section']}: {sec['score_percent']:.0f}% ({sec['status']})")
    print(f"\n  Empfehlung: {analysis['top_recommendation']}")
    if notion_url and notion_url.startswith("http"):
        print(f"\n  Notion:     {notion_url}")
    print()


# ─── CLI ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PCAP Session Analyzer")
    parser.add_argument("--session-id", type=int, help="Bestimmte Session-ID analysieren")
    parser.add_argument("--list-sessions", action="store_true", help="Alle Sessions anzeigen")
    args = parser.parse_args()

    if args.list_sessions:
        sessions = list_sessions()
        if not sessions:
            print("Keine abgeschlossenen Sessions gefunden.")
        else:
            print(f"\n{'ID':>4}  {'Modus':<8}  {'Datum':<12}  {'Score':<10}  {'Bestanden'}")
            print("-" * 50)
            for s in sessions:
                score = f"{s['score']}/{s['total']}"
                passed = "✅" if s["passed"] else "❌"
                date = s["started_at"][:10] if s["started_at"] else "?"
                print(f"{s['id']:>4}  {s['mode']:<8}  {date:<12}  {score:<10}  {passed}")
    else:
        run(session_id=args.session_id)
