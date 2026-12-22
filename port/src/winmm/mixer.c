/* mixer.c: our own sound mixer under the game's sound calls (Phase 8 step 4,
   docs/engine/sound.md).

   The PC build imitates the PlayStation's sound chip (24 voices) in two routines of its own
   on top of DirectSound: SpuSetVoiceAttr (0x452800) takes the chip's voice settings, and
   CheckSound (0x452930, run once a frame from UpdateCriticalEvent) starts and stops DirectSound
   buffers by each voice's state. Three things the PlayStation does are lost there:

     * one loaded sound file has one DirectSound buffer, and a voice only points at the file:
       the same sound on two voices shares the buffer, so a second start cuts the first off
       (two creatures cannot make the same noise at once);
     * the chip's pitch is never read: footsteps ask for a random pitch of 75-100 % on every
       step, and the "Reduce" cheat asks for double pitch on the characters' sounds; the PC plays
       them all as recorded;
     * the voice's volume and pan are kept with the file, not the voice (the same sharing).

   With [patches] sound_mixer=1 those two routines are ours. Every voice gets an XAudio2 source
   voice of its own (XAudio2 2.9 is part of Windows 10/11; Wine has it through FAudio); the
   files are read from the game's WAV folder when first played; the pitch is honoured; volume
   and pan follow exactly the PC's law (its own centibel table, DirectSound's pan rule), so the
   loudness is as before. The game's DirectSound buffers are still made at load time; they are
   just not played.

   More voices ([sound] voices=N, 24-127, 64 by default). The game keeps its 24 voices in a table
   at 0x8F0F00 (Voice, 0x14 bytes each: +0 the sound, +4 its owner, +8 volume, +0xA pitch, +0xC
   state, +0xE kind, +0x10 start time); twelve routines of its sound module (0x4208D0-0x4212E0)
   use it, and when all are busy GT_FindFreeVoices cuts the last one off and reuses it. The table
   moves here (g_vtab) and the bounds (24, the last voice 23) in those routines become N: 25
   instruction fields, nothing else of the game's logic changes. The chip is told a voice as a bit
   (1 << voice), which ends at 32, so the four places that make that bit pass the voice's number
   instead: GT_SetVoiceAttr (0x420A20) and GTSetKey (0x420A90) are ours, the key status call in
   UpdateVoice (0x421197) and the chip call of GTSpuSetVoiceVolume (0x420DE3) come here, and
   SpuSetKey (0x452A20, "all voices off" from the menus) is ours. The voices' state lives here too
   (g_st, g_pb); SpuInit / SpuQuit clear it. If XAudio2 cannot start, everything hands over to the
   game's own code and the bounds are written back to 24.

   Sound round the side and behind ([sound] surround=1, [sound] rear_filter=Hz; both off by
   default). The game places a character's or object's sound by the angle from the camera, but
   folds that angle into left / right only: a sound behind is heard as if in front. When it sets a
   voice's volume we work the angle out again the same way (its own IAtan2) and undo the fold. With
   rear speakers (quad, 5.1, 7.1) a sound round the side or behind moves on to them, its left /
   right balance and its loudness still the PC's; with [sound] rear_filter it is also muffled more
   the further round behind it is (a cue that works on two speakers and headphones). Straight
   ahead, and for sounds the game does not place, nothing changes. */

#define COBJMACROS
#include <windows.h>
#include <xaudio2.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <intrin.h>
#include "ncport.h"

#define MX_GAMEV    24                                  /* the game's own number of voices */
#define MX_MAXV     127                                 /* the bounds are one signed byte */
#define MX_VOICES   g_nv
#define MX_PLAYBUF  ((BYTE **)(ULONG_PTR)0x5B2550)     /* the sound file record on each voice */
#define MX_STATE    ((DWORD *)(ULONG_PTR)0x5B24F0)     /* each voice's state: 1 start, 2 playing, 3 stop */
#define MX_VOLTAB   ((const LONG *)(ULONG_PTR)0x5A24F0) /* centibels for 0 .. 0x3FFF (SpuInit) */
#define MX_EFFVOL   (*(const DWORD *)(ULONG_PTR)0x4C030C) /* the options' effects volume */
/* a sound file record (INFO_FICHIER_SON, 0x114 bytes, table at 0x58E178): +0 its path
   "\WAV\name.WAV", +0x80 a second place, +0x100 the game's loaded sound (0: none), +0x108 1 =
   looping (the name starts with '_'), +0x10C / +0x110 volume and pan as the PC worked them out */

typedef struct {
    const BYTE *info;          /* the record it was read for */
    char name[64];             /* and the file's name then */
    BYTE *data;                /* 16-bit (or 8-bit) PCM */
    UINT32 bytes;
    WAVEFORMATEX fmt;
} MX_SOUND;

#define MX_SOUNDS 600
static MX_SOUND g_snd[MX_SOUNDS];
static int g_nsnd;

typedef struct {
    IXAudio2SourceVoice *src;
    WAVEFORMATEX fmt;          /* the format it was made for */
    const MX_SOUND *s;
    int loop, playing;
    LONG cb, pan;              /* DirectSound units: centibels and pan */
    WORD pitch;                /* the chip's pitch: 0x400 = 11025 Hz = the files' own rate */
    int pos;                   /* placed by the game from its owner's place (characters, objects) */
    float az;                  /* then: how far round from straight ahead, 0 (ahead) .. 180 degrees (behind) */
    float fq;                  /* the rear filter's last setting (0: none set yet) */
} MX_VOICE;

static int g_nv = MX_GAMEV;              /* voices in use: [sound] voices */
static MX_VOICE g_v[MX_MAXV];
static BYTE g_vtab[MX_MAXV * 0x14];      /* the game's voice records (Voice, 0x8F0F00), moved here */
static DWORD g_st[MX_MAXV];              /* each voice's state: 1 start, 2 playing, 3 stop; 0x10 volume changed */
static BYTE *g_pb[MX_MAXV];              /* the sound file record on each voice */
static int g_vol_idx = -1;               /* the voice GTSpuSetVoiceVolume is working on */
static int g_vtab_moved;                 /* the game uses g_vtab (the patch is in) */
static int g_test_first;                 /* test aid [sound] test_first=K: free voices looked for from K on */
static IXAudio2 *g_xa;
static IXAudio2MasteringVoice *g_master;
static UINT32 g_out_ch;
static DWORD g_out_mask;                 /* the speakers (SPEAKER_* bits), in channel order */
static int g_surround;                   /* [sound] surround=1: sounds behind on the rear speakers */
static int g_rearhz;                     /* [sound] rear_filter=Hz: sounds behind muffled (0 off) */
static int g_sp[8];                      /* channel of FL FR BL BR SL SR (-1: none) */
static int g_rings;                      /* 0 front only, 2 front + rear, 3 front + side + back (7.1) */
static int g_test_channels;              /* test aid [sound] test_channels=N: N output channels asked for */
static int g_test_where;                 /* test aid [sound] test_where=1: log where sounds are */
static DWORD g_where[2][3];              /* kind 0 / 1 sounds at the game's angle +0x400, beside, -0x400 */
static struct { const void *own; DWORD n[3]; long d; } g_wown[16];   /* test aid: the same by owner */
static char g_wavdir[MAX_PATH];
static int g_test_reduce;               /* test aid: [sound] test_reduce=N: the Reduce cheat's flag on from N s after start */
static DWORD g_t0;
static int g_state;                    /* 0 not started yet, 1 running, -1 failed: the game's own code */
typedef HRESULT (WINAPI *XA_CREATE)(IXAudio2 **, UINT32, XAUDIO2_PROCESSOR);
static XA_CREATE g_create;
static const char *g_dll;

