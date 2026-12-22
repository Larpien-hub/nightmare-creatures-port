"""The script of the project videos: narration, shots and captions, as data.

Two videos are built from it by make_video.py:

  DEVLOG   the whole project, phase by phase (about 12 minutes)
  TRAILER  a short cut for sharing (about 2-3 minutes)

Each segment is one narrated passage:

  id        a short name; the voice file is voice/<video>/<id>.wav (or .mp3)
  chapter   optional: a chapter card shown before the segment ("Phase 3", "It runs")
  say       the narration (what the voice reads; also the subtitle text)
  hold      optional: seconds of footage (music only) after the narration, for montages
  shots     what is on screen while it is read, shown one after another, each for an equal
            share of the time:
              V("name", at)        a capture from reference/captures/win_iso/name.mp4 from
                                   second `at` (other folders: V("ps1_usa/file", at))
              IMG("path")          a still picture (slow zoom), path from the project root
              CARD("big", "small") a title card: one big line, optional small lines
              SPLIT(a, b, "left label", "right label")  two shots side by side

Nothing here is game data: the shots name the user's own captures, which stay out of git.
"""

def V(name, at=0.0):
    return {"kind": "video", "name": name, "at": float(at)}

def IMG(path):
    return {"kind": "image", "path": path}

def CARD(big, *small):
    return {"kind": "card", "big": big, "small": list(small)}

def SPLIT(a, b, left="", right=""):
    return {"kind": "split", "a": a, "b": b, "left": left, "right": right}


