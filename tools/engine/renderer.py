#!/usr/bin/env python3
"""
renderer.py - how the PC and N64 programs set up their 3D drawing, read straight from the code
and data: texture filtering, perspective-correct texturing, the depth buffer (Z-buffer), blending
and fog. It backs up docs/engine/renderer.md, so every claim there can be checked by eye.
Nothing is run; the programs are only read.

pc [--all]
----------
Lists the Direct3D settings the PC program (NC.EXE) makes. Direct3D 5 keeps its drawing settings
as numbered "render states"; a program changes one with a method of the 3D device,
SetRenderState (slot 0x5C of the IDirect3DDevice2 method table). Each call pushes three values:
the new value, the setting's number and the device. The tool walks a routine instruction by
instruction and keeps the pushed values. Where the code branches and two branches share one call
(the texture filter does this), both possible values are shown. Settings and values are named
from the DirectX 5 header.
A value read from the card record is shown as "card: ...". The game fills that record from what
the graphics card reported when the game listed the cards; its copy sits at 0x5B2EA8. A branch
on such a value is shown as "branch on ...". Without --all: the start-up routine D3_InitDirect3D
(0x463FA0), which sets everything once. With --all: also the routines that draw the face lists
and switch blending and textures per batch.

n64 [START [END]]
-----------------
Decodes N64 display lists. A display list is a list of commands for the graphics co-processor
(the RSP, running Nintendo's F3DEX2 microcode) and the drawing chip (the RDP).
Without addresses: the lists the game sets the drawing up with, each with the code that uses it:
  * the frame-start list (viewport, geometry mode, fog distance);
  * the RDP start-up list (texture filter, perspective, dithering, fog colour);
  * the eight 3D mode lists the drawing code switches between;
  * the 2D picture list.
START alone decodes up to the end-of-list command (ENDDL); START END decodes a whole range.
The commands that matter here:
  GEOMETRYMODE  Z-buffer, fog, culling and smooth shading, switched on (set) or off (clear)
  OTHERMODE_H   texture filter (POINT, or BILERP = bilinear), perspective correction (PERSP),
                cycle type, palette (TLUT) textures
  OTHERMODE_L   render mode: depth compare and update (Z_CMP, Z_UPD) and the blender formula
                per cycle. IN = the colour being drawn, MEM = the picture already in memory,
                FOG = the fog colour, SHADE_A = the vertex alpha the fog step writes, 1-A = one
                minus the alpha in the formula.
  FOGCOLOR, MOVEWORD FOG   the fog colour and the fog's depth scale (multiplier, offset)
  COMBINE       the colour combiner, (A - B) * C + D for colour and for alpha, per cycle

Run from the project root:
  .venv\\Scripts\\python.exe -I tools\\engine\\renderer.py pc
  .venv\\Scripts\\python.exe -I tools\\engine\\renderer.py pc --all
  .venv\\Scripts\\python.exe -I tools\\engine\\renderer.py n64
  .venv\\Scripts\\python.exe -I tools\\engine\\renderer.py n64 0x8009FFD0
"""
import argparse
import os
import sys

from capstone import x86

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps1_compare as pc                                   # noqa: E402 (after the path line)

# ---------------------------------------------------------------- PC: Direct3D 5

