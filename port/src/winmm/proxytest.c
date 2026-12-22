/* proxytest.c: checks our WINMM.dll outside the game (run by "port/build.py test").

   Usage: proxytest <path of our WINMM.dll>

   It loads the system's winmm.dll and our proxy side by side, then checks that
     1. the proxy is a module of its own, not the system's DLL loaded a second time;
     2. every export of the system's DLL is in the proxy, by name and by ordinal; both lookups give
        the same function, and it lies inside the proxy (so a call goes through our stub);
     3. the same calls made through both DLLs give the same answers (the proxy passes them on):
        the clock, the device counts, the joypad functions and two CD-music commands;
     4. the music from files (music.c): the test writes three short, quiet test tones into a
        MUSIC folder next to the DLL (track02.wav 1.0 s, track03.wav 0.6 s, and a track05.wav
        that must be left out because track04.wav is missing), then sends the commands NC.EXE
        sends to its CD-audio device, and more: the answers, the timing of a play, pause and
        resume, a play from one track into the next, the notifications, the errors. The tones
        are heard for about 3 s. The folder is deleted afterwards;
     5. the proxy unloads cleanly and its log, ncport.log next to the DLL, says what it should:
        the test program is not NC.EXE, so no patch was applied, the music lines are there, and
        so are the call counts;
     6. where the settings and saves go (peruser.c, compiled into this program too, since its
        hooks act on NC.EXE only): which registry calls move to HKCU, the one-time copy of old
        settings (with test keys under HKCU\Software\NCPortTest, removed afterwards), which
        file names count as saves, and the one-time copy of old saves (with test folders in
        %TEMP%, one with a name outside the ANSI code page, removed afterwards). The real
        settings and saves are not touched; the default saves folder is only looked up;
     7. the game clock and the frame cap (timing.c, compiled in too): the clock counts 960 units
        in a second measured with the performance counter, from the start value it is given; at
        30 frames a second, 60 frames of VSync(2) take 2 s, each about 33.3 ms; a frame less than
        one frame late keeps the rhythm and one later than that restarts it; VSync(0) and the cap
        switched off return at once; 25 frames a second gives 40 ms frames.
   It prints the log at the end. Exit code: 0 if every check passed, 1 if not. */
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <mmsystem.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "ncport.h"
#include "pad.h"
#include "portmenu.h"

static int g_checks, g_failed;

/* peruser.c logs through this; here its lines are printed, marked with "|" */
void ncp_log(const char *format, ...)
{
    va_list ap;

    printf("        | ");
    va_start(ap, format);
    vprintf(format, ap);
    va_end(ap);
    printf("\n");
}

/* timing.c's frame cap hands its wait to our drawer first ([render] tween); not here */
void ncp_r11_between(LONGLONG until)
{
    (void)until;
}

static void check(int ok, const char *format, ...)
{
    va_list ap;

    g_checks++;
    if (!ok)
        g_failed++;
    printf("  %s  ", ok ? "ok  " : "FAIL");
    va_start(ap, format);
    vprintf(format, ap);
    va_end(ap);
    printf("\n");
}

static const IMAGE_NT_HEADERS *nt_headers(HMODULE m)
{
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)m;
    return (const IMAGE_NT_HEADERS *)((const BYTE *)m + dos->e_lfanew);
}

static const IMAGE_EXPORT_DIRECTORY *export_dir(HMODULE m)
{
    DWORD rva =
        nt_headers(m)->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
    return rva ? (const IMAGE_EXPORT_DIRECTORY *)((const BYTE *)m + rva) : NULL;
}

/* how many ordinals the module exports (entries of its address table that are not empty) */
static DWORD count_ordinals(HMODULE m)
{
    const IMAGE_EXPORT_DIRECTORY *ed = export_dir(m);
    const DWORD *functions;
    DWORD i, n = 0;

    if (!ed)
        return 0;
    functions = (const DWORD *)((const BYTE *)m + ed->AddressOfFunctions);
    for (i = 0; i < ed->NumberOfFunctions; i++)
        if (functions[i])
            n++;
    return n;
}

/* check 2 */
static void check_exports(HMODULE real, HMODULE proxy)
{
    const BYTE *base = (const BYTE *)real;
    const IMAGE_EXPORT_DIRECTORY *ed = export_dir(real), *pd = export_dir(proxy);
    const DWORD *names, *functions;
    const WORD *ordinals;
    ULONG_PTR lo = (ULONG_PTR)proxy, hi = lo + nt_headers(proxy)->OptionalHeader.SizeOfImage;
    DWORD i, by_name = 0, by_ordinal = 0, bad = 0;

    if (!ed || !pd) {
        check(0, "export tables: %s has none", ed ? "the proxy" : "the system's DLL");
        return;
    }
    names = (const DWORD *)(base + ed->AddressOfNames);
    ordinals = (const WORD *)(base + ed->AddressOfNameOrdinals);
    functions = (const DWORD *)(base + ed->AddressOfFunctions);
    for (i = 0; i < ed->NumberOfNames; i++) {
        const char *name = (const char *)(base + names[i]);
        WORD ordinal = (WORD)(ed->Base + ordinals[i]);
        FARPROC f = GetProcAddress(proxy, name);
        FARPROC g = GetProcAddress(proxy, MAKEINTRESOURCEA(ordinal));
        if (!f) {
            printf("        missing in the proxy: %s\n", name);
            bad++;
        } else if (f != g) {
            printf("        %s: ordinal %u of the proxy is another function\n", name, ordinal);
            bad++;
        } else if ((ULONG_PTR)f < lo || (ULONG_PTR)f >= hi) {
            printf("        %s: lies outside the proxy\n", name);
            bad++;
        } else
            by_name++;
    }
    for (i = 0; i < ed->NumberOfFunctions; i++) {
        if (!functions[i])
            continue;
        if (GetProcAddress(proxy, MAKEINTRESOURCEA(ed->Base + i)))
            by_ordinal++;
        else {
            printf("        missing in the proxy: ordinal %lu\n", ed->Base + i);
            bad++;
        }
    }
    check(bad == 0, "every export of the system's DLL is in the proxy: %lu names and %lu "
          "ordinals, same function by name and by ordinal, inside the proxy", by_name, by_ordinal);
    check(pd->NumberOfNames == ed->NumberOfNames && count_ordinals(proxy) == count_ordinals(real),
          "the proxy exports nothing more: %lu names and %lu ordinals (the system's DLL: %lu, %lu)",
          pd->NumberOfNames, count_ordinals(proxy), ed->NumberOfNames, count_ordinals(real));
}

typedef DWORD (WINAPI *TIMEGETTIME)(void);
typedef UINT (WINAPI *GETNUMDEVS)(void);
typedef MMRESULT (WINAPI *JOYGETDEVCAPSA)(UINT_PTR, LPJOYCAPSA, UINT);
typedef MMRESULT (WINAPI *JOYGETPOSEX)(UINT, LPJOYINFOEX);
typedef MCIERROR (WINAPI *MCISENDSTRINGA)(LPCSTR, LPSTR, UINT, HWND);
typedef BOOL (WINAPI *MCIGETERRORSTRINGA)(MCIERROR, LPSTR, UINT);

static FARPROC get(HMODULE m, const char *name)
{
    FARPROC f = GetProcAddress(m, name);
    if (!f) {
        printf("  FAIL  %s not found: stopping\n", name);
        exit(1);
    }
    return f;
}

static void check_mci(HMODULE real, HMODULE proxy, const char *command)
{
    MCISENDSTRINGA a = (MCISENDSTRINGA)get(real, "mciSendStringA");
    MCISENDSTRINGA b = (MCISENDSTRINGA)get(proxy, "mciSendStringA");
    char answer_a[128] = "", answer_b[128] = "";
    MCIERROR ra = a(command, answer_a, sizeof answer_a, NULL);
    MCIERROR rb = b(command, answer_b, sizeof answer_b, NULL);

    check(ra == rb && strcmp(answer_a, answer_b) == 0,
          "mciSendStringA(\"%s\"): result %lu, answer \"%s\" (through the proxy: %lu, \"%s\")",
          command, ra, answer_a, rb, answer_b);
}

