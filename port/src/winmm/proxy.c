/* proxy.c: our WINMM.dll, the proxy DLL of the port (docs/PROXY.md).

   Windows loads this DLL instead of its own winmm.dll because it sits in the game's folder. Every
   export passes the call on to the real winmm.dll from the system folder, which is loaded the first
   time one of its functions is needed (ncp_resolve). The stubs in exports.c count each call; the
   three wrappers below also log what the game asks of the CD-music device and the joypads, and
   the CD-music one lets music.c answer the commands for the CD-audio device from music files.

   When it starts, the DLL reads ncport.ini, opens ncport.log (both next to the DLL, that is in the
   game folder), and lets patches.c check the host program and apply the patches that are on.
   When the program ends normally, it writes how often each WINMM function was called.

   Built by port/build.py (32-bit, static C runtime, so it needs no other DLL next to the game). */
#define _CRT_SECURE_NO_WARNINGS
#include "ncport.h"
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

volatile LONG ncp_calls[NCP_EXPORTS];
void *volatile ncp_real[NCP_EXPORTS];
NCP_SETTINGS ncp_set;
char ncp_ini[MAX_PATH];

static HMODULE g_self;               /* this DLL */
static HMODULE volatile g_winmm;     /* the system's winmm.dll, once loaded */
static char g_dir[MAX_PATH];         /* this DLL's folder, ending in a backslash */

/* ---------------------------------------------------------------------------------- the log */

#define LOG_MAX_LINES 20000          /* a safety limit, so a busy run cannot fill the disk */

static HANDLE g_log = INVALID_HANDLE_VALUE;
static CRITICAL_SECTION g_log_lock;
static DWORD g_t0;                   /* GetTickCount when the DLL started */
static volatile LONG g_lines;
static int g_exiting;                /* the process is ending: the other threads are gone */

void ncp_log(const char *format, ...)
{
    char line[1024];
    int head, n;
    DWORD t, written, saved_error;
    LONG count;
    va_list ap;

    if (g_log == INVALID_HANDLE_VALUE)
        return;
    saved_error = GetLastError();   /* the program must not see a change made by the log */
    count = InterlockedIncrement(&g_lines);
    if (count > LOG_MAX_LINES + 1)
        return;
    t = GetTickCount() - g_t0;
    head = sprintf(line, "%5lu.%03lu  ", t / 1000, t % 1000);
    if (count == LOG_MAX_LINES + 1) {
        n = head + sprintf(line + head, "(the log has reached %d lines: nothing more is written)",
                           LOG_MAX_LINES);
    } else {
        va_start(ap, format);
        n = _vsnprintf(line + head, sizeof line - head - 2, format, ap);
        va_end(ap);
        if (n < 0 || n > (int)(sizeof line) - head - 2)
            n = (int)(sizeof line) - head - 2;   /* cut off */
        n += head;
    }
    line[n++] = '\r';
    line[n++] = '\n';
    /* WriteFile at once, without a buffer: a program that is ended by force loses no line */
    if (!g_exiting)
        EnterCriticalSection(&g_log_lock);
    WriteFile(g_log, line, (DWORD)n, &written, NULL);
    if (!g_exiting)
        LeaveCriticalSection(&g_log_lock);
    SetLastError(saved_error);
}

static const char *name_of(int i, char *buf)
{
    if (ncp_export[i].name)
        return ncp_export[i].name;
    sprintf(buf, "ordinal %u", ncp_export[i].ordinal);
    return buf;
}

/* ------------------------------------------------------------------ the real winmm.dll */

/* A problem the program cannot run with: say so, then stop. */
static void fail(const char *text)
{
    ncp_log("STOP: %s", text);
    MessageBoxA(NULL, text, "Nightmare Creatures port: WINMM.dll", MB_OK | MB_ICONERROR);
    ExitProcess(3);
}

