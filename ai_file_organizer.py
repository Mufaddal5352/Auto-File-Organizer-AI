"""Universal AI Terminal File Organizer powered by Google Gemini."""

from __future__ import annotations

import csv
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

MODEL_NAME = "gemini-3.5-flash-lite"
HISTORY_FILENAME = "move_history.csv"
IGNORED_EXTENSIONS = {".tmp", ".crdownload", ".part"}
DEFAULT_SOURCE = "./Inbox"
DEFAULT_DEST = "./Organized"
FALLBACK_FOLDER = "Needs_Review"

console = Console()


def is_ignored_file(path: Path) -> bool:
    """Return True if a path should be skipped during organization."""
    if not path.is_file():
        return True
    name = path.name
    if name.startswith("."):
        return True
    if name == HISTORY_FILENAME:
        return True
    if path.suffix.lower() in IGNORED_EXTENSIONS:
        return True
    return False


def collect_files(source_dir: Path) -> list[Path]:
    """Collect all eligible files directly inside source_dir."""
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Source folder not found: {source_dir}")
    return sorted(p for p in source_dir.iterdir() if not is_ignored_file(p))


def get_api_key() -> str:
    """Load GEMINI_API_KEY (or GOOGLE_API_KEY) from .env or prompt the user."""
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    api_key = api_key.strip()
    if not api_key:
        api_key = Prompt.ask("[cyan]Paste your Gemini API key[/cyan]").strip()
    if not api_key:
        raise ValueError("A Gemini API key is required to organize files.")
    return api_key


def sanitize_subfolder(folder: str | None) -> str:
    """Normalize a relative subfolder path and fall back if empty or unsafe."""
    if not folder or not isinstance(folder, str):
        return FALLBACK_FOLDER
    cleaned = folder.strip().replace("\\", "/").strip("/")
    if not cleaned:
        return FALLBACK_FOLDER
    parts = [p for p in cleaned.split("/") if p not in ("", ".", "..")]
    if not parts:
        return FALLBACK_FOLDER
    return str(Path(*parts))


def classify_files_batch(
    filenames: list[str],
    instruction: str,
    api_key: str,
    client: Any | None = None,
) -> dict[str, str]:
    """Ask Gemini in one batch to map each filename to a target subfolder."""
    if not filenames:
        return {}

    if client is None:
        client = genai.Client(api_key=api_key)

    prompt = (
        "You are a file organization assistant.\n"
        f"User instruction: {instruction}\n\n"
        "Map EVERY filename in the list below to a relative target subfolder path.\n"
        f"If you are unsure where a file belongs, map it to \"{FALLBACK_FOLDER}\".\n"
        "Return ONLY a valid JSON object where each key is the exact filename "
        "and each value is the target subfolder path string.\n\n"
        f"Filenames:\n{json.dumps(filenames, indent=2)}"
    )

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )

    raw_text = (response.text or "").strip()
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini returned invalid JSON: {raw_text}") from exc

    if not isinstance(parsed, dict):
        raise ValueError("Gemini response JSON must be an object mapping filenames to folders.")

    return {
        name: sanitize_subfolder(parsed.get(name, FALLBACK_FOLDER))
        for name in filenames
    }


def resolve_collision(dest_path: Path, reserved: set[Path] | None = None) -> Path:
    """Prevent overwriting by appending _1, _2, etc. before the extension."""
    reserved_set = reserved or set()
    candidate = dest_path
    counter = 1
    while candidate.exists() or candidate in reserved_set:
        candidate = dest_path.with_name(f"{dest_path.stem}_{counter}{dest_path.suffix}")
        counter += 1
    return candidate


def build_move_plan(
    files: list[Path],
    dest_dir: Path,
    mapping: dict[str, str],
) -> list[tuple[Path, Path]]:
    """Create a collision-free list of (source_path, destination_path) moves."""
    plan: list[tuple[Path, Path]] = []
    reserved: set[Path] = set()
    for src in files:
        subfolder = sanitize_subfolder(mapping.get(src.name, FALLBACK_FOLDER))
        target = resolve_collision(dest_dir / subfolder / src.name, reserved)
        reserved.add(target)
        plan.append((src, target))
    return plan


def print_dry_run(plan: list[tuple[Path, Path]], source_dir: Path, dest_dir: Path) -> None:
    """Render a crisp rich table previewing all planned file moves."""
    table = Table(
        title=f"Dry Run Preview ({len(plan)} file{'s' if len(plan) != 1 else ''})",
        header_style="bold cyan",
        border_style="dim",
    )
    table.add_column("File", style="white", no_wrap=True)
    table.add_column("Destination Subfolder", style="cyan")
    table.add_column("Action", style="green")

    for src, dst in plan:
        try:
            rel_parent = dst.parent.relative_to(dest_dir)
            subfolder = str(rel_parent)
        except ValueError:
            subfolder = str(dst.parent)

        if dst.name != src.name:
            action = f"[yellow]Rename & Move[/yellow] ({dst.name})"
        else:
            action = "[green]Move[/green]"
        table.add_row(src.name, subfolder, action)

    console.print()
    console.print(f"[dim]Source:[/dim] {source_dir}  [dim]→  Destination:[/dim] {dest_dir}")
    console.print(table)
    console.print()


