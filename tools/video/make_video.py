"""Build the project videos (devlog and trailer) from story.py, the user's captures and a voice.

Usage (from the project root):
  .venv\\Scripts\\python.exe -I tools\\video\\make_video.py devlog  [--draft] [--only d00_cold,d01_promise]
  .venv\\Scripts\\python.exe -I tools\\video\\make_video.py trailer [--music work\\video\\music\\theme.mp3]

What it does, step by step:
  1. Voice. For each passage it looks for work/video/voice/<video>/<id>.mp3 or .wav (for
     example ElevenLabs takes saved there). A passage with no file is spoken by Windows' own
     voice (System.Speech, "Microsoft David"): a free stand-in, clearly robotic, for drafts.
  2. Shots. Each passage lasts as long as its voice plus a short pause; its shots share that time.
     A capture is shown 4:3 in the middle of a 16:9 frame over a blurred, darkened copy of
     itself, with the game's own sound at a quarter volume. Stills and title cards (drawn here
     with Pillow) get a slow zoom. SPLIT puts two captures side by side with a label each.
     A chapter card (3.2 s) goes before a passage that has one.
  3. Sound. The narration goes over each passage; the music (optional) runs under the whole
     video, ducked while the voice speaks (ffmpeg sidechaincompress), and the result is brought
     to -14 LUFS, the loudness YouTube plays at.
  4. Output: work/video/<video>.mp4 (1920x1080, 30 fps, H.264/AAC; --draft: 1280x720, faster)
     work/video/<video>.srt, subtitles from the narration, and <video>_chapters.txt, the chapter
     cards' start times in YouTube's description format.

Everything is built under work/ (not in git): the captures and the finished videos contain the
game's pictures and sounds, so they stay with the user's own copy.
"""
import argparse, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import story  # noqa: E402

from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CAPS = os.path.join(ROOT, 'reference', 'captures')
WORK = os.path.join(ROOT, 'work', 'video')
FONT_BIG = 'C:/Windows/Fonts/georgiab.ttf'
FONT_SMALL = 'C:/Windows/Fonts/georgia.ttf'
LEAD, TAIL, CHAPTER = 0.45, 0.9, 3.2
CROP = 'crop=iw*0.96:ih*0.95:iw*0.02:0'   # the bottom 5 % holds dgVoodoo's watermark
FPS = 30


def run(args, **kw):
    r = subprocess.run(args, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit('command failed: ' + ' '.join(map(str, args))[:400] + '\n' + r.stderr[-2000:])
    return r.stdout


def duration(path):
    return float(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path]).strip())


def has_audio(path):
    return bool(run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', path]).strip())


# ---------- voice ----------

def sapi(text, out):
    """Windows' own speech, to a wav file (the text goes through a file: no quoting trouble)."""
    tf = out + '.txt'
    with open(tf, 'w', encoding='utf-8') as f:
        f.write(text)
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.SelectVoice('Microsoft David Desktop'); $s.Rate = 0; "
          f"$s.SetOutputToWaveFile('{out}'); $s.Speak([IO.File]::ReadAllText('{tf}')); $s.Dispose()")
    run(['powershell', '-NoProfile', '-Command', ps])
    os.remove(tf)


def voice_for(video, seg):
    d = os.path.join(WORK, 'voice', video)
    os.makedirs(d, exist_ok=True)
    for ext in ('.mp3', '.wav'):
        p = os.path.join(d, seg['id'] + ext)
        if os.path.exists(p) and not p.endswith('.sapi.wav'):
            return p, 'file'
    p = os.path.join(d, seg['id'] + '.sapi.wav')
    stamp = p + '.said'
    if not (os.path.exists(p) and os.path.exists(stamp) and open(stamp, encoding='utf-8').read() == seg['say']):
        sapi(seg['say'], p)
        with open(stamp, 'w', encoding='utf-8') as f:
            f.write(seg['say'])
    return p, 'windows'


# ---------- pictures ----------

def fit_text(draw, text, font_path, size, width):
    while size > 20:
        font = ImageFont.truetype(font_path, size)
        if draw.textlength(text, font=font) <= width:
            return font
        size -= 4
    return ImageFont.truetype(font_path, size)


