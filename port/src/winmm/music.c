/* music.c: the game's CD music, played from files (docs/PROXY.md, "music").

   NC.EXE plays its music from the audio tracks of its CD, through MCI's "cdaudio" device: text
   commands sent with mciSendStringA (docs/engine/cd-music.md). With no CD in a drive that device
   cannot open, and the game switches its music off. This part of the DLL answers the commands for
   "cdaudio" itself and plays the tracks from WAV files instead, kept in a folder next to the DLL:
   MUSIC\track02.wav, track03.wav, ... (tools/port/test_install.py music puts them there).

   The disc it acts as
     Track 1 is the data track, as long as the PC CD's: 82,921 sectors of 1/75 s, with the gap
     after it. Then come the audio tracks, one per file, from track02.wav up to the first number
     without a usable file, back to back. Times are in milliseconds, counted as MCI does from 2 s
     before track 1. A track is as long as its file, rounded down to a millisecond. Every file must
     be 16-bit PCM, with the channels and sample rate of track02.
     Compressed files (Phase 6): where trackNN.wav is missing, trackNN.flac, .mp3, .m4a or .wma is
     used instead, decoded while it plays by Windows' own Media Foundation (mfplat.dll,
     mfreadwrite.dll; no decoder of ours), to 16-bit PCM. Its length comes from the file's stated
     duration. Media Foundation calls run on threads of ours that have COM set up: the scan in a
     short-lived thread, the decoding in the player thread (a play that starts on a compressed
     track wakes that thread instead of reading on the game's).

   The commands it answers (NC.EXE uses the first eight lines; docs/engine/cd-music.md)
     open cdaudio [shareable] [alias <name>]           answer: the device number, "1"
     set cdaudio time format milliseconds|ms
     status cdaudio length track <n>                   answer: the track's length
     status cdaudio position track <n>                 answer: where the track starts
     play cdaudio [from <ms>] [to <ms>]
     pause cdaudio         (the place is kept)
     stop cdaudio
     close cdaudio
     status cdaudio mode | position | length | number of tracks | current track |
                    type track <n> | media present | ready | time format | start position
     resume cdaudio        (goes on from the place where it paused)
     seek cdaudio to <ms>|start|end
     setaudio cdaudio volume to <0-1000>
     set cdaudio door open|closed, set cdaudio audio all on|off   (accepted, no effect)
     info cdaudio product
   "wait" and "notify" are accepted on every command, as MCI's own devices accept them. Every
   other command, and every command for another device, goes on to the real MCI unchanged. With no
   usable track02.wav the "open" goes on too, so a real CD drive works as before.

   Playing
     A thread of ours reads the file and hands the samples to Windows' waveOut in four buffers of
     4,096 sample frames (about 93 ms each at 44.1 kHz). The volume is [music] volume of
     ncport.ini (0-100 %) times the one set with "setaudio" (which the game never sends). A play
     runs on from one track into the next, as on a CD, until its end point. "notify" posts
     MM_MCINOTIFY to the given window, following Microsoft's description of MCI: successful when
     the play has ended; aborted when a play, stop, seek or close ends it first; superseded when
     another command with "notify" comes while the play is still going (the device keeps one
     notification at a time). NC.EXE never asks for notification.

   The game's thread and ours share the state below; every access holds g_lock. The game's thread
   waits for ours only in "close", and never while it holds the lock. Our thread holds a reference
   to this DLL, so the DLL stays loaded until the thread has ended. */
#define _CRT_SECURE_NO_WARNINGS
#include "ncport.h"
#define COBJMACROS
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FIRST_AUDIO   2              /* track 1 is the data track */
#define MAX_TRACK     99             /* the most tracks a CD can have */
#define DATA_SECTORS  82921ul        /* the PC CD's track 1 with the gap after it, in 1/75 s */
#define LEAD_IN_MS    2000ul         /* MCI counts disc time from 2 s before track 1 */
#define BUFFERS       4
#define BUFFER_FRAMES 4096ul         /* sample frames per buffer: about 93 ms at 44.1 kHz */
#define DEVICE_ID     1              /* what "open" answers, and what notifications carry */
#define MAX_WORDS     16
#define WORD_SIZE     64

typedef struct {
    char path[MAX_PATH + 16];
    DWORD data_at;                   /* file offset of the first sample frame */
    DWORD frames;                    /* sample frames in the file */
    DWORD start_ms, length_ms;       /* where the track lies on the disc we act as */
    int mf;                          /* a compressed file, decoded by Media Foundation */
} TRACK;

/* waveOut, from the system's winmm.dll (this DLL does not link against winmm.lib) */
typedef MMRESULT (WINAPI *WO_OPEN)(LPHWAVEOUT, UINT, LPCWAVEFORMATEX, DWORD_PTR, DWORD_PTR, DWORD);
typedef MMRESULT (WINAPI *WO_HANDLE)(HWAVEOUT);
typedef MMRESULT (WINAPI *WO_HEADER)(HWAVEOUT, LPWAVEHDR, UINT);
typedef MMRESULT (WINAPI *WO_POSITION)(HWAVEOUT, LPMMTIME, UINT);
static WO_OPEN wo_open;
static WO_HANDLE wo_close, wo_pause, wo_restart, wo_reset;
static WO_HEADER wo_prepare, wo_unprepare, wo_write;
static WO_POSITION wo_position;

enum { STOPPED, PLAYING, PAUSED };
static const char *const mode_name[] = {"stopped", "playing", "paused"};

