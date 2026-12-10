# NoteIndex

One search box for every project, note, and script. SQLite FTS5, incremental indexing,
and a standalone HTML export you can keep open in a browser.

Run every command from the project root with `python noteindex.py ...`.

[![CI](https://github.com/Aarish-khatib/NoteIndex/actions/workflows/ci.yml/badge.svg)](https://github.com/Aarish-khatib/NoteIndex/actions/workflows/ci.yml)

## Index

```powershell
# Index everything under C:\Projects
python noteindex.py index C:\Projects

# Narrow to specific file types
python noteindex.py index C:\Projects --ext md --ext luau --ext py

# Re-run any time; unchanged files are skipped
python noteindex.py index C:\Projects
```

Default extensions include Markdown, text, reStructuredText, Python, JS/TS/JSX,
Luau, Lua, JSON, YAML, TOML, INI, HTML/CSS/SCSS, CSV, SQL, XML, PowerShell,
shell, batch, and Rojo XML (`.rbxmx`, `.rbxlx`). Files over 2 MB are skipped
(`--max-mb` to change). A filtered re-index only refreshes or removes entries
matching the selected file extensions. If a requested path is unavailable,
the command exits before changing the index.

## Search

```powershell
python noteindex.py search "data store"
python noteindex.py search checkpoint --ext luau --limit 5
python noteindex.py search "brainrot clipper" --any
python noteindex.py search "travel budget" --json
```

Output is `path:line: excerpt`. With FTS5, results are ranked by BM25; on the
LIKE fallback they are ranked by term frequency.

## Recent, stats, and export

```powershell
python noteindex.py recent --days 7
python noteindex.py stats
python noteindex.py export notes.html
```

`export` writes a single self-contained HTML file with instant client-side search.
The export embeds indexed document text and local paths so search works offline.
Treat it as a private copy of the indexed material: review every included
document before sharing, and do not commit generated exports. Git ignores them.
No server needed.

## Notes

- The database defaults to `notes.db` next to `noteindex.py`; override with `--db`
  or the `NOTEINDEX_DB` environment variable.
- Dot-directories (`.git`, `.venv`, …), `node_modules`, `dist`, and `build` are skipped.
- File symlinks encountered inside indexed directories are skipped so a link cannot silently pull material from outside the selected tree. A top-level path explicitly passed to `index` is resolved and treated as an intentional selection.
- If your Python's SQLite lacks FTS5, the tool automatically falls back to LIKE
  matching and says so.
- Requires Python 3.10+ and uses only the standard library.

## Tests

```powershell
python tests\test_noteindex.py -v
```

## CI

`.github/workflows/ci.yml` runs the suite on `windows-latest` and `ubuntu-latest` with Python 3.12 on every push and pull request.

## License

MIT. See `LICENSE`.