static HMODULE real_winmm(void)
{
    char path[MAX_PATH + 16], text[MAX_PATH + 96];
    HMODULE h;
    UINT n;

    if (g_winmm)
        return g_winmm;
    /* For a 32-bit program on 64-bit Windows, "system32" is turned into SysWOW64 by Windows. */
    n = GetSystemDirectoryA(path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH)
        fail("The Windows system folder could not be found.");
    strcpy(path + n, "\\winmm.dll");
    h = LoadLibraryA(path);
    if (!h || h == g_self) {
        sprintf(text, "The system's winmm.dll could not be loaded from %s (error %lu).", path,
                GetLastError());
        fail(text);
    }
    if (InterlockedCompareExchangePointer((PVOID volatile *)&g_winmm, h, NULL) == NULL)
        ncp_log("loaded the system's %s", path);
    else
        FreeLibrary(h);   /* another thread was first: give back the extra reference */
    return g_winmm;
}

static volatile LONG g_missing;

/* Stands in for a function that the system's winmm.dll does not have. It is entered as that
   function, with that function's arguments on the stack, which it does not know: so it stops. */
static void __stdcall missing_export(void)
{
    char text[200], buf[24];
    sprintf(text, "The system's winmm.dll has no function %s, which was called.",
            name_of(g_missing, buf));
    fail(text);
}

void *__stdcall ncp_resolve(int i)
{
    void *p = ncp_real[i];
    char buf[24];

    if (!p) {
        const NCP_EXPORT *e = &ncp_export[i];
        DWORD saved_error = GetLastError();
        FARPROC f = GetProcAddress(real_winmm(), e->name ? e->name : MAKEINTRESOURCEA(e->ordinal));
        if (!f) {
            g_missing = i;
            return (void *)(ULONG_PTR)missing_export;
        }
        p = (void *)(ULONG_PTR)f;
        ncp_real[i] = p;
        if (ncp_set.log_calls)
            ncp_log("first call: %s", name_of(i, buf));
        SetLastError(saved_error);
    }
    return p;
}

/* For our own use, without counting or logging it as a call of the program. */
FARPROC ncp_real_function(const char *name)
{
    return GetProcAddress(real_winmm(), name);
}

/* -------------------------------------------------------------------- the CD music */

typedef MCIERROR (WINAPI *MCISENDSTRINGA)(LPCSTR, LPSTR, UINT, HWND);
typedef BOOL (WINAPI *MCIGETERRORSTRINGA)(MCIERROR, LPSTR, UINT);

/* NC.EXE plays its music by sending text commands to the CD-audio device of MCI
   (LSYS_InitCDSystem, LSYS_PlayCD, LSYS_StopCD, ...: docs/engine/cd-music.md). With music files
   in place, music.c answers the commands for that device; everything else goes to the real MCI. */
MCIERROR WINAPI wrap_mciSendStringA(LPCSTR command, LPSTR answer, UINT answer_size, HWND notify)
{
    MCISENDSTRINGA real = (MCISENDSTRINGA)(ULONG_PTR)ncp_resolve(NCP_I_mciSendStringA);
    MCIERROR r;
    int ours;
    const char *by;

    InterlockedIncrement(&ncp_calls[NCP_I_mciSendStringA]);
    ours = ncp_music_command(command, answer, answer_size, notify, &r);
    if (!ours)
        r = real(command, answer, answer_size, notify);
    by = ours ? " [music files]" : "";
    if (ncp_set.log_mci) {
        if (r == 0) {
            int len = (answer && answer_size) ? (int)strnlen(answer, answer_size) : 0;
            if (len)
                ncp_log("mciSendStringA \"%s\": ok, answer \"%.*s\"%s", command ? command : "",
                        len, answer, by);
            else
                ncp_log("mciSendStringA \"%s\": ok%s", command ? command : "", by);
        } else {
            char text[256];
            DWORD saved_error = GetLastError();
            MCIGETERRORSTRINGA error_text =
                (MCIGETERRORSTRINGA)(ULONG_PTR)ncp_real_function("mciGetErrorStringA");
            if (!error_text || !error_text(r, text, sizeof text))
                text[0] = 0;
            ncp_log("mciSendStringA \"%s\": error %lu (%s)%s", command ? command : "",
                    (unsigned long)r, text, by);
            SetLastError(saved_error);
        }
    }
    return r;
}

