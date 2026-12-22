# Player guide: installing and testing the port

This page is for players, not developers. You need no programming tools.

## What you need

* **Your own copy of Nightmare Creatures for Windows**: the CD, version 1.0 (English, 1997).
  The installer accepts the CD in a drive, a disc image of it (a `.cue` file with its `.bin`, or
  an `.iso`), or a folder with the CD's files copied into it.
  Other releases (a different language, or a copy someone has already patched) are refused,
  because the port only patches the original program.
* **Windows 10 (version 1803 or later) or Windows 11.** For Linux, see [LINUX.md](LINUX.md);
  the installer is Windows-only.
* About **700 MB** of free space (about 200 MB without the music).
* An internet connection during the install, to download **dgVoodoo2**, a free graphics
  wrapper that old DirectX games need on modern Windows. The installer gets version 2.87.6 from
  its official GitHub page and checks it before using it. With no internet, download
  `dgVoodoo2_87_6.zip` yourself from
  <https://github.com/dege-diosg/dgVoodoo2/releases/tag/2.87.6> and put it next to the installer.

## Installing

1. Download `NightmareCreaturesPort-Setup.exe` from the project's **Releases** page on GitHub.
2. Run it. Windows may say *"Windows protected your PC"*. That happens because the file isn't
   signed with a paid certificate. Click **More info**, then **Run anyway**. The installer needs
   no administrator rights.
3. **Your game:** if the CD is in a drive, it's filled in for you. Otherwise click
   **CD drive or folder...** or **Image file...** and choose your copy.
4. **Install into:** the default is `C:\Games\Nightmare Creatures`. Avoid `Program Files`:
   Windows doesn't let old games write there.
5. **Optional:** if you also own the PlayStation version from Europe, choose its disc image
   (`.cue`) in the second field. That adds its **attract demos**: the title screen then shows the
   game playing itself, as on the PS1. Everyone else leaves this field empty.
6. Leave **Copy the music** ticked, unless you'd rather save space.
7. Click **Install**. From a disc image this takes under a minute. From a real CD it takes a
   few minutes, because the music has to be read off the disc.
8. Start the game with the **Nightmare Creatures (port)** shortcut.

The installer also builds the port's **extras** from your own game files, the same ones the
developers play with:

* the **partner hero**: Nadia beside Ignatius, or Ignatius beside Nadia, as an AI companion in
  every level (Port Options page 6, off until you turn the companion on);
* **Manche Tube**, a recreated level: the game's designers cut it, and it's rebuilt here as new
  content, clearly marked as such (Port Options page 4);
* a **Crowley prototype**: Manche Tube played as Crowley (an experiment, `[game] manche_hero=1`
  in `ncport.ini`).

Your files are rebuilt by recipe: the installer copies parts of your own game files and adds our
changes, then checks each result against the files we tested. If something in your copy differs,
that extra is skipped and the log says so; the rest of the game is unaffected.

Where the music comes from:

| Your copy | Music |
|---|---|
| CD in a drive | read from the CD (**not yet tested on a real drive**: please report how it goes) |
| `.cue` + `.bin` image | read from the image. A well-known image of this CD starts every song from track 3 on about 1.8 s late; the installer finds that and corrects it |
| `.iso` image, or a folder | none: these hold no CD audio |

## Playing

* The game starts **exactly as it was released**, with the bugs that made it unplayable on
  modern PCs fixed: it runs at the right speed, needs no CD, and saves to your user folder.
* **Options > Port Options** (also in the pause menu) holds the port's switches: the best of
  the PlayStation and N64 versions, restored cut content, widescreen, the new renderer, quick
  save (F5 / F9) and more. Everything new is **off** until you turn it on. On the Modern Engine
  page, *Set All To Original* turns everything off again.
* Settings stay in `ncport.ini` in the game folder; every switch is explained there.
* Saves go to `Saved Games\Nightmare Creatures` in your user folder.
* The picture is full screen through dgVoodoo2, with the game's shape kept (black bars on a
  wide screen unless you turn on widescreen). Its settings are in `dgVoodoo.conf`, in the game
  folder.

### Known limits of this first installer

* With the PS1 Europe demos installed, the title screen plays them in turn before the intro, as
  on PS1 Europe. To get the PC's intro every time instead, set `attract_demos=0` in `ncport.ini`.
* Music from a physical CD drive hasn't been tested yet (see the table above).
* Only the English Windows CD 1.0 is accepted.

## Reporting a bug

This is the most useful thing you can do. On the project's GitHub page, open **Issues >
New issue > Bug report** and fill in the form. Please attach these two files from the game folder:

* `ncport.log`: what the port did during your last session. **Each start replaces it**, so
  copy it right after the bug, before you start the game again.
* `install.log`: what the installer did.

Both are plain text. They contain the folder paths on your PC, which may include your Windows
user name. Open them in Notepad and replace it with something else first if you like.

Also useful: what you did just before the bug, whether it happens again, your Windows version,
your graphics card, and which Port Options you had turned on. A screenshot (Alt + S in the game
saves one as `SHOT000.TGA` in the game folder) or a short video helps a lot.

Things that count as bugs here: crashes, freezes, wrong pictures or sound, anything that behaves
differently from the original game when the switches are off, and switches that don't do what
they say.

## Uninstalling

Run the installer again, put your game folder in **Install into** and click **Uninstall from
that folder**. It removes only the files it installed, plus the shortcuts. Your saves and
settings stay. To remove them too, delete `Saved Games\Nightmare Creatures` and the registry key
`HKEY_CURRENT_USER\Software\Activision\Nightmare Creatures`.