static CRITICAL_SECTION g_lock;
static int g_open;                   /* between our "open" and "close" */
static char g_alias[WORD_SIZE];      /* the device's name: "cdaudio", or the alias of "open" */
static TRACK g_track[MAX_TRACK + 1];
static int g_last;                   /* the last track number */
static WAVEFORMATEX g_format;        /* the format of every audio file */
static HWAVEOUT g_wave;
static WAVEHDR g_hdr[BUFFERS];
static int g_queued[BUFFERS];        /* the buffer is with waveOut */
static char *g_mem;                  /* the buffers' memory */
static HANDLE g_wake;                /* set by waveOut when a buffer is done, and by us */
static HANDLE g_thread;
static volatile LONG g_quit;
static int g_mode = STOPPED;
static DWORD g_pos_ms;               /* where the device is while stopped or paused */
static DWORD g_base_ms;              /* the disc time at which the waveOut stream began */
static DWORD g_to_ms;                /* where the current play ends */
static int g_read_track, g_end_track;
static DWORD g_read_frame, g_end_frame;
static int g_all_read;               /* the play's last samples are with waveOut */
static HANDLE g_file = INVALID_HANDLE_VALUE;
static int g_file_track;
static HWND g_notify;                /* the window to tell when the play ends, or NULL */
static IMFSourceReader *g_reader;    /* the compressed file being read (g_file_track) */
static DWORD g_mf_frame;             /* the frame its next decoded sample frame belongs to */
static DWORD g_mf_skip;              /* frames to drop after a seek (the decoder starts earlier) */
static BYTE *g_mf_buf;               /* decoded samples not used yet */
static DWORD g_mf_have, g_mf_off, g_mf_size;
static int g_volume_mci = 1000;      /* 0-1000, from "setaudio cdaudio volume to" */

/* ------------------------------------------------------------------- the disc we act as */

static DWORD disc_end(void)
{
    return g_track[g_last].start_ms + g_track[g_last].length_ms;
}

/* The track that holds disc time `ms`, or 0 if none does. */
static int track_at(DWORD ms)
{
    int n;
    for (n = 1; n <= g_last; n++)
        if (ms >= g_track[n].start_ms && ms - g_track[n].start_ms < g_track[n].length_ms)
            return n;
    return 0;
}

static DWORD ms_to_frames(DWORD ms)
{
    return (DWORD)((unsigned __int64)ms * g_format.nSamplesPerSec / 1000);
}

static DWORD frames_to_ms(DWORD frames)
{
    return (DWORD)((unsigned __int64)frames * 1000 / g_format.nSamplesPerSec);
}

/* "track 02 at 1:23.456", for the log. An end point (`is_end`) belongs to the track before it. */
static const char *where(DWORD ms, int is_end, char *buf)
{
    int n = track_at(is_end && ms ? ms - 1 : ms);
    DWORD in;

    if (!n)
        n = ms < g_track[1].start_ms ? 1 : g_last;
    in = ms > g_track[n].start_ms ? ms - g_track[n].start_ms : 0;
    sprintf(buf, "track %02d at %lu:%02lu.%03lu", n, in / 60000, in / 1000 % 60, in % 1000);
    return buf;
}

static WORD u16(const BYTE *p)
{
    return (WORD)(p[0] | p[1] << 8);
}

static DWORD u32(const BYTE *p)
{
    return (DWORD)p[0] | (DWORD)p[1] << 8 | (DWORD)p[2] << 16 | (DWORD)p[3] << 24;
}

/* The format and the samples of a RIFF WAVE file. Returns 0 and the reason (`why`) when the file
   cannot be used: only 16-bit PCM with one or two channels is played. */
static int read_wav(const char *path, WAVEFORMATEX *fmt, DWORD *data_at, DWORD *frames,
                    const char **why)
{
    HANDLE f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, NULL);
    BYTE b[40];
    DWORD got, pos = 12, file_size, chunk, n;
    int have_fmt = 0;
    WORD tag;

    *why = "cannot be opened";
    if (f == INVALID_HANDLE_VALUE)
        return 0;
    file_size = GetFileSize(f, NULL);
    *why = "is not a WAVE file";
    if (file_size == INVALID_FILE_SIZE || !ReadFile(f, b, 12, &got, NULL) || got != 12 ||
        memcmp(b, "RIFF", 4) || memcmp(b + 8, "WAVE", 4))
        goto fail;
    for (;;) {
        if (pos > file_size - 8 || SetFilePointer(f, (LONG)pos, NULL, FILE_BEGIN) ==
            INVALID_SET_FILE_POINTER || !ReadFile(f, b, 8, &got, NULL) || got != 8) {
            *why = "has no sample data";
            goto fail;
        }
        chunk = u32(b + 4);
        if (chunk > file_size && memcmp(b, "data", 4)) {   /* a data size left open is allowed */
            *why = "has a broken chunk";
            goto fail;
        }
        if (!memcmp(b, "fmt ", 4)) {
            n = chunk < sizeof b ? chunk : sizeof b;
            if (n < 16 || !ReadFile(f, b, n, &got, NULL) || got != n) {
                *why = "has a broken format chunk";
                goto fail;
            }
            tag = u16(b);
            if (tag == 0xFFFE && n >= 26)   /* WAVE_FORMAT_EXTENSIBLE: the sub-format's code */
                tag = u16(b + 24);
            memset(fmt, 0, sizeof *fmt);
            fmt->wFormatTag = WAVE_FORMAT_PCM;
            fmt->nChannels = u16(b + 2);
            fmt->nSamplesPerSec = u32(b + 4);
            fmt->wBitsPerSample = u16(b + 14);
            fmt->nBlockAlign = (WORD)(fmt->nChannels * 2);
            fmt->nAvgBytesPerSec = fmt->nSamplesPerSec * fmt->nBlockAlign;
            *why = "is not 16-bit PCM with one or two channels";
            if (tag != WAVE_FORMAT_PCM || fmt->wBitsPerSample != 16 || fmt->nChannels < 1 ||
                fmt->nChannels > 2 || fmt->nSamplesPerSec < 8000 || fmt->nSamplesPerSec > 192000)
                goto fail;
            have_fmt = 1;
        } else if (!memcmp(b, "data", 4)) {
            if (!have_fmt) {
                *why = "has its samples before its format";
                goto fail;
            }
            *data_at = pos + 8;
            n = file_size - *data_at;
            *frames = (chunk < n ? chunk : n) / fmt->nBlockAlign;   /* a cut-off file: what is there */
            CloseHandle(f);
            return 1;
        }
        pos += 8 + chunk + (chunk & 1);
    }
fail:
    CloseHandle(f);
    return 0;
}

/* ------------------------------------------------------------ Media Foundation (Phase 6) */

