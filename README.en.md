<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="Nothing Here: a stealth study card on the Windows wallpaper layer, for vocabulary and reading while you pretend to work">
</p>

[English](README.en.md) · [中文](README.md)

Nothing Here is a small study card that sits on the wallpaper layer (or floats above windows). The tray name is **Nothing Here**. Only one instance runs at a time.

The surfaces that work today are **Words** (including spelling tests) and **Reading**. **Exam** in the tray is still a reserved entry.

<p align="center">
  <img src="./assets/readme/workflow.svg" width="100%" alt="On the words surface the card hides the translation by default; you can flip it, mark known or unknown, and a separate wage strip counts in real time">
</p>

## What it does

| Feature | Notes |
| --- | --- |
| **Vocabulary** | IELTS / CET-4 / CET-6 / Kaoyan / Japanese; phonetics, gloss, example sentence |
| **Spelling test** | Invite after a high enough accuracy, or start from the tray |
| **Daily goal** | Unknown words go on today's list; after the goal, review with a mix of old words |
| **Slay and recycle bin** | Mastered words leave the draw pool; restore them from the tray |
| **Look** | Minimal stealth: light, dark-on-white inverted, or a custom text color |
| **Desktop embed** | Default is glued to the desktop; switch to “float above windows” |
| **Reading** | Import txt, md, html, epub, docx, odt, fb2; remembers position |
| **Loaf timer** | Wage strip accrues today's pay on the work clock; the board also counts seconds the card is visible |
| **Hide hotkey** | Ctrl+Alt+S hides everything; you can also hide the card alone |
| **Account** | Tray login pushes words and books to a cloud snapshot; cloud sync overwrites the matching local data |

How to use it: [`docs/使用教程.md`](docs/使用教程.md) (Chinese). Terms: [`docs/GLOSSARY.md`](docs/GLOSSARY.md). All docs: [`docs/README.md`](docs/README.md).

## Requirements

- Windows 10 or later
- Python 3.9+ (3.12 / 3.14 in development)
- See [`requirements.txt`](requirements.txt): `PyQt6`, `PyQt6-WebEngine`, `pynput`

If a **run-as-admin** foreground app owns the global hotkey, start this app as admin too, or leave that app first.

## Site

Static pages live in `site/`. Accounts and cloud snapshots live in `server/`. Locally:

```powershell
pip install -r server/requirements.txt
python -m server
```

Open `http://127.0.0.1:8787/`. Tray **Account → Log in** uses the same address by default, so you can test push and cloud sync on this machine. When you have a domain, change the API field in the login dialog, or set `NOTHING_HERE_API`.

## Run

```powershell
git clone https://github.com/yuanzal/nothing-here.git
cd nothing_here

py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Same thing:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m nothing_here
```

System tray: a dark rounded **N**, tooltip **Nothing Here**. Right-click for hide/show, look, surface, and loaf timer.

Progress file: `%APPDATA%\NothingHere\study.db`

## Develop and test

```powershell
$env:PYTHONPATH = "src"
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

```
src/nothing_here/
  app.py           # wiring, lifetime, single instance
  domain/          # weights, draw, daily goal, spelling, reading, loaf (no Qt / no DB)
  vocab/           # vocab protocol, example-source protocol
  storage/         # SQLite
  ui/              # card, wage strip, tray
  desktop/         # Windows desktop embed
  input/           # global hotkey, spelling key hook