/* ------------------------------------------------------------------------- the joypads */

typedef MMRESULT (WINAPI *JOYGETDEVCAPSA)(UINT_PTR, LPJOYCAPSA, UINT);
typedef MMRESULT (WINAPI *JOYGETPOSEX)(UINT, LPJOYINFOEX);

static volatile LONG g_caps_logged;   /* bit n: joypad n's description is in the log */
static UINT g_pos_last[16];           /* joyGetPosEx's last answer per joypad, plus 1 (0: none) */

/* the name of a joypad error, for the log (mmsystem.h) */
static const char *joy_error_name(MMRESULT r)
{
    switch (r) {
    case JOYERR_PARMS:          return " (JOYERR_PARMS)";
    case JOYERR_NOCANDO:        return " (JOYERR_NOCANDO)";
    case JOYERR_UNPLUGGED:      return " (JOYERR_UNPLUGGED)";
    case MMSYSERR_NODRIVER:     return " (MMSYSERR_NODRIVER)";
    case MMSYSERR_INVALPARAM:   return " (MMSYSERR_INVALPARAM)";
    case MMSYSERR_BADDEVICEID:  return " (MMSYSERR_BADDEVICEID)";
    default:                    return "";
    }
}

MMRESULT WINAPI wrap_joyGetDevCapsA(UINT_PTR id, LPJOYCAPSA caps, UINT size)
{
    JOYGETDEVCAPSA real = (JOYGETDEVCAPSA)(ULONG_PTR)ncp_resolve(NCP_I_joyGetDevCapsA);
    MMRESULT r;

    InterlockedIncrement(&ncp_calls[NCP_I_joyGetDevCapsA]);
    r = real(id, caps, size);
    if (ncp_set.log_joy && id < 32) {
        LONG bit = (LONG)(1UL << id);
        if (!(InterlockedOr(&g_caps_logged, bit) & bit)) {
            if (r == JOYERR_NOERROR && caps && size >= sizeof(JOYCAPSA))
                ncp_log("joyGetDevCapsA(joypad %u): \"%s\", %u axes, %u buttons", (unsigned)id,
                        caps->szPname, caps->wNumAxes, caps->wNumButtons);
            else
                ncp_log("joyGetDevCapsA(joypad %u): error %u%s", (unsigned)id, r,
                        joy_error_name(r));
        }
    }
    return r;
}

MMRESULT WINAPI wrap_joyGetPosEx(UINT id, LPJOYINFOEX info)
{
    JOYGETPOSEX real = (JOYGETPOSEX)(ULONG_PTR)ncp_resolve(NCP_I_joyGetPosEx);
    MMRESULT r;

    InterlockedIncrement(&ncp_calls[NCP_I_joyGetPosEx]);
    r = real(id, info);
    /* The game reads the pad every frame, so only a change of the answer is logged. */
    if (ncp_set.log_joy && id < 16 && g_pos_last[id] != r + 1) {
        g_pos_last[id] = r + 1;
        if (r == JOYERR_NOERROR)
            ncp_log("joyGetPosEx(joypad %u): ok, a pad answers", id);
        else
            ncp_log("joyGetPosEx(joypad %u): error %u%s", id, r, joy_error_name(r));
    }
    return r;
}

/* ------------------------------------------------------------------- start and end */

static void log_counts(void)
{
    int i, any = 0;
    char buf[24];

    if (!ncp_set.log_calls)
        return;
    ncp_log("calls into WINMM in this run, by function:");
    for (i = 0; i < NCP_EXPORTS; i++) {
        LONG n = ncp_calls[i];
        if (n) {
            ncp_log("  %-24s %ld", name_of(i, buf), n);
            any = 1;
        }
    }
    if (!any)
        ncp_log("  none");
}

