#!/usr/bin/env python3
"""
lev_effects.py - the texture animations of a level: which texture rectangles the game shows at
run time besides the ones stored in the meshes.

How the game animates textures (CONFIRMED from the machine code of NC.EXE, PC):
Effects (explosion, splashes, flames, smoke ...) and a few interface items are ordinary level
objects (OBJ records) kept in fixed slots of the .003 object table (byte 0x814 + 4 x slot).
Every tick the game rewrites the texture coordinates of the object's mesh so that it shows the
next frame of a strip of pictures on the same texture page (the page and palette fields of the
face are left alone):
  * set_offset_polyTL4(mesh, U, V, W, H, mirror) sets the mesh's FIRST textured quad to the
    rectangle U..U+W x V..V+H (mirror swaps left and right). Called by play_efx_explos,
    play_efx_splash, play_efx_flam_chc, play_efx_burned, play_efx_flammeche, play_efx_fume_fire,
    play_efx_flam_demonboss_cur, play_efx_flam_demon and item_tex_fiole_nap.
  * play_efx_flam_hound_cur and play_efx_flam_boss1_cur write the same kind of rectangle
    themselves (no helper): flame particles that age from 0 to 1023, one frame per 32 of age.
  * anm_text_chd_rep(mesh, U, V, W, H) sets ALL textured quads of the mesh to U..U+W-1 x
    V..V+H-1; called by item_tex_fiole_chc and anm_board_live_tex.
  The effect functions reach the mesh as object -> its MY_TREE (OBJ word 1) -> mesh (MY_TREE
  word 14); the item functions go one node deeper (the tree's first child, MY_TREE word 1).
  The frame counts come from where each function stops its counter (e.g. the explosion ends
  at frame 7, so its 8th grid cell is never shown).
Not painted here (documented in docs/formats/effects.md): set_anm_obj_tex, the dropped item's
8-frame flip-book (object 348 on INGAME00; lev_color.py paints it), palette-only animations
(set_clut_from_id), and effects that only move or scale a mesh.

Usage:
  python -I tools/formats/lev_effects.py VERSION LEVEL SET    e.g. win_iso MAP12 1
  python -I tools/formats/lev_effects.py VERSION --all         one line per level set
"""
import argparse
import glob
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_data  # noqa: E402
import lev_tex  # noqa: E402

EXT = {1: ("001", "003", "004"), 2: ("005", "007", "008"), 3: ("009", "011", "012")}
OBJ_TABLE = 0x814          # .003 offset of the object table (one link per slot)


def _fume_fire():          # play_efx_fume_fire: frame counter +0x34 runs 0..9
    return [((f & 3) * 32, (f & 12) * 8 + 32, 31, 31) for f in range(10)]


def _flam_chc():           # play_efx_flam_chc (effect types 7 and 9): frames 0..7
    return [((f & 3) * 32, (f & 12) * 8 + 64, 31, 31) for f in range(8)]


def _burned():             # play_efx_burned / play_efx_flammeche / play_efx_flam_demonboss_cur: 0..7
    return [(((f & 3) + 4) * 16, (f & 4) * 8 + 192, 15, 31) for f in range(8)]


def _splash():             # play_efx_splash: frames 0..3
    return [(((f & 1) + 4) * 32, ((f & 2) + 4) * 16, 31, 31) for f in range(4)]


def _explos():             # play_efx_explos: frames 0..6 (the effect ends at 7)
    return [(((f & 1) + 2) * 64, (f & 6) * 32, 63, 63) for f in range(7)]


def _flame_particle():     # play_efx_flam_hound_cur / play_efx_flam_boss1_cur: age 0..1023, k = age / 32
    return [(((-1 - k) * 32) & 255, 128 + (((31 - k) * 4) & 0xE0), 31, 31) for k in range(32)]