/* the game's own two routines: their first five bytes (moved here by the patch), then the rest */
static __declspec(naked) void mx_orig_setattr(void)
{
    __asm {
        sub esp, 0x18
        xor edx, edx
        push 0x452805
        ret
    }
}
static __declspec(naked) void mx_orig_check(void)
{
    __asm {
        push ebx
        push esi
        push edi
        xor edi, edi
        push 0x452935
        ret
    }
}
static int mx_begin(void);
static DWORD g_starts, g_shared, g_pitched, g_missing, g_frames, g_stolen, g_steal_ret;
static int g_peak;

/* ---------------------------------------------------------------- the files */

static int mx_read_wav(const char *path, MX_SOUND *s)
{
    HANDLE h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD size, got, at;
    BYTE *f;
    int have_fmt = 0;

    if (h == INVALID_HANDLE_VALUE) return 0;
    size = GetFileSize(h, NULL);
    if (size < 44 || size > 64u << 20) { CloseHandle(h); return 0; }
    f = (BYTE *)HeapAlloc(GetProcessHeap(), 0, size);
    if (!f) { CloseHandle(h); return 0; }
    if (!ReadFile(h, f, size, &got, NULL) || got != size || memcmp(f, "RIFF", 4) || memcmp(f + 8, "WAVE", 4)) {
        CloseHandle(h); HeapFree(GetProcessHeap(), 0, f); return 0;
    }
    CloseHandle(h);
    for (at = 12; at + 8 <= size;) {
        DWORD len = *(DWORD *)(f + at + 4);
        if (len > size - at - 8) len = size - at - 8;
        if (!memcmp(f + at, "fmt ", 4) && len >= 16) {
            memcpy(&s->fmt, f + at + 8, 16);
            s->fmt.cbSize = 0;
            have_fmt = 1;
        } else if (!memcmp(f + at, "data", 4) && have_fmt) {
            if (s->fmt.wFormatTag != WAVE_FORMAT_PCM || (s->fmt.wBitsPerSample != 16 && s->fmt.wBitsPerSample != 8) ||
                s->fmt.nChannels < 1 || s->fmt.nChannels > 2 || !s->fmt.nSamplesPerSec)
                break;
            s->data = (BYTE *)HeapAlloc(GetProcessHeap(), 0, len ? len : 2);
            if (!s->data) break;
            memcpy(s->data, f + at + 8, len);
            s->bytes = len - len % s->fmt.nBlockAlign;
            HeapFree(GetProcessHeap(), 0, f);
            return s->bytes > 0;
        }
        at += 8 + len + (len & 1);
    }
    HeapFree(GetProcessHeap(), 0, f);
    return 0;
}

static const char *mx_base(const char *p)
{
    const char *b = p, *c;
    for (c = p; *c; c++) if (*c == '\\' || *c == '/') b = c + 1;
    return b;
}

/* the file for a record: read once, again when the record is reused for another file */
static const MX_SOUND *mx_sound(const BYTE *info)
{
    const char *name = mx_base((const char *)info);
    char path[MAX_PATH];
    MX_SOUND *s = NULL;
    int i;

    if (!name[0]) return NULL;
    for (i = 0; i < g_nsnd; i++)
        if (g_snd[i].info == info) {
            if (_stricmp(g_snd[i].name, name) == 0) return g_snd[i].data ? &g_snd[i] : NULL;
            s = &g_snd[i];
            break;
        }
    if (!s) {
        if (g_nsnd == MX_SOUNDS) return NULL;
        s = &g_snd[g_nsnd++];
    } else {
        int v;
        for (v = 0; v < MX_VOICES; v++)
            if (g_v[v].s == s) { IXAudio2SourceVoice_Stop(g_v[v].src, 0, 0); IXAudio2SourceVoice_FlushSourceBuffers(g_v[v].src); g_v[v].s = NULL; g_v[v].playing = 0; }
        if (s->data) HeapFree(GetProcessHeap(), 0, s->data);
    }
    ZeroMemory(s, sizeof *s);
    s->info = info;
    lstrcpynA(s->name, name, sizeof s->name);
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s%s", g_wavdir, name);
    if (!mx_read_wav(path, s)) {
        if (s->data) { HeapFree(GetProcessHeap(), 0, s->data); s->data = NULL; }
        if (g_missing++ < 8)
            ncp_log("sound_mixer: %s could not be read (the game's own copy is played by nobody now)", path);
        return NULL;
    }
    return s;
}

/* ---------------------------------------------------------------- voices */

static float mx_amp(LONG cb)            /* DirectSound centibels as amplitude */
{
    if (cb >= 0) return 1.0f;
    if (cb <= -10000) return 0.0f;
    return (float)pow(10.0, cb / 2000.0);
}

/* how much of a placed sound goes to each ring of speakers: w[0] front, w[1] the rear pair
   (5.1, quad) or the side pair (7.1), w[2] the back pair (7.1). Equal power between two
   neighbouring rings, so the loudness is the PC's at every angle; straight ahead to 30 degrees
   (where the front speakers stand) it is all front, exactly as before */
static void mx_rings(float az, float *w)
{
    const float h = 1.5707963f;
    float t;
    w[0] = 1.0f; w[1] = w[2] = 0.0f;
    if (g_rings == 2) {
        t = (az - 30.0f) / 80.0f;                           /* rear speakers at about 110 */
        if (t <= 0.0f) return;
        if (t > 1.0f) t = 1.0f;
        w[0] = cosf(t * h); w[1] = sinf(t * h);
    } else if (g_rings == 3) {
        if (az <= 30.0f) return;
        if (az <= 90.0f) { t = (az - 30.0f) / 60.0f; w[0] = cosf(t * h); w[1] = sinf(t * h); }
        else if (az <= 150.0f) { t = (az - 90.0f) / 60.0f; w[0] = 0.0f; w[1] = cosf(t * h); w[2] = sinf(t * h); }
        else { w[0] = 0.0f; w[2] = 1.0f; }
    }
}