D3D_ROUTINES = (           # the renderer routines that call SetRenderState: (address, size, name)
    (0x463FA0, 878, "D3_InitDirect3D"),
    (0x465050, 411, "D3_CreateTextureAlias"),
    (0x465970, 173, "D3_GetReservedTexture"),
    (0x46D7F0, 851, "D3D_DrawFaceListTriangle"),
    (0x46DB50, 418, "D3D_DrawFaceListPolygone"),
    (0x46DD00, 418, "D3D_DrawFaceListTransp"),
    (0x46DEB0, 205, "D3D_DrawLineList"),
    (0x46DF80, 483, "D3D_DrawTPage"),
)
CARD_RECORD = 0x5B2EA8     # the game's copy of the chosen card's record (0x6E8 bytes)
CARD = {                   # fields of the card record (filled by Direct3DEnumDevice, 0x463590)
    0x678: "Z-buffer bit depth",
    0x69C: "can draw ready-made screen vertices",
    0x6A0: "can dither",
    0x6A4: "can filter linearly",
    0x6A8: "texture blend it has (MODULATEALPHA, else MODULATE)",
    0x6B0: "+0x6B0",
    0x6C0: "texture memory kind",
    0x6C4: "has only stippled alpha",
    0x6C8: "fog abilities",
    0x6D0: "shading abilities (2 = Gouraud colour)",
    0x6D8: "source blend it has (SRCALPHA, BOTHSRCALPHA or ONE)",
    0x6DC: "destination blend it has (INVSRCALPHA, BOTHINVSRCALPHA or ZERO)",
    0x6E0: "can add (destination blend ONE)",
    0x6E4: "Z-buffer surface (0 = none)",
}
LABELS = {                 # stack values worth a name, per routine
    0x463FA0: {"[esp+0x84]": "Z-buffer wanted and made (argument; cleared if making it failed)"},
}
STATES = {1: "TEXTUREHANDLE", 3: "TEXTUREADDRESS", 4: "TEXTUREPERSPECTIVE", 5: "WRAPU", 6: "WRAPV",
          7: "ZENABLE", 8: "FILLMODE", 9: "SHADEMODE", 14: "ZWRITEENABLE", 15: "ALPHATESTENABLE",
          17: "TEXTUREMAG", 18: "TEXTUREMIN", 19: "SRCBLEND", 20: "DESTBLEND", 21: "TEXTUREMAPBLEND",
          22: "CULLMODE", 23: "ZFUNC", 26: "DITHERENABLE", 27: "BLENDENABLE", 28: "FOGENABLE",
          33: "STIPPLEDALPHA", 41: "COLORKEYENABLE", 42: "ALPHABLENDENABLE"}
_ONOFF = {0: "off", 1: "on"}
_BLEND = {1: "ZERO", 2: "ONE", 3: "SRCCOLOR", 4: "INVSRCCOLOR", 5: "SRCALPHA", 6: "INVSRCALPHA",
          9: "DESTCOLOR", 12: "BOTHSRCALPHA", 13: "BOTHINVSRCALPHA"}
_FILTER = {1: "NEAREST (no filtering)", 2: "LINEAR (bilinear)"}
VALUES = {3: {1: "WRAP", 2: "MIRROR", 3: "CLAMP"}, 8: {1: "POINT", 2: "WIREFRAME", 3: "SOLID"},
          9: {1: "FLAT", 2: "GOURAUD"}, 17: _FILTER, 18: _FILTER, 19: _BLEND, 20: _BLEND,
          21: {1: "DECAL", 2: "MODULATE", 3: "DECALALPHA", 4: "MODULATEALPHA", 7: "COPY", 8: "ADD"},
          22: {1: "NONE (no culling)", 2: "CW", 3: "CCW"}, 23: {2: "LESS", 4: "LESSEQUAL"},
          1: {0: "no texture"}}
for _s in (4, 5, 6, 7, 14, 15, 26, 27, 28, 33, 41, 42):
    VALUES[_s] = _ONOFF


def _describe(i, op, regs, labels):
    """What a push / mov operand holds: a number, or a text for values the code reads."""
    if op.type == x86.X86_OP_IMM:
        return op.imm & 0xFFFFFFFF
    if op.type == x86.X86_OP_REG:
        return regs.get(i.reg_name(op.reg), "?")
    if op.type == x86.X86_OP_MEM:
        mem = op.mem
        if mem.base == 0 and mem.index == 0:
            off = mem.disp - CARD_RECORD
            if off in CARD:
                return "card: " + CARD[off]
            return f"[{mem.disp:#x}]"
        base = i.reg_name(mem.base) if mem.base else ""
        text = f"[{base}+{mem.disp:#x}]" if mem.disp else f"[{base}]"
        if text in labels:
            return labels[text]
        if mem.disp in CARD and mem.index == 0:
            return "card: " + CARD[mem.disp]
        return text
    return "?"


