# Project brief (the user's specification, saved verbatim on 2026-11-30)

This is the full task description the project is built on. `CLAUDE.md` summarises the rules;
this file has every phase in full detail.

---

# PROJECT: Nightmare Creatures 1, the definitive PC port (patch the original engine, no new engine)

## Goal
Produce ONE definitive PC version of Nightmare Creatures (1997, Kalisto, built on Kalisto's proprietary LibSys engine) that:
1. Takes the best feature, asset or behavior from EVERY release (PlayStation, Nintendo 64, Windows; the mobile version is excluded).
2. Has every bug fixed.
3. Restores cut, unused and regional content where possible.
4. Runs without problems on Windows 10/11 and Linux.
5. Has modern features, including 2-player co-op.

## Source material
Copy everything into this project and keep it organised:
- originals/   : untouched copies, READ-ONLY, hashed
- work/        : extracted and converted data, scratch space
- tools/       : the extractors, converters and viewers you write
- docs/        : everything you learn (formats, engine notes, findings)
- reference/   : read-only research material and captured footage
- port/        : the final patched game and its build scripts

## HARD RULES
1. NEVER modify originals/. Work only on copies.
2. DO NOT build a new engine and DO NOT port the game to Unity, Unreal, Godot or any other modern engine. I have seen old games break on modern engines. The final port MUST use an engine that one of the original releases already used, and you pick the best of them. Expect this to be the Windows (x86) build, since the console builds run MIPS code on console hardware. Confirm or challenge this with evidence after analysis.
3. The console versions (PS1, N64) are DONORS: analyse them and bring their better assets, behavior and fixes INTO the chosen base engine, by converting data to the base engine's formats and by patching the base executable (code patches, code caves, hooks, a proxy DLL, injected C code). Compatibility wrappers for graphics, input and audio (for example dgVoodoo2-style wrappers) are fine, but not a replacement engine.
4. Work in phases. Finish and report each phase, then STOP and wait for my approval before starting the next.
5. Keep everything reversible: use git, commit after each meaningful step with a clear message, and keep a CHANGELOG.md.
6. Be honest. If something is impractical or you are unsure, say so instead of guessing. Mark each finding in docs/ as CONFIRMED (verified by testing) or HYPOTHESIS.
7. Legal: this is for personal use. Never design anything so that copyrighted game assets or executables would be redistributed. Any shareable output must be tools, patches and documentation that require the user's own copy of the game.

## HOW TO WORK WITH ME
I learn best by watching things being done and seeing how they work. So:
- Briefly explain what you are about to do and why, then summarise what you found afterwards.
- Build small VIEWER tools early (texture viewer, then model viewer, level viewer, audio player) so I can see each discovery with my own eyes and verify your claims.
- Prefer many small verified steps over big leaps.
- Keep a running docs/NOTES.md so any later session can pick up where we stopped. At the start of every session, read CLAUDE.md and docs/NOTES.md.

## PHASES

### Phase 0: Unpack and inventory
- Extract every archive fully (including nested archives, disc images and ROMs). Hash every file.
- Identify what each thing is: PS1 disc image, N64 ROM, Windows installs, patches, fixes, videos, music, manuals, extras. Note region and language of each.
- Write docs/INVENTORY.md with a table of every version found, its platform, region, and contents.
- Tell me which platforms actually exist in the archives. If an expected version (PS1, N64, Windows) is missing, say so clearly.
- Check which tools are available on this machine (Python, a compiler, Ghidra, 7-Zip, and so on) and tell me what we need to install.
STOP and report.

### Phase 1: Open every version up into open formats, and hunt for unused content
For each version, write extractors and converters that turn the game data into formats you work with best (for example PNG for textures, glTF or OBJ for models and levels, WAV or OGG for audio, MP4 or PNG sequences for video, JSON for level, enemy and animation data).
- Start with the Windows version because it is easiest to run and inspect, and use it to learn the engine's data structures. Then do PS1 and N64, reusing what you learn.
- Reverse engineer the executables (Ghidra or similar). Document file formats in docs/formats/ and engine internals in docs/engine/.
- Verify with viewers. Capture reference footage and screenshots from each version running (emulators for PS1 and N64) into reference/captures/.
- UNUSED CONTENT HUNT (do this as you extract): look in every version for unused or orphaned data (models, animations, textures, sounds, level fragments, text strings, developer or debug features, leftover cheat codes), and compare versions for content present in one but missing in another. Log everything in docs/UNUSED_CONTENT.md with a confidence level and a preview from your viewers.
STOP and report.

### Phase 2: Compare versions and choose the base
- Build docs/FEATURE_MATRIX.md: for every aspect (graphics, models, textures, camera, controls, combat feel, enemy behavior and AI, level layout and content, difficulty, music, sound, cutscenes, UI, bugs, extras), say which version does it best and why, with evidence.
- Build docs/BUG_LIST.md: every bug and glitch found in each version, and whether other versions avoid it.
- Recommend the BASE ENGINE (one of the original engines) with justification. I approve before you proceed.
STOP and report.

### Phase 3: Get the base running perfectly on modern systems
- Windows 10/11: fix compatibility (graphics API wrapper, installer and registry assumptions, timing, audio, resolution, no admin rights needed).
- Linux: package it to run reliably (through Wine or Proton with a one-click launcher). Be honest that this is a compatibility layer and not a native binary, since we are not rebuilding the engine.
- Verify against reference captures that it plays exactly like the original.
STOP and report.

### Phase 4: Best of every version, bug fixes, and regional variants
- For each item in the feature matrix, convert donor assets and port donor behavior into the base engine, one at a time, each tested against reference captures and committed separately.
- Fix every bug in BUG_LIST.md through executable or data patches.
- Offer a content selector where practical (choose which version's enemy behavior, soundtrack or textures to use), plus a "Classic" mode matching one original version exactly and an "Enhanced" mode with every improvement.
- Restore regional variants as selectable options: the Japanese version removed decapitated heads impaled on garden railings (other regions have them), and the German version uses black blood instead of red. Let me choose either behavior.
STOP and report.

### Phase 5: Cut, unused and cancelled content
Known from a developer interview (producer/game designer Cyrille Fontaine) and other sources:
- NC1 originally planned 5 playable characters; only Ignatius and Nadia shipped. The other three are undocumented.
- Levels were cut during development, including a Manche Tube tunnel construction site level on the way to Paris. It was reportedly never fully built.
- The designer wanted more staged scare moments (such as the wolf bursting through the door in level 1 and the gargoyle statue coming alive) and said there were too few.
- Weapon and power progression was added at the last minute and is underdeveloped.
- The designer would have preferred parry/dodge combat over combos.
- No NC1 prototype or beta build is publicly known. The widely circulated Dreamcast prototype belongs to Nightmare Creatures II, not NC1. Do not assume any cut level or character exists as finished assets.

Tasks, in this order:
1. Restore any unused content found in Phase 1 that can work in the base engine.
2. Add extra scripted scare events in the style of the wolf and gargoyle moments.
3. Rework weapon and power progression, and add an optional parry/dodge combat mode kept separate from the original combat so Classic mode stays faithful.
4. ONLY if level and character formats are understood well enough, attempt to recreate the Manche Tube level and extra playable characters as NEW original content, built in the engine's own data formats. Ask me before starting this item.
Anything recreated must be clearly marked as recreated in docs/ and in an in-game extras or credits screen.
STOP and report.

### Phase 6: Modern features
Implement through patches, hooks and a proxy DLL, in this order of difficulty:
1. Any resolution and correct widescreen with fixed FOV and HUD scaling.
2. Full controller support (XInput or SDL-based), vibration, complete key and button remapping.
3. A modern settings menu, difficulty options (including assist mode), subtitles, accessibility (colorblind support, text size).
4. Checkpoints, quick save or save-anywhere, a proper pause menu with restart-from-checkpoint.
5. Upscaled or HD textures and modern audio handling.
6. Frame rate above the original. First investigate whether game logic is tied to frame rate. If it is, find and fix the timing code, and tell me honestly if it is not safely possible.
7. Achievements, a stats screen, and an extras gallery (concept art, enemy entries, music from every version).
STOP and report.

### Phase 7: 2-player co-op (headline feature, built last)
Build this after the base is stable and you deeply understand the engine.
- 2 human players in the same screen through the whole campaign, each choosing either playable character, on 2 controllers or on 2 keyboards (split layouts).
- If playing alone, an AI-controlled second player so I never feel lonely: follows me, fights nearby enemies, avoids hazards, picks up items, with Passive, Balanced and Aggressive settings and a "call partner" command. A second human can drop in or out at any time by pressing Start.
- Revive system: a downed hero can be revived by the partner within a few seconds.
- Shared camera that keeps both heroes in view, with a rule for when they drift apart.
- Separate health and inventory, enemy scaling in co-op, and optionally team attacks when both heroes are close.
- FIRST investigate and report whether the engine has any second-player or multi-entity support. It almost certainly assumes one player in camera, AI targeting, collision, UI, saves and level scripts, so list every place that assumes "the player" before changing anything. If full co-op is impractical in the patched engine, propose a fallback (AI companion only) and ask me.
STOP and report.

## Nightmare Creatures 2 (reference only)
Nightmare Creatures II (PlayStation and Dreamcast, 2000) is a different game with its own content. It is NOT part of this merge. If I add it, it goes in reference/nc2/, read-only, used ONLY to understand how the LibSys engine evolved and to interpret unclear data or code in NC1. Nightmare Creatures III was cancelled, so there is nothing to include.
