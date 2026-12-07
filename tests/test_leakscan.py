"""Leak scanner engine, against synthetic canary names in every file type the brief lists (2a item 6)."""

import csv
import sqlite3
from pathlib import Path

from openpyxl import Workbook
from reportlab.pdfgen import canvas

from core.leakscan import NameIndex, scan

NAMES = {"Zzyzx Testperson": "PAAAAAA", "Zoë Brindlewick": "PBBBBBB", "Quxley Fake-name": "PCCCCCC"}


def labels(result) -> set[str]:
    return {f.label for f in result.findings}


def test_plain_text_and_log(tmp_path: Path):
    (tmp_path / "app.log").write_text("INFO import done for ZZYZX  testperson\n", encoding="utf-8")
    assert labels(scan([tmp_path], NAMES)) == {"PAAAAAA"}


def test_variants_match_but_longer_words_do_not(tmp_path: Path):
    (tmp_path / "a.txt").write_text("zoe brindlewick, Quxley Fakename", encoding="utf-8")
    (tmp_path / "b.txt").write_text("Zzyzx Testpersonality is a different word", encoding="utf-8")
    result = scan([tmp_path], NAMES)
    assert {(f.path.name, f.label) for f in result.findings} == {("a.txt", "PBBBBBB"), ("a.txt", "PCCCCCC")}


def test_html_with_tags_and_entities(tmp_path: Path):
    (tmp_path / "groups.html").write_text("<li><b>Zzyzx</b> Testperson</li><li>Zo&euml; Brindlewick</li>")
    assert labels(scan([tmp_path], NAMES)) == {"PAAAAAA", "PBBBBBB"}


def test_csv_in_utf16(tmp_path: Path):
    path = tmp_path / "export.csv"
    with path.open("w", encoding="utf-16", newline="") as fh:
        csv.writer(fh).writerow(["C-01", "Zzyzx Testperson", "1/2/2026"])
    assert labels(scan([path], NAMES)) == {"PAAAAAA"}


def test_xlsx(tmp_path: Path):
    wb = Workbook()
    wb.active.append(["C-01", "Zoë Brindlewick"])
    wb.save(tmp_path / "book.xlsx")
    assert labels(scan([tmp_path], NAMES)) == {"PBBBBBB"}


def test_pdf_with_compressed_text(tmp_path: Path):
    path = tmp_path / "report.pdf"
    pdf = canvas.Canvas(str(path), pageCompression=1)
    pdf.drawString(72, 720, "Monthly report. Prepared by Zzyzx Testperson.")
    pdf.save()
    assert b"Zzyzx" not in path.read_bytes()  # compressed: only text extraction can find it
    assert labels(scan([path], NAMES)) == {"PAAAAAA"}


def test_sqlite_rows_and_deleted_rows(tmp_path: Path):
    db = tmp_path / "coverage.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)")
    conn.execute("INSERT INTO notes (body) VALUES ('road closed, told Zzyzx Testperson')")
    conn.execute("INSERT INTO notes (body) VALUES ('ask Zoë Brindlewick')")
    conn.commit()
    conn.execute("DELETE FROM notes WHERE id = 2")  # deleted, not vacuumed: the text stays in the file (brief 2a)
    conn.commit()
    conn.close()
    result = scan([db], NAMES)
    assert labels(result) == {"PAAAAAA", "PBBBBBB"}
    where = {f.label: f.where for f in result.findings}
    assert where["PBBBBBB"].startswith("raw bytes")


def test_clean_folder_and_skipped_dirs(tmp_path: Path):
    (tmp_path / "ok.txt").write_text("Saturday Group 1 covered 4 maps")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "objects.txt").write_text("Zzyzx Testperson")
    result = scan([tmp_path], NAMES)
    assert result.clean and result.files_scanned == 1


def test_short_one_word_names_are_counted_not_scanned():
    index = NameIndex({"Ann": "P1", "Bartholomew": "P2", "Al Bo": "P3"})
    assert index.skipped == 1 and len(index) == 2


def test_findings_never_contain_the_name(tmp_path: Path):
    (tmp_path / "a.txt").write_text("Zzyzx Testperson")
    for finding in scan([tmp_path], NAMES).findings:
        assert "zzyzx" not in finding.describe().lower()
