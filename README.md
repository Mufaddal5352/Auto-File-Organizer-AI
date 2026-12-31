# Universal AI Terminal File Organizer

A clean, beginner-friendly CLI tool powered by **Google Gemini** (`gemini-3.5-flash-lite`) and **Rich** that sorts any folder using plain-English instructions.

It sends all eligible filenames in **one batch** to Gemini, displays a **Dry Run preview table** before touching anything, prevents overwriting duplicate files, and logs every move so you can **undo the last run** anytime.

![AI File Organizer CLI Demo](docs/cli-demo.png)

## Quick Start

Install the tool once in editable mode:

```bash
pip install -e .
```

Then launch it from **any directory** in your terminal:

```bash
file-organizer
```

*(You can also use the convenience alias `fileorganizer`, or run `python ai_file_organizer.py` directly.)*

## Example Prompts

- `"organize by first letter into A-Z folders"`
- `"group invoices into Finance and images into Photos"`
- `"sort by file type into Documents, Media, Archives, and Code"`
- `"group school notes into Study and receipts into Expenses"`

Any file Gemini isn't sure about is placed in `Needs_Review`.

## Get a Free Gemini API Key

1. Visit Google AI Studio: https://aistudio.google.com/apikey
2. Create a free API key.
3. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
4. Open `.env` and replace `your_api_key_here` with your key:
   ```env
   GEMINI_API_KEY=your_actual_key_here
   ```
   *(If `.env` is missing, the CLI will prompt you to paste your key in the terminal.)*

> **Security note:** Keep your `.env` file private and never commit it to GitHub. It is already listed in `.gitignore`.

## Usage

When you run `file-organizer`, you'll see an interactive menu loop:

```text
╭────────────────────────────────────╮
│  AI File Organizer                 │
│  Sort any folder using plain English│
╰────────────────────────────────────╯

Menu
  [1] Organize files
  [2] Undo last run
  [3] Exit
```

- **`[1] Organize files`** — Prompts for source folder (default `./Inbox`), destination folder (default `./Organized`), and your instruction. Shows a Dry Run table (`File`, `Destination Subfolder`, `Action`) and asks for confirmation before moving anything.
- **`[2] Undo last run`** — Reads `move_history.csv`, restores every file to its original path, and removes the log file.
- **`[3] Exit`** — Closes the CLI cleanly.

Duplicate filenames are automatically renamed (`_1`, `_2`, etc.) so nothing is overwritten. Hidden files (starting with `.`), temp downloads (`.tmp`, `.crdownload`, `.part`), and `move_history.csv` are skipped.

## Running the Tests

The test suite uses `pytest` and mocks the Gemini API, so **no real API key is required**:

```bash
python -m pytest -v
```

## Safety Note

Always test on a small sample folder (like `./Inbox` with a few dummy files) before pointing the organizer at important personal or work directories.