/* check 3 */
static void check_calls(HMODULE real, HMODULE proxy)
{
    static const char *const counters[] = {"joyGetNumDevs", "waveOutGetNumDevs",
        "waveInGetNumDevs", "midiOutGetNumDevs", "midiInGetNumDevs", "auxGetNumDevs",
        "mixerGetNumDevs"};
    TIMEGETTIME t_real = (TIMEGETTIME)get(real, "timeGetTime");
    TIMEGETTIME t_proxy = (TIMEGETTIME)get(proxy, "timeGetTime");
    JOYGETDEVCAPSA caps_real = (JOYGETDEVCAPSA)get(real, "joyGetDevCapsA");
    JOYGETDEVCAPSA caps_proxy = (JOYGETDEVCAPSA)get(proxy, "joyGetDevCapsA");
    JOYGETPOSEX pos_real = (JOYGETPOSEX)get(real, "joyGetPosEx");
    JOYGETPOSEX pos_proxy = (JOYGETPOSEX)get(proxy, "joyGetPosEx");
    MCIGETERRORSTRINGA err_real = (MCIGETERRORSTRINGA)get(real, "mciGetErrorStringA");
    MCIGETERRORSTRINGA err_proxy = (MCIGETERRORSTRINGA)get(proxy, "mciGetErrorStringA");
    DWORD ta, tb;
    UINT i, id;
    char text_a[256] = "", text_b[256] = "";

    ta = t_real();
    tb = t_proxy();
    check(tb - ta < 50, "timeGetTime: %lu, through the proxy %lu", ta, tb);

    for (i = 0; i < sizeof counters / sizeof counters[0]; i++) {
        UINT a = ((GETNUMDEVS)get(real, counters[i]))();
        UINT b = ((GETNUMDEVS)get(proxy, counters[i]))();
        check(a == b, "%s: %u (through the proxy: %u)", counters[i], a, b);
    }

    for (id = 0; id < 2; id++) {
        JOYCAPSA ca, cb;
        MMRESULT a, b;
        memset(&ca, 0, sizeof ca);
        memset(&cb, 0, sizeof cb);
        a = caps_real(id, &ca, sizeof ca);
        b = caps_proxy(id, &cb, sizeof cb);
        check(a == b && memcmp(&ca, &cb, sizeof ca) == 0,
              "joyGetDevCapsA(joypad %u): result %u%s%s%s (through the proxy: %u)", id, a,
              a ? "" : ", \"", a ? "" : ca.szPname, a ? "" : "\"", b);
    }

    for (i = 0; i < 3; i++) {   /* three times: the proxy logs only the first answer */
        JOYINFOEX ia, ib;
        MMRESULT a, b;
        memset(&ia, 0, sizeof ia);
        memset(&ib, 0, sizeof ib);
        ia.dwSize = ib.dwSize = sizeof ia;
        ia.dwFlags = ib.dwFlags = JOY_RETURNALL;
        a = pos_real(0, &ia);
        b = pos_proxy(0, &ib);
        check(a == b, "joyGetPosEx(joypad 0), call %u: result %u (through the proxy: %u)", i + 1,
              a, b);
    }

    check_mci(real, proxy, "sysinfo cdaudio quantity");
    check_mci(real, proxy, "status nosuchdevice mode");   /* an error on purpose */

    err_real(MCIERR_INVALID_DEVICE_NAME, text_a, sizeof text_a);
    err_proxy(MCIERR_INVALID_DEVICE_NAME, text_b, sizeof text_b);
    check(text_a[0] && strcmp(text_a, text_b) == 0, "mciGetErrorStringA: the same text: \"%s\"",
          text_a);
}

/* ------------------------------------------------------------------- check 4: the music */

#define TONE_RATE 44100
#define TRACK2_AT 1107613ul            /* 2 s before track 1, then track 1's 1,105,613 ms */
#define TRACK3_AT (TRACK2_AT + 1000)   /* track02.wav lasts 1.0 s */
#define DISC_END  (TRACK3_AT + 600)    /* track03.wav lasts 0.6 s */
#define LOOP_LIMIT_MS 50               /* the longest the game's loop commands may take */

static MCISENDSTRINGA g_mci;   /* the proxy's mciSendStringA */
static HWND g_window;          /* a window of ours that only receives messages (MM_MCINOTIFY) */
static int g_music_tested;

static void put16(BYTE *p, DWORD v)
{
    p[0] = (BYTE)v;
    p[1] = (BYTE)(v >> 8);
}

static void put32(BYTE *p, DWORD v)
{
    put16(p, v & 0xFFFF);
    put16(p + 2, v >> 16);
}

/* A quiet sine tone (about -24 dB, 10 ms fade in and out): a 16-bit stereo WAV file, 44.1 kHz. */
static int write_tone(const char *path, double seconds, double hz)
{
    DWORD frames = (DWORD)(seconds * TONE_RATE + 0.5), bytes = frames * 4, i;
    short *data = (short *)malloc(bytes);
    BYTE h[44];
    FILE *f;
    int ok;

    if (!data)
        return 0;
    for (i = 0; i < frames; i++) {
        double edge = (double)(i < frames - 1 - i ? i : frames - 1 - i) / (0.01 * TONE_RATE);
        double v = 2000.0 * (edge < 1 ? edge : 1) * sin(2 * 3.14159265358979 * hz * i / TONE_RATE);
        data[2 * i] = data[2 * i + 1] = (short)v;
    }
    memcpy(h, "RIFF", 4);
    put32(h + 4, 36 + bytes);
    memcpy(h + 8, "WAVEfmt ", 8);
    put32(h + 16, 16);
    put16(h + 20, WAVE_FORMAT_PCM);
    put16(h + 22, 2);
    put32(h + 24, TONE_RATE);
    put32(h + 28, TONE_RATE * 4);
    put16(h + 32, 4);
    put16(h + 34, 16);
    memcpy(h + 36, "data", 4);
    put32(h + 40, bytes);
    f = fopen(path, "wb");
    ok = f && fwrite(h, 1, sizeof h, f) == sizeof h && fwrite(data, 1, bytes, f) == bytes;
    if (f && fclose(f))
        ok = 0;
    free(data);
    return ok;
}

/* "ok" or "error 282 (out of range)"; several may be used in one printf */
static const char *mci_error(MCIERROR r)
{
    static char text[4][64];
    static int next;
    char *t = text[next++ & 3];
    const char *name;

    switch (r) {
    case 0: return "ok";
    case MCIERR_UNRECOGNIZED_KEYWORD: name = " (unknown word)"; break;
    case MCIERR_UNRECOGNIZED_COMMAND: name = " (unknown command)"; break;
    case MCIERR_INVALID_DEVICE_NAME: name = " (device not open)"; break;
    case MCIERR_DEVICE_OPEN: name = " (already open)"; break;
    case MCIERR_PARAM_OVERFLOW: name = " (answer too long)"; break;
    case MCIERR_BAD_INTEGER: name = " (not a number)"; break;
    case MCIERR_OUTOFRANGE: name = " (out of range)"; break;
    default: name = "";
    }
    sprintf(t, "error %lu%s", (unsigned long)r, name);
    return t;
}

static const char *notify_name(UINT flag)
{
    switch (flag) {
    case 0: return "nothing";
    case MCI_NOTIFY_SUCCESSFUL: return "successful";
    case MCI_NOTIFY_SUPERSEDED: return "superseded";
    case MCI_NOTIFY_ABORTED: return "aborted";
    case MCI_NOTIFY_FAILURE: return "failure";
    }
    return "?";
}

/* Sends `command` through the proxy and checks that it succeeds with the answer `want`. */
static void answer_is(const char *command, const char *want)
{
    char answer[256] = "", shown[300];
    MCIERROR r = g_mci(command, answer, sizeof answer, NULL);

    if (r)
        strcpy(shown, mci_error(r));
    else if (answer[0])
        sprintf(shown, "\"%s\"", answer);
    else
        strcpy(shown, "ok");
    if (r == 0 && strcmp(answer, want) == 0)
        check(1, "\"%s\": %s", command, shown);
    else
        check(0, "\"%s\": %s, should be %s%s%s", command, shown, want[0] ? "\"" : "ok", want,
              want[0] ? "\"" : "");
}

/* Sends `command` through the proxy and checks that it fails with `want`. */
static void error_is(const char *command, MCIERROR want)
{
    char answer[256] = "";
    MCIERROR r = g_mci(command, answer, sizeof answer, NULL);

    check(r == want, "\"%s\": %s%s%s", command, mci_error(r), r == want ? "" : ", should be ",
          r == want ? "" : mci_error(want));
}

static MCIERROR send_to(const char *command, HWND window)
{
    char answer[256];
    return g_mci(command, answer, sizeof answer, window);
}

static DWORD number_of(const char *command)
{
    char answer[64] = "";
    return g_mci(command, answer, sizeof answer, NULL) == 0 ? strtoul(answer, NULL, 10) : 0;
}