static void mx_gains(MX_VOICE *v)
{
    float m[2 * 8], a = mx_amp(v->cb), l = a, r = a, w[3];
    UINT32 ch, out = g_out_ch < 8 ? g_out_ch : 8;
    int k, pl[3], pr[3];
    if (!v->src) return;
    /* DirectSound's pan: the other side is turned down by the pan's centibels */
    if (v->pan > 0) l *= mx_amp(-v->pan);
    else if (v->pan < 0) r *= mx_amp(v->pan);
    ch = v->fmt.nChannels;
    ZeroMemory(m, sizeof m);
    /* the front left and right speakers, as DirectSound's stereo buffers did; with [sound]
       surround=1 a sound the game placed round the side or behind moves on to the side and
       back speakers, its left / right balance still the PC's */
    w[0] = 1.0f; w[1] = w[2] = 0.0f;
    if (g_surround && g_rings && v->pos) mx_rings(v->az, w);
    pl[0] = g_sp[0]; pr[0] = g_sp[1];
    pl[1] = g_rings == 3 ? g_sp[4] : g_sp[2]; pr[1] = g_rings == 3 ? g_sp[5] : g_sp[3];
    pl[2] = g_sp[2]; pr[2] = g_sp[3];
    if (pl[0] < 0) { pl[0] = 0; pr[0] = out > 1 ? 1 : 0; }
    for (k = 0; k < 3; k++) {
        if (w[k] == 0.0f || pl[k] < 0 || pr[k] < 0) continue;
        if (ch == 1) { m[pl[k]] += l * w[k]; m[pr[k]] += r * w[k]; }
        else { m[pl[k] * 2] += l * w[k]; m[pr[k] * 2 + 1] += r * w[k]; }
    }
    if (out == 1) { m[0] = l; m[1] = 0.0f; }       /* one speaker: as before */
    if (g_test_where && v->pos && v->az > 45.0f) {
        static int logged;
        if (logged++ < 12) {
            char line[200];
            int n = sprintf_s(line, sizeof line, "sound_mixer: where: %s at %.0f degrees: speakers", v->s ? v->s->name : "?", v->az);
            for (k = 0; k < (int)out && n > 0 && n < 180; k++) n += sprintf_s(line + n, sizeof line - n, " %.2f", m[k * ch]);
            ncp_log("%s", line);
        }
    }
    IXAudio2SourceVoice_SetOutputMatrix(v->src, NULL, ch, out, m, XAUDIO2_COMMIT_NOW);
    /* [sound] rear_filter=Hz: from 90 degrees round to 150 a sound is muffled more and more, down
       to that cut-off behind (a cue that works on two speakers and headphones too) */
    if (g_rearhz) {
        XAUDIO2_FILTER_PARAMETERS f;
        float t = v->pos ? (v->az - 90.0f) / 60.0f : 0.0f, fc, rate;
        XAUDIO2_VOICE_DETAILS d;
        if (t < 0.0f) t = 0.0f;
        if (t > 1.0f) t = 1.0f;
        f.Type = LowPassFilter;
        f.OneOverQ = 1.0f;
        f.Frequency = XAUDIO2_MAX_FILTER_FREQUENCY;
        if (t > 0.0f) {
            IXAudio2MasteringVoice_GetVoiceDetails(g_master, &d);
            rate = (float)d.InputSampleRate;
            fc = expf(logf(8000.0f) + t * (logf((float)g_rearhz) - logf(8000.0f)));
            f.Frequency = 2.0f * sinf(3.14159265f * fc / rate);
            if (f.Frequency > XAUDIO2_MAX_FILTER_FREQUENCY) f.Frequency = XAUDIO2_MAX_FILTER_FREQUENCY;
        }
        if (f.Frequency != v->fq) {
            IXAudio2SourceVoice_SetFilterParameters(v->src, &f, XAUDIO2_COMMIT_NOW);
            v->fq = f.Frequency;
        }
    }
}

/* where the game puts a voice's sound, worked out the way GT_chgVolPerso (0x420E80) and
   GT_chgVolObj (0x421010) do: the angle from the camera (mapcamera 0x9270A0 x, 0x9270A4 z, its
   turn 0x9270AA) to the owner, by the game's own IAtan2 (0x410940). The game folds that angle
   into left / right only (a sound behind is heard as if in front); the fold is undone here.
   Characters (kind 0) stand at +0x27C / +0x284 (x, z, 24.8 fixed), objects (kind 1) at +0x18 /
   +0x1C; kind 1 with the sound's flags 6 and kind 2 are not placed by the game */
static int g_front = 1;                  /* the side of the fold that is ahead: the hero (0x927200, the camera's own
                                            target) is there in every sample, run snd l (CONFIRMED) */
static void mx_where(int i)
{
    const BYTE *rec = g_vtab + i * 0x14, *own = *(BYTE *const *)(rec + 4), *snd = *(BYTE *const *)rec;
    WORD kind = *(const WORD *)(rec + 0xE);
    int cx = *(const short *)(ULONG_PTR)0x9270A0, cz = *(const short *)(ULONG_PTR)0x9270A4;
    int yaw = *(const short *)(ULONG_PTR)0x9270AA, dx, dz, a, rel;
    MX_VOICE *v = &g_v[i];

    v->pos = 0;
    if (!own || !snd || kind > 1) return;
    if (kind == 1 && (*(const WORD *)(snd + 8) & 6) == 6) return;
    if (kind == 0) {
        dx = (*(const int *)(own + 0x27C) >> 8) - cx;
        dz = (*(const int *)(own + 0x284) >> 8) + cz;
    } else {
        dx = *(const short *)(own + 0x18) - cx;
        dz = *(const short *)(own + 0x1C) + cz;
    }
    a = (((int(__fastcall *)(int, int))(ULONG_PTR)0x410940)(dx, dz) + 0x400 - yaw) & 0xFFF;
    if (a >= 0x800) a -= 0x1000;          /* as the game: 0 right, +-0x800 left, +-0x400 ahead or behind */
    rel = a - g_front * 0x400;
    if (rel >= 0x800) rel -= 0x1000;
    if (rel < -0x800) rel += 0x1000;
    v->az = (float)(rel < 0 ? -rel : rel) * (180.0f / 2048.0f);
    v->pos = 1;
    if (g_test_where == 4) v->az = 180.0f;     /* test aid: every placed sound behind */
    if (g_test_where) {
        static int logged;
        int b = a > 0x200 && a < 0x600 ? 0 : a < -0x200 && a > -0x600 ? 2 : 1;
        g_where[kind][b]++;
        {
            int k;
            for (k = 0; k < 16 && g_wown[k].own && g_wown[k].own != own; k++) ;
            if (k < 16) {
                DWORD n = g_wown[k].n[0] + g_wown[k].n[1] + g_wown[k].n[2];
                g_wown[k].own = own; g_wown[k].n[b]++; g_wown[k].d = (long)sqrt((double)dx * dx + (double)dz * dz);
                if (g_test_where == 3 && n % 200 == 0)
                    ncp_log("sound_mixer: where: owner %p%s kind %d dx %d dz %d cam %d %d turn 0x%X angle 0x%X", own,
                            own == *(const BYTE *const *)(ULONG_PTR)0x927200 ? " (the hero)" : "", kind,
                            dx, dz, cx, cz, yaw & 0xFFF, a & 0xFFF);
            }
        }
        if ((g_test_where == 2 ? v->az > 100.0f : 1) && logged++ < 40)
            ncp_log("sound_mixer: where: voice %d kind %d owner %p dx %d dz %d angle 0x%X (game's fold %d) -> %.0f degrees "
                    "from ahead", i, kind, (const void *)own, dx, dz, a & 0xFFF, a < 0 ? -a : a, v->az);
    }
}

