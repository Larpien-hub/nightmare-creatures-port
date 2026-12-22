/* fakepad.c - a stand-in XInput pad for testing the port without a real one (a test aid).

   Built by `port\build.py tools` as port\build\fakepad.dll. It exports the three XInput functions
   the port's gamepad patch uses (XInputGetState, XInputSetState, XInputGetCapabilities). The
   proxy loads it instead of Windows' XInput when ncport.ini has [input] xinput_dll = its full
   path. It plays a script and writes what the game asks of the motors:

   * the script: fakepad.txt next to the DLL, one line per input,
         FROM TO CONTROL [VALUE]
     FROM and TO in seconds since the DLL was loaded (the game's start, within a few
     hundredths), CONTROL one of A B X Y LB RB BACK START LS RS UP DOWN LEFT RIGHT (buttons),
     LT RT (triggers, VALUE 0..255, default 255), LX LY RX RY (sticks, VALUE -32768..32767, up
     positive). Lines starting with # are notes. Pad 1 is connected all the time; the other
     three are not.
   * the log: fakepad.log next to the DLL: the script as read, then every change of the motor
     speeds asked through XInputSetState, with the time.

   Only for the developer's runs: a real pad needs nothing of this. */
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

/* plain export names, as Windows' XInput has them (a 32-bit __stdcall name is decorated) */
#pragma comment(linker, "/EXPORT:XInputGetState=_XInputGetState@8")
#pragma comment(linker, "/EXPORT:XInputSetState=_XInputSetState@8")
#pragma comment(linker, "/EXPORT:XInputGetCapabilities=_XInputGetCapabilities@12")

typedef struct { DWORD packet; WORD buttons; BYTE lt, rt; SHORT lx, ly, rx, ry; } XSTATE;
typedef struct { double from, to; int kind; long mask_or_value; int axis; } STEP;

static STEP g_steps[512];
static int g_nsteps, g_loaded;
static LARGE_INTEGER g_t0, g_freq;
static char g_dir[MAX_PATH];
static FILE *g_log;
static WORD g_last_l = 0xFFFF, g_last_r = 0xFFFF;
static DWORD g_packet;

static double now_s(void)
{
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return (double)(t.QuadPart - g_t0.QuadPart) / (double)g_freq.QuadPart;
}

static const struct { const char *name; WORD bit; } g_buttons[] = {
    {"UP", 0x0001}, {"DOWN", 0x0002}, {"LEFT", 0x0004}, {"RIGHT", 0x0008}, {"START", 0x0010},
    {"BACK", 0x0020}, {"LS", 0x0040}, {"RS", 0x0080}, {"LB", 0x0100}, {"RB", 0x0200},
    {"A", 0x1000}, {"B", 0x2000}, {"X", 0x4000}, {"Y", 0x8000}};

static void load_script(void)
{
    char path[MAX_PATH], line[256];
    FILE *f;

    g_loaded = 1;
    _snprintf(path, sizeof path, "%sfakepad.txt", g_dir);
    path[sizeof path - 1] = 0;
    f = fopen(path, "r");
    if (g_log)
        fprintf(g_log, "script %s: %s\n", path, f ? "read" : "missing (pad at rest)");
    if (!f)
        return;
    while (fgets(line, sizeof line, f) && g_nsteps < 512) {
        STEP s;
        char ctl[32];
        long v = 0;
        int n, i;
        if (line[0] == '#' || line[0] == '\n' || line[0] == '\r')
            continue;
        memset(&s, 0, sizeof s);
        n = sscanf(line, "%lf %lf %31s %ld", &s.from, &s.to, ctl, &v);
        if (n < 3)
            continue;
        _strupr(ctl);
        s.kind = -1;
        for (i = 0; i < (int)(sizeof g_buttons / sizeof g_buttons[0]); i++)
            if (!strcmp(ctl, g_buttons[i].name)) { s.kind = 0; s.mask_or_value = g_buttons[i].bit; }
        if (!strcmp(ctl, "LT")) { s.kind = 1; s.axis = 0; s.mask_or_value = n > 3 ? v : 255; }
        if (!strcmp(ctl, "RT")) { s.kind = 1; s.axis = 1; s.mask_or_value = n > 3 ? v : 255; }
        if (!strcmp(ctl, "LX")) { s.kind = 2; s.axis = 0; s.mask_or_value = v; }
        if (!strcmp(ctl, "LY")) { s.kind = 2; s.axis = 1; s.mask_or_value = v; }
        if (!strcmp(ctl, "RX")) { s.kind = 2; s.axis = 2; s.mask_or_value = v; }
        if (!strcmp(ctl, "RY")) { s.kind = 2; s.axis = 3; s.mask_or_value = v; }
        if (s.kind < 0) {
            if (g_log) fprintf(g_log, "  not understood: %s", line);
            continue;
        }
        g_steps[g_nsteps++] = s;
        if (g_log)
            fprintf(g_log, "  %.2f-%.2f %s %ld\n", s.from, s.to, ctl, s.mask_or_value);
    }
    fclose(f);
    if (g_log)
        fflush(g_log);
}

DWORD WINAPI XInputGetState(DWORD user, XSTATE *st)
{
    double t;
    SHORT *axes;
    int i;

    if (!g_loaded)
        load_script();
    if (user != 0 || !st)
        return ERROR_DEVICE_NOT_CONNECTED;
    memset(st, 0, sizeof *st);
    st->packet = ++g_packet;
    t = now_s();
    axes = &st->lx;
    for (i = 0; i < g_nsteps; i++) {
        const STEP *s = &g_steps[i];
        if (t < s->from || t >= s->to)
            continue;
        if (s->kind == 0)
            st->buttons |= (WORD)s->mask_or_value;
        else if (s->kind == 1)
            *(s->axis ? &st->rt : &st->lt) = (BYTE)s->mask_or_value;
        else
            axes[s->axis] = (SHORT)s->mask_or_value;
    }
    return 0;
}

DWORD WINAPI XInputSetState(DWORD user, WORD *motors)
{
    if (user != 0 || !motors)
        return ERROR_DEVICE_NOT_CONNECTED;
    if (g_log && (motors[0] != g_last_l || motors[1] != g_last_r)) {
        fprintf(g_log, "%8.3f motors left %5u right %5u\n", now_s(), motors[0], motors[1]);
        fflush(g_log);
    }
    g_last_l = motors[0];
    g_last_r = motors[1];
    return 0;
}

DWORD WINAPI XInputGetCapabilities(DWORD user, DWORD flags, void *caps)
{
    (void)flags;
    if (user != 0)
        return ERROR_DEVICE_NOT_CONNECTED;
    if (caps)
        memset(caps, 0, 20);
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD why, LPVOID reserved)
{
    (void)reserved;
    if (why == DLL_PROCESS_ATTACH) {
        char path[MAX_PATH], *slash;
        QueryPerformanceFrequency(&g_freq);
        QueryPerformanceCounter(&g_t0);
        GetModuleFileNameA(inst, g_dir, sizeof g_dir);
        slash = strrchr(g_dir, '\\');
        if (slash) slash[1] = 0;
        _snprintf(path, sizeof path, "%sfakepad.log", g_dir);
        path[sizeof path - 1] = 0;
        g_log = fopen(path, "w");
    }
    /* the log is not closed at DLL_PROCESS_DETACH: every line is flushed when written, and
       closing a file while the process ends can wait on a lock another thread held */
    return TRUE;
}
