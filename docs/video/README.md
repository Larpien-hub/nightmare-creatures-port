# The project videos (2026-12-19)

Two videos tell the story of the port: a **devlog** (the whole project, phase by phase) and a
**trailer** (a short cut to share). They are for the user to upload: a reminder of the work, an
invitation to others to repair old games, and a call for testers.

## How they are made

* `tools/video/story.py`: the script as data: each passage's narration, the shots under it
  (captures by run name and second, stills, title cards, side-by-side comparisons) and optional
  chapter cards and montage holds.
* `tools/video/make_video.py devlog|trailer [--draft] [--music FILE]`: builds the video with
  ffmpeg and Pillow (no other software): 4:3 captures centred in 16:9 over a blurred copy, the
  bottom 5 % cropped (dgVoodoo2's watermark), stills and cards with a slow zoom, the game's sound
  at a quarter volume under the narration, the music ducked under the voice, loudness -14 LUFS
  (YouTube's level), and an `.srt` subtitle file.
* Voices: a passage uses `work/video/voice/<video>/<id>.mp3` (or `.wav`) when present, otherwise
  Windows' own voice (Microsoft David, robotic: a stand-in for drafts).
* Output and all inputs stay in `work/video/` and `reference/` (not in git): they hold the
  game's pictures and sounds.

## Animated shorts (free; 2026-12-19)

`tools/video/anim.py <name>` builds vertical shorts from the game's own art and sound, taken
from the user's copy already unpacked in `work/` (nothing redrawn, nothing in git):
the loading-screen paintings (`DATA/PIC/IMAGE*.JPG`, cropped above and below their baked-in
story text and place names), the title art and Crowley's eyes from the setup screens
(`SPLASH/*.BMP`), the logo cut out of the title art by colour, and the game's WAV effects
(Crowley's laugh, the werewolf, thunder, rain, footsteps, flasks, hits). On top: slow camera
moves, eye glow, rain, lightning, embers, fog, framed pictures, a CRT, a speed gauge, a
calendar, typed code, a FIXED stamp, captions, vignette and grain.

Music: the first version used the ElevenLabs theme; the user found it too loud and
distracting. Now the default bed is a quiet dark drone generated in the tool (original, so
copyright-free), 6 dB under the effects. `--music FILE` takes a track you supply (credit it
as its licence asks); `--no-music` writes `<name>_nomusic.mp4` for adding a sound from
TikTok's or YouTube's own licensed library when posting.

Music used for `too_fast` (2026-12-19, downloaded with the user's go-ahead to
`work/video/music/cc_darkest_child/`): "Darkest Child" by Kevin MacLeod, from 0:55, at -24 LUFS:

    .venv\Scripts\python.exe -I tools\video\anim.py too_fast --music "work\video\music\cc_darkest_child\Darkest Child.mp3" --music-at 55 --music-db -24

Its licence (CC BY 4.0) requires this credit in the video description:

    "Darkest Child" Kevin MacLeod (incompetech.com)
    Licensed under Creative Commons: By Attribution 4.0 License
    http://creativecommons.org/licenses/by/4.0/

| Short | Length | Story |
|---|---|---|
| `too_fast` | 28 s | Crowley's eyes + logo, "had one job" → a CRT in fast-forward, footsteps speeding up, gauge at 300% → storm over Highgate, calendar 1997 to 2026 → Crowley's burning lab, the code, FIXED → widescreen / 8x / gamepad / cut content on four paintings → the monster cast, "follow for part 2" (werewolf howl) |

New shorts: a draw function (scenes by time), an entry in `SHORTS` and its sounds in `SFX`.

## Footage shorts (first try, superseded)


`tools/video/shorts.py [name]`: vertical 1080 x 1920 clips of about 20 s, no narration (nothing
to pay for): fast beats, big Impact captions, the game's sound and the theme music. Each short
is a list of beats in the file (shot, seconds, caption, optional speed-up and zoom punch).
Made 2026-12-19, in `work/video/shorts/`:

| Short | Hook | Ends with |
|---|---|---|
| `too_fast` | "This 1997 horror game had one job": the PC ran too fast (shown sped up, labelled), no frame cap, fixed, then widescreen and 8x | "I'm fixing the whole game", follow |
| `dev_room` | "The developers hid a room in this game": the portrait gallery (MAP20), the GAT gun that never fired, the cut ATR item | "There is more in here", follow for part 2 |
| `two_heroes` | "The box art showed two heroes": Ignatius and Nadia together | "Together, 27 years late", follow |

They don't ask for testers; the channel can do that later. New shorts: copy a block in `SHORTS`
and change the beats.

## What was made (2026-12-19)

| Piece | Source | Note |
|---|---|---|
| Trailer narration | ElevenLabs (the user's account, free tier), voice "Theo - British Documentary Narrator", model eleven_v4, one take per line | 573 credits |
| Music, "theme.mp3" (2:00) | ElevenLabs music v2.5, a dark gothic orchestral prompt | 900 credits. The "instrumental" setting showed Off: listen for any singing before upload |
| Devlog narration | Windows' own voice for now | the free tier's ~900 credits left cannot cover ~6,000 characters; with more credits each passage can be generated and saved as `work/video/voice/devlog/<id>.mp3`, then the video rebuilt |
| Viewer stills | our viewers (`tools/viewers/`), textures, 3D level, map | `work/video/stills/` |

Before uploading: the footage shows the game's art and sound, and the game's music plays where
the captures had it. Short mod showcases are widely tolerated, but it is the user's choice; a
claim on YouTube would mute or monetise, not delete, as a rule (HYPOTHESIS: platform rules change).

## YouTube description (draft)

> **Nightmare Creatures (1997): the definitive PC port, a fan restoration**
>
> The original game, repaired from the inside: no remake, no new engine. Every fix is a patch
> in memory, every change can be switched off, and one menu button brings back the 1997 game.
>
> What's in it: runs on Windows 10/11 and Linux (Wine) without the CD, at the PlayStation's
> speed · 18 bugs fixed · console features and regional variants as switches · restored cut
> content (GAT gun, ATR item, top-down camera, the developers' gallery) · a recreated Manche
> Tube and a playable Crowley · widescreen, controllers, subtitles, restart level, achievements
> · Ignatius and Nadia fighting together · a new Direct3D 11 renderer (up to 8x resolution,
> smooth motion), a new sound mixer with surround, quick save anywhere.
>
> **Testers wanted.** You need your own copy of the PC game (and the console discs for the
> donor content). Report bugs, glitches and crashes at: [link]
>
> Made with the help of an AI coding assistant (Claude). Not affiliated with Kalisto, Activision
> or the rights holders. No game files are distributed.
>
> Chapters: (fill in from the devlog's chapter cards)