static float mx_ratio(WORD pitch)
{
    /* 0x400 is 11025 Hz on the chip, the files' own rate; 0x2E7 (8000 Hz) is what the game gives
       the sounds the PlayStation keeps at 8000 Hz, which the PC's files hold resampled to 11025
       (docs/formats/sound-banks.md): as recorded too; 0 (never set) as recorded */
    if (!pitch || pitch == 0x2E7) return 1.0f;
    return (float)pitch / 1024.0f;
}

static void mx_stop(MX_VOICE *v)
{
    if (v->src && v->playing) {
        IXAudio2SourceVoice_Stop(v->src, 0, 0);
        IXAudio2SourceVoice_FlushSourceBuffers(v->src);
    }
    v->playing = 0;
}

static void mx_start(int i, const BYTE *info)
{
    MX_VOICE *v = &g_v[i];
    const MX_SOUND *s = mx_sound(info);
    XAUDIO2_BUFFER b;
    int k;

    mx_stop(v);
    if (!s) return;
    if (v->src && memcmp(&v->fmt, &s->fmt, sizeof v->fmt) != 0) {
        IXAudio2SourceVoice_DestroyVoice(v->src);
        v->src = NULL;
    }
    if (!v->src) {
        if (FAILED(IXAudio2_CreateSourceVoice(g_xa, &v->src, &s->fmt, g_rearhz ? XAUDIO2_VOICE_USEFILTER : 0, 4.0f, NULL, NULL, NULL))) {
            v->src = NULL;
            return;
        }
        v->fmt = s->fmt;
        v->fq = 0.0f;
    }
    for (k = 0; k < MX_VOICES; k++)
        if (k != i && g_v[k].playing && g_v[k].s == s) { g_shared++; break; }
    ZeroMemory(&b, sizeof b);
    b.AudioBytes = s->bytes;
    b.pAudioData = s->data;
    b.Flags = XAUDIO2_END_OF_STREAM;
    v->loop = *(const DWORD *)(info + 0x108) != 0;
    if (v->loop) b.LoopCount = XAUDIO2_LOOP_INFINITE;
    if (FAILED(IXAudio2SourceVoice_SubmitSourceBuffer(v->src, &b, NULL))) return;
    IXAudio2SourceVoice_SetFrequencyRatio(v->src, mx_ratio(v->pitch), XAUDIO2_COMMIT_NOW);
    if (mx_ratio(v->pitch) != 1.0f) {
        static int logged;
        g_pitched++;
        if (logged++ < 12) {
            char line[160];
            sprintf_s(line, sizeof line, "sound_mixer: %s on voice %d at %.3f times its own speed (pitch 0x%X)",
                      s->name, i, mx_ratio(v->pitch), v->pitch);
            ncp_log("%s", line);
        }
    }
    mx_gains(v);
    IXAudio2SourceVoice_Start(v->src, 0, XAUDIO2_COMMIT_NOW);
    v->s = s;
    v->playing = 1;
    g_starts++;
}

/* ---------------------------------------------------------------- the game's routines */

/* the volume and pan of one voice from a chip settings record, as the PC works them out:
   a+8/+0xA volume left/right */
static void mx_volume(int i, const BYTE *a)
{
    BYTE *info = g_pb[i];
    DWORD r = (DWORD)(int)*(const short *)(a + 0xA), l = (DWORD)(int)*(const short *)(a + 8), mx, idx;
    int pan;
    if (!info || !*(const DWORD *)(info + 0x100)) return;
    if (r > 0x3FFF) r = 0x3FFF;
    if (l > 0x3FFF) l = 0x3FFF;
    mx = r > l ? r : l;
    pan = mx ? (int)(((double)r / mx - (double)l / mx) * 16384.0) : 0;
    if (pan > 0x3FFF) pan = 0x3FFF;
    pan /= 10;
    idx = (mx * MX_EFFVOL) >> 7;
    if (idx > 0x3FFF) idx = 0x3FFF;
    g_v[i].cb = MX_VOLTAB[idx];
    g_v[i].pan = pan;
    *(LONG *)(info + 0x10C) = g_v[i].cb;      /* as the PC keeps them, for anything reading */
    *(LONG *)(info + 0x110) = pan;
    g_st[i] |= 0x10;
}

/* SpuSetVoiceAttr (0x452800), __fastcall(SpuVoiceAttr *a): a+0 the voices (bits), +4 what is
   set (1/2 volume left/right, 0x10 pitch, 0x80 the sample), +8/+0xA volume left/right, +0x14
   pitch, +0x1C the sample (here: the file record). Nothing in the game calls it any more with
   the mixer on (both callers come to the routines below); kept for safety */
void __fastcall ncp_mx_setattr(const BYTE *a)
{
    DWORD voices = *(const DWORD *)a, mask = *(const DWORD *)(a + 4);
    int i;

    if (g_state == 0) mx_begin();
    if (g_state < 0) { ((void(__fastcall *)(const BYTE *))(void *)mx_orig_setattr)(a); return; }
    for (i = 0; i < MX_GAMEV; i++) {
        if (!((voices >> i) & 1)) continue;
        if (mask & 0x80) { g_pb[i] = *(BYTE *const *)(a + 0x1C); MX_PLAYBUF[i] = g_pb[i]; }
        if (mask & 0x10) g_v[i].pitch = *(const WORD *)(a + 0x14);
        if (mask & 1) mx_volume(i, a);
    }
}

/* the game's routines, from their first bytes on (moved here by the patch) */
static __declspec(naked) void mx_orig_voiceattr(void)
{
    __asm {
        sub esp, 0x44
        mov word ptr [esp], dx
        push 0x420A28
        ret
    }
}
static __declspec(naked) void mx_orig_gtsetkey(void)
{
    __asm {
        push esi
        push edi
        mov esi, edx
        mov edi, ecx
        push 0x420A96
        ret
    }
}
static __declspec(naked) void mx_orig_spusetkey(void)
{
    __asm {
        push ebx
        push esi
        mov esi, ecx
        push edi
        push 0x452A25
        ret
    }
}

/* GT_SetVoiceAttr (0x420A20), __fastcall(voice record, voice): a new sound on a voice, its pitch.
   The game sets the sample and the pitch (attr 0xFF90) */