def _flam_demon():         # play_efx_flam_demon: a frame every 3 ticks, frames 0..27 (ends at 28)
    out = []
    for f in range(28):
        if f < 12:
            out.append(((f % 6 + 2) * 32, (f // 6 + 4) * 32, 31, 31))
        else:
            g = f - 12
            out.append(((g & 7) * 32, (g & 8) * 4 + 192, 31, 31))
    return out


def _fiole_nap():          # item_tex_fiole_nap: counter 0..7, set_offset_polyTL4(W 15, H 31)
    return [((c & 3) * 16 + 64, ((c >> 2) & 1) * 32 + 192, 15, 31) for c in range(8)]


def _fiole_chc():          # item_tex_fiole_chc: counter 0..11, anm_text_chd_rep(W 16, H 16)
    return sorted(set(((c & 3) * 16 + 96, ((c >> 2) & 1) * 16 + 16, 15, 15) for c in range(12)))


def _board():              # anm_board_live_tex, object at game_data +0xD8C: counter 0..23, h = counter / 2
    return sorted(set((((h & 3) + 12) * 16, (((h >> 2) & 1) + 4) * 16, 15, 15) for h in range(12)))


# (object slots, effect name, game functions, mesh: "root" / "child", faces: "first" / "all", frames)
# frames: (U, V, W, H) -> the rectangle U..U+W x V..V+H in texels (inclusive)
EFFECTS = [
    ((320, 321, 322), "smoke from fire", "efx_add_fume_fire, play_efx_fume_fire", "root", "first", _fume_fire()),
    ((326,), "flame (chc / napalm)", "efx_add_flam_chc, efx_add_flam_nap, play_efx_flam_chc", "root", "first", _flam_chc()),
    ((335,), "burning / sparks / demon-boss flame", "play_efx_burned, play_efx_flammeche, play_efx_flam_demonboss_cur",
     "root", "first", _burned()),
    ((337,), "splash", "efx_add_splash, play_efx_splash", "root", "first", _splash()),
    ((341,), "explosion", "efx_add_explos, play_efx_explos", "root", "first", _explos()),
    ((346,), "hound / boss1 flame", "efx_add_flam_hound(_cur), efx_add_flam_boss1(_cur), play_efx_flam_hound_cur, "
     "play_efx_flam_boss1_cur", "root", "first", _flame_particle()),
    ((347,), "demon flame", "efx_add_flam_demon, play_efx_flam_demon", "root", "first", _flam_demon()),
    ((354,), "napalm flask picture", "item_tex_fiole_nap", "child", "first", _fiole_nap()),
    ((352,), "flask picture (chc)", "item_tex_fiole_chc", "child", "all", _fiole_chc()),
    ((350,), "board item picture", "anm_board_live_tex", "child", "all", _board()),
]


def animations(lv):
    """Resolve every animated effect of a level. Yields dicts with: effect, object (slot),
    functions, record (face record offset), page_slot (TPAGE & 31), clut, stored (the face's
    stored texture rectangle u0, v0, u1, v1) and frames [(u0, v0, u1, v1) ...]."""
    d, gd = lv.d, lv.gd

    def u32(off):
        return struct.unpack_from("<I", d, off)[0]

    for slots, name, funcs, which, faces, frames in EFFECTS:
        for slot in slots:
            obj = lv.link(struct.unpack_from("<I", gd, OBJ_TABLE + 4 * slot)[0])
            if obj is None:
                continue
            node = lv.link(u32(obj + 4))                       # OBJ word 1 -> MY_TREE
            if node is not None and which == "child":
                node = lv.link(u32(node + 4))                  # MY_TREE word 1 -> first child
            mesh = lv.link(u32(node + 0x38)) if node is not None else None
            quads = lv.link(u32(mesh + 0x20)) if mesh is not None else None
            if quads is None or d[mesh + 3] == 0:
                continue
            for k in range(1 if faces == "first" else d[mesh + 3]):
                r = quads + lv.record_sizes(mesh)[3] * k        # 28 bytes (24 in the Japanese build)
                clut, tpage = struct.unpack_from("<H", d, r + 6)[0], struct.unpack_from("<H", d, r + 10)[0]
                us, vs = (d[r + 4], d[r + 8], d[r + 12], d[r + 16]), (d[r + 5], d[r + 9], d[r + 13], d[r + 17])
                yield {"effect": name, "object": slot, "functions": funcs, "record": r,
                       "page_slot": tpage & 31, "clut": clut, "stored": (min(us), min(vs), max(us), max(vs)),
                       "frames": [(u, v, u + w, v + h) for u, v, w, h in frames]}


def stored_in_a_frame(e, tol=1):
    """Check: the face's stored rectangle (what the artists saved) lies inside one of the decoded
    frames, allowing `tol` texels (the stored rectangles are often one texel off or a tighter crop)."""
    u0, v0, u1, v1 = e["stored"]
    return any(f[0] - tol <= u0 and f[1] - tol <= v0 and u1 <= f[2] + tol and v1 <= f[3] + tol for f in e["frames"])


def load(version, level, set_no):
    src = lev_tex.SOURCES[version]
    files = [glob.glob(f"{src}/MAP*/{level}.{e}") for e in EXT[set_no]]
    if not all(files):
        return None, None
    info = lev_tex.parse(open(files[0][0], "rb").read())
    lv = lev_data.load_set(version, level, set_no)
    return lv, info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", choices=sorted(lev_tex.SOURCES))
    ap.add_argument("level", nargs="?")
    ap.add_argument("set", nargs="?", type=int, default=1)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    jobs = [(f"MAP{i}", s) for i in range(22) for s in (1, 2, 3)] if a.all else [(a.level, a.set)]
    for level, s in jobs:
        lv, info = load(a.version, level, s)
        if lv is None:
            continue
        name_of = {(n["b"] & 0xFF) - 1: n["name"] for n in info["names"]}
        found = list(animations(lv))
        if a.all:
            print(f"{level} set {s}: " + ", ".join(sorted(set(
                f"{e['effect']} -> {name_of.get(e['page_slot'], 'slot %d' % e['page_slot'])}" for e in found))))
            continue
        seen = set()
        for e in found:
            fr, st = e["frames"], e["stored"]
            key = (e["object"], e["page_slot"], st)
            if key in seen:                       # several quads of one item show the same picture
                continue
            seen.add(key)
            print(f"object {e['object']:3d} {e['effect']:38s} page {name_of.get(e['page_slot'], e['page_slot'])}: "
                  f"{len(fr)} frames; stored rectangle {st} lies in one of them: {stored_in_a_frame(e)}")


if __name__ == "__main__":
    main()
