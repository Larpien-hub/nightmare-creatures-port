"""Vertical short videos (YouTube Shorts, TikTok): free, no narration, fast cuts, big captions.

Usage (from the project root):
  .venv\\Scripts\\python.exe -I tools\\video\\shorts.py            (every short)
  .venv\\Scripts\\python.exe -I tools\\video\\shorts.py too_fast   (one)

Each short is a list of beats. A beat is one shot for `dur` seconds with a caption on top:
  shot     V("capture", at) / IMG(path) / CARD(big, small...) from story.py
  text     the caption (Impact, white with a black outline: the usual Shorts look); "" for none
  small    an optional small line under it (e.g. "(sped up)")
  speed    play the capture faster (the sped-up gag); its sound follows up to 2x, then goes quiet
  punch    a quick zoom-in over the beat, for the punchlines

Layout: 1080 x 1920. The 4:3 footage fills the width in the middle (dgVoodoo's watermark
cropped) over a blurred copy; the caption sits above it, a small series tag at the top.
Sound: the game's own sound plus the theme from work/video/music/theme.mp3 (generated on the
user's free ElevenLabs credits; nothing here costs money), at -14 LUFS.
Output: work/video/shorts/<name>.mp4. The captures and outputs stay out of git (game pictures).
"""
import os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from story import V, IMG, CARD  # noqa: E402
import make_video as mv  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

W, H, FPS = 1080, 1920, 30
IMPACT = 'C:/Windows/Fonts/impact.ttf'
OUT = os.path.join(mv.WORK, 'shorts')
TAG = 'NIGHTMARE CREATURES (1997)'


def B(shot, dur, text='', small='', speed=1.0, punch=False):
    return {'shot': shot, 'dur': dur, 'text': text, 'small': small, 'speed': speed, 'punch': punch}


SHORTS = {
    'too_fast': {'music_at': 52, 'beats': [
        B(V('win_iso_demos_01', 42), 2.2, 'THIS 1997 HORROR GAME HAD ONE JOB'),
        B(V('win_iso_demos_01', 112), 2.6, 'ON PC IT RAN LIKE THIS', '(sped up to show it)', speed=3.0),
        B(V('win_iso_nocd_01', 125), 2.2, 'PLAYERS COMPLAINED FOR DECADES'),
        B(IMG('work/video/stills/textures.png'), 2.2, 'SO I OPENED THE GAME UP'),
        B(CARD('No frame cap'), 2.4, 'THE BUG? NOTHING LIMITED THE SPEED', punch=True),
        B(V('tw_h', 87), 2.6, 'NOW IT RUNS LIKE ON PLAYSTATION'),
        B(V('r11l', 100), 2.6, 'THEN I KEPT GOING...'),
        B(V('ws_game', 90), 2.4, 'WIDESCREEN. 8X RESOLUTION.', punch=True),
        B(CARD('Part 2 soon'), 2.6, "I'M FIXING THE WHOLE GAME", 'follow to see what breaks next'),
    ]},
    'dev_room': {'music_at': 20, 'beats': [
        B(V('gallery_2', 66), 2.4, 'THE DEVELOPERS HID A ROOM IN THIS GAME'),
        B(V('map20_2', 30), 2.4, 'ONLY A CHEAT CODE GETS YOU IN'),
        B(V('gallery_2', 71), 2.6, 'THEIR OWN FACES ARE ON THE WALLS', punch=True),
        B(V('port_menu_1', 30), 2.4, 'SO I PUT IT IN THE MENU'),
        B(V('gat_1', 30), 2.4, 'WHAT ELSE DID THEY HIDE?'),
        B(V('gat_1', 46), 2.4, 'A MACHINE GUN THAT NEVER FIRED'),
        B(V('gat_1', 52), 2.6, 'IT FIRES NOW', punch=True),
        B(V('atr_17', 47), 2.4, 'AND AN ITEM CUT FROM EVERY LEVEL'),
        B(CARD('More secrets'), 2.6, 'THERE IS MORE IN HERE', 'follow for part 2'),
    ]},
    'two_heroes': {'music_at': 70, 'beats': [
        B(V('win_iso_timing_01', 20), 2.4, 'THE BOX ART SHOWED TWO HEROES'),
        B(V('win_iso_demos_01', 42), 2.2, 'THE GAME LET YOU PLAY ONE'),
        B(CARD('Not anymore'), 1.8, '', punch=True),
        B(V('nadia5', 43), 2.6, 'SO I TAUGHT THE OTHER ONE TO FIGHT'),
        B(V('nadia5', 56), 2.4, 'SAME MOVES. OWN HEALTH BAR.'),
        B(V('nadia5', 68), 2.4, 'SHE EVEN TALKS'),
        B(V('crowd3', 63), 2.6, "LONDON'S MONSTERS DID NOT SEE THIS COMING", punch=True),
        B(CARD('Ignatius & Nadia'), 2.6, 'TOGETHER, 27 YEARS LATE', 'follow for more'),
    ]},
}


