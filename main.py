"""PCAP-31-03 Trainer – entry point."""
import sys
from pathlib import Path

# Make sure `src` is importable
sys.path.insert(0, str(Path(__file__).parent))

PDF_PATH = Path(__file__).parent / "PCAP_191_Zertifizierungs_prüfung.pdf"


def bootstrap():
    """Ensure DB is populated before launching the UI."""
    from src.db.database import init_db, question_count
    from src.core.pdf_parser import import_pdf_to_db

    init_db()
    if question_count() == 0:
        print("First run: importing questions from PDF…")
        import_pdf_to_db(PDF_PATH)


if __name__ == "__main__":
    bootstrap()
    from src.ui.app import PCAPApp
    app = PCAPApp()
    app.mainloop()
