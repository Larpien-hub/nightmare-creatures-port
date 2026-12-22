# CD images (BIN/CUE): what they contain and how our tool reads them

Tool: `tools/disc/cdimage.py` (commands `info` and `extract`). Companion tool:
`tools/disc/audiomatch.py` (compare the CD-audio of two discs).

## Sectors

A CD is one long spiral of **2352-byte sectors**; 75 sectors = 1 second. A BIN file is
those sectors back to back. A CUE file says where each track starts (`INDEX 01 mm:ss:ff`,
ff = 1/75 s); `INDEX 00` marks the start of the silent gap ("pregap") before a track.

| Sector kind | Layout | Used by |
|---|---|---|
| Audio | 588 stereo frames, 16-bit little-endian, 44.1 kHz | music tracks on both discs |
| Mode 1 | 12 B sync, 4 B header, **2048 B data**, 4 B EDC, 8 B zero, 276 B ECC | PC data track |
| Mode 2 XA Form 1 | sync, header, 8 B subheader, **2048 B data**, EDC, ECC | PS1 normal files |
| Mode 2 XA Form 2 | sync, header, 8 B subheader, **2324 B data**, optional EDC | PS1 video (STR) and streamed audio |

The 4-byte header holds the sector address as BCD minutes:seconds:frames (+150 sector
offset). Byte 2 of the XA subheader is the *submode*, and its bit `0x20` means Form 2.

**EDC** is a CRC-32 variant (polynomial `0xD8018001` reflected, start 0). It covers bytes
0–2063 for Mode 1, 16–2071 for Form 1, and 16–2347 for Form 2 (stored 0 = not used). A
clean, unmodified dump has zero EDC errors. `cdimage.py` checks every sector with a
vectorised (numpy) implementation.

## Why ordinary ISO tools break PS1 discs

They copy only 2048 bytes per sector. A Form 2 file (STR video, XA audio) then loses 276
bytes of every sector. `cdimage.py` therefore writes **any file containing Form 2 sectors as
complete raw 2352-byte sectors**, marked `RAW2352` in `listing.tsv`. On `ps1_usa` that applies
to the 4 files in `MOVY/`, which mix Form 1 (video) and Form 2 (audio) sectors. Their XA
attribute is `0x2555` (bit `0x2000` = interleaved).

## ISO 9660 + CD-XA directory records

* Volume descriptors start at sector 16 (`CD001`). Type 1 = primary, 2 = supplementary (Joliet), 255 = end.
* Each directory record holds: extent LBA, size, date, flags (bit 1 = directory), name, and on
  XA discs a 14-byte "system use" block with a big-endian **attribute word**:
  `0x0800` Form 1 data, `0x1000` Form 2, `0x2000` interleaved, **`0x4000` CDDA** (an entry
  that points at an audio track), `0x8000` directory.
* `ps1_usa` uses `0x0D55` for normal files, `0x2555` for STR, and `0x4555` for the 25 `PCMS/*`
  CDDA entries. Those entries give the audio tracks their names (`GOTHIK1.PCM` …, `3MIN.DMY`).

## Orphan sectors

`cdimage.py extract` marks every sector used by the system area (0–15), volume descriptors,
path tables, directories and files. Every unmarked run inside the data track is reported in
`disc_info.json → orphan_runs`. Non-empty runs are saved to `orphans/`.

* `ps1_usa`: one run, LBA 90344–90493 (150 sectors), all zero: the normal end-of-track gap.
* `win_iso`: one run, LBA 82771–82920 (150 sectors), no sync, all zero: the gap before track 2.

## Output of `cdimage.py extract`

```
OUTDIR/
  disc_info.json   tracks, volume descriptor, integrity results, audio statistics, orphans
  listing.tsv      lba, sectors, size, date, XA attribute, how stored, path
  system_area.bin  sectors 0-15 (PS1: license text + logo data)
  fs/...           files (DATA = logical bytes, RAW2352 = raw sectors)
  audio/trackNN.wav  audio from INDEX 01 to the end of the track
  orphans/         non-empty unreferenced sectors (none on our discs)
```

## Single-BIN images and `PREGAP`

The Europe, Germany and Japan images are one BIN for the whole disc. Their CUE gives track 2
a `PREGAP 00:02:00` line: those 150 silent sectors exist on the real disc but are **not stored**
in the BIN. Later tracks use `INDEX 00` (pregap stored in the BIN). `cdimage.py` adds the missing
sectors to every later disc address, and `info --hash-tracks` adds them back as silence when it
hashes tracks, so the result equals Redump's split-track hashes. (Track 1, the data track, was
verified this way for all three discs.)

## Comparing discs

* A file stored as RAW2352 includes each sector's address header, so the *same* video at a
  different position on another disc never matches byte for byte. `tools/inventory/bytediff.py
  --listing listing.tsv` compares such files by payload (bytes 16–2347 of each sector) only.
* Audio tracks of two pressings of the same master can be shifted by a few samples (Europe vs
  Germany: ~12 samples). `tools/disc/audiomatch.py` measures that instead of reporting "different".

## Disc-specific notes

* `ps1_usa` uses one BIN per track (Redump layout). Audio tracks carry a 150-sector pregap
  *inside* their BIN (`INDEX 00` → `INDEX 01`); all of them are silent.
* `win_iso` uses one BIN for the whole disc, with no `INDEX 00`. Its CUE positions are about 1.84 s
  late from track 3 on, and its audio has rip jitter. See INVENTORY §4.3 and run
  `audiomatch.py work/ps1_usa/disc/disc_info.json work/win_iso/disc/disc_info.json`.