def render_state_calls(p, start, size):
    """The SetRenderState calls and branches of one routine, in address order:
    ('call', address, state, [values]) and ('branch', address, text)."""
    labels = LABELS.get(start, {})
    pending = {}           # jump target -> push lists arriving there
    paths = [()]           # possible lists of values pushed since the last call
    regs = {}              # register -> what it holds (followed in address order)
    tested = None          # what the last test / cmp looked at
    out = []
    for i in p.md.disasm(p.read(start, size), start):
        if not i.id:
            continue
        if i.address in pending:
            paths = list(dict.fromkeys(paths + pending.pop(i.address)))
        if not paths:
            paths = [()]
        m, ops = i.mnemonic, i.operands
        if m == "push":
            v = _describe(i, ops[0], regs, labels)
            paths = [s + (v,) for s in paths]
        elif m == "call":
            op = ops[0]
            if op.type == x86.X86_OP_MEM and op.mem.disp == 0x5C and op.mem.base:
                pairs = [(s[-2], s[-3]) for s in paths if len(s) >= 3]
                states = {st for st, _ in pairs if isinstance(st, int)}
                if len(states) == 1:
                    vals = list(dict.fromkeys(v for _, v in pairs))
                    out.append(("call", i.address, states.pop(), vals))
            paths = [()]
            for r in ("eax", "ecx", "edx"):
                regs.pop(r, None)
        elif m == "jmp" and ops[0].type == x86.X86_OP_IMM:
            pending.setdefault(ops[0].imm, []).extend(paths)
            paths = []
        elif m.startswith("j") and ops and ops[0].type == x86.X86_OP_IMM:
            pending.setdefault(ops[0].imm, []).extend(paths)
            if isinstance(tested, str) and not tested.startswith("?"):   # skip error-code checks
                out.append(("branch", i.address, tested))
                tested = None
        elif m == "ret":
            paths = []
        elif m in ("test", "cmp"):
            a = _describe(i, ops[0], regs, labels)
            if m == "cmp" and ops[1].type == x86.X86_OP_IMM:
                a = f"{a} (compared with {ops[1].imm})"
            tested = a
        elif m == "xor" and len(ops) == 2 and ops[0].type == ops[1].type == x86.X86_OP_REG \
                and ops[0].reg == ops[1].reg:
            regs[i.reg_name(ops[0].reg)] = 0
        elif m == "mov" and ops[0].type == x86.X86_OP_REG:
            regs[i.reg_name(ops[0].reg)] = _describe(i, ops[1], regs, labels)
        elif ops and ops[0].type == x86.X86_OP_REG:
            regs[i.reg_name(ops[0].reg)] = "?"
    return out


def _value_text(state, v):
    if isinstance(v, int):
        name = VALUES.get(state, {}).get(v)
        return f"{v} {name}" if name else f"{v} ({v:#x})"
    return v


def run_pc(show_all):
    p = pc.PC()
    p.md.skipdata = True
    for start, size, name in (D3D_ROUTINES if show_all else D3D_ROUTINES[:1]):
        rows = render_state_calls(p, start, size)
        n = sum(1 for r in rows if r[0] == "call")
        print(f"\n{name} ({start:#x}): {n} SetRenderState calls")
        for r in rows:
            if r[0] == "branch":
                print(f"  {r[1]:08X}  -- branch on {r[2]}")
                continue
            _, a, st, vals = r
            label = f"{STATES.get(st, 'state')} ({st})"
            print(f"  {r[1]:08X}  {label:<24} = " + "  or  ".join(_value_text(st, v) for v in vals))


# ---------------------------------------------------------------- N64: F3DEX2 display lists

N64_LISTS = (             # (start, end of a range of lists or None, title, commands to show or None)
    (0x8009FFA0, None, "frame start: viewport, geometry mode, fog distance", None),
    (0x8009FFD0, None, "RDP start-up: cycle type, texture filter, perspective, dithering, fog colour", None),
    (0x800A24D8, 0x800A2678, "the 3D mode lists (each ends with ENDDL)", None),
    (0x800A0FF0, None, "a 2D list (textured strips): its mode set-up", 9),
)
_LIST_OPS = {0xD7, 0xD9, 0xDB, 0xDF, 0xE2, 0xE3, 0xE7, 0xED, 0xF7, 0xF8, 0xFA, 0xFB, 0xFC, 0xFF}
_OTHER_H = {4: "ALPHADITHER", 6: "RGBDITHER", 8: "COMBKEY", 9: "TEXTCONV", 12: "TEXTFILT",
            14: "TEXTLUT", 16: "TEXTLOD", 17: "TEXTDETAIL", 19: "TEXTPERSP", 20: "CYCLETYPE",
            23: "PIPELINE"}
_OTHER_H_VALUES = {12: {0: "POINT (no filtering)", 0x2000: "BILERP (bilinear)", 0x3000: "AVERAGE"},
                   19: {0: "NONE (no perspective correction)", 0x80000: "PERSP (perspective-correct)"},
                   20: {0: "1-cycle", 0x100000: "2-cycle", 0x200000: "copy", 0x300000: "fill"},
                   14: {0: "no palette", 0x8000: "RGBA16 palette", 0xC000: "IA16 palette"},
                   6: {0: "magic square", 0x40: "Bayer", 0x80: "noise", 0xC0: "off"},
                   23: {0: "N primitive", 0x800000: "1 primitive"}}