def caption_png(text, small, out):
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(IMPACT, 50)
    d.text((W / 2, 150), TAG, font=f, fill=(200, 30, 30, 255), anchor='ms', stroke_width=4, stroke_fill=(0, 0, 0, 255))
    if text:
        size = 104
        while True:
            font = ImageFont.truetype(IMPACT, size)
            words, lines, cur = text.split(), [], ''
            for w_ in words:
                t = (cur + ' ' + w_).strip()
                if d.textlength(t, font=font) <= W * 0.9:
                    cur = t
                else:
                    lines.append(cur)
                    cur = w_
            lines.append(cur)
            if len(lines) <= 3 or size < 60:
                break
            size -= 8
        y = 520 - (len(lines) - 1) * size * 1.08
        for ln in lines:
            d.text((W / 2, y), ln, font=font, fill=(255, 255, 255, 255), anchor='ms', stroke_width=9, stroke_fill=(0, 0, 0, 255))
            y += size * 1.08
    if small:
        fs = ImageFont.truetype(IMPACT, 54)
        d.text((W / 2, 1600), small, font=fs, fill=(235, 220, 170, 255), anchor='ms', stroke_width=5, stroke_fill=(0, 0, 0, 255))
    img.save(out)


def render_beat(b, out, tmp):
    cap = out[:-4] + '_cap.png'
    caption_png(b['text'], b['small'], cap)
    dur, shot = b['dur'], b['shot']
    zoom = (f",scale=iw*(1+0.10*t/{dur}):-2:eval=frame,crop={W}:{H}" if b['punch'] else '')
    fade = f"fade=t=in:st=0:d=0.12,fade=t=out:st={dur - 0.12:.3f}:d=0.12"
    if shot['kind'] == 'video':
        src = mv.capture_path(shot['name'])
        sp = b['speed']
        fh = W * 3 // 4
        fc = (f"[0:v]setpts=PTS/{sp},fps={FPS},{mv.CROP},split[a][b];"
              f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.25[bg];"
              f"[b]scale={W}:{fh}[fg];[bg][fg]overlay=0:(H-h)/2{zoom}[v0];[v0][1:v]overlay=0:0,{fade},format=yuv420p[v]")
        args = ['ffmpeg', '-y', '-v', 'error', '-ss', f"{shot['at']:.3f}", '-t', f'{dur * sp:.3f}', '-i', src, '-i', cap]
        if mv.has_audio(src) and sp <= 2:
            fc += f";[0:a]atempo={sp},volume=0.7,apad[a]"
        else:
            args += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
            fc += ';[2:a]anull[a]'
    else:
        png = out[:-4] + '_bg.png'
        if shot['kind'] == 'card':
            mv.card_png(shot['big'], shot['small'], png, W, H)
        else:
            mv.still_png(os.path.join(mv.ROOT, shot['path']), png, W, H)
        fc = (f"[0:v]fps={FPS},scale={W}:{H}{zoom}[v0];[v0][1:v]overlay=0:0,{fade},format=yuv420p[v];[2:a]anull[a]")
        args = ['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-t', f'{dur:.3f}', '-i', png, '-i', cap,
                '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
    mv.run(args + ['-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-t', f'{dur:.3f}'] + mv.enc(False) + [out])


def build(name):
    spec = SHORTS[name]
    tmp = os.path.join(OUT, 'build', name)
    os.makedirs(tmp, exist_ok=True)
    parts = []
    for i, b in enumerate(spec['beats']):
        out = os.path.join(tmp, f'{i:02}.mp4')
        render_beat(b, out, tmp)
        parts.append(out)
    body = os.path.join(tmp, 'body.mp4')
    mv.concat(parts, body, tmp)
    total = mv.duration(body)
    final = os.path.join(OUT, name + '.mp4')
    music = os.path.join(mv.WORK, 'music', 'theme.mp3')
    fc = (f"[1:a]volume=0.55,afade=t=in:d=0.5,afade=t=out:st={total - 1.5:.2f}:d=1.5[m];"
          f"[0:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    mv.run(['ffmpeg', '-y', '-v', 'error', '-i', body, '-ss', str(spec['music_at']), '-i', music,
            '-filter_complex', fc, '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
            '-t', f'{total:.3f}', '-movflags', '+faststart', final])
    print(f'{final}: {total:.1f} s')


if __name__ == '__main__':
    for n in (sys.argv[1:] or SHORTS):
        build(n)