typedef HRESULT (WINAPI *MF_STARTUP)(ULONG, DWORD);
typedef HRESULT (WINAPI *MF_CREATE_TYPE)(IMFMediaType **);
typedef HRESULT (WINAPI *MF_CREATE_READER)(LPCWSTR, IMFAttributes *, IMFSourceReader **);
static MF_CREATE_TYPE mf_create_type;
static MF_CREATE_READER mf_create_reader;

static int mf_ready(void)
{
    static int tried, ok;
    HMODULE plat, rw;
    MF_STARTUP start;

    if (tried)
        return ok;
    tried = 1;
    plat = LoadLibraryA("mfplat.dll");
    rw = LoadLibraryA("mfreadwrite.dll");
    start = plat ? (MF_STARTUP)GetProcAddress(plat, "MFStartup") : NULL;
    mf_create_type = plat ? (MF_CREATE_TYPE)GetProcAddress(plat, "MFCreateMediaType") : NULL;
    mf_create_reader = rw ? (MF_CREATE_READER)GetProcAddress(rw, "MFCreateSourceReaderFromURL") : NULL;
    ok = start && mf_create_type && mf_create_reader && SUCCEEDED(start(MF_VERSION, MFSTARTUP_LITE));
    if (!ok)
        ncp_log("music: Media Foundation is not available: compressed music files cannot be played");
    return ok;
}

/* A FLAC file's exact length, from its STREAMINFO block (the first metadata block: 4 bytes
   "fLaC", a 4-byte block header, then 34 bytes; the sample count is 36 bits from byte 13 of
   them). Left as it is for any other file, or one at another sample rate than decoded. */
static void flac_frames(const char *path, UINT32 rate, DWORD *frames)
{
    HANDLE f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, NULL);
    BYTE b[42];
    DWORD got = 0;
    unsigned __int64 total;

    if (f == INVALID_HANDLE_VALUE)
        return;
    if (ReadFile(f, b, sizeof b, &got, NULL) && got == sizeof b && !memcmp(b, "fLaC", 4) &&
        (b[4] & 0x7F) == 0 && ((DWORD)b[8 + 10] << 12 | b[8 + 11] << 4 | b[8 + 12] >> 4) == rate) {
        total = (unsigned __int64)(b[8 + 13] & 0x0F) << 32 | (DWORD)b[8 + 14] << 24 |
                (DWORD)b[8 + 15] << 16 | (DWORD)b[8 + 16] << 8 | b[8 + 17];
        if (total && total < 0xFFFFFFFFull)
            *frames = (DWORD)total;
    }
    CloseHandle(f);
}