/* Asks for the mode every 50 ms until it is "stopped"; 0 if that takes more than `limit` ms. */
static int wait_stopped(DWORD limit)
{
    DWORD t0 = GetTickCount();
    char mode[64];

    for (;;) {
        mode[0] = 0;
        g_mci("status cdaudio mode", mode, sizeof mode, NULL);
        if (strcmp(mode, "stopped") == 0)
            return 1;
        if (GetTickCount() - t0 > limit)
            return 0;
        Sleep(50);
    }
}

/* The next MM_MCINOTIFY to our window within `limit` ms: its flag, or 0 if none came. */
static UINT wait_notify(DWORD limit, LPARAM *device)
{
    DWORD t0 = GetTickCount();
    MSG m;

    *device = 0;
    for (;;) {
        while (PeekMessageA(&m, g_window, 0, 0, PM_REMOVE))
            if (m.message == MM_MCINOTIFY) {
                *device = m.lParam;
                return (UINT)m.wParam;
            }
        if (GetTickCount() - t0 >= limit)
            return 0;
        Sleep(5);
    }
}

/* Milliseconds since an earlier QueryPerformanceCounter reading. */
static double ms_since(LARGE_INTEGER t0)
{
    LARGE_INTEGER f, t;

    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)(t.QuadPart - t0.QuadPart) * 1000.0 / (double)f.QuadPart;
}

/* The game's loop (LSYS_PlayCD and its timer; docs/engine/cd-music.md): track 2 is played as
   NC.EXE plays it, and when its length has passed the same three commands come again, while the
   play's last moments still sound. The game waits for each command, so a slow "play" holds the
   whole game up for that long. */
static void loop_timing(void)
{
    LARGE_INTEGER t0;
    double first, again, worst = 0.0;
    int i, ok;

    QueryPerformanceCounter(&t0);
    number_of("status cdaudio length track 2");
    number_of("status cdaudio position track 2");
    ok = send_to("play cdaudio from 1107613 to 1108613 ", NULL) == 0;
    first = ms_since(t0);
    for (i = 0; i < 3; i++) {
        Sleep(1000);   /* the game's timer: the track's length */
        QueryPerformanceCounter(&t0);
        number_of("status cdaudio length track 2");
        number_of("status cdaudio position track 2");
        if (send_to("play cdaudio from 1107613 to 1108613 ", NULL) != 0)
            ok = 0;
        again = ms_since(t0);
        if (again > worst)
            worst = again;
    }
    answer_is("stop cdaudio", "");
    check(ok && first < LOOP_LIMIT_MS && worst < LOOP_LIMIT_MS, "the game's three commands take "
          "%.1f ms at the first play and at most %.1f ms at each of 3 loops (limit %d ms)", first,
          worst, LOOP_LIMIT_MS);
}

/* check 4 */
static void check_music(HMODULE real, HMODULE proxy, const char *proxy_path)
{
    static const struct {
        const char *name;
        double seconds, hz;
    } tones[] = {{"track02.wav", 1.0, 440}, {"track03.wav", 0.6, 660}, {"track05.wav", 0.3, 880}};
    char dir[MAX_PATH], path[MAX_PATH + 32], answer[64];
    WIN32_FIND_DATAA fd;
    WNDCLASSA wc;
    HANDLE h;
    DWORD t0, t1, paused, p1, p2, p3, others = 0;
    UINT flag, flag2, i;
    LPARAM device;
    MCIERROR r;
    int ok = 1;

    if (((GETNUMDEVS)get(real, "waveOutGetNumDevs"))() == 0) {
        printf("  (this PC has no sound output: the music checks are left out)\n");
        return;
    }
    g_mci = (MCISENDSTRINGA)get(proxy, "mciSendStringA");
    strcpy(dir, proxy_path);
    strcpy(strrchr(dir, '\\') + 1, "MUSIC");   /* [music] folder's default, next to the DLL */
    if (!CreateDirectoryA(dir, NULL)) {
        if (GetLastError() != ERROR_ALREADY_EXISTS) {
            check(0, "the folder %s can be made", dir);
            return;
        }
        sprintf(path, "%s\\*", dir);
        h = FindFirstFileA(path, &fd);
        if (h != INVALID_HANDLE_VALUE) {
            do
                if (strcmp(fd.cFileName, ".") && strcmp(fd.cFileName, ".."))
                    others++;
            while (FindNextFileA(h, &fd));
            FindClose(h);
        }
        if (others) {
            check(0, "%s is empty (the test writes its tones there and deletes them after: "
                  "move its files away)", dir);
            return;
        }
    }
    for (i = 0; i < 3; i++) {
        sprintf(path, "%s\\%s", dir, tones[i].name);
        ok &= write_tone(path, tones[i].seconds, tones[i].hz);
    }
    check(ok, "test tones written to %s: track02.wav (1.0 s, 440 Hz), track03.wav (0.6 s, "
          "660 Hz), track05.wav (0.3 s, 880 Hz; there is no track04.wav)", dir);
    memset(&wc, 0, sizeof wc);
    wc.lpfnWndProc = DefWindowProcA;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "proxytest";
    RegisterClassA(&wc);
    g_window = CreateWindowExA(0, "proxytest", "", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL,
                               wc.hInstance, NULL);
    check(g_window != NULL, "a window of the test receives the notifications");
    if (!ok || !g_window)
        goto clean;

    printf("  -- the disc the DLL acts as\n");
    answer_is("open cdaudio wait", "1");
    error_is("open cdaudio", MCIERR_DEVICE_OPEN);
    answer_is("set cdaudio time format milliseconds", "");
    answer_is("status cdaudio number of tracks", "3");
    answer_is("status cdaudio type track 1", "other");
    answer_is("status cdaudio position track 1", "2000");
    answer_is("status cdaudio length track 1", "1105613");
    answer_is("status cdaudio type track 2", "audio");
    answer_is("status cdaudio position track 2", "1107613");
    answer_is("status cdaudio length track 2", "1000");
    answer_is("status cdaudio position track 3", "1108613");
    answer_is("status cdaudio length track 3", "600");
    error_is("status cdaudio length track 4", MCIERR_OUTOFRANGE);
    answer_is("status cdaudio length", "1107213");
    answer_is("status cdaudio mode", "stopped");
    answer_is("info cdaudio product", "CD audio from files (ncport WINMM.dll)");

    printf("  -- a play as NC.EXE sends it, with a pause in it\n");
    t0 = GetTickCount();
    answer_is("play cdaudio from 1107613 to 1108613 ", "");
    answer_is("status cdaudio mode", "playing");
    Sleep(300);
    p1 = number_of("status cdaudio position");
    check(p1 >= TRACK2_AT + 100 && p1 <= TRACK2_AT + 400,
          "0.3 s after the start the position is %lu: track 2 at %ld ms", p1,
          (long)(p1 - TRACK2_AT));
    answer_is("pause cdaudio", "");
    t1 = GetTickCount();
    answer_is("status cdaudio mode", "paused");
    p1 = number_of("status cdaudio position");
    Sleep(300);
    p2 = number_of("status cdaudio position");
    check(p1 == p2 && p1 > TRACK2_AT, "paused, the position stays: %lu, and 0.3 s later %lu", p1,
          p2);
    answer_is("resume cdaudio", "");
    paused = GetTickCount() - t1;
    Sleep(100);
    p3 = number_of("status cdaudio position");
    check(p3 > p2, "resumed, the position moves on: %lu", p3);
    ok = wait_stopped(3000);
    t1 = GetTickCount() - t0 - paused;
    check(ok && t1 >= 900 && t1 <= 1700,
          "the play ends by itself, after %lu ms of playing (the track lasts 1000 ms)", t1);
    answer_is("status cdaudio position", "1108613");

    printf("  -- a play from one track into the next, with notify\n");
    t0 = GetTickCount();
    r = send_to("play cdaudio from 1108113 to 1108913 notify", g_window);
    check(r == 0, "\"play cdaudio from 1108113 to 1108913 notify\" (track 2 at 0.5 s to track 3 "
          "at 0.3 s): %s", mci_error(r));
    answer_is("status cdaudio current track", "2");
    flag = wait_notify(3000, &device);
    t1 = GetTickCount() - t0;
    check(flag == MCI_NOTIFY_SUCCESSFUL && device == 1 && t1 >= 700 && t1 <= 1600,
          "the window is told \"%s\" (device %ld) after %lu ms (the play lasts 800 ms)",
          notify_name(flag), (long)device, t1);
    answer_is("status cdaudio current track", "3");
    answer_is("status cdaudio position", "1108913");

    printf("  -- notifications when a play is cut short\n");
    send_to("play cdaudio from 1107613 notify", g_window);
    Sleep(150);
    answer_is("stop cdaudio", "");
    flag = wait_notify(500, &device);
    check(flag == MCI_NOTIFY_ABORTED, "stopped: the play's window is told \"%s\"",
          notify_name(flag));
    send_to("play cdaudio from 1107613 notify", g_window);
    Sleep(100);
    t0 = GetTickCount();
    r = send_to("play cdaudio from 1108613 notify", g_window);
    flag = wait_notify(500, &device);
    flag2 = wait_notify(3000, &device);
    t1 = GetTickCount() - t0;
    check(r == 0 && flag == MCI_NOTIFY_ABORTED && flag2 == MCI_NOTIFY_SUCCESSFUL && t1 >= 500 &&
          t1 <= 1400, "a new play: the first play is told \"%s\", the new one \"%s\" after %lu ms "
          "(track 3 lasts 600 ms)", notify_name(flag), notify_name(flag2), t1);
    send_to("play cdaudio from 1107613 notify", g_window);
    Sleep(100);
    answer[0] = 0;
    r = g_mci("status cdaudio mode notify", answer, sizeof answer, g_window);
    flag = wait_notify(500, &device);
    flag2 = wait_notify(500, &device);
    check(r == 0 && strcmp(answer, "playing") == 0 && flag == MCI_NOTIFY_SUPERSEDED &&
          flag2 == MCI_NOTIFY_SUCCESSFUL, "\"status cdaudio mode notify\" during that play: "
          "\"%s\"; the play is told \"%s\", the status \"%s\"", answer, notify_name(flag),
          notify_name(flag2));
    answer_is("stop cdaudio", "");
    flag = wait_notify(300, &device);
    check(flag == 0, "so stopping that play tells nobody: %s", notify_name(flag));

    printf("  -- the game's loop: the same play again when its time is up\n");
    loop_timing();

    printf("  -- wait, seek, and a play from where the device stands\n");
    t0 = GetTickCount();
    answer_is("play cdaudio from 1107613 to 1107913 wait", "");
    t1 = GetTickCount() - t0;
    check(t1 >= 250 && t1 <= 1000, "\"play ... wait\" returns when the play is over: after %lu ms "
          "(the play lasts 300 ms)", t1);
    answer_is("seek cdaudio to 1108913", "");
    answer_is("status cdaudio current track", "3");
    t0 = GetTickCount();
    answer_is("play cdaudio wait", "");
    t1 = GetTickCount() - t0;
    check(t1 >= 250 && t1 <= 1000, "\"play cdaudio wait\" plays on from there to the end of the "
          "disc: %lu ms (300 ms)", t1);
    answer_is("status cdaudio position", "1109213");

    printf("  -- errors\n");
    error_is("play cdaudio from 5000", MCIERR_OUTOFRANGE);   /* inside the data track */
    error_is("play cdaudio from 1109213", MCIERR_OUTOFRANGE);   /* the end of the disc */
    error_is("play cdaudio from 1108000 to 1107700", MCIERR_OUTOFRANGE);
    error_is("play cdaudio from soon", MCIERR_BAD_INTEGER);
    error_is("status cdaudio length track two", MCIERR_BAD_INTEGER);
    error_is("status cdaudio colour", MCIERR_UNRECOGNIZED_KEYWORD);
    error_is("eject cdaudio", MCIERR_UNRECOGNIZED_COMMAND);
    r = g_mci("status cdaudio position track 2", answer, 4, NULL);
    check(r == MCIERR_PARAM_OVERFLOW, "an answer too long for the caller's 4 bytes: %s",
          mci_error(r));
    answer_is("setaudio cdaudio volume to 500", "");

    printf("  -- close, and after it\n");
    answer_is("close cdaudio", "");
    check_mci(real, proxy, "status cdaudio mode");   /* no longer ours: Windows answers it */
    answer_is("open cdaudio alias music wait", "1");
    answer_is("status music number of tracks", "3");
    answer_is("close music", "");
    g_music_tested = 1;

clean:
    if (g_window)
        DestroyWindow(g_window);
    for (i = 0; i < 3; i++) {
        sprintf(path, "%s\\%s", dir, tones[i].name);
        DeleteFileA(path);
    }
    check(RemoveDirectoryA(dir), "the test tones and their folder are deleted again");
}

