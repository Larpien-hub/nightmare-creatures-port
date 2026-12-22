"""Compare our Direct3D 11 drawer's frames with the game's own (Phase 8 step 2).

With [patches] render_capture=1 and render_d3d11=1 the proxy saves, at each capture, the game's
screenshot RCAPnnnn.TGA (16 bits, 5 per colour) and our drawer's image of the same frame lists
R11Cnnnn.TGA (32 bits, any [render] scale). This tool brings ours to the game's size and colour
depth, measures the difference and writes NAME_cmp.png: the game | ours | the difference x4.

Usage: python tools/render/r11_compare.py FOLDER [--full]
  --full   also write our image at its own size (to see the higher-resolution drawing)
"""
import argparse
import glob
import os

import numpy as np
from PIL import Image


def load(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    for ours_path in sorted(glob.glob(os.path.join(a.folder, "R11C*.TGA"))):
        n = os.path.basename(ours_path)[4:8]
        game_path = os.path.join(a.folder, f"RCAP{n}.TGA")
        if not os.path.exists(game_path):
            continue
        game = load(game_path)
        big = Image.open(ours_path).convert("RGB")
        ours = np.asarray(big.resize((game.shape[1], game.shape[0]), Image.BOX), dtype=np.float32)
        ours5 = np.floor(ours / 8) * 8                        # the game's 5 bits per colour
        game5 = np.floor(game / 8) * 8
        d = np.abs(ours5 - game5)
        mx = d.max(axis=2)
        print(f"frame {n}: mean difference {d.mean():5.2f} levels; pixels within 8 levels "
              f"{(mx <= 8).mean() * 100:5.1f} %, within 24 {(mx <= 24).mean() * 100:5.1f} %; "
              f"ours {big.size[0]}x{big.size[1]}")
        side = np.concatenate([game, ours, np.clip(d * 4, 0, 255)], axis=1).astype(np.uint8)
        Image.fromarray(side).save(os.path.join(a.folder, f"R11C{n}_cmp.png"))
        if a.full:
            big.save(os.path.join(a.folder, f"R11C{n}_full.png"))


if __name__ == "__main__":
    main()