/* Opens a compressed file for 16-bit PCM; its format and (optionally) its length in frames. */
static int mf_open(const char *path, IMFSourceReader **out, WAVEFORMATEX *fmt, DWORD *frames,
                   const char **why)
{
    WCHAR wpath[MAX_PATH + 16];
    IMFSourceReader *r = NULL;
    IMFMediaType *type = NULL, *now = NULL;
    UINT32 channels = 0, rate = 0, bits = 0;
    PROPVARIANT dur;

    *why = "cannot be decoded (Media Foundation)";
    *out = NULL;
    if (!mf_ready() || !MultiByteToWideChar(CP_ACP, 0, path, -1, wpath, MAX_PATH + 16) ||
        FAILED(mf_create_reader(wpath, NULL, &r)))
        return 0;
    IMFSourceReader_SetStreamSelection(r, (DWORD)MF_SOURCE_READER_ALL_STREAMS, FALSE);
    IMFSourceReader_SetStreamSelection(r, (DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM, TRUE);
    if (FAILED(mf_create_type(&type)) ||
        FAILED(IMFMediaType_SetGUID(type, &MF_MT_MAJOR_TYPE, &MFMediaType_Audio)) ||
        FAILED(IMFMediaType_SetGUID(type, &MF_MT_SUBTYPE, &MFAudioFormat_PCM)) ||
        FAILED(IMFMediaType_SetUINT32(type, &MF_MT_AUDIO_BITS_PER_SAMPLE, 16)) ||
        FAILED(IMFSourceReader_SetCurrentMediaType(r, (DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM,
                                                   NULL, type)) ||
        FAILED(IMFSourceReader_GetCurrentMediaType(r, (DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM,
                                                   &now)) ||
        FAILED(IMFMediaType_GetUINT32(now, &MF_MT_AUDIO_NUM_CHANNELS, &channels)) ||
        FAILED(IMFMediaType_GetUINT32(now, &MF_MT_AUDIO_SAMPLES_PER_SECOND, &rate)) ||
        FAILED(IMFMediaType_GetUINT32(now, &MF_MT_AUDIO_BITS_PER_SAMPLE, &bits)))
        goto fail;
    *why = "is not decoded to 16-bit sound with one or two channels";
    if (bits != 16 || channels < 1 || channels > 2 || rate < 8000 || rate > 192000)
        goto fail;
    if (fmt) {
        memset(fmt, 0, sizeof *fmt);
        fmt->wFormatTag = WAVE_FORMAT_PCM;
        fmt->nChannels = (WORD)channels;
        fmt->nSamplesPerSec = rate;
        fmt->wBitsPerSample = 16;
        fmt->nBlockAlign = (WORD)(channels * 2);
        fmt->nAvgBytesPerSec = rate * fmt->nBlockAlign;
    }
    if (frames) {
        PropVariantInit(&dur);
        *why = "states no length";
        if (FAILED(IMFSourceReader_GetPresentationAttribute(r, (DWORD)MF_SOURCE_READER_MEDIASOURCE,
                                                            &MF_PD_DURATION, &dur)) ||
            dur.vt != VT_UI8)
            goto fail;
        *frames = (DWORD)(dur.uhVal.QuadPart * rate / 10000000ull);
        PropVariantClear(&dur);
        flac_frames(path, rate, frames);   /* Windows' FLAC reader states whole seconds only */
    }
    IMFMediaType_Release(type);
    IMFMediaType_Release(now);
    *out = r;
    return 1;
fail:
    if (type) IMFMediaType_Release(type);
    if (now) IMFMediaType_Release(now);
    if (r) IMFSourceReader_Release(r);
    return 0;
}

static const char *const g_mf_ext[] = {"flac", "mp3", "m4a", "wma"};

/* Finds the tracks in the music folder. Returns 0 if there is no usable track02.wav. */
static int scan(void)
{
    char path[MAX_PATH + 16];
    const char *why;
    WAVEFORMATEX fmt;
    DWORD at, total;
    int n, mf_count = 0;

    g_last = 1;
    g_track[1].path[0] = 0;
    g_track[1].start_ms = LEAD_IN_MS;
    g_track[1].length_ms = (DWORD)(DATA_SECTORS * 1000 / 75);
    at = LEAD_IN_MS + g_track[1].length_ms;
    for (n = FIRST_AUDIO; n <= MAX_TRACK; n++) {
        TRACK *t = &g_track[n];
        int e;
        sprintf(path, "%strack%02d.wav", ncp_set.music_dir, n);
        t->mf = 0;
        for (e = 0; GetFileAttributesA(path) == INVALID_FILE_ATTRIBUTES && e < 4; e++) {
            sprintf(path, "%strack%02d.%s", ncp_set.music_dir, n, g_mf_ext[e]);
            t->mf = 1;
        }
        if (GetFileAttributesA(path) == INVALID_FILE_ATTRIBUTES)
            break;
        if (t->mf) {
            IMFSourceReader *r;
            if (!mf_open(path, &r, &fmt, &t->frames, &why)) {
                ncp_log("music: %s %s: not used, nor any track after it", path, why);
                break;
            }
            IMFSourceReader_Release(r);
            t->data_at = 0;
            mf_count++;
        } else if (!read_wav(path, &fmt, &t->data_at, &t->frames, &why)) {
            ncp_log("music: %s %s: not used, nor any track after it", path, why);
            break;
        }
        if (n == FIRST_AUDIO)
            g_format = fmt;
        else if (fmt.nChannels != g_format.nChannels ||
                 fmt.nSamplesPerSec != g_format.nSamplesPerSec) {
            ncp_log("music: %s is not in the format of track%02d.wav: not used, nor any track "
                    "after it", path, FIRST_AUDIO);
            break;
        }
        t->length_ms = frames_to_ms(t->frames);
        if (!t->length_ms) {
            ncp_log("music: %s is empty: not used, nor any track after it", path);
            break;
        }
        strcpy(t->path, path);
        t->start_ms = at;
        at += t->length_ms;
        g_last = n;
    }
    if (g_last < FIRST_AUDIO)
        return 0;
    for (n = g_last + 2; n <= MAX_TRACK; n++) {
        sprintf(path, "%strack%02d.wav", ncp_set.music_dir, n);
        if (GetFileAttributesA(path) != INVALID_FILE_ATTRIBUTES) {
            ncp_log("music: %s and any later file are not used: the tracks must follow each "
                    "other, and track%02d.wav is missing or unusable", path, g_last + 1);
            break;
        }
    }
    total = at - g_track[FIRST_AUDIO].start_ms;
    ncp_log("music: tracks %d to %d from %s (%d files, %d of them compressed, %lu Hz, 16-bit, "
            "%s, %lu:%02lu in all)", FIRST_AUDIO, g_last, ncp_set.music_dir, g_last - 1, mf_count,
            g_format.nSamplesPerSec, g_format.nChannels == 2 ? "stereo" : "mono", total / 60000,
            total / 1000 % 60);
    return 1;
}

/* ------------------------------------------------------------------------------ playing */

static void close_file(void)
{
    if (g_file != INVALID_HANDLE_VALUE)
        CloseHandle(g_file);
    g_file = INVALID_HANDLE_VALUE;
    if (g_reader)
        IMFSourceReader_Release(g_reader);
    g_reader = NULL;
    g_mf_have = g_mf_off = 0;
    g_file_track = 0;
}

/* Up to `want` frames of compressed track `t` (g_read_track) from g_read_frame into `out`;
   returns how many, 0 at the file's end or on an error (`*stop` then set). */
static DWORD mf_read(TRACK *t, char *out, DWORD want, int *stop)
{
    DWORD align = g_format.nBlockAlign, done = 0;
    const char *why;

    *stop = 0;
    if (g_file_track != g_read_track || !g_reader || g_mf_frame != g_read_frame) {
        PROPVARIANT pos;
        close_file();
        if (!mf_open(t->path, &g_reader, NULL, NULL, &why)) {
            ncp_log("music: %s %s: the play stops", t->path, why);
            *stop = 1;
            return 0;
        }
        g_file_track = g_read_track;
        g_mf_frame = g_read_frame;
        g_mf_skip = 0;
        if (g_read_frame) {
            PropVariantInit(&pos);
            pos.vt = VT_I8;
            pos.hVal.QuadPart = (LONGLONG)((unsigned __int64)g_read_frame * 10000000ull /
                                           g_format.nSamplesPerSec);
            IMFSourceReader_SetCurrentPosition(g_reader, &GUID_NULL, &pos);
            g_mf_skip = (DWORD)-1;           /* worked out from the first sample's time */
        }
    }
    while (done < want) {
        if (g_mf_off < g_mf_have) {
            DWORD n = (g_mf_have - g_mf_off) / align;
            if (n > want - done)
                n = want - done;
            memcpy(out + done * align, g_mf_buf + g_mf_off, n * align);
            g_mf_off += n * align;
            done += n;
            g_mf_frame += n;
            continue;
        }
        {
            DWORD flags = 0, len = 0;
            LONGLONG ts = 0;
            IMFSample *s = NULL;
            IMFMediaBuffer *b = NULL;
            BYTE *p;
            if (FAILED(IMFSourceReader_ReadSample(g_reader, (DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM,
                                                  0, NULL, &flags, &ts, &s)) ||
                (flags & MF_SOURCE_READERF_ENDOFSTREAM) || (flags & MF_SOURCE_READERF_ERROR)) {
                if (s) IMFSample_Release(s);
                break;                         /* the file's end */
            }
            if (!s)
                continue;
            if (SUCCEEDED(IMFSample_ConvertToContiguousBuffer(s, &b)) &&
                SUCCEEDED(IMFMediaBuffer_Lock(b, &p, NULL, &len))) {
                DWORD drop = 0;
                if (len > g_mf_size) {
                    BYTE *nb = (BYTE *)HeapAlloc(GetProcessHeap(), 0, len);
                    if (nb) {
                        if (g_mf_buf) HeapFree(GetProcessHeap(), 0, g_mf_buf);
                        g_mf_buf = nb;
                        g_mf_size = len;
                    }
                }
                if (g_mf_skip == (DWORD)-1) {    /* after a seek: drop what lies before */
                    unsigned __int64 first = (unsigned __int64)(ts < 0 ? 0 : ts) *
                                             g_format.nSamplesPerSec / 10000000ull;
                    g_mf_skip = first < g_mf_frame ? (DWORD)(g_mf_frame - first) : 0;
                }
                drop = g_mf_skip * align < len ? g_mf_skip * align : len - len % align;
                g_mf_skip -= drop / align;
                g_mf_have = len <= g_mf_size ? len : 0;
                if (g_mf_have)
                    memcpy(g_mf_buf, p, g_mf_have);
                g_mf_off = drop < g_mf_have ? drop : g_mf_have;
                IMFMediaBuffer_Unlock(b);
            }
            if (b) IMFMediaBuffer_Release(b);
            IMFSample_Release(s);
        }
    }
    return done;
}

/* Reads up to `frames` sample frames of the play into `out`, at the volume set; returns how
   many. Reading runs on into the next track, and stops at the play's end point. */
static DWORD fill(short *out, DWORD frames)
{
    DWORD done = 0, align = g_format.nBlockAlign, want, got, end, i, count;
    LARGE_INTEGER at;
    TRACK *t;
    int q;

    while (done < frames && !g_all_read) {
        t = &g_track[g_read_track];
        end = g_read_track == g_end_track ? g_end_frame : t->frames;
        if (g_read_frame >= end) {
            if (g_read_track >= g_end_track) {
                g_all_read = 1;
                break;
            }
            g_read_track++;
            g_read_frame = 0;
            continue;
        }
        if (t->mf) {
            int stop;
            want = frames - done;
            if (want > end - g_read_frame)
                want = end - g_read_frame;
            got = mf_read(t, (char *)out + done * align, want, &stop);
            if (stop) {
                g_all_read = 1;
                break;
            }
            if (!got)                          /* the file ended before its stated length */
                g_read_frame = end;
            g_read_frame += got;
            done += got;
            continue;
        }
        if (g_file_track != g_read_track) {
            close_file();
            g_file = CreateFileA(t->path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                                 FILE_FLAG_SEQUENTIAL_SCAN, NULL);
            if (g_file == INVALID_HANDLE_VALUE) {
                ncp_log("music: %s cannot be opened (error %lu): the play stops", t->path,
                        GetLastError());
                g_all_read = 1;
                break;
            }
            g_file_track = g_read_track;
        }
        want = frames - done;
        if (want > end - g_read_frame)
            want = end - g_read_frame;
        at.QuadPart = (LONGLONG)t->data_at + (LONGLONG)g_read_frame * align;
        got = 0;
        if (!SetFilePointerEx(g_file, at, NULL, FILE_BEGIN) ||
            !ReadFile(g_file, (char *)out + done * align, want * align, &got, NULL) ||
            got < align) {
            ncp_log("music: %s cannot be read at frame %lu: the play stops there", t->path,
                    g_read_frame);
            g_all_read = 1;
            break;
        }
        got /= align;
        g_read_frame += got;
        done += got;
    }
    q = (int)((__int64)ncp_set.music_volume * g_volume_mci * 32768 / 100000);
    if (q < 32768) {
        count = done * g_format.nChannels;
        for (i = 0; i < count; i++)
            out[i] = (short)((out[i] * q) >> 15);
    }
    return done;
}

/* Takes back the finished buffers, hands waveOut the next samples, and notices the play's end.
   Called with g_lock held, by our thread when waveOut has finished a buffer, and at a new play. */
static void feed(void)
{
    char buf[48];
    DWORD n;
    int i, queued = 0;

    for (i = 0; i < BUFFERS; i++)
        if (g_queued[i] && (g_hdr[i].dwFlags & WHDR_DONE)) {
            wo_unprepare(g_wave, &g_hdr[i], sizeof g_hdr[i]);
            g_queued[i] = 0;
        }
    if (g_mode != PLAYING)
        return;
    for (i = 0; i < BUFFERS && !g_all_read; i++) {
        if (g_queued[i])
            continue;
        n = fill((short *)g_hdr[i].lpData, BUFFER_FRAMES);
        if (!n)
            break;
        g_hdr[i].dwBufferLength = n * g_format.nBlockAlign;
        g_hdr[i].dwFlags = 0;
        if (wo_prepare(g_wave, &g_hdr[i], sizeof g_hdr[i]) != MMSYSERR_NOERROR)
            break;
        if (wo_write(g_wave, &g_hdr[i], sizeof g_hdr[i]) != MMSYSERR_NOERROR) {
            wo_unprepare(g_wave, &g_hdr[i], sizeof g_hdr[i]);
            break;
        }
        g_queued[i] = 1;
    }
    for (i = 0; i < BUFFERS; i++)
        queued += g_queued[i];
    if (g_all_read && !queued) {
        g_mode = STOPPED;
        g_pos_ms = g_to_ms;
        close_file();
        ncp_log("music: the play has ended (%s)", where(g_to_ms, 1, buf));
        if (g_notify) {
            PostMessageA(g_notify, MM_MCINOTIFY, MCI_NOTIFY_SUCCESSFUL, DEVICE_ID);
            g_notify = NULL;
        }
    }
}

/* Our thread. `self` is its reference to this DLL (or NULL), given back as it ends. */
static DWORD WINAPI player(LPVOID self)
{
    HANDLE wake = g_wake;
    HRESULT com = CoInitializeEx(NULL, COINIT_MULTITHREADED);

    for (;;) {
        WaitForSingleObject(wake, INFINITE);
        if (g_quit)
            break;
        EnterCriticalSection(&g_lock);
        if (g_wave)
            feed();
        LeaveCriticalSection(&g_lock);
    }
    if (SUCCEEDED(com))
        CoUninitialize();
    if (self)
        FreeLibraryAndExitThread((HMODULE)self, 0);
    return 0;
}

/* The scan in a thread of its own with COM set up (Media Foundation needs it; the game's thread
   is left as it is). */
static volatile int g_scan_result;
static DWORD WINAPI scan_thread(LPVOID unused)
{
    HRESULT com = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    (void)unused;
    g_scan_result = scan();
    if (SUCCEEDED(com))
        CoUninitialize();
    return 0;
}

static int scan_with_com(void)
{
    HANDLE h = CreateThread(NULL, 0, scan_thread, NULL, 0, NULL);
    if (!h)
        return scan();
    WaitForSingleObject(h, INFINITE);
    CloseHandle(h);
    return g_scan_result;
}

/* Where the device is now, on the disc. */
static DWORD position_now(void)
{
    MMTIME t;
    DWORD p;

    if (g_mode != PLAYING)
        return g_pos_ms;
    t.wType = TIME_BYTES;
    if (wo_position(g_wave, &t, sizeof t) != MMSYSERR_NOERROR)
        return g_base_ms;
    if (t.wType == TIME_BYTES)          /* a driver may answer in another unit than asked */
        p = g_base_ms + frames_to_ms(t.u.cb / g_format.nBlockAlign);
    else if (t.wType == TIME_SAMPLES)
        p = g_base_ms + frames_to_ms(t.u.sample);
    else if (t.wType == TIME_MS)
        p = g_base_ms + t.u.ms;
    else
        return g_base_ms;
    return p < g_to_ms ? p : g_to_ms;
}

/* Ends the play, if one is going: waveOut gives back every buffer and the place is kept. The
   window waiting for the play's end is told `why`. */
static void end_play(UINT why)
{
    int i;

    if (g_mode != STOPPED) {
        g_pos_ms = position_now();
        g_mode = STOPPED;
    }
    wo_reset(g_wave);
    for (i = 0; i < BUFFERS; i++)
        if (g_queued[i]) {
            wo_unprepare(g_wave, &g_hdr[i], sizeof g_hdr[i]);
            g_queued[i] = 0;
        }
    close_file();
    if (g_notify) {
        PostMessageA(g_notify, MM_MCINOTIFY, why, DEVICE_ID);
        g_notify = NULL;
    }
}

static MCIERROR start_play(DWORD from, DWORD to, HWND window, int notify)
{
    char a[48], b[48];
    int last;

    if (from < g_track[FIRST_AUDIO].start_ms || from >= disc_end() || to > disc_end() ||
        to <= from)
        return MCIERR_OUTOFRANGE;
    end_play(MCI_NOTIFY_ABORTED);
    last = track_at(to - 1);
    g_read_track = track_at(from);
    g_read_frame = ms_to_frames(from - g_track[g_read_track].start_ms);
    g_end_track = last;
    g_end_frame = ms_to_frames(to - g_track[last].start_ms);
    if (g_end_frame > g_track[last].frames)
        g_end_frame = g_track[last].frames;
    g_all_read = 0;
    g_base_ms = from;
    g_to_ms = to;
    g_mode = PLAYING;
    g_notify = notify ? window : NULL;
    wo_restart(g_wave);   /* a pause would otherwise still hold */
    ncp_log("music: play from %s to %s", where(from, 0, a), where(to, 1, b));
    if (g_track[g_read_track].mf)
        SetEvent(g_wake);  /* compressed: our thread decodes (it has COM set up) */
    else
        feed();            /* the first buffers now, so that the music starts at once */
    return 0;
}

/* ------------------------------------------------------------------ open and close */

static int resolve_waveout(void)
{
    wo_open = (WO_OPEN)ncp_real_function("waveOutOpen");
    wo_close = (WO_HANDLE)ncp_real_function("waveOutClose");
    wo_pause = (WO_HANDLE)ncp_real_function("waveOutPause");
    wo_restart = (WO_HANDLE)ncp_real_function("waveOutRestart");
    wo_reset = (WO_HANDLE)ncp_real_function("waveOutReset");
    wo_prepare = (WO_HEADER)ncp_real_function("waveOutPrepareHeader");
    wo_unprepare = (WO_HEADER)ncp_real_function("waveOutUnprepareHeader");
    wo_write = (WO_HEADER)ncp_real_function("waveOutWrite");
    wo_position = (WO_POSITION)ncp_real_function("waveOutGetPosition");
    return wo_open && wo_close && wo_pause && wo_restart && wo_reset && wo_prepare &&
           wo_unprepare && wo_write && wo_position;
}

/* "open": the tracks, the waveOut device and our thread. Returns 0 (and leaves nothing open) if
   there is no usable music; the command then goes to the real CD-audio device. */
static int open_device(char w[][WORD_SIZE], int n)
{
    HMODULE self = NULL;
    MMRESULT r;
    int i;

    strcpy(g_alias, "cdaudio");
    for (i = 2; i < n; i++)
        if (!_stricmp(w[i], "alias") && i + 1 < n)
            strcpy(g_alias, w[++i]);
    if (!scan_with_com()) {
        ncp_log("music: no usable %strack%02d.wav: the CD-audio device is left to Windows",
                ncp_set.music_dir, FIRST_AUDIO);
        return 0;
    }
    if (!resolve_waveout()) {
        ncp_log("music: the system's winmm.dll lacks a waveOut function: no music from files");
        return 0;
    }
    g_wake = CreateEventA(NULL, FALSE, FALSE, NULL);
    g_mem = (char *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY,
                              BUFFERS * BUFFER_FRAMES * g_format.nBlockAlign);
    r = g_wake && g_mem ? wo_open(&g_wave, WAVE_MAPPER, &g_format, (DWORD_PTR)g_wake, 0,
                                  CALLBACK_EVENT) : MMSYSERR_NOMEM;
    if (r == MMSYSERR_NOERROR) {
        g_quit = 0;
        /* the thread's own reference to this DLL: an unload must wait for the thread's end */
        GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS, (LPCSTR)(ULONG_PTR)player,
                           &self);
        g_thread = CreateThread(NULL, 0, player, self, 0, NULL);
        if (!g_thread && self)
            FreeLibrary(self);
    }
    if (r != MMSYSERR_NOERROR || !g_thread) {
        ncp_log("music: the sound output cannot be opened (waveOutOpen error %u): no music from "
                "files", r);
        if (r == MMSYSERR_NOERROR)
            wo_close(g_wave);
        g_wave = NULL;
        if (g_wake)
            CloseHandle(g_wake);
        if (g_mem)
            HeapFree(GetProcessHeap(), 0, g_mem);
        g_wake = NULL;
        g_mem = NULL;
        return 0;
    }
    SetThreadPriority(g_thread, THREAD_PRIORITY_ABOVE_NORMAL);
    for (i = 0; i < BUFFERS; i++) {
        memset(&g_hdr[i], 0, sizeof g_hdr[i]);
        g_hdr[i].lpData = g_mem + i * BUFFER_FRAMES * g_format.nBlockAlign;
        g_queued[i] = 0;
    }
    g_mode = STOPPED;
    g_pos_ms = g_track[FIRST_AUDIO].start_ms;
    g_notify = NULL;
    g_volume_mci = 1000;
    g_open = 1;
    ncp_log("music: the CD-audio device is answered here, as \"%s\", at %d %% volume", g_alias,
            ncp_set.music_volume);
    return 1;
}

/* "close", with g_lock held. Returns our thread, which the caller waits for after letting go of
   the lock. */
static HANDLE close_device(void)
{
    HANDLE thread = g_thread;

    end_play(MCI_NOTIFY_ABORTED);
    wo_close(g_wave);
    g_wave = NULL;
    g_quit = 1;
    SetEvent(g_wake);
    g_thread = NULL;
    g_open = 0;
    ncp_log("music: closed");
    return thread;
}

/* ------------------------------------------------------------------------ the commands */

static int split(const char *s, char w[][WORD_SIZE])
{
    int n = 0;
    size_t len;

    for (;;) {
        while (*s == ' ' || *s == '\t')
            s++;
        if (!*s)
            return n;
        for (len = 0; s[len] && s[len] != ' ' && s[len] != '\t'; len++)
            ;
        if (n == MAX_WORDS || len >= WORD_SIZE || *s == '"')
            return -1;   /* not a command of ours */
        memcpy(w[n], s, len);
        w[n++][len] = 0;
        s += len;
    }
}

static int is(const char *word, const char *text)
{
    return _stricmp(word, text) == 0;
}

static int number(const char *s, DWORD *value)
{
    char *end;

    if (*s < '0' || *s > '9')
        return 0;
    *value = strtoul(s, &end, 10);
    return *end == 0;
}

static MCIERROR status(char w[][WORD_SIZE], int n, char *out)
{
    DWORD v;
    int t;

    if (n == 5 && is(w[3], "track") && (is(w[2], "length") || is(w[2], "position") ||
                                         is(w[2], "type"))) {
        if (!number(w[4], &v))
            return MCIERR_BAD_INTEGER;
        if (v < 1 || v > (DWORD)g_last)
            return MCIERR_OUTOFRANGE;
        if (is(w[2], "type"))
            strcpy(out, v == 1 ? "other" : "audio");
        else
            sprintf(out, "%lu", is(w[2], "length") ? g_track[v].length_ms : g_track[v].start_ms);
    } else if (n == 3 && is(w[2], "mode"))
        strcpy(out, mode_name[g_mode]);
    else if (n == 3 && is(w[2], "position"))
        sprintf(out, "%lu", position_now());
    else if (n == 3 && is(w[2], "length"))
        sprintf(out, "%lu", disc_end() - g_track[1].start_ms);
    else if (n == 3 && is(w[2], "ready"))
        strcpy(out, "true");
    else if (n == 4 && is(w[2], "media") && is(w[3], "present"))
        strcpy(out, "true");
    else if (n == 4 && is(w[2], "time") && is(w[3], "format"))
        strcpy(out, "milliseconds");
    else if (n == 4 && is(w[2], "start") && is(w[3], "position"))
        sprintf(out, "%lu", g_track[1].start_ms);
    else if (n == 4 && is(w[2], "current") && is(w[3], "track")) {
        t = track_at(position_now());
        sprintf(out, "%d", t ? t : g_last);
    } else if (n == 5 && is(w[2], "number") && is(w[3], "of") && is(w[4], "tracks"))
        sprintf(out, "%d", g_last);
    else
        return MCIERR_UNRECOGNIZED_KEYWORD;
    return 0;
}

static MCIERROR play(char w[][WORD_SIZE], int n, HWND window, int notify)
{
    DWORD from = 0, to = 0;
    int i, has_from = 0, has_to = 0;

    for (i = 2; i < n; i++) {
        if (i + 1 < n && is(w[i], "from")) {
            if (!number(w[++i], &from))
                return MCIERR_BAD_INTEGER;
            has_from = 1;
        } else if (i + 1 < n && is(w[i], "to")) {
            if (!number(w[++i], &to))
                return MCIERR_BAD_INTEGER;
            has_to = 1;
        } else
            return MCIERR_UNRECOGNIZED_KEYWORD;
    }
    if (!has_from) {   /* from where the device is, but not from the data track */
        from = position_now();
        if (from < g_track[FIRST_AUDIO].start_ms)
            from = g_track[FIRST_AUDIO].start_ms;
    }
    if (!has_to)
        to = disc_end();
    return start_play(from, to, window, notify);
}

/* One command for our device, with g_lock held. `*thread` gets our thread after "close". */
static MCIERROR command(char w[][WORD_SIZE], int n, HWND window, int notify, char *out,
                        HANDLE *thread)
{
    char buf[48];
    DWORD v;

    if (is(w[0], "status"))
        return status(w, n, out);
    if (is(w[0], "play"))
        return play(w, n, window, notify);
    if (is(w[0], "set")) {
        if (n == 5 && is(w[2], "time") && is(w[3], "format"))
            return is(w[4], "milliseconds") || is(w[4], "ms") ? 0 : MCIERR_UNSUPPORTED_FUNCTION;
        if ((n == 4 && is(w[2], "door") && (is(w[3], "open") || is(w[3], "closed"))) ||
            (n == 5 && is(w[2], "audio") && is(w[3], "all") && (is(w[4], "on") || is(w[4], "off"))))
            return 0;
        return MCIERR_UNRECOGNIZED_KEYWORD;
    }
    if (is(w[0], "pause")) {
        if (g_mode == PLAYING) {
            wo_pause(g_wave);
            g_pos_ms = position_now();
            g_mode = PAUSED;
            ncp_log("music: paused at %s", where(g_pos_ms, 0, buf));
        }
        return 0;
    }
    if (is(w[0], "resume")) {
        if (g_mode == PAUSED) {
            wo_restart(g_wave);
            g_mode = PLAYING;
            ncp_log("music: resumed at %s", where(g_pos_ms, 0, buf));
            feed();   /* buffers that finished just as the pause began are refilled now */
        }
        return 0;
    }
    if (is(w[0], "stop")) {
        if (g_mode != STOPPED) {
            end_play(MCI_NOTIFY_ABORTED);
            ncp_log("music: stopped at %s", where(g_pos_ms, 0, buf));
        }
        return 0;
    }
    if (is(w[0], "seek")) {
        if (n != 4 || !is(w[2], "to"))
            return MCIERR_UNRECOGNIZED_KEYWORD;
        if (is(w[3], "start"))
            v = g_track[1].start_ms;
        else if (is(w[3], "end"))
            v = disc_end();
        else if (!number(w[3], &v))
            return MCIERR_BAD_INTEGER;
        if (v > disc_end())
            return MCIERR_OUTOFRANGE;
        end_play(MCI_NOTIFY_ABORTED);
        g_pos_ms = v;
        return 0;
    }
    if (is(w[0], "setaudio")) {
        if (n != 5 || !is(w[2], "volume") || !is(w[3], "to"))
            return MCIERR_UNRECOGNIZED_KEYWORD;
        if (!number(w[4], &v))
            return MCIERR_BAD_INTEGER;
        g_volume_mci = v > 1000 ? 1000 : (int)v;
        return 0;
    }
    if (is(w[0], "info")) {
        if (n != 3 || !is(w[2], "product"))
            return MCIERR_UNRECOGNIZED_KEYWORD;
        strcpy(out, "CD audio from files (ncport WINMM.dll)");
        return 0;
    }
    if (is(w[0], "close")) {
        *thread = close_device();
        return 0;
    }
    return MCIERR_UNRECOGNIZED_COMMAND;
}

void ncp_music_init(void)
{
    InitializeCriticalSection(&g_lock);
}

int ncp_music_command(LPCSTR text, LPSTR answer, UINT answer_size, HWND window,
                      MCIERROR *result)
{
    char w[MAX_WORDS][WORD_SIZE], out[64] = "";
    HANDLE thread = NULL;
    MCIERROR r = 0;
    int n, i, j, notify = 0, wait = 0, playing;

    if (!ncp_set.music || !text)
        return 0;
    n = split(text, w);
    if (n < 2 || is(w[0], "sysinfo"))
        return 0;
    for (i = j = 2; i < n; i++) {   /* the flags any command may carry */
        if (is(w[i], "notify"))
            notify = 1;
        else if (is(w[i], "wait"))
            wait = 1;
        else {
            if (j != i)
                strcpy(w[j], w[i]);
            j++;
        }
    }
    n = j;

    EnterCriticalSection(&g_lock);
    if (is(w[0], "open")) {
        if (!is(w[1], "cdaudio")) {
            LeaveCriticalSection(&g_lock);
            return 0;
        }
        if (g_open)
            r = MCIERR_DEVICE_OPEN;
        else if (open_device(w, n))
            sprintf(out, "%d", DEVICE_ID);
        else {
            LeaveCriticalSection(&g_lock);
            return 0;   /* no music files: the real CD-audio device gets the command */
        }
    } else {
        if (!g_open || (!is(w[1], "cdaudio") && !is(w[1], g_alias))) {
            LeaveCriticalSection(&g_lock);
            return 0;
        }
        r = command(w, n, window, notify, out, &thread);
    }
    if (!r && out[0] && answer && answer_size && strlen(out) + 1 > answer_size)
        r = MCIERR_PARAM_OVERFLOW;   /* the answer does not fit */
    if (!r && notify && window && !is(w[0], "play")) {
        if (g_notify) {   /* the play's notification gives way to this command's */
            PostMessageA(g_notify, MM_MCINOTIFY, MCI_NOTIFY_SUPERSEDED, DEVICE_ID);
            g_notify = NULL;
        }
        PostMessageA(window, MM_MCINOTIFY, MCI_NOTIFY_SUCCESSFUL, DEVICE_ID);
    }
    LeaveCriticalSection(&g_lock);

    if (thread) {   /* "close": our thread ends; then its event and buffers can go */
        DWORD ended = WaitForSingleObject(thread, 5000);
        CloseHandle(thread);
        EnterCriticalSection(&g_lock);
        if (ended != WAIT_OBJECT_0)   /* never seen: rather keep them than free them under it */
            ncp_log("music: our thread has not ended after 5 s: its memory is kept");
        else if (!g_open) {
            CloseHandle(g_wake);
            HeapFree(GetProcessHeap(), 0, g_mem);
            g_wake = NULL;
            g_mem = NULL;
        }
        LeaveCriticalSection(&g_lock);
    }
    if (!r && wait && is(w[0], "play"))
        for (;;) {   /* "play ... wait": until the play is over */
            EnterCriticalSection(&g_lock);
            playing = g_open && g_mode != STOPPED;
            LeaveCriticalSection(&g_lock);
            if (!playing)
                break;
            Sleep(10);
        }
    if (answer && answer_size) {
        answer[0] = 0;
        if (!r)
            strcpy(answer, out);
    }
    *result = r;
    return 1;
}