def background(w, h):
    """Near-black with a dim blood-red glow in the middle: the game's menus' mood."""
    img = Image.new('RGB', (w, h), (8, 6, 7))
    glow = Image.new('L', (w, h), 0)
    ImageDraw.Draw(glow).ellipse((w * 0.15, h * 0.1, w * 0.85, h * 0.9), fill=90)
    glow = glow.filter(ImageFilter.GaussianBlur(w // 8))
    return Image.composite(Image.new('RGB', (w, h), (70, 8, 10)), img, glow)


def card_png(big, small, out, w, h, kicker=None):
    img = background(w, h)
    d = ImageDraw.Draw(img)
    u = h / 1080
    y = h * 0.40 if small else h * 0.46
    if kicker:
        f = ImageFont.truetype(FONT_SMALL, int(40 * u))
        d.text((w / 2, y - 150 * u), kicker.upper(), font=f, fill=(170, 150, 120), anchor='ms')
    f = fit_text(d, big, FONT_BIG, int(118 * u), w * 0.86)
    d.text((w / 2 + 3 * u, y + 3 * u), big, font=f, fill=(0, 0, 0), anchor='ms')
    d.text((w / 2, y), big, font=f, fill=(222, 204, 160), anchor='ms')
    d.line((w * 0.36, y + 34 * u, w * 0.64, y + 34 * u), fill=(140, 20, 20), width=max(2, int(3 * u)))
    for i, s in enumerate(small):
        fs = fit_text(d, s, FONT_SMALL, int(46 * u), w * 0.86)
        d.text((w / 2, y + (100 + 62 * i) * u), s, font=fs, fill=(190, 180, 165), anchor='ms')
    img.save(out)


def still_png(src, out, w, h):
    """A picture fitted into 16:9 over a blurred copy of itself."""
    im = Image.open(src).convert('RGB')
    bg = im.resize((w, h)).filter(ImageFilter.GaussianBlur(40)).point(lambda v: v * 0.45)
    s = min(w * 0.96 / im.width, h * 0.92 / im.height)
    fg = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    bg.save(out)


def label_png(text, out, w, u):
    f = ImageFont.truetype(FONT_BIG, int(40 * u))
    tmp = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
    tw = int(tmp.textlength(text, font=f)) + int(40 * u)
    img = Image.new('RGBA', (tw, int(62 * u)), (0, 0, 0, 170))
    ImageDraw.Draw(img).text((tw / 2, 44 * u), text, font=f, fill=(230, 210, 160), anchor='ms')
    img.save(out)


# ---------- shots ----------

def capture_path(name):
    p = name if '/' in name else 'win_iso/' + name
    return os.path.join(CAPS, p + '.mp4')


def enc(draft):
    return ['-c:v', 'libx264', '-preset', 'veryfast' if draft else 'medium', '-crf', '23' if draft else '19',
            '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2']


def render_still(png, dur, out, W, H, draft):
    frames = int(round(dur * FPS))
    vf = (f"scale={W * 2}:{H * 2},zoompan=z='1+0.05*on/{max(frames, 1)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s={W}x{H}:fps={FPS},fade=t=in:st=0:d=0.3,fade=t=out:st={max(dur - 0.3, 0):.3f}:d=0.3")
    run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-i', png, '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo',
         '-vf', vf, '-t', f'{dur:.3f}', '-shortest'] + enc(draft) + [out])


def render_capture(shot, dur, out, W, H, draft):
    src = capture_path(shot['name'])
    fade = f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(dur - 0.25, 0):.3f}:d=0.25"
    fc = (f"[0:v]fps={FPS},{CROP},split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"boxblur=24:2,eq=brightness=-0.18:saturation=0.7[bg];[b]scale=-2:{H}[fg];"
          f"[bg][fg]overlay=(W-w)/2:0,{fade},format=yuv420p[v]")
    args = ['ffmpeg', '-y', '-v', 'error', '-ss', f"{shot['at']:.3f}", '-t', f'{dur:.3f}', '-i', src]
    if has_audio(src):
        fc += f";[0:a]volume=0.25,afade=t=in:d=0.25,afade=t=out:st={max(dur - 0.3, 0):.3f}:d=0.3,apad[a]"
    else:
        args += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
        fc += ';[1:a]anull[a]'
    run(args + ['-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-t', f'{dur:.3f}'] + enc(draft) + [out])


