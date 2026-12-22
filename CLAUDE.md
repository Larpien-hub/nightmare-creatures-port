# Nightmare Creatures: definitive PC port (project rules)

**At the start of every session read this file and `docs/NOTES.md`.**

## Goal

One definitive PC version of Nightmare Creatures (1997, Kalisto, LibSys engine). It takes
the best of the PlayStation, Nintendo 64 and Windows releases (mobile excluded), fixes all
bugs, restores cut and regional content where possible, runs on Windows 10/11 and Linux,
and adds modern features including 2-player co-op. This is done by **patching an original
engine**, never by writing a new one.

## Hard rules (from the user, not negotiable)

1. **Never modify `originals/`.** Work only on copies. (Files there are read-only on purpose.)
2. **No new engine, no Unity / Unreal / Godot / any modern engine.** The final port uses an
   engine an original release already used (expected: the Windows x86 build; confirm or
   challenge with evidence). Console versions are **donors**: convert their data to the base
   engine's formats and patch the base executable (code patches, code caves, hooks, proxy
   DLL, injected C). Compatibility wrappers (graphics/input/audio, e.g. dgVoodoo2-style) are fine.
3. **Work in phases. Finish and report each phase, then STOP and wait for approval.**
4. **Keep everything reversible:** git, commit after each meaningful step with a clear
   message, keep `CHANGELOG.md` up to date.
5. **Be honest.** Say when something is impractical or uncertain. Mark every finding in
   `docs/` as **CONFIRMED** (verified by testing) or **HYPOTHESIS**.
6. **Legal:** personal use. Never design anything that redistributes copyrighted game assets
   or executables. Shareable output = tools, patches and documentation that need the user's own
   copy. Git never contains game data (see `.gitignore`).
7. Nightmare Creatures II, if added, goes to `reference/nc2/` (read-only, reference only).

## How the user wants to work

* The user learns by **watching**: briefly explain what you are about to do and why, then
  summarise what you found.
* Build small **viewer tools early** so discoveries can be checked by eye.
* Many small verified steps rather than big leaps.
* Keep `docs/NOTES.md` current so any later session can continue.

## Phases

0 unpack and inventory (done) · 1 open every version up + unused-content hunt (done) ·
2 compare versions, choose base (done; base: `docs/BASE_ENGINE.md`) · 3 base running on
modern Windows/Linux (done: `docs/PHASE3_REPORT.md`) ·
4 best-of-all + bug fixes + regional variants (done: `docs/PHASE4_REPORT.md`) · 5 cut/unused content
(done: `docs/PHASE5_REPORT.md`; hand tests and follow-ups in `docs/NOTES.md`) · 6 modern features (done: `docs/PHASE6_REPORT.md`) ·
7 2-player co-op (done as an AI companion; two humans judged impractical: `docs/PHASE7_REPORT.md`) ·
8 modernize the original engine from the inside, original look and features kept (done: `docs/PHASE8_REPORT.md`; plan `docs/PHASE8_PLAN.md`).
Full phase text: `docs/PROJECT_BRIEF.md` (the user's specification, verbatim).

## Layout

| Folder | Content | In git? |
|---|---|---|
| `originals/` | `archives/` (8 source archives), `media/<ID>/` (their contents). Read-only, hashed. Nothing else goes here | no |
| `work/` | extracted / converted data, scratch | no |
| `tools/` | our extractors, converters, viewers (`requirements.txt` for the venv) | yes |
| `docs/` | `INVENTORY.md`, `NOTES.md`, `TOOLS.md`, `formats/`, `engine/`, `hashes/` | yes (not `docs/previews/`) |
| `reference/` | `captures/` (footage, screenshots), `nc2/` | no |
| `port/` | final patched game: build scripts and patches in git, built game files not | partly |

Version IDs: `ps1_usa`, `ps1_eur`, `ps1_ger`, `ps1_jpn`, `n64_usa`, `win_iso`;
BIOS images: `ps1_bios` (Sony firmware: never in git, never redistributed).

## Conventions

* Run Python tools from the project root: `.venv\Scripts\python.exe -I tools\...`.
  Never run anything from inside `originals/` or `work/` (untrusted data).
* Every tool explains itself in its docstring (the user reads them to learn).
* New format knowledge → `docs/formats/<name>.md`; engine knowledge → `docs/engine/`.
* After changing anything in `originals/` manifests: you shouldn't. Verify with
  `tools\inventory\hashtree.py originals docs\hashes\originals.tsv --verify`.
* Commit messages: short imperative summary line, then details.