/* check 5: the log, read back after the proxy was unloaded; also printed */
static void check_log(const char *dll_path)
{
    char path[MAX_PATH], *slash, *text;
    FILE *f;
    long size;

    strcpy(path, dll_path);
    slash = strrchr(path, '\\');
    strcpy(slash ? slash + 1 : path, "ncport.log");
    f = fopen(path, "rb");
    if (!f) {
        check(0, "the log %s is there", path);
        return;
    }
    fseek(f, 0, SEEK_END);
    size = ftell(f);
    fseek(f, 0, SEEK_SET);
    text = (char *)calloc(1, (size_t)size + 1);
    if (!text || fread(text, 1, (size_t)size, f) != (size_t)size) {
        fclose(f);
        check(0, "the log %s can be read", path);
        return;
    }
    fclose(f);
    check(strstr(text, "loaded into") && strstr(text, "proxytest.exe") != NULL,
          "the log names the host program");
    check(strstr(text, "host: not NC.EXE 1.0") && !strstr(text, "patch "),
          "the log says the host is not NC.EXE, and no patch was applied");
    if (g_music_tested)
        check(strstr(text, "music: tracks 2 to 3 from") &&
              strstr(text, "track05.wav and any later file are not used") &&
              strstr(text, "music: play from track 02 at 0:00.500 to track 03 at 0:00.300") &&
              strstr(text, "music: paused at track 02") && strstr(text, "music: resumed at track 02") &&
              strstr(text, "music: the play has ended (track 02 at 0:01.000)") &&
              strstr(text, "music: stopped at") && strstr(text, "music: closed") &&
              strstr(text, "as \"music\"") && strstr(text, "[music files]") != NULL,
              "the log has the music lines: the tracks found, track05.wav left out, the plays, "
              "the pause, the ends, the stop, the close, the alias");
    check(strstr(text, "calls into WINMM") && strstr(text, "timeGetTime") != NULL,
          "the log lists the call counts");
    check(strstr(text, "end: the DLL is being unloaded") != NULL, "the log ends with the unload");
    printf("\n%s:\n%s", path, text);
    free(text);
}

/* ---------------------------------------------------------------- check 6: peruser.c */

#define TEST_KEY L"Software\\NCPortTest"

static void map_case(HKEY root, const char *sub, int expect, const char *expect_sub)
{
    char out[300] = "";
    HKEY new_root = NULL;
    int r = ncp_settings_map(root, sub, &new_root, out, sizeof out);

    if (expect)
        check(r && new_root == HKEY_CURRENT_USER && strcmp(out, expect_sub) == 0,
              "%s\\%s goes to HKCU\\%s", root == HKEY_LOCAL_MACHINE ? "HKLM" : "HKCU", sub, out);
    else
        check(!r, "%s\\%s stays where it is", root == HKEY_LOCAL_MACHINE ? "HKLM" : "HKCU",
              sub ? sub : "(no path)");
}

/* a value of the test key, read the way the game reads it (the ANSI function) */
static DWORD read_value(const WCHAR *key, const char *name, BYTE *data, DWORD size, DWORD *type)
{
    HKEY k;
    LONG r;

    if (RegOpenKeyExW(HKEY_CURRENT_USER, key, 0, KEY_READ, &k) != ERROR_SUCCESS)
        return 0;
    r = RegQueryValueExA(k, name, NULL, type, data, &size);
    RegCloseKey(k);
    return r == ERROR_SUCCESS ? size : 0;
}

static void set_value(const WCHAR *key, const char *name, DWORD type, const void *data, DWORD size)
{
    HKEY k;

    if (RegCreateKeyExW(HKEY_CURRENT_USER, key, 0, NULL, 0, KEY_WRITE, NULL, &k, NULL) ==
        ERROR_SUCCESS) {
        RegSetValueExA(k, name, 0, type, (const BYTE *)data, size);  /* as the game writes */
        RegCloseKey(k);
    }
}

static int key_exists(const WCHAR *key)
{
    HKEY k;

    if (RegOpenKeyExW(HKEY_CURRENT_USER, key, 0, KEY_READ, &k) != ERROR_SUCCESS)
        return 0;
    RegCloseKey(k);
    return 1;
}