def render_split(shot, dur, out, W, H, draft, tmp):
    u = H / 1080
    a, b = shot['a'], shot['b']
    la, lb = os.path.join(tmp, 'la.png'), os.path.join(tmp, 'lb.png')
    label_png(shot['left'], la, W, u)
    label_png(shot['right'], lb, W, u)
    cw = W // 2 - int(12 * u)
    ch = cw * 3 // 4
    y = (H - ch) // 2
    wa, wb = Image.open(la).width, Image.open(lb).width
    src_a = capture_path(a['name'])
    audio = '[0:a]volume=0.25,apad[a]' if has_audio(src_a) else 'anullsrc=r=48000:cl=stereo[a]'
    fc = (f"color=c=0x080607:s={W}x{H}:r={FPS}:d={dur:.3f}[bg];"
          f"[0:v]fps={FPS},{CROP},scale={cw}:{ch}[l];[1:v]fps={FPS},{CROP},scale={cw}:{ch}[r];"
          f"[bg][l]overlay={int(8 * u)}:{y}[x];[x][r]overlay={W - cw - int(8 * u)}:{y}[y];"
          f"[y][2:v]overlay={int(8 * u) + (cw - wa) // 2}:{y + ch + int(14 * u)}[z];"
          f"[z][3:v]overlay={W - cw - int(8 * u) + (cw - wb) // 2}:{y + ch + int(14 * u)},"
          f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(dur - 0.25, 0):.3f}:d=0.25,format=yuv420p[v];"
          + audio)
    run(['ffmpeg', '-y', '-v', 'error', '-ss', f"{a['at']:.3f}", '-t', f'{dur:.3f}', '-i', src_a,
         '-ss', f"{b['at']:.3f}", '-t', f'{dur:.3f}', '-i', capture_path(b['name']), '-i', la, '-i', lb,
         '-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-t', f'{dur:.3f}'] + enc(draft) + [out])


def render_shot(shot, dur, out, W, H, draft, tmp):
    k = shot['kind']
    if k == 'video':
        render_capture(shot, dur, out, W, H, draft)
    elif k == 'split':
        render_split(shot, dur, out, W, H, draft, tmp)
    else:
        png = out[:-4] + '.png'
        if k == 'card':
            card_png(shot['big'], shot['small'], png, W, H)
        else:
            still_png(os.path.join(ROOT, shot['path']), png, W, H)
        render_still(png, dur, out, W, H, draft)


# ---------- assembly ----------

def concat(parts, out, tmp):
    lst = os.path.join(tmp, os.path.basename(out) + '.txt')
    with open(lst, 'w', encoding='utf-8') as f:
        for p in parts:
            f.write("file '" + p.replace('\\', '/') + "'\n")
    run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', out])