void __fastcall ncp_mx_voiceattr(BYTE *rec, int voice)
{
    int i = (short)voice;
    if (g_state == 0) mx_begin();
    if (g_state < 0) { ((void(__fastcall *)(BYTE *, int))(void *)mx_orig_voiceattr)(rec, voice); return; }
    if (i < 0 || i >= g_nv) return;
    g_pb[i] = **(BYTE ***)rec;               /* the voice's sound: its file record */
    if (i < MX_GAMEV) MX_PLAYBUF[i] = g_pb[i];   /* where the game's SpuInit / SpuQuit look */
    g_v[i].pitch = *(const WORD *)(rec + 0xA);
    g_v[i].pos = 0;
}

/* GTSetKey (0x420A90), __fastcall(voice record, 1 on / 0 off, voice on the stack) */
void __fastcall ncp_mx_gtsetkey(BYTE *rec, int on, int voice)
{
    int i = (short)voice;
    if (g_state == 0) mx_begin();
    if (g_state < 0) { ((void(__fastcall *)(BYTE *, int, int))(void *)mx_orig_gtsetkey)(rec, on, voice); return; }
    if ((DWORD)(ULONG_PTR)_ReturnAddress() == g_steal_ret) g_stolen++;   /* GT_FindFreeVoices: all busy */
    if (i >= 0 && i < g_nv && g_pb[i]) g_st[i] = on == 1 ? 1 : 3;
    *(WORD *)(rec + 0xC) = (WORD)on;
}

/* SpuSetKey (0x452A20), __fastcall(1 on / 0 off, voices as bits): only "all off" (0xFFFFFF) is
   left calling it, from the menus and the films */
void __fastcall ncp_mx_spusetkey(int on, DWORD voices)
{
    int i;
    if (g_state == 0) mx_begin();
    if (g_state < 0) { ((void(__fastcall *)(int, DWORD))(void *)mx_orig_spusetkey)(on, voices); return; }
    for (i = 0; i < g_nv; i++)
        if ((voices == 0xFFFFFF || (i < 32 && ((voices >> i) & 1))) && g_pb[i])
            g_st[i] = on == 1 ? 1 : 3;
}

/* SpuGetKeyStatus as UpdateVoice (0x421197) asks it, by the voice's number: 1 starting or playing */
DWORD __fastcall ncp_mx_keystatus(int voice)
{
    int i = (short)voice;
    DWORD s;
    if (g_state < 0) return ((DWORD(__fastcall *)(DWORD))(ULONG_PTR)0x452A70)(1u << (i & 31));
    if (i < 0 || i >= g_nv || !g_pb[i]) return 0;
    s = g_st[i] & 0xF;
    return s == 2 ? 1 : s == 1;
}

/* GTSpuSetVoiceVolume (0x420D30): its first bytes, the voice kept (ecx) */
__declspec(naked) void ncp_mx_volentry(void)
{
    __asm {
        mov g_vol_idx, ecx
        sub esp, 0x40
        push ebx
        push ebp
        push 0x420D35
        ret
    }
}

/* ... and its chip call (0x420DE3): the volume of the voice kept above */
void __fastcall ncp_mx_setvol(const BYTE *a)
{
    int i = (short)g_vol_idx;
    g_vol_idx = -1;
    if (g_state == 0) mx_begin();
    if (g_state < 0) { ((void(__fastcall *)(const BYTE *))(void *)mx_orig_setattr)(a); return; }
    if (i >= 0 && i < g_nv) {
        if (g_surround || g_rearhz || g_test_where) mx_where(i);
        mx_volume(i, a);
    }
}

/* SpuInit / SpuQuit: every voice silent and empty */
void __cdecl ncp_mx_reset(void)
{
    int i;
    for (i = 0; i < MX_MAXV; i++) { mx_stop(&g_v[i]); g_st[i] = 0; g_pb[i] = NULL; }
}
__declspec(naked) void ncp_mx_spuinit(void)
{
    __asm {
        call ncp_mx_reset
        sub esp, 8
        push ebx
        push esi
        push 0x4526A5
        ret
    }
}
__declspec(naked) void ncp_mx_spuquit(void)
{
    __asm {
        call ncp_mx_reset
        push esi
        push edi
        xor edi, edi
        xor esi, esi
        push 0x452756
        ret
    }
}

/* CheckSound (0x452930), once a frame: start, watch and stop each voice by its state */
void __fastcall ncp_mx_check(void)
{
    int i, used = 0;
    if (g_state == 0) mx_begin();
    if (g_state < 0) { ((void(__fastcall *)(void))(void *)mx_orig_check)(); return; }
    g_frames++;
    if (g_test_reduce && GetTickCount() - g_t0 > (DWORD)g_test_reduce * 1000 && *(DWORD **)(ULONG_PTR)0x4C00D0)
        (*(DWORD **)(ULONG_PTR)0x4C00D0)[0] |= 0x20000;
    for (i = 0; i < g_nv; i++) {
        MX_VOICE *v = &g_v[i];
        DWORD st = g_st[i];
        BYTE *info = g_pb[i];
        if (*(const WORD *)(g_vtab + i * 0x14 + 0xC)) used++;    /* in use for the game (VoiceOn) */
        if (!st || !info) {
            mx_stop(v);                      /* SpuInit, SpuQuit, or the end of a sound */
            continue;
        }
        if (!*(const DWORD *)(info + 0x100))
            continue;
        if (st & 0x10) {
            g_st[i] = st &= ~0x10u;
            mx_gains(v);
        }
        if (st == 1) {
            mx_start(i, info);
            g_st[i] = 2;
        } else if (st == 2) {
            if (!v->loop) {
                XAUDIO2_VOICE_STATE vs;
                if (!v->playing || !v->src) g_st[i] = 0;
                else {
                    IXAudio2SourceVoice_GetState(v->src, &vs, XAUDIO2_VOICE_NOSAMPLESPLAYED);
                    if (!vs.BuffersQueued) { v->playing = 0; g_st[i] = 0; }
                }
            }
        } else if (st == 3) {
            mx_stop(v);
            g_st[i] = 0;
        }
    }
    if (used > g_peak) g_peak = used;
    if (g_frames % 1800 == 0) {
        int busy = 0;
        for (i = 0; i < g_nv; i++) busy += g_v[i].playing;
        ncp_log("sound_mixer: the last 1800 frames: %lu sounds started, %lu while the same file played on another "
                "voice (cut off before), %lu at a pitch of their own (played as recorded before); %d voices busy now, "
                "at most %d of %d in use, %lu cut off because all were busy",
                g_starts, g_shared, g_pitched, busy, g_peak, g_nv, g_stolen);
        if (g_test_where)
            ncp_log("sound_mixer: where (game's angle +0x400 / side / -0x400): characters %lu / %lu / %lu, "
                    "objects %lu / %lu / %lu", g_where[0][0], g_where[0][1], g_where[0][2],
                    g_where[1][0], g_where[1][1], g_where[1][2]);
        if (g_test_where) {
            int k;
            for (k = 0; k < 16 && g_wown[k].own; k++)
                ncp_log("sound_mixer: where: owner %p: %lu / %lu / %lu, last %ld away", g_wown[k].own,
                        g_wown[k].n[0], g_wown[k].n[1], g_wown[k].n[2], g_wown[k].d);
        }
        ZeroMemory(g_where, sizeof g_where);
        ZeroMemory(g_wown, sizeof g_wown);
        g_starts = g_shared = g_pitched = g_stolen = 0;
        g_peak = 0;
    }
}