static void check_settings(void)
{
    static const NCP_REG_PLACE from[] = {
        {"test place 1 (as the machine key)", HKEY_CURRENT_USER, TEST_KEY L"\\old1"},
        {"test place 2 (missing)", HKEY_CURRENT_USER, TEST_KEY L"\\nothing"},
        {"test place 3 (as UAC's per-user copy)", HKEY_CURRENT_USER, TEST_KEY L"\\old3"},
    };
    static const NCP_REG_PLACE none[] = {
        {"test place (missing)", HKEY_CURRENT_USER, TEST_KEY L"\\nothing"},
    };
    BYTE keys[72], back[200];
    DWORD one = 1, type, n;
    int i, copied;

    printf("  -- which registry calls are the game's settings\n");
    map_case(HKEY_LOCAL_MACHINE, "SOFTWARE\\Activision\\Nightmare Creatures", 1,
             "Software\\Activision\\Nightmare Creatures");
    map_case(HKEY_LOCAL_MACHINE, "SOFTWARE\\Activision\\Nightmare Creatures\\VideoMode", 1,
             "Software\\Activision\\Nightmare Creatures\\VideoMode");
    map_case(HKEY_LOCAL_MACHINE, "software\\activision\\NIGHTMARE CREATURES\\HAL", 1,
             "Software\\Activision\\Nightmare Creatures\\HAL");
    map_case(HKEY_LOCAL_MACHINE, "SOFTWARE\\Activision\\Nightmare Creatures II", 0, NULL);
    map_case(HKEY_LOCAL_MACHINE, "SOFTWARE\\Activision", 0, NULL);
    map_case(HKEY_LOCAL_MACHINE, "SOFTWARE\\Microsoft\\DirectX", 0, NULL);
    map_case(HKEY_CURRENT_USER, "SOFTWARE\\Activision\\Nightmare Creatures", 0, NULL);
    map_case(HKEY_LOCAL_MACHINE, NULL, 0, NULL);

    printf("  -- the one-time copy of old settings (test keys in HKCU\\Software\\NCPortTest)\n");
    RegDeleteTreeW(HKEY_CURRENT_USER, TEST_KEY);
    for (i = 0; i < 72; i++)
        keys[i] = (BYTE)(i * 37 + 0x80);  /* binary bytes, many above 0x7F, as the game's */
    set_value(TEST_KEY L"\\old1\\VideoMode", "Mode", REG_SZ, "640x480", 8);
    set_value(TEST_KEY L"\\old1\\Control", "Keyboard", REG_MULTI_SZ, keys, 72);
    set_value(TEST_KEY L"\\old1\\HAL", "EnableHAL", REG_DWORD, &one, 4);
    set_value(TEST_KEY L"\\old3\\VideoMode", "Mode", REG_SZ, "800x600", 8);
    set_value(TEST_KEY L"\\old3\\Sound", "CD", REG_MULTI_SZ, "\x50", 1);
    copied = ncp_settings_copy_old(HKEY_CURRENT_USER, TEST_KEY L"\\new", from, 3);
    check(copied == 5, "5 values copied from the two places that exist (%d)", copied);
    n = read_value(TEST_KEY L"\\new\\VideoMode", "Mode", back, sizeof back, &type);
    check(n == 8 && strcmp((char *)back, "800x600") == 0,
          "a value in both places: the later place wins (Mode = \"%s\")", n ? (char *)back : "");
    /* Binary bytes stored as REG_MULTI_SZ, as the game stores them: Windows converts them to
       Unicode text and back, and may then give a byte more than was written (B45). The copy
       must hold exactly the bytes the game wrote, as REG_BINARY. */
    n = read_value(TEST_KEY L"\\new\\Control", "Keyboard", back, sizeof back, &type);
    check(n == 72 && type == REG_BINARY && memcmp(back, keys, 72) == 0,
          "72 binary bytes the game's way (REG_MULTI_SZ): the copy is REG_BINARY with exactly "
          "those bytes (%lu bytes, type %lu)", n, type);
    n = read_value(TEST_KEY L"\\new\\Sound", "CD", back, sizeof back, &type);
    check(n == 1 && type == REG_BINARY && back[0] == 0x50,
          "Sound\\CD, 1 byte the game's way: the copy is REG_BINARY, 1 byte (%lu bytes)", n);
    {
        BYTE before[200];
        DWORD m = read_value(TEST_KEY L"\\old3\\Sound", "CD", before, sizeof before, &type);
        printf("        (the old Sound\\CD reads back as %lu byte%s: Windows' own conversion)\n",
               m, m == 1 ? "" : "s");
    }
    n = read_value(TEST_KEY L"\\new\\HAL", "EnableHAL", back, sizeof back, &type);
    check(n == 4 && type == REG_DWORD && *(DWORD *)back == 1, "HAL\\EnableHAL = 1 copied");
    set_value(TEST_KEY L"\\old3\\VideoMode", "Mode", REG_SZ, "1024x768", 9);
    copied = ncp_settings_copy_old(HKEY_CURRENT_USER, TEST_KEY L"\\new", from, 3);
    n = read_value(TEST_KEY L"\\new\\VideoMode", "Mode", back, sizeof back, &type);
    check(copied == -1 && n == 8 && strcmp((char *)back, "800x600") == 0,
          "when the per-user key exists, nothing is copied again (%d; Mode still \"%s\")",
          copied, n ? (char *)back : "");
    copied = ncp_settings_copy_old(HKEY_CURRENT_USER, TEST_KEY L"\\empty", none, 1);
    check(copied == 0 && !key_exists(TEST_KEY L"\\empty"),
          "with no old settings anywhere, the per-user key is not made (the game makes it)");
    RegDeleteTreeW(HKEY_CURRENT_USER, TEST_KEY);   /* the key, its values and its folders */
    check(!key_exists(TEST_KEY), "the test keys are removed");
}

static int write_file(const WCHAR *path, const char *text)
{
    HANDLE h = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
    DWORD done = 0;

    if (h == INVALID_HANDLE_VALUE)
        return 0;
    WriteFile(h, text, (DWORD)strlen(text), &done, NULL);
    CloseHandle(h);
    return 1;
}

/* the file's text, or "" if it cannot be read */
static const char *file_text(const WCHAR *path)
{
    static char text[64];
    HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD done = 0;

    text[0] = 0;
    if (h != INVALID_HANDLE_VALUE) {
        ReadFile(h, text, sizeof text - 1, &done, NULL);
        text[done] = 0;
        CloseHandle(h);
    }
    return text;
}

static void remove_tree(const WCHAR *folder)
{
    WIN32_FIND_DATAW f;
    WCHAR pattern[MAX_PATH], path[MAX_PATH];
    HANDLE h;

    swprintf(pattern, MAX_PATH, L"%ls\\*", folder);
    h = FindFirstFileW(pattern, &f);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (!wcscmp(f.cFileName, L".") || !wcscmp(f.cFileName, L".."))
                continue;
            swprintf(path, MAX_PATH, L"%ls\\%ls", folder, f.cFileName);
            if (f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)
                remove_tree(path);
            else
                DeleteFileW(path);
        } while (FindNextFileW(h, &f));
        FindClose(h);
    }
    RemoveDirectoryW(folder);
}

static void save_case(const char *path, int expect, const WCHAR *expect_path, const char *what)
{
    WCHAR out[MAX_PATH] = L"";
    char shown[3 * MAX_PATH];
    int r = ncp_saves_map(path, out, MAX_PATH);

    check(expect ? r && _wcsicmp(out, expect_path) == 0 : !r, "%s: %s%s", what,
          r ? "goes to " : "stays", r ? ncp_utf8(out, shown, sizeof shown) : "");
}

