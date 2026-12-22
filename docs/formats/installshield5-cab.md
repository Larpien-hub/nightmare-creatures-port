# InstallShield 5.1 cabinets (`INSTALL/*.CAB` on the PC CD)

Tool: `tools/inventory/iscab.py CAB [OUTDIR]`. 7-Zip cannot read this format.

Status: **CONFIRMED** for the three cabinets on `win_iso`. Every file extracted with the
exact stored size, and every compressed chunk decoded completely.

## Layout (all values little-endian)

| Offset | Field |
|---|---|
| 0x00 | signature `ISc(` |
| 0x04 | version `0x01005100` (top byte 1 → major version = bits 12–15 = 5) |
| 0x08 | volume info |
| 0x0C | cab descriptor offset `D` (0x200 here) |
| 0x10 | cab descriptor size |
| 0x14 | volume header: data offset, …, first/last file index … |
| D+0x0C | file-table offset (relative to D); table start `T = D + this` |
| D+0x14 | file-table size |
| D+0x1C | directory count |
| D+0x28 | file count |
| T | `u32[dirs + files]` offsets (relative to T): directory-name strings, then file records |

## File record (0x2A bytes in this build)

| +0x00 | u32 | name offset (relative to T) |
|---|---|---|
| +0x04 | u32 | directory index |
| +0x08 | u16 | flags: 1 split, 2 obfuscated, 4 compressed, **8 = placeholder (not in this cabinet)** |
| +0x0A | u32 | expanded size |
| +0x0E | u32 | compressed size |
| +0x12 | 20 B | unknown (attributes / dates) |
| +0x26 | u32 | data offset (absolute in the .CAB) |

Later InstallShield 5 builds add a 16-byte MD5 (record = 0x3A bytes). **This 1997 build has
no MD5.** `iscab.py` detects the record size from the spacing of the records. In placeholder
records the upper 16 bits of the name offset are junk, so only the low 16 bits are used.

## Compressed data

A sequence of chunks `[u16 length][raw deflate data]`. Each chunk is an independent deflate
stream (zlib with `wbits = -15`) that ends with a sync flush.

## What the three cabinets contain

| Cabinet | Content |
|---|---|
| `DATA1.CAB` | nothing: one placeholder record. The game files are copied straight from `DATA/` |
| `_SYS1.CAB` | InstallShield runtime: `Corecomp.ini`, `Ctl3d32.dll`, `_IsRes.Dll`, `IsUninst.Exe` |
| `_USER1.CAB` | `value.shl` (Language=0009 English, Version=1.00.000) plus 4 placeholders; most of its 50 KB is setup tables |