/* test aid only ([sound] test_first=K): GT_FindFreeVoices (0x420930) as the game does it, but
   from voice K on, so that the voices past 24 and past 32 are used and "all busy" comes soon */
int __cdecl ncp_mx_testfree(void)
{
    int i;
    for (i = g_test_first; i < g_nv; i++)
        if (!*(const WORD *)(g_vtab + i * 0x14 + 0xC)) return i;
    g_stolen++;
    ((void(__fastcall *)(BYTE *, int, int))(ULONG_PTR)0x420A90)(g_vtab + (g_nv - 1) * 0x14, 0, g_nv - 1);
    return g_nv - 1;
}

/* ---------------------------------------------------------------- the patch */

static int mx_put(DWORD at, const BYTE *expect, const BYTE *repl, int len)
{
    BYTE *p = (BYTE *)(ULONG_PTR)at;
    DWORD protect;
    if (expect && memcmp(p, expect, (size_t)len) != 0) {
        ncp_log("  sound_mixer: %08lX is not what the patch expects: not changed", at);
        return 0;
    }
    if (!VirtualProtect(p, (SIZE_T)len, PAGE_EXECUTE_READWRITE, &protect)) return 0;
    memcpy(p, repl, (size_t)len);
    VirtualProtect(p, (SIZE_T)len, protect, &protect);
    FlushInstructionCache(GetCurrentProcess(), p, (SIZE_T)len);
    return 1;
}

static void mx_rel(BYTE *b, DWORD at, BYTE op, const void *target)
{
    b[0] = op;
    *(LONG *)(b + 1) = (LONG)((ULONG_PTR)target - ((ULONG_PTR)at + 5));
}

/* the fields of the sound module that hold the voice table's address or its size */
enum { R_TAB, R_END, R_LAST, R_N, R_N1 };     /* table + k, its end + k, the last record, N, N - 1 */
typedef struct { DWORD at; BYTE len, field, size, kind, k; BYTE old[9]; } MX_FIELD;
static const MX_FIELD mx_fields[] = {
    {0x4208DF, 5, 1, 4, R_TAB, 0xC,  {0xB8, 0x0C, 0x0F, 0x8F, 0x00}},                     /* clear_all_sfx */
    {0x4208EC, 5, 1, 4, R_END, 0xC,  {0x3D, 0xEC, 0x10, 0x8F, 0x00}},
    {0x420918, 8, 4, 4, R_TAB, 0xC,  {0x66, 0x39, 0x0C, 0x85, 0x0C, 0x0F, 0x8F, 0x00}},   /* VoiceOn */
    {0x420940, 3, 2, 1, R_N,   0,    {0x83, 0xFE, 0x18}},                                 /* GT_FindFreeVoices */
    {0x420945, 2, 1, 1, R_N1,  0,    {0x6A, 0x17}},
    {0x420949, 5, 1, 4, R_LAST, 0,   {0xB9, 0xCC, 0x10, 0x8F, 0x00}},
    {0x420953, 5, 1, 4, R_N1,  0,    {0xB8, 0x17, 0x00, 0x00, 0x00}},
    {0x420AE1, 5, 1, 4, R_TAB, 0,    {0xBE, 0x00, 0x0F, 0x8F, 0x00}},                     /* GT_StopVoiceLoopSound */
    {0x420B15, 6, 2, 4, R_END, 0,    {0x81, 0xFE, 0xE0, 0x10, 0x8F, 0x00}},
    {0x420BDE, 7, 3, 4, R_TAB, 0,    {0x8B, 0x04, 0x8D, 0x00, 0x0F, 0x8F, 0x00}},         /* GT_IsAlreadyLoopSound */
    {0x420BE7, 7, 3, 4, R_TAB, 0,    {0x8D, 0x0C, 0x8D, 0x00, 0x0F, 0x8F, 0x00}},
    {0x420BFB, 4, 3, 1, R_N,   0,    {0x66, 0x83, 0xFE, 0x18}},
    {0x420CD4, 7, 3, 4, R_TAB, 0,    {0x8D, 0x34, 0x8D, 0x00, 0x0F, 0x8F, 0x00}},         /* GT_KeyOn */
    {0x421160, 7, 3, 4, R_TAB, 0xC,  {0x66, 0x8B, 0x86, 0x0C, 0x0F, 0x8F, 0x00}},         /* UpdateVoice */
    {0x421177, 6, 2, 4, R_TAB, 0,    {0x8D, 0x8E, 0x00, 0x0F, 0x8F, 0x00}},
    {0x4211AA, 6, 2, 4, R_TAB, 0x10, {0x8B, 0x96, 0x10, 0x0F, 0x8F, 0x00}},
    {0x4211B9, 6, 2, 4, R_TAB, 0,    {0x8B, 0x96, 0x00, 0x0F, 0x8F, 0x00}},
    {0x4211BF, 6, 2, 4, R_TAB, 0,    {0x8D, 0x8E, 0x00, 0x0F, 0x8F, 0x00}},
    {0x4211EB, 9, 3, 4, R_TAB, 0xC,  {0x66, 0xC7, 0x86, 0x0C, 0x0F, 0x8F, 0x00, 0x00, 0x00}},
    {0x421238, 7, 3, 4, R_TAB, 0,    {0x8B, 0x0C, 0x85, 0x00, 0x0F, 0x8F, 0x00}},         /* GT_SoundEngine_Mute_Loop */
    {0x421245, 4, 3, 1, R_N,   0,    {0x66, 0x83, 0xFE, 0x18}},
    {0x421268, 6, 2, 4, R_TAB, 0,    {0x8D, 0x88, 0x00, 0x0F, 0x8F, 0x00}},
    {0x42126E, 9, 3, 4, R_TAB, 0xC,  {0x66, 0xC7, 0x80, 0x0C, 0x0F, 0x8F, 0x00, 0x00, 0x00}},
    {0x421296, 5, 1, 4, R_TAB, 0,    {0xBF, 0x00, 0x0F, 0x8F, 0x00}},                     /* GT_SoundEngine */
    {0x4212D9, 4, 3, 1, R_N,   0,    {0x66, 0x83, 0xFE, 0x18}},
};
#define MX_NFIELDS (int)(sizeof mx_fields / sizeof mx_fields[0])

/* write the fields for n voices (check = compare with the game's own bytes first) */
static int mx_fields_put(int n, int check)
{
    DWORD t = (DWORD)(ULONG_PTR)g_vtab;
    int f;
    for (f = 0; f < MX_NFIELDS; f++) {
        const MX_FIELD *m = &mx_fields[f];
        BYTE b[9];
        DWORD v = m->kind == R_TAB ? t + m->k : m->kind == R_END ? t + (DWORD)n * 0x14 + m->k :
                  m->kind == R_LAST ? t + (DWORD)(n - 1) * 0x14 : m->kind == R_N ? (DWORD)n : (DWORD)(n - 1);
        memcpy(b, m->old, m->len);
        if (m->size == 1) b[m->field] = (BYTE)v;
        else memcpy(b + m->field, &v, 4);
        if (!mx_put(m->at, check ? m->old : NULL, b, m->len)) return 0;
    }
    return 1;
}