static void check_saves(void)
{
    WCHAR temp[MAX_PATH], root[MAX_PATH], game[MAX_PATH], local[MAX_PATH], store[MAX_PATH],
        saves[MAX_PATH], path[MAX_PATH], expect[MAX_PATH], old_local[MAX_PATH];
    char game_a[MAX_PATH], other_a[MAX_PATH], path_a[MAX_PATH], shown[3 * MAX_PATH];
    DWORD had_local;
    HANDLE h;
    DWORD done;
    int ok;

    printf("  -- which files are the game's saves, and the one-time copy of old saves\n");
    GetTempPathW(MAX_PATH, temp);
    swprintf(root, MAX_PATH, L"%lsncport_test_%lu", temp, GetCurrentProcessId());
    swprintf(game, MAX_PATH, L"%ls\\Game Folder", root);
    swprintf(local, MAX_PATH, L"%ls\\LocalAppData", root);
    /* a saves folder two levels deep, its name with a character outside every ANSI code page */
    swprintf(saves, MAX_PATH, L"%ls\\Saves \x2713\\NC", root);
    CreateDirectoryW(root, NULL);
    CreateDirectoryW(game, NULL);
    CreateDirectoryW(local, NULL);
    /* UAC's per-user copy of the game folder, found through %LOCALAPPDATA% (set for this test) */
    swprintf(store, MAX_PATH, L"%ls\\VirtualStore%ls", local, game + 2);
    swprintf(path, MAX_PATH, L"%ls\\VirtualStore", local);
    CreateDirectoryW(path, NULL);
    {
        WCHAR part[MAX_PATH];
        size_t i, n = wcslen(store);
        for (i = 0; i <= n; i++) {
            part[i] = store[i];
            if (store[i] == L'\\' || !store[i]) {
                part[i] = 0;
                CreateDirectoryW(part, NULL);
                part[i] = store[i];
            }
        }
    }
    had_local = GetEnvironmentVariableW(L"LOCALAPPDATA", old_local, MAX_PATH);
    SetEnvironmentVariableW(L"LOCALAPPDATA", local);

    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.0", game);
    write_file(path, "game 0");
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.3", game);
    write_file(path, "game 3");
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.TXT", game);
    write_file(path, "not a save");
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.3", store);
    write_file(path, "store 3");
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.5", store);
    write_file(path, "store 5");

    check(ncp_saves_init(game, saves), "set up with a test game folder and saves folder");
    WideCharToMultiByte(CP_ACP, 0, game, -1, game_a, MAX_PATH, NULL, NULL);
    CharUpperA(game_a);   /* the game upper-cases its paths */
    sprintf(path_a, "%s\\NIGHTMARE.0", game_a);
    swprintf(expect, MAX_PATH, L"%ls\\NIGHTMARE.0", saves);
    save_case(path_a, 1, expect, "the game folder's NIGHTMARE.0 (the first save access)");
    check(GetFileAttributesW(saves) != INVALID_FILE_ATTRIBUTES,
          "the saves folder was made, two levels deep: %s", ncp_utf8(saves, shown, sizeof shown));
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.0", saves);
    check(strcmp(file_text(path), "game 0") == 0, "NIGHTMARE.0 copied from the game folder");
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.3", saves);
    check(strcmp(file_text(path), "store 3") == 0,
          "NIGHTMARE.3, in both places: UAC's per-user copy wins (\"%s\")", file_text(path));
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.5", saves);
    check(strcmp(file_text(path), "store 5") == 0, "NIGHTMARE.5 copied from UAC's copy");
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.TXT", saves);
    check(GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES, "NIGHTMARE.TXT not copied");
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.0", game);
    check(strcmp(file_text(path), "game 0") == 0, "the old save stays in the game folder");

    WideCharToMultiByte(CP_ACP, 0, game, -1, path_a, MAX_PATH, NULL, NULL);
    strcat(path_a, "\\nightmare.5");
    swprintf(expect, MAX_PATH, L"%ls\\nightmare.5", saves);
    save_case(path_a, 1, expect, "nightmare.5 in lower case");
    sprintf(path_a, "%s\\NIGHTMARE.12", game_a);
    swprintf(expect, MAX_PATH, L"%ls\\NIGHTMARE.12", saves);
    save_case(path_a, 1, expect, "NIGHTMARE.12");
    sprintf(path_a, "%s\\.\\NIGHTMARE.1", game_a);
    swprintf(expect, MAX_PATH, L"%ls\\NIGHTMARE.1", saves);
    save_case(path_a, 1, expect, "a path with \\.\\ in it");
    sprintf(path_a, "%s\\NIGHTMARE.TXT", game_a);
    save_case(path_a, 0, NULL, "NIGHTMARE.TXT");
    sprintf(path_a, "%s\\NIGHTMARE.", game_a);
    save_case(path_a, 0, NULL, "NIGHTMARE. with no number");
    sprintf(path_a, "%s\\MAP0\\Map0.001", game_a);
    save_case(path_a, 0, NULL, "a level file");
    sprintf(path_a, "%s\\MAP0\\NIGHTMARE.0", game_a);
    save_case(path_a, 0, NULL, "NIGHTMARE.0 in a folder below the game folder");
    WideCharToMultiByte(CP_ACP, 0, root, -1, other_a, MAX_PATH, NULL, NULL);
    sprintf(path_a, "%s\\NIGHTMARE.0", other_a);
    save_case(path_a, 0, NULL, "NIGHTMARE.0 in another folder");
    save_case("NIGHTMARE.0", 0, NULL, "NIGHTMARE.0 relative to this program's working folder");

    /* write, read and delete through the mapped path, as the hooks do */
    sprintf(path_a, "%s\\NIGHTMARE.4", game_a);
    ok = ncp_saves_map(path_a, path, MAX_PATH);
    h = ok ? CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL)
           : INVALID_HANDLE_VALUE;
    ok = h != INVALID_HANDLE_VALUE && WriteFile(h, "slot 4", 6, &done, NULL) && done == 6;
    if (h != INVALID_HANDLE_VALUE)
        CloseHandle(h);
    swprintf(expect, MAX_PATH, L"%ls\\NIGHTMARE.4", game);
    check(ok && strcmp(file_text(path), "slot 4") == 0 &&
              GetFileAttributesW(expect) == INVALID_FILE_ATTRIBUTES,
          "a save written through it lands in the saves folder, not the game folder");
    check(DeleteFileW(path) && GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES,
          "and is deleted there");

    /* the next start: the folder exists, so nothing is copied again */
    swprintf(path, MAX_PATH, L"%ls\\NIGHTMARE.0", game);
    write_file(path, "game 0 changed");
    check(ncp_saves_init(game, saves), "set up again, as at the next start");
    sprintf(path_a, "%s\\NIGHTMARE.0", game_a);
    swprintf(expect, MAX_PATH, L"%ls\\NIGHTMARE.0", saves);
    save_case(path_a, 1, expect, "NIGHTMARE.0");
    check(strcmp(file_text(expect), "game 0") == 0,
          "the saves folder exists, so the old saves are not copied again");

    /* a relative [saves] folder is taken from the game folder */
    check(ncp_saves_init(game, L"SAVES"), "set up with folder=SAVES");
    swprintf(expect, MAX_PATH, L"%ls\\SAVES\\NIGHTMARE.2", game);
    sprintf(path_a, "%s\\NIGHTMARE.2", game_a);
    save_case(path_a, 1, expect, "with folder=SAVES, NIGHTMARE.2");

    if (ncp_saves_default_folder(path, MAX_PATH, 0))
        check(wcslen(path) > 25 && !_wcsicmp(path + wcslen(path) - 20, L"\\Nightmare Creatures"),
              "the default saves folder would be %s (looked up only)",
              ncp_utf8(path, shown, sizeof shown));
    else
        check(0, "Windows gives the Saved Games folder");

    SetEnvironmentVariableW(L"LOCALAPPDATA", had_local ? old_local : NULL);
    remove_tree(root);
    check(GetFileAttributesW(root) == INVALID_FILE_ATTRIBUTES, "the test folders are removed");
}

/* ---------------------------------------------------------------- 7. timing.c */

static LARGE_INTEGER g_qpf;

static double ms_now(void)
{
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart * 1000.0 / (double)g_qpf.QuadPart;
}

static DWORD start_5000(void)
{
    return 5000;
}

/* `frames` waits of VSync(2) after a first one; returns the total time and the widest frame
   error in ms */
static int g_off;   /* frames of the last run_frames more than 2 ms off */

static double run_frames(int frames, double frame_ms, double *worst)
{
    double t0, prev, now;
    int i;

    ncp_vsync(2);
    t0 = prev = ms_now();
    *worst = 0;
    g_off = 0;
    for (i = 0; i < frames; i++) {
        ncp_vsync(2);
        now = ms_now();
        if (fabs(now - prev - frame_ms) > *worst)
            *worst = fabs(now - prev - frame_ms);
        if (fabs(now - prev - frame_ms) > 2.0)
            g_off++;
        prev = now;
    }
    return prev - t0;
}