def execute_moves(
    plan: list[tuple[Path, Path]],
    history_path: Path = Path(HISTORY_FILENAME),
) -> list[tuple[Path, Path]]:
    """Move each file in plan and record all moves in move_history.csv."""
    moved: list[tuple[Path, Path]] = []
    timestamp = datetime.now(timezone.utc).isoformat()

    history_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not history_path.exists()

    with history_path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if write_header:
            writer.writerow(["timestamp", "source", "destination"])
        for src, dst in plan:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            writer.writerow([timestamp, str(src.resolve()), str(dst.resolve())])
            moved.append((src, dst))

    return moved


def undo_last_run(history_path: Path = Path(HISTORY_FILENAME)) -> int:
    """Restore every file recorded in move_history.csv and remove the log."""
    if not history_path.exists():
        console.print(f"[yellow]No {history_path.name} found. Nothing to undo.[/yellow]")
        return 0

    with history_path.open("r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    restored = 0
    for row in reversed(rows):
        src = Path(row["source"])
        dst = Path(row["destination"])
        if dst.exists():
            src.parent.mkdir(parents=True, exist_ok=True)
            target = resolve_collision(src)
            shutil.move(str(dst), str(target))
            restored += 1
        else:
            console.print(f"[yellow]Warning:[/yellow] file missing at {dst}, skipping.")

    history_path.unlink()
    return restored


def run_organize() -> None:
    """Interactive workflow for organizing files."""
    src_input = Prompt.ask("Source folder", default=DEFAULT_SOURCE).strip() or DEFAULT_SOURCE
    dst_input = Prompt.ask("Destination folder", default=DEFAULT_DEST).strip() or DEFAULT_DEST
    instruction = Prompt.ask(
        'How should files be organized? [dim](e.g. "organize by first letter into A-Z folders")[/dim]'
    ).strip()

    if not instruction:
        console.print("[yellow]Cancelled: an organization instruction is required.[/yellow]")
        return

    source_dir = Path(src_input)
    dest_dir = Path(dst_input)

    try:
        files = collect_files(source_dir)
    except FileNotFoundError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return

    if not files:
        console.print(f"[yellow]No eligible files found in {source_dir}.[/yellow]")
        return

    try:
        api_key = get_api_key()
        with console.status(f"[cyan]Thinking with {MODEL_NAME}...[/cyan]"):
            mapping = classify_files_batch([f.name for f in files], instruction, api_key)
    except Exception as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return

    plan = build_move_plan(files, dest_dir, mapping)
    print_dry_run(plan, source_dir, dest_dir)

    if not Confirm.ask("Proceed with moving these files?", default=True):
        console.print("[yellow]Cancelled. No files were moved.[/yellow]")
        return

    moved = execute_moves(plan, Path(HISTORY_FILENAME))
    console.print(
        f"[green]Done![/green] Moved [bold]{len(moved)}[/bold] file(s). "
        f"Log saved to [cyan]{HISTORY_FILENAME}[/cyan]."
    )


def run_undo() -> None:
    """Interactive workflow for undoing the last organize run."""
    restored = undo_last_run(Path(HISTORY_FILENAME))
    if restored:
        console.print(
            f"[green]Undo complete![/green] Restored [bold]{restored}[/bold] file(s) "
            f"and removed [cyan]{HISTORY_FILENAME}[/cyan]."
        )


def print_banner() -> None:
    """Render the welcome banner."""
    console.print()
    console.print(
        Panel.fit(
            "[bold cyan]AI File Organizer[/bold cyan]\n[dim]Sort any folder using plain English[/dim]",
            border_style="cyan",
            padding=(0, 2),
        )
    )


def main() -> None:
    """Display the interactive terminal menu loop."""
    try:
        print_banner()
        while True:
            console.print("\n[bold]Menu[/bold]")
            console.print("  [cyan][1][/cyan] Organize files")
            console.print("  [cyan][2][/cyan] Undo last run")
            console.print("  [cyan][3][/cyan] Exit")
            choice = Prompt.ask("Select an option", choices=["1", "2", "3"], default="1")

            if choice == "1":
                run_organize()
            elif choice == "2":
                run_undo()
            elif choice == "3":
                console.print("[dim]Goodbye![/dim]")
                break
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted. Exiting cleanly.[/yellow]")


if __name__ == "__main__":
    main()