data/*.json        # vocab JSON
scripts/           # vocab build, example fill (offline; the app does not use the network at runtime)
```

Specs and later increments: [`docs/README.md`](docs/README.md) (Chinese).

## Extensibility

| Extension | Easy now? | Notes |
| --- | --- | --- |
| **Vocab** | Yes | `VocabSource` + `load_sources()`; add JSON or write your own |
| **Example source** | Yes | `ExampleSource`; chain them, first hit wins |
| **Surface** | Words and reading work | Exam is still only a menu item; no Surface registry |
| **Spelling test** | Under words | A card state on the words surface, not a fourth surface |

**Vocab / examples are already pluggable.** **A new surface still has to be wired through `app` / `ui` / `domain`; registering one class is not enough.**

<details>
<summary>Vocab API</summary>

### Protocol

```python
# src/nothing_here/vocab/protocol.py
@dataclass(frozen=True)
class Entry:
    word: str
    phonetic: str
    translation: str
    example: str = ""

class VocabSource(Protocol):
    source_id: str      # unique, e.g. "cet4"
    display_name: str   # tray label, e.g. "四级" / "N3"
    family: str         # tray group, e.g. "英语" / "日语"
    def iter_entries(self) -> Iterable[Entry]: ...
```

- Progress key is `word.casefold()`, **without** `source_id`; switching lists shares the same row.
- The app only reads words through the protocol. Do not hard-code a JSON path in `app`.

### Path A: add an ECDICT JSON (usual)

1. Get ECDICT `ecdict.csv` (do not commit it).
2. Export (`tag` must **exact-match** a whitespace-split field in CSV `tag`):

   ```powershell
   .\.venv\Scripts\python.exe scripts\build_ecdict.py path\to\ecdict.csv --tag toefl -o data\toefl.json
   # or all known tags at once:
   .\.venv\Scripts\python.exe scripts\build_ecdict.py path\to\ecdict.csv --all
   ```

3. Fill examples (Tatoeba + Youdao bilingual; **do not** invent template sentences):

   ```powershell
   .\.venv\Scripts\python.exe scripts\example_sentences.py data\toefl.json
   ```

4. Register in [`src/nothing_here/vocab/registry.py`](src/nothing_here/vocab/registry.py):

   ```python
   def load_sources() -> list[VocabSource]:
       return [
           # ...existing...
           JsonVocabSource("toefl", "托福", data_file("toefl.json"), "英语"),
       ]
   ```

5. Add the JSON to [`scripts/nothing_here.spec`](scripts/nothing_here.spec) `datas`, or the packaged build will not include it.

JSON shape:

```json
[
  {
    "word": "abandon",
    "phonetic": "əˈbændən",
    "translation": "放弃；抛弃",
    "example": "He decided to abandon the project."
  }
]
```

### Path B: write a `VocabSource`

Implement `source_id` / `display_name` / `family` / `iter_entries()`, then append it in `load_sources()`. Data may come from another file format or a read-only remote mirror as long as you return `Entry`. **Whether runtime networking is allowed is your constraint** (bundled lists: no network at runtime).

### Example sources

```python
# src/nothing_here/vocab/examples.py
class ExampleSource(Protocol):
    source_id: str
    def example_for(self, word: str) -> str: ...
```

Today there is only `EntryExampleSource` (the `example` field on the entry). To add a second source: implement the protocol → put it in `load_example_sources()`; `resolve_example` takes the first non-empty result.

### Bundled lists

| source_id | Tray name | File | ECDICT tag |
| --- | --- | --- | --- |
| `ielts` | 雅思 | `data/ielts.json` | `ielts` |
| `cet4` | 四级 | `data/cet4.json` | `cet4` |
| `cet6` | 六级 | `data/cet6.json` | `cet6` |
| `ky` | 考研 | `data/ky.json` | `ky` |
| `jp_n5` … `jp_n1` | N5–N1 | `data/jp_n5.json` … | OpenJLPT list + Tomoshi Chinese glosses |

- Rebuild English lists: `python scripts/build_ecdict.py path/to/ecdict.csv --all`
- Rebuild Japanese lists: `python scripts/build_jlpt.py` (one file per N5–N1; cache `data/cache/openjlpt/` and `data/cache/tomoshi/` is gitignored. First run needs `zstandard` to unpack `.zst`)
- Fill English examples: `python scripts/example_sentences.py data/cet4.json data/cet6.json data/ky.json`  
  (downloads / uses Tatoeba dumps under `data/cache/`, which is gitignored)
- **The running app does not use the network.** Spelling does not add a Japanese input mode; use the system IME.

</details>

<details>
<summary>Adding a surface</summary>

Tray **Surface** has **Words / Reading / Exam**. `surface_id` is `word` or `read`. Clicking Exam stays on the current surface. Reading page turns live in `domain/read.py`, body extraction for epub and friends in `domain/formats.py`, books and progress in `storage`, the card in `ui/read_window.py`.

The card (`CardWindow`), desktop embed, hotkey, and look are **container** capabilities. Drawing, grading, and spelling all sit on the words path. There is **no** `Surface` registry like `VocabSource`. The reserved item is a product and menu slot, **not** “implement a class, register one line, get a new surface”.

To actually add a surface (Exam as an example): write the spec in [`docs/GLOSSARY.md`](docs/GLOSSARY.md) and [`docs/需求变更/`](docs/需求变更/), then add pure rules in `domain/`, tables in `storage`, UI, a real `surface_id` from `tray`, and branches in `app.py` `choose_surface` / `_render`. Spelling belongs to words; do not take a new `surface_id`. Until there is a stable `Surface` protocol, **each new surface has to change `app` + `tray` + `card`**.

</details>

## Design

- **Local first**: progress, look, position, and daily state live in SQLite.
- **Testable domain**: `domain` does not import PyQt, pynput, or a concrete DB.
- **Pluggable vocab / examples**: protocol + registry.
- **Surfaces grow one by one**: ship words first, then add surfaces from a spec, instead of an empty framework.

## Release

Push a `v*` tag to run Actions: build a Windows zip and attach it to the Release.

```powershell
git tag v0.3.0
git push origin v0.3.0
```

Local pack: `.\scripts\build_release.ps1` → `dist\NothingHere-<version>-win64.zip` (version from `src/nothing_here/__init__.py`).

The Source code zip on the tag page is only source; the installer is an Asset on **Releases**.

## Contribute and license

Issues and PRs welcome. Before adding a vocab list or a surface, check [`docs/GLOSSARY.md`](docs/GLOSSARY.md) and [`docs/需求变更/`](docs/需求变更/) so you do not fight the single-card model or existing terms.

License: MIT. See [`LICENSE`](LICENSE). Third-party pieces follow their own licenses.