static void check_timing(void)
{
    NCP_TIMING_STATS s;
    unsigned long late_before;
    DWORD c0, c1;
    double t0, t1, total, worst, ms;
    int precise, r;

    printf("\n7. the game clock and the frame cap (timing.c)\n");
    QueryPerformanceFrequency(&g_qpf);

    c0 = ncp_game_clock(start_5000);
    check(c0 >= 5000 && c0 <= 5001, "the clock starts at the value given (5000): %lu", c0);
    t0 = ms_now();
    Sleep(1000);
    c1 = ncp_game_clock(start_5000);
    t1 = ms_now();
    ms = (double)(c1 - c0) * 1000.0 / (t1 - t0);
    check(fabs(ms - 960.0) < 1.0, "it counts %.2f units in a second (960: 16 units = 1/60 s, so "
          "%.3f of the game's steps a second; the original 62.5)", ms, ms / 16.0);

    precise = ncp_timing_init(30);
    printf("  (waits with %s)\n", precise ? "a high-resolution timer" : "Sleep and spinning");
    /* Windows may give the processor to another program for a few ms now and then: a frame
       that wakes late is followed by a shorter one, so the rhythm holds. Allowed: 5 % of the
       frames more than 2 ms off. */
    total = run_frames(300, 1000.0 / 30, &worst);
    check(fabs(total - 10000.0) < 5.0, "30 frames a second: 300 frames take %.2f ms (10,000)",
          total);
    check(g_off <= 15, "%d of 300 frames more than 2 ms off 33.33 ms (at most 15; the widest "
          "%.2f ms)", g_off, worst);
    ncp_timing_stats(&s);
    check(s.frames == 301 && s.restarts == 0,
          "301 waits, %lu late by less than a frame, none restarted (%lu)", s.late, s.restarts);

    /* a frame that takes 45 ms: late by less than a frame, so the next one ends 66.7 ms after
       the last wait, as if both frames had been on time */
    late_before = s.late;
    ncp_vsync(2);
    t0 = ms_now();
    Sleep(45);
    ncp_vsync(2);
    ncp_vsync(2);
    ms = ms_now() - t0;
    ncp_timing_stats(&s);
    s.late -= late_before;
    check(s.late == 1 && s.restarts == 0 && fabs(ms - 66.67) < 3.0,
          "a 45 ms frame is late but keeps the rhythm: the next ends at %.2f ms (66.67)", ms);

    /* a frame that takes 90 ms: more than a frame late, so the rhythm starts again from it */
    Sleep(90);
    t0 = ms_now();
    ncp_vsync(2);
    ms = ms_now() - t0;
    ncp_vsync(2);
    t1 = ms_now() - t0;
    ncp_timing_stats(&s);
    check(s.restarts == 1 && ms < 2.0 && fabs(t1 - 33.33) < 3.0,
          "a 90 ms frame restarts the rhythm: no wait (%.2f ms), then a whole frame (%.2f ms)",
          ms, t1);

    t0 = ms_now();
    r = ncp_vsync(0);
    ms = ms_now() - t0;
    check(r == 0 && ms < 1.0, "VSync(0) returns 0 at once (%.3f ms)", ms);

    ncp_timing_init(25);
    total = run_frames(50, 40.0, &worst);
    check(fabs(total - 2000.0) < 5.0 && g_off <= 2,
          "25 frames a second: 50 frames take %.2f ms (2,000), %d more than 2 ms off (widest "
          "%.2f ms)", total, g_off, worst);

    ncp_timing_init(0);
    t0 = ms_now();
    r = ncp_vsync(2);
    ms = ms_now() - t0;
    check(r == 2 && ms < 1.0, "with no cap, VSync(2) returns 2 at once (%.3f ms)", ms);
}

/* The d-pad rule of the patch dpad (pad.h): every position, from a stick at rest and from a
   stick held the other way. */
static void check_dpad(void)
{
    static const struct { unsigned long pov; long x, y; const char *name; } t[] = {
        {0xFFFFFFFF, 123, -45, "centred"}, {0, 123, -1000, "up"}, {4500, 1000, -1000, "up-right"},
        {9000, 1000, -45, "right"}, {13500, 1000, 1000, "down-right"}, {18000, 123, 1000, "down"},
        {22500, -1000, 1000, "down-left"}, {27000, -1000, -45, "left"},
        {31500, -1000, -1000, "up-left"}, {35999, 123, -1000, "just left of up"},
    };
    size_t i;

    printf("\nthe d-pad as stick directions (pad.h)\n");
    for (i = 0; i < sizeof t / sizeof t[0]; i++) {
        long x = 123, y = -45;
        ncp_dpad_fold(t[i].pov, &x, &y);
        check(x == t[i].x && y == t[i].y, "d-pad %s (%lu): X %ld, Y %ld (stick at 123, -45)",
              t[i].name, t[i].pov, x, y);
    }
}

/* The XInput pad rules of the patch gamepad (pad.h). */
static void check_xinput(void)
{
    NCP_XSTATE s;
    unsigned char b[12];
    unsigned long tab[18];
    long x, y;
    unsigned char bx, by;
    int i, held;

    printf("\nXInput pads (pad.h)\n");
    memset(&s, 0, sizeof s);
    s.buttons = NCP_X_A | NCP_X_START | NCP_X_RSTICK;
    s.left_trigger = 29;
    s.right_trigger = 30;
    ncp_x_buttons(&s, b);
    for (i = 0, held = 0; i < 12; i++)
        held |= (b[i] ? 1 : 0) << i;
    check(held == (1 | 1 << 7 | 1 << 9 | 1 << 11), "A, Start, right stick click, triggers 29 and "
          "30: buttons 1, 8, 10, 12 held (mask %03X)", held);
    check(ncp_x_pov(0) == 0xFFFF && ncp_x_pov(NCP_X_UP) == 0 &&
          ncp_x_pov(NCP_X_DOWN | NCP_X_LEFT) == 22500 && ncp_x_pov(NCP_X_LEFT | NCP_X_RIGHT) == 0xFFFF,
          "d-pad angles: none 0xFFFF, up 0, down-left 22500, left+right cancel");
    ncp_x_stick(7000, 0, 7849, 1000, &x, &y);
    check(x == 0 && y == 0, "inside the dead zone: at rest (%ld, %ld)", x, y);
    ncp_x_stick(32767, 0, 7849, 1000, &x, &y);
    check(x == 1000 && y == 0, "full right: (%ld, %ld)", x, y);
    ncp_x_stick(0, -32768, 7849, 1000, &x, &y);
    check(x == 0 && y == -1000, "full down: (%ld, %ld)", x, y);
    ncp_x_stick((short)((7849 + 32767) / 2), 0, 7849, 1000, &x, &y);
    check(x >= 499 && x <= 501, "half way between dead zone and edge: %ld (500)", x);
    ncp_x_stick(23170, 23170, 7849, 1000, &x, &y);
    check(x >= 700 && x <= 710 && x == y, "full diagonal: (%ld, %ld), about 707 each", x, y);
    ncp_x_stick_ps1(0, 0, 7849, &bx, &by);
    check(bx == 0x80 && by == 0x80, "PS1 bytes at rest: %02X %02X (80 80)", bx, by);
    ncp_x_stick_ps1(-32768, 0, 7849, &bx, &by);
    check(bx == 0 && by == 0x80, "PS1 bytes full left: %02X %02X (00 80)", bx, by);
    ncp_x_stick_ps1(0, -32768, 7849, &bx, &by);
    check(bx == 0x80 && by == 0xFF, "PS1 bytes full down: %02X %02X (80 FF)", bx, by);
    ncp_x_stick_ps1(-23170, 23170, 7849, &bx, &by);
    check(bx <= 1 && by <= 1, "PS1 bytes full up-left diagonal reach the corner: %02X %02X (00 00)",
          bx, by);
    ncp_x_stick_ps1((short)((7849 + 32767) / 2), 0, 7849, &bx, &by);
    check(bx >= 0xBF && bx <= 0xC1 && by == 0x80, "PS1 bytes half right: %02X %02X (C0 80)", bx,
          by);
    /* the saved 1997 defaults, as the registry holds them (docs/engine/controls.md 4.2) */
    {
        static const unsigned long saved[9] = {0x040080FF, 0x010080FF, 0x020080FF, 0x050080FF,
            0x070080FF, 0x080080FF, 0x030080FF, 0x060080FF, 0x0A0080FF};
        memcpy(tab, saved, sizeof saved);
        tab[9] = 0;
        check(ncp_joy_is_old_default(tab), "the 1997 joypad defaults are recognised");
        ncp_joy_set_modern(tab, 0);
        check(tab[0] == 0x030080FF && tab[3] == 0x040080FF && tab[6] == 0x0C0080FF &&
              tab[7] == 0x0B0080FF && tab[8] == 0x070080FF && tab[9] == 0,
              "modern layout: Strike X (3), Jump Y (4), Use Item RT (12), Browse LT (11), Map "
              "Back (7); entry 9 untouched");
        check(!ncp_joy_is_old_default(tab), "a changed table is not taken for the defaults");
        ncp_joy_set_modern(tab, 2);
        check(tab[1] == 0x010082FF, "on joystick 3 the code carries it: %08lX", tab[1]);
    }
}