DEVLOG = [
    {"id": "d00_cold", "shots": [V("win_iso_demos_01", 42), V("qs_c", 100), V("win_iso_demos_01", 112)],
     "say": "London, 1834. A secret brotherhood has filled the streets with monsters. "
            "And in 1997, a small French studio called Kalisto turned that into Nightmare Creatures, "
            "one of the first 3D survival-action games. "
            "Today, the PC version barely works. It wants a CD drive, it runs at the wrong speed, "
            "and half of what made the PlayStation version special never made it across."},
    {"id": "d01_promise", "shots": [CARD("Nightmare Creatures", "The Definitive PC Port", "a fan restoration, patched from the inside"), V("r11l", 90)],
     "say": "So I set out to fix it. Not with a remake. Not by moving it to a modern engine. "
            "The rule was simple: keep the original game running, and repair it from the inside. "
            "Every fix is a patch. Every change can be switched off. "
            "And nothing here works without your own copy of the game."},
    {"id": "d02_how", "shots": [CARD("Three weeks", "210 commits", "520 recorded test runs"), V("hud_d", 60)],
     "say": "This is the story of how that went: three weeks, two hundred commits, "
            "and more than five hundred recorded test runs. "
            "I did it together with an AI coding assistant, Claude, working in small steps, "
            "and every claim had to be proven by running the game."},

    {"id": "d10_open", "chapter": ("Phase 0 and 1", "Cracking it open"),
     "shots": [CARD("7 versions", "PC, PlayStation USA / Europe / Germany / Japan, Nintendo 64"), IMG("work/video/stills/textures.png"), IMG("work/video/stills/level3d.png")],
     "say": "Step one: get inside. Seven releases of the game, from four PlayStation regions to the "
            "Nintendo 64 cartridge. Every texture, model, animation, level, sound and film was decoded, "
            "and for each one we built a small viewer, so every discovery could be checked by eye."},
    {"id": "d11_symbols", "shots": [CARD("3,063", "routines named", "from debug symbols left in the 1997 executable"), IMG("work/video/stills/maps.png")],
     "say": "Then came the lucky break. The Windows program still carried the developers' own debug symbols. "
            "That meant three thousand routines with their real names. "
            "Instead of guessing what the code does, we could read what Kalisto called it."},

    {"id": "d20_base", "chapter": ("Phase 2", "Choosing a base"),
     "shots": [V("ps1_usa/ps1_usa_handsoff_01", 300), V("win_iso_timing_01", 20)],
     "say": "Next question: which version should the definitive one be built on? "
            "The answer surprised me. The PC game is the PlayStation game, "
            "running on Kalisto's own Windows copy of the PlayStation libraries. "
            "And the players' oldest complaint, that the PC version runs too fast, "
            "turned out to be a single missing frame cap."},
    {"id": "d21_compare", "shots": [CARD("48 bugs", "tracked across six versions"), V("win_iso_demos_01", 116)],
     "say": "We compared every version side by side. Japan has the fewest bugs. "
            "The Nintendo 64 has the most extras but the thinnest models. "
            "And the PC, built on the same code, could take the best of all of them."},

    {"id": "d30_runs", "chapter": ("Phase 3", "Making it run"),
     "shots": [V("win_iso_nocd_01", 125), V("win_iso_nocd_01", 161)],
     "say": "The trick that made everything possible is a fake system file. "
            "Windows loads our own WINMM dot DLL next to the game, and from there we patch the program in memory. "
            "The file on disk is never changed. "
            "No CD, no administrator rights, no installer, and the game finally runs at the PlayStation's speed."},
    {"id": "d31_linux", "shots": [V("linux_wine_01", 26), V("linux_wine_01", 36)],
     "say": "It even runs on Linux through Wine, with a one-click launcher."},

    {"id": "d40_best", "chapter": ("Phase 4", "The best of every version"),
     "shots": [V("port_menu_1", 30), SPLIT(V("blood_0", 46), V("blood_1", 46), "Red blood", "German black blood")],
     "say": "With the game running, the repairs began. Eighteen bugs fixed, console features brought over, "
            "and a Port Options screen inside the game's own menus, so nobody has to edit a file by hand. "
            "Regional quirks became switches. The German release had black blood: now that's a menu choice."},
    {"id": "d41_myth", "shots": [V("ws_game", 37), CARD("Myth busted", "the Japanese \"headless railings\" are in no version's data")],
     "say": "And some legends died. The famous Japanese railings without heads? "
            "We searched every file of every version. They simply don't exist."},

    {"id": "d50_lost", "chapter": ("Phase 5", "Lost and cut content"),
     "shots": [V("gat_1", 30), V("atr_17", 47), V("topdown_1", 30)],
     "say": "Then the fun part: digging up what Kalisto left behind. "
            "A machine gun that was in the code but never fired. An item cut from the levels. "
            "A top-down camera left over from development. All restored, all optional."},
    {"id": "d51_gallery", "shots": [V("map20_2", 30), V("scare_1", 48)],
     "say": "There's a hidden room with portraits of the developers, reachable only by cheat code. "
            "And the data held half-finished scare events, which we completed and wired back into the levels."},
    {"id": "d52_manche", "shots": [V("manche 1", 28), V("manche 1", 40), V("hero 1", 63)],
     "say": "We even rebuilt Manche Tube, a level that never shipped on PC, marked clearly as recreated, "
            "and made Crowley playable for the first time."},
    {"id": "d53_parry", "shots": [V("parry_1", 60), V("parry_1", 75)],
     "say": "Parry and dodge, and a light progression system, joined the fighting. Off by default, like everything new."},

    {"id": "d60_modern", "chapter": ("Phase 6", "Modern comforts"),
     "shots": [V("ws_game", 90), V("pad1", 45), V("restart1", 42)],
     "say": "Phase six was quality of life. Any resolution with proper widescreen. "
            "Xbox controllers with vibration. Subtitles for the films. "
            "Restart a level from its start. Achievements, statistics, and an extras menu with a film gallery."},

    {"id": "d70_coop", "chapter": ("Phase 7", "Never fight alone"),
     "shots": [CARD("1 hero", "one hero pointer, used in 97 places"), V("comp1", 70)],
     "say": "Then I wanted co-op, and the engine said no. "
            "The whole game is built around one hero: one camera, one health bar, one pointer used in ninety-seven places. "
            "Two human players would have meant rewriting the game. So we built the next best thing."},
    {"id": "d71_nadia", "shots": [V("nadia5", 43), V("nadia5", 56), V("nadia5", 68)],
     "say": "The box art shows Ignatius and Nadia hunting together. Now they do. "
            "Pick one hero and the other fights beside you, with their own moves, their own health bar, "
            "and even their own voice."},

    {"id": "d80_engine", "chapter": ("Phase 8", "A new heart, the same soul"),
     "shots": [V("crowd3", 63), V("crowd3", 78)],
     "say": "The last phase was the boldest: modernise the engine itself, without changing how the game looks. "
            "First, the limits. Tables were moved and memory grown, and a single street now holds sixty-nine creatures."},
    {"id": "d81_render", "shots": [V("r11l", 100), IMG("reference/captures/win_iso/hud_b/hud_sharp_compare.png")],
     "say": "Then a new renderer. Under the original draw calls sits our own Direct3D eleven drawer: "
            "up to eight times the resolution, sharp textures, the PlayStation's real shadows, "
            "and a crisp HUD that moves to the edges of a widescreen."},
    {"id": "d82_motion", "shots": [V("tw_h", 87), V("tw_h", 112)],
     "say": "The game thinks at thirty steps a second. We draw in-between pictures at your monitor's rate, "
            "moving every point by its own motion, so it glides instead of stutters."},
    {"id": "d83_sound", "shots": [V("snd_a", 86), V("snd_a", 110)],
     "say": "A new sound mixer gives every sound its own voice: no more cut-offs, "
            "the PlayStation's pitch restored, and monsters behind you now sound behind you."},
    {"id": "d84_save", "shots": [V("qs_c", 160), CARD("F5  /  F9", "quick save and load, anywhere")],
     "say": "And the feature players wanted for twenty-five years: quick save, anywhere in a level."},
    {"id": "d85_proof", "shots": [CARD("3,624 frames", "identical, run after run"), V("win_iso_demos_01", 50)],
     "say": "How do we know none of this broke the game? The attract demos replay recorded input on a fixed clock. "
            "Run them twice, and every one of three thousand six hundred frames must match. "
            "Every change to the game's behaviour was checked against that."},

    {"id": "d90_switch", "chapter": ("Today", "Your game, your way"),
     "shots": [IMG("reference/captures/win_iso/pages_8_pair.png"), V("hud_d", 87)],
     "say": "Everything new lives in the game's own menus, and one button sets it all back to the original 1997 experience. "
            "Purists get the game as it was. Everyone else gets the definitive version."},
    {"id": "d91_testers", "shots": [CARD("Testers wanted", "bugs, glitches, crashes, odd sounds", "you need your own copy of the game"), V("parry_1", 91)],
     "say": "Now I need your help. Scripts can prove a lot, but they can't play the game like a person. "
            "If you own Nightmare Creatures, try the port, break it, and tell me what you find. "
            "The link is in the description."},
    {"id": "d92_inspire", "shots": [CARD("Your turn", "pick a game you love", "open it up, one small verified step at a time"), V("win_iso_demos_01", 182)],
     "say": "And if there's an old game you love that time has broken, you can save it too. "
            "Get the files, build little tools to look inside, and take small, proven steps. "
            "These games deserve to be played. Thanks for watching."},
]