/* all the patch's changes, checked first and written only if every one is as expected */
int ncp_mx_patch(void)
{
    static const BYTE e_voiceattr[8] = {0x83, 0xEC, 0x44, 0x66, 0x89, 0x54, 0x24, 0x00};
    static const BYTE e_gtsetkey[6] = {0x56, 0x57, 0x8B, 0xF2, 0x8B, 0xF9};
    static const BYTE e_spusetkey[5] = {0x53, 0x56, 0x8B, 0xF1, 0x57};
    static const BYTE e_status[14] = {0xBA, 0x01, 0x00, 0x00, 0x00, 0xD3, 0xE2, 0x8B, 0xCA, 0xE8, 0xD4, 0x18, 0x03, 0x00};
    static const BYTE e_volentry[5] = {0x83, 0xEC, 0x40, 0x53, 0x55};
    static const BYTE e_volcall[5] = {0xE8, 0x18, 0x1A, 0x03, 0x00};
    static const BYTE e_init[5] = {0x83, 0xEC, 0x08, 0x53, 0x56};
    static const BYTE e_quit[6] = {0x56, 0x57, 0x33, 0xFF, 0x33, 0xF6};
    static const BYTE e_attr[5] = {0x83, 0xEC, 0x18, 0x33, 0xD2};
    static const BYTE e_check[5] = {0x53, 0x56, 0x57, 0x33, 0xFF};
    static const struct { DWORD at; const BYTE *e; int len; } chk[] = {
        {0x420A20, e_voiceattr, 8}, {0x420A90, e_gtsetkey, 6}, {0x452A20, e_spusetkey, 5},
        {0x42118E, e_status, 14}, {0x420D30, e_volentry, 5}, {0x420DE3, e_volcall, 5},
        {0x4526A0, e_init, 5}, {0x452750, e_quit, 6}, {0x452800, e_attr, 5}, {0x452930, e_check, 5},
    };
    BYTE b[14];
    int f, n;

    for (f = 0; f < (int)(sizeof chk / sizeof chk[0]); f++)
        if (memcmp((void *)(ULONG_PTR)chk[f].at, chk[f].e, (size_t)chk[f].len) != 0) {
            ncp_log("  sound_mixer: %08lX is not what the patch expects: not changed", chk[f].at);
            return 0;
        }
    for (f = 0; f < MX_NFIELDS; f++)
        if (memcmp((void *)(ULONG_PTR)mx_fields[f].at, mx_fields[f].old, mx_fields[f].len) != 0) {
            ncp_log("  sound_mixer: %08lX is not what the patch expects: not changed", mx_fields[f].at);
            return 0;
        }
    n = (int)GetPrivateProfileIntA("sound", "voices", 64, ncp_ini);
    if (n < MX_GAMEV) n = MX_GAMEV;
    if (n > MX_MAXV) n = MX_MAXV;
    g_nv = n;
    g_steal_ret = 0x420953;                     /* GT_FindFreeVoices, after cutting the last voice off */
    memcpy(g_vtab, (void *)(ULONG_PTR)0x8F0F00, MX_GAMEV * 0x14);

#define JMP(at, len, fn) (memset(b, 0x90, sizeof b), mx_rel(b, at, 0xE9, (const void *)(ULONG_PTR)(fn)), mx_put(at, NULL, b, len))
    mx_rel(b, 0x420DE3, 0xE8, (const void *)(ULONG_PTR)ncp_mx_setvol);
    if (!mx_put(0x420DE3, NULL, b, 5)) return 0;
    memset(b, 0x90, sizeof b);
    mx_rel(b + 9, 0x421197, 0xE8, (const void *)(ULONG_PTR)ncp_mx_keystatus);
    if (!mx_put(0x42118E, NULL, b, 14)) return 0;
    if (!JMP(0x420A20, 8, ncp_mx_voiceattr) || !JMP(0x420A90, 6, ncp_mx_gtsetkey) ||
        !JMP(0x452A20, 5, ncp_mx_spusetkey) || !JMP(0x420D30, 5, ncp_mx_volentry) ||
        !JMP(0x4526A0, 5, ncp_mx_spuinit) || !JMP(0x452750, 6, ncp_mx_spuquit) ||
        !JMP(0x452800, 5, ncp_mx_setattr) || !JMP(0x452930, 5, ncp_mx_check))
        return 0;
#undef JMP
    if (!mx_fields_put(n, 0)) return 0;
    g_vtab_moved = 1;
    g_test_first = (int)GetPrivateProfileIntA("sound", "test_first", 0, ncp_ini);
    if (g_test_first > 0 && g_test_first < n) {
        static const BYTE e_find[5] = {0x56, 0x33, 0xF6, 0x8B, 0xCE};
        memset(b, 0x90, sizeof b);
        mx_rel(b, 0x420930, 0xE9, (const void *)(ULONG_PTR)ncp_mx_testfree);
        if (mx_put(0x420930, e_find, b, 5))
            ncp_log("  sound_mixer: test aid [sound] test_first: free voices looked for from voice %d on", g_test_first);
    } else g_test_first = 0;
    ncp_log("  sound_mixer: %d voices (the game's own 24 at 0x8F0F00 moved to %p; %d fields of its sound "
            "module changed); [sound] voices=24 keeps the original number", n, (void *)g_vtab, MX_NFIELDS);
    return 1;
}

/* ---------------------------------------------------------------- quick load (qsave.c) */

/* the voice table the game uses now: ours with the patch in, else its own at 0x8F0F00 */
BYTE *ncp_mx_voices(int *count)
{
    if (g_vtab_moved) { *count = g_nv; return g_vtab; }      /* also after a fallback: 24 of them */
    *count = MX_GAMEV;
    return (BYTE *)(ULONG_PTR)0x8F0F00;
}

/* after a quick load the voice records are the save's: every voice playing now stops; a
   looping sound the save had on starts again (fires, machines: the game starts those once),
   other sounds the save had on are dropped (their voice free) */
void ncp_mx_after_load(void)
{
    int i, n, again = 0;
    BYTE *vt = ncp_mx_voices(&n);
    for (i = 0; i < n; i++) {
        BYTE *rec = vt + i * 0x14, *snd = *(BYTE **)rec, *info = snd ? *(BYTE **)snd : NULL;
        int on = *(WORD *)(rec + 0xC) != 0, loop = on && info && *(const DWORD *)(info + 0x108);
        if (g_state > 0) {
            mx_stop(&g_v[i]);
            g_st[i] = 0;
            if (loop) { g_pb[i] = info; g_st[i] = 1; again++; }
            else g_pb[i] = info;
        } else if (i < MX_GAMEV) {
            /* the game's own chip: 1 start, 3 stop */
            if (MX_PLAYBUF[i]) MX_STATE[i] = loop ? 1 : 3;
            if (loop) again++;
        }
        if (on && !loop) *(WORD *)(rec + 0xC) = 0;
    }
    ncp_log("sound: after the quick load %d looping sound%s started again, the rest stopped", again, again == 1 ? "" : "s");
}