_OTHER_L = {0: "ALPHACOMPARE", 2: "ZSRCSEL", 3: "RENDERMODE"}
_GEO = ((0x1, "ZBUFFER"), (0x4, "SHADE"), (0x200, "CULL_FRONT"), (0x400, "CULL_BACK"), (0x10000, "FOG"),
        (0x20000, "LIGHTING"), (0x40000, "TEXTURE_GEN"), (0x80000, "TEXTURE_GEN_LINEAR"),
        (0x200000, "SHADING_SMOOTH"))
_BL_P = ("IN", "MEM", "BLEND", "FOG")          # blender: first colour (and 'M', the second)
_BL_A = ("IN_A", "FOG_A", "SHADE_A", "0")     # blender: first factor
_BL_B = ("(1-A)", "MEM_A", "1", "0")          # blender: second factor
_CC_A = ("COMBINED", "TEXEL0", "TEXEL1", "PRIM", "SHADE", "ENV", "1", "NOISE") + ("0",) * 8
_CC_B = ("COMBINED", "TEXEL0", "TEXEL1", "PRIM", "SHADE", "ENV", "CENTER", "K4") + ("0",) * 8
_CC_C = ("COMBINED", "TEXEL0", "TEXEL1", "PRIM", "SHADE", "ENV", "SCALE", "COMBINED_A", "TEXEL0_A",
         "TEXEL1_A", "PRIM_A", "SHADE_A", "ENV_A", "LOD_FRAC", "PRIM_LOD_FRAC", "K5") + ("0",) * 16
_CC_D = ("COMBINED", "TEXEL0", "TEXEL1", "PRIM", "SHADE", "ENV", "1", "0")
_AC_ABD = ("COMBINED", "TEXEL0", "TEXEL1", "PRIM", "SHADE", "ENV", "1", "0")
_AC_C = ("LOD_FRAC", "TEXEL0", "TEXEL1", "PRIM", "SHADE", "ENV", "PRIM_LOD_FRAC", "0")
_NAMES = {0x01: "VTX", 0x05: "TRI1", 0x06: "TRI2", 0xDA: "MTX", 0xDC: "MOVEMEM", 0xDE: "DL (call list)",
          0xE4: "TEXRECT", 0xE6: "LOADSYNC", 0xE7: "PIPESYNC", 0xE8: "TILESYNC", 0xE9: "FULLSYNC",
          0xF0: "LOADTLUT", 0xF2: "SETTILESIZE", 0xF3: "LOADBLOCK", 0xF4: "LOADTILE", 0xF5: "SETTILE",
          0xF6: "FILLRECT", 0xF9: "BLENDCOLOR", 0xFA: "PRIMCOLOR", 0xFB: "ENVCOLOR", 0xFD: "SETTIMG (texture)",
          0xFE: "SETZIMG (Z-buffer)", 0xDF: "ENDDL"}


def _formula(a, b, c, d):
    term = a if b == "0" else f"({a} - {b})"
    prod = "0" if c == "0" or a == b else f"{term} * {c}"
    if d == "0":
        return prod
    return d if prod == "0" else f"{prod} + {d}"


def _render_mode(v):
    bits = [(0x8, "AA_EN"), (0x10, "Z_CMP"), (0x20, "Z_UPD"), (0x40, "IM_RD"), (0x80, "CLR_ON_CVG"),
            (0x1000, "CVG_X_ALPHA"), (0x2000, "ALPHA_CVG_SEL"), (0x4000, "FORCE_BL")]
    zmode = ("ZMODE_OPA", "ZMODE_INTER", "ZMODE_XLU", "ZMODE_DEC")[(v >> 10) & 3]
    cvg = ("", "CVG_DST_WRAP", "CVG_DST_FULL", "CVG_DST_SAVE")[(v >> 8) & 3]
    flags = " ".join(n for b, n in bits if v & b) + (" " + cvg if cvg else "") + " " + zmode
    c1 = f"{_BL_P[v >> 30 & 3]}*{_BL_A[v >> 26 & 3]} + {_BL_P[v >> 22 & 3]}*{_BL_B[v >> 18 & 3]}"
    c2 = f"{_BL_P[v >> 28 & 3]}*{_BL_A[v >> 24 & 3]} + {_BL_P[v >> 20 & 3]}*{_BL_B[v >> 16 & 3]}"
    return f"{flags.strip()} | cycle 1: {c1} | cycle 2: " + ("same" if c1 == c2 else c2)