def srt_time(t):
    ms = int(round(t * 1000))
    return f'{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video', choices=['devlog', 'trailer'])
    ap.add_argument('--draft', action='store_true', help='1280x720 and a faster encode')
    ap.add_argument('--only', help='comma-separated passage ids (a quick test)')
    ap.add_argument('--music', help='music file under the whole video (looped, ducked)')
    ap.add_argument('--music-volume', type=float, default=0.32)
    a = ap.parse_args()

    segs = story.DEVLOG if a.video == 'devlog' else story.TRAILER
    if a.only:
        keep = set(a.only.split(','))
        segs = [s for s in segs if s['id'] in keep]
    W, H = (1280, 720) if a.draft else (1920, 1080)
    tmp = os.path.join(WORK, 'build', a.video + ('_draft' if a.draft else ''))
    os.makedirs(tmp, exist_ok=True)

    parts, voice_parts, subs, t, voices = [], [], [], 0.0, {}
    chapters = [(0.0, 'Intro')]
    for i, seg in enumerate(segs):
        if seg.get('chapter'):
            kicker, title = seg['chapter']
            chapters.append((t, f'{kicker}: {title}'))
            png = os.path.join(tmp, f'{seg["id"]}_chapter.png')
            card_png(title, [], png, W, H, kicker=kicker)
            mp4 = png[:-4] + '.mp4'
            render_still(png, CHAPTER, mp4, W, H, a.draft)
            parts.append(mp4)
            voice_parts.append(('silence', CHAPTER))
            t += CHAPTER
        vpath, vkind = voice_for(a.video, seg)
        voices[seg['id']] = vkind
        vd = duration(vpath)
        dur = LEAD + vd + TAIL + seg.get('hold', 0.0)
        each = dur / len(seg['shots'])
        shot_files = []
        for k, shot in enumerate(seg['shots']):
            out = os.path.join(tmp, f'{seg["id"]}_{k}.mp4')
            render_shot(shot, each, out, W, H, a.draft, tmp)
            shot_files.append(out)
        body = os.path.join(tmp, f'{seg["id"]}_body.mp4')
        concat(shot_files, body, tmp)
        seg_out = os.path.join(tmp, f'{seg["id"]}.mp4')
        ms = int(LEAD * 1000)
        run(['ffmpeg', '-y', '-v', 'error', '-i', body, '-i', vpath, '-filter_complex',
             f'[1:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[v];'
             f'[0:a][v]amix=inputs=2:duration=first:normalize=0[a]',
             '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', seg_out])
        parts.append(seg_out)
        voice_parts.append((vpath, dur))
        # subtitles: the passage's sentences, timed by their share of the characters
        sentences = [s for s in re.split(r'(?<=[.!?])\s+', seg['say']) if s]
        total = sum(len(s) for s in sentences)
        st = t + LEAD
        for s in sentences:
            d = vd * len(s) / total
            subs.append((st, st + d, s))
            st += d
        t += duration(seg_out)
        print(f'{seg["id"]}: {dur:5.1f} s, voice {vkind}, {len(seg["shots"])} shots', flush=True)

    program = os.path.join(tmp, 'program.mp4')
    concat(parts, program, tmp)

    # a voice-only track the same length, for ducking the music
    vtrack = os.path.join(tmp, 'voice_track.wav')
    pieces = []
    for p, d in voice_parts:
        piece = os.path.join(tmp, f'vt_{len(pieces)}.wav')
        if p == 'silence':
            run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-t', f'{d:.3f}', piece])
        else:
            ms = int(LEAD * 1000)
            run(['ffmpeg', '-y', '-v', 'error', '-i', p, '-af',
                 f'aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},apad', '-t', f'{d:.3f}', piece])
        pieces.append(piece)
    lst = os.path.join(tmp, 'voice_track.txt')
    with open(lst, 'w', encoding='utf-8') as f:
        f.writelines("file '" + p.replace('\\', '/') + "'\n" for p in pieces)
    run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst, vtrack])

    final = os.path.join(WORK, a.video + ('_draft' if a.draft else '') + '.mp4')
    total = duration(program)
    if a.music:
        fc = (f'[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={a.music_volume},'
              f'afade=t=in:d=2,afade=t=out:st={max(total - 4, 0):.2f}:d=4[m];'
              f'[m][2:a]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=600[md];'
              f'[0:a][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]')
        args = ['-i', program, '-stream_loop', '-1', '-i', a.music, '-i', vtrack]
    else:
        fc = '[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]'
        args = ['-i', program]
    run(['ffmpeg', '-y', '-v', 'error'] + args + ['-filter_complex', fc, '-map', '0:v', '-map', '[a]',
         '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-t', f'{total:.3f}',
         '-movflags', '+faststart', final])
    with open(final[:-4] + '.srt', 'w', encoding='utf-8') as f:
        for n, (s, e, text) in enumerate(subs, 1):
            f.write(f'{n}\n{srt_time(s)} --> {srt_time(e)}\n{text}\n\n')
    with open(final[:-4] + '_chapters.txt', 'w', encoding='utf-8') as f:
        for c, name in chapters:
            f.write(f'{int(c) // 60}:{int(c) % 60:02} {name}\n')
    print(f'{final}: {total / 60:.1f} min; voices: ' + json.dumps(voices))


if __name__ == '__main__':
    main()