/* [music] folder: a full path, or a path relative to this DLL's folder (default MUSIC). */
static void music_folder(void)
{
    char folder[MAX_PATH];
    size_t len;

    GetPrivateProfileStringA("music", "folder", "MUSIC", folder, sizeof folder, ncp_ini);
    if (folder[0] == '\\' || (folder[0] && folder[1] == ':'))
        len = (size_t)_snprintf(ncp_set.music_dir, MAX_PATH - 2, "%s", folder);
    else
        len = (size_t)_snprintf(ncp_set.music_dir, MAX_PATH - 2, "%s%s", g_dir, folder);
    if (len >= MAX_PATH - 2) {        /* too long: no music from files */
        ncp_set.music_dir[0] = 0;
        ncp_set.music = 0;
        return;
    }
    if (len && ncp_set.music_dir[len - 1] != '\\')
        strcpy(ncp_set.music_dir + len, "\\");
}

static void read_settings(void)
{
    ncp_set.log = GetPrivateProfileIntA("log", "enabled", 1, ncp_ini) != 0;
    ncp_set.log_calls = GetPrivateProfileIntA("log", "calls", 1, ncp_ini) != 0;
    ncp_set.log_mci = GetPrivateProfileIntA("log", "mci", 1, ncp_ini) != 0;
    ncp_set.log_joy = GetPrivateProfileIntA("log", "joy", 1, ncp_ini) != 0;
    ncp_set.music = GetPrivateProfileIntA("music", "enabled", 1, ncp_ini) != 0;
    ncp_set.music_volume = (int)GetPrivateProfileIntA("music", "volume", 100, ncp_ini);
    if (ncp_set.music_volume < 0 || ncp_set.music_volume > 100)
        ncp_set.music_volume = 100;
    music_folder();
}

BOOL WINAPI DllMain(HINSTANCE self, DWORD reason, LPVOID reserved)
{
    char exe[MAX_PATH], log_path[MAX_PATH + 16], folder[MAX_PATH];
    char *slash;

    if (reason == DLL_PROCESS_ATTACH) {
        g_self = self;
        g_t0 = GetTickCount();
        InitializeCriticalSection(&g_log_lock);
        if (!GetModuleFileNameA(self, g_dir, MAX_PATH - 16))
            g_dir[0] = 0;
        slash = strrchr(g_dir, '\\');
        if (slash)
            slash[1] = 0;
        else
            g_dir[0] = 0;
        sprintf(ncp_ini, "%sncport.ini", g_dir);
        ncp_music_init();
        read_settings();
        if (ncp_set.log) {
            sprintf(log_path, "%sncport.log", g_dir);
            g_log = CreateFileA(log_path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS,
                                FILE_ATTRIBUTE_NORMAL, NULL);
        }
        if (!GetModuleFileNameA(NULL, exe, MAX_PATH))
            strcpy(exe, "?");
        ncp_log("ncport WINMM.dll %s (built %s %s), loaded into %s", NCP_VERSION, __DATE__,
                __TIME__, exe);
        /* NC.EXE takes its install folder from the working folder (docs/engine/pc-system.md) */
        if (!GetCurrentDirectoryA(MAX_PATH, folder))
            strcpy(folder, "?");
        ncp_log("command line: %s", GetCommandLineA());
        ncp_log("working folder: %s", folder);
        ncp_log("settings: %s%s", ncp_ini, GetFileAttributesA(ncp_ini) == INVALID_FILE_ATTRIBUTES
                ? " (not there: the defaults apply)" : "");
        if (ncp_set.music)
            ncp_log("music: on: the CD music comes from %strackNN.wav if the files are there "
                    "(volume %d %%)", ncp_set.music_dir, ncp_set.music_volume);
        else
            ncp_log("music: off: the CD music goes to Windows' CD-audio device");
        ncp_patches_apply();
    } else if (reason == DLL_PROCESS_DETACH) {
        g_exiting = reserved != NULL;
        log_counts();
        ncp_log("end: %s", reserved ? "the program is ending" : "the DLL is being unloaded");
        if (g_log != INVALID_HANDLE_VALUE) {
            CloseHandle(g_log);
            g_log = INVALID_HANDLE_VALUE;
        }
        if (!reserved)
            DeleteCriticalSection(&g_log_lock);
    }
    return TRUE;
}