def _combine(w0, w1):
    a0, c0, aa0, ac0 = w0 >> 20 & 15, w0 >> 15 & 31, w0 >> 12 & 7, w0 >> 9 & 7
    a1, c1 = w0 >> 5 & 15, w0 & 31
    b0, b1, aa1, ac1 = w1 >> 28 & 15, w1 >> 24 & 15, w1 >> 21 & 7, w1 >> 18 & 7
    d0, ab0, ad0, d1, ab1, ad1 = w1 >> 15 & 7, w1 >> 12 & 7, w1 >> 9 & 7, w1 >> 6 & 7, w1 >> 3 & 7, w1 & 7
    cyc1 = (f"colour {_formula(_CC_A[a0], _CC_B[b0], _CC_C[c0], _CC_D[d0])}, "
            f"alpha {_formula(_AC_ABD[aa0], _AC_ABD[ab0], _AC_C[ac0], _AC_ABD[ad0])}")
    cyc2 = (f"colour {_formula(_CC_A[a1], _CC_B[b1], _CC_C[c1], _CC_D[d1])}, "
            f"alpha {_formula(_AC_ABD[aa1], _AC_ABD[ab1], _AC_C[ac1], _AC_ABD[ad1])}")
    return f"cycle 1: {cyc1} | cycle 2: " + ("same" if cyc1 == cyc2 else cyc2)


def decode_command(w0, w1):
    """One F3DEX2 command (two big-endian words) as text."""
    op = w0 >> 24
    if op in (0xE3, 0xE2):
        length = (w0 & 0xFF) + 1
        shift = 32 - ((w0 >> 8) & 0xFF) - length
        if op == 0xE3:
            name = _OTHER_H.get(shift, f"bits {shift}")
            meaning = _OTHER_H_VALUES.get(shift, {}).get(w1, f"{w1:#x}")
            return f"OTHERMODE_H {name} = {meaning}"
        name = _OTHER_L.get(shift, f"bits {shift}")
        if shift == 3:
            return f"OTHERMODE_L RENDERMODE {_render_mode(w1)}"
        return f"OTHERMODE_L {name} = {w1:#x}"
    if op == 0xD9:
        clear = [n for b, n in _GEO if ~w0 & b & 0xFFFFFF]
        sets = [n for b, n in _GEO if w1 & b]
        return ("GEOMETRYMODE" + (" clear " + ", ".join(clear) if clear else "")
                + (" set " + ", ".join(sets) if sets else ""))
    if op == 0xD7:
        on = "on" if w0 & 0xFF else "off"
        return f"TEXTURE {on}, scale {w1 >> 16:#06x} {w1 & 0xFFFF:#06x}"
    if op == 0xFC:
        return f"COMBINE {_combine(w0, w1)}"
    if op in (0xF8, 0xF9, 0xFA, 0xFB):
        name = {0xF8: "FOGCOLOR", 0xF9: "BLENDCOLOR", 0xFA: "PRIMCOLOR", 0xFB: "ENVCOLOR"}[op]
        return f"{name} r {w1 >> 24} g {w1 >> 16 & 255} b {w1 >> 8 & 255} a {w1 & 255}"
    if op == 0xF7:
        return f"FILLCOLOR {w1:#010x}" + (" (the Z-buffer's 'far' value)" if w1 == 0xFFFCFFFC else "")
    if op == 0xFF:
        return (f"SETCIMG (draw into) format {w0 >> 21 & 7} size {('4', '8', '16', '32')[w0 >> 19 & 3]}-bit "
                f"width {(w0 & 0xFFF) + 1} at {w1:#010x}")
    if op == 0xED:
        return (f"SCISSOR ({(w0 >> 12 & 0xFFF) / 4:g}, {(w0 & 0xFFF) / 4:g}) to "
                f"({(w1 >> 12 & 0xFFF) / 4:g}, {(w1 & 0xFFF) / 4:g})")
    if op == 0xDB:
        index, offset = w0 >> 16 & 0xFF, w0 & 0xFFFF
        if index == 8:
            mul, off = w1 >> 16, w1 & 0xFFFF
            mul, off = mul - 0x10000 if mul & 0x8000 else mul, off - 0x10000 if off & 0x8000 else off
            return f"MOVEWORD FOG multiplier {mul}, offset {off}"
        what = {6: "SEGMENT", 0xE: "PERSPNORM", 2: "NUMLIGHT"}.get(index, f"index {index}")
        return f"MOVEWORD {what} +{offset:#x} = {w1:#x}"
    if op == 0xDC:
        what = {8: "VIEWPORT"}.get(w0 & 0xFF, f"index {w0 & 0xFF}")
        return f"MOVEMEM {what} from {w1:#010x}"
    if op == 0xDF:
        return "ENDDL"
    if op in _NAMES:
        return _NAMES[op]
    return f"(not a command: {op:#04x})"


