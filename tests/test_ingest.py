"""Ingest normalises every supported type into citable Evidence chunks."""

import pytest

from dealmemo.ingest import ingest_file, ingest_path, ingest_summary


def test_text_file(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("We are raising $6M Series A.\nTeam of 14.")
    ev = ingest_file(p)
    assert len(ev) == 1
    assert ev[0].kind == "text"
    assert ev[0].source_file == "note.txt"
    assert "Series A" in ev[0].text


def test_csv_keeps_column_labels(tmp_path):
    p = tmp_path / "metrics.csv"
    p.write_text("metric,value\nARR,1200000\nCAC,420\n")
    ev = ingest_file(p)
    assert ev[0].kind == "csv"
    assert "ARR" in ev[0].text and "1200000" in ev[0].text


def test_xlsx_carries_sheet_and_cells(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    p = tmp_path / "fin.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Metrics"
    ws.append(["Metric", "Value"])
    ws.append(["ARR", "$1.2M"])
    wb.save(p)
    ev = ingest_file(p)
    assert ev[0].kind == "xlsx"
    assert ev[0].locator.startswith("Metrics!")
    assert "ARR" in ev[0].text


def test_folder_ingest_and_summary(tmp_path):
    (tmp_path / "a.txt").write_text("ARR: $1.2M")
    (tmp_path / "b.md").write_text("# Notes\nSeed round.")
    ev = ingest_path(tmp_path)
    summary = ingest_summary(ev)
    assert summary["files"] == 2
    assert summary["chunks"] >= 2
    assert summary["needs_ocr"] == 0


def test_unsupported_file_rejected(tmp_path):
    p = tmp_path / "x.zip"
    p.write_bytes(b"PK\x03\x04")
    with pytest.raises(ValueError):
        ingest_file(p)


def test_empty_folder_raises(tmp_path):
    with pytest.raises(ValueError):
        ingest_path(tmp_path)