/* The vibration rules of the patch gamepad (pad.h): PS1 Japan's design. */
static void check_rumble(void)
{
    NCP_RUMBLE r;
    unsigned short l, rr;
    int n;

    printf("\nvibration after PS1 Japan (pad.h)\n");
    memset(&r, 0, sizeof r);
    ncp_rumble_frame(&r, 100, &l, &rr);
    check(l == 0 && rr == 0, "nothing running: motors off (%u, %u)", l, rr);
    ncp_rumble_start(&r, 6, 0, 3);
    ncp_rumble_frame(&r, 100, &l, &rr);
    check(l == 0 && rr == 65535, "item use (6): only the small motor (%u, %u)", l, rr);
    ncp_rumble_start(&r, 11, 0, 0);
    ncp_rumble_frame(&r, 100, &l, &rr);
    check(l == 0xF0 * 257 && rr == 0, "a gun (11, 0xF0) is stronger: big motor only (%u, %u)", l,
          rr);
    ncp_rumble_stop(&r, 11);
    ncp_rumble_frame(&r, 100, &l, &rr);
    check(l == 0 && rr == 65535, "the gun stopped: item use again, its 3rd frame (%u, %u)", l, rr);
    ncp_rumble_frame(&r, 100, &l, &rr);
    check(l == 0 && rr == 0, "item use's 3 frames over: off (%u, %u)", l, rr);
    ncp_rumble_start(&r, 10, 200, 0);
    for (n = 0; n < 40; n++) {
        ncp_rumble_frame(&r, 50, &l, &rr);
        if (!l)
            break;
    }
    check(n > 10 && n < 30, "a hit (10) at 200 fades out in %d frames (x 100/128 a frame)", n);
    ncp_rumble_start(&r, 7, 0, 0);
    ncp_rumble_frame(&r, 50, &l, &rr);
    check(l == 0xB4 * 257 / 2 && rr == 65535 / 2, "death (7) at 50 %%: (%u, %u)", l, rr);
}

static void check_port_menu(void)
{
    char text[40];

    printf("\nthe Port Options screen's texts and frame rates (portmenu.h)\n");
    ncp_switch_text(text, sizeof text, "Hit Counter Fix", 1);
    check(strcmp(text, "Hit Counter Fix : On") == 0, "a switch that is on: \"%s\"", text);
    ncp_switch_text(text, sizeof text, "Combo Damage Fix", 0);
    check(strcmp(text, "Combo Damage Fix : Off") == 0, "a switch that is off: \"%s\"", text);
    ncp_switch_text(text, 12, "Lower Res On Crash", 1);
    check(strlen(text) == 11, "a text longer than its buffer is cut, not written past it: \"%s\"",
          text);
    check(ncp_next_fps(30) == 25, "Frame Rate 30 -> %d (25)", ncp_next_fps(30));
    check(ncp_next_fps(25) == 30, "Frame Rate 25 -> %d (30)", ncp_next_fps(25));
    check(ncp_next_fps(60) == 30, "Frame Rate 60 (from ncport.ini) -> %d (30)", ncp_next_fps(60));

    {
        unsigned char glyph[256] = {0};
        glyph['A'] = 10; glyph['b'] = 7; glyph[' '] = 4;
        check(ncp_text_width(glyph, "Ab A", 0) == 31, "a row's width: the characters' widths added (%d, 31)",
              ncp_text_width(glyph, "Ab A", 0));
        check(ncp_text_width(glyph, "Ab A", 1) == 62, "twice that in the 640-wide menus (%d)",
              ncp_text_width(glyph, "Ab A", 1));
        check(ncp_center_x(640, 62) == 289 && ncp_center_x(320, 321) == 0,
              "x = (screen - width) / 2, toward 0 (%d, %d)", ncp_center_x(640, 62), ncp_center_x(320, 321));
    }

    printf("\nthe Modern Engine page (portmenu.h)\n");
    {
        NCP_ENGINE e = {0, 0, 0, 0, 0, 0, 0};
        ncp_value_text(text, sizeof text, "Picture", "Modern", "Next Start");
        check(strcmp(text, "Picture : Modern (Next Start)") == 0, "a row with a note: \"%s\"", text);
        ncp_value_text(text, sizeof text, "Sound", "Surround", "");
        check(strcmp(text, "Sound : Surround") == 0, "a row without one: \"%s\"", text);
        check(ncp_engine_original(&e), "all 0 is the 1997 game");
        ncp_engine_switch(&e, NCP_E_BLEND);
        check(e.pic == 1 && e.blend == 1 && ncp_engine_blend(&e),
              "Blending chosen with the original picture turns the picture on too (pic %d blend %d)",
              e.pic, e.blend);
        ncp_engine_switch(&e, NCP_E_PIC);
        check(!e.pic && !ncp_engine_blend(&e) && ncp_engine_original(&e),
              "the picture off: blending no longer counts, the page is original again");
        ncp_engine_switch(&e, NCP_E_MOTION);
        check(e.pic && ncp_engine_motion(&e), "Motion chosen turns the picture on too");
        ncp_engine_switch(&e, NCP_E_SOUND);
        ncp_engine_switch(&e, NCP_E_SOUND);
        check(e.sound == 2, "Sound: Original -> Modern -> Surround (%d)", e.sound);
        ncp_engine_switch(&e, NCP_E_SOUND);
        check(e.sound == 0, "... -> Original again (%d)", e.sound);
        ncp_engine_switch(&e, NCP_E_QS);
        ncp_engine_switch(&e, NCP_E_SOUND);
        check(!ncp_engine_original(&e), "quick save and the mixer on: not original");
        ncp_engine_switch(&e, NCP_E_ORIGINAL);
        check(!e.pic && !e.blend && !e.motion && !e.sound && !e.qs,
              "Set All To Original puts every value back to 0");
        ncp_engine_switch(&e, NCP_E_SHARP);
        check(e.pic && ncp_engine_sharp(&e), "Sprites: Sharp chosen turns the picture on too");
        ncp_engine_switch(&e, NCP_E_EDGES);
        check(ncp_engine_edges(&e) && ncp_engine_sharp(&e), "HUD: Wide chosen, Sprites stay sharp");
        ncp_engine_switch(&e, NCP_E_PIC);
        check(!ncp_engine_sharp(&e) && !ncp_engine_edges(&e) && ncp_engine_original(&e),
              "the picture off: Sprites and HUD no longer count");
        ncp_engine_switch(&e, NCP_E_PIC);
        ncp_engine_switch(&e, NCP_E_ORIGINAL);
        check(!e.pic && !e.sharp && !e.edges, "Set All To Original clears Sprites and HUD too");
    }
}

int main(int argc, char **argv)
{
    char system_path[MAX_PATH + 16], proxy_path[MAX_PATH];
    HMODULE real, proxy;
    UINT n;

    if (argc != 2) {
        printf("usage: proxytest <path of our WINMM.dll>\n");
        return 2;
    }
    if (!GetFullPathNameA(argv[1], MAX_PATH, proxy_path, NULL)) {
        printf("bad path %s\n", argv[1]);
        return 2;
    }
    n = GetSystemDirectoryA(system_path, MAX_PATH);
    strcpy(system_path + n, "\\winmm.dll");

    printf("system: %s\nproxy:  %s\n\n", system_path, proxy_path);
    real = LoadLibraryA(system_path);
    check(real != NULL, "the system's winmm.dll loads (%p)", (void *)real);
    proxy = LoadLibraryA(proxy_path);
    check(proxy != NULL, "the proxy loads (%p)", (void *)proxy);
    if (!real || !proxy)
        return 1;
    check(proxy != real, "the proxy is a module of its own, not the system's DLL again");
    if (proxy == real)
        return 1;

    check_exports(real, proxy);
    check_calls(real, proxy);
    check_music(real, proxy, proxy_path);
    check(FreeLibrary(proxy), "the proxy unloads");
    check_log(proxy_path);
    printf("\nwhere the settings and saves go (peruser.c)\n");
    check_settings();
    check_saves();
    check_timing();
    check_dpad();
    check_xinput();
    check_rumble();
    check_port_menu();

    printf("\n%d checks, %d failed\n", g_checks, g_failed);
    return g_failed ? 1 : 0;
}