def _viewport(m, addr):
    v = [int.from_bytes(m.read(addr + k * 2, 2), "big", signed=True) for k in range(8)]
    return (f"viewport: scale {v[0] / 4:g} x {v[1] / 4:g}, centre {v[4] / 4:g}, {v[5] / 4:g} "
            f"-> a {v[0] / 2:g} x {v[1] / 2:g} picture")


def list_users(m, targets):
    """Code that builds the address of each target (lui + addiu), as {target: [addresses]}."""
    hi, found = {}, {t: [] for t in targets}
    for i in m.disasm(m.ram, m.ram + m.size):
        ops = i.operands
        if i.mnemonic == "lui" and len(ops) == 2:
            hi[ops[0].reg] = (ops[1].imm & 0xFFFF) << 16
        elif i.mnemonic == "addiu" and len(ops) == 3 and ops[1].reg in hi:
            v = (hi[ops[1].reg] + ops[2].imm) & 0xFFFFFFFF
            if v in found:
                found[v].append(i.address)
    return found


def decode_range(m, start, end=None, show=print, limit=None):
    a = start
    while end is None or a < end:
        if limit is not None and (a - start) // 8 >= limit:
            b = a
            while int.from_bytes(m.read(b, 4), "big") >> 24 != 0xDF and b - start < 0x10000:
                b += 8
            show(f"  ... the list goes on to its ENDDL at {b:08X}: {(b - start) // 8 + 1} commands in all")
            break
        w0 = int.from_bytes(m.read(a, 4), "big")
        w1 = int.from_bytes(m.read(a + 4, 4), "big")
        text = decode_command(w0, w1)
        if w0 >> 24 == 0xDC and (w0 & 0xFF) == 8:
            text += "  (" + _viewport(m, w1 | 0x80000000) + ")"
        show(f"  {a:08X}  {w0:08x} {w1:08x}  {text}")
        a += 8
        if end is None and w0 >> 24 == 0xDF:
            break
        if end is None and a - start > 0x400:
            show("  (stopped: no ENDDL within 0x400 bytes)")
            break


def run_n64(start, end):
    m = pc.Mips.n64()
    if start is not None:
        decode_range(m, start, end)
        return
    starts = []
    for s, e, _, _ in N64_LISTS:
        starts.append(s)
        if e:                                     # every sub-list start inside a range
            a = s
            while a < e:
                if int.from_bytes(m.read(a, 4), "big") >> 24 == 0xDF:
                    b = a + 8                     # skip the data words between two lists
                    while b < e and int.from_bytes(m.read(b, 4), "big") >> 24 not in _LIST_OPS:
                        b += 8
                    if b < e:
                        starts.append(b)
                a += 8
    users = list_users(m, starts)
    for s, e, title, limit in N64_LISTS:
        print(f"\n{title}")
        if e is None:
            print("  used by code at: " + (", ".join(f"{u:08X}" for u in users[s]) or "(no lui+addiu found)"))
            decode_range(m, s, limit=limit)
            continue
        a = s
        while a < e:
            if a in users:
                print("  -- list used by code at: " + (", ".join(f"{u:08X}" for u in users[a]) or "(none found)"))
            w0 = int.from_bytes(m.read(a, 4), "big")
            w1 = int.from_bytes(m.read(a + 4, 4), "big")
            if (w0 >> 24) not in _LIST_OPS:
                print(f"  {a:08X}  {w0:08x} {w1:08x}  (data between lists)")
            else:
                print(f"  {a:08X}  {w0:08x} {w1:08x}  {decode_command(w0, w1)}")
            a += 8


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pc", help="the Direct3D render states the PC program sets")
    p.add_argument("--all", action="store_true", help="also the face-list drawing routines")
    n = sub.add_parser("n64", help="decode N64 display lists (default: the set-up lists)")
    n.add_argument("start", nargs="?", type=lambda s: int(s, 16))
    n.add_argument("end", nargs="?", type=lambda s: int(s, 16))
    args = ap.parse_args()
    if args.cmd == "pc":
        run_pc(args.all)
    else:
        run_n64(args.start, args.end)


if __name__ == "__main__":
    main()
