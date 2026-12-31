"""Unit tests for ai_file_organizer.py using tmp_path and a mocked Gemini client."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import ai_file_organizer as org


def _mock_client(mapping: dict[str, str]) -> MagicMock:
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(mapping)
    )
    return client


def test_az_folder_organization(tmp_path: Path) -> None:
    src = tmp_path / "Inbox"
    dst = tmp_path / "Organized"
    src.mkdir()

    (src / "apple.txt").write_text("a", encoding="utf-8")
    (src / "banana.pdf").write_text("b", encoding="utf-8")

    files = org.collect_files(src)
    client = _mock_client({"apple.txt": "A", "banana.pdf": "B"})

    mapping = org.classify_files_batch(
        [f.name for f in files],
        "organize by first letter into A-Z folders",
        api_key="fake-key",
        client=client,
    )
    plan = org.build_move_plan(files, dst, mapping)

    assert len(plan) == 2
    assert plan[0][1] == dst / "A" / "apple.txt"
    assert plan[1][1] == dst / "B" / "banana.pdf"


def test_duplicate_filename_collision_handling(tmp_path: Path) -> None:
    src = tmp_path / "Inbox"
    dst = tmp_path / "Organized"
    target_dir = dst / "Docs"
    src.mkdir()
    target_dir.mkdir(parents=True)

    # Pre-existing files so collisions produce _1 and _2
    (target_dir / "report.txt").write_text("existing", encoding="utf-8")
    (target_dir / "report_1.txt").write_text("existing-1", encoding="utf-8")
    src_file = src / "report.txt"
    src_file.write_text("new", encoding="utf-8")

    plan = org.build_move_plan([src_file], dst, {"report.txt": "Docs"})
    assert plan[0][1] == target_dir / "report_2.txt"


def test_ignores_hidden_and_temp_files(tmp_path: Path) -> None:
    src = tmp_path / "Inbox"
    src.mkdir()

    (src / "keep.txt").write_text("ok", encoding="utf-8")
    (src / ".hidden").write_text("secret", encoding="utf-8")
    (src / "download.tmp").write_text("temp", encoding="utf-8")
    (src / "video.crdownload").write_text("temp", encoding="utf-8")
    (src / "archive.part").write_text("temp", encoding="utf-8")
    (src / "move_history.csv").write_text("log", encoding="utf-8")

    files = org.collect_files(src)
    assert [f.name for f in files] == ["keep.txt"]


def test_move_history_written_and_undo_restores(tmp_path: Path) -> None:
    src = tmp_path / "Inbox"
    dst = tmp_path / "Organized"
    history = tmp_path / "move_history.csv"
    src.mkdir()

    f1 = src / "invoice.pdf"
    f2 = src / "photo.jpg"
    f1.write_text("inv", encoding="utf-8")
    f2.write_text("img", encoding="utf-8")

    plan = org.build_move_plan(
        [f1, f2],
        dst,
        {"invoice.pdf": "Finance", "photo.jpg": "Photos"},
    )
    moved = org.execute_moves(plan, history)

    assert len(moved) == 2
    assert not f1.exists()
    assert not f2.exists()
    assert (dst / "Finance" / "invoice.pdf").exists()
    assert (dst / "Photos" / "photo.jpg").exists()
    assert history.exists()

    with history.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 2
    assert set(rows[0].keys()) == {"timestamp", "source", "destination"}

    restored = org.undo_last_run(history)
    assert restored == 2
    assert f1.exists() and f1.read_text(encoding="utf-8") == "inv"
    assert f2.exists() and f2.read_text(encoding="utf-8") == "img"
    assert not history.exists()
