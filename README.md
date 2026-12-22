# Nightmare Creatures: definitive PC port

A fan project that makes the 1997 PC version of **Nightmare Creatures** (Kalisto) run properly
on today's Windows and Linux. It fixes its bugs and adds the best parts of the PlayStation and
Nintendo 64 versions.

It does **not** remake the game in a new engine. The original program is left unchanged on disk.
A small DLL (`WINMM.dll`) placed next to it patches the game in memory when it starts, after
checking that it is the expected version. Every change can be switched on or off, and the
default is the game as it was released.

> **You need your own copy of the game** (the Windows CD, version 1.0). This repository contains
> no game files: only our own code, tools and documentation.
>
> Not affiliated with or endorsed by Kalisto, Activision or any rights holder.

**Status: first player test.** Everything below is built and checked with scripted test runs and
recordings. Full playthroughs by people are still to come, and that is where you come in.

## Playing it

1. Download **`NightmareCreaturesPort-Setup.exe`** from the [Releases](../../releases) page.
2. Run it (if Windows warns that it is unsigned: **More info > Run anyway**), choose your CD,
   disc image or game folder, and click **Install**.
3. Play, and please [report every bug](../../issues/new/choose) you find, with the two log files
   the form asks for.

The [player guide](docs/PLAYER_GUIDE.md) has the details, the known limits, and how to uninstall.

## What it does

**Runs on modern systems**
* Windows 10 and 11; Linux through Wine.
* Runs at the right speed. On today's PCs the original ran far too fast because nothing held back
  its frame rate.
* No CD needed, and the music plays from files.
* Settings and saves go in your user folders instead of the game folder.

**Fixes**
* Bugs from the original release, from crashes (for example losing focus could end the game) to
  music that restarted instead of resuming. Each fix is listed with its evidence in
  [`docs/BUG_LIST.md`](docs/BUG_LIST.md).

**The best of every version**
* Features from the PlayStation and N64 releases: PS1 Europe's attract demos, the PS1 camera
  speed, the PS1's music fades, the N64's Adrenaline option and fight draw distance, and Japan's
  difficulty rules. They come as **Classic**, **Enhanced** or **Custom** modes.
* Cut and unused content restored as options: the GAT gun, the ATR item, a top-down camera and a
  hidden developers' gallery level ([`docs/UNUSED_CONTENT.md`](docs/UNUSED_CONTENT.md)).

**Modern options (all off by default, same look and rules)**
* Widescreen (Hor+), a Direct3D 11 renderer with up to 8x resolution, 4x multisampling and
  anisotropic filtering, and smooth in-between frames at your monitor's refresh rate.
* A new sound mixer: no cut-off sounds, surround placement, the PS1's sound pitch back.
* Quick save and quick load anywhere (F5 / F9), gamepad support and higher engine limits.
* An optional AI partner who fights beside you ([`docs/PARTNER.md`](docs/PARTNER.md)).
* Most switches are in a **Port Options** page inside the game's own menus; the rest are in
  `ncport.ini` ([`docs/PROXY.md`](docs/PROXY.md) lists every key).

## Building it (developers)

Needs: Windows 10/11, Python 3, Git, and Visual Studio Build Tools with the 32-bit (x86) C compiler.

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r tools\requirements.txt
.venv\Scripts\python.exe -I port\build.py winmm
.venv\Scripts\python.exe -I port\build.py test
.venv\Scripts\python.exe -I port\build.py installer
```

The test install (`tools/port/test_install.py`) is built from your own extracted CD. The tools
in `tools/disc/` unpack a disc image you made yourself. [`docs/PROXY.md`](docs/PROXY.md) and
[`docs/LINUX.md`](docs/LINUX.md) describe the setup step by step.

## Documentation

Everything learned about the game is written down, each finding marked **CONFIRMED** (tested) or
**HYPOTHESIS**:

* [`docs/BASE_ENGINE.md`](docs/BASE_ENGINE.md): why the PC program is the base.
* [`docs/FEATURE_MATRIX.md`](docs/FEATURE_MATRIX.md): what each version has.
* `docs/PHASE3_REPORT.md` to `docs/PHASE8_REPORT.md`: what each stage of the work did.
* `docs/engine/` and `docs/formats/`: how the engine and its files work.
* [`CHANGELOG.md`](CHANGELOG.md): every change.

## How this was made

The code in this repository was written by an AI, Anthropic's Claude, working with me. I'm not a
programmer. I set the goals and the rules (patch the original, never rebuild it; keep the
original look; nothing that needs or shares game files), made the decisions, supplied and checked
the game versions, and tested the results.

That is also why the documentation is so detailed. Every finding is written down with how it was
found and marked **CONFIRMED** (checked by running or reading the game) or **HYPOTHESIS** (still
to check), so anyone can verify the work instead of taking it on trust. Corrections are welcome.

## Licence

The code and documentation in this repository are under the MIT licence ([`LICENSE`](LICENSE)).
Nightmare Creatures itself is not: it belongs to its rights holders.