TRAILER = [
    {"id": "t0", "hold": 6, "shots": [V("qs_c", 100), V("win_iso_nocd_01", 125), V("win_iso_demos_01", 42)],
     "say": "Nineteen ninety-seven. Nightmare Creatures. A classic that modern PCs left behind."},
    {"id": "t1", "hold": 4, "shots": [CARD("Patched from the inside", "the original engine, repaired"), V("port_menu_1", 30)],
     "say": "So we repaired it from the inside: the original engine, patched in memory, every change a switch."},
    {"id": "t2", "hold": 14, "shots": [V("ws_game", 90), V("r11l", 100), V("tw_h", 112), V("hud_d", 87), V("r11l", 137)],
     "say": "Widescreen. Eight times the resolution. Smooth motion. The PlayStation's shadows, back on PC."},
    {"id": "t3", "hold": 14, "shots": [V("gat_1", 52), V("atr_17", 47), V("manche 1", 28), V("map20_2", 30), V("topdown_1", 30), V("hero 1", 63)],
     "say": "Cut content restored. A lost level rebuilt. Secrets hidden for decades, brought back."},
    {"id": "t4", "hold": 12, "shots": [V("nadia5", 43), V("nadia5", 56), V("crowd3", 63), V("nadia5", 68), V("crowd3", 78)],
     "say": "Ignatius and Nadia, fighting side by side. Sixty-nine creatures in a single street."},
    {"id": "t5", "hold": 10, "shots": [V("snd_a", 110), V("parry_1", 75), V("qs_c", 160), CARD("Quick save anywhere")],
     "say": "Surround sound. Quick save, anywhere."},
    {"id": "t6", "hold": 9, "shots": [V("scare_1", 48), CARD("Testers wanted", "you need your own copy of the game", "link in the description")],
     "say": "The definitive Nightmare Creatures. Testers wanted. Bring your own copy, and bring your courage."},
]