/* ---------------------------------------------------------------- start */

/* at the patch: is XAudio2 there at all */
/* Port Options' Sound row (Modern <-> Surround): read at every voice update, so it counts at once */
void ncp_mx_set_surround(int on) { g_surround = on != 0; }

int ncp_mx_start(void)
{
    static const char *const dll[] = {"xaudio2_9.dll", "xaudio2_9redist.dll", "xaudio2_8.dll"};
    HMODULE m;
    char *slash;
    int i;

    for (i = 0; i < 3 && !g_create; i++)
        if ((m = LoadLibraryA(dll[i])) != NULL) {
            g_create = (XA_CREATE)(void (*)(void))GetProcAddress(m, "XAudio2Create");
            g_dll = dll[i];
        }
    if (!g_create) {
        ncp_log("  sound_mixer: no XAudio2 (xaudio2_9.dll / xaudio2_8.dll) on this system: the game's own sound kept");
        return 0;
    }
    GetModuleFileNameA(NULL, g_wavdir, MAX_PATH);
    slash = strrchr(g_wavdir, '\\');
    if (slash) slash[1] = 0;
    lstrcatA(g_wavdir, "WAV\\");
    ncp_log("  sound_mixer: XAudio2 found (%s); it starts at the game's first sound call", g_dll);
    g_test_reduce = (int)GetPrivateProfileIntA("sound", "test_reduce", 0, ncp_ini);
    if (g_test_reduce)
        ncp_log("  sound_mixer: test aid [sound] test_reduce: the Reduce cheat's flag kept on from %d s on "
                "(not at a level's start: the game's own Reduce code then crashes in load_ffcd_file, run \"snd c\")",
                g_test_reduce);
    g_t0 = GetTickCount();
    g_surround = (int)GetPrivateProfileIntA("sound", "surround", 0, ncp_ini) != 0;
    g_rearhz = (int)GetPrivateProfileIntA("sound", "rear_filter", 0, ncp_ini);
    if (g_rearhz && g_rearhz < 500) g_rearhz = 500;
    if (g_rearhz > 8000) g_rearhz = 0;
    g_test_where = (int)GetPrivateProfileIntA("sound", "test_where", 0, ncp_ini);
    g_test_channels = (int)GetPrivateProfileIntA("sound", "test_channels", 0, ncp_ini);
    if (g_surround || g_rearhz)
        ncp_log("  sound_mixer: [sound] surround=%d rear_filter=%d (sounds the game placed round the side or behind)",
                g_surround, g_rearhz);
    return 1;
}

/* the output's speakers: which channel is which, and the rings of mx_rings */
static void mx_speakers(void)
{
    static const DWORD bit[6] = {SPEAKER_FRONT_LEFT, SPEAKER_FRONT_RIGHT, SPEAKER_BACK_LEFT,
                                 SPEAKER_BACK_RIGHT, SPEAKER_SIDE_LEFT, SPEAKER_SIDE_RIGHT};
    int k, c;
    DWORD b;
    g_out_mask = 0;
    IXAudio2MasteringVoice_GetChannelMask(g_master, &g_out_mask);
    if (!g_out_mask && g_out_ch == 2) g_out_mask = SPEAKER_FRONT_LEFT | SPEAKER_FRONT_RIGHT;
    if (g_test_channels) {                  /* test aid: the device's own mask may not fit the number asked for */
        DWORD b2, n = 0;
        for (b2 = g_out_mask; b2; b2 &= b2 - 1) n++;
        if (n != g_out_ch)
            g_out_mask = g_out_ch == 4 ? 0x33 : g_out_ch == 6 ? 0x3F
                       : g_out_ch == 8 ? 0x63F : g_out_mask;     /* quad, 5.1, 7.1 */
    }
    for (k = 0; k < 6; k++) {
        g_sp[k] = -1;
        if (!(g_out_mask & bit[k])) continue;
        for (c = 0, b = 1; b < bit[k]; b <<= 1)       /* the channels come in the bits' order */
            if (g_out_mask & b) c++;
        if (c < 8) g_sp[k] = c;
    }
    g_rings = 0;
    if (g_sp[0] >= 0 && g_sp[1] >= 0) {
        int back = g_sp[2] >= 0 && g_sp[3] >= 0, side = g_sp[4] >= 0 && g_sp[5] >= 0;
        if (back && side) g_rings = 3;
        else if (back) g_rings = 2;
        else if (side) { g_rings = 2; g_sp[2] = g_sp[4]; g_sp[3] = g_sp[5]; }   /* 5.1 with side speakers */
    }
    if (g_surround)
        ncp_log("sound_mixer: speakers 0x%lX: %s", (unsigned long)g_out_mask,
                g_rings == 3 ? "front, side and back pairs: sounds round the side and behind go there"
                : g_rings == 2 ? "front and rear pairs: sounds round the side and behind go to the rear"
                : "no rear speakers: [sound] surround changes nothing here (rear_filter still works)");
}

/* at the first sound call, on the game's thread: XAudio2 finds the sound device through COM */
static int mx_begin(void)
{
    XAUDIO2_VOICE_DETAILS d;
    HRESULT hr, co;

    co = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    hr = g_create(&g_xa, 0, XAUDIO2_DEFAULT_PROCESSOR);
    if (SUCCEEDED(hr))
        hr = IXAudio2_CreateMasteringVoice(g_xa, &g_master,
                                           g_test_channels > 0 ? (UINT32)g_test_channels : XAUDIO2_DEFAULT_CHANNELS, XAUDIO2_DEFAULT_SAMPLERATE, 0,
                                           NULL, NULL, AudioCategory_GameEffects);
    if (FAILED(hr)) {
        ncp_log("sound_mixer: XAudio2 could not start (0x%08lX, COM 0x%08lX): the game's own sound from now on",
                (unsigned long)hr, (unsigned long)co);
        if (g_xa) { IXAudio2_Release(g_xa); g_xa = NULL; }
        g_state = -1;
        g_nv = MX_GAMEV;
        mx_fields_put(MX_GAMEV, 0);            /* the game's own 24 voices, its own chip code */
        return 0;
    }
    IXAudio2MasteringVoice_GetVoiceDetails(g_master, &d);
    g_out_ch = d.InputChannels;
    mx_speakers();
    ncp_log("sound_mixer: XAudio2 running, %lu output channels at %lu Hz; files from %s",
            (unsigned long)d.InputChannels, (unsigned long)d.InputSampleRate, g_wavdir);
    g_state = 1;
    return 1;
}
