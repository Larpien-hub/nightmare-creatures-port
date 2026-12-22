/* patches.c: the check that the host program is NC.EXE 1.0, and the switchable changes that the
   proxy makes to it in memory (docs/PROXY.md).

   Patches are applied only when the program that loaded the DLL is exactly the NC.EXE of the
   Windows release 1.0: its time stamp, its image size and a CRC32 of its code must all agree.
   In any other program (another version, an NC.EXE changed on disk, the test program) the DLL
   only passes calls on. Each patch is switched on or off in ncport.ini, section [patches].
   The patches change NC.EXE in memory only, while it runs; the file on disk stays as it is.

   Patches so far
     registry_log   logs the game's registry calls. Watch only: every call is passed on unchanged.
                    It works through the game's import table, the list of addresses through which
                    NC.EXE calls Windows' functions: the hook replaces one address with the address
                    of a function of ours, which calls the original.
     no_cd          the game no longer needs its CD. A jump in BN_Main skips the CD search and
                    its "Please insert CD-ROM" exit, and the films are read from the game
                    folder's CRH (or from a CD in a drive, if the game folder has none). It
                    steps back by itself when the game folder has no level files.
     settings_per_user  the game's settings key moves from HKEY_LOCAL_MACHINE (administrators
                    only) to HKEY_CURRENT_USER\Software\Activision\Nightmare Creatures. It works
                    through the same registry hooks as registry_log.
     saves_per_user the save files NIGHTMARE.0 to .5 move from the game folder to a folder of the
                    user's (Saved Games\Nightmare Creatures by default; [saves] in ncport.ini).
                    It hooks CreateFileA and DeleteFileA, through which the game opens, tests,
                    writes and deletes them. Where each call goes is decided in peruser.c.
     game_clock     the game clock counts 60 steps a second, evenly, as on the consoles, instead
                    of one per whole 16 ms of the millisecond counter (B01): DrawSync and
                    VSyncCallback read a precise clock of ours (timing.c) instead of LS_ReadTimer.
     frame_cap      the game's VSync waits as the PlayStation's does, so VSync(2) at the end of
                    each frame caps the game at 30 frames a second ([timing] fps) (B26).
     video_modes    the Direct3D mode list reads the video memory figures unsigned, so 2 GB or
                    more no longer rejects every mode (R04), and the saved resolution is kept
                    at every start instead of stepping down and wrapping to the largest after
                    a run that did not end normally (B28; [video] crash_fallback). It logs the
                    mode lists the game builds.
     direct3d_default  the game offers Direct3D even when the registry lacks HAL\EnableHAL,
                    which only the setup program wrote: HAL_Enable starts at 1 instead of 0. A
                    stored EnableHAL = 0, or -PC, still means the software renderer.
     attract_demos  the title menu's countdown plays the six attract demos in turn, then the
                    intro, as on PS1 Europe, with Europe's recordings from DEMO\MAPnn.DEM (the
                    PC's level files have them cut out). Not applied without those files.
   A code patch checks the bytes it replaces before writing them (patch_code). */
#define _CRT_SECURE_NO_WARNINGS
#include "ncport.h"
#include "pad.h"
#include "portmenu.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include <intrin.h>   /* _ReturnAddress */

/* --------------------------------------------------------------- is this NC.EXE 1.0? */

/* NC.EXE of the Windows release 1.0 (docs/BASE_ENGINE.md) */
#define NC10_TIME_STAMP 0x3486EC23ul   /* the link time in its file header */
#define NC10_IMAGE_SIZE 0x54E000ul
#define NC10_CODE_RVA   0x1000ul       /* the .text section: the program's code */
#define NC10_CODE_SIZE  0xB2835ul
#define NC10_CODE_CRC   0x06F8B2ABul

static DWORD crc32(const BYTE *p, DWORD n)
{
    DWORD c = 0xFFFFFFFFul;
    int k;

    while (n--) {
        c ^= *p++;
        for (k = 0; k < 8; k++)
            c = (c >> 1) ^ (0xEDB88320ul & (0ul - (c & 1ul)));
    }
    return ~c;
}

static const IMAGE_NT_HEADERS *nt_headers(HMODULE m)
{
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)m;
    return (const IMAGE_NT_HEADERS *)((const BYTE *)m + dos->e_lfanew);
}

/* 1 if `exe` is NC.EXE 1.0; if not, 0 and the reason in `why`. */
static int is_nc10(HMODULE exe, char *why, size_t why_size)
{
    const IMAGE_NT_HEADERS *nt = nt_headers(exe);
    DWORD crc;

    if (nt->FileHeader.TimeDateStamp != NC10_TIME_STAMP) {
        snprintf(why, why_size, "its time stamp is 0x%08lX, not 0x%08lX",
                 nt->FileHeader.TimeDateStamp, NC10_TIME_STAMP);
        return 0;
    }
    if (nt->OptionalHeader.SizeOfImage != NC10_IMAGE_SIZE) {
        snprintf(why, why_size, "its image size is 0x%lX, not 0x%lX",
                 nt->OptionalHeader.SizeOfImage, NC10_IMAGE_SIZE);
        return 0;
    }
    /* Only now is it safe to read that far into the program's memory. */
    crc = crc32((const BYTE *)exe + NC10_CODE_RVA, NC10_CODE_SIZE);
    if (crc != NC10_CODE_CRC) {
        snprintf(why, why_size, "the CRC32 of its code is 0x%08lX, not 0x%08lX: the code differs",
                 crc, NC10_CODE_CRC);
        return 0;
    }
    return 1;
}

/* ------------------------------------------------------------- the import table */

/* The import-table slot through which program `exe` calls function `func` of DLL `dll`, or NULL.
   The names come from the import descriptor's name list (OriginalFirstThunk), which NC.EXE has
   for every DLL; the slots themselves hold addresses once Windows' loader has filled them. */
static void **import_slot(HMODULE exe, const char *dll, const char *func)
{
    const BYTE *base = (const BYTE *)exe;
    const IMAGE_DATA_DIRECTORY *dir =
        &nt_headers(exe)->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    const IMAGE_IMPORT_DESCRIPTOR *d;

    if (!dir->VirtualAddress)
        return NULL;
    for (d = (const IMAGE_IMPORT_DESCRIPTOR *)(base + dir->VirtualAddress); d->Name; d++) {
        const IMAGE_THUNK_DATA32 *names;
        IMAGE_THUNK_DATA32 *slots;

        if (lstrcmpiA((const char *)(base + d->Name), dll) != 0 || !d->OriginalFirstThunk)
            continue;
        names = (const IMAGE_THUNK_DATA32 *)(base + d->OriginalFirstThunk);
        slots = (IMAGE_THUNK_DATA32 *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData; names++, slots++) {
            const IMAGE_IMPORT_BY_NAME *by_name;
            if (IMAGE_SNAP_BY_ORDINAL32(names->u1.Ordinal))
                continue;
            by_name = (const IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData);
            if (strcmp((const char *)by_name->Name, func) == 0)
                return (void **)&slots->u1.Function;
        }
    }
    return NULL;
}

/* Make the program call `hook` instead of `func` of `dll`. `*real` receives the function that the
   hook must call to pass the call on. Returns 1 if the hook is in place. The log line shows what
   the slot held before, compared with what GetProcAddress gives for the same function. */
static int hook_import(HMODULE exe, const char *dll, const char *func, void *hook, void **real)
{
    void **slot = import_slot(exe, dll, func);
    void *old, *expected;
    DWORD protect;
    const char *how;

    if (!slot) {
        ncp_log("  %s!%s: the program does not import it: not hooked", dll, func);
        return 0;
    }
    old = *slot;
    expected = (void *)(ULONG_PTR)GetProcAddress(GetModuleHandleA(dll), func);
    if ((ULONG_PTR)old < nt_headers(exe)->OptionalHeader.SizeOfImage) {
        /* still the offset of the function's name: the loader has not been here yet */
        how = "NOT FILLED IN YET by Windows' loader, which may overwrite the hook";
        *real = expected;
    } else if (old == expected) {
        how = "the same as GetProcAddress gives";
        *real = old;
    } else {
        how = "not what GetProcAddress gives (a compatibility shim?): it is kept and called";
        *real = old;
    }
    if (!*real) {
        ncp_log("  %s!%s: the real function was not found: not hooked", dll, func);
        return 0;
    }
    if (!VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &protect)) {
        ncp_log("  %s!%s: the slot cannot be made writable (error %lu): not hooked", dll, func,
                GetLastError());
        return 0;
    }
    *slot = hook;
    VirtualProtect(slot, sizeof *slot, protect, &protect);
    ncp_log("  %s!%s: slot %p held %p, %s; now %p", dll, func, (void *)slot, old, how, hook);
    return 1;
}

/* -------------------------------------------------------- patch: registry_log */

typedef LONG (WINAPI *REGOPENKEYEXA)(HKEY, LPCSTR, DWORD, REGSAM, PHKEY);
typedef LONG (WINAPI *REGCREATEKEYA)(HKEY, LPCSTR, PHKEY);
typedef LONG (WINAPI *REGQUERYVALUEEXA)(HKEY, LPCSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD);
typedef LONG (WINAPI *REGSETVALUEEXA)(HKEY, LPCSTR, DWORD, DWORD, const BYTE *, DWORD);
typedef LONG (WINAPI *REGENUMKEYA)(HKEY, DWORD, LPSTR, DWORD);
typedef LONG (WINAPI *REGDELETEKEYA)(HKEY, LPCSTR);
typedef LONG (WINAPI *REGFLUSHKEY)(HKEY);
typedef LONG (WINAPI *REGCLOSEKEY)(HKEY);

static REGOPENKEYEXA real_RegOpenKeyExA;
static REGCREATEKEYA real_RegCreateKeyA;
static REGQUERYVALUEEXA real_RegQueryValueExA;
static REGSETVALUEEXA real_RegSetValueExA;
static REGENUMKEYA real_RegEnumKeyA;
static REGDELETEKEYA real_RegDeleteKeyA;
static REGFLUSHKEY real_RegFlushKey;
static REGCLOSEKEY real_RegCloseKey;

/* The paths of the keys the game has open, so the log can name a key instead of a handle. */
#define KEYS 16
static struct {
    HKEY h;
    char path[256];
} g_keys[KEYS];
static CRITICAL_SECTION g_keys_lock;

static void key_path(HKEY h, char *out, size_t size)
{
    int i;

    if (h == HKEY_LOCAL_MACHINE)
        snprintf(out, size, "HKLM");
    else if (h == HKEY_CURRENT_USER)
        snprintf(out, size, "HKCU");
    else if (h == HKEY_CLASSES_ROOT)
        snprintf(out, size, "HKCR");
    else if (h == HKEY_USERS)
        snprintf(out, size, "HKU");
    else {
        snprintf(out, size, "(key %p)", (void *)h);
        EnterCriticalSection(&g_keys_lock);
        for (i = 0; i < KEYS; i++) {
            if (g_keys[i].h == h) {
                snprintf(out, size, "%s", g_keys[i].path);
                break;
            }
        }
        LeaveCriticalSection(&g_keys_lock);
    }
}

/* the path of `key`, then "\" and `sub` if there is one */
static void sub_path(HKEY key, const char *sub, char *out, size_t size)
{
    size_t n;

    key_path(key, out, size);
    if (sub && *sub) {
        n = strlen(out);
        snprintf(out + n, size - n, "\\%s", sub);
    }
}

static void remember_key(HKEY h, const char *path)
{
    int i, slot = -1;

    EnterCriticalSection(&g_keys_lock);
    for (i = 0; i < KEYS && slot < 0; i++)
        if (g_keys[i].h == h)
            slot = i;
    for (i = 0; i < KEYS && slot < 0; i++)
        if (!g_keys[i].h)
            slot = i;
    if (slot >= 0) {   /* if the table is full, the key is logged by its handle */
        g_keys[slot].h = h;
        snprintf(g_keys[slot].path, sizeof g_keys[slot].path, "%s", path);
    }
    LeaveCriticalSection(&g_keys_lock);
}

static void forget_key(HKEY h)
{
    int i;

    EnterCriticalSection(&g_keys_lock);
    for (i = 0; i < KEYS; i++)
        if (g_keys[i].h == h)
            g_keys[i].h = NULL;
    LeaveCriticalSection(&g_keys_lock);
}

/* "ok", or the error number with Windows' text for it. (FormatMessageA can change Windows' "last
   error" value; it is put back, so the game sees no difference.) */
static const char *result_text(LONG r, char *buf, size_t size)
{
    char text[160];
    DWORD n, saved_error;

    if (r == ERROR_SUCCESS)
        return "ok";
    saved_error = GetLastError();
    n = FormatMessageA(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, NULL, (DWORD)r,
                       0, text, sizeof text, NULL);
    SetLastError(saved_error);
    while (n && strchr("\r\n. ", text[n - 1]))
        text[--n] = 0;
    if (n)
        snprintf(buf, size, "error %ld (%s)", r, text);
    else
        snprintf(buf, size, "error %ld", r);
    return buf;
}

/* a short description of a registry value: its type and contents */
static void describe_value(DWORD type, const BYTE *data, DWORD size, char *out, size_t out_size)
{
    DWORD i;
    int n;

    if (!data) {
        snprintf(out, out_size, "%lu bytes", size);
        return;
    }
    if ((type == REG_SZ || type == REG_EXPAND_SZ) && size) {
        int len = (int)strnlen((const char *)data, size);
        snprintf(out, out_size, "%s \"%.*s\"%s", type == REG_SZ ? "REG_SZ" : "REG_EXPAND_SZ",
                 len > 160 ? 160 : len, (const char *)data, len > 160 ? "..." : "");
        return;
    }
    if (type == REG_DWORD && size == 4) {
        snprintf(out, out_size, "REG_DWORD %lu", *(const DWORD *)data);
        return;
    }
    if (type == REG_BINARY)
        n = snprintf(out, out_size, "REG_BINARY, %lu bytes:", size);
    else
        n = snprintf(out, out_size, "type %lu, %lu bytes:", type, size);
    for (i = 0; i < size && i < 16 && n > 0 && (size_t)n + 4 < out_size; i++)
        n += snprintf(out + n, out_size - n, " %02X", data[i]);
    if (size > 16 && n > 0 && (size_t)n + 5 < out_size)
        snprintf(out + n, out_size - n, " ...");
}

static const char *value_name(LPCSTR name)
{
    return name && *name ? name : "(default)";
}

/* The two patches that use these hooks: registry_log logs every call, settings_per_user sends the
   game's key to HKCU. Either one alone puts the hooks in. */
static int g_reg_log;       /* registry_log is on */
static int g_reg_redirect;  /* settings_per_user is on, and all eight hooks are in place */
static int g_reg_hooks;     /* 0: not tried yet; 1: all eight in place; -1: not all */
static CRITICAL_SECTION g_first_lock;
static int g_first_done;

#define MOVED " (the game asked for HKLM)"

/* The open keys that are the game's own, moved to HKCU: their binary values are stored exactly
   (hook_RegSetValueExA). Guarded by g_first_lock. */
#define MOVED_KEYS 16
static HKEY g_moved[MOVED_KEYS];

static void moved_set(HKEY h, int on)
{
    int i;

    EnterCriticalSection(&g_first_lock);
    for (i = 0; i < MOVED_KEYS; i++)
        if (g_moved[i] == (on ? NULL : h)) {
            g_moved[i] = on ? h : NULL;
            break;
        }
    LeaveCriticalSection(&g_first_lock);
}

static int moved_has(HKEY h)
{
    int i, found = 0;

    EnterCriticalSection(&g_first_lock);
    for (i = 0; i < MOVED_KEYS && !found; i++)
        found = g_moved[i] == h;
    LeaveCriticalSection(&g_first_lock);
    return found;
}

/* settings_per_user: if `*key`\`*sub` is the game's key or one of its folders, point them at the
   same place in HKCU (the new path goes into `buf`). The first such call copies the old
   settings, if the per-user key does not exist yet. */
static int redirect_key(HKEY *key, LPCSTR *sub, char *buf, size_t size)
{
    HKEY root;

    if (!g_reg_redirect || !ncp_settings_map(*key, *sub, &root, buf, size))
        return 0;
    EnterCriticalSection(&g_first_lock);
    if (!g_first_done) {
        g_first_done = 1;
        ncp_settings_first_start();
    }
    LeaveCriticalSection(&g_first_lock);
    *key = root;
    *sub = buf;
    return 1;
}

static LONG WINAPI hook_RegOpenKeyExA(HKEY key, LPCSTR sub, DWORD options, REGSAM access,
                                      PHKEY result)
{
    char path[300], buf[200], moved[300];
    int is_moved = redirect_key(&key, &sub, moved, sizeof moved);
    LONG r = real_RegOpenKeyExA(key, sub, options, access, result);

    if (is_moved && r == ERROR_SUCCESS && result)
        moved_set(*result, 1);
    if (!g_reg_log)
        return r;
    sub_path(key, sub, path, sizeof path);
    if (r == ERROR_SUCCESS && result)
        remember_key(*result, path);
    ncp_log("registry: open   %s%s: %s", path, is_moved ? MOVED : "",
            result_text(r, buf, sizeof buf));
    return r;
}

static LONG WINAPI hook_RegCreateKeyA(HKEY key, LPCSTR sub, PHKEY result)
{
    char path[300], buf[200], moved[300];
    int is_moved = redirect_key(&key, &sub, moved, sizeof moved);
    LONG r = real_RegCreateKeyA(key, sub, result);

    if (is_moved && r == ERROR_SUCCESS && result)
        moved_set(*result, 1);
    if (!g_reg_log)
        return r;
    sub_path(key, sub, path, sizeof path);
    if (r == ERROR_SUCCESS && result)
        remember_key(*result, path);
    ncp_log("registry: create %s%s: %s", path, is_moved ? MOVED : "",
            result_text(r, buf, sizeof buf));
    return r;
}

static LONG WINAPI hook_RegQueryValueExA(HKEY key, LPCSTR name, LPDWORD reserved, LPDWORD type,
                                         LPBYTE data, LPDWORD size)
{
    char path[300], buf[400];
    DWORD my_type = REG_NONE;
    LONG r;

    if (!g_reg_log)
        return real_RegQueryValueExA(key, name, reserved, type, data, size);
    /* The type is asked for even when the game does not ask, so the log can show the value;
       what the game gets back is the same. */
    r = real_RegQueryValueExA(key, name, reserved, type ? type : &my_type, data, size);
    key_path(key, path, sizeof path);
    if (r == ERROR_SUCCESS)
        describe_value(type ? *type : my_type, data, size ? *size : 0, buf, sizeof buf);
    else
        result_text(r, buf, sizeof buf);
    /* With no buffer for the data, the game only asks how big the value is (it then reads it). */
    ncp_log("registry: read   %s [%s]%s: %s", path, value_name(name), data ? "" : " (size only)",
            buf);
    return r;
}

static LONG WINAPI hook_RegSetValueExA(HKEY key, LPCSTR name, DWORD reserved, DWORD type,
                                       const BYTE *data, DWORD size)
{
    char path[300], value[400], buf[200];
    /* settings_per_user: the game writes its binary values as REG_MULTI_SZ text, and Windows may
       then give them back a byte longer, which makes the game ignore them (B45). In the game's
       moved key they are stored as REG_BINARY, which Windows gives back byte for byte. The game
       reads values without looking at their type. */
    int exact = type == REG_MULTI_SZ && g_reg_redirect && moved_has(key);
    LONG r = real_RegSetValueExA(key, name, reserved, exact ? REG_BINARY : type, data, size);

    if (!g_reg_log)
        return r;
    key_path(key, path, sizeof path);
    describe_value(type, data, size, value, sizeof value);
    ncp_log("registry: write  %s [%s] = %s%s: %s", path, value_name(name), value,
            exact ? " (stored as REG_BINARY)" : "", result_text(r, buf, sizeof buf));
    return r;
}

static LONG WINAPI hook_RegEnumKeyA(HKEY key, DWORD index, LPSTR name, DWORD name_size)
{
    char path[300], buf[200];
    LONG r = real_RegEnumKeyA(key, index, name, name_size);

    if (!g_reg_log)
        return r;
    key_path(key, path, sizeof path);
    if (r == ERROR_SUCCESS)
        ncp_log("registry: list   %s, entry %lu: \"%s\"", path, index, name);
    else
        ncp_log("registry: list   %s, entry %lu: %s", path, index,
                r == ERROR_NO_MORE_ITEMS ? "no more entries" : result_text(r, buf, sizeof buf));
    return r;
}

static LONG WINAPI hook_RegDeleteKeyA(HKEY key, LPCSTR sub)
{
    char path[300], buf[200], moved[300];
    int is_moved = redirect_key(&key, &sub, moved, sizeof moved);
    LONG r = real_RegDeleteKeyA(key, sub);

    if (!g_reg_log)
        return r;
    sub_path(key, sub, path, sizeof path);
    ncp_log("registry: delete %s%s: %s", path, is_moved ? MOVED : "",
            result_text(r, buf, sizeof buf));
    return r;
}

static LONG WINAPI hook_RegFlushKey(HKEY key)
{
    char path[300], buf[200];
    LONG r = real_RegFlushKey(key);

    if (!g_reg_log)
        return r;
    key_path(key, path, sizeof path);
    ncp_log("registry: flush  %s: %s", path, result_text(r, buf, sizeof buf));
    return r;
}

static LONG WINAPI hook_RegCloseKey(HKEY key)
{
    char path[300], buf[200];
    LONG r;

    if (g_reg_redirect)
        moved_set(key, 0);   /* before the close: Windows may give the same handle out again */
    if (!g_reg_log)
        return real_RegCloseKey(key);
    key_path(key, path, sizeof path);
    r = real_RegCloseKey(key);
    if (r == ERROR_SUCCESS)
        forget_key(key);
    ncp_log("registry: close  %s: %s", path, result_text(r, buf, sizeof buf));
    return r;
}

/* Put the eight registry hooks in, once, for whichever of the two patches comes first. */
static int registry_hooks(HMODULE exe)
{
    int hooked = 0;

    if (g_reg_hooks)
        return g_reg_hooks > 0;
    InitializeCriticalSection(&g_keys_lock);
    InitializeCriticalSection(&g_first_lock);
#define HOOK(f) hooked += hook_import(exe, "ADVAPI32.dll", #f, (void *)(ULONG_PTR)hook_##f, \
                                      (void **)&real_##f)
    HOOK(RegOpenKeyExA);
    HOOK(RegCreateKeyA);
    HOOK(RegQueryValueExA);
    HOOK(RegSetValueExA);
    HOOK(RegEnumKeyA);
    HOOK(RegDeleteKeyA);
    HOOK(RegFlushKey);
    HOOK(RegCloseKey);
#undef HOOK
    ncp_log("  %d of 8 registry functions hooked", hooked);
    g_reg_hooks = hooked == 8 ? 1 : -1;
    return hooked == 8;
}

static int apply_registry_log(HMODULE exe)
{
    g_reg_log = 1;
    return registry_hooks(exe);
}

/* ------------------------------------------------------- patch: settings_per_user */

static int apply_settings_per_user(HMODULE exe)
{
    if (!registry_hooks(exe)) {
        ncp_log("  not all registry functions are hooked: the settings stay in HKLM");
        return 0;
    }
    g_reg_redirect = 1;
    ncp_log("  HKLM\\SOFTWARE\\Activision\\Nightmare Creatures is HKCU\\%s from now on; the old "
            "settings are copied there at the game's first registry call if it does not exist",
            NCP_GAME_KEY);
    return 1;
}

/* ---------------------------------------------------------- patch: saves_per_user */

typedef HANDLE (WINAPI *CREATEFILEA)(LPCSTR, DWORD, DWORD, LPSECURITY_ATTRIBUTES, DWORD, DWORD,
                                     HANDLE);
typedef BOOL (WINAPI *DELETEFILEA)(LPCSTR);
static CREATEFILEA real_CreateFileA;
static DELETEFILEA real_DeleteFileA;
static int g_saves_on;   /* both hooks are in place */

static const char *file_part(const char *path)
{
    const char *p, *name = path;

    for (p = path; *p; p++)
        if (*p == '\\' || *p == '/' || *p == ':')
            name = p + 1;
    return name;
}

/* Every file the game opens comes through here (its C library's open calls CreateFileA).
   Only the save files are sent elsewhere; Windows' "last error" is kept for the game, which
   reads it after a failed open. */
static HANDLE WINAPI hook_CreateFileA(LPCSTR name, DWORD access, DWORD share,
                                      LPSECURITY_ATTRIBUTES security, DWORD how, DWORD flags,
                                      HANDLE model)
{
    WCHAR moved[MAX_PATH];
    char buf[200];
    HANDLE h;
    DWORD error;

    if (!g_saves_on || !ncp_saves_map(name, moved, MAX_PATH))
        return real_CreateFileA(name, access, share, security, how, flags, model);
    h = CreateFileW(moved, access, share, security, how, flags, model);
    error = GetLastError();
    ncp_log("saves: %s %s: %s", (access & GENERIC_WRITE) ? "write " : "read  ", file_part(name),
            h != INVALID_HANDLE_VALUE ? "ok" : result_text((LONG)error, buf, sizeof buf));
    SetLastError(error);
    return h;
}

static BOOL WINAPI hook_DeleteFileA(LPCSTR name)
{
    WCHAR moved[MAX_PATH];
    char buf[200];
    BOOL ok;
    DWORD error;

    if (!g_saves_on || !ncp_saves_map(name, moved, MAX_PATH))
        return real_DeleteFileA(name);
    ok = DeleteFileW(moved);
    error = GetLastError();
    ncp_log("saves: delete %s: %s", file_part(name),
            ok ? "ok" : result_text((LONG)error, buf, sizeof buf));
    SetLastError(error);
    return ok;
}

static int apply_saves_per_user(HMODULE exe)
{
    WCHAR game[MAX_PATH], ini[MAX_PATH], setting[MAX_PATH];
    char text[3 * MAX_PATH];

    /* The game takes its install folder, where it keeps its saves, from the working folder. */
    if (!GetCurrentDirectoryW(MAX_PATH, game) ||
        !MultiByteToWideChar(CP_ACP, 0, ncp_ini, -1, ini, MAX_PATH)) {
        ncp_log("  the working folder is unknown: not applied");
        return 0;
    }
    GetPrivateProfileStringW(L"saves", L"folder", L"", setting, MAX_PATH, ini);
    if (!ncp_saves_init(game, setting)) {
        ncp_log("  the game folder is not usable: not applied");
        return 0;
    }
    /* DeleteFileA first: without it, CreateFileA is not hooked either, so the saves never end
       up split between two folders. */
    if (!hook_import(exe, "KERNEL32.dll", "DeleteFileA", (void *)(ULONG_PTR)hook_DeleteFileA,
                     (void **)&real_DeleteFileA) ||
        !hook_import(exe, "KERNEL32.dll", "CreateFileA", (void *)(ULONG_PTR)hook_CreateFileA,
                     (void **)&real_CreateFileA))
        return 0;
    g_saves_on = 1;
    ncp_log("  the save files of %s go to %s; the folder is looked up, made and given the old "
            "saves at the game's first save access", ncp_utf8(game, text, sizeof text),
            setting[0] ? ncp_utf8(setting, text + MAX_PATH, 2 * MAX_PATH)
                       : "Saved Games\\Nightmare Creatures");
    return 1;
}

/* --------------------------------------------------------------------- code patches */

/* Replace `len` bytes of the program's code at `at`, which must be `expect`, with a jump
   (op 0xE9) or a call (op 0xE8) to `target`, padded with NOPs. Checking the old bytes first means
   a patch is only ever written over the instructions it was made for. */
static int patch_code(DWORD at, const BYTE *expect, int len, BYTE op, void *target)
{
    BYTE *p = (BYTE *)(ULONG_PTR)at;
    DWORD protect;
    int i;

    if (len < 5 || memcmp(p, expect, (size_t)len) != 0) {
        ncp_log("  %08lX: the code there is not what the patch expects: not changed", at);
        return 0;
    }
    if (!VirtualProtect(p, (SIZE_T)len, PAGE_EXECUTE_READWRITE, &protect)) {
        ncp_log("  %08lX: the code cannot be made writable (error %lu): not changed", at,
                GetLastError());
        return 0;
    }
    p[0] = op;                                                /* jmp / call rel32 */
    *(LONG *)(p + 1) = (LONG)((ULONG_PTR)target - ((ULONG_PTR)at + 5));
    for (i = 5; i < len; i++)
        p[i] = 0x90;                                          /* nop */
    VirtualProtect(p, (SIZE_T)len, protect, &protect);
    FlushInstructionCache(GetCurrentProcess(), p, (SIZE_T)len);
    ncp_log("  %08lX: %d bytes replaced by a %s to %p", at, len, op == 0xE8 ? "call" : "jump",
            target);
    return 1;
}

static int patch_jump(DWORD at, const BYTE *expect, int len, void *target)
{
    return patch_code(at, expect, len, 0xE9, target);
}

/* ------------------------------------------------------------------- patch: no_cd */

/* Routines and variables of NC.EXE 1.0 that the patch uses (docs/PROXY.md, "no_cd"). */
typedef int (__fastcall *LS_ISFILEEXIST)(const char *libsys_path);
typedef void (__fastcall *BN_SETMOVIEPATH)(const char *libsys_path);
#define NC10_LS_IsFileExist  ((LS_ISFILEEXIST)0x44A1B0)
#define NC10_BN_SetMoviePath ((BN_SETMOVIEPATH)0x449FE0)
#define NC10_path            ((const char *)0x933880)  /* the install folder, LibSys form, 256 */
#define NOCD_FROM            0x401480ul  /* BN_Main: the CD search starts here ... */
#define NOCD_BACK            0x40151Dul  /* ... and the save name is built from here on */

static const char *const nocd_films[] = {"ACT.CRH", "INT.CRH", "END.CRH", "GO.CRH"};

/* Runs inside BN_Main in place of the CD search, the "Please insert CD-ROM" exit, the minimal
   install branch and the film path on the CD. Sets the film path to the game folder's crh. */
static void nocd_paths(void)
{
    char movie[256], probe[300];
    const char *from = "the game folder";
    size_t len = strlen(NC10_path);
    int n;

    if (len > 240) {
        /* BN_PlayMovie prints the film path and a name into 256 bytes: keep within them */
        snprintf(movie, sizeof movie, "crh>");
        from = "the game folder (relative path: the install path is too long)";
    } else {
        snprintf(movie, sizeof movie, "%s>crh>", NC10_path);
        snprintf(probe, sizeof probe, "%sact.crh", movie);
        if (!NC10_LS_IsFileExist(probe)) {
            /* No films in the game folder: take the CD's if one is in a drive (the original
               search: the first of CDROM1: to CDROM5: holding DATA>MAP0>Map0.001). */
            from = "nowhere: the game folder has no films and no CD is in a drive, so the game "
                   "skips them";
            for (n = 1; n <= 5; n++) {
                snprintf(probe, sizeof probe, "CDROM%d:>DATA>MAP0>Map0.001", n);
                if (NC10_LS_IsFileExist(probe)) {
                    snprintf(movie, sizeof movie, "CDROM%d:>crh>", n);
                    from = "the CD (the game folder has none)";
                    break;
                }
            }
        }
    }
    NC10_BN_SetMoviePath(movie);
    ncp_log("no_cd: the game's install folder is \"%s\"; films: \"%s\", from %s", NC10_path,
            movie, from);
}

/* The jump at NOCD_FROM lands here, inside BN_Main with its stack as it is at that point. */
static __declspec(naked) void nocd_trampoline(void)
{
    __asm {
        call nocd_paths
        push NOCD_BACK
        ret
    }
}

static int apply_no_cd(HMODULE exe)
{
    static const BYTE expect[5] = {0x33, 0xF6, 0x8D, 0x7E, 0x01};  /* xor esi,esi; lea edi,[esi+1] */
    char folder[MAX_PATH], file[MAX_PATH + 32];
    int i, films = 0;

    (void)exe;
    /* The game takes its install folder from the working folder (docs/engine/pc-system.md). */
    if (!GetCurrentDirectoryA(MAX_PATH, folder)) {
        ncp_log("  the working folder is unknown: not applied");
        return 0;
    }
    snprintf(file, sizeof file, "%s\\MAP0\\Map0.001", folder);
    if (GetFileAttributesA(file) == INVALID_FILE_ATTRIBUTES) {
        ncp_log("  %s has no MAP0\\Map0.001 (the levels are not installed there): not applied, "
                "the game needs its CD as before", folder);
        return 0;
    }
    for (i = 0; i < (int)(sizeof nocd_films / sizeof nocd_films[0]); i++) {
        snprintf(file, sizeof file, "%s\\CRH\\%s", folder, nocd_films[i]);
        if (GetFileAttributesA(file) != INVALID_FILE_ATTRIBUTES)
            films++;
        else
            ncp_log("  film missing: %s", file);
    }
    ncp_log("  the game folder has the levels and %d of 4 films", films);
    return patch_jump(NOCD_FROM, expect, (int)sizeof expect, (void *)(ULONG_PTR)nocd_trampoline);
}

/* ------------------------------------------------- patches: game_clock and frame_cap */

/* NC.EXE 1.0 (docs/engine/timing.md; the logic is in timing.c) */
typedef DWORD (*LS_READTIMER)(void);
#define NC10_LS_ReadTimer  ((LS_READTIMER)0x453980)  /* GetTickCount - the game's start value */
#define NC10_callscount    ((volatile LONG *)0x4D0C74) /* clock steps handed out so far */
#define CLOCK_DRAWSYNC     0x451389ul  /* DrawSync: call LS_ReadTimer (the frame's clock steps) */
#define CLOCK_VSYNCCB      0x452EA3ul  /* VSyncCallback: call LS_ReadTimer (their start value) */
#define VSYNC_AT           0x452E80ul  /* VSync: mov eax,ecx; ret (returns at once) */

/* Called by DrawSync and VSyncCallback in place of LS_ReadTimer. */
static DWORD game_clock_hook(void)
{
    return ncp_game_clock(NC10_LS_ReadTimer);
}

static int apply_game_clock(HMODULE exe)
{
    /* call rel32 to LS_ReadTimer (0x453980) from each of the two places */
    static const BYTE at_drawsync[5] = {0xE8, 0xF2, 0x25, 0x00, 0x00};
    static const BYTE at_vsynccb[5] = {0xE8, 0xD8, 0x0A, 0x00, 0x00};
    int ok;

    (void)exe;
    ncp_timing_watch(NC10_callscount);
    ok = patch_code(CLOCK_DRAWSYNC, at_drawsync, 5, 0xE8, (void *)(ULONG_PTR)game_clock_hook);
    if (ok)
        ok = patch_code(CLOCK_VSYNCCB, at_vsynccb, 5, 0xE8, (void *)(ULONG_PTR)game_clock_hook);
    if (ok)
        ncp_log("  the game clock: one step per 1/60 s from the performance counter (was one per "
                "whole 16 ms of GetTickCount)");
    return ok;
}

static int g_cap_on;                /* frame_cap is in place (port_menu may change its rate) */
static int g_cap_fps = 30;          /* its frames a second */

static int apply_frame_cap(HMODULE exe)
{
    static const BYTE expect[5] = {0x8B, 0xC1, 0xC3, 0x90, 0x90};  /* mov eax,ecx; ret; nop nop */
    int fps = (int)GetPrivateProfileIntA("timing", "fps", 30, ncp_ini);
    int precise;

    (void)exe;
    if (fps < 10 || fps > 240) {
        ncp_log("  [timing] fps=%d is outside 10..240: 30 is used", fps);
        fps = 30;
    }
    precise = ncp_timing_init(fps);
    g_cap_fps = fps;
    ncp_log("  %d frames a second at most (the game's VSync(2) waits 1/%d s); waits with %s", fps,
            fps, precise ? "a high-resolution timer" : "Sleep and spinning (no high-resolution "
            "timer on this system)");
    g_cap_on = patch_jump(VSYNC_AT, expect, (int)sizeof expect, (void *)(ULONG_PTR)ncp_vsync);
    return g_cap_on;
}

/* -------------------------------------------------------------- patch: video_modes */

static int first_mode_install(void);   /* below, with widescreen */

/* NC.EXE 1.0 (docs/engine/pc-system.md, "Video modes") */
typedef DWORD (__fastcall *D3_GETRESERVEDTEXTURE)(void *display);
#define NC10_D3_GetReservedTexture ((D3_GETRESERVEDTEXTURE)0x465970)
#define NC10_DisplayPtrTemp  (*(BYTE *volatile *)0x5B3738)  /* the display; +0x584: video memory */
#define NC10_d3d_modes       ((const LONG *)0x5B35B8)  /* Direct3D's list: width, height, bits */
#define NC10_d3d_mode_count  (*(volatile LONG *)0x5B3678)
#define NC10_pc_modes        ((const LONG *)0x5B2678)  /* the software renderer's list */
#define NC10_pc_mode_count   (*(volatile LONG *)0x5B2738)
#define MODES_RESERVED_CALL  0x457653ul  /* D3D_EnumVideoCALLBACK: call D3_GetReservedTexture */
#define MODES_CACHE_CALL_1   0x457666ul  /* ... call GetVideoCacheSize (no reserved memory) */
#define MODES_CACHE_CALL_2   0x457675ul  /* ... call GetVideoCacheSize (reserved memory) */
#define MODES_FALLBACK_FROM  0x449562ul  /* LoadConfiguration: the entry before the saved one */
#define MODES_FALLBACK_BACK  0x44956Eul  /* ... continues with that index in eax */
#define VIDEO_MEMORY_CAP     0x40000000ul  /* 1 GB: far more than any of the game's modes needs */

static int g_crash_fallback;      /* [video] crash_fallback */
static volatile LONG g_mem_logged, g_tex_logged;

/* The game keeps video memory figures as signed 32-bit numbers: 2 GB or more reads as negative
   and then no mode passes its memory test (R04). Here they are read unsigned and capped. */
static DWORD cap_memory(DWORD bytes, const char *what, volatile LONG *logged)
{
    DWORD capped = bytes > VIDEO_MEMORY_CAP ? VIDEO_MEMORY_CAP : bytes;
    if (!InterlockedExchange(logged, 1))
        ncp_log("video_modes: %s: %lu MB%s", what, bytes >> 20,
                bytes > VIDEO_MEMORY_CAP ? " (2 GB or more would have read as negative in the "
                "game: counted as 1 GB)" : "");
    return capped;
}

/* in place of GetVideoCacheSize: the video memory left after a front and a back buffer */
static DWORD __fastcall cache_size_hook(LONG width, LONG height, LONG bits)
{
    DWORD total = cap_memory(*(DWORD *)(NC10_DisplayPtrTemp + 0x584),
                             "video memory reported by DirectDraw", &g_mem_logged);
    DWORD buffers = (DWORD)((bits >> 3) * width * height * 2);
    return total > buffers ? total - buffers : 0;
}

/* around D3D_GetReservedTexture: the texture memory Direct3D reports, if any */
static DWORD __fastcall reserved_hook(void *display)
{
    DWORD r = NC10_D3_GetReservedTexture(display);
    return r ? cap_memory(r, "texture memory reported by Direct3D", &g_tex_logged) : 0;
}

static void log_modes(const char *renderer, const LONG *table, LONG count)
{
    char line[600];
    int i, n = 0;

    if (count < 0 || count > 16)
        count = 0;
    line[0] = 0;
    for (i = 0; i < count && n < (int)sizeof line - 32; i++)
        n += snprintf(line + n, sizeof line - (size_t)n, "%s%ldx%ld", i ? ", " : "",
                      table[i * 3], table[i * 3 + 1]);
    ncp_log("video_modes: %s offers %ld mode%s: %s", renderer, count, count == 1 ? "" : "s",
            count ? line : "none");
}

/* Called by LoadConfiguration once it has found the saved mode (entry `found` of `count`):
   returns the entry the game writes back as the mode for its next start. The game writes the
   entry before it, wrapping from the first to the last (B28), and only a normal quit writes the
   real choice back: so every start that does not end normally lowers the resolution. */
static int __cdecl mode_for_next_start(int found, int count)
{
    int next = found;

    log_modes("Direct3D", NC10_d3d_modes, NC10_d3d_mode_count);
    log_modes("the software renderer", NC10_pc_modes, NC10_pc_mode_count);
    if (g_crash_fallback && found > 0)
        next = found - 1;
    ncp_log("video_modes: the saved mode is entry %d of %d; stored for the next start: entry %d "
            "(%s)", found + 1, count, next + 1, g_crash_fallback
            ? "crash_fallback=1: the one before, never wrapping to the largest"
            : "the same, so a run that does not end normally changes nothing");
    return next;
}

static __declspec(naked) void mode_fallback_trampoline(void)
{
    __asm {
        mov eax, dword ptr [esp + 0x14]   /* the number of modes (LoadConfiguration's local) */
        push eax
        push ebx                          /* the entry of the saved mode */
        call mode_for_next_start
        add esp, 8
        push MODES_FALLBACK_BACK
        ret
    }
}

static int apply_video_modes(HMODULE exe)
{
    static const BYTE reserved_call[5] = {0xE8, 0x18, 0xE3, 0x00, 0x00};
    static const BYTE cache_call_1[5] = {0xE8, 0x85, 0x00, 0x00, 0x00};
    static const BYTE cache_call_2[5] = {0xE8, 0x76, 0x00, 0x00, 0x00};
    /* lea eax,[ebx-1]; test eax,eax; jge +5; mov eax,[esp+14h]; dec eax */
    static const BYTE fallback[12] = {0x8D, 0x43, 0xFF, 0x85, 0xC0, 0x7D, 0x05, 0x8B, 0x44, 0x24,
                                      0x14, 0x48};
    int ok;

    (void)exe;
    g_crash_fallback = (int)GetPrivateProfileIntA("video", "crash_fallback", 0, ncp_ini);
    ok = patch_code(MODES_RESERVED_CALL, reserved_call, 5, 0xE8,
                    (void *)(ULONG_PTR)reserved_hook);
    ok = ok && patch_code(MODES_CACHE_CALL_1, cache_call_1, 5, 0xE8,
                          (void *)(ULONG_PTR)cache_size_hook);
    ok = ok && patch_code(MODES_CACHE_CALL_2, cache_call_2, 5, 0xE8,
                          (void *)(ULONG_PTR)cache_size_hook);
    ok = ok && patch_jump(MODES_FALLBACK_FROM, fallback, (int)sizeof fallback,
                          (void *)(ULONG_PTR)mode_fallback_trampoline);
    ok = ok && first_mode_install();
    if (ok)
        ncp_log("  video memory read unsigned (capped at 1 GB); the saved mode %s",
                g_crash_fallback ? "steps down after a run that did not end normally, but never "
                "wraps to the largest ([video] crash_fallback=1)" : "is kept at every start "
                "([video] crash_fallback=0); the first display mode is the saved one (B47)");
    return ok;
}

/* ---------------------------------------------------------------- patch: widescreen */

static int patch_imm32(DWORD at, const BYTE *expect, int len, int imm_at, DWORD value);

/* NC.EXE 1.0 (docs/engine/widescreen.md). The game draws as the PlayStation did: a 320 x 240
   picture, each point scaled by one zoom, width / 320, for both axes. 3D points are projected in
   GTELOW_pers around the centre (CurrentOffset x zoom); 2D points (HUD, menus, fades, sprites)
   are scaled in EMUL_DrawPrim and D3D_LOW_drawSPRITE with no offset. Only 4:3 modes are offered.
   With a wider mode this patch takes the zoom from the height instead (height / 240), puts the 3D
   centre in the middle of the screen (the view widens at the sides, the vertical view stays:
   "Hor+"), and moves every 2D point by the side margin, so 2D keeps its shape in the middle. */
#define NC10_RenderWidth     (*(volatile LONG *)0x4C0D1C)
#define NC10_RenderHeight    (*(volatile LONG *)0x4C0D20)
#define NC10_ZoomX           (*(volatile float *)0x4C0D38)   /* FACTEUR_ZOOM_X */
#define NC10_ZoomY           (*(volatile float *)0x4C0D3C)   /* FACTEUR_ZOOM_Y */
#define NC10_OffsetX         (*(volatile LONG *)0x53412C)    /* CurrentOffsetX (PS1 units) */
#define NC10_OffsetY         (*(volatile LONG *)0x534128)    /* CurrentOffsetY */
#define NC10_CentreX         (*(volatile LONG *)0x5339D8)    /* the 3D centre in pixels */
#define NC10_CentreY         (*(volatile LONG *)0x5339DC)
#define NC10_CentreXf        (*(volatile float *)0x5339CC)
#define NC10_CentreYf        (*(volatile float *)0x5339D0)
#define WS_MODE_TEST         0x457621ul  /* D3D_EnumVideoCALLBACK: the 16-bit, 4:3, 16-mode test */
#define WS_MODE_TAKE         0x45764Dul  /* ... a mode passes: the memory test follows */
#define WS_MODE_SKIP         0x4576E8ul  /* ... a mode is left out */
#define WS_SET_OFFSET        0x44CDB0ul  /* SetGeomOffset(x, y), __fastcall */
#define WS_UPDATE_GEOM       0x44CE70ul  /* UpDateGeom(void) */
#define WS_SPRITE_X          0x46F6C4ul  /* D3D_LOW_drawSPRITE: x times the zoom (not the width) */
#define WS_RATIO_MIN         0x156       /* width x 256 / height: above 4:3 (0x155) ... */
#define WS_RATIO_MAX         0x266       /* ... up to 2.4:1 (21:9) */

static const DWORD ws_2d_sites[] = {     /* EMUL_DrawPrim: fmul [FACTEUR_ZOOM_X], each a 2D x */
    0x44F32E, 0x44F454, 0x44F57A, 0x44F6BF, 0x44F7E5, 0x44F90B, 0x44FA31, 0x44FB76, 0x44FC9C,
    0x44FDC2, 0x44FEE7, 0x44FFEC, 0x4500F1, 0x4501F6, 0x45031B, 0x450420, 0x450525, 0x45064A,
    0x45074F, 0x450854, 0x450959, 0x450A73, 0x450ACA, 0x450B21, 0x450B93, 0x450BEB, 0x450C42,
    0x450C99, 0x450D0C, 0x450D63, WS_SPRITE_X};

static int g_ws_on;                      /* [video] widescreen */
static float g_ws_margin;                /* pixels left and right of the 4:3 picture: 0 at 4:3 */
static float g_ws_width43;               /* the width of that 4:3 picture in pixels */
static LONG g_ws_logged_w, g_ws_logged_h;

/* Which modes Direct3D offers: the game's own rule (16-bit, 4:3, at most 16), and with the patch
   on also 16-bit modes wider than 4:3 (up to 21:9) at least 480 lines high. */
static int __fastcall ws_mode_ok(const BYTE *mode)
{
    LONG w = *(const LONG *)(mode + 4), h = *(const LONG *)(mode + 8);
    LONG bits = *(const LONG *)(mode + 0x1C), ratio;
    int ok;

    if (h <= 0 || bits != 16 || NC10_d3d_mode_count >= 16)
        return 0;
    ratio = (w << 8) / h;
    ok = (ratio > 0x153 && ratio < 0x156) ||
         (g_ws_on && ratio >= WS_RATIO_MIN && ratio <= WS_RATIO_MAX && h >= 480);
    if (ok && ratio >= WS_RATIO_MIN)
        ncp_log("widescreen: Direct3D may offer %ldx%ld (%.2f:1)", w, h, (double)w / h);
    return ok;
}

static __declspec(naked) void ws_mode_trampoline(void)
{
    __asm {
        mov ecx, esi                     /* the mode DirectDraw describes */
        call ws_mode_ok
        test eax, eax
        jz skip
        push WS_MODE_TAKE
        ret
    skip:
        push WS_MODE_SKIP
        ret
    }
}

/* SetGeomOffset and UpDateGeom, as the game computes them (the same numbers at 4:3), with the
   zoom from the height and the centre moved to the middle for a wider picture. */
static void ws_geom(void)
{
    LONG w = NC10_RenderWidth, h = NC10_RenderHeight;
    double s, margin = 0.0, cx;

    if (g_ws_on && h > 0 && w * 3 > h * 4) {
        s = (double)h / 240.0;
        margin = ((double)w - 320.0 * s) / 2.0;
    } else {
        s = (double)w * (double)0.003125f;       /* the game's width x (1 / 320) */
    }
    g_ws_margin = (float)margin;
    g_ws_width43 = (float)(320.0 * s);
    NC10_ZoomY = (float)s;
    NC10_CentreY = (LONG)(NC10_OffsetY * s);
    NC10_CentreYf = (float)NC10_CentreY;
    if (NC10_OffsetX == 0x140) {                 /* the PS1's 640-wide modes: half the x zoom */
        NC10_ZoomX = (float)(s * 0.5);
        cx = 160.0 * s;
    } else {
        NC10_ZoomX = (float)s;
        cx = NC10_OffsetX * s;
    }
    NC10_CentreX = (LONG)cx + (LONG)margin;
    NC10_CentreXf = (float)NC10_CentreX;
    if (w != g_ws_logged_w || h != g_ws_logged_h) {
        g_ws_logged_w = w;
        g_ws_logged_h = h;
        ncp_log("widescreen: %ldx%ld: zoom %.3f, 3D centre %ld,%ld, 2D margin %.1f pixels%s", w, h,
                s, NC10_CentreX, NC10_CentreY, margin, margin > 0.0 ? " each side (Hor+)" : "");
    }
}

static void __fastcall ws_SetGeomOffset(LONG x, LONG y)
{
    NC10_OffsetX = x;
    NC10_OffsetY = y;
    ws_geom();
}

static void __fastcall ws_UpDateGeom(void)
{
    ws_geom();
}

/* A 2D point's x in pixels (already times the zoom): moved right by the margin. Points at or
   beyond the 4:3 picture's edges go to the screen's edges, so full-screen fades and backgrounds
   still cover the whole screen. */
static float __cdecl ws_x(float p)
{
    if (g_ws_margin <= 0.0f || p <= 0.0f)
        return p;
    if (p >= g_ws_width43 - 0.5f)
        return p + 2.0f * g_ws_margin;
    return p + g_ws_margin;
}

/* in place of `fmul dword ptr [FACTEUR_ZOOM_X]` (6 bytes) at each 2D site: the same multiply,
   then ws_x; every register and flag kept */
static __declspec(naked) void ws_fmul_x(void)
{
    __asm {
        fmul dword ptr ds:[0x4C0D38]
        pushfd
        push eax
        push ecx
        push edx
        sub esp, 4
        fstp dword ptr [esp]
        call ws_x
        add esp, 4
        pop edx
        pop ecx
        pop eax
        popfd
        ret
    }
}

/* D3D_LOW_DrawBmap shows a picture: the loading and briefing pictures (BN_AffJpg: JPEGs of 640 x
   480; the briefings have the level's name and goal in them). It scales the target rectangle by
   width / 320 and height / 240 and clips it to the screen: BN_AffJpg's target is the whole screen
   in pixels, so in effect every picture fills the screen, stretched in a wide mode. Here, in a
   wide mode, a picture keeps its 4:3 shape in the middle (the sides stay black: DrawBmap opens
   the video again first, which clears it); a target in 320 x 240 units is scaled as 2D is. */
#define WS_BMAP_FROM         0x457B60ul  /* D3D_LOW_DrawBmap: mov esi,[esp+24h] ... the 4 ftol */
#define WS_BMAP_BACK         0x457B9Eul

static void __cdecl ws_bmap_rect(LONG *r)
{
    LONG w = NC10_RenderWidth, h = NC10_RenderHeight;

    if (g_ws_margin > 0.0f && w > 0) {
        double m = g_ws_margin;
        if (r[2] > 320 || r[3] > 240) {          /* in pixels (BN_AffJpg) */
            double k = (double)g_ws_width43 / w;
            r[0] = (LONG)(r[0] * k + m);
            r[2] = (LONG)(r[2] * k + m);
        } else {                                 /* in 320 x 240 units */
            double s = (double)h / 240.0;
            r[0] = (LONG)(r[0] * s + m);
            r[1] = (LONG)(r[1] * s);
            r[2] = (LONG)(r[2] * s + m);
            r[3] = (LONG)(r[3] * s);
        }
    } else {                                     /* the game's own sums */
        float kx = (float)((double)w * (double)(1.0f / 320.0f));
        float ky = (float)((double)h * (double)(1.0f / 240.0f));
        r[0] = (LONG)((double)r[0] * kx);
        r[1] = (LONG)((double)r[1] * ky);
        r[2] = (LONG)((double)r[2] * kx);
        r[3] = (LONG)((double)r[3] * ky);
    }
}

static __declspec(naked) void ws_bmap_trampoline(void)
{
    __asm {
        mov esi, dword ptr [esp + 0x24]  /* the target rectangle (the instruction replaced) */
        push esi
        call ws_bmap_rect
        add esp, 4
        push WS_BMAP_BACK
        ret
    }
}

static int apply_widescreen(HMODULE exe)
{
    /* mov ecx,[esi+1Ch] is before; from cmp ecx,10h to the jge of the 16-mode test */
    static const BYTE mode_test[44] = {
        0x83, 0xF9, 0x10, 0x0F, 0x85, 0xBE, 0x00, 0x00, 0x00, 0x3D, 0x53, 0x01, 0x00, 0x00, 0x0F,
        0x8E, 0xB3, 0x00, 0x00, 0x00, 0x3D, 0x56, 0x01, 0x00, 0x00, 0x0F, 0x8D, 0xA8, 0x00, 0x00,
        0x00, 0x83, 0x3D, 0x78, 0x36, 0x5B, 0x00, 0x10, 0x0F, 0x8D, 0x9B, 0x00, 0x00, 0x00};
    static const BYTE set_offset[5] = {0x83, 0xEC, 0x10, 0xA1, 0x1C};
    static const BYTE update_geom[5] = {0x83, 0xEC, 0x08, 0xA1, 0x1C};
    static const BYTE fmul_x[6] = {0xD8, 0x0D, 0x38, 0x0D, 0x4C, 0x00};
    /* mov esi,[esp+24h]; fild [esi]; fmul [esp+10h]; call ftol (the first of the four) */
    static const BYTE bmap_rect[12] = {0x8B, 0x74, 0x24, 0x24, 0xDB, 0x06, 0xD8, 0x4C, 0x24, 0x10,
                                       0xE8, 0x01};
    int ok, i;

    (void)exe;
    g_ws_on = (int)GetPrivateProfileIntA("video", "widescreen", 1, ncp_ini) != 0;
    if (!g_ws_on) {
        ncp_log("  [video] widescreen=0: only the game's 4:3 modes");
        return 1;
    }
    ok = patch_jump(WS_MODE_TEST, mode_test, (int)sizeof mode_test,
                    (void *)(ULONG_PTR)ws_mode_trampoline);
    ok = ok && patch_jump(WS_SET_OFFSET, set_offset, 5, (void *)(ULONG_PTR)ws_SetGeomOffset);
    ok = ok && patch_jump(WS_UPDATE_GEOM, update_geom, 5, (void *)(ULONG_PTR)ws_UpDateGeom);
    ok = ok && patch_jump(WS_BMAP_FROM, bmap_rect, (int)sizeof bmap_rect,
                          (void *)(ULONG_PTR)ws_bmap_trampoline);
    for (i = 0; ok && i < (int)(sizeof ws_2d_sites / sizeof ws_2d_sites[0]); i++)
        ok = patch_code(ws_2d_sites[i], fmul_x, 6, 0xE8, (void *)(ULONG_PTR)ws_fmul_x);
    if (ok)
        ncp_log("  Direct3D also offers 16-bit modes wider than 4:3 (to 21:9, 480 lines or more);"
                " in one, the 3D view widens at the sides and 2D stays 4:3 in the middle");
    return ok;
}

/* Part of video_modes (B47): the first display mode. LS_Main always sets 640x480 first; the
   saved mode follows when Direct3D opens, a second SetDisplayMode. dgVoodoo2 keeps its output at
   the first mode, so every larger mode was shown squeezed into 640x480 (in a window: in its
   top-left corner). Here LS_Main's first mode is the saved one, when DirectDraw lists it in 16
   bits and the Direct3D list will accept it; otherwise 640x480 as before. */
typedef int (__fastcall *LS_SETVIDEOMODEEX)(void *var, int w, int h, int bits, unsigned flags);
typedef void (__fastcall *ENUMVIDEOCALLBACK)(const BYTE *mode);
#define NC10_LS_SetVideoModeEx ((LS_SETVIDEOMODEEX)0x459160)
#define NC10_EnumVideoCALLBACK ((ENUMVIDEOCALLBACK)0x449A10)
#define FIRST_ENUM_CALLBACK  0x44989Bul  /* LS_Main: mov edx, EnumVideoCALLBACK */
#define FIRST_SET_MODE_CALL  0x4498C4ul  /* LS_Main: call LS_SetVideoModeEx(640, 480, 16) */

static int g_first_w, g_first_h, g_first_listed;
static void first_mode_read(void);
static int call_to(DWORD at, DWORD target, void *hook);

static void __fastcall first_enum_callback(const BYTE *mode)
{
    static int read;

    if (!read) {
        read = 1;
        first_mode_read();
    }
    if (*(const LONG *)(mode + 0x1C) == 16 && *(const LONG *)(mode + 4) == g_first_w &&
        *(const LONG *)(mode + 8) == g_first_h)
        g_first_listed = 1;
    NC10_EnumVideoCALLBACK(mode);
}

/* would the Direct3D list (D3D_EnumVideoCALLBACK, with widescreen's rule) take this mode? */
static int first_mode_accepted(int w, int h)
{
    int ratio = h > 0 ? (w << 8) / h : 0;
    return (ratio > 0x153 && ratio < 0x156) ||
           (g_ws_on && ratio >= WS_RATIO_MIN && ratio <= WS_RATIO_MAX && h >= 480);
}

static int __fastcall first_set_mode(void *var, int w, int h, int bits, unsigned flags)
{
    if (g_first_w && (g_first_w != w || g_first_h != h)) {
        if (g_first_listed && first_mode_accepted(g_first_w, g_first_h)) {
            ncp_log("video_modes: the first display mode is the saved %dx%d, not %dx%d (B47)",
                    g_first_w, g_first_h, w, h);
            w = g_first_w;
            h = g_first_h;
        } else {
            ncp_log("video_modes: the saved %dx%d is %s: the first display mode stays %dx%d",
                    g_first_w, g_first_h, g_first_listed ? "not one Direct3D offers"
                    : "not listed in 16 bits", w, h);
        }
    }
    return NC10_LS_SetVideoModeEx(var, w, h, bits, flags);
}

/* reads VideoMode\Mode where the game will read it (settings_per_user: the port's key) */
static void first_mode_read(void)
{
    HKEY key;
    char mode[32], path[160];
    DWORD type, size = sizeof mode - 1;
    LONG r;

    if (g_reg_redirect) {
        snprintf(path, sizeof path, "%s\\VideoMode", NCP_GAME_KEY);
        r = RegOpenKeyExA(HKEY_CURRENT_USER, path, 0, KEY_QUERY_VALUE, &key);
    } else {
        r = RegOpenKeyExA(HKEY_LOCAL_MACHINE, "SOFTWARE\\Activision\\Nightmare Creatures\\VideoMode",
                          0, KEY_QUERY_VALUE, &key);
    }
    if (r != ERROR_SUCCESS)
        return;
    memset(mode, 0, sizeof mode);
    if (RegQueryValueExA(key, "Mode", NULL, &type, (BYTE *)mode, &size) == ERROR_SUCCESS &&
        type == REG_SZ && sscanf(mode, "%dx%d", &g_first_w, &g_first_h) != 2)
        g_first_w = g_first_h = 0;
    RegCloseKey(key);
}

/* B47, part 2: a resolution change during a run (Display Options). CheckVideoMode closes the
   renderer and opens it again in the new mode on the same DirectDraw object, so dgVoodoo2 keeps
   its output at the old size. Here DirectDraw itself is released and created again in between,
   with the game's own routines (those it uses for a separate 3D card). */
typedef int (__fastcall *LS_SHUTGRAPHICSYSTEMEX)(void *var);
typedef int (__fastcall *LS_INITGRAPHICSYSTEMEX)(void *var, void *window);
#define NC10_LS_ShutGraphicSystemEx ((LS_SHUTGRAPHICSYSTEMEX)0x459110)
#define NC10_LS_InitGraphicSystemEx ((LS_INITGRAPHICSYSTEMEX)0x459090)
#define NC10_LS_Var            ((void *)0x946980)
#define CHANGE_CLOSE_CALL      0x453FBEul  /* CheckVideoMode: call [Device + 108h] (CloseVideo) */

static void __cdecl mode_change_restart(void)
{
    NC10_LS_ShutGraphicSystemEx(NC10_LS_Var);
    NC10_LS_InitGraphicSystemEx(NC10_LS_Var, NULL);
    ncp_log("video_modes: the resolution changes: DirectDraw started again (B47)");
}

static __declspec(naked) void mode_change_close(void)
{
    __asm {
        call dword ptr [ecx + 0x108]      /* the renderer's CloseVideo (the call replaced) */
        jmp mode_change_restart           /* returns to CheckVideoMode */
    }
}

static int first_mode_install(void)
{
    static const BYTE mov_edx[5] = {0xBA, 0x10, 0x9A, 0x44, 0x00};
    int ok;

    ok = patch_imm32(FIRST_ENUM_CALLBACK, mov_edx, 5, 1,
                     (DWORD)(ULONG_PTR)first_enum_callback);
    ok = ok && call_to(FIRST_SET_MODE_CALL, (DWORD)(ULONG_PTR)NC10_LS_SetVideoModeEx,
                       (void *)(ULONG_PTR)first_set_mode);
    if (ok) {
        static const BYTE close_call[6] = {0xFF, 0x91, 0x08, 0x01, 0x00, 0x00};
        ok = patch_code(CHANGE_CLOSE_CALL, close_call, 6, 0xE8,
                        (void *)(ULONG_PTR)mode_change_close);
    }
    return ok;
}

/* --------------------------------------------------------- patch: direct3d_default */

/* NC.EXE 1.0 (docs/engine/renderer.md 2.1): InitDevice (0x4499CD) lists Direct3D and PowerVR
   only when HAL_Enable is on. It starts at 0, and only LoadDirect3DSetup (0x4493E2) writes it,
   from HAL\EnableHAL when that value exists: a value only the setup program NCSETUP.EXE writes. */
#define NC10_HAL_Enable (*(volatile LONG *)0x4D1CE8)

static int apply_direct3d_default(HMODULE exe)
{
    (void)exe;
    if (NC10_HAL_Enable != 0) {
        ncp_log("  HAL_Enable is %ld, not the 0 it should start at: not changed", NC10_HAL_Enable);
        return 0;
    }
    NC10_HAL_Enable = 1;
    ncp_log("  HAL_Enable starts at 1: Direct3D is offered unless the registry's HAL\\EnableHAL "
            "is 0 or the game is started with -PC");
    return 1;
}

/* ----------------------------------------------------------- patch: attract_demos */

/* NC.EXE 1.0 (docs/engine/game-flags.md, "When the attract demo starts"): when the title menu's
   750-frame countdown runs out, set_main_menu plays the intro (0x42782D: mov ecx,"\STREAM1.EXE;1";
   call play_this_stream). PS1 Europe plays the next of six demos instead, and the intro after
   the sixth. The PC keeps that demo cycle at 0x4272FF (reached only when the menu level fails to
   load): the next level of the table at 0x4B62B8 (4, 10, 12, 2, 11, 7), set_self_running, and
   the function's own return. Its stack is the same as at 0x42782D.
   GT_SelfDemo_Init reads the recording from 0x8EFD60 (0x441B60: mov ecx,[0x8EFD60]), a level-file
   offset made into an address; the PC's level files have the recordings cut out, so the patch
   hands over PS1 Europe's from DEMO\MAPnn.DEM (test_install.py demos).
   An enemy chooses among the attacks whose reach (word +0x0E of the animation record) is longer
   than its distance to the hero (do_perso_phase_attak), and the PC's level files carry slightly
   different reaches from Europe's, so the recorded moves drift out of step. DEMO\MAPnn.RCH lists
   them (name, offset in the unpacked level file, PC value, Europe's value); when a demo starts the
   patch writes Europe's values into the level file in memory (ffcdorg, 0x8F18F0), each one only
   where the name and the PC value are found. The game reads the file again for every level
   start (load_ffcd_fileHD), so a normal game keeps the PC's values.
   The clock: a recording stores per frame the clock step in PS1 Europe's counts (50 a second).
   GetMyCurrentTime (0x4433D0) turns counts into the game's time unit (1/1,200 s) as
   counts x 1,200 / 60 on the PC (and on the NTSC PlayStations), x 1,200 / 50 on PS1 Europe; every
   character timer (attack pauses, stuns, the enemies' thinking) runs on that time. So while a
   demo plays, the patch's own GetMyCurrentTime divides by 50, and GT_UnBlockAnimPerso's way back
   (0x408E12: time x 60 / 1,200) uses 50: the same as Europe's program (docs/engine/versions.md,
   "Europe's PAL adaptations"). Outside a demo both stay as on the PC.
   The camera: the PC's own camera (Seb_RunCam, 0x445200; the PlayStation's is different) moves
   by the real milliseconds since its last frame (LS_ReadTimer, called at 0x44521C and 0x445226).
   What is in view then depends on the machine's speed, and so does the number of random numbers
   the effects draw (Myrand is shared with the enemies' decisions): two runs of the same demo
   parted after 8 s. The camera is the PlayStation's (docs/engine/camera.md), except that the PS1
   moves it one step per drawn frame with a speed limit of 41. The PC's rule turns milliseconds
   into steps, (ms x 30 + 500) / 1000, and a limit, (ms x 1230 + 20500) / 1000: at exactly 17 ms
   both are the PS1's (1 step, 41). So both calls go to one continuous clock that during a demo
   advances 17 ms per game frame, and with the real time otherwise. */
#define DEMO_INTRO_AT     0x42782Dul
#define DEMO_INTRO_BACK   0x427837ul
#define DEMO_CYCLE        0x4272FFul
#define DEMO_STREAM_NAME  0x4BB558ul   /* "\STREAM1.EXE;1" */
#define DEMO_PLAY_STREAM  0x426E10ul   /* play_this_stream, fastcall ecx = name */
#define DEMO_POINTER_AT   0x441B60ul
#define NC10_cur_slf_demo (*(volatile LONG *)0x4D0B44)
#define NC10_demo_levels  ((const SHORT *)0x4B62B8)
#define NC10_level        (*(volatile SHORT *)0x4D0C78)   /* an index into the level table */
#define NC10_level_table  ((const BYTE *)0x4B61BC)         /* 20 entries of 12 bytes: map, hero, ... */
#define NC10_level_count  20
#define NC10_demo_pointer (*(BYTE *volatile *)0x8EFD60)
#define NC10_ffcdorg      (*(BYTE *volatile *)0x8F18F0)   /* the level's unpacked .004/.008 file */
#define DEMO_CLOCK_AT     0x4433D0ul   /* GetMyCurrentTime, fastcall (ecx, edx, one on the stack) */
#define DEMO_UNBLOCK_AT   0x408E12ul   /* GT_UnBlockAnimPerso: edx = time x 60 / 1,200 */
#define DEMO_CAM_TIMER1   0x44521Cul   /* Seb_RunCam: call LS_ReadTimer */
#define DEMO_CAM_TIMER2   0x445226ul
#define DEMO_LS_READTIMER 0x453980ul
#define NC10_calls        (*(volatile LONG *)0x4D0C70)
#define NC10_callscount_v (*(volatile LONG *)0x4D0C74)
#define NC10_deltacalls   (*(volatile LONG *)0x8E8210)
#define NC10_myCurrentTime (*(volatile LONG *)0x4D0C68)
#define NC10_game_pref    (*(DWORD *volatile *)0x4C00D0)  /* word 0: bits 0x10 / 0x20 = a demo */
#define DEMO_MAX_LEVEL    32

static BYTE *g_demo[DEMO_MAX_LEVEL];   /* the recordings loaded, by map number (MAPn); each 4 bytes before its block */
static BYTE *g_reach[DEMO_MAX_LEVEL];  /* their reach tables (16-byte entries), or NULL */
static DWORD g_reach_len[DEMO_MAX_LEVEL];
static LONG g_demos_played;
static volatile LONG g_demo_clock;     /* 1 while one of our recordings plays: Europe's 50 a second */
/* The character table (game_data +0x130: 40 characters + 1). Phase 8 step 1 moves it; every
   reader in the port goes through these two so it follows. */
static BYTE **g_char_table = (BYTE **)(ULONG_PTR)0x8EA670;
static int g_char_count = 41;
#define NCP_CREATURES (g_char_count - 1)   /* creature slots; the hero is the last entry */

static BYTE *ncp_char_slot(int i)
{
    return (i >= 0 && i < g_char_count) ? g_char_table[i] : NULL;
}

static void demo_trace_chars(void);
static int g_demo_trace;               /* [patches] attract_demos_trace: log every frame of the replay */
static LONG g_demo_frame;
#define NC10_randcpt      (*(volatile BYTE *)0x4D0B1C)     /* Myrand's position in its table */
#define NC10_selfdemo_off (*(volatile LONG *)0x4D0C64)     /* the recording's current step */
#define NC10_hero         (*(BYTE *volatile *)0x8EA540)    /* game_data: the hero's Perso record */


/* Trace only: who draws the random numbers. Myrand (0x40ED60) goes to demo_rand_stub, which notes
   its caller's return address during a demo and then does Myrand's own work. The clock routine
   writes the notes once a frame ("demo draws: ..."), to compare with PS1 Europe's
   (tools/capture/ps1_trace.py --draws). */
#define DEMO_MYRAND_AT    0x40ED60
#define DEMO_DRAWS_MAX    512
static DWORD g_draws[DEMO_DRAWS_MAX];
static int g_draws_n, g_draws_lost;

static void __cdecl demo_rand_note(DWORD caller)
{
    if (!g_demo_clock)
        return;
    if (g_draws_n < DEMO_DRAWS_MAX)
        g_draws[g_draws_n++] = caller;
    else
        g_draws_lost++;
}

static void demo_draws_flush(void)
{
    char line[DEMO_DRAWS_MAX * 7 + 64];
    int i, len;
    if (g_draws_n == 0 && g_draws_lost == 0)
        return;
    len = snprintf(line, sizeof line, "demo draws: %d", g_draws_n + g_draws_lost);
    for (i = 0; i < g_draws_n && len < (int)sizeof line - 8; i++)
        len += snprintf(line + len, sizeof line - len, " %lx", (unsigned long)g_draws[i]);
    ncp_log("%s", line);
    g_draws_n = g_draws_lost = 0;
}

static __declspec(naked) void demo_rand_stub(void)
{
    __asm {
        mov eax, [esp]
        push eax
        call demo_rand_note
        add esp, 4
        /* Myrand as in NC.EXE 1.0 (eax, ecx, edx changed, as there) */
        mov al, byte ptr ds:[0x4D0B1C]
        xor edx, edx
        inc al
        and al, 0x3F
        mov byte ptr ds:[0x4D0B1C], al
        movzx ecx, al
        mov dl, byte ptr [ecx + 0x4BA630]
        mov ecx, edx
        mov eax, ecx
        shl eax, 8
        or eax, ecx
        ret
    }
}

/* GetMyCurrentTime as in NC.EXE 1.0, with PS1 Europe's 50 counts a second during our demos. */
static void __fastcall demo_GetMyCurrentTime(int measure, int replay, int keep_time)
{
    LONG rate = 60;
    if (g_demo_clock) {
        if (NC10_game_pref[0] & 0x30)
            rate = 50;
        else
            g_demo_clock = 0;          /* the demo is over */
    }
    if (measure) {
        NC10_deltacalls = NC10_callscount_v - NC10_calls;
        NC10_calls = NC10_callscount_v;
    } else if (replay) {
        NC10_calls = NC10_calls + NC10_deltacalls;
        if (g_demo_trace && g_demo_clock) {
            demo_draws_flush();        /* the draws of the frame before this line */
            /* the same fields as tools/capture/ps1_trace.py logs on PS1 Europe */
            BYTE *hero = NC10_hero;
            ncp_log("demo trace: calls %ld step %ld rand %u hero %ld %ld %ld act %u sect %ld",
                    (long)NC10_calls, (long)NC10_selfdemo_off, (unsigned)NC10_randcpt,
                    hero ? (long)(*(LONG *)(hero + 0x27C) >> 8) : -1L,
                    hero ? (long)(*(LONG *)(hero + 0x280) >> 8) : -1L,
                    hero ? (long)(*(LONG *)(hero + 0x284) >> 8) : -1L,
                    hero ? (unsigned)hero[0x388] : 255u,
                    (long)*(volatile LONG *)0x4D0BD0);   /* NewNbSectorAff: map sectors drawn */
            demo_trace_chars();
        }
        if (g_demo_clock)
            g_demo_frame++;
    } else {
        NC10_calls = NC10_callscount_v;
    }
    if (!keep_time)
        NC10_myCurrentTime = (NC10_calls * 1200) / rate;
}

/* Phase 8 comparison harness: every character's state in the same frame, one line
   "demo chars: slot:x,y,z,health,type,phase ..." (the hero as slot h; positions in whole units, +0x27C..+0x284 >> 8;
   health +0x35A; type +0x388; phase +0x39B). tools/port/harness.py compares two runs' logs. */
static void demo_trace_chars(void)
{
    char line[41 * 48 + 16];
    size_t n = 0;
    int i;
    for (i = 0; i < g_char_count; i++) {
        BYTE *p = ncp_char_slot(i);
        if (!p)
            continue;
        if (i == NCP_CREATURES)
            n += (size_t)snprintf(line + n, sizeof line - n, " h");      /* the hero, last */
        else
            n += (size_t)snprintf(line + n, sizeof line - n, " %d", i);
        n += (size_t)snprintf(line + n, sizeof line - n, ":%ld,%ld,%ld,%d,%u,%u",
                              (long)(*(LONG *)(p + 0x27C) >> 8), (long)(*(LONG *)(p + 0x280) >> 8),
                              (long)(*(LONG *)(p + 0x284) >> 8), (int)*(SHORT *)(p + 0x35A),
                              (unsigned)p[0x388], (unsigned)p[0x39B]);
        if (n >= sizeof line - 48)
            break;
    }
    line[n] = 0;
    ncp_log("demo chars:%s", line);
}

/* GT_UnBlockAnimPerso: time back to counts, x rate / 1,200 (edx in and out; ecx kept). */
static LONG __cdecl demo_unblock_counts(LONG time)
{
    LONG rate = (g_demo_clock && (NC10_game_pref[0] & 0x30)) ? 50 : 60;
    return (time * rate) / 1200;
}

/* The camera's timer, in milliseconds. One continuous clock: outside a demo it advances with
   LS_ReadTimer, during a demo by 17 ms per game frame (from where it stood when the demo
   began), and it never jumps when switching: the camera takes the difference between two
   frames, and a jump of the whole real time (the first version) threw it off the map. */
static LONG g_cam_virtual, g_cam_real, g_cam_at_demo;
static int g_cam_started;

static LONG __cdecl demo_camera_timer(void)
{
    LONG real = ((LONG(__cdecl *)(void))(ULONG_PTR)DEMO_LS_READTIMER)();
    if (!g_cam_started) {
        g_cam_started = 1;
        g_cam_virtual = real;
    } else if (g_demo_clock && (NC10_game_pref[0] & 0x30)) {
        g_cam_virtual = g_cam_at_demo + g_demo_frame * 17;   /* one PS1 camera step a frame */
    } else {
        g_cam_virtual += real - g_cam_real;
    }
    g_cam_real = real;
    return g_cam_virtual;
}

static __declspec(naked) void demo_unblock_stub(void)
{
    __asm {
        push ecx
        push edx
        call demo_unblock_counts
        add esp, 4
        pop ecx
        mov edx, eax
        ret
    }
}

/* Reads DEMO\MAPnn.DEM next to NC.EXE for each level of the demo table; keeps the ones that look
   like a recording (entry 0 = 00 00 01 00, ends with "ALAN" and a zero word). */
static int demo_load_all(void)
{
    char folder[MAX_PATH], path[MAX_PATH + 32], *slash;
    int i, loaded = 0;

    if (!GetModuleFileNameA(NULL, folder, MAX_PATH) || !(slash = strrchr(folder, '\\')))
        return 0;
    *slash = 0;
    for (i = 0; i < 6; i++) {
        int level = NC10_demo_levels[i];
        HANDLE f;
        DWORD size, got = 0;
        unsigned long steps;
        BYTE *buf;

        if (level <= 0 || level >= DEMO_MAX_LEVEL || g_demo[level])
            continue;
        snprintf(path, sizeof path, "%s\\DEMO\\MAP%02d.DEM", folder, level);
        f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        if (f == INVALID_HANDLE_VALUE) {
            ncp_log("  level %d: no recording (%s)", level, path);
            continue;
        }
        size = GetFileSize(f, NULL);
        /* 4 bytes in front: PS1 Europe's pointer lies one entry before the block, and the reader
           steps forward before it reads, so the block's entry 0 is the first one played (found
           by tracing both machines: tools/capture/ps1_trace.py). The 4 bytes are never read. */
        buf = (size >= 16 && size <= 65536) ? (BYTE *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, size + 4) : NULL;
        if (buf && (!ReadFile(f, buf + 4, size, &got, NULL) || got != size))
            got = 0;
        CloseHandle(f);
        if (!buf || got != size || memcmp(buf + 4, "\0\0\1\0", 4) != 0 ||
            memcmp(buf + 4 + size - 8, "ALAN\0\0\0\0", 8) != 0 || size % 4 != 0) {
            ncp_log("  level %d: %s is not a demo recording: not used", level, path);
            if (buf)
                HeapFree(GetProcessHeap(), 0, buf);
            continue;
        }
        g_demo[level] = buf;
        loaded++;
        steps = size / 4 - 3;

        /* the reach table: optional; without it the demo may drift out of step */
        snprintf(path, sizeof path, "%s\\DEMO\\MAP%02d.RCH", folder, level);
        f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        if (f != INVALID_HANDLE_VALUE) {
            size = GetFileSize(f, NULL);
            got = 0;
            buf = (size >= 16 && size <= 65536 && size % 16 == 0)
                      ? (BYTE *)HeapAlloc(GetProcessHeap(), 0, size) : NULL;
            if (buf && ReadFile(f, buf, size, &got, NULL) && got == size) {
                g_reach[level] = buf;
                g_reach_len[level] = size;
            } else if (buf) {
                HeapFree(GetProcessHeap(), 0, buf);
            }
            CloseHandle(f);
        }
        ncp_log("  level %d: recording of %lu steps, %lu attack reach(es) from PS1 Europe", level,
                steps, (unsigned long)(g_reach_len[level] / 16));
    }
    return loaded;
}

/* Is [p, p + n) committed, writable memory? */
static int demo_writable(BYTE *p, DWORD n)
{
    MEMORY_BASIC_INFORMATION mi;
    if (!VirtualQuery(p, &mi, sizeof mi) || mi.State != MEM_COMMIT)
        return 0;
    if (!(mi.Protect & (PAGE_READWRITE | PAGE_EXECUTE_READWRITE | PAGE_WRITECOPY)))
        return 0;
    return p + n <= (BYTE *)mi.BaseAddress + mi.RegionSize;
}

/* Europe's attack reaches into the level file in memory, each where its name and PC value are. */
static void demo_apply_reaches(int map)
{
    BYTE *base = NC10_ffcdorg, *t = g_reach[map];
    DWORD i, n = g_reach_len[map] / 16, done = 0, skipped = 0;

    if (!t || !base)
        return;
    for (i = 0; i < n; i++, t += 16) {
        DWORD at = *(DWORD *)(t + 8);
        WORD pc = *(WORD *)(t + 12), eu = *(WORD *)(t + 14);
        BYTE *field = base + at, *name = field - 0x0E;
        if (at < 0x0E || !demo_writable(name, 0x10) || memcmp(name, t, 8) != 0 ||
            *(WORD *)field != pc) {
            skipped++;
            continue;
        }
        *(WORD *)field = eu;
        done++;
    }
    ncp_log("attract_demos: %lu attack reach(es) set to PS1 Europe's, %lu not found", done, skipped);
}

/* Called when the countdown has run out: 1 = the next demo (the PC's demo cycle), 0 = the intro. */
static int __cdecl demo_or_intro(void)
{
    LONG cur = NC10_cur_slf_demo;
    int level;

    if (cur >= 6) {
        NC10_cur_slf_demo = 0;     /* as on PS1 Europe: after the sixth demo, the intro; then again */
        ncp_log("attract_demos: six demos played: the intro, then the demos start over");
        return 0;
    }
    level = NC10_demo_levels[cur < 0 ? 0 : cur];
    if (level <= 0 || level >= DEMO_MAX_LEVEL || !g_demo[level]) {
        ncp_log("attract_demos: no recording for level %d: the intro", level);
        return 0;
    }
    g_demos_played++;
    ncp_log("attract_demos: demo %ld of 6: level %d", cur + 1, level);
    return 1;
}

static __declspec(naked) void demo_countdown_trampoline(void)
{
    __asm {
        call demo_or_intro
        test eax, eax
        jz intro
        push DEMO_CYCLE
        ret
    intro:
        mov ecx, DEMO_STREAM_NAME
        mov eax, DEMO_PLAY_STREAM
        call eax
        push DEMO_INTRO_BACK
        ret
    }
}

/* Trace mode: NC.EXE's .data section (0x4B6000, 0x493730 bytes) at a demo start, written to
   DEMO\TRACE_n.BIN, so two runs can be compared for state carried over into the demo. */
static void demo_trace_dump(void)
{
    char path[MAX_PATH + 32], *slash;
    HANDLE f;
    DWORD put;
    if (!GetModuleFileNameA(NULL, path, MAX_PATH) || !(slash = strrchr(path, '\\')))
        return;
    snprintf(slash, (size_t)(path + sizeof path - slash), "\\DEMO\\TRACE_%ld.BIN", (long)g_demos_played);
    f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
    if (f == INVALID_HANDLE_VALUE)
        return;
    WriteFile(f, (const void *)(ULONG_PTR)0x4B6000, 0x493730, &put, NULL);
    CloseHandle(f);
}

/* Called from GT_SelfDemo_Init in place of reading 0x8EFD60. The game's `level` is an index into
   its level table; the demo table and the recordings go by map number, the entry's first byte. */
static BYTE *__cdecl demo_recording(void)
{
    int index = NC10_level, map = -1;
    if (index >= 0 && index < NC10_level_count)
        map = NC10_level_table[index * 12];
    if (map > 0 && map < DEMO_MAX_LEVEL && g_demo[map]) {
        ncp_log("attract_demos: map %d (level index %d) plays PS1 Europe's recording", map, index);
        demo_apply_reaches(map);
        g_demo_clock = 1;
        g_demo_frame = 0;
        g_cam_at_demo = g_cam_virtual;
        if (g_demo_trace)
            demo_trace_dump();
        ncp_log("attract_demos: clock at the start: calls %ld, callscount %ld, time %ld, deltacalls %ld",
                (long)NC10_calls, (long)NC10_callscount_v, (long)NC10_myCurrentTime,
                (long)NC10_deltacalls);
        return g_demo[map];
    }
    return NC10_demo_pointer;
}

static __declspec(naked) void demo_pointer_stub(void)
{
    __asm {
        push eax            /* eax holds the recording length mask computed just before */
        push edx
        call demo_recording
        mov ecx, eax
        pop edx
        pop eax
        ret
    }
}

static int apply_attract_demos(HMODULE exe)
{
    /* mov ecx,0x4BB558; call play_this_stream (rel32 to 0x426E10) */
    static const BYTE intro[10] = {0xB9, 0x58, 0xB5, 0x4B, 0x00, 0xE8, 0xD9, 0xF5, 0xFF, 0xFF};
    static const BYTE pointer[6] = {0x8B, 0x0D, 0x60, 0xFD, 0x8E, 0x00};  /* mov ecx,[0x8EFD60] */
    /* test ecx,ecx; je +17h; mov eax,[0x4D0C74] */
    static const BYTE clock[9] = {0x85, 0xC9, 0x74, 0x17, 0xA1, 0x74, 0x0C, 0x4D, 0x00};
    /* lea eax,[edx+edx*2]; lea edx,[eax+eax*4]; mov eax,0x1B4E81B5; shl edx,2; imul edx; sar edx,7;
       mov eax,edx; shr eax,31; add edx,eax: edx = edx x 60 / 1,200 */
    static const BYTE unblock[26] = {0x8D, 0x04, 0x52, 0x8D, 0x14, 0x80, 0xB8, 0xB5, 0x81, 0x4E,
                                     0x1B, 0xC1, 0xE2, 0x02, 0xF7, 0xEA, 0xC1, 0xFA, 0x07, 0x8B,
                                     0xC2, 0xC1, 0xE8, 0x1F, 0x03, 0xD0};
    static const BYTE cam1[5] = {0xE8, 0x5F, 0xE7, 0x00, 0x00};   /* call LS_ReadTimer */
    static const BYTE cam2[5] = {0xE8, 0x55, 0xE7, 0x00, 0x00};
    static const BYTE myrand[5] = {0xA0, 0x1C, 0x0B, 0x4D, 0x00};  /* mov al,[0x4D0B1C] */
    int n, ok;

    (void)exe;
    g_demo_trace = GetPrivateProfileIntA("patches", "attract_demos_trace", 0, ncp_ini);
    n = demo_load_all();
    if (n == 0) {
        ncp_log("  no recordings in the game folder's DEMO (test_install.py demos): not applied");
        return 0;
    }
    ok = patch_code(DEMO_POINTER_AT, pointer, (int)sizeof pointer, 0xE8,
                    (void *)(ULONG_PTR)demo_pointer_stub);
    ok = ok && patch_jump(DEMO_INTRO_AT, intro, (int)sizeof intro,
                          (void *)(ULONG_PTR)demo_countdown_trampoline);
    ok = ok && patch_jump(DEMO_CLOCK_AT, clock, (int)sizeof clock,
                          (void *)(ULONG_PTR)demo_GetMyCurrentTime);
    ok = ok && patch_code(DEMO_UNBLOCK_AT, unblock, (int)sizeof unblock, 0xE8,
                          (void *)(ULONG_PTR)demo_unblock_stub);
    ok = ok && patch_code(DEMO_CAM_TIMER1, cam1, (int)sizeof cam1, 0xE8,
                          (void *)(ULONG_PTR)demo_camera_timer);
    ok = ok && patch_code(DEMO_CAM_TIMER2, cam2, (int)sizeof cam2, 0xE8,
                          (void *)(ULONG_PTR)demo_camera_timer);
    if (ok && g_demo_trace)
        ok = patch_jump(DEMO_MYRAND_AT, myrand, (int)sizeof myrand, (void *)(ULONG_PTR)demo_rand_stub);
    if (ok)
        ncp_log("  %d recording(s) from PS1 Europe; the title menu's countdown plays the demos in "
                "turn, then the intro, as on PS1 Europe", n);
    return ok;
}

/* ------------------------------------------------------------------ focus_restore (B40) */

/* Losing the focus can end the game (B40, docs/BUG_LIST.md). The inactive window is repainted,
   the repaint draws on the screen surface, and LibSys's LSI_RestoreBmap (0x4622E0) asks
   DirectDraw for each lost surface back (IDirectDrawSurface::Restore). It accepts one refusal,
   DDERR_WRONGMODE (it then rebuilds its surfaces); every other refusal is a fatal LS_Error. With
   the focus gone a wrapper's full screen answers DDERR_NOEXCLUSIVEMODE: "not now, you are not in
   front". That refusal now skips the surface quietly: flipping, filling and locking each call
   the restore again first (LSI_RestoreSurface), so it is asked for again at the next draw, and
   succeeds once the game is in front. Each of the three checks (screen, back buffer, the bitmap)
   is `test eax,eax; je <refill>; mov ecx,eax` (6 bytes) before the error call: a call to ours
   in its place, which goes on to the refill (0), past it (not now) or to the error (anything
   else, unchanged).

   That alone turns the crash into a freeze (run "focus 5": the window stopped answering): the
   fill, flip, blit and lock routines each loop "draw; if the surface is lost, LSI_RestoreSurface;
   again" and stop only when LSI_RestoreSurface returns 0, which it never does; and the repaint
   runs inside LSYS_UpdateEvent, whose re-entry guard keeps the loop from handling messages. So
   LSI_RestoreSurface (0x462410) is replaced by an exact copy that returns 0 when a surface was
   left for later: fill, flip and blit then stop for this frame. A lock cannot (0 means an error
   box there): for it the copy waits 10 ms and returns 1, so it tries again; locks come from the
   game loop, not the repaint, so messages are handled in between. */
#define FOCUS_NOEXCLUSIVE 0x887600E1UL     /* DDERR_NOEXCLUSIVEMODE */
#define FOCUS_LOCK_RETURN 0x4632A4         /* LSYS_LockRect, after its call of LSI_RestoreSurface */
static volatile LONG g_focus_skips;
static volatile LONG g_focus_skipped;      /* set by a skip, read by focus_RestoreSurface */

static void __cdecl focus_note_skip(void)
{
    g_focus_skipped = 1;
    if (InterlockedIncrement(&g_focus_skips) <= 3)
        ncp_log("focus_restore: DirectDraw answered \"no exclusive mode\" (the game is not in "
                "front): surface left for the next draw");
}

#define FOCUS_STUB(n, ok, skip, err)                         \
    static __declspec(naked) void focus_stub##n(void)        \
    {                                                        \
        __asm add esp, 4                                     \
        __asm test eax, eax                                  \
        __asm jz go_ok                                       \
        __asm cmp eax, FOCUS_NOEXCLUSIVE                     \
        __asm je go_skip                                     \
        __asm mov ecx, eax                                   \
        __asm push err                                       \
        __asm ret                                            \
        __asm go_ok:                                         \
        __asm push ok                                        \
        __asm ret                                            \
        __asm go_skip:                                       \
        __asm call focus_note_skip                           \
        __asm push skip                                      \
        __asm ret                                            \
    }

FOCUS_STUB(1, 0x46233F, 0x46234A, 0x46231F)   /* the screen ("Cannot restore primary") */
FOCUS_STUB(2, 0x46239B, 0x4623A7, 0x46237A)   /* the back buffer */
FOCUS_STUB(3, 0x4623ED, 0x4623F8, 0x4623CD)   /* the bitmap's own surface */

/* LSI_RestoreSurface as in NC.EXE 1.0 (__fastcall: two bitmaps in ecx, edx), but 0 = "not now". */
static int __fastcall focus_RestoreSurface(int screen, int other)
{
    void *caller = _ReturnAddress();
    g_focus_skipped = 0;
    ((void(__cdecl *)(void))(ULONG_PTR)0x459C20)();               /* LSYS_UpdateEvent */
    ((int(__fastcall *)(int))(ULONG_PTR)0x4622E0)(screen);        /* LSI_RestoreBmap */
    ((int(__fastcall *)(int))(ULONG_PTR)0x4622E0)(other);
    if (!g_focus_skipped)
        return 1;
    if ((ULONG_PTR)caller == FOCUS_LOCK_RETURN) {
        Sleep(10);
        return 1;
    }
    return 0;
}

static int apply_focus_restore(HMODULE exe)
{
    static const BYTE restore_surface[6] = {0x56, 0x57, 0x8B, 0xF2, 0x8B, 0xF9};
    static const BYTE site1[6] = {0x85, 0xC0, 0x74, 0x22, 0x8B, 0xC8};
    static const BYTE site2[6] = {0x85, 0xC0, 0x74, 0x23, 0x8B, 0xC8};
    static const BYTE site3[6] = {0x85, 0xC0, 0x74, 0x22, 0x8B, 0xC8};
    int ok;
    (void)exe;
    ok = patch_code(0x462319, site1, 6, 0xE8, (void *)(ULONG_PTR)focus_stub1);
    ok = ok && patch_code(0x462374, site2, 6, 0xE8, (void *)(ULONG_PTR)focus_stub2);
    ok = ok && patch_code(0x4623C7, site3, 6, 0xE8, (void *)(ULONG_PTR)focus_stub3);
    ok = ok && patch_jump(0x462410, restore_surface, 6, (void *)(ULONG_PTR)focus_RestoreSurface);
    return ok;
}

/* ------------------------------------------------------------------ registry_bounds (B41) */

/* LSYS_RegGetValue (0x4570E0, __fastcall: value name in ecx, buffer in edx, size pointer on the
   stack) reads a value in two calls of RegQueryValueExA that share the caller's size variable:
   the first, with no buffer, puts the STORED value's size there; the second reads with that
   size into the caller's buffer. No caller sets the size before (the first call is how they
   learn it), so a stored value longer than the buffer is written past it. In LoadDirect3DSetup
   the buffer is 32 bytes and the function's return address lies right after it.

   The copy below does the same two calls, through the game's own import slot (so registry_log
   and settings_per_user still see them), but knows each caller's real buffer (from the stack
   frames, CONFIRMED in code) and refuses a value that does not fit: the read fails, as for a
   missing value, and the game keeps its default. A caller not in the table gets the original
   behaviour. */
#define REG_OPENED  0x5B2AD0                /* the game's "registry is open" flag */
#define REG_HKEY    0x5B2AC8                /* its open key */
#define REG_QUERY   0x94A388                /* its import slot for RegQueryValueExA */
typedef LONG (WINAPI *REGQUERY)(HKEY, LPCSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD);

static const struct { DWORD ret, room; } reg_rooms[] = {
    {0x44939A, 0x20}, {0x4493CB, 0x20}, {0x4493FB, 0x20},     /* LoadDirect3DSetup: HAL values */
    {0x44947D, 0x80}, {0x44960A, 0x80},                        /* LoadConfiguration: Mode, ... */
    {0x4495DC, 0x400}, {0x4496A6, 0x400}, {0x4496D4, 0x400},   /* ... Gamma, CD, Effect, */
    {0x449711, 0x400}, {0x449747, 0x400}, {0x449781, 0x400},   /* Selection, Joystick, Keyboard */
};
static volatile LONG g_reg_refused;

static BOOL __fastcall bounded_RegGetValue(LPCSTR name, LPBYTE buf, LPDWORD size)
{
    DWORD ret = (DWORD)(ULONG_PTR)_ReturnAddress(), room = 0, stored = 0, type;
    REGQUERY query = *(REGQUERY *)(ULONG_PTR)REG_QUERY;
    HKEY key = *(HKEY *)(ULONG_PTR)REG_HKEY;
    int i;

    if (!*(int *)(ULONG_PTR)REG_OPENED) {
        ((int(__cdecl *)(int, const char *))(ULONG_PTR)0x44A6E0)(0, (const char *)0x4C15D8);
        return FALSE;
    }
    for (i = 0; i < (int)(sizeof reg_rooms / sizeof reg_rooms[0]); i++)
        if (reg_rooms[i].ret == ret)
            room = reg_rooms[i].room;
    query(key, name, NULL, &type, NULL, &stored);
    *size = stored;
    if (room && stored > room) {
        if (InterlockedIncrement(&g_reg_refused) <= 8)
            ncp_log("registry_bounds: the stored value \"%s\" is %lu bytes, the game's buffer %lu: "
                    "not read (the game keeps its default)", name ? name : "", stored, room);
        *size = 0;
        return FALSE;
    }
    return query(key, name, NULL, &type, buf, size) == ERROR_SUCCESS;
}

static int apply_registry_bounds(HMODULE exe)
{
    static const BYTE start[5] = {0xA1, 0xD0, 0x2A, 0x5B, 0x00};
    (void)exe;
    return patch_jump(0x4570E0, start, 5, (void *)(ULONG_PTR)bounded_RegGetValue);
}

/* ------------------------------------------------------------------ music_resume (B43, B44) */

/* LS_ResumeCD (0x45AA40) plays the kept track again from its beginning (B43), and passes the
   kept "count - 1" where LSYS_PlayCD wants a count, so a track that plays once (count 1, kept
   as 0) comes back with count 0, "for ever" (B44). The game pauses and resumes its music with
   the pause menu and whenever its window loses and gets back the focus.

   The replacement asks the device where it paused ("status cdaudio position", standard MCI, so
   it works with the music files and with a real CD drive), plays from there to the track's end,
   and sets the game's loop timer (0xFADA0, routine 0x45A810) to the time left, only for a track
   that loops. A once-only track that had already ended stays silent. If the device cannot say
   where it is, the track starts again as before, with the right count. */
#define CD_ON        0x946F60    /* the CD music works (LSYS_InitCDSystem) */
#define CD_WINDOW    0x944E70    /* the game's window */
#define CD_LOOP      0x5B690C    /* plays left - 1; 0 = no more after this one, < 0 = for ever */
#define CD_TRACK     0x5B6910
#define CD_PAUSED    0x5B6914
#define CD_PLAYING   0x5B6918
#define CD_TIMER     0xFADA0
#define CD_TIMERPROC 0x45A810
#define CD_PLAY      0x45A840    /* LSYS_PlayCD, __fastcall (track, count) */

MCIERROR WINAPI wrap_mciSendStringA(LPCSTR command, LPSTR answer, UINT answer_size, HWND notify);

static int cd_number(const char *command, long *out)
{
    char answer[64] = "";
    if (wrap_mciSendStringA(command, answer, sizeof answer, *(HWND *)(ULONG_PTR)CD_WINDOW))
        return 0;
    *out = atol(answer);
    return 1;
}

static volatile LONG g_resume_notes;

static int __cdecl music_ResumeCD(void)
{
    long track = *(long *)(ULONG_PTR)CD_TRACK, loop = *(long *)(ULONG_PTR)CD_LOOP;
    long pos, start, length, end;
    char cmd[96];
    HWND window = *(HWND *)(ULONG_PTR)CD_WINDOW;

    if (!*(int *)(ULONG_PTR)CD_ON || !*(int *)(ULONG_PTR)CD_PAUSED)
        return 0;
    *(int *)(ULONG_PTR)CD_PAUSED = 0;
    sprintf(cmd, "status cdaudio length track %ld", track);
    if (cd_number("status cdaudio position", &pos) && cd_number(cmd, &length)) {
        sprintf(cmd, "status cdaudio position track %ld", track);
        if (cd_number(cmd, &start) && pos >= start && pos <= start + length) {
            end = start + length;
            if (end - pos < 50) {          /* it had played to its end */
                if (loop == 0) {
                    if (InterlockedIncrement(&g_resume_notes) <= 20)
                        ncp_log("music_resume: track %ld had played once to its end: it stays silent", track);
                    return 1;
                }
                pos = start;               /* a loop at its end: the timer was due */
            }
            sprintf(cmd, "play cdaudio from %ld to %ld", pos, end);
            if (wrap_mciSendStringA(cmd, NULL, 0, window) == 0) {
                if (loop != 0)
                    SetTimer(window, CD_TIMER, (UINT)(end - pos), (TIMERPROC)(ULONG_PTR)CD_TIMERPROC);
                *(int *)(ULONG_PTR)CD_PLAYING = 1;
                if (InterlockedIncrement(&g_resume_notes) <= 20)
                    ncp_log("music_resume: track %ld goes on %ld.%03ld s in, %ld.%03ld s left%s",
                            track, (pos - start) / 1000, (pos - start) % 1000, (end - pos) / 1000,
                            (end - pos) % 1000, loop ? ", then loops" : ", once");
                return 1;
            }
        }
    }
    if (InterlockedIncrement(&g_resume_notes) <= 20)
        ncp_log("music_resume: the device did not say where track %ld paused: it starts again", track);
    return ((int(__fastcall *)(long, long))(ULONG_PTR)CD_PLAY)(track, loop + 1);
}

static int apply_music_resume(HMODULE exe)
{
    static const BYTE start[5] = {0xA1, 0x60, 0x6F, 0x94, 0x00};
    (void)exe;
    return patch_jump(0x45AA40, start, 5, (void *)(ULONG_PTR)music_ResumeCD);
}

/* ------------------------------------------------------------------ music_fades (B42) */

/* The game computes a music volume, 0 to 0x80 (the menu's music volume times the fade of
   play_track_trap, and the screen fades: set_cd_volume, 0x425FF0), and hands it to SetCDDAVolume
   (0x411F40, __fastcall left, right). On the PC that ends in a stand-in for the PS1 sound library
   that stores it where nothing reads it, so the fades between tracks and with the screen are
   lost. The replacement sends it to the CD-audio device as "setaudio cdaudio volume to N"
   (0-1000; the port's music player scales its own volume by it), only when it changes.

   The game mutes the music when it loads a level (the title menu too) and starts the level's
   track; the screen fade-in after the load raises the volume. On the PS1 the drive cannot play
   music while it reads the level, so the song is heard from its start when the picture comes
   (PS1 Europe's capture: track 6 from 125.1 s, the menu fading in from 124.5 s). The music files
   play during the load, silently, and the song's first seconds were lost (4.4 s at the title in
   run "music resume 1"). So when the volume first rises from 0 and the track has played no
   longer than the volume was 0, it starts again from its beginning, through the game's own
   LSYS_PlayCD with its own count. */
static int g_cd_volume_sent = -1;
static DWORD g_cd_silent_since;
static volatile LONG g_fade_notes;

static void music_restart_if_unheard(void)
{
    long track = *(long *)(ULONG_PTR)CD_TRACK, pos, start;
    DWORD silent = GetTickCount() - g_cd_silent_since;
    char cmd[64];

    if (!*(int *)(ULONG_PTR)CD_PLAYING || *(int *)(ULONG_PTR)CD_PAUSED)
        return;
    sprintf(cmd, "status cdaudio position track %ld", track);
    if (!cd_number("status cdaudio position", &pos) || !cd_number(cmd, &start))
        return;
    if (pos < start || (DWORD)(pos - start) > silent + 100)
        return;
    if (InterlockedIncrement(&g_fade_notes) <= 40)
        ncp_log("music_fades: track %ld played %ld.%03ld s unheard (the load): it starts again now",
                track, (pos - start) / 1000, (pos - start) % 1000);
    ((int(__fastcall *)(long, long))(ULONG_PTR)CD_PLAY)(track, *(long *)(ULONG_PTR)CD_LOOP + 1);
}

static void __fastcall music_SetCDDAVolume(int left, int right)
{
    int v = left > right ? left : right, mci;
    char cmd[48];

    if (v < 0)
        v = 0;
    if (v > 0x80)
        v = 0x80;
    mci = v * 1000 / 0x80;
    if (mci == g_cd_volume_sent || !*(int *)(ULONG_PTR)CD_ON)
        return;
    if (mci == 0)
        g_cd_silent_since = GetTickCount();
    else if (g_cd_volume_sent == 0)
        music_restart_if_unheard();
    g_cd_volume_sent = mci;
    sprintf(cmd, "setaudio cdaudio volume to %d", mci);
    wrap_mciSendStringA(cmd, NULL, 0, NULL);
    if (InterlockedIncrement(&g_fade_notes) <= 40)
        ncp_log("music_fades: music volume %d of 128", v);
}

static int apply_music_fades(HMODULE exe)
{
    static const BYTE start[6] = {0x83, 0xEC, 0x28, 0xC1, 0xE1, 0x07};
    (void)exe;
    return patch_jump(0x411F40, start, 6, (void *)(ULONG_PTR)music_SetCDDAVolume);
}

/* ------------------------------------------------------------------ music_volume (B42) */

/* The PS1 and N64 menus have a Music Volume slider; the PC turned it into "Music : On / Off" and
   counts every volume below 0x20 as off (docs/engine/menus.md 6). The menu code still has its
   generic slider (a row with flag 0x20 after the row that names it; left / right move its value,
   0-0x80, in build_menu_action), but no music case. This patch:
   * menu data: the pause options (menu 3) become PS1 Europe's own layout, "Music Volume" and its
     slider in the PC's spare row 1; in Options (menu 25) the two Sound rows move up into the spare
     row 1 and rows 3-4 become "Music Volume" and its slider (Difficulty, row 5, is found by its
     place, so it stays). The "music" flag 0x40 is taken off: with it, the menu set-up writes the
     On / Off text into the row;
   * code: the end of the menu set-up (its call of init_menu_sel at 0x4344F1) loads both sliders
     from game_pref+8, and after each call of build_menu_action (0x434588, 0x43787F) a moved
     slider sets game_pref+8 and BN_SetCDVolume (which the settings save) and applies the volume
     (set_cd_volume);
   * thresholds: BN_SetCDVolume and CdPlay count only 0 as off (0x449E61, 0x449E75, 0x449E7A,
     0x452B06).
   The slider is heard only with music_fades (the PC drops the volume otherwise). */
#define MENU_ENTRY 0x1C
#define M3_E0  0x4BB818            /* menu 3 rows 0, 1 */
#define M25_E1 0x4BC8D4            /* menu 25 rows 1-4 */
#define GAME_PREF (*(BYTE **)(ULONG_PTR)0x4C00D0)
static char g_music_label[] = "Music Volume";
static SHORT g_slider_set = -1;    /* the value both sliders were last given */

static SHORT *slider_value(DWORD entry) { return (SHORT *)(ULONG_PTR)(entry + 0x10); }

static void music_sliders_load(void)
{
    SHORT v = *(SHORT *)(GAME_PREF + 8);
    *slider_value(M3_E0 + MENU_ENTRY) = v;
    *slider_value(M25_E1 + 3 * MENU_ENTRY) = v;
    g_slider_set = v;
}

static void __fastcall music_init_menu_sel(void *menu, int flags)
{
    music_sliders_load();
    ((void(__fastcall *)(void *, int))(ULONG_PTR)0x433EB0)(menu, flags);
}

static volatile LONG g_slider_notes;
static int g_music_menu_on;        /* music_volume is in place */
static int menu_hook_install(void);  /* the shared hook after build_menu_action (port_menu) */

/* Runs after each call of build_menu_action (menu_action_hook): a moved slider sets the volume. */
static void music_after_action(void)
{
    SHORT a, b, v;

    a = *slider_value(M3_E0 + MENU_ENTRY);
    b = *slider_value(M25_E1 + 3 * MENU_ENTRY);
    v = a != g_slider_set ? a : b != g_slider_set ? b : -1;
    if (v < 0)
        return;
    *(SHORT *)(GAME_PREF + 8) = v;
    ((void(__fastcall *)(int))(ULONG_PTR)0x449E30)(v);       /* BN_SetCDVolume */
    ((void(__cdecl *)(void))(ULONG_PTR)0x425FF0)();           /* set_cd_volume */
    music_sliders_load();
    if (InterlockedIncrement(&g_slider_notes) <= 20)
        ncp_log("music_volume: the menu's music volume is now %d of 128", v);
}

static int patch_raw(DWORD at, const BYTE *expect, const BYTE *repl, int len)
{
    BYTE *p = (BYTE *)(ULONG_PTR)at;
    DWORD protect;

    if (memcmp(p, expect, (size_t)len) != 0) {
        ncp_log("  %08lX: the code there is not what the patch expects: not changed", at);
        return 0;
    }
    if (!VirtualProtect(p, (SIZE_T)len, PAGE_EXECUTE_READWRITE, &protect))
        return 0;
    memcpy(p, repl, (size_t)len);
    VirtualProtect(p, (SIZE_T)len, protect, &protect);
    FlushInstructionCache(GetCurrentProcess(), p, (SIZE_T)len);
    return 1;
}

/* ------------------------------------------------------------------ reduce_slots (B49) */

/* The Reduce cheat (CHICO, game flag 0x20000) crashes the game when a level loads on Windows NT
   and later. load_ffcd_file's Reduce code looks up each character type in the 40-slot character
   table (0x8EA670) and reads the type byte [slot + 0x388] of every slot, empty ones (0) included:
   address 0x388. Windows 95/98 kept that low memory readable (the DOS area), so the loop read a
   meaningless byte and went on; NT-based Windows protect it, and the game stops there.
   The fix rewrites the loop's 14 bytes at 0x42059B so that an empty slot is skipped:
     original                             patched
     8B30          mov esi,[eax]          8B30          mov esi,[eax]
     33D2          xor edx,edx            85F6          test esi,esi
     8A9688030000  mov dl,[esi+0x388]     7408          je 0x4205A9 (next slot)
     3BD3          cmp edx,ebx            389E88030000  cmp [esi+0x388],bl
     740B          je 0x4205B4 (found)    740B          je 0x4205B4 (found)
   ebx is the type counter (0-37, so comparing its low byte is the same); edx is set again before
   any later use (0x4205CC, 0x4205F2/F8, 0x42062E). */
static int apply_reduce_slots(HMODULE exe)
{
    static const BYTE orig[14] = {0x8B, 0x30, 0x33, 0xD2, 0x8A, 0x96, 0x88, 0x03, 0x00, 0x00, 0x3B, 0xD3, 0x74, 0x0B};
    static const BYTE fix[14] = {0x8B, 0x30, 0x85, 0xF6, 0x74, 0x08, 0x38, 0x9E, 0x88, 0x03, 0x00, 0x00, 0x74, 0x0B};
    (void)exe;
    if (!patch_raw(0x42059B, orig, fix, 14))
        return 0;
    ncp_log("  0042059B: the Reduce cheat's type look-up skips empty character slots (14 bytes)");
    return 1;
}

static int apply_music_volume(HMODULE exe)
{
    static const BYTE c1[5] = {0xE8, 0xBA, 0xF9, 0xFF, 0xFF};      /* 0x4344F1 call init_menu_sel */
    static const BYTE ge20[3] = {0x83, 0xF8, 0x20}, ge01[3] = {0x83, 0xF8, 0x01},
                      le00[3] = {0x83, 0xF8, 0x00}, esi20[3] = {0x83, 0xFE, 0x20},
                      esi01[3] = {0x83, 0xFE, 0x01};
    DWORD *e;
    BYTE row[MENU_ENTRY];
    int ok;
    (void)exe;

    /* the menu rows, checked before anything is changed */
    e = (DWORD *)(ULONG_PTR)M3_E0;
    if (e[1] != 0x52 || e[7 + 1] != 0 || ((DWORD *)(ULONG_PTR)M25_E1)[1] != 0 ||
        ((DWORD *)(ULONG_PTR)(M25_E1 + MENU_ENTRY))[1] != 0x12 ||
        ((DWORD *)(ULONG_PTR)(M25_E1 + 2 * MENU_ENTRY))[1] != 0x20020 ||
        ((DWORD *)(ULONG_PTR)(M25_E1 + 3 * MENU_ENTRY))[1] != 0x42) {
        ncp_log("  the menu rows are not what the patch expects: not changed");
        return 0;
    }
    ok = patch_code(0x4344F1, c1, 5, 0xE8, (void *)(ULONG_PTR)music_init_menu_sel)
      && menu_hook_install()
      && patch_raw(0x449E61, ge20, ge01, 3) && patch_raw(0x449E75, esi20, esi01, 3)
      && patch_raw(0x449E7A, ge20, le00, 3) && patch_raw(0x452B06, ge20, le00, 3);
    if (!ok)
        return 0;
    /* menu 3: row 0 names the slider, row 1 is the slider */
    e[0] = (DWORD)(ULONG_PTR)g_music_label;
    e[1] = 0x12;                                     /* selectable, start here */
    e[7 + 1] = 0x20;                                 /* slider */
    /* menu 25: Sound Volume and its slider up one row, then Music Volume and its slider */
    memcpy(row, (BYTE *)(ULONG_PTR)(M25_E1 + MENU_ENTRY), MENU_ENTRY);
    memcpy((BYTE *)(ULONG_PTR)M25_E1, row, MENU_ENTRY);
    memcpy(row, (BYTE *)(ULONG_PTR)(M25_E1 + 2 * MENU_ENTRY), MENU_ENTRY);
    memcpy((BYTE *)(ULONG_PTR)(M25_E1 + MENU_ENTRY), row, MENU_ENTRY);
    e = (DWORD *)(ULONG_PTR)(M25_E1 + 2 * MENU_ENTRY);
    memset(e, 0, MENU_ENTRY);
    e[0] = (DWORD)(ULONG_PTR)g_music_label;
    e[1] = 0x02;                                     /* selectable */
    e = (DWORD *)(ULONG_PTR)(M25_E1 + 3 * MENU_ENTRY);
    memset(e, 0, MENU_ENTRY);
    e[0] = 0x4D0A44;                                 /* the empty text the other sliders use */
    e[1] = 0x20;
    ncp_log("  menus 3 and 25: \"Music Volume\" and a slider in place of \"Music : On / Off\"");
    g_music_menu_on = 1;
    return 1;
}

/* ------------------------------------------------------------------ no_speed_key (B07) */

/* DrawSync asks the renderer's key test whether V is held (0x451449: mov ecx, 0x56; 0x45144E:
   call [Device+0x150]) and then hands out exactly one clock step per drawn frame instead of the
   real time's steps: a leftover debug key (docs/engine/timing.md). With the port's 30-frame cap
   the game ran at about two thirds of its speed while V was held (run "V key 1"). The call is
   replaced by "xor eax, eax" (V never counts as held). Alt+X, tested further down, quits the game
   on purpose and stays. */
static int apply_no_speed_key(HMODULE exe)
{
    static const BYTE call[6] = {0xFF, 0x92, 0x50, 0x01, 0x00, 0x00};
    static const BYTE none[6] = {0x31, 0xC0, 0x90, 0x90, 0x90, 0x90};
    static const BYTE key_v[5] = {0xB9, 0x56, 0x00, 0x00, 0x00};
    (void)exe;
    if (memcmp((void *)(ULONG_PTR)0x451449, key_v, 5) != 0) {
        ncp_log("  00451449: the code there is not what the patch expects: not changed");
        return 0;
    }
    if (!patch_raw(0x45144E, call, none, 6))
        return 0;
    ncp_log("  0045144E: the V key test is gone (6 bytes)");
    return 1;
}

/* ------------------------------------------------------------------ key_names (B30) */

/* The key menus accept only keys that have a name in tblKey (0x4C0F10-0x4C1150: 72 pairs of
   Windows key code and name; docs/engine/controls.md 4.4). Its "RIGHT ALT" row has 0xA3, Right
   Ctrl's code (Right Ctrl has its own row before it), and it has no row for the function keys,
   the numpad's dot or the punctuation keys, so those cannot be chosen (B30).

   The patch builds a longer copy here: the 72 rows, Right Alt set to 0xA5, and the keys below,
   named in capitals, digits and spaces (the menu font's characters), 9 characters at most (the
   menus leave 16). The six places that hold the table's start or end (the two look-ups,
   DA_SearchCodeName and DA_SearchNameCode) are pointed at the copy. */
#define KEY_ROWS_OLD 72
static const struct { DWORD code; const char *name; } key_extra[] = {
    {0x70, "F1"}, {0x71, "F2"}, {0x72, "F3"}, {0x73, "F4"}, {0x74, "F5"}, {0x75, "F6"},
    {0x76, "F7"}, {0x77, "F8"}, {0x78, "F9"}, {0x79, "F10"}, {0x7A, "F11"}, {0x7B, "F12"},
    {0x6E, "NUM DOT"}, {0xBA, "SEMICOLON"}, {0xBB, "EQUALS"}, {0xBC, "COMMA"}, {0xBD, "DASH"},
    {0xBE, "PERIOD"}, {0xBF, "SLASH"}, {0xC0, "BACKQUOTE"}, {0xDB, "LBRACKET"},
    {0xDC, "BACKSLASH"}, {0xDD, "RBRACKET"}, {0xDE, "QUOTE"},
};
#define KEY_ROWS (KEY_ROWS_OLD + sizeof key_extra / sizeof key_extra[0])
static DWORD g_keyname_rows[KEY_ROWS][2];

static int patch_imm32(DWORD at, const BYTE *expect, int len, int imm_at, DWORD value)
{
    BYTE repl[8];

    if (len > 8)
        return 0;
    memcpy(repl, expect, (size_t)len);
    *(DWORD *)(repl + imm_at) = value;
    return patch_raw(at, expect, repl, len);
}

static int apply_key_names(HMODULE exe)
{
    static const BYTE s1[5] = {0xB8, 0x10, 0x0F, 0x4C, 0x00};               /* mov eax, tblKey */
    static const BYTE s2[5] = {0x3D, 0x50, 0x11, 0x4C, 0x00};               /* cmp eax, end */
    static const BYTE s3[7] = {0x8B, 0x04, 0xD5, 0x14, 0x0F, 0x4C, 0x00};   /* names[edx*8] */
    static const BYTE s4[5] = {0xBD, 0x1C, 0x0F, 0x4C, 0x00};               /* mov ebp, row 1 name */
    static const BYTE s5[6] = {0x81, 0xFD, 0x54, 0x11, 0x4C, 0x00};         /* cmp ebp, end + 4 */
    static const BYTE s6[7] = {0x8B, 0x04, 0xCD, 0x10, 0x0F, 0x4C, 0x00};   /* codes[ecx*8] */
    const DWORD *old = (const DWORD *)(ULONG_PTR)0x4C0F10;
    DWORD base = (DWORD)(ULONG_PTR)g_keyname_rows, end = base + (DWORD)sizeof g_keyname_rows;
    size_t i;
    int ok;
    (void)exe;

    if (old[61 * 2] != 0xA3 || strcmp((const char *)(ULONG_PTR)old[61 * 2 + 1], "RIGHT ALT") != 0 ||
        old[71 * 2] != 0x60) {
        ncp_log("  the key-name table is not what the patch expects: not changed");
        return 0;
    }
    memcpy(g_keyname_rows, old, KEY_ROWS_OLD * 8);
    g_keyname_rows[61][0] = 0xA5;                                   /* Right Alt */
    for (i = 0; i < sizeof key_extra / sizeof key_extra[0]; i++) {
        g_keyname_rows[KEY_ROWS_OLD + i][0] = key_extra[i].code;
        g_keyname_rows[KEY_ROWS_OLD + i][1] = (DWORD)(ULONG_PTR)key_extra[i].name;
    }
    ok = patch_imm32(0x4542A2, s1, 5, 1, base) && patch_imm32(0x4542B3, s2, 5, 1, end)
      && patch_imm32(0x45435A, s3, 7, 3, base + 4) && patch_imm32(0x45437E, s4, 5, 1, base + 12)
      && patch_imm32(0x4543BD, s5, 6, 2, end + 4) && patch_imm32(0x4545B9, s6, 7, 3, base);
    if (ok)
        ncp_log("  %u named keys instead of 72 (Right Alt is 0xA5, F1-F12, punctuation, numpad dot)",
                (unsigned)KEY_ROWS);
    return ok;
}

/* ------------------------------------------------------------------ sound_names (B20) */

/* Three sounds are silent on the PC (docs/formats/sound-banks.md): the sound banks ask for
   "caisse" (crate, MAP8), "poulie" (pulley, MAP8) and "tono" (barrel, MAP3, MAP5, MAP13), but the
   PC ships those recordings as CAIS1_09.WAV, POUL1_09.WAV and TONO1_06.WAV, and a missing file
   loads nothing, without an error. LoadSoundFile (0x4524B0) builds each file's path with
   sprintf(buffer, "\WAV\%s", name) at 0x452580; that call is replaced by one that gives those
   three names the PC's file names, then formats as before. */
static const char *const sound_alias[][2] = {
    {"caisse", "CAIS1_09.WAV"}, {"poulie", "POUL1_09.WAV"}, {"tono", "TONO1_06.WAV"},
};
static volatile LONG g_sound_notes;

static int __cdecl sound_sprintf(char *out, const char *format, const char *name)
{
    size_t i, n;

    for (i = 0; name && i < sizeof sound_alias / sizeof sound_alias[0]; i++) {
        n = strlen(sound_alias[i][0]);
        if (_strnicmp(name, sound_alias[i][0], n) == 0 &&
            (name[n] == 0 || _stricmp(name + n, ".WAV") == 0)) {
            if (InterlockedIncrement(&g_sound_notes) <= 12)
                ncp_log("sound_names: the bank's \"%s\" is loaded from %s", name, sound_alias[i][1]);
            name = sound_alias[i][1];
            break;
        }
    }
    return sprintf(out, format, name);
}

static int apply_sound_names(HMODULE exe)
{
    static const BYTE call[5] = {0xE8, 0x7B, 0xEA, 0x04, 0x00};
    static const BYTE fmt[5] = {0x68, 0x74, 0x0E, 0x4C, 0x00};   /* push "\WAV\%s" */
    (void)exe;
    if (memcmp((void *)(ULONG_PTR)0x45257A, fmt, 5) != 0) {
        ncp_log("  0045257A: the code there is not what the patch expects: not changed");
        return 0;
    }
    return patch_code(0x452580, call, 5, 0xE8, (void *)(ULONG_PTR)sound_sprintf);
}

/* ------------------------------------------------------------------ sound_mixer (Phase 8 step 4) */

/* The PC's imitation of the PlayStation's sound chip plays through DirectSound in two routines:
   SpuSetVoiceAttr (0x452800, the voice settings) and CheckSound (0x452930, starts and stops the
   buffers once a frame). Both are taken over by mixer.c: a voice of its own for each sound,
   the chip's pitch honoured, the PC's volume and pan law kept, and the game's voice table moved
   to hold [sound] voices (64 by default; docs/engine/sound.md) */
static int apply_sound_mixer(HMODULE exe)
{
    (void)exe;
    /* everything is checked in ncp_mx_patch before anything is written */
    return ncp_mx_start() && ncp_mx_patch();
}

/* ------------------------------------------------------------------ dpad (B27) */

/* JOY_Refresh (0x458E90) runs every frame: for each of the 16 DirectInput pads (device pointers
   at 0x5B5708) it calls Poll and, if that succeeds, GetDeviceState into a 0x110-byte DIJOYSTATE2
   (states from 0x5B5748). The game then reads the stick's X and Y (+0, +4) but never the d-pad
   (+0x20), so the d-pad does nothing (B27; docs/engine/controls.md 4.5). This copy does the same
   calls and then writes a pressed d-pad into X and Y (pad.h). The patch gamepad (below) uses the
   same copy: after the DirectInput pads it writes an XInput pad into its slot. */
typedef HRESULT (__stdcall *joy_poll_fn)(void *self);
typedef HRESULT (__stdcall *joy_state_fn)(void *self, DWORD size, void *state);

#define NC10_JoyDevices   ((void **)(ULONG_PTR)0x5B5708)
#define NC10_JoyStates    ((BYTE *)(ULONG_PTR)0x5B5748)    /* 16 DIJOYSTATE2 of 0x110 bytes */
#define NC10_NbJoysticks  (*(volatile LONG *)(ULONG_PTR)0x5B6848)
#define NC10_JoyZMax      ((LONG *)(ULONG_PTR)0x5B6898)

static int g_dpad_on, g_joy_refresh_in;
static int on_level_start(void (*step)(void));
static void pad_after_refresh(void);
static void vib_frame(void);
static void pad_skip_slot_init(void);
static int pad_is_own_slot(int i);

static void __cdecl dpad_JOY_Refresh(void)
{
    void **devices = NC10_JoyDevices;
    BYTE *states = NC10_JoyStates;
    int i;

    for (i = 0; i < 16; i++, states += 0x110) {
        void *dev = devices[i];
        void **vtbl;
        if (!dev || pad_is_own_slot(i))
            continue;
        vtbl = *(void ***)dev;
        if (((joy_poll_fn)vtbl[0x64 / 4])(dev) != 0)
            continue;
        vtbl = *(void ***)devices[i];
        if (((joy_state_fn)vtbl[0x24 / 4])(devices[i], 0x110, states) == 0 && g_dpad_on)
            ncp_dpad_fold(*(DWORD *)(states + 0x20), (long *)states, (long *)(states + 4));
    }
    pad_after_refresh();
}

static int joy_refresh_install(void)
{
    static const BYTE expect[8] = {0x56, 0x57, 0xBE, 0x08, 0x57, 0x5B, 0x00, 0xBF};
    if (g_joy_refresh_in)
        return 1;
    g_joy_refresh_in = patch_jump(0x458E90, expect, 8, (void *)(ULONG_PTR)dpad_JOY_Refresh);
    return g_joy_refresh_in;
}

static int apply_dpad(HMODULE exe)
{
    (void)exe;
    g_dpad_on = 1;
    return joy_refresh_install();
}

/* ------------------------------------------------------------------ gamepad (Phase 6 task 2) */

/* Modern game pads through XInput (docs/engine/controls.md section 10). Without an XInput pad
   nothing changes. Once one is seen:
   * Its state is written every frame into a DirectInput slot of the game, as a pad of 12
     buttons (pad.h: 1 A ... 10 right stick click, 11 left trigger, 12 right trigger), its stick
     and d-pad as X and Y. The slot is the pad's own DirectInput slot when DirectInput lists it
     (the device path has "IG_", as XInput devices do), otherwise a free slot with a stand-in
     device of ours. The game's own SetUp Controls then rebinds it like any joypad, and the two
     triggers are two inputs (report R06).
   * In menus B and Y "hold Escape" in the keyboard state the game reads (GetKeyboardState):
     they go back, as Escape does. [input] start_pauses=1 makes Start do the same, so it pauses
     in play (B29); off by default: the user decided on 2026-12-12 that Escape stays the only
     way to the pause menu.
   * [input] analog=1: the PS1 analog pad. Controller 1 is reported as pad type 7 with the
     sticks' bytes, so GetControllers' own analog code runs: a half push walks, a full push runs
     (the limits in game_pref 0x1A..0x21, as on the PS1), the right stick chooses the item. The
     left stick then no longer drives X and Y (only the d-pad does).
   * [input] both_sets=1: the keyboard's and the joypad's bindings work at the same time; the
     1997 game uses one set, chosen by Control Type.
   * [input] modern_layout=1: joypad bindings still at the 1997 defaults become the PS1 layout
     (pad.h); saved by the game at a normal quit like any change.
   * [input] vibration: see the rumble part below. */
#define NC10_pad1_buffer  (*(BYTE *volatile *)(ULONG_PTR)0x58E15C)  /* PS1 port 1 buffer */
#define NC10_control      (*(volatile LONG *)(ULONG_PTR)0x4D0A40)   /* 0 KeyBoard, 1 JoyPad */
#define NC10_joy_tab      ((DWORD *)(ULONG_PTR)0x933720)
#define NC10_key_tab      ((DWORD *)(ULONG_PTR)0x933980)
#define NC10_menu_current (*(volatile LONG *)(ULONG_PTR)0x4D0BE8)
typedef int (__cdecl *BN_SETKEY)(int lo, int hi, int count, ...);
#define NC10_BN_setkey    ((BN_SETKEY)0x448EE0)
#define NC10_BN_ResetKey  ((void (*)(void))(ULONG_PTR)0x448ED0)
#define NC10_EMUL_SetPAD  ((void (__fastcall *)(unsigned short))(ULONG_PTR)0x4522F0)
#define PAD_SETPAD_CALL   0x46B970ul   /* UpdateCriticalEvent: call EMUL_SetPAD */
#define PAD_INITKEYBOARD  0x401080ul

typedef DWORD (WINAPI *XGETSTATE)(DWORD user, NCP_XSTATE *state);
typedef DWORD (WINAPI *XSETSTATE)(DWORD user, WORD *motors);   /* {left (low), right (high)} */

static XGETSTATE g_xget;
static XSETSTATE g_xset;
static int g_pad_on, g_pad_analog, g_pad_both, g_pad_modern, g_pad_dead = 7849;
static int g_pad_start_pause;         /* [input] start_pauses (B29: off, the user's decision) */
static int g_xuser = -1;             /* the XInput user of the pad in use, -1 none */
static int g_xseen;                  /* a pad has been seen this run */
static int g_xscan;                  /* frames to the next look for a pad */
static NCP_XSTATE g_xs;              /* its state this frame (all zero when none) */
static int g_pad_slot = -1, g_pad_slot_fake;
static int g_pad_trace;              /* [input] trace=1: log the pretend pad when it changes */
static volatile LONG g_pad_escape;   /* Start (or B / Y in a menu) held: Escape for the game */
static BOOL (WINAPI *real_GetKeyboardState)(PBYTE keys);

/* A stand-in DirectInput device for a slot that has no real one: every method answers S_OK
   (the game calls Acquire, Unacquire, Release; JOY_Refresh is ours and skips the slot). The
   methods are __stdcall, so each must remove its own arguments: one stub per argument count. */
static HRESULT __stdcall fake1(void *a) { (void)a; return 0; }
static HRESULT __stdcall fake2(void *a, void *b) { (void)a; (void)b; return 0; }
static HRESULT __stdcall fake3(void *a, void *b, void *c) { (void)a; (void)b; (void)c; return 0; }
static HRESULT __stdcall fake4(void *a, void *b, void *c, void *d)
{ (void)a; (void)b; (void)c; (void)d; return 0; }
static HRESULT __stdcall fake5(void *a, void *b, void *c, void *d, void *e)
{ (void)a; (void)b; (void)c; (void)d; (void)e; return 0; }
static ULONG __stdcall fake_ref(void *a) { (void)a; return 1; }
/* IDirectInputDevice2A, in order: QueryInterface 3, AddRef 1, Release 1, GetCapabilities 2,
   EnumObjects 4, GetProperty 3, SetProperty 3, Acquire 1, Unacquire 1, GetDeviceState 3,
   GetDeviceData 5, SetDataFormat 2, SetEventNotification 2, SetCooperativeLevel 3,
   GetObjectInfo 4, GetDeviceInfo 2, RunControlPanel 3, Initialize 4, CreateEffect 5,
   EnumEffects 4, GetEffectInfo 3, GetForceFeedbackState 2, SendForceFeedbackCommand 2,
   EnumCreatedEffectObjects 4, Escape 2, Poll 1, SendDeviceData 5 */
static void *const g_fake_vtbl[27] = {
    (void *)fake3, (void *)fake_ref, (void *)fake_ref, (void *)fake2, (void *)fake4,
    (void *)fake3, (void *)fake3, (void *)fake1, (void *)fake1, (void *)fake3, (void *)fake5,
    (void *)fake2, (void *)fake2, (void *)fake3, (void *)fake4, (void *)fake2, (void *)fake3,
    (void *)fake4, (void *)fake5, (void *)fake4, (void *)fake3, (void *)fake2, (void *)fake2,
    (void *)fake4, (void *)fake2, (void *)fake1, (void *)fake5};
static const void *const g_fake_object[1] = {g_fake_vtbl};   /* a COM object: its first word
                                                               points to its method table */
#define g_fake_dev ((void *)g_fake_object)

static int pad_is_own_slot(int i)
{
    return g_pad_on && i == g_pad_slot;
}

static void pad_skip_slot_init(void)
{
    g_pad_slot = -1;
    g_pad_slot_fake = 0;
}

/* 1 if DirectInput device `dev` is an XInput pad: its device path holds "IG_" (how Windows
   marks the XInput interface of a pad), or failing that its name has "XBOX". HYPOTHESIS: not
   tried with a real pad here (none was plugged in). */
static int pad_dinput_is_xinput(void *dev)
{
    struct { DWORD size, header, obj, how; GUID cls; WCHAR path[MAX_PATH]; } gp;
    struct { DWORD size; GUID inst, prod; DWORD type; char inst_name[260], prod_name[260];
             GUID ff; WORD page, usage; } info;
    void **vtbl = *(void ***)dev;
    typedef HRESULT (__stdcall *getprop_fn)(void *, const GUID *, void *);
    typedef HRESULT (__stdcall *getinfo_fn)(void *, void *);
    int i;

    memset(&gp, 0, sizeof gp);
    gp.size = sizeof gp;
    gp.header = 16;
    if (((getprop_fn)vtbl[5])(dev, (const GUID *)(ULONG_PTR)12, &gp) == 0) {  /* GUIDANDPATH */
        for (i = 0; gp.path[i] && gp.path[i + 1] && gp.path[i + 2]; i++)
            if ((gp.path[i] == L'I' || gp.path[i] == L'i') &&
                (gp.path[i + 1] == L'G' || gp.path[i + 1] == L'g') && gp.path[i + 2] == L'_')
                return 1;
        return 0;
    }
    memset(&info, 0, sizeof info);
    info.size = sizeof info;
    if (((getinfo_fn)vtbl[15])(dev, &info) == 0) {
        char up[260];
        for (i = 0; i < 259 && info.prod_name[i]; i++)
            up[i] = info.prod_name[i];
        up[i] = 0;
        CharUpperA(up);
        return strstr(up, "XBOX") != NULL || strstr(up, "XINPUT") != NULL;
    }
    return 0;
}

static int init_keyboard(void);

/* Find (or make) the game's slot for the XInput pad. */
static void pad_choose_slot(void)
{
    LONG n = NC10_NbJoysticks;
    int i;

    if (g_pad_slot >= 0) {
        if (!g_pad_slot_fake || (n > g_pad_slot && NC10_JoyDevices[g_pad_slot] == g_fake_dev))
            return;
        ncp_log("gamepad: the game listed its joypads again: the stand-in slot is set up anew");
        pad_skip_slot_init();
    }
    for (i = 0; i < n && i < 16; i++)
        if (NC10_JoyDevices[i] && pad_dinput_is_xinput(NC10_JoyDevices[i])) {
            g_pad_slot = i;
            ncp_log("gamepad: the XInput pad is DirectInput joypad %d (%ld listed): its state "
                    "comes from XInput", i + 1, n);
            break;
        }
    if (g_pad_slot < 0) {
        if (n < 0) n = 0;
        if (n >= 16) {
            ncp_log("gamepad: all 16 joypad slots are taken: the XInput pad is not used");
            return;
        }
        NC10_JoyDevices[n] = g_fake_dev;
        NC10_JoyZMax[n] = 0;                         /* "Axe3" never held */
        memset(NC10_JoyStates + n * 0x110, 0, 0x110);
        NC10_NbJoysticks = n + 1;
        g_pad_slot = n;
        g_pad_slot_fake = 1;
        ncp_log("gamepad: DirectInput does not list the XInput pad: it is joypad %d, a stand-in "
                "slot", n + 1);
    }
    if (g_pad_modern) {
        if (ncp_joy_is_old_default((unsigned long *)NC10_joy_tab)) {
            ncp_joy_set_modern((unsigned long *)NC10_joy_tab, g_pad_slot);
            init_keyboard();
            ncp_log("gamepad: the joypad bindings were the 1997 defaults: now the PS1 layout "
                    "(Strike X, Kick A, Block B, Jump Y, side jumps LB / RB, Use Item RT, "
                    "Browse Item LT, Map Back; saved at a normal quit)");
        } else {
            ncp_log("gamepad: the joypad bindings are the player's own: kept");
        }
    }
}

static void pad_poll(void)
{
    DWORD r;
    int u;

    if (!g_xget)
        return;
    if (g_xuser >= 0) {
        r = g_xget((DWORD)g_xuser, &g_xs);
        if (r == 0)
            return;
        ncp_log("gamepad: XInput pad %d is gone (error %lu)", g_xuser + 1, r);
        g_xuser = -1;
        g_xscan = 0;
    }
    memset(&g_xs, 0, sizeof g_xs);
    if (--g_xscan > 0)
        return;
    g_xscan = 60;                         /* looking costs time: about once a second */
    for (u = 0; u < 4; u++)
        if (g_xget((DWORD)u, &g_xs) == 0) {
            g_xuser = u;
            g_xseen = 1;
            ncp_log("gamepad: XInput pad %d found", u + 1);
            return;
        }
    memset(&g_xs, 0, sizeof g_xs);
}

/* 1 while the game is in play (not a menu): build_menu_keyboard's own test for Escape = Start */
static int pad_in_play(void)
{
    DWORD *pref = NC10_game_pref;
    if (!pref)
        return 0;
    return !(pref[0] & 0x40000000) &&
           ((!(pref[0] & 0x80009800) && !(pref[0] & 0x40) && !(((BYTE *)pref)[4] & 0x40)) ||
            NC10_menu_current == 1);
}

static void pad_after_refresh(void)
{
    BYTE *st;
    long x, y;

    if (!g_pad_on)
        return;
    pad_poll();
    g_pad_escape = 0;
    if (!g_xseen)
        return;                            /* no XInput pad yet: the game as it was */
    pad_choose_slot();
    if (g_pad_slot < 0)
        return;
    st = NC10_JoyStates + g_pad_slot * 0x110;
    memset(st, 0, 0x110);
    if (!g_pad_analog) {
        ncp_x_stick(g_xs.lx, g_xs.ly, g_pad_dead, 1000, &x, &y);
        ((LONG *)st)[0] = x;
        ((LONG *)st)[1] = -y;                          /* DirectInput: down positive */
    }
    ((LONG *)st)[2] = NC10_JoyZMax[g_pad_slot] / 2;   /* Z at rest: "Axe3" not held */
    ((DWORD *)(st + 0x20))[0] = ncp_x_pov(g_xs.buttons);
    ((DWORD *)(st + 0x20))[1] = ((DWORD *)(st + 0x20))[2] = ((DWORD *)(st + 0x20))[3] = 0xFFFF;
    ncp_dpad_fold(((DWORD *)(st + 0x20))[0], (long *)st, (long *)(st + 4));
    ncp_x_buttons(&g_xs, st + 0x30);
    if (!pad_in_play()) {
        if (g_xs.buttons & (NCP_X_B | NCP_X_Y | (g_pad_start_pause ? NCP_X_START : 0)))
            g_pad_escape = 1;                     /* back, in a menu */
    } else if (g_pad_start_pause && (g_xs.buttons & NCP_X_START)) {
        g_pad_escape = 1;                         /* pause (B29, only when switched on) */
    }
    vib_frame();
}

/* Vibration (pad.h, after PS1 Japan). Japan starts and stops its effects inside a dozen game
   routines; the port watches the same events once a frame where the game's state shows them, and
   hooks the two explosion routines:
   * a hit on the hero: the health (+0x35A of the hero's record) drops by 32 or more (the
     adrenaline drain takes 4 a frame): effect 10, stronger for a bigger hit (Japan uses it only
     for hits of kind 0x29; the port for every hit);
   * the hero killed: the health reaches 0: effect 7 for 3 s or until the health is back (Japan:
     until the rebirth);
   * a shot: the pistol's or the GAT gun's count (items 13, 8) drops: effect 11 for 8 frames;
     another item used: its count drops: effect 6 for 10 frames (small motor);
   * the earthquake: GT_SetCameraQuake's flag (0x92720C bit 0x20) is set: effect 0 while it is;
   * explosions: efx_add_explos (0x418B90) effect 8 for 15 frames, add_obj_expl (0x40DFA0)
     effect 9 for 20 frames.
   Not ported: Japan's bouncing and rolling objects (effects 1-4, 12, 13) and the vial burst.
   The motors stop while the game is paused or in a menu, in the demos, and while another
   window is in front. [input] vibration: strength in percent, 0 off. */
#define NC10_item_counts  ((volatile SHORT *)(ULONG_PTR)0x933564)
#define NC10_quake_flags  (*(volatile BYTE *)(ULONG_PTR)0x92720C)
static NCP_RUMBLE g_rumble;
static int g_vib_percent = 100, g_vib_base;      /* g_vib_base: the baselines below are valid */
static SHORT g_vib_health, g_vib_counts[16];
static WORD g_vib_sent[2] = {1, 1};
static volatile LONG g_vib_explos[2];            /* explosions seen by the hooks, not yet used */

static void vib_level_start(void)
{
    g_vib_base = 0;                              /* new counts and health: take them as they are */
}

static void vib_send(WORD left, WORD right)
{
    WORD m[2];
    if (!g_xset || g_xuser < 0 || (left == g_vib_sent[0] && right == g_vib_sent[1]))
        return;
    m[0] = left;
    m[1] = right;
    if (g_xset((DWORD)g_xuser, m) == 0) {
        g_vib_sent[0] = left;
        g_vib_sent[1] = right;
    }
}

static void vib_frame(void)
{
    DWORD *pref = NC10_game_pref;
    BYTE *hero = NC10_hero;
    WORD left, right;
    DWORD pid = 0;
    int i;

    if (g_vib_percent <= 0 || !g_xset || g_xuser < 0)
        return;
    GetWindowThreadProcessId(GetForegroundWindow(), &pid);
    if (!pref || (pref[0] & 0x30) || pid != GetCurrentProcessId() || !pad_in_play()) {
        memset(&g_rumble, 0, sizeof g_rumble);   /* paused, a menu, a demo, not in front */
        g_vib_explos[0] = g_vib_explos[1] = 0;
        vib_send(0, 0);
        return;
    }
    if (hero) {
        SHORT health = *(volatile SHORT *)(hero + 0x35A);
        if (g_vib_base) {
            int d = g_vib_health - health;
            if (d >= 32)
                ncp_rumble_start(&g_rumble, 10, 100 + d / 8, 0);
            if (health <= 0 && g_vib_health > 0)
                ncp_rumble_start(&g_rumble, 7, 0, 90);
        }
        if (health > 0)
            ncp_rumble_stop(&g_rumble, 7);
        g_vib_health = health;
    }
    for (i = 1; i < 16; i++) {                   /* slot 0 is no item (it follows a shot) */
        SHORT c = NC10_item_counts[i];
        if (g_vib_base && c < g_vib_counts[i]) {
            if (g_pad_trace)
                ncp_log("gamepad trace: item %d count %d -> %d", i, g_vib_counts[i], c);
            if (i == 13 || i == 8)
                ncp_rumble_start(&g_rumble, 11, 0, 8);
            else
                ncp_rumble_start(&g_rumble, 6, 0, 10);
        }
        g_vib_counts[i] = c;
    }
    g_vib_base = 1;
    if (NC10_quake_flags & 0x20)
        ncp_rumble_start(&g_rumble, 0, 0, 0);
    else
        ncp_rumble_stop(&g_rumble, 0);
    if (InterlockedExchange(&g_vib_explos[0], 0))
        ncp_rumble_start(&g_rumble, 8, 0, 15);
    if (InterlockedExchange(&g_vib_explos[1], 0))
        ncp_rumble_start(&g_rumble, 9, 0, 20);
    ncp_rumble_frame(&g_rumble, g_vib_percent, &left, &right);
    vib_send(left, right);
}

/* efx_add_explos (0x418B90) and add_obj_expl (0x40DFA0) begin here: note the explosion, then
   the instructions the jump replaced, then on in the routine. */
__declspec(naked) static void vib_efx_explos(void)
{
    __asm {
        lock inc dword ptr [g_vib_explos]
        mov eax, dword ptr ds:[0x8EB2A8]          /* the first instruction (5 bytes) */
        push 0x418B95
        ret
    }
}

__declspec(naked) static void vib_obj_expl(void)
{
    __asm {
        lock inc dword ptr [g_vib_explos + 4]
        sub esp, 0x9C                             /* the first instruction (6 bytes) */
        push 0x40DFA6
        ret
    }
}

static BOOL WINAPI pad_GetKeyboardState(PBYTE keys)
{
    BOOL ok = real_GetKeyboardState(keys);
    if (ok && keys && g_pad_escape)
        keys[VK_ESCAPE] |= 0x80;
    return ok;
}

/* After EMUL_SetPAD has written the pretend PS1 pad: with [input] analog, controller 1 becomes
   an analog pad (type 7, "0x73": 3 more halfwords) with the sticks' bytes: right X, right Y,
   left X, left Y at +4..+7, as the PS1's pad library delivers them. */

static void pad_trace(void)
{
    static BYTE last[8];
    static LONG last_menu = -1;
    static int any;
    BYTE *b = NC10_pad1_buffer;

    if (!b)
        return;
    if (any && !memcmp(last, b, 8) && last_menu == NC10_menu_current)
        return;
    any = 1;
    memcpy(last, b, 8);
    last_menu = NC10_menu_current;
    ncp_log("gamepad trace: type %02X buttons %04X%s sticks R %02X %02X L %02X %02X; menu %ld",
            b[1], (BYTE)~b[2] | (BYTE)~b[3] << 8, g_pad_escape ? " +Escape" : "",
            (b[1] & 0xF0) == 0x70 ? b[4] : 0x80, (b[1] & 0xF0) == 0x70 ? b[5] : 0x80,
            (b[1] & 0xF0) == 0x70 ? b[6] : 0x80, (b[1] & 0xF0) == 0x70 ? b[7] : 0x80,
            NC10_menu_current);
}

static void __fastcall pad_SetPAD(unsigned short p)
{
    static int told;
    BYTE *b;

    NC10_EMUL_SetPAD(p);
    if (g_pad_on && g_pad_trace && !(g_pad_analog && g_xuser >= 0))
        pad_trace();
    if (!g_pad_on || !g_pad_analog || g_xuser < 0)
        return;
    b = NC10_pad1_buffer;
    if (!b || b[0] != 0)
        return;
    b[1] = 0x73;
    ncp_x_stick_ps1(g_xs.rx, g_xs.ry, g_pad_dead, &b[4], &b[5]);
    ncp_x_stick_ps1(g_xs.lx, g_xs.ly, g_pad_dead, &b[6], &b[7]);
    if (g_pad_trace)
        pad_trace();
    if (!told) {
        BYTE *pref = (BYTE *)NC10_game_pref;
        told = 1;
        if (pref)
            ncp_log("gamepad: analog pad reported; the PS1 stick limits (game_pref 0x1A..0x21): "
                    "half X %u..%u / %u..%u, Y %u..%u / %u..%u", pref[0x1E], pref[0x1A],
                    pref[0x1C], pref[0x20], pref[0x1F], pref[0x1B], pref[0x1D], pref[0x21]);
    }
}

/* InitKeyboard (0x401080) builds the binding records from one table: key_tab with Control Type
   KeyBoard, joy_tab with JoyPad. This copy builds the same records in the same order (the
   addresses read in InitKeyboard's code), and with [input] both_sets the other set's nine
   action records after them (directions are in both tables). */
static int init_keyboard(void)
{
    const DWORD *k = NC10_key_tab, *j = NC10_joy_tab;
    static const BYTE joy_bits[9][2] = {{0, 0x80}, {0, 0x40}, {0, 0x20}, {0, 0x10}, {0, 4},
                                        {0, 8}, {0, 2}, {0, 1}, {1, 0}};
    int i, keyboard = NC10_control == 0;

    NC10_BN_ResetKey();
    if (keyboard || g_pad_both) {
        NC10_BN_setkey(0, 0xC, 2, k[7], k[11]);
        NC10_BN_setkey(0, 0xC, 2, k[7], k[15]);
        NC10_BN_setkey(0, 8, 2, k[7], k[13]);
        NC10_BN_setkey(0, 8, 2, k[7], k[17]);
        NC10_BN_setkey(0, 4, 2, k[7], k[12]);
        NC10_BN_setkey(0, 4, 2, k[7], k[16]);
        NC10_BN_setkey(0, 2, 1, k[6]);
        NC10_BN_setkey(0, 0x80, 1, k[0]);
        NC10_BN_setkey(0, 0x40, 1, k[1]);
        NC10_BN_setkey(0, 0x10, 1, k[3]);
        NC10_BN_setkey(0, 0x20, 1, k[2]);
        NC10_BN_setkey(0x20, 1, 1, k[5]);
        NC10_BN_setkey(0x80, 1, 1, k[4]);
        NC10_BN_setkey(1, 0, 1, k[8]);
    }
    if (!keyboard || g_pad_both)
        for (i = 0; i < 9; i++)
            NC10_BN_setkey(joy_bits[i][0], joy_bits[i][1], 1, j[i]);
    if (keyboard || g_pad_both) {
        NC10_BN_setkey(0x10, 0, 1, k[10]);
        NC10_BN_setkey(0x40, 0, 1, k[11]);
        NC10_BN_setkey(0x20, 0, 1, k[13]);
        NC10_BN_setkey(0x80, 0, 1, k[12]);
        NC10_BN_setkey(0x10, 0, 1, k[14]);
        NC10_BN_setkey(0x40, 0, 1, k[15]);
        NC10_BN_setkey(0x20, 0, 1, k[17]);
        NC10_BN_setkey(0x80, 0, 1, k[16]);
    } else {
        NC10_BN_setkey(0x10, 0, 1, j[10]);
        NC10_BN_setkey(0x40, 0, 1, j[11]);
        NC10_BN_setkey(0x20, 0, 1, j[13]);
        NC10_BN_setkey(0x80, 0, 1, j[12]);
        NC10_BN_setkey(0x10, 0, 1, j[14]);
        NC10_BN_setkey(0x40, 0, 1, j[15]);
        NC10_BN_setkey(0x20, 0, 1, j[17]);
        NC10_BN_setkey(0x80, 0, 1, j[16]);
    }
    return 1;
}

static int __cdecl pad_InitKeyboard(void)
{
    return init_keyboard();
}

static int apply_gamepad(HMODULE exe)
{
    static const BYTE initkb[10] = {0xE8, 0x4B, 0x7E, 0x04, 0x00, 0xA1, 0x40, 0x0A, 0x4D, 0x00};
    char dll[MAX_PATH];
    const char *tried;
    HMODULE x = NULL;
    int ok;

    if (!GetPrivateProfileIntA("input", "gamepad", 1, ncp_ini)) {
        ncp_log("gamepad: [input] gamepad=0: XInput pads not read");
        return 1;
    }
    g_pad_analog = GetPrivateProfileIntA("input", "analog", 1, ncp_ini) != 0;
    g_pad_both = GetPrivateProfileIntA("input", "both_sets", 1, ncp_ini) != 0;
    g_pad_modern = GetPrivateProfileIntA("input", "modern_layout", 1, ncp_ini) != 0;
    g_pad_dead = (int)GetPrivateProfileIntA("input", "dead_zone", 24, ncp_ini) * 32767 / 100;
    g_pad_trace = GetPrivateProfileIntA("input", "trace", 0, ncp_ini) != 0;   /* test aid */
    g_vib_percent = (int)GetPrivateProfileIntA("input", "vibration", 100, ncp_ini);
    g_pad_start_pause = GetPrivateProfileIntA("input", "start_pauses", 0, ncp_ini) != 0;
    /* test aid: [input] xinput_dll names another DLL with XInput's functions (the scripted
       stand-in pad port/build/fakepad.dll, docs/PROXY.md); empty: Windows' own */
    GetPrivateProfileStringA("input", "xinput_dll", "", dll, sizeof dll, ncp_ini);
    if (dll[0]) {
        tried = dll;
        x = LoadLibraryA(dll);
    } else {
        tried = "xinput1_4.dll";
        x = LoadLibraryA("xinput1_4.dll");
        if (!x) { tried = "xinput1_3.dll"; x = LoadLibraryA("xinput1_3.dll"); }
        if (!x) { tried = "xinput9_1_0.dll"; x = LoadLibraryA("xinput9_1_0.dll"); }
    }
    if (x) {
        g_xget = (XGETSTATE)(ULONG_PTR)GetProcAddress(x, "XInputGetState");
        g_xset = (XSETSTATE)(ULONG_PTR)GetProcAddress(x, "XInputSetState");
    }
    if (!g_xget) {
        ncp_log("gamepad: no XInput (%s: %s, error %lu): nothing changed", tried,
                x ? "loaded, but no XInputGetState" : "not loaded", GetLastError());
        return 1;
    }
    ncp_log("gamepad: XInput from %s; analog=%d both_sets=%d modern_layout=%d dead_zone=%d "
            "start_pauses=%d", tried, g_pad_analog, g_pad_both, g_pad_modern, g_pad_dead,
            g_pad_start_pause);
    ok = joy_refresh_install();
    ok = ok && call_to(PAD_SETPAD_CALL, 0x4522F0, (void *)(ULONG_PTR)pad_SetPAD);
    ok = ok && patch_jump(PAD_INITKEYBOARD, initkb, 10, (void *)(ULONG_PTR)pad_InitKeyboard);
    ok = ok && hook_import(exe, "USER32.dll", "GetKeyboardState",
                           (void *)(ULONG_PTR)pad_GetKeyboardState, (void **)&real_GetKeyboardState);
    if (ok && g_vib_percent > 0) {
        static const BYTE efx[5] = {0xA1, 0xA8, 0xB2, 0x8E, 0x00};
        static const BYTE obj[6] = {0x81, 0xEC, 0x9C, 0x00, 0x00, 0x00};
        if (!patch_jump(0x418B90, efx, 5, (void *)(ULONG_PTR)vib_efx_explos) ||
            !patch_jump(0x40DFA0, obj, 6, (void *)(ULONG_PTR)vib_obj_expl) ||
            !on_level_start(vib_level_start)) {
            ncp_log("gamepad: vibration's explosion hooks not in place: vibration off");
            g_vib_percent = 0;
        }
    }
    ncp_log("gamepad: vibration %d %%", g_vib_percent);
    g_pad_on = ok;
    g_xscan = 0;
    return ok;
}

/* ------------------------------------------------------------------ item_count (B04) */

/* GT_PersoAct (0x43FB60) takes one from the used item's count (16-bit counts at 0x933564, the
   item number at hero+0x3A1) at two places, 0x43FCA2 and 0x43FD41, even when the count is
   already 0, so it would become -1 (B04). PS1 Japan only takes one when the count is above 0
   (docs/engine/versions.md 3). Each place's 16 bytes (xor eax,eax / mov al,[esi+3A1h] /
   dec word [eax*2+933564h]) become a call to this helper, which does the same with Japan's
   test. Like the original it changes only EAX and the flags. */
__declspec(naked) static void item_count_take_one(void)
{
    __asm {
        movzx eax, byte ptr [esi + 0x3A1]
        cmp word ptr [eax * 2 + 0x933564], 0
        jle done
        dec word ptr [eax * 2 + 0x933564]
    done:
        ret
    }
}

static int apply_item_count(HMODULE exe)
{
    static const BYTE expect[16] = {0x33, 0xC0, 0x8A, 0x86, 0xA1, 0x03, 0x00, 0x00,
                                    0x66, 0xFF, 0x0C, 0x45, 0x64, 0x35, 0x93, 0x00};
    (void)exe;
    return patch_code(0x43FCA2, expect, 16, 0xE8, (void *)item_count_take_one)
        && patch_code(0x43FD41, expect, 16, 0xE8, (void *)item_count_take_one);
}

/* ------------------------------------------------------------------ map_lines (B05) */

/* The map screen builds its outline from line pieces of 16 bytes (MAPcurprimLINE, a pointer at
   0x8E8780 to 192 of them): word 0 a direction (two shorts), word 1 with a group number in its
   low byte, words 2 and 3 the two end points (two shorts each). opt_menu_view_map_line (0x431BE0)
   merges a new piece into one that shares an end point, either in the same direction or in the
   opposite one, and starts again from the merged piece; a piece that merges with none is added
   to the first free slot when `add` is set. The PC (like PS1 Europe and USA) merges pieces of
   different groups too; PS1 Japan also asks that the group bytes are the same (B05;
   docs/engine/versions.md 3). This is Japan's routine in C, called in place of the PC's. */
static void __fastcall map_line_join(int *line, short add)
{
    for (;;) {
        int *table = *(int **)(ULONG_PTR)0x8E8780;
        int a = (short)line[2] + ((short *)line)[5] * 0x10000;   /* the end points as the */
        int b = (short)line[3] + ((short *)line)[7] * 0x10000;   /* original computes them */
        int *other = NULL;
        int i;

        for (i = 0; i < 192 && !other; i++) {
            int *p = table + i * 4;
            int touch;
            if (p == line || p[0] == 0 || (char)p[1] != (char)line[1])
                continue;
            touch = p[2] == a || p[2] == b || p[3] == a || p[3] == b;
            if (!touch)
                continue;
            if (p[0] == line[0] ||
                ((short)line[0] == -(short)p[0] && ((short *)line)[1] == -(p[0] >> 16)))
                other = p;
        }
        if (other) {
            int e2 = other[2], e3 = other[3];
            if (e2 == a) other[2] = b;
            if (e2 == b) other[2] = a;
            if (e3 == a) other[3] = b;
            if (e3 == b) other[3] = a;
            line[0] = 0;
            line = other;
            add = 0;
            continue;
        }
        if (add) {
            for (i = 0; i < 192; i++) {
                int *p = table + i * 4;
                if (p[0] == 0) {
                    p[0] = line[0]; p[1] = line[1]; p[2] = line[2]; p[3] = line[3];
                    break;
                }
            }
        }
        return;
    }
}

static int apply_map_lines(HMODULE exe)
{
    static const BYTE expect[7] = {0x83, 0xEC, 0x14, 0x53, 0x55, 0x56, 0x57};
    (void)exe;
    return patch_jump(0x431BE0, expect, 7, (void *)map_line_join);
}

/* ------------------------------------------------------------------ boss_cut (B38) */

/* GT_HeroCutBody (0x424CC0) refuses to cut part 1 while the Cut Body cheat is on (game_pref
   word 0: bit 8 set, bits 0x30 clear). In MAP18 (word 0 bit 0x4000000) part 1 is the only part
   of the final Boss that can be cut at all, so with the cheat on the Boss cannot be cut (B38;
   docs/engine/combat.md 6). PS1 Japan tests (word 0 & 0x4000038) == 8, which leaves MAP18 out;
   the N64 also skips the rule there. The PC's 17 bytes at 0x424D5E (test al,8 / je / test
   al,30h / jne / cmp ebx,1 / je refuse) become a call to this helper and "jne refuse"
   (0x424F1A). The helper sets the zero flag clear when the cut must be refused (word 0 in EAX,
   the part in EBX) and keeps every register. */
__declspec(naked) static void boss_cut_test(void)
{
    __asm {
        push ecx
        mov ecx, eax
        and ecx, 0x4000038
        cmp ecx, 8
        jne allow
        cmp ebx, 1
        jne allow
        pop ecx
        test esp, esp           ; ZF clear: refuse
        ret
    allow:
        pop ecx
        cmp eax, eax            ; ZF set: go on
        ret
    }
}

static int apply_boss_cut(HMODULE exe)
{
    static const BYTE expect[17] = {0xA8, 0x08, 0x74, 0x0D, 0xA8, 0x30, 0x75, 0x09, 0x83,
                                    0xFB, 0x01, 0x0F, 0x84, 0xAB, 0x01, 0x00, 0x00};
    static const BYTE nops[6] = {0x90, 0x90, 0x90, 0x90, 0x90, 0x90};
    static const BYTE jne_refuse[6] = {0x0F, 0x85, 0xB1, 0x01, 0x00, 0x00};   /* to 0x424F1A */
    (void)exe;
    return patch_code(0x424D5E, expect, 17, 0xE8, (void *)boss_cut_test)
        && patch_raw(0x424D63, nops, jne_refuse, 6);
}

/* ------------------------------------------------------------------ hit_counter (B36), off */

/* GT_PersoTouchePersoPower counts hits whose attacker is not in a combo (count +0x38C, time of
   the last counted hit +0x320): the hero staggers on the 2nd, an enemy falls on the 5th. The
   count should start again after 1,500 time units (1.25 s) without a hit, but at 0x422B74 the
   code saves the time first and then compares the saved time with itself, so the test never
   passes and hits far apart keep adding up (B36, every version; docs/engine/combat.md 5). The
   44 bytes are rewritten in the order the code means: time since the last counted hit, save the
   new time, then count on or start again. Same registers, same exits. OFF by default: it changes
   fights compared with every original release. */
static const BYTE g_hit_old[44] = {
        0xA1, 0x68, 0x0C, 0x4D, 0x00, 0x89, 0x86, 0x20, 0x03, 0x00, 0x00, 0x8B, 0x0D, 0x68, 0x0C,
        0x4D, 0x00, 0x8B, 0xD0, 0x2B, 0xCA, 0x81, 0xF9, 0xDC, 0x05, 0x00, 0x00, 0x7D, 0x08, 0xFE,
        0x86, 0x8C, 0x03, 0x00, 0x00, 0xEB, 0x07, 0xC6, 0x86, 0x8C, 0x03, 0x00, 0x00, 0x00};
static const BYTE g_hit_new[44] = {
        0xA1, 0x68, 0x0C, 0x4D, 0x00,               /* mov eax, [now]               */
        0x8B, 0xC8,                                 /* mov ecx, eax                 */
        0x2B, 0x8E, 0x20, 0x03, 0x00, 0x00,         /* sub ecx, [esi+320h] (last)   */
        0x89, 0x86, 0x20, 0x03, 0x00, 0x00,         /* mov [esi+320h], eax          */
        0x81, 0xF9, 0xDC, 0x05, 0x00, 0x00,         /* cmp ecx, 1500                */
        0x7D, 0x08,                                 /* jge start_again              */
        0xFE, 0x86, 0x8C, 0x03, 0x00, 0x00,         /* inc byte [esi+38Ch]          */
        0xEB, 0x09,                                 /* jmp 0x422BA0                 */
        0xC6, 0x86, 0x8C, 0x03, 0x00, 0x00, 0x00,   /* start_again: mov [esi+38Ch],0 */
        0x90, 0x90};
static int g_hit_on;               /* the fix is in place now */

/* Puts the fix in (on) or the original bytes back (off); port_menu switches it while the game
   runs. Returns 1 if the bytes were as expected and are changed. */
static int hit_counter_set(int on)
{
    if (!(on ? patch_raw(0x422B74, g_hit_old, g_hit_new, 44)
             : patch_raw(0x422B74, g_hit_new, g_hit_old, 44)))
        return 0;
    g_hit_on = on;
    return 1;
}

static int apply_hit_counter(HMODULE exe)
{
    (void)exe;
    return hit_counter_set(1);
}

/* ------------------------------------------------------------------ combo_29 (B37), off */

/* GT_GetHeroCollideTouche (0x416120) builds a table of 24 (action, attack number) pairs on the
   stack. It lists action 28 twice (-> 19, -> 20) and 29 never, so the combo step that reaches
   action 29 (first or second blow, then Cross) deals no damage to characters, and attack 20 is
   never used though its damage bytes are set (B37, every version; docs/engine/combat.md 9). The
   second 28 is stored by "mov [esp+60h], si" (5 bytes, 0x416165); it becomes a call to this
   helper, which stores 29 there (the slot is 4 bytes further away inside the call). OFF by
   default: it changes fights compared with every original release. */
__declspec(naked) static void combo_29_store(void)
{
    __asm {
        mov word ptr [esp + 0x64], 29
        ret
    }
}

static int g_combo_on;             /* the fix is in place now */

/* Puts the call in (on) or the original store back (off); port_menu switches it while the game
   runs. Returns 1 if the bytes were as expected and are changed. */
static int combo_29_set(int on)
{
    static const BYTE old[5] = {0x66, 0x89, 0x74, 0x24, 0x60};    /* mov [esp+60h], si */
    BYTE call[5];

    call[0] = 0xE8;
    *(LONG *)(call + 1) = (LONG)((ULONG_PTR)combo_29_store - (0x416165 + 5));
    if (!(on ? patch_raw(0x416165, old, call, 5) : patch_raw(0x416165, call, old, 5)))
        return 0;
    g_combo_on = on;
    return 1;
}

static int apply_combo_29(HMODULE exe)
{
    (void)exe;
    return combo_29_set(1);
}

/* ------------------------------------------------------------------ adrenaline (N64) */

/* The N64's "Adrenaline : On / Off" option (docs/engine/menus.md 5, FEATURE_MATRIX.md 9). The
   HUD routine set_board_live_regl (0x40A7B0) ends with a block that draws the second bar
   (set_board_cont_bar) and runs the timed health drain; the N64 runs that block only while
   Adrenaline is On, so Off means no second bar and no drain. The block's last two tests,
   "test cl, 40h / jne skip / test dl, 40h / jne skip" (18 bytes at 0x40A968), become a call to
   adrenaline_test, which makes the same two tests and then the setting's, and one jne. The
   setting is [game] adrenaline (1 = On, the original game; 0 = Off); Port Options switches it.
   The patch itself is on by default: with the setting On it changes nothing. */
static volatile LONG g_adren_off;  /* 1: skip the bar and the drain */
static int g_adren_hooked;

__declspec(naked) static void adrenaline_test(void)
{
    __asm {
        test cl, 0x40
        jnz done
        test dl, 0x40
        jnz done
        cmp g_adren_off, 0          /* ZF = 1 (go on) only while Adrenaline is On */
    done:
        ret
    }
}

static int apply_adrenaline(HMODULE exe)
{
    static const BYTE old[18] = {0xF6, 0xC1, 0x40, 0x0F, 0x85, 0xDF, 0x00, 0x00, 0x00,
                                 0xF6, 0xC2, 0x40, 0x0F, 0x85, 0xD6, 0x00, 0x00, 0x00};
    BYTE repl[18];
    (void)exe;

    repl[0] = 0xE8;                                            /* call adrenaline_test */
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)adrenaline_test - (0x40A968 + 5));
    repl[5] = 0x0F;                                            /* jne 0x40AA50 */
    repl[6] = 0x85;
    *(LONG *)(repl + 7) = (LONG)(0x40AA50 - (0x40A96D + 6));
    memset(repl + 11, 0x90, 7);
    if (!patch_raw(0x40A968, old, repl, 18))
        return 0;
    g_adren_off = !GetPrivateProfileIntA("game", "adrenaline", 1, ncp_ini);
    g_adren_hooked = 1;
    ncp_log("  Adrenaline %s ([game] adrenaline)", g_adren_off ? "Off: no second bar, no health "
            "drain" : "On: as the original game");
    return 1;
}

/* ------------------------------------------------------------------ camera_speed */

/* The follow camera's speed limit (docs/engine/camera.md, "Timing"). On the PS1 the camera's
   sideways move is cut to 41 units per frame (30 frames a second: 1,230 units a second). The PC
   reads the milliseconds since the last frame and computes the limit as (ms * 1230 + 20500) /
   1000: the rounding term is multiplied by 41 as well, so the limit gains 20.5 units every frame,
   1,845 units a second at the port's 30 fps (1.5 times the PS1's). Seb_RunCam's
   "lea edx, [eax + eax + 5014h]" (0x445E17; eax = ms * 615) gets 1F4h (500): (ms * 1230 + 500) /
   1000, which is 41 per 1/30 s as on the PS1, at any frame rate. */
static int apply_camera_speed(HMODULE exe)
{
    static const BYTE old[4] = {0x14, 0x50, 0x00, 0x00};
    static const BYTE repl[4] = {0xF4, 0x01, 0x00, 0x00};
    (void)exe;

    if (*(const BYTE *)(ULONG_PTR)0x445E17 != 0x8D || *(const BYTE *)(ULONG_PTR)0x445E18 != 0x94 ||
        !patch_raw(0x445E1A, old, repl, 4))
        return 0;
    ncp_log("  the camera's speed limit: (ms * 1230 + 500) / 1000 (41 units per 1/30 s, as the PS1)");
    return 1;
}

/* ------------------------------------------------------------------ fight_view (N64) */

/* The draw distance while a fight is framed (docs/engine/camera.md, step 8). Seb_RunCam eases the
   draw distance toward 3,050, or toward 1,750 while the camera frames a fight (not on MAP18), so
   the fog to black closes in during fights on the PC and the PS1. The N64 keeps 3,050.
   [game] fight_view: 0 Short (the PC and PS1, default), 1 Full (the N64): the immediate of
   "mov ecx, 6D6h" (0x44596A) becomes 0BEAh. Port Options switches it at once. */
static int g_fight_full;
static int g_fight_hooked;

static int fight_view_set(int full)
{
    static const BYTE shortv[4] = {0xD6, 0x06, 0x00, 0x00}, fullv[4] = {0xEA, 0x0B, 0x00, 0x00};

    full = !!full;
    if (full == g_fight_full)
        return 1;
    if (!patch_raw(0x44596B, full ? shortv : fullv, full ? fullv : shortv, 4))
        return 0;
    g_fight_full = full;
    return 1;
}

static int apply_fight_view(HMODULE exe)
{
    static const BYTE old[5] = {0xB9, 0xD6, 0x06, 0x00, 0x00};
    (void)exe;

    if (memcmp((const void *)(ULONG_PTR)0x44596A, old, 5)) {
        ncp_log("  Seb_RunCam's fight draw distance is not what the patch expects: not changed");
        return 0;
    }
    g_fight_hooked = 1;
    if (!fight_view_set((int)GetPrivateProfileIntA("game", "fight_view", 0, ncp_ini)))
        return 0;
    ncp_log("  draw distance in fights: %s ([game] fight_view=%d)",
            g_fight_full ? "3,050, as the N64" : "1,750, as the PC and PS1", g_fight_full);
    return 1;
}

/* ------------------------------------------------------------------ japan_easy (PS1 Japan) */

/* PS1 Japan's additions to Easy (docs/engine/versions.md "New in Japan", combat.md 8; CONFIRMED in
   Japan's code, each compared with its PC twin). With [game] japan_easy=1, on Easy and outside the
   demo modes (game_pref word 0 & 0x30):
     1. the hero takes half damage: GT_GetSubLiveVal (0x422600), the hero's branch, halves the value
        (and the returned damage) as Japan does; its nine calls go through japan_sub_live;
     2. every creature blocks half as often: at level start the block chance (life record bytes
        6-7, 38 records of 8 bytes from 0x8F0650) is halved, after init_board_val, as Japan's
        game_main_loop_init does; counted from the next level start;
     3. thrown knives fly half as fast: efx_add_knife's vertical speed (+0x22) and
        play_efx_knife's two steps per frame (sar 0Eh becomes sar 0Fh, as Japan's);
     4. fireballs at 60 %: efx_add_boule's +0x20 and +0x24;
     5. the Snake (do_Puit, MAP15) and the MAP17 boss (do_Jose) call in no helpers (Japan runs that
        part on Hard only).
   Japan tests only Easy for 3-5; the port also leaves the demo modes out, because its demos are
   PS1 Europe's recordings. The same setting also brings Japan's one Hard rule, the item lock
   (0x80056130, below at jlock_item), with a mark on the item icon. */
static int g_jeasy_on;             /* the setting */
static int g_jeasy_hooked;
static SHORT g_jeasy_blocks[38];   /* the block chances as this patch left them */
static int g_jeasy_blocks_set;

static int __cdecl jeasy_now(void)
{
    DWORD *pref = NC10_game_pref;
    return g_jeasy_on && pref && !(pref[0] & 0x30) && !(pref[1] & 0x8000000);
}

/* [game] assist (patch assist, Phase 6): the hero takes half (1) or a quarter (2) of the damage,
   on either difficulty, not in the demo modes. It shares this
   hook with japan_easy; with both on, the stronger cut counts (Japan's half on Easy, assist's). */
static BYTE *g_comp;               /* the AI companion's record (companion section), or NULL */
static BYTE *g_comp_prev;          /* the companion before it, once it fell */
static unsigned comp_hit(int who, int by, unsigned r, unsigned *value);
static int g_assist;               /* 0 off, 1 half damage, 2 quarter damage */
static int g_sub_live_hooked;

static int assist_shift(void)
{
    DWORD *pref = NC10_game_pref;
    int shift = jeasy_now() ? 1 : 0;
    if (g_assist > 0 && pref && !(pref[0] & 0x30) && g_assist > shift)
        shift = g_assist;
    return shift;
}

static unsigned __fastcall japan_sub_live(int who, int by, int attack, unsigned *value)
{
    unsigned r = ((unsigned(__fastcall *)(int, int, int, unsigned *))(ULONG_PTR)0x422600)(
        who, by, attack, value);
    int shift;

    if (g_comp)
        r = comp_hit(who, by, r, value);

    if ((*(DWORD *)(ULONG_PTR)(who + 0x2C8) & 1) && (shift = assist_shift()) > 0) {
        static int logged;
        unsigned v = (unsigned)((int)*value >> shift), was = r;
        *value = v;
        r = (v << 12) / 0xFF;
        if (logged < 8 && was) {
            logged++;
            ncp_log("%s: the hero is hit (attack %d): %u points instead of %u",
                    g_assist >= shift && g_assist ? "assist" : "japan_easy", attack, r, was);
        }
    }
    return r;
}

/* The nine calls of GT_GetSubLiveVal (0x422600) go through japan_sub_live; japan_easy and assist
   both ask for it, it is put in once (progression's sub_live_install, at the routine's entry, is
   another hook and works beside it). */
static int hero_hit_install(void)
{
    static const DWORD sub_live_calls[9] = {0x4220F8, 0x422391, 0x422581, 0x4228BD, 0x427CB7,
                                            0x427CDC, 0x427D07, 0x427D71, 0x427EAC};
    int i;

    if (g_sub_live_hooked)
        return 1;
    for (i = 0; i < 9; i++) {
        const BYTE *c = (const BYTE *)(ULONG_PTR)sub_live_calls[i];
        if (c[0] != 0xE8 || *(const LONG *)(c + 1) != (LONG)(0x422600 - (sub_live_calls[i] + 5))) {
            ncp_log("  the call at 0x%06lX is not a call of GT_GetSubLiveVal: not changed",
                    sub_live_calls[i]);
            return 0;
        }
    }
    for (i = 0; i < 9; i++)
        if (!call_to(sub_live_calls[i], 0x422600, (void *)(ULONG_PTR)japan_sub_live))
            return 0;
    g_sub_live_hooked = 1;
    return 1;
}

static int apply_assist(HMODULE exe)
{
    (void)exe;
    if (!hero_hit_install())
        return 0;
    g_assist = (int)GetPrivateProfileIntA("game", "assist", 0, ncp_ini);
    if (g_assist < 0 || g_assist > 2)
        g_assist = 0;
    ncp_log("  assist mode: %s ([game] assist=%d)", g_assist == 2 ? "a quarter of the damage" :
            g_assist ? "half the damage" : "off", g_assist);
    return 1;
}

static void jeasy_level_start(void)
{
    SHORT *block = (SHORT *)(ULONG_PTR)0x8F0656;
    int i, same = g_jeasy_blocks_set;

    if (!*(DWORD *)(ULONG_PTR)0x8EA540 || !jeasy_now())        /* no hero, or not Easy */
        return;
    for (i = 0; i < 38 && same; i++)
        same = block[4 * i] == g_jeasy_blocks[i];
    if (same)
        return;              /* the level was not loaded again: already halved */
    {
        char seen[160];
        int n = 0, used = 0;
        seen[0] = 0;
        for (i = 0; i < 38; i++) {
            if (block[4 * i] > 1 && n < 6 && used < (int)sizeof seen - 24) {
                used += snprintf(seen + used, sizeof seen - used, "%stype %d: %d -> %d",
                                 n ? ", " : "", i, block[4 * i], block[4 * i] >> 1);
                n++;
            }
            g_jeasy_blocks[i] = block[4 * i] = (SHORT)(block[4 * i] >> 1);
        }
        g_jeasy_blocks_set = 1;
        ncp_log("japan_easy: the 38 block chances halved at level start (%s)", n ? seen : "all 0 or 1");
    }
}

static int jeasy_effect_live(int slot)
{
    return *(int *)(ULONG_PTR)(*(int *)(ULONG_PTR)0x8F0900 + 0x4C + slot * 4) != 0;
}

static void __fastcall japan_add_knife(int a, SHORT *efx, int b, int slot)
{
    ((void(__fastcall *)(int, SHORT *, int, int))(ULONG_PTR)0x4196A0)(a, efx, b, slot);
    if (jeasy_effect_live(slot) && jeasy_now())
        efx[0x11] = (SHORT)(efx[0x11] >> 1);
}

static void __fastcall japan_add_boule(int a, SHORT *efx, int kind, int slot)
{
    ((void(__fastcall *)(int, SHORT *, int, int))(ULONG_PTR)0x419820)(a, efx, kind, slot);
    if (jeasy_effect_live(slot) && jeasy_now()) {
        efx[0x10] = (SHORT)(efx[0x10] * 60 / 100);
        efx[0x12] = (SHORT)(efx[0x12] * 60 / 100);
    }
}

/* play_efx_knife: "shl edi, 3 / sar edi, 0Eh" (0x41D0D9) and "shl eax, 3 / sar eax, 0Eh"
   (0x41D0F6), the knife's two steps per frame */
__declspec(naked) static void japan_knife_x(void)
{
    __asm {
        shl edi, 3
        sar edi, 0x0E
        push eax
        push ecx
        push edx
        call jeasy_now
        test eax, eax
        pop edx
        pop ecx
        pop eax
        jz done
        sar edi, 1
    done:
        ret
    }
}

__declspec(naked) static void japan_knife_z(void)
{
    __asm {
        shl eax, 3
        sar eax, 0x0E
        push ecx
        push edx
        push eax
        call jeasy_now
        test eax, eax
        pop eax
        pop edx
        pop ecx
        jz done
        sar eax, 1
    done:
        ret
    }
}

/* do_Puit 0x4174B3: "test edi, edi / jne 0x417536 / mov ax, [0x8F0898]" becomes a call here and
   "jne 0x417536": ZF = 0 (skip the helper) when a helper was found (edi) or Japan's Easy holds */
__declspec(naked) static void japan_puit_test(void)
{
    __asm {
        push ecx
        push edx
        call jeasy_now
        pop edx
        pop ecx
        or eax, edi
        mov ax, word ptr ds:[0x8F0898]
        ret
    }
}

/* do_Jose 0x417C3C: "test eax, eax / jne 0x417CCD" becomes a call here (and 3 nops): back to the
   jump target when eax is set or Japan's Easy holds, else on */
__declspec(naked) static void japan_jose_test(void)
{
    __asm {
        test eax, eax
        jnz skip
        push ecx
        push edx
        call jeasy_now
        pop edx
        pop ecx
        test eax, eax
        jnz skip
        ret
    skip:
        add esp, 4
        push 0x417CCD
        ret
    }
}

/* Japan's Hard item lock (0x80056130; versions.md "New in Japan"): on Hard, outside the demo
   modes and without the Unlimited cheat (game_pref word 1 0x10000000), below weapon level 2
   items 6, 7 and 8 (flash, napalm, GAT gun) cannot be used, and at level 1 items 4 and 12
   (freeze, ATO) neither: Japan's own rule, slip at level 0 included */
static int __cdecl jlock_item(int item)
{
    DWORD *pref = NC10_game_pref;
    int level = *(volatile SHORT *)(ULONG_PTR)0x933502;

    if (!g_jeasy_on || !pref || (pref[0] & 0x30) || (pref[1] & 0x10000000) ||
        !(pref[1] & 0x8000000) || level >= 2)
        return 0;
    return item == 6 || item == 7 || item == 8 || (level > 0 && (item == 4 || item == 12));
}

/* GT_TestUseBoardItemNoAction (0x402A48) and GT_TestUseBoardItem (0x402A9B) start with
   GT_TestPadd(0x200), the item button. Japan's twins add the lock test after it, and with a
   locked item act as if the button were not pressed: so does this wrapper */
static int __stdcall jlock_padd(int mask)
{
    int r = ((int(__stdcall *)(int))(ULONG_PTR)0x4029F0)(mask);
    if (r && jlock_item(*(volatile SHORT *)(ULONG_PTR)0x933500)) {
        static int logged;
        if (logged < 4) {
            logged++;
            ncp_log("japan_easy: item %d is locked on Hard below weapon level 2 (Japan's rule)",
                    *(volatile SHORT *)(ULONG_PTR)0x933500);
        }
        return 0;
    }
    return r;
}

/* the mark: Japan draws a semi-transparent X (HUD page, u 0x60-0x7F, v 0xE0-0xFF) over the
   item's turning icon after each set_board_obj call of set_board_prim. The port draws a flat red
   X of two slanted F4 quads over the icon, from the geom offset set_board_prim chose last */
static int g_jlock_gx, g_jlock_gy;

static void __fastcall jlock_geom(int x, int y)
{
    g_jlock_gx = x;
    g_jlock_gy = y;
    ((void(__fastcall *)(int, int))(ULONG_PTR)0x44CDB0)(x, y);                /* SetGeomOffset */
}

static void jlock_bar(int x0, int x1, int x2, int x3, int top, int bottom)
{
    volatile DWORD *prim_p = (volatile DWORD *)(ULONG_PTR)0x8E87C4;     /* OBJprimF4 */
    volatile int *count = (volatile int *)(ULONG_PTR)0x8E87B8;          /* OBJnF4 */
    BYTE *prim;

    if (*count >= 0x80)
        return;
    prim = (BYTE *)(ULONG_PTR)*prim_p;
    *(DWORD *)prim = (*(DWORD *)prim & 0xFFFFFF) | 0x5000000;
    *(DWORD *)(prim + 4) = 0x0000C0;            /* red */
    prim[7] = 0x28;
    *(SHORT *)(prim + 0x08) = (SHORT)x0;
    *(SHORT *)(prim + 0x0C) = (SHORT)x1;
    *(SHORT *)(prim + 0x0A) = *(SHORT *)(prim + 0x0E) = (SHORT)top;
    *(SHORT *)(prim + 0x10) = (SHORT)x2;
    *(SHORT *)(prim + 0x14) = (SHORT)x3;
    *(SHORT *)(prim + 0x12) = *(SHORT *)(prim + 0x16) = (SHORT)bottom;
    ((void(__fastcall *)(DWORD, void *))(ULONG_PTR)0x44EF60)(*(volatile DWORD *)(ULONG_PTR)0x8E8784, prim);
    *prim_p += 0x18;
    *count += 1;
}

static void __fastcall jlock_board_obj(int item, int angle)
{
    ((void(__fastcall *)(int, int))(ULONG_PTR)0x409AF0)(item, angle);       /* set_board_obj */
    if (jlock_item((SHORT)item)) {
        /* the icon stands above its pivot (Japan's quad: 4 to 32 units along the icon's
           axis), so the X goes 22 units above the geom offset */
        int x = g_jlock_gx, y = g_jlock_gy - 22, s = 11, t = 3;
        static int logged;
        if (!logged) {
            logged = 1;
            ncp_log("japan_easy: lock mark drawn on item %d at (%d, %d)", (SHORT)item, x, y);
        }
        jlock_bar(x - s, x - s + t, x + s - t, x + s, y - s, y + s);     /* \ */
        jlock_bar(x + s - t, x + s, x - s, x - s + t, y - s, y + s);     /* / */
    }
}

static int call_to(DWORD at, DWORD target, void *hook)
{
    BYTE expect[5];

    expect[0] = 0xE8;
    *(LONG *)(expect + 1) = (LONG)(target - (at + 5));
    return patch_code(at, expect, 5, 0xE8, hook);
}

/* Level start: game_main_loop_init's call of init_board_val (0x4265D7), made once the level is
   loaded (and after a saved game is loaded). Patches that act there register a step; the first
   one hooks the call. */
static void (*g_level_start[16])(void);
static int g_level_start_n;
/* 1 when this level start begins a game (a new game from the main menu, not a loaded save, the
   next level or a demo): game_pref word 0 bit 0x10000 is clear before init_board_val, which
   sets it (PSX_main clears it for a new game, the save loader sets it) */
static int g_level_fresh;

static void level_start(void)
{
    int i;
    DWORD *pref = NC10_game_pref;

    g_level_fresh = pref && !(pref[0] & 0x10000) && !(pref[0] & 0x30);
    ((void(*)(void))(ULONG_PTR)0x409610)();                    /* init_board_val */
    for (i = 0; i < g_level_start_n; i++)
        g_level_start[i]();
}

static int on_level_start(void (*step)(void))
{
    if (g_level_start_n == (int)(sizeof g_level_start / sizeof g_level_start[0]))
        return 0;
    if (!g_level_start_n && !call_to(0x4265D7, 0x409610, (void *)(ULONG_PTR)level_start))
        return 0;
    g_level_start[g_level_start_n++] = step;
    return 1;
}

/* The title menu: PSX_main's call of set_main_menu (0x444FD3), which returns the level a new game
   starts in. Patches that act when it returns register a step, which may change the level; the
   first one hooks the call. g_in_title is 1 while the title menu (and every menu opened from it)
   runs. */
static int (*g_title_end[4])(int lvl);
static int g_title_end_n;
static int g_in_title;

static int __fastcall title_menu(int ecx, int edx)
{
    int lvl, i;

    g_in_title = 1;
    lvl = ((int(__fastcall *)(int, int))(ULONG_PTR)0x427210)(ecx, edx);
    g_in_title = 0;
    for (i = 0; i < g_title_end_n; i++)
        lvl = g_title_end[i](lvl);
    return lvl;
}

static int on_title_end(int (*step)(int lvl))
{
    if (g_title_end_n == (int)(sizeof g_title_end / sizeof g_title_end[0]))
        return 0;
    if (!g_title_end_n && !call_to(0x444FD3, 0x427210, (void *)(ULONG_PTR)title_menu))
        return 0;
    g_title_end[g_title_end_n++] = step;
    return 1;
}

/* Once a play frame: set_hero_disp's call of GT_GameFinish (0x43EFE1, fastcall, ecx = the hero).
   Patches register a step that runs after it; the first one hooks the call. */
static void (*g_play_frame[4])(BYTE *hero);
static int g_play_frame_n;

static void __fastcall play_frame(BYTE *hero)
{
    int i;

    ((void(__fastcall *)(BYTE *))(ULONG_PTR)0x4258C0)(hero);
    for (i = 0; i < g_play_frame_n; i++)
        g_play_frame[i](hero);
}

static int on_play_frame(void (*step)(BYTE *hero))
{
    if (g_play_frame_n == (int)(sizeof g_play_frame / sizeof g_play_frame[0]))
        return 0;
    if (!g_play_frame_n && !call_to(0x43EFE1, 0x4258C0, (void *)(ULONG_PTR)play_frame))
        return 0;
    g_play_frame[g_play_frame_n++] = step;
    return 1;
}

static int apply_japan_easy(HMODULE exe)
{
    static const BYTE kx[6] = {0xC1, 0xE7, 0x03, 0xC1, 0xFF, 0x0E};
    static const BYTE kz[6] = {0xC1, 0xE0, 0x03, 0xC1, 0xF8, 0x0E};
    static const BYTE puit[10] = {0x85, 0xFF, 0x75, 0x7F, 0x66, 0xA1, 0x98, 0x08, 0x8F, 0x00};
    static const BYTE jose[8] = {0x85, 0xC0, 0x0F, 0x85, 0x89, 0x00, 0x00, 0x00};
    BYTE repl[10];
    int i;
    (void)exe;

    /* every place checked first, so that nothing is half done */
    if (memcmp((const void *)(ULONG_PTR)0x41D0D9, kx, 6) || memcmp((const void *)(ULONG_PTR)0x41D0F6, kz, 6) ||
        memcmp((const void *)(ULONG_PTR)0x4174B3, puit, 10) || memcmp((const void *)(ULONG_PTR)0x417C3C, jose, 8)) {
        ncp_log("  the knife or boss code is not what the patch expects: not changed");
        return 0;
    }
    if (!hero_hit_install())
        return 0;
    if (!on_level_start(jeasy_level_start) ||
        !call_to(0x419B87, 0x4196A0, (void *)(ULONG_PTR)japan_add_knife) ||
        !call_to(0x419B99, 0x419820, (void *)(ULONG_PTR)japan_add_boule))
        return 0;
    /* Hard: the item lock, its two button tests and its mark */
    {
        static const DWORD geom[5] = {0x40B23D, 0x40B27B, 0x40B382, 0x40B407, 0x40B43C};
        static const DWORD obj[5] = {0x40B24F, 0x40B28D, 0x40B394, 0x40B415, 0x40B44E};
        if (!call_to(0x402A48, 0x4029F0, (void *)(ULONG_PTR)jlock_padd) ||
            !call_to(0x402A9B, 0x4029F0, (void *)(ULONG_PTR)jlock_padd))
            return 0;
        for (i = 0; i < 5; i++)
            if (!call_to(geom[i], 0x44CDB0, (void *)(ULONG_PTR)jlock_geom) ||
                !call_to(obj[i], 0x409AF0, (void *)(ULONG_PTR)jlock_board_obj))
                return 0;
    }
    repl[0] = 0xE8;
    repl[5] = 0x90;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)japan_knife_x - (0x41D0D9 + 5));
    if (!patch_raw(0x41D0D9, kx, repl, 6))
        return 0;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)japan_knife_z - (0x41D0F6 + 5));
    if (!patch_raw(0x41D0F6, kz, repl, 6))
        return 0;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)japan_puit_test - (0x4174B3 + 5));
    repl[5] = 0x75;                                           /* jne 0x417536 */
    repl[6] = 0x7C;
    repl[7] = repl[8] = repl[9] = 0x90;
    if (!patch_raw(0x4174B3, puit, repl, 10))
        return 0;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)japan_jose_test - (0x417C3C + 5));
    repl[5] = repl[6] = repl[7] = 0x90;
    if (!patch_raw(0x417C3C, jose, repl, 8))
        return 0;
    g_jeasy_on = (int)GetPrivateProfileIntA("game", "japan_easy", 0, ncp_ini) != 0;
    g_jeasy_hooked = 1;
    ncp_log("  Easy and Hard rules: %s ([game] japan_easy=%d)", g_jeasy_on ? "PS1 Japan's" : "the PC's",
            g_jeasy_on);
    return 1;
}

/* ------------------------------------------------------------------ japan_walls (PS1 Japan, B21) */

/* PS1 Japan closes 14 sectors to the hero that every other version leaves open (docs/BUG_LIST.md
   B21, docs/formats/regional-levels.md): sector flag 0x800, which GT_TestCollHero and
   GT_RecalFloorPerso3D treat as a wall all round. The PC's levels have the same sectors with the
   same numbers, boxes and outlines in all three sets (CONFIRMED as data: the PC's and Japan's
   level files differ there only in that bit). At level start the patch sets the bit, after
   checking each sector's box (record +0x0E: x min, x max, z min, z max), so that other level
   data is left alone. The level number is the game's `level` (0x4D0C78) = the MAP number. */
static const struct { SHORT level, sector, box[4]; } g_walls[] = {
    {0, 298, {16512, 16576, 24192, 24576}},     /* Chelsea */
    {0, 423, {16960, 17024, 24192, 24576}},
    {0, 451, {16512, 16576, 22144, 22912}},
    {0, 452, {16512, 16576, 22912, 23424}},
    {0, 454, {16512, 16576, 23424, 23808}},
    {0, 460, {16512, 16576, 23808, 24192}},
    {3, 6, {24896, 25408, 10688, 11136}},       /* Thames Tunnel */
    {3, 7, {25408, 25920, 10688, 11136}},
    {3, 1101, {23872, 24384, 10688, 11136}},
    {3, 1102, {24384, 24896, 10688, 11136}},
    {3, 1507, {20928, 21440, 10688, 11136}},
    {3, 1512, {21440, 21888, 10688, 11136}},
    {9, 1554, {10496, 10624, 14784, 15040}},    /* Smithfield */
    {9, 1704, {10624, 10752, 14784, 14912}},
};

static void walls_level_start(void)
{
    BYTE *sectors = *(BYTE *volatile *)(ULONG_PTR)0x8EA520;     /* maphead */
    int level = *(volatile SHORT *)(ULONG_PTR)0x4D0C78, i, set = 0, other = 0;

    if (!sectors)
        return;
    for (i = 0; i < (int)(sizeof g_walls / sizeof g_walls[0]); i++) {
        BYTE *r;
        if (g_walls[i].level != level)
            continue;
        r = sectors + g_walls[i].sector * 0x24;
        if (memcmp(r + 0x0E, g_walls[i].box, 8)) {
            other++;
            continue;
        }
        *(DWORD *)r |= 0x800;
        set++;
    }
    if (set)
        ncp_log("japan_walls: level %d: %d sectors closed as in PS1 Japan%s", level, set,
                other ? " (others left: their box is not the expected one)" : "");
    else if (other)
        ncp_log("japan_walls: level %d: the loaded map does not have the expected sectors (the "
                "title screen's backdrop, or other data): nothing changed", level);
}

static int apply_japan_walls(HMODULE exe)
{
    (void)exe;
    return on_level_start(walls_level_start);
}

/* ------------------------------------------------------------------ japan_upgrades (PS1 Japan) */

/* PS1 Japan's weapon-upgrade rewards (docs/engine/versions.md "New in Japan"; CONFIRMED in Japan's
   code, each routine compared with its PC twin). With [game] japan_upgrades=1, on every
   difficulty:
     1. each weapon upgrade adds 5 to every item the hero already carries (slots 1-13; item
        counts: shorts from 0x933564), in GT_RecalPersoUpgrade (0x440426), as Japan's does;
     2. weapon level 3 (BoardItem + 2, 0x933502) gives a spare life: when the hero is killed with
        the spare, GT_PersoKilled instead puts him in state 13 and refills his health
        (GT_SetPersoLive with 0x1000), and the spare is gone;
     3. healing beyond full health with the spare gone brings the spare back and keeps only what
        is left over (GT_SetPersoLive);
     4. when the empty adrenaline drains the health to 0, the spare refills it (set_board_live_regl;
      Japan's code tries this at every step of the drain, but the refill goes past full and so
      gives the spare back until the health is 0);
     5. level start (init_board_val) and rebirth (GT_RebornHero) give the spare back at level 3;
     6. the health bar shows the spare: the health part blue, the rest of the bar red.
   Japan keeps the spare in its BoardItem block (0x800CD938); the port keeps it here, which is
   enough because every level start sets it again. Japan's extra use of item slot 13 in
   GT_RecalPersoFire from level 2 (versions.md: meaning open) is not part of this. */
static int g_jup_on;        /* the setting */
static int g_jup_hooked;
static int g_jup_spare;     /* Japan's 0x10 flag: the spare life is there */
static int g_jup_quiet;     /* inside jup_drain: GT_SetPersoLive's own message left out */

#define NC10_weapon_level  (*(volatile SHORT *)(ULONG_PTR)0x933502)

static void __fastcall jup_upgraded(int menu)
{
    if (g_jup_on) {
        SHORT *count = (SHORT *)(ULONG_PTR)0x933564;
        int i;
        for (i = 1; i < 14; i++)
            if (count[i])
                count[i] = (SHORT)(count[i] + 5);
        if (NC10_weapon_level == 3)
            g_jup_spare = 1;
        ncp_log("japan_upgrades: weapon level %d: 5 more of every item carried%s",
                NC10_weapon_level, NC10_weapon_level == 3 ? ", and the spare life" : "");
    }
    ((void(__fastcall *)(int))(ULONG_PTR)0x4340E0)(menu);            /* init_menu_add */
}

static void jup_level_start(void)
{
    g_jup_spare = g_jup_on && NC10_weapon_level > 2;
}

static void jup_board_val(void)
{
    ((void(*)(void))(ULONG_PTR)0x409610)();                          /* init_board_val */
    jup_level_start();
}

static void __fastcall jup_reborn(int hero)
{
    ((void(__fastcall *)(int))(ULONG_PTR)0x4235F0)(hero);            /* GT_RebornHero */
    if (g_jup_on && NC10_weapon_level > 2) {
        g_jup_spare = 1;
        ncp_log("japan_upgrades: the hero is reborn at weapon level %d: the spare life is there",
                NC10_weapon_level);
    }
}

/* the hero's maximum health and what GT_SetPersoLive would add, as it computes them */
static int jup_max_health(int perso, int amount, int *add)
{
    unsigned v = *(const BYTE *)(ULONG_PTR)(0x8F0650 + *(const BYTE *)(ULONG_PTR)(perso + 0x388) * 8);
    if (*(DWORD *)(ULONG_PTR)(perso + 0x2CC) & 0x400)
        v >>= 1;
    *add = (int)(v * (unsigned)amount) / 0xFF;
    return (int)((v * 0x1000) / 0xFF);
}

/* before GT_SetPersoLive: Japan's branch 3. Lowering the health by the maximum makes the PC
   routine end where Japan's does (health = old + add - maximum, under the maximum) */
static void __fastcall jup_live_pre(int perso, int amount)
{
    int add, max;

    if (!g_jup_on || g_jup_spare || NC10_weapon_level != 3 || !(*(DWORD *)(ULONG_PTR)(perso + 0x2C8) & 1))
        return;
    max = jup_max_health(perso, amount, &add);
    if (max < *(SHORT *)(ULONG_PTR)(perso + 0x35A) + add) {
        *(SHORT *)(ULONG_PTR)(perso + 0x35A) = (SHORT)(*(SHORT *)(ULONG_PTR)(perso + 0x35A) - max);
        g_jup_spare = 1;
        if (!g_jup_quiet)
            ncp_log("japan_upgrades: healed past full: the spare life is back");
    }
}

__declspec(naked) static void jup_live_stub(void)
{
    __asm {
        push ecx
        push edx
        call jup_live_pre
        pop edx
        pop ecx
        push ebx                       /* GT_SetPersoLive's first 6 bytes */
        push ebp
        xor eax, eax
        mov ebp, edx
        push 0x423B76
        ret
    }
}

static void __fastcall jup_set_live(int perso, int amount)
{
    ((void(__fastcall *)(int, int))(ULONG_PTR)0x423B70)(perso, amount);
}

/* before GT_PersoKilled: branch 2. Answers 1 when the spare was used (the kill is skipped) */
static int __fastcall jup_killed_pre(int perso)
{
    if (!g_jup_on || !g_jup_spare || NC10_weapon_level < 3 || !(*(DWORD *)(ULONG_PTR)(perso + 0x2C8) & 1))
        return 0;
    g_jup_spare = 0;
    ((void(__fastcall *)(int, int))(ULONG_PTR)0x421620)(perso, 0x0D);   /* GT_PersoChute */
    jup_set_live(perso, 0x1000);
    ncp_log("japan_upgrades: the hero was killed: the spare life is used");
    return 1;
}

__declspec(naked) static void jup_killed_stub(void)
{
    __asm {
        push ecx
        push edx
        call jup_killed_pre
        pop edx
        pop ecx
        test eax, eax
        jz kill
        ret 4
    kill:
        mov eax, dword ptr [esp + 4]   /* GT_PersoKilled's first 5 bytes */
        push esi
        push 0x421585
        ret
    }
}

/* set_board_live_regl 0x40AA17, the adrenaline is empty: the health drain (the PC's own), then
   Japan's branch 4. Leaves ax = 0, so that the PC goes on to the end of its drain branch */
static void __fastcall jup_drain(int hero)
{
    SHORT *health = (SHORT *)(ULONG_PTR)(hero + 0x35A);

    if (*health == 0)
        return;
    *health = (SHORT)(*health - 4);
    if (*health < 0)
        *health = 0;
    /* as in Japan: while health is left, GT_SetPersoLive gives the spare straight back (the
       refill goes past full), so the spare is really used only when the drain reaches 0 */
    if (g_jup_on && NC10_weapon_level == 3 && g_jup_spare) {
        g_jup_spare = 0;
        g_jup_quiet = 1;
        jup_set_live(hero, 0x1000);
        g_jup_quiet = 0;
        if (!g_jup_spare)
            ncp_log("japan_upgrades: the empty adrenaline drained the health to 0: the spare life is used");
    }
}

__declspec(naked) static void jup_drain_stub(void)
{
    __asm {
        push ecx
        push edx
        mov ecx, ebp
        call jup_drain
        pop edx
        pop ecx
        xor eax, eax
        ret
    }
}

/* the call of set_board_live_bar (0x40A8C2): with the spare, the health part blue and one more
   rectangle, red, to the end of the bar (Japan's set_board_live_bar, its parameter 7) */
static void __fastcall jup_live_bar(int width, int lost, unsigned color, unsigned lost_color)
{
    volatile DWORD *prim_p = (volatile DWORD *)(ULONG_PTR)0x8E87C4;     /* OBJprimF4 */
    volatile int *count = (volatile int *)(ULONG_PTR)0x8E87B8;          /* OBJnF4 */
    int spare = g_jup_on && g_jup_spare, before = *count;
    BYTE *prim;

    ((void(__fastcall *)(int, int, unsigned, unsigned))(ULONG_PTR)0x40A480)(
        width, lost, spare ? color << 16 : color, lost_color);
    if (!spare || *count == before || *count == 0x80)
        return;
    prim = (BYTE *)(ULONG_PTR)*prim_p;
    *(DWORD *)(prim + 4) = color;
    *(DWORD *)prim = (*(DWORD *)prim & 0xFFFFFF) | 0x5000000;
    prim[7] = 0x28;
    *(SHORT *)(prim + 0x08) = *(SHORT *)(prim + 0x10) = (SHORT)(0x1E + (SHORT)width + lost);
    *(SHORT *)(prim + 0x0C) = *(SHORT *)(prim + 0x14) = 0x1E + 0x5A;
    *(SHORT *)(prim + 0x0A) = *(SHORT *)(prim + 0x0E) = 0xD2;
    *(SHORT *)(prim + 0x12) = *(SHORT *)(prim + 0x16) = 0xD7;
    ((void(__fastcall *)(DWORD, void *))(ULONG_PTR)0x44EF60)(*(volatile DWORD *)(ULONG_PTR)0x8E8784, prim);
    *prim_p += 0x18;
    *count += 1;
}

static int apply_japan_upgrades(HMODULE exe)
{
    static const BYTE live[6] = {0x53, 0x55, 0x33, 0xC0, 0x8B, 0xEA};
    static const BYTE killed[5] = {0x8B, 0x44, 0x24, 0x04, 0x56};
    static const BYTE drain[7] = {0x66, 0x8B, 0x85, 0x5A, 0x03, 0x00, 0x00};
    BYTE repl[7];
    (void)exe;

    if (memcmp((const void *)(ULONG_PTR)0x423B70, live, 6) || memcmp((const void *)(ULONG_PTR)0x421580, killed, 5) ||
        memcmp((const void *)(ULONG_PTR)0x40AA17, drain, 7)) {
        ncp_log("  GT_SetPersoLive, GT_PersoKilled or the health drain is not what the patch expects: not changed");
        return 0;
    }
    /* init_board_val's two calls: clear_all_ingame (0x425F59) and the level start */
    if (!on_level_start(jup_level_start) ||
        !call_to(0x44042B, 0x4340E0, (void *)(ULONG_PTR)jup_upgraded) ||
        !call_to(0x425F59, 0x409610, (void *)(ULONG_PTR)jup_board_val) ||
        !call_to(0x423783, 0x4235F0, (void *)(ULONG_PTR)jup_reborn) ||
        !call_to(0x40A8C2, 0x40A480, (void *)(ULONG_PTR)jup_live_bar))
        return 0;
    repl[0] = 0xE9;
    repl[5] = repl[6] = 0x90;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)jup_live_stub - (0x423B70 + 5));
    if (!patch_raw(0x423B70, live, repl, 6))
        return 0;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)jup_killed_stub - (0x421580 + 5));
    if (!patch_raw(0x421580, killed, repl, 5))
        return 0;
    repl[0] = 0xE8;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)jup_drain_stub - (0x40AA17 + 5));
    if (!patch_raw(0x40AA17, drain, repl, 7))
        return 0;
    g_jup_on = (int)GetPrivateProfileIntA("game", "japan_upgrades", 0, ncp_ini) != 0;
    g_jup_hooked = 1;
    ncp_log("  weapon upgrades: %s ([game] japan_upgrades=%d)",
            g_jup_on ? "PS1 Japan's rewards" : "the PC's", g_jup_on);
    return 1;
}

/* ------------------------------------------------------------------ black_blood (PS1 Germany) */

/* PS1 Germany's "black blood" (docs/engine/versions.md "Germany against Europe"; CONFIRMED in
   code): the blood that flies off a hit (set_perso_blood) and the pools and splats
   (set_blood_disp) are tinted with the light colour under the character (Perso +0x2E0); Germany
   keeps only its green part (& 0xFF00), so the red blood texture comes out near black. With
   [game] blood=1 the port does the same:
     set_blood_disp 0x41E047: "and eax, 0FFFFFFh" -> "and eax, 0FF00h" (the immediate);
     set_perso_blood 0x43EFF7: "mov edi, [ecx+2E0h]" -> a call that loads it and, when the
     setting is on, keeps the green part.
   Germany's other change, no blood band behind the menu text, is not part of this. */
static int g_black_on;
static int g_black_hooked;

__declspec(naked) static void black_spray(void)
{
    __asm {
        mov edi, dword ptr [ecx + 0x2E0]
        cmp g_black_on, 0
        je done
        and edi, 0xFF00
    done:
        ret
    }
}

static void black_blood_set(int on)
{
    static const BYTE red[4] = {0xFF, 0xFF, 0xFF, 0x00}, black[4] = {0x00, 0xFF, 0x00, 0x00};
    DWORD old;
    BYTE *imm = (BYTE *)(ULONG_PTR)0x41E048;

    g_black_on = on;
    if (VirtualProtect(imm, 4, PAGE_EXECUTE_READWRITE, &old)) {
        memcpy(imm, on ? black : red, 4);
        VirtualProtect(imm, 4, old, &old);
        FlushInstructionCache(GetCurrentProcess(), imm, 4);
    }
}

static int apply_black_blood(HMODULE exe)
{
    static const BYTE spray[6] = {0x8B, 0xB9, 0xE0, 0x02, 0x00, 0x00};
    static const BYTE splat[10] = {0x8B, 0x82, 0xE0, 0x02, 0x00, 0x00, 0x25, 0xFF, 0xFF, 0xFF};
    BYTE repl[6];
    (void)exe;

    if (memcmp((const void *)(ULONG_PTR)0x41E041, splat, 10)) {
        ncp_log("  set_blood_disp is not what the patch expects: not changed");
        return 0;
    }
    repl[0] = 0xE8;
    *(LONG *)(repl + 1) = (LONG)((ULONG_PTR)black_spray - (0x43EFF7 + 5));
    repl[5] = 0x90;
    if (!patch_raw(0x43EFF7, spray, repl, 6))
        return 0;
    g_black_hooked = 1;
    black_blood_set((int)GetPrivateProfileIntA("game", "blood", 0, ncp_ini) != 0);
    ncp_log("  blood: %s ([game] blood=%d)", g_black_on ? "black, as PS1 Germany's" : "red",
            g_black_on);
    return 1;
}

/* ------------------------------------------------------------------ gat_gun (Phase 5, B03) */

/* Item 8, FIOL_GAT, the "GAT gun" (docs/engine/items.md "GAT", UNUSED_CONTENT.md L13): 54 pick-ups
   in every version, but in every version unfinished: init_board_val files it as a thrown item
   (use type 4, set_it_board_defs) with the hand animation 42 P00GUNM1, which has neither the
   throw event (26) nor the shot event (51), so using it does nothing and spends nothing (B03).
   No version says what it was meant to do. With [game] gat_gun=1 the port files slot 8 as a gun
   after every level start, as the pistol (slot 13) is filed: use type 1 and the pistol's
   animation 27 P00DEG01. Then GT_UseHeroBoardItem aims with GT_SetHeroFire, event 51 of that
   animation fires (GT_PersoAct takes one from the slot that was used, +0x3A1: the GAT's own
   count) and GT_RecalPersoFire lands the hit: the pistol's rules with the GAT's ammunition. This
   is the port's completion, not a restoration: the original never defined the weapon. */
static int g_gat_on;
static int g_gat_hooked;

#define BOARD_USE_TYPE  ((volatile SHORT *)(ULONG_PTR)0x9335EC)  /* per slot, set_it_board_defs */
#define BOARD_USE_ANIM  ((volatile SHORT *)(ULONG_PTR)0x9335CA)

static void gat_set(int on)
{
    g_gat_on = on;
    if (on) {
        BOARD_USE_TYPE[8] = 1;
        BOARD_USE_ANIM[8] = 0x1B;
    } else if (BOARD_USE_TYPE[8] == 1 && BOARD_USE_ANIM[8] == 0x1B) {
        BOARD_USE_TYPE[8] = 4;                     /* as init_board_val files it */
        BOARD_USE_ANIM[8] = 0x2A;
    }
}

static void gat_level_start(void)
{
    static int logged;
    if (!g_gat_on)
        return;
    if (!logged) {
        logged = 1;
        ncp_log("gat_gun: slot 8 was filed as use type %d, animation %d; now 1 and 27 (the pistol's)",
                BOARD_USE_TYPE[8], BOARD_USE_ANIM[8]);
    }
    gat_set(1);
}

static int apply_gat_gun(HMODULE exe)
{
    (void)exe;
    if (!on_level_start(gat_level_start))
        return 0;
    g_gat_hooked = 1;
    g_gat_on = (int)GetPrivateProfileIntA("game", "gat_gun", 0, ncp_ini) != 0;
    ncp_log("  GAT gun: %s ([game] gat_gun=%d)", g_gat_on ? "fires with the pistol's rules" :
            "as in every release (does nothing)", g_gat_on);
    return 1;
}

/* ------------------------------------------------------------------ top_down (Phase 5, L16) */

/* The top-down camera (docs/engine/camera.md, UNUSED_CONTENT.md L16): Seb_RunCam calls
   Do_mode_LikeLoaded when game_pref word 1 bit 0x800000 is on, and the camera then hangs 500
   units plus its distance straight above the hero, looking down. Every version has it; nothing
   sets the bit (only PSX_main clears it). With [game] top_down=1 the port sets it at every level
   start and when switched on in Port Options, and clears it otherwise (so a saved game cannot
   carry it in). Seen in run "topdown 1": the level plays from above; the HUD's item icon is not
   drawn while it is on (one of the 23 routines that read the bit). */
static int g_top_on;
static int g_top_hooked;

static void top_down_set(int on)
{
    DWORD *pref = NC10_game_pref;
    g_top_on = on;
    if (!pref)
        return;
    if (on)
        pref[1] |= 0x800000;
    else
        pref[1] &= ~(DWORD)0x800000;
}

static void top_down_level_start(void)
{
    top_down_set(g_top_on);
}

static int apply_top_down(HMODULE exe)
{
    (void)exe;
    if (!on_level_start(top_down_level_start))
        return 0;
    g_top_hooked = 1;
    g_top_on = (int)GetPrivateProfileIntA("game", "top_down", 0, ncp_ini) != 0;
    ncp_log("  camera: %s ([game] top_down=%d)", g_top_on ? "the unused top-down view" : "normal",
            g_top_on);
    return 1;
}

/* ------------------------------------------------------------------ atr_item (Phase 5, L12) */

/* Item 1, FIOL_ATR (docs/engine/items.md "ATR"): complete in every version (name, model, throw,
   a short-lived ground mine) but no level of any version places it, so nobody can get it. The
   port does not place new objects: with [game] atr_item=1, about half of the REP pick-ups give an ATR instead when
   collected. GT_PersoFiolCollect (0x440470) turns the pick-up's name into its kind with
   check_collect_obj (0x425D50, __fastcall, the object in ecx) at 0x440485 and keeps the result
   for the fly-to-the-board effect and the count; this wrapper changes that result. Which REP
   pick-ups: chosen from the position (+0x18 x, +0x1C z), so the same pick-up always gives the
   same item. On the ground they still look like the REP vial.
   The mine: on landing, set_anm_obj_bounce (0x444500) gives a thrown ATR the model of level object
   327 (game data 0x8EB270, between FLAM_NAP and FUME_REP, the other items' effects); if that is
   empty it deletes the throw. Object 327 is empty in every level of every version (checked
   2026-12-13), so a collected ATR did nothing. At each level start the port fills it with object
   348, FIOL_ATR (0x8EB2C4, loaded in all 20 levels), the ATR's own flat emblem, so the mine
   appears and works. */
#define ITEM_ATR 1
#define ITEM_REP 3
static int g_atr_on;
static int g_atr_hooked;
static int g_atr_logged;

static unsigned __fastcall atr_collect(int obj)
{
    unsigned kind = ((unsigned(__fastcall *)(int))(ULONG_PTR)0x425D50)(obj) & 0xFFFF;
    unsigned was = kind;
    int x = *(SHORT *)(ULONG_PTR)(obj + 0x18), z = *(SHORT *)(ULONG_PTR)(obj + 0x1C);
    if (g_atr_on == 2 && kind != 0)                 /* the test value: every pick-up gives one */
        kind = ITEM_ATR;
    else if (g_atr_on && kind == ITEM_REP && (((x >> 5) + (z >> 5)) & 1))
        kind = ITEM_ATR;
    if (g_atr_on && g_atr_logged < 12) {
        g_atr_logged++;
        ncp_log("atr_item: pick-up of kind %u at %d, %d gives kind %u", was, x, z, kind);
    }
    return kind;
}

#define ATR_MINE_SLOT ((DWORD *)(ULONG_PTR)0x8EB270)      /* level object 327 */
#define ATR_VIAL_SLOT ((DWORD *)(ULONG_PTR)0x8EB2C4)      /* level object 348, FIOL_ATR */

static void atr_level_start(void)
{
    static int logged;
    if (!g_atr_on || *ATR_MINE_SLOT || !*ATR_VIAL_SLOT)
        return;
    *ATR_MINE_SLOT = *ATR_VIAL_SLOT;
    if (!logged) {
        logged = 1;
        ncp_log("atr_item: level object 327 (the ATR's mine) was empty; now FIOL_ATR's model");
    }
}

/* Seen working in play 2026-12-13 (runs "atr 17"-"atr 18"). The call is only hooked when the
   setting is on at start: with it off, pick-ups run the game's own code. */
static int apply_atr_item(HMODULE exe)
{
    (void)exe;
    g_atr_on = (int)GetPrivateProfileIntA("game", "atr_item", 0, ncp_ini);
    if (g_atr_on < 0 || g_atr_on > 2)
        g_atr_on = 1;
    if (!g_atr_on) {
        ncp_log("  ATR (the cut item): as released, nobody gets it ([game] atr_item=0; not hooked)");
        return 1;
    }
    if (!call_to(0x440485, 0x425D50, (void *)(ULONG_PTR)atr_collect) || !on_level_start(atr_level_start))
        return 0;
    g_atr_hooked = 1;
    ncp_log("  ATR (the cut item): %s ([game] atr_item=%d)",
            g_atr_on == 2 ? "every pick-up gives one (the test value)" : "about half the REP pick-ups give one",
            g_atr_on);
    return 1;
}

/* ------------------------------------------------------------------ screenshots (Phase 5, L19) */

/* Alt + S saves the screen as shotNNN.TGA (LS_SaveTGA). The software and PowerVR renderers do it
   at any time; the Direct3D renderer (the port's default) only when WIN.INI [LIBSYS] Master=FALSE,
   a developers' switch that also changes messages, shutdown, sound and the exception handler.
   With [game] screenshots=1 the port drops only D3D_LOW_AfterDrawing's Master test (0x457905,
   "jne 0x4579AF" over the screenshot code), so the key works in Direct3D too. Read at start. */
static int __fastcall shot_save(const char *name, int bmap, int a, int b)
{
    int r = ((int(__fastcall *)(const char *, int, int, int))(ULONG_PTR)0x4568D0)(name, bmap, a, b);
    ncp_log("screenshots: Alt + S: LS_SaveTGA(\"%s\") = %d", name, r);
    return r;
}

/* The test value [game] screenshots=2 counts Alt as held in this one test, so S alone takes the
   picture: Shift, Ctrl and Alt come from DirectInput (LSI_UpdateKeyboard overwrites the Windows
   key state with the real keyboard's), so a test tool that sends keys to the game cannot hold
   Alt. A player's real Alt + S works with 1. */
static int g_shot_test;
static int __fastcall shot_keymap_d3d(int vk)
{
    if (g_shot_test && vk == 0x12)
        return 1;
    return ((int(__fastcall *)(int))(ULONG_PTR)0x44E6B0)(vk) & 0xFF;
}

static int apply_screenshots(HMODULE exe)
{
    static const BYTE skip[6] = {0x0F, 0x85, 0xA4, 0x00, 0x00, 0x00};
    static const BYTE go[6] = {0x90, 0x90, 0x90, 0x90, 0x90, 0x90};
    (void)exe;
    int v = (int)GetPrivateProfileIntA("game", "screenshots", 1, ncp_ini);
    if (!v) {
        ncp_log("  Alt + S in Direct3D: as released, off ([game] screenshots=0)");
        return 1;
    }
    if (!patch_raw(0x457905, skip, go, 6) ||
        !call_to(0x457962, 0x4568D0, (void *)(ULONG_PTR)shot_save) ||
        !call_to(0x457910, 0x44E6B0, (void *)(ULONG_PTR)shot_keymap_d3d))
        return 0;
    g_shot_test = v == 2;
    ncp_log("  Alt + S saves shotNNN.TGA, in Direct3D too ([game] screenshots=%d%s)", v,
            g_shot_test ? ": the test value, S alone" : "");
    return 1;
}

/* ------------------------------------------------------------------ level_kit (Phase 5, L14) */

/* Every level file carries a small starting kit: 14 item counts at .003 0xF4 and 14 "owned"
   flags at 0x110 (docs/engine/game-flags.md). The consoles give it when a game starts from a
   password (word 1 bit 0x8000). The PC has no passwords, so its hidden level chooser (the
   EVERYWHERE cheat, "Start <level>") starts any level with the pistol alone. With
   [game] level_kit=1 the port copies the level's kit, as init_board_val does for the bit, when a
   fresh game starts on a level other than the first (and not the gallery). The bit itself is
   not used: it also makes init_board_val take the hero's life from 0x933514, which only the save
   loader writes. The .003 is copied to 0x8EA540, so the arrays are at 0x8EA634 and 0x8EA650. */
#define LEVEL_NUMBER (*(volatile SHORT *)(ULONG_PTR)0x4D0C78)
static int g_kit_on;
static int g_kit_hooked;

static void level_kit_start(void)
{
    const SHORT *count = (const SHORT *)(ULONG_PTR)0x8EA634, *owned = (const SHORT *)(ULONG_PTR)0x8EA650;
    SHORT *my_count = (SHORT *)(ULONG_PTR)0x933564, *my_owned = (SHORT *)(ULONG_PTR)0x9335A8;
    int i, lvl = LEVEL_NUMBER;
    char got[96];
    int n = 0;

    if (!g_kit_on || !g_level_fresh || lvl <= 0 || lvl >= 20)
        return;
    got[0] = 0;
    for (i = 0; i < 14; i++) {
        my_count[i] = count[i];
        my_owned[i] = owned[i];
        if (count[i] && n < (int)sizeof got - 12)
            n += snprintf(got + n, sizeof got - n, " %d:%d", i, count[i]);
    }
    ncp_log("level_kit: level %d started fresh: the level's own kit (slot:count)%s", lvl,
            n ? got : " none");
}

static int apply_level_kit(HMODULE exe)
{
    (void)exe;
    if (!on_level_start(level_kit_start))
        return 0;
    g_kit_hooked = 1;
    g_kit_on = (int)GetPrivateProfileIntA("game", "level_kit", 1, ncp_ini) != 0;
    ncp_log("  a game started on a later level (the level chooser): %s ([game] level_kit=%d)",
            g_kit_on ? "the level's own kit, as a console password start" : "the pistol alone, as released",
            g_kit_on);
    return 1;
}

/* ------------------------------------------------------------------ scares (Phase 5, task 2) */

/* New scripted scare events (NEW content, not in any release; off by default). Each one is
   built only from the engine's own object triggers (docs/formats/level-data.md "Behaviour record
   S"): at level start the port edits one object of the loaded level so that the hero stepping
   into a sector (OBJ +0x30 bit 0x2000, S+0x48) sets it off, and its state 1 wakes a sleeping
   character (S+0x3D = character + 1) and cuts to a camera shot (OBJ +0x30 bit 0x1000, S+0x36).
   set_obj_disp (0x43B1A0) checks every object's step sector every frame; add_break_obj does the
   rest, as for the game's own scares (MAP0's door, object 68).
   Each entry is checked against the level's data first (model name, flags, shot, the
   character's type); anything unexpected leaves the level as it is. */
struct scare {
    int level, object;          /* level number (0x4D0C78) and level object slot */
    const char *model;          /* the object's model name (OBJ +0x44) */
    unsigned short sector;      /* step sector */
    int character, type;        /* character slot to wake, and its type (Perso +0x388) */
    int shot;                   /* camera shot the object already has (S+0x36) */
    const char *what;
};
static const struct scare g_scares[] = {
    /* MAP0 (Chelsea): a bush beside the road to the first door. It has an authored camera shot
       (3) and no trigger in any version; the shot looks past the bush at werewolf 2, which
       otherwise wakes only when the hero leaves the road (sectors 733, 853). Stepping into
       sector 691, level with the bush, now wakes it with the cut. */
    {0, 87, "BOSQ2_01.TMD", 691, 2, 8, 3, "Chelsea: the werewolf behind the bush"},
};
/* The second kind: a sleeping character that nothing wakes gets a wake-sector list, the
   engine's usual way (Perso +0x2D0 bit 0x100 and +0x2B8 -> lists of [count, sectors ...], list 0
   first; GT_GestionStBySect, 0x4413B0, checks the hero's sector against list 0 every frame).
   A character with Perso +0x2D0 bit 0x2000 is an inert prop: GT_AllPersoAct never runs it and
   collisions, combat and the camera leave it out, so that bit is cleared too (it stays asleep,
   bit 0x20, like the game's other pedestal gargoyles until they wake). */
struct sleeper {
    int level, character, type;
    DWORD flags;                /* its Perso +0x2D0 as the level has it */
    const WORD *list;           /* [count, sectors ...] then an empty list 1 */
    const char *what;
};
/* MAP0 (Chelsea): gargoyle 8 stands as a statue on a pedestal at the top of a terrace's steps:
   a prop (bit 0x2000) that nothing wakes (the only one of the 40 gargoyles of the PC levels'
   set 1);
   the hero coming up onto the terrace now brings it to life. */
static const WORD g_garg0_list[] = {7, 1001, 1002, 997, 998, 689, 116, 106, 0, 0};
/* MAP0: demons 10-13 stand at the four corners of a square near the level's end; 10, 11 and 12
   wake from their own lists, 13 (at 17314, 24034) is a prop that never does. It gets the list
   of demon 10, its partner on the same (west) side, so the whole set comes alive together. */
static const WORD g_demon0_list[] = {8, 190, 9, 312, 315, 313, 335, 1003, 180, 0, 0};
static const struct sleeper g_sleepers[] = {
    {0, 8, 12, 0x12030, g_garg0_list, "Chelsea: the gargoyle statue comes alive"},
    {0, 13, 22, 0x01012030, g_demon0_list, "Chelsea: the fourth demon comes alive too"},
};
static int g_scares_on;

static void sleepers_level_start(void)
{
    static int said[sizeof g_sleepers / sizeof g_sleepers[0]];
    int i, lvl = LEVEL_NUMBER;
    for (i = 0; i < (int)(sizeof g_sleepers / sizeof g_sleepers[0]); i++) {
        const struct sleeper *e = &g_sleepers[i];
        BYTE *chr;
        if (e->level != lvl)
            continue;
        chr = (BYTE *)(ULONG_PTR)((DWORD *)(ULONG_PTR)0x8EA66C)[e->character + 1];
        if (chr && *(DWORD *)(chr + 0x2B8) == (DWORD)(ULONG_PTR)e->list)
            continue;                                /* already given */
        if (!chr || chr[0x388] != e->type || *(DWORD *)(chr + 0x2D0) != e->flags) {
            if (said[i] != 2)
                ncp_log("scares: %s: the level data is not as expected; left as it is", e->what);
            said[i] = 2;
            continue;
        }
        *(DWORD *)(chr + 0x2B8) = (DWORD)(ULONG_PTR)e->list;
        *(DWORD *)(chr + 0x2D0) = (e->flags & ~(DWORD)0x2000) | 0x100;
        if (said[i] != 1)
            ncp_log("scares: %s: character %d now wakes in %u sectors (first %u)", e->what,
                    e->character, e->list[0], e->list[1]);
        said[i] = 1;
    }
}

static void scares_level_start(void)
{
    static int said[sizeof g_scares / sizeof g_scares[0]];   /* 1 = set, 2 = left: log changes */
    int i, lvl = LEVEL_NUMBER;
    if (!g_scares_on)
        return;
    sleepers_level_start();
    for (i = 0; i < (int)(sizeof g_scares / sizeof g_scares[0]); i++) {
        const struct scare *e = &g_scares[i];
        BYTE *obj, *rec, *chr;
        if (e->level != lvl)
            continue;
        obj = (BYTE *)(ULONG_PTR)((DWORD *)(ULONG_PTR)0x8EAD54)[e->object];
        chr = (BYTE *)(ULONG_PTR)((DWORD *)(ULONG_PTR)0x8EA66C)[e->character + 1];
        rec = obj ? (BYTE *)(ULONG_PTR)*(DWORD *)obj : NULL;
        if (!obj || !rec || !chr || memcmp(obj + 0x44, e->model, strlen(e->model) + 1) ||
            rec[0x36] != e->shot || !(*(DWORD *)(obj + 0x30) & 0x1000) || chr[0x388] != e->type ||
            (rec[0x3D] && rec[0x3D] != e->character + 1)) {
            if (said[i] != 2)
                ncp_log("scares: %s: the level data is not as expected; left as it is", e->what);
            said[i] = 2;
            continue;
        }
        if (*(DWORD *)(obj + 0x2C) & 0x400)          /* already set off (state 1) */
            continue;
        *(WORD *)(rec + 0x48) = e->sector;
        rec[0x3D] = (BYTE)(e->character + 1);
        *(DWORD *)(obj + 0x30) |= 0x2000;
        if (said[i] != 1)
            ncp_log("scares: %s: object %d now set off in sector %u (wakes character %d, shot %d)",
                    e->what, e->object, e->sector, e->character, e->shot);
        said[i] = 1;
    }
}

static int apply_scares(HMODULE exe)
{
    (void)exe;
    if (!on_level_start(scares_level_start))
        return 0;
    g_scares_on = (int)GetPrivateProfileIntA("game", "scares", 0, ncp_ini) != 0;
    ncp_log("  new scare events (port content): %s ([game] scares=%d)",
            g_scares_on ? "on" : "off, as released", g_scares_on);
    return 1;
}

/* ------------------------------------------------------------------ progression (Phase 5 task 3) */

/* The port's reworked weapon progression (docs/PROGRESSION.md; new content), with
   [game] progression=1:
     1. a weapon-upgrade pick-up that would not raise the weapon level (the second copy of each
        level in play order, or a lower one) gives a reward instead of nothing: full health and
        5 more of every item carried. It also never lowers the level. In GT_RecalPersoUpgrade,
        around its call of GT_GetUpgradeNb (0x440414);
     2. the hero's blows deal 125 / 150 / 200 % at weapon levels 1 / 2 / 3 (the PC: 120 / 140 /
        150 %). GT_GetSubLiveVal's three multiplications (0x422728-0x42279B, built from shifts,
        so no constants to change) become a call that does them with either table; switched off
        it gives the PC's numbers exactly (the same truncating division, values are positive);
     3. the hero grows tougher: he takes 90 / 80 / 70 % of every hit at weapon levels 1 / 2 / 3.
        (More health was the first plan, but Ignatius's life byte is already 255, the engine's
        most.) GT_GetSubLiveVal's entry (0x422600) jumps to prog_sub_live, which runs the routine
        through a trampoline; japan_easy's wrappers of its callers then work on top of it. */
static int g_prog_on;

__declspec(naked) static void prog_sub_tramp(void)
{
    __asm {
        push ebx                       /* GT_GetSubLiveVal's first 5 bytes */
        push esi
        mov esi, ecx
        push edi
        push 0x422605
        ret
    }
}

static int g_riposte_blow;      /* parry: the hero's riposte blow is being dealt */

static unsigned __fastcall prog_sub_live(int who, int by, int attack, unsigned *value)
{
    static const unsigned pct[4] = {100, 90, 80, 70};
    static LONG notes;
    unsigned r = ((unsigned(__fastcall *)(int, int, int, unsigned *))(ULONG_PTR)prog_sub_tramp)(
        who, by, attack, value);
    int level = NC10_weapon_level;

    if (g_riposte_blow && !(*(DWORD *)(ULONG_PTR)(who + 0x2C8) & 1) && r) {
        unsigned v = *value * 2;
        *value = v;
        r = (v << 12) / 0xFF;
        ncp_log("parry: the riposte deals %u points (twice the blow)", r);
    }

    if (g_prog_on && (*(DWORD *)(ULONG_PTR)(who + 0x2C8) & 1) && level >= 1 && level <= 3 && r) {
        unsigned v = *value * pct[level] / 100, was = r;
        *value = v;
        r = (v << 12) / 0xFF;
        if (InterlockedIncrement(&notes) <= 8)
            ncp_log("progression: the hero is hit (attack %d) at weapon level %d: %u points "
                    "instead of %u", attack, level, r, was);
    }
    return r;
}

static int __cdecl prog_damage(int v)
{
    static const int pc[4] = {100, 120, 140, 150}, port[4] = {100, 125, 150, 200};
    static LONG notes;
    int level = NC10_weapon_level, r;

    if (level < 1 || level > 3)
        return v;
    r = v * (g_prog_on ? port : pc)[level] / 100;
    if (InterlockedIncrement(&notes) <= 12)
        ncp_log("progression: a blow at weapon level %d: %d -> %d (%s)", level, v, r,
                g_prog_on ? "reworked" : "the PC's");
    return r;
}

static int __fastcall prog_upgrade_nb(int hero, int pickup)
{
    int n = ((int(__fastcall *)(int, int))(ULONG_PTR)0x440340)(hero, pickup);  /* GT_GetUpgradeNb */
    int old = NC10_weapon_level, i;
    SHORT *count = (SHORT *)(ULONG_PTR)0x933564;

    if (!g_prog_on || n > old)
        return n;
    for (i = 1; i < 14; i++)
        if (count[i])
            count[i] = (SHORT)(count[i] + 5);
    ((void(__fastcall *)(int, int))(ULONG_PTR)0x423B70)(hero, 0x1000);         /* GT_SetPersoLive */
    ((void(__fastcall *)(int, int, int, int))(ULONG_PTR)0x420C20)(                /* GT_IntPlaySound, */
        *(const SHORT *)(ULONG_PTR)0x8F183E, 0x2FFF, 2, 0);                     /* as 0x440430 calls it */
    ncp_log("progression: an upgrade to level %d at weapon level %d: full health and 5 more of "
            "every item instead", n, old);
    return old;
}

/* GT_GetSubLiveVal's entry jumps to prog_sub_live: shared by progression and parry, made once */
static int sub_live_install(void)
{
    static const BYTE entry[5] = {0x53, 0x56, 0x8B, 0xF1, 0x57};
    static int done;
    BYTE jmp[5];

    if (done)
        return 1;
    jmp[0] = 0xE9;
    *(LONG *)(jmp + 1) = (LONG)((ULONG_PTR)prog_sub_live - (0x422600 + 5));
    if (!patch_raw(0x422600, entry, jmp, 5)) {
        ncp_log("  GT_GetSubLiveVal's entry is not what the patch expects: not changed");
        return 0;
    }
    done = 1;
    return 1;
}

static int apply_progression(HMODULE exe)
{
    static const BYTE head[7] = {0x66, 0x8B, 0x3D, 0x02, 0x35, 0x93, 0x00};
    static const BYTE tail[3] = {0x0F, 0xAF, 0xC6};
    BYTE old[0x73], repl[0x73];
    (void)exe;

    memcpy(old, (const void *)(ULONG_PTR)0x422728, sizeof old);
    if (memcmp(old, head, 7) || memcmp((const void *)(ULONG_PTR)0x42279B, tail, 3)) {
        ncp_log("  GT_GetSubLiveVal is not what the patch expects: not changed");
        return 0;
    }
    memset(repl, 0x90, sizeof repl);
    repl[0] = 0x50;                                                    /* push eax */
    repl[1] = 0xE8;                                                    /* call prog_damage */
    *(LONG *)(repl + 2) = (LONG)((ULONG_PTR)prog_damage - (0x422728 + 6));
    repl[6] = 0x83; repl[7] = 0xC4; repl[8] = 0x04;                    /* add esp, 4 */
    repl[9] = 0xE9;                                                    /* jmp 0x42279B */
    *(LONG *)(repl + 10) = (LONG)(0x42279B - (0x422728 + 14));
    if (!call_to(0x440414, 0x440340, (void *)(ULONG_PTR)prog_upgrade_nb) ||
        !patch_raw(0x422728, old, repl, (int)sizeof repl) || !sub_live_install())
        return 0;
    g_prog_on = (int)GetPrivateProfileIntA("game", "progression", 0, ncp_ini) != 0;
    ncp_log("  weapon progression (port content): %s ([game] progression=%d)",
            g_prog_on ? "reworked" : "as released", g_prog_on);
    return 1;
}

/* ------------------------------------------------------------------ parry (Phase 5 task 3) */

/* The port's optional Parry & Dodge mode (docs/PROGRESSION.md "Parry and dodge"; new content),
   with [game] parry=1. The released game's guard (Block held) stops every blow but the heavy
   ones (attacks 24-32) for as long as it is held; this adds timing on top:
     1. parry: a blow that lands within 0.35 s of the guard going up is parried: even a heavy
        blow is stopped, and the hero's next blow within 1.5 s is a riposte that deals twice its
        damage. The guard's start is taken at the hero's two calls of GT_PeopleDo_Protection
        (0x402C5B, 0x403383; it answers 1 when it raises the guard);
     2. dodge: for the first 0.45 s of a side jump (moves 21 / 22, GT_SetHeroProtectionMove
        called at 0x402FDA / 0x402FF1) or the back jump (move 5, GT_SetHeroArriere at 0x4033ED)
        no enemy blow touches the hero.
   The game tests a blow's touch on every frame of its swing, so a parried or dodged blow would
   land a frame later (run "parry 1"); for 0.5 s that attacker's touches on the hero are spent.
   Both act in GT_PersoTouchePerso (0x4222F0), whose entry jumps here (a trampoline runs the
   routine). The time is the game's (1/1,200 s, 0x4D0C68). The riposte window is 1.5 s. */
static int g_parry_on;
static LONG g_guard_at = -100000, g_dodge_at = -100000, g_riposte_until;
static int g_dodge_move;

#define PARRY_WINDOW   420      /* 0.35 s */
#define DODGE_WINDOW   540      /* 0.45 s */
#define RIPOSTE_WINDOW 1800     /* 1.5 s */
#define SPENT_TIME     600      /* 0.5 s: a parried or dodged blow's later frames touch nothing */

static int g_spent_by;          /* the attacker whose blow was parried or dodged */
static LONG g_spent_until;

static unsigned __fastcall parry_guard(int hero)
{
    unsigned r = ((unsigned(__fastcall *)(int))(ULONG_PTR)0x441760)(hero);    /* GT_PeopleDo_Protection */
    if ((short)r && (*(DWORD *)(ULONG_PTR)(hero + 0x2C8) & 1))
        g_guard_at = NC10_myCurrentTime;
    return r;
}

static void parry_dodge_started(int hero, int move)
{
    if (*(const BYTE *)(ULONG_PTR)(hero + 0x39B) == move) {
        g_dodge_at = NC10_myCurrentTime;
        g_dodge_move = move;
    }
}

static void __fastcall parry_side(int hero, int move)
{
    ((void(__fastcall *)(int, int))(ULONG_PTR)0x4233D0)(hero, move);          /* GT_SetHeroProtectionMove */
    parry_dodge_started(hero, move);
}

static void __fastcall parry_back(int hero, int move)
{
    ((void(__fastcall *)(int, int))(ULONG_PTR)0x423490)(hero, move);          /* GT_SetHeroArriere */
    parry_dodge_started(hero, move);
}

__declspec(naked) static void parry_touch_tramp(void)
{
    __asm {
        push ecx                       /* GT_PersoTouchePerso's first 6 bytes */
        push ebx
        push ebp
        push esi
        mov esi, edx
        push 0x4222F6
        ret
    }
}

typedef void(__fastcall *touch_fn)(int, int, int, int, int, int, int);

static void __fastcall parry_touch(int p1, int victim, int attacker, int flare, int p5, int p6,
                                   int attack)
{
    LONG now = NC10_myCurrentTime;
    static LONG notes;

    if (g_parry_on && victim && attacker && (*(DWORD *)(ULONG_PTR)(victim + 0x2C8) & 1) &&
        !(*(DWORD *)(ULONG_PTR)(attacker + 0x2C8) & 1)) {
        BYTE move = *(const BYTE *)(ULONG_PTR)(victim + 0x39B);
        if (attacker == g_spent_by && now - g_spent_until < 0) {
            *(DWORD *)(ULONG_PTR)(victim + 0x2C8) &= ~0xC0u;
            return;
        }
        if (move == g_dodge_move && now - g_dodge_at >= 0 && now - g_dodge_at < DODGE_WINDOW) {
            *(DWORD *)(ULONG_PTR)(victim + 0x2C8) &= ~0xC0u;
            g_spent_by = attacker;
            g_spent_until = now + SPENT_TIME;
            if (InterlockedIncrement(&notes) <= 30)
                ncp_log("parry: dodged attack %d (move %d, %ld/1200 s into it)", attack, move,
                        now - g_dodge_at);
            return;
        }
        if (*(const BYTE *)(ULONG_PTR)(victim + 0x38A) == 3 && now - g_guard_at >= 0 &&
            now - g_guard_at < PARRY_WINDOW && attack) {
            g_riposte_until = now + RIPOSTE_WINDOW;
            g_spent_by = attacker;
            g_spent_until = now + SPENT_TIME;
            if (InterlockedIncrement(&notes) <= 30)
                ncp_log("parry: attack %d parried %ld/1200 s after the guard went up%s", attack,
                        now - g_guard_at, attack >= 24 && attack <= 32 ? " (a heavy blow)" : "");
            if (attack >= 24 && attack <= 32) {        /* the guard alone would not stop it */
                *(DWORD *)(ULONG_PTR)(victim + 0x2C8) &= ~0xC0u;
                return;
            }
        } else if (InterlockedIncrement(&notes) <= 30)
            ncp_log("parry: the hero is hit by attack %d (move %d, guard %s)", attack, move,
                    *(const BYTE *)(ULONG_PTR)(victim + 0x38A) == 3 ? "up, too late to parry" : "down");
    }
    if (g_parry_on && victim && attacker && (*(DWORD *)(ULONG_PTR)(attacker + 0x2C8) & 1) &&
        !(*(DWORD *)(ULONG_PTR)(victim + 0x2C8) & 1) && g_riposte_until &&
        now - g_riposte_until < 0 && attack >= 1 && attack <= 23) {
        g_riposte_until = 0;
        g_riposte_blow = 1;
        ((touch_fn)(ULONG_PTR)parry_touch_tramp)(p1, victim, attacker, flare, p5, p6, attack);
        g_riposte_blow = 0;
        return;
    }
    ((touch_fn)(ULONG_PTR)parry_touch_tramp)(p1, victim, attacker, flare, p5, p6, attack);
}

static int apply_parry(HMODULE exe)
{
    static const BYTE entry[6] = {0x51, 0x53, 0x55, 0x56, 0x8B, 0xF2};
    BYTE jmp[6];
    (void)exe;

    if (memcmp((const void *)(ULONG_PTR)0x4222F0, entry, 6)) {
        ncp_log("  GT_PersoTouchePerso is not what the patch expects: not changed");
        return 0;
    }
    jmp[0] = 0xE9;
    *(LONG *)(jmp + 1) = (LONG)((ULONG_PTR)parry_touch - (0x4222F0 + 5));
    jmp[5] = 0x90;
    if (!call_to(0x402C5B, 0x441760, (void *)(ULONG_PTR)parry_guard) ||
        !call_to(0x403383, 0x441760, (void *)(ULONG_PTR)parry_guard) ||
        !call_to(0x402FDA, 0x4233D0, (void *)(ULONG_PTR)parry_side) ||
        !call_to(0x402FF1, 0x4233D0, (void *)(ULONG_PTR)parry_side) ||
        !call_to(0x4033ED, 0x423490, (void *)(ULONG_PTR)parry_back) ||
        !sub_live_install() || !patch_raw(0x4222F0, entry, jmp, 6))
        return 0;
    g_parry_on = (int)GetPrivateProfileIntA("game", "parry", 0, ncp_ini) != 0;
    ncp_log("  parry & dodge (port content): %s ([game] parry=%d)",
            g_parry_on ? "on" : "off, as released", g_parry_on);
    return 1;
}

/* ------------------------------------------------------------------ manche_tube (Phase 5 task 4) */

/* The RECREATED Manche Tube level (docs/MANCHE_TUBE.md): new content made for this port, in the
   engine's own level format, by tools/port/manche_tube.py from the player's own MAP1 files
   (port/game/MAP11/MAP22.001-.012 and PIC/IMAGE22.JPG; never in git). The program names its level
   files after the map number, MAP<n/2>\MAP<n>.<ext> (build_filename_cd), so map 22 needs no new
   name code; the level table (0x4B61BC) cannot grow (other data follows its hidden entry 20), so
   the level borrows entry 1 (map 1, "Sewer Snake": its music, its place in the game) for one game:
   * the Port Options row arms it for the next new game, as the Gallery row does;
   * PSX_main's call of set_main_menu (0x444FD3): a fresh new game (result 0, no loaded game: word
     1 & 0x8200, no demo: word 0 & 0x30, not the gallery: word 1 & 0x4000) starts at entry 1;
   * load_all_ingame's call of load_level (0x426422, ecx = the map number): while that game lasts,
     map 1 loads as map 22, and entry 1's name pointer (0x4B61D0) shows "Manche Tube (Recreated)";
     any other map ends it (the next level, the title screen's backdrop goes through set_menu_map).
   The level's exit is its own (game data +0x5914); after it the game goes on with entry 2. */
#define MANCHE_MAP      22
#define MANCHE_ENTRY    1
#define MANCHE_NAME_AT  0x4B61D0            /* level table entry 1 + 8: the name pointer */
static int g_manche_armed;                   /* the next new game starts there */
static int g_manche_active;                  /* this game plays it */
static int g_manche_ready = -1;              /* the built files exist (-1: not looked yet) */
static int g_manche_hooked;
static int g_manche_map = MANCHE_MAP;        /* 22, or 23 with the prototype hero ([game] manche_hero=1) */
static DWORD g_manche_name_orig;
static char g_manche_name[] = "Manche Tube (Recreated)";

static int manche_ready(void)
{
    char path[MAX_PATH], *slash;

    if (!GetModuleFileNameA(NULL, path, MAX_PATH) || !(slash = strrchr(path, '\\')))
        return 0;
    snprintf(slash, (size_t)(path + sizeof path - slash), "\\MAP11\\MAP%d.001", MANCHE_MAP);
    g_manche_ready = GetFileAttributesA(path) != INVALID_FILE_ATTRIBUTES;
    return g_manche_ready;
}

/* Crowley's version of the level (map 23, tools/port/manche_tube.py --hero crowley) is built */
static int manche_hero_built(void)
{
    char path[MAX_PATH], *slash;

    if (!GetModuleFileNameA(NULL, path, MAX_PATH) || !(slash = strrchr(path, '\\')))
        return 0;
    snprintf(slash, (size_t)(path + sizeof path - slash), "\\MAP11\\MAP%d.001", MANCHE_MAP + 1);
    return GetFileAttributesA(path) != INVALID_FILE_ATTRIBUTES;
}

static void manche_name(int on)
{
    DWORD *at = (DWORD *)(ULONG_PTR)MANCHE_NAME_AT;

    if (!g_manche_name_orig)
        g_manche_name_orig = *at;
    *at = on ? (DWORD)(ULONG_PTR)g_manche_name : g_manche_name_orig;
}

static int manche_main_menu(int lvl)
{
    DWORD *pref = NC10_game_pref;

    if (g_manche_active) {
        g_manche_active = 0;
        manche_name(0);
    }
    if (g_manche_armed && pref && (SHORT)lvl == 0 && !(pref[1] & 0x8200) && !(pref[0] & 0x30) &&
        !(pref[1] & 0x4000) && manche_ready()) {
        g_manche_armed = 0;
        g_manche_active = 1;
        lvl = (lvl & ~0xFFFF) | MANCHE_ENTRY;
        ncp_log("manche_tube: this new game starts in the recreated Manche Tube (level entry %d, map %d)",
                MANCHE_ENTRY, MANCHE_MAP);
    }
    return lvl;
}

/* With the Play Monster cheat (game_pref word 1, 0x1000), build_filename_cd (0x4207D0) picks the
   level's set 3 only when it finds the loaded map number in the level table; map 22 / 23 is not
   there, so the search ends on the hidden entry (map 20, monster 38 = none) and set 1 loads
   (run "mon 1"). For that case only, entry 1's map byte reads 22 / 23 during the load: the search
   finds entry 1 (monster 8, the werewolf) and set 3 loads. */
static int __fastcall manche_load_level(int ecx, int edx)
{
    DWORD *pref = NC10_game_pref;
    int monster = 0, r;
    volatile BYTE *map_byte = (volatile BYTE *)&NC10_level_table[MANCHE_ENTRY * 12];

    if (g_manche_active) {
        if ((SHORT)ecx == NC10_level_table[MANCHE_ENTRY * 12]) {
            ecx = (ecx & ~0xFFFF) | g_manche_map;
            manche_name(1);
            ncp_log("manche_tube: map %d loads as map %d (MAP11\\MAP%d.*)", NC10_level_table[MANCHE_ENTRY * 12],
                    g_manche_map, g_manche_map);
            /* not with the Crowley hero (map 23): set 3's hero type is the werewolf's, whose body
               then plays Crowley's animations (runs "mon", "thr"); set 1 draws Crowley ("hit") */
            monster = pref && (pref[1] & 0x1000) && !(pref[0] & 0x30) && g_manche_map == MANCHE_MAP;
        } else {
            g_manche_active = 0;
            manche_name(0);
            ncp_log("manche_tube: the game goes on with map %d: done", (SHORT)ecx);
        }
    }
    if (!monster)
        return ((int(__fastcall *)(int, int))(ULONG_PTR)0x426450)(ecx, edx);
    *map_byte = (BYTE)g_manche_map;
    ncp_log("manche_tube: Play Monster is on: set 3 (the level's monster as the hero)");
    r = ((int(__fastcall *)(int, int))(ULONG_PTR)0x426450)(ecx, edx);
    *map_byte = 1;
    return r;
}

/* A monster player's throw (docs/EXTRA_CHARACTERS.md 5). Animation event 26 asks for a throw; a
   creature throws the kind the event names (+0x3A1), the hero the selected inventory item
   (GT_PersoActFiole 0x43FAF0, called from GT_PersoAct at 0x43FD96). No playable monster of the
   1997 game throws, but Crowley's only attack does: as the hero, with no item selected
   (+0x3A1 = 0), add_new_anm_obj has no object for kind 0 and set_anm_obj_disp then reads through
   a null pointer (run "mon 11", 0x444E6C). For a monster player (+0x2C8 bits 1 and 0x8000) the
   port throws the kind of its own animation's event 26, as for a creature, and spends nothing.
   The current animation is +0x40 (event count +0x0A, events +0x1C: type, time, value, extra).
   The new object also gets a creature's speed (add_new_anm_obj multiplies it by 4 for a creature
   only): at the hero's speed Crowley's stick landed behind him (run "thr 7"). The stick (object
   kind 3) explodes where it lands; its blast knocks creatures down, and the level's damage table
   gives it 0 damage (byte 30, CHC, is 0 for every type of MAP1), as when Crowley throws it. */
static void __fastcall monster_throw(BYTE *p)
{
    DWORD flags = *(DWORD *)(p + 0x2C8);
    BYTE *anim = *(BYTE **)(p + 0x40);
    int kind = 0, i;

    if ((flags & 0x8001) != 0x8001) {
        ((void(__fastcall *)(BYTE *))(ULONG_PTR)0x43FAF0)(p);              /* GT_PersoActFiole */
        return;
    }
    if (anim && *(SHORT **)(anim + 0x1C))
        for (i = 0; i < anim[0x0A]; i++) {
            const SHORT *e = *(SHORT **)(anim + 0x1C) + 4 * i;
            if (e[0] == 26)
                kind = e[2];
        }
    if (kind > 0 && kind < 14 && kind != 8) {
        SHORT *o = (SHORT *)0x926E1C; int j;
        for (j = 0; j < 64 && o[0]; j++) o -= 0x22;
        ((void(__fastcall *)(BYTE *, BYTE *, DWORD, int))(ULONG_PTR)0x443C50)(
            p, p + 0x2AC, *(DWORD *)(p + 0x2E0), kind);                         /* add_new_anm_obj */
        if (j < 64 && o[0]) {           /* a creature's throw speed (add_new_anm_obj's end) */
            o[0x10] <<= 2; o[0x11] <<= 2; o[0x12] <<= 2;
        }
    }
    *(DWORD *)(p + 0x2C8) &= 0xF7FFFFF9;
    {
        static int logged;
        if (logged < 4) {
            logged++;
            ncp_log("manche_tube: the monster player throws kind %d (its animation's own)", kind);
        }
    }
}

/* GT_PersoTouchePerso (0x4222F0): ecx = the hit point (shorts x, y, z), edx = the victim; on the
   stack the attacker, the victim's touched sphere (ints x, y, z, r), the cut result, 0 and the
   blow number (read at its call in GT_IsEnmyCollide, 0x4160D6-0x4160E1). */
static void touch_call(SHORT *pt, BYTE *victim, BYTE *attacker, int *sphere, int blow)
{
    ((void(__fastcall *)(SHORT *, BYTE *, BYTE *, int *, int, int, int))(ULONG_PTR)0x4222F0)(
        pt, victim, attacker, sphere, 0, 0, blow);
}

/* A blow against a monster player without collision spheres (docs/EXTRA_CHARACTERS.md 5).
   GT_IsEnmyCollide (0x415C10, called from GT_PersoAct at 0x43FC4A while an enemy's blow is live)
   tests the enemy's weapon spheres against the target's per-bone spheres (bone +0x3C, count at
   mesh +6). Crowley's model has none (run "hit 17": 36 bones, 0 spheres; Ignatius 22): in the
   1997 game he is never hit. For such a hero the port tests distance instead: within 280 units
   and 0xCF in height of the enemy, the blow lands as the game's own hit would
   (GT_PersoTouchePerso, the blow number by the enemy's action as in GT_IsEnmyCollide), and the
   blow is spent (+0x2C8 bits 2, 4 and 0x8000000 cleared, as after the hero's own hits). */
static void __fastcall enemy_blow(BYTE *enemy)
{
    BYTE *hero = *(BYTE **)enemy, *node;
    int k, spheres = 0, dx, dz, dy, blow;
    static int sph[4];
    static SHORT pt[4];

    ((void(__fastcall *)(BYTE *))(ULONG_PTR)0x415C10)(enemy);              /* GT_IsEnmyCollide */
    if (!hero || hero != *(BYTE **)0x8EA540 || (*(DWORD *)(hero + 0x2C8) & 0x8001) != 0x8001 ||
        !(*(DWORD *)(enemy + 0x2C8) & 6))
        return;
    for (k = 0; k < 48 && !spheres; k++) {
        node = *(BYTE **)(hero + 0x4C + 4 * k);
        if (node && *(BYTE **)(node + 0x38) && *(int **)(node + 0x3C))
            spheres = (*(BYTE **)(node + 0x38))[6];
    }
    if (spheres || (*(DWORD *)(hero + 0x2C8) & 0x40000) == 0)
        return;
    {
        BYTE s = *(BYTE *)(hero + 0x39B);              /* as GT_IsEnmyCollide: down, rising */
        if (s == 13 || s == 14 || s == 24)
            return;
    }
    dx = (*(int *)(enemy + 0x27C) - *(int *)(hero + 0x27C)) >> 8;
    dz = (*(int *)(enemy + 0x284) - *(int *)(hero + 0x284)) >> 8;
    dy = *(int *)(enemy + 0x2DC) - *(int *)(hero + 0x2DC);
    if (dx * dx + dz * dz > 280 * 280 || dy > 0xCF || dy < -0xCF)
        return;
    switch (*(BYTE *)(enemy + 0x38A)) {
    case 6: blow = 0x23; break;
    case 7: blow = 0x24; break;
    case 8: blow = 0x25; break;
    case 13: case 14: blow = 0x26; break;
    default: blow = 0x22;
    }
    node = *(BYTE **)(enemy + 0x274);                 /* the enemy's striking part: the hit point */
    if (node && *(int **)(node + 0x3C)) {
        memcpy(sph, *(int **)(node + 0x3C), sizeof sph);
        pt[0] = (SHORT)sph[0]; pt[1] = (SHORT)sph[1]; pt[2] = (SHORT)sph[2]; pt[3] = 0;
    }
    touch_call(pt, hero, enemy, sph, blow);
    *(DWORD *)(enemy + 0x2C8) &= 0xF7FFFFF9;
    {
        static int logged;
        if (logged < 6) {
            logged++;
            ncp_log("manche_tube: an enemy (type %d) hits the sphere-less hero (blow 0x%X, %d units)",
                    *(BYTE *)(enemy + 0x388), blow, (int)sqrt((double)(dx * dx + dz * dz)));
        }
    }
}

static int apply_manche_tube(HMODULE exe)
{
    (void)exe;
    if (NC10_level_table[MANCHE_ENTRY * 12] != 1 || *(DWORD *)(ULONG_PTR)MANCHE_NAME_AT < 0x400000) {
        ncp_log("  the level table is not what the patch expects: not changed");
        return 0;
    }
    if (!on_title_end(manche_main_menu) ||
        !call_to(0x426422, 0x426450, (void *)(ULONG_PTR)manche_load_level) ||
        !call_to(0x43FD96, 0x43FAF0, (void *)(ULONG_PTR)monster_throw) ||
        !call_to(0x43FC4A, 0x415C10, (void *)(ULONG_PTR)enemy_blow))
        return 0;
    g_manche_hooked = 1;
    /* test aid: [game] manche_tube=2 arms it once at start (the menu row is the player's way) */
    g_manche_armed = GetPrivateProfileIntA("game", "manche_tube", 0, ncp_ini) == 2;
    /* prototype (docs/EXTRA_CHARACTERS.md): [game] manche_hero=1 plays it as MAP23, the same level
       with the hero made a creature by tools/port/manche_tube.py --hero crowley */
    if (GetPrivateProfileIntA("game", "manche_hero", 0, ncp_ini) == 1) {
        if (manche_hero_built())
            g_manche_map = MANCHE_MAP + 1;
        ncp_log("  manche tube: prototype hero %s ([game] manche_hero=1)", g_manche_map != MANCHE_MAP ?
                "on: map 23" : "asked for, but MAP11\\MAP23.001 is not built (--hero crowley)");
    }
    ncp_log("  manche tube (recreated, port content): %s", manche_ready() ? "built; Port Options page 4 "
            "starts a new game there" : "not built yet (python -I tools/port/manche_tube.py)");
    return 1;
}

/* ------------------------------------------------------------------ combo_hints (Japan, N64) */

/* PS1 Japan's and the N64's "View Combos" (docs/engine/options.md 3.3): the once-per-level combo
   hint box. The PC, as PS1 Europe and USA, shows it on Easy only: set_menu_combo (0x4381F0)
   returns when game_pref word 1 has any bit of 0x0B021000, and 0x08000000 is Hard; the others are
   the cheats Disable Combos and Play Monster and the level-end flag. In Japan and on the N64 the
   View Combos option replaced the difficulty test. [game] combo_hints chooses:
     0  Easy only (the PC and PS1 Europe / USA; the default),
     1  On: either difficulty (Japan and the N64 with View Combos On),
     2  Off: never (Japan and the N64 with View Combos Off).
   The 11 bytes "test eax, 0B021000h / jne 0x43832A" at 0x43821E get the mask without Hard (1) or
   an unconditional jmp (2). Port Options switches it at once. */
static const BYTE g_hints_bytes[3][11] = {
    {0xA9, 0x00, 0x10, 0x02, 0x0B, 0x0F, 0x85, 0x01, 0x01, 0x00, 0x00},   /* Easy (original) */
    {0xA9, 0x00, 0x10, 0x02, 0x03, 0x0F, 0x85, 0x01, 0x01, 0x00, 0x00},   /* On: no Hard bit */
    {0xA9, 0x00, 0x10, 0x02, 0x0B, 0xE9, 0x02, 0x01, 0x00, 0x00, 0x90}};  /* Off: jmp */
static int g_hints_mode;           /* what the bytes hold now */
static int g_hints_hooked;

static int combo_hints_set(int mode)
{
    if (mode < 0 || mode > 2)
        mode = 0;
    if (mode == g_hints_mode)
        return 1;
    if (!patch_raw(0x43821E, g_hints_bytes[g_hints_mode], g_hints_bytes[mode], 11))
        return 0;
    g_hints_mode = mode;
    return 1;
}

static const char *combo_hints_name(int mode)
{
    return mode == 1 ? "On" : mode == 2 ? "Off" : "Easy";
}

static int apply_combo_hints(HMODULE exe)
{
    (void)exe;
    if (memcmp((const void *)(ULONG_PTR)0x43821E, g_hints_bytes[0], 11)) {
        ncp_log("  set_menu_combo's test is not what the patch expects: not changed");
        return 0;
    }
    g_hints_hooked = 1;
    if (!combo_hints_set((int)GetPrivateProfileIntA("game", "combo_hints", 0, ncp_ini)))
        return 0;
    ncp_log("  combo hints: %s ([game] combo_hints=%d)", combo_hints_name(g_hints_mode),
            g_hints_mode);
    return 1;
}

/* ------------------------------------------------------------------ subtitles (Phase 6) */

/* The PC's movie library can show subtitles (docs/formats/videos.md "Unused or dead"): LS_PlayMovie
   (0x45C840, fastcall: ecx the movie's path, edx a subtitle file's name, three stack values) hands
   the name to InitDcompress, which reads it with ReadAndInitSBT and draws the lines with the
   engine's own font under the picture (ShowSBT). The game's only call, in BN_PlayMovie (0x449F87),
   passes no name (xor edx, edx at 0x449F78). This patch goes through that call and passes
   SUBTITLE\<movie>.TXT from the game folder when that file exists; with no file nothing changes.
   The file is plain text, one line per subtitle (format read from ReadAndInitSBT, CONFIRMED in
   code): "MM:SS:FF MM:SS:FF {text}", start and end, FF in 30ths of a second (the movies run at
   15 pictures a second, so the time is counted in pictures: (MM*60+SS)*15 + FF/2).
   No subtitle files come with the port: the PC movies seem to hold no speech (HYPOTHESIS). */
static int g_sub_on;
static volatile LONG g_sub_picture;

static BOOL __fastcall sub_PlayMovie(const char *path, const char *sbt, int a, int b, int c)
{
    static char name[MAX_PATH];
    char file[MAX_PATH];
    const char *base = path, *s;
    char stem[32];
    int i;

    for (s = path; *s; s++)
        if (*s == '\\' || *s == '/' || *s == '>' || *s == ':')
            base = s + 1;
    for (i = 0; base[i] && base[i] != '.' && i < (int)sizeof stem - 1; i++)
        stem[i] = base[i];
    stem[i] = 0;
    {
        char *slash;
        if (!GetModuleFileNameA(NULL, file, MAX_PATH) || !(slash = strrchr(file, '\\')))
            file[0] = 0, slash = file - 1;
        snprintf(slash + 1, sizeof file - (size_t)(slash + 1 - file), "SUBTITLE\\%s.TXT", stem);
    }
    if (!sbt && g_sub_on && GetFileAttributesA(file) != INVALID_FILE_ATTRIBUTES) {
        snprintf(name, sizeof name, "\\SUBTITLE\\%s.TXT", stem);
        sbt = name;
        ncp_log("subtitles: movie %s with %s", path, sbt);
    } else
        ncp_log("subtitles: movie %s, no subtitle file (%s)", path, file);
    g_sub_picture = -1;
    return ((BOOL(__fastcall *)(const char *, const char *, int, int, int))(ULONG_PTR)0x45C840)(
        path, sbt, a, b, c);
}

/* The engine's own drawing (DrawSBT_32K) writes the font's bytes as 16-bit pixels: letters 0xFF
   become white, the cell's 0xE0 becomes yellow (0xFFE0), at the font's 8-pixel size, straight onto
   the screen after the picture (run "sub 3": readable, white on yellow boxes). Drawn on the screen
   after every picture (run "sub 4") the line was missing from about one shown frame in eight,
   because LS_StretchBitMove's copy to the screen is what shows the frame. So the line is drawn
   into the 320 x 240 picture just before that copy (CP_UnCompact's call at 0x4774C1), which
   doubles it with the picture: white with a black outline, no box, broken into at most three
   lines of 38 letters, near the bottom. ShowSBT (0x45BC10, fastcall: the picture number, called
   after each picture) now only notes the number; the copy uses the next one.
   A bitmap (CONFIRMED in code): +0 bytes a row, +4 width, +8 height, +0xC the pixels (16 bits,
   RGB565), locked with LS_LockBmap 0x456300 / LS_UnlockBmap 0x456370 (counted). The font:
   [0x94443C] (+8 width, +0xC height, +0x18 first letter, +0x1C letters), its pixels
   [0x944BC8]+0xC, each letter's offset in the table at 0x944480. The lines: 16 bytes each from
   0x943420 (start, end, length, text), the count at 0x944980. */
#define SUB_COLS 38

static void sub_glyph(BYTE *pix, int pitch, int bw, int bh, int x, int y, const signed char *g,
                      int w, int h, WORD colour, int grow)
{
    int gx, gy, dx, dy;

    for (gy = 0; gy < h; gy++)
        for (gx = 0; gx < w; gx++) {
            if (g[gy * w + gx] != -1)
                continue;
            for (dy = -grow; dy <= grow; dy++)
                for (dx = -grow; dx <= grow; dx++) {
                    int px = x + gx + dx, py = y + gy + dy;
                    if (px >= 0 && px < bw && py >= 0 && py < bh)
                        *(WORD *)(pix + py * pitch + px * 2) = colour;
                }
        }
}

static void sub_draw(BYTE *bmap, const char *text)
{
    BYTE *fbmap = *(BYTE **)(ULONG_PTR)0x944BC8, *font = *(BYTE **)(ULONG_PTR)0x94443C;
    const DWORD *offset = (const DWORD *)(ULONG_PTR)0x944480;
    int starts[3], lens[3], lines = 0, pos = 0, len = (int)strlen(text), w, h, first, count, l, pass;

    if (!bmap || !fbmap || !font)
        return;
    w = *(int *)(font + 8);
    h = *(int *)(font + 0xC);
    first = font[0x18];
    count = font[0x1C];
    if (w <= 0 || w > 16 || h <= 0 || h > 16)
        return;
    while (pos < len && lines < 3) {                         /* break at spaces, 38 letters */
        int end = pos + SUB_COLS, cut;
        while (text[pos] == ' ')
            pos++;
        if (end >= len)
            cut = len;
        else {
            for (cut = end; cut > pos && text[cut] != ' '; cut--)
                ;
            if (cut == pos)
                cut = end;
        }
        starts[lines] = pos;
        lens[lines++] = cut - pos;
        pos = cut;
    }
    ((void(__fastcall *)(void *))(ULONG_PTR)0x456300)(bmap);      /* LS_LockBmap */
    ((void(__fastcall *)(void *))(ULONG_PTR)0x456300)(fbmap);
    {
        BYTE *pix = *(BYTE **)(bmap + 0xC);
        const signed char *fpix = *(const signed char **)(fbmap + 0xC);
        int pitch = *(int *)bmap, bw = *(int *)(bmap + 4), bh = *(int *)(bmap + 8);
        for (pass = 0; pass < 2 && pix && fpix && pitch >= bw * 2 && bw > 0 && bh > 0; pass++)
            for (l = 0; l < lines; l++) {
                int i, y = bh - 5 - (lines - l) * (h + 2);
                int x = (bw - lens[l] * w) / 2;
                for (i = 0; i < lens[l]; i++, x += w) {
                    int c = (BYTE)text[starts[l] + i] - first;
                    if (text[starts[l] + i] == ' ' || c < 0 || c >= count)
                        continue;
                    sub_glyph(pix, pitch, bw, bh, x, y, fpix + offset[c], w, h,
                              pass ? 0xFFFF : 0x0000, pass ? 0 : 1);
                }
            }
    }
    ((void(__fastcall *)(void *))(ULONG_PTR)0x456370)(fbmap);      /* LS_UnlockBmap */
    ((void(__fastcall *)(void *))(ULONG_PTR)0x456370)(bmap);
}

static void __fastcall sub_ShowSBT(int picture)
{
    g_sub_picture = picture;
}

static void __fastcall sub_stretch(BYTE *from, void *var, int *rect, int *dest, int flag)
{
    if (*(volatile int *)(ULONG_PTR)0x9449C8) {                     /* IsSBT: this movie has a file */
        const int *line = (const int *)(ULONG_PTR)0x943420;
        int n = *(volatile int *)(ULONG_PTR)0x944980, i, picture = g_sub_picture + 1;
        for (i = 0; i < n && i < 256; i++)
            if (line[4 * i] <= picture && picture < line[4 * i + 1]) {
                sub_draw(from, (const char *)(ULONG_PTR)line[4 * i + 3]);
                break;
            }
    }
    ((void(__fastcall *)(BYTE *, void *, int *, int *, int))(ULONG_PTR)0x46C930)(from, var, rect,
                                                                               dest, flag);
}

static int apply_subtitles(HMODULE exe)
{
    static const BYTE show[9] = {0x56, 0x8B, 0xF1, 0x8B, 0x0D, 0x88, 0x48, 0x94, 0x00};
    (void)exe;
    if (!patch_jump(0x45BC10, show, 9, (void *)(ULONG_PTR)sub_ShowSBT) ||
        !call_to(0x4774C1, 0x46C930, (void *)(ULONG_PTR)sub_stretch))
        return 0;
    g_sub_on = GetPrivateProfileIntA("access", "subtitles", 1, ncp_ini) != 0;
    if (!call_to(0x449F87, 0x45C840, (void *)(ULONG_PTR)sub_PlayMovie))
        return 0;
    ncp_log("  movies show SUBTITLE\\<movie>.TXT when it exists ([access] subtitles=%d)", g_sub_on);
    return 1;
}

/* ------------------------------------------------------------------ shake (Phase 6, accessibility) */

/* [access] shake: how much the camera shakes in an earthquake (GT_SetCameraQuake sets bit 0x20 of
   0x92720C). BuildQuakeCam (0x446970) adds QuakeCam's offset to the camera's height and, outside
   the top-down view, its angle; QuakeCam (0x4469D0) also ends the quake when its time is over,
   so it still runs and only its result is scaled: 100 full (as released), 25 low, 0 off. */
static int g_shake = 100;

static int __fastcall shake_QuakeCam(int cam, int amount)
{
    int r = ((int(__fastcall *)(int, int))(ULONG_PTR)0x4469D0)(cam, amount);
    return r * g_shake / 100;
}

static int apply_shake(HMODULE exe)
{
    (void)exe;
    g_shake = (int)GetPrivateProfileIntA("access", "shake", 100, ncp_ini);
    if (g_shake < 0) g_shake = 0;
    if (g_shake > 100) g_shake = 100;
    if (!call_to(0x446995, 0x4469D0, (void *)(ULONG_PTR)shake_QuakeCam) ||
        !call_to(0x4469BC, 0x4469D0, (void *)(ULONG_PTR)shake_QuakeCam))
        return 0;
    ncp_log("  earthquake camera shake at %d %% ([access] shake)", g_shake);
    return 1;
}

/* ------------------------------------------------------- records (Phase 6 task 7) */

/* Statistics, achievements and an extras gallery. Nothing of this is in the 1997 game; the
   port keeps it in records.ini, in the saves folder of saves_per_user (the game folder when that
   patch is off), and shows it on three menus no menu leads to (docs/engine/menus.md 7):
   menu 23 (the second password screen) becomes "Extras", reached from the title menu's empty
   row 7 (under Options); from it menu 22 (the first password screen) shows the records and
   menu 14 (the pickup help) the achievements. Each gets nine rows of the port's own. No code of
   the game tests these menu numbers (CONFIRMED in code for 22, 23 and 14: no comparison with
   them in the decompiled program).
   What is counted, all outside the attract demos:
   * play time: in a level, not paused, from the performance counter, frame by frame (frames
     longer than 0.2 s count 0.2 s); saved every 10 s of play and when a menu opens;
   * creatures killed: the hero's display routine (set_hero_disp) checks the level's end once a
     frame (GT_GameFinish, called at 0x43EFE1); the port's step after it looks at the level's 40
     character slots (0x8EA670) with the test GT_GameFinish_Monsters uses (flags +0x2C8 bit
     0x12080000, not +0x2D0 bit 0x2000, not +0x2C8 bit 0x20000000, kind +0x388 not 6): a slot
     that turns killed counts one;
   * deaths: the hero's health (+0x35A) going from above 0 to 0 or below;
   * a hit: the health falling by 32 or more in one frame (the adrenaline drain takes 4);
   * a finished level: the level-end screen opening, menu 6 (GT_GameFinish) or 36 (the boss
     levels, set_end_boss); with it the creatures-killed percentage of GT_GameFinish_Monsters
     (0x425830), the difficulty (game_pref word 1 bit 0x08000000: Hard) and the assist mode;
   * a finished game: PSX_main playing the ending film (end.crh, 0x444F5A) for a finished game;
   * films seen: the intro (0x444F45), the ending and the game-over film (0x444F6F).
   An achievement unlocked during a level is named on its level-end screen (the empty row 5 of
   menus 6 and 36) and in ncport.log.
   The film gallery plays a film the way the title menu's countdown does: the port sets the
   "film to play" value PSX_main reads (game_pref+0x24: 1 intro, 3 ending, 4 game over) when the
   title menu ends, after starting the menu's fade-out (game_pref word 1 bit 0x2000000, fade
   counter 0x8F09CC = 30, as set_main_menu does at 0x427489). PSX_main then plays the film and
   comes back to the title. The ending and the game-over film are offered once seen. */
#define REC_MENU_NOW      (*(volatile LONG *)(ULONG_PTR)0x4D0BE8)
#define REC_RECORD(n)     ((BYTE *)(ULONG_PTR)(0x4BDC98 + 12 * (n)))
#define REC_TITLE_ROW7    (0x4BBB38 + 7 * MENU_ENTRY)   /* menu 10, row 7: empty */
#define REC_END6_ROW5     (0x4BB970 + 5 * MENU_ENTRY)   /* level end (6), row 5: empty */
#define REC_END36_ROW5    (0x4BCEB8 + 5 * MENU_ENTRY)   /* boss level end (36), row 5: empty */
#define REC_EMPTY         0x4D0A44
#define REC_BACK_MAIN     0x4BFD60                      /* "ESC = Back To Main Menu" */
#define REC_BACK_PREV     0x4BFE80                      /* "ESC = Previous" */
#define REC_EXTRAS        23
#define REC_RECORDS       22
#define REC_ACH           14
#define REC_SLOTS         g_char_table                          /* the creature slots (Phase 8: may be moved) */
#define REC_ACHS          10
#define REC_KEY_CONFIRM   0x10
#define REC_KEY_RIGHT     0x40
#define REC_KEY_LEFT      0x80
static int menu_hook_install(void);
static void menu_row_set(DWORD at, DWORD text, DWORD flags, SHORT target);

static int g_rec_on;
static int g_rec_loaded;
static WCHAR g_rec_file[MAX_PATH];
static struct {
    DWORD play_ms_hi, play_s;       /* play time: whole seconds (play_ms_hi: the rest, in ms) */
    DWORD kills, deaths, levels, level_mask, games, flawless, sweeps, hard, ach, films;
} g_rec;
static const char *const g_rec_keys[] = {"play_rest_ms", "play_seconds", "kills", "deaths",
    "levels", "level_mask", "games", "flawless", "sweeps", "hard_no_assist", "achievements", "films"};
static const struct { const char *name, *line1, *line2; } g_ach_info[REC_ACHS] = {
    {"First Blood", "Kill a creature.", ""},
    {"Monster Hunter", "Kill 100 creatures.", ""},
    {"Scourge Of The Night", "Kill 500 creatures.", ""},
    {"First Light", "Finish a level.", ""},
    {"Halfway Through", "Finish 10 different levels.", ""},
    {"Dawn Breaks", "Finish the game.", ""},
    {"Untouched", "Finish a level without", "a single hit."},
    {"Clean Sweep", "Finish a level with every", "creature in it killed."},
    {"Hard As Nails", "Finish a level on Hard", "with the assist mode off."},
    {"Night Owl", "Play for two hours.", ""}};
/* per level */
static BYTE *g_rec_slot[127];
static BYTE g_rec_dead[127];
static SHORT g_rec_health;
static int g_rec_hit, g_rec_done, g_rec_in_level;
static DWORD g_rec_new;               /* achievements unlocked since the level started */
static LARGE_INTEGER g_rec_last, g_rec_freq;
static DWORD g_rec_unsaved_ms;
/* the pages */
static DWORD g_rec_ext_list[9 * MENU_ENTRY / 4], g_rec_rec_list[9 * MENU_ENTRY / 4],
    g_rec_ach_list[9 * MENU_ENTRY / 4];
static char g_rec_title_row[] = "Extras", g_rec_ext_title[] = "Extras",
    g_rec_rec_title[] = "Records", g_rec_records_link[] = "Records",
    g_rec_ach_link[] = "Achievements",
    /* the brief (Phase 5): recreated content is marked in an in-game extras screen */
    /* the (New) features are marked on their Port Options rows */
    g_rec_new_text[3][24] = {"Recreated Content :", "Manche Tube Level", "Crowley As Hero"};
static char g_rec_film_text[40], g_rec_text[6][40], g_rec_ach_title[40], g_rec_ach_text[4][40],
    g_rec_note[48];
static int g_rec_film = 1;            /* the film chosen: 1 intro, 3 ending, 4 game over */
static int g_rec_film_req;            /* asked for: played when the title menu ends */
static int g_rec_ach_shown;

static void rec_path(void)
{
    WCHAR game[MAX_PATH], save[MAX_PATH], *slash;
    char probe[MAX_PATH];

    if (g_rec_file[0])
        return;
    if (!MultiByteToWideChar(CP_ACP, 0, ncp_ini, -1, game, MAX_PATH))
        return;
    slash = wcsrchr(game, L'\\');
    if (!slash)
        return;
    slash[1] = 0;                                     /* the game folder, with its backslash */
    /* the saves folder: where the game's first save would go (saves_per_user) */
    lstrcpynA(probe, ncp_ini, MAX_PATH - 16);
    if (strrchr(probe, '\\'))
        strcpy(strrchr(probe, '\\') + 1, "NIGHTMARE.0");
    if (ncp_saves_map(probe, save, MAX_PATH) && (slash = wcsrchr(save, L'\\')) != NULL) {
        slash[1] = 0;
        lstrcpynW(game, save, MAX_PATH);
    }
    if (wcslen(game) + 12 < MAX_PATH) {
        wcscpy(g_rec_file, game);
        wcscat(g_rec_file, L"records.ini");
    }
}

static void rec_load(void)
{
    DWORD *v = (DWORD *)&g_rec;
    WCHAR key[32];
    int i;

    if (g_rec_loaded)
        return;
    g_rec_loaded = 1;
    rec_path();
    for (i = 0; i < (int)(sizeof g_rec_keys / sizeof g_rec_keys[0]); i++) {
        MultiByteToWideChar(CP_ACP, 0, g_rec_keys[i], -1, key, 32);
        v[i] = g_rec_file[0] ? (DWORD)GetPrivateProfileIntW(L"records", key, 0, g_rec_file) : 0;
    }
    g_rec.films |= 1;                                 /* the intro is always offered */
    ncp_log("records: %ls: %lu s played, %lu killed, %lu deaths, %lu levels, %lu games, "
            "achievements 0x%03lX", g_rec_file[0] ? g_rec_file : L"(no file)", g_rec.play_s,
            g_rec.kills, g_rec.deaths, g_rec.levels, g_rec.games, g_rec.ach);
}

/* records.ini in one write: the whole [records] section built here, written to records.tmp and
   moved over records.ini, so a game closed mid-write keeps the old file. It used to be 13
   WritePrivateProfileString calls, each reading and rewriting the file: about 20 ms on the game's
   thread every 10 s, which made frames late (runs "r11 y", "r11 y base"). The 10-second save of
   the play time goes to a worker thread; the others (a death, a level, an achievement) are written
   at once. */
typedef struct { LONG seq; int len; char text[600]; } REC_JOB;
static CRITICAL_SECTION g_rec_cs;
static LONG g_rec_cs_ready, g_rec_seq, g_rec_written;

static void rec_write(REC_JOB *j)
{
    WCHAR tmp[MAX_PATH];
    HANDLE f;
    DWORD wr = 0;
    int ok = 0;
    EnterCriticalSection(&g_rec_cs);
    if (j->seq > g_rec_written && wcslen(g_rec_file) + 1 < MAX_PATH) {   /* never an older one over a newer */
        wcscpy(tmp, g_rec_file);
        wcscpy(wcsrchr(tmp, L'.'), L".tmp");
        f = CreateFileW(tmp, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (f != INVALID_HANDLE_VALUE) {
            ok = WriteFile(f, j->text, (DWORD)j->len, &wr, NULL) && wr == (DWORD)j->len;
            CloseHandle(f);
            ok = ok && MoveFileExW(tmp, g_rec_file, MOVEFILE_REPLACE_EXISTING);
            if (!ok)
                DeleteFileW(tmp);
        }
        if (ok)
            g_rec_written = j->seq;
        else
            ncp_log("records: %ls could not be written (error %lu)", g_rec_file, GetLastError());
    }
    LeaveCriticalSection(&g_rec_cs);
}

static DWORD WINAPI rec_worker(LPVOID p)
{
    rec_write((REC_JOB *)p);
    HeapFree(GetProcessHeap(), 0, p);
    return 0;
}

static void rec_save_how(int later)
{
    const DWORD *v = (const DWORD *)&g_rec;
    REC_JOB *j;
    int i;

    if (!g_rec_file[0])
        return;
    if (InterlockedCompareExchange(&g_rec_cs_ready, 1, 0) == 0)
        InitializeCriticalSection(&g_rec_cs);       /* the game's thread only: no race */
    j = (REC_JOB *)HeapAlloc(GetProcessHeap(), 0, sizeof *j);
    if (!j)
        return;
    j->len = wsprintfA(j->text, "[records]\r\n");
    for (i = 0; i < (int)(sizeof g_rec_keys / sizeof g_rec_keys[0]); i++)
        j->len += wsprintfA(j->text + j->len, "%s=%lu\r\n", g_rec_keys[i], v[i]);
    j->seq = InterlockedIncrement(&g_rec_seq);
    g_rec_unsaved_ms = 0;
    if (later && QueueUserWorkItem(rec_worker, j, WT_EXECUTEDEFAULT))
        return;
    rec_write(j);
    HeapFree(GetProcessHeap(), 0, j);
}

static void rec_save(void)
{
    rec_save_how(0);
}

static int rec_count_bits(DWORD m)
{
    int n = 0;
    for (; m; m &= m - 1)
        n++;
    return n;
}

/* The achievements the records now earn; the new ones are logged and noted. */
static void rec_check(void)
{
    DWORD now = 0, fresh;
    int i;

    if (g_rec.kills >= 1) now |= 1u << 0;
    if (g_rec.kills >= 100) now |= 1u << 1;
    if (g_rec.kills >= 500) now |= 1u << 2;
    if (g_rec.levels >= 1) now |= 1u << 3;
    if (rec_count_bits(g_rec.level_mask) >= 10) now |= 1u << 4;
    if (g_rec.games >= 1) now |= 1u << 5;
    if (g_rec.flawless >= 1) now |= 1u << 6;
    if (g_rec.sweeps >= 1) now |= 1u << 7;
    if (g_rec.hard >= 1) now |= 1u << 8;
    if (g_rec.play_s >= 2 * 3600) now |= 1u << 9;
    fresh = now & ~g_rec.ach;
    if (!fresh)
        return;
    g_rec.ach |= fresh;
    g_rec_new |= fresh;
    for (i = 0; i < REC_ACHS; i++)
        if (fresh & (1u << i))
            ncp_log("records: achievement unlocked: %s (%s%s%s)", g_ach_info[i].name,
                    g_ach_info[i].line1, g_ach_info[i].line2[0] ? " " : "", g_ach_info[i].line2);
    rec_save();
}

/* The level-end screen opened (menu 6 or 36): once a level. */
static void rec_level_end(void)
{
    DWORD *pref = NC10_game_pref;
    int pct, i, shown = 0;
    SHORT lvl = NC10_level;

    if (g_rec_done || !g_rec_in_level || !pref || (pref[0] & 0x30))
        return;
    g_rec_done = 1;
    pct = ((int(*)(void))(ULONG_PTR)0x425830)();      /* GT_GameFinish_Monsters */
    g_rec.levels++;
    if (lvl >= 0 && lvl < 32)
        g_rec.level_mask |= 1u << lvl;
    if (!g_rec_hit)
        g_rec.flawless++;
    if (pct >= 100)
        g_rec.sweeps++;
    if ((pref[1] & 0x08000000) && !g_assist)
        g_rec.hard++;
    ncp_log("records: level %d finished: %d %% of the creatures killed, %s, %s%s", lvl, pct,
            g_rec_hit ? "hit" : "never hit", pref[1] & 0x08000000 ? "Hard" : "Easy",
            g_assist ? ", assist mode on" : "");
    rec_check();
    rec_save();
    /* the level-end screen names what this level unlocked (the first one, and how many more) */
    for (i = 0; i < REC_ACHS; i++)
        if (g_rec_new & (1u << i)) {
            if (!shown)
                snprintf(g_rec_note, sizeof g_rec_note, "Achievement : %s", g_ach_info[i].name);
            shown++;
        }
    if (shown > 1) {
        size_t n = strlen(g_rec_note);
        snprintf(g_rec_note + n, sizeof g_rec_note - n, " +%d", shown - 1);
    }
    if (shown) {
        menu_row_set(REC_END6_ROW5, (DWORD)(ULONG_PTR)g_rec_note, 0x20000000, 0);
        menu_row_set(REC_END36_ROW5, (DWORD)(ULONG_PTR)g_rec_note, 0x20000000, 0);
    }
}

static void rec_level_start(void)
{
    DWORD *pref = NC10_game_pref;
    BYTE *hero = NC10_hero;
    int i;

    rec_load();
    menu_row_set(REC_END6_ROW5, REC_EMPTY, 0, 0);
    menu_row_set(REC_END36_ROW5, REC_EMPTY, 0, 0);
    g_rec_in_level = pref && !(pref[0] & 0x30) && hero && *(volatile SHORT *)(hero + 0x35A) > 0;
    g_rec_hit = g_rec_done = 0;
    g_rec_new = 0;
    g_rec_health = hero ? *(volatile SHORT *)(hero + 0x35A) : 0;
    for (i = 0; i < NCP_CREATURES; i++) {
        g_rec_slot[i] = REC_SLOTS[i];
        g_rec_dead[i] = 1;                            /* a slot counts once seen alive */
    }
    g_rec_last.QuadPart = 0;
}

static int rec_killed(const BYTE *p)
{
    DWORD f = *(const DWORD *)(p + 0x2C8);
    return p != g_comp && p != g_comp_prev && !(*(const DWORD *)(p + 0x2D0) & 0x2000) && !(f & 0x20000000) && !(f & 1) &&
           p[0x388] != 6 && (f & 0x12080000);
}

/* Once a play frame, after GT_GameFinish (on_play_frame). */
static void rec_game_finish(BYTE *hero)
{
    LARGE_INTEGER now;
    SHORT health;
    int i;

    if (!g_rec_in_level || hero != NC10_hero)
        return;
    if (REC_MENU_NOW == 6 || REC_MENU_NOW == 36) {
        rec_level_end();
        return;
    }
    if (REC_MENU_NOW != 0) {
        if (g_rec_unsaved_ms)                         /* paused: what was played is saved */
            rec_save();
        g_rec_last.QuadPart = 0;
        return;
    }
    QueryPerformanceCounter(&now);
    if (g_rec_last.QuadPart) {
        LONGLONG ms = (now.QuadPart - g_rec_last.QuadPart) * 1000 / g_rec_freq.QuadPart;
        if (ms > 200)
            ms = 200;
        if (ms > 0) {
            g_rec.play_ms_hi += (DWORD)ms;
            g_rec_unsaved_ms += (DWORD)ms;
            g_rec.play_s += g_rec.play_ms_hi / 1000;
            g_rec.play_ms_hi %= 1000;
        }
    }
    g_rec_last = now;
    health = *(volatile SHORT *)(hero + 0x35A);
    if (g_rec_health > 0 && health <= 0) {
        g_rec.deaths++;
        ncp_log("records: the hero died (%lu deaths in all)", g_rec.deaths);
        rec_save();
    }
    if (health <= g_rec_health - 32)
        g_rec_hit = 1;
    g_rec_health = health;
    for (i = 0; i < NCP_CREATURES; i++) {
        BYTE *p = REC_SLOTS[i];
        int dead;
        if (!p) {
            g_rec_slot[i] = NULL;
            continue;
        }
        dead = rec_killed(p);
        if (p == g_rec_slot[i] && dead && !g_rec_dead[i]) {
            g_rec.kills++;
            ncp_log("records: a creature was killed (slot %d; %lu in all)", i, g_rec.kills);
        }
        g_rec_slot[i] = p;
        g_rec_dead[i] = (BYTE)dead;
    }
    rec_check();
    if (g_rec_unsaved_ms >= 10000) {                 /* a game closed mid-level loses at most 10 s */
        rec_save_how(1);
        ncp_log("records: %lu s played in all (saved)", g_rec.play_s);
    }
}

/* PSX_main's films: BN_PlayMovie (fastcall, ecx = the name) at 0x444F45, 0x444F5A, 0x444F6F. */
static int rec_film(char *name, int bit, const char *what)
{
    int from_gallery = g_rec_film_req == -1;

    rec_load();
    g_rec_film_req = 0;
    if (!(g_rec.films & bit)) {
        g_rec.films |= bit;
        ncp_log("records: the %s film is now in the Extras", what);
    }
    if (bit == 2 && !from_gallery) {
        g_rec.games++;
        ncp_log("records: the game was finished (%lu times in all)", g_rec.games);
        rec_check();
    }
    rec_save();
    return ((int(__fastcall *)(char *))(ULONG_PTR)0x449ED0)(name);
}
static int __fastcall rec_film_intro(char *name) { return rec_film(name, 1, "intro"); }
static int __fastcall rec_film_end(char *name) { return rec_film(name, 2, "ending"); }
static int __fastcall rec_film_over(char *name) { return rec_film(name, 4, "game-over"); }

/* set_main_menu has returned: a film asked for in the Extras is played by PSX_main next. */
static int rec_title_end(int lvl)
{
    DWORD *pref = NC10_game_pref;

    rec_load();
    if (g_rec_film_req > 0 && pref) {
        pref[0x24 / 4] = (DWORD)g_rec_film_req;
        ncp_log("records: the Extras play film %d (1 intro, 3 ending, 4 game over)", g_rec_film_req);
        g_rec_film_req = -1;                          /* the film's hook knows it is the gallery's */
    }
    rec_save();
    return lvl;
}

static void rec_texts(void)
{
    static const char *const film_name[5] = {"", "Intro", "", "Ending", "Game Over"};
    int n = rec_count_bits(g_rec.ach), a = g_rec_ach_shown;
    DWORD s = g_rec.play_s;

    snprintf(g_rec_film_text, sizeof g_rec_film_text, "Film : %s", film_name[g_rec_film]);
    snprintf(g_rec_text[0], 40, "Play Time : %lu h %02lu min", s / 3600, s / 60 % 60);
    snprintf(g_rec_text[1], 40, "Creatures Killed : %lu", g_rec.kills);
    snprintf(g_rec_text[2], 40, "Levels Finished : %lu", g_rec.levels);
    snprintf(g_rec_text[3], 40, "Deaths : %lu", g_rec.deaths);
    snprintf(g_rec_text[4], 40, "Games Finished : %lu", g_rec.games);
    snprintf(g_rec_text[5], 40, "Achievements : %d / %d", n, REC_ACHS);
    snprintf(g_rec_ach_title, 40, "Achievements %d / %d", n, REC_ACHS);
    snprintf(g_rec_ach_text[0], 40, "%d : %s", a + 1, g_ach_info[a].name);
    snprintf(g_rec_ach_text[1], 40, "%s", g_rec.ach & (1u << a) ? "Unlocked" : "Locked");
    snprintf(g_rec_ach_text[2], 40, "%s", g_ach_info[a].line1);
    snprintf(g_rec_ach_text[3], 40, "%s", g_ach_info[a].line2[0] ? g_ach_info[a].line2 : " ");
}

static int rec_next_film(int film, int step)
{
    static const int order[3] = {1, 3, 4};
    int i, k = 0;

    for (i = 0; i < 3; i++)
        if (order[i] == film)
            k = i;
    for (i = 0; i < 3; i++) {
        k = (k + (step > 0 ? 1 : 2)) % 3;
        if (g_rec.films & (order[k] == 1 ? 1 : order[k] == 3 ? 2 : 4))
            return order[k];
    }
    return 1;
}

/* After build_menu_action (menu_action_hook). */
static void rec_after_action(LONG before, unsigned keys)
{
    LONG now = REC_MENU_NOW;
    SHORT row;

    if (now == 6 || now == 36) {
        rec_level_end();
        return;
    }
    if (now != REC_EXTRAS && now != REC_RECORDS && now != REC_ACH)
        return;
    rec_load();
    if (before != now) {
        rec_texts();
        return;
    }
    row = *(SHORT *)(REC_RECORD(now) + 10);
    if (now == REC_EXTRAS && row == 2) {
        if (keys & (REC_KEY_LEFT | REC_KEY_RIGHT))
            g_rec_film = rec_next_film(g_rec_film, keys & REC_KEY_LEFT ? -1 : 1);
        else if ((keys & REC_KEY_CONFIRM) && g_in_title && !g_rec_film_req && NC10_game_pref &&
                 !(NC10_game_pref[1] & 0x2000000)) {
            g_rec_film_req = g_rec_film;
            NC10_game_pref[1] |= 0x2000000;            /* the title menu's fade-out */
            *(volatile SHORT *)(ULONG_PTR)0x8F09CC = 0x1E;
            ncp_log("records: film %d asked for: the title menu fades out", g_rec_film);
        }
    }
    if (now == REC_ACH && (keys & (REC_KEY_LEFT | REC_KEY_RIGHT | REC_KEY_CONFIRM)))
        g_rec_ach_shown = (g_rec_ach_shown + (keys & REC_KEY_LEFT ? REC_ACHS - 1 : 1)) % REC_ACHS;
    rec_texts();
}

static void rec_page(DWORD *list, int menu, const char *title, SHORT back, SHORT back_target)
{
    DWORD at = (DWORD)(ULONG_PTR)list;
    BYTE *rec = REC_RECORD(menu);
    int i;

    menu_row_set(at, (DWORD)(ULONG_PTR)title, 0x20000000, 0);
    for (i = 1; i < 8; i++)
        menu_row_set(at + i * MENU_ENTRY, REC_EMPTY, 0, 0);
    menu_row_set(at + 8 * MENU_ENTRY, back == 10 ? REC_BACK_MAIN : REC_BACK_PREV, 0x20000004,
                 back_target);
    *(DWORD *)rec = at;
    *(SHORT *)(rec + 4) = 9;
    *(SHORT *)(rec + 6) = back;
    *(SHORT *)(rec + 10) = 2;
}

static int apply_records(HMODULE exe)
{
    const DWORD *t7 = (const DWORD *)(ULONG_PTR)REC_TITLE_ROW7;
    const DWORD *e6 = (const DWORD *)(ULONG_PTR)REC_END6_ROW5, *e36 = (const DWORD *)(ULONG_PTR)REC_END36_ROW5;
    static const SHORT menus[3] = {REC_EXTRAS, REC_RECORDS, REC_ACH};
    static const BYTE rows[3] = {9, 8, 2};
    int i;
    (void)exe;

    if (t7[0] != REC_EMPTY || t7[1] != 0 || e6[0] != REC_EMPTY || e6[1] != 0 ||
        e36[0] != REC_EMPTY || e36[1] != 0 || strcmp((const char *)(ULONG_PTR)REC_BACK_MAIN,
                                                     "ESC = Back To Main Menu") != 0) {
        ncp_log("  the menu rows are not what the patch expects: not changed");
        return 0;
    }
    for (i = 0; i < 3; i++)
        if (*(SHORT *)(REC_RECORD(menus[i]) + 4) != rows[i]) {
            ncp_log("  menu %d is not what the patch expects: not changed", menus[i]);
            return 0;
        }
    QueryPerformanceFrequency(&g_rec_freq);
    if (!menu_hook_install() || !on_level_start(rec_level_start) || !on_title_end(rec_title_end) ||
        !on_play_frame(rec_game_finish) ||
        !call_to(0x444F45, 0x449ED0, (void *)(ULONG_PTR)rec_film_intro) ||
        !call_to(0x444F5A, 0x449ED0, (void *)(ULONG_PTR)rec_film_end) ||
        !call_to(0x444F6F, 0x449ED0, (void *)(ULONG_PTR)rec_film_over))
        return 0;
    rec_page(g_rec_ext_list, REC_EXTRAS, g_rec_ext_title, 10, 10);
    menu_row_set((DWORD)(ULONG_PTR)g_rec_ext_list + 2 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_rec_film_text, 0x12, 0);
    menu_row_set((DWORD)(ULONG_PTR)g_rec_ext_list + 3 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_rec_records_link, 0x06, REC_RECORDS);
    menu_row_set((DWORD)(ULONG_PTR)g_rec_ext_list + 4 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_rec_ach_link, 0x06, REC_ACH);
    for (i = 0; i < 3; i++)
        menu_row_set((DWORD)(ULONG_PTR)g_rec_ext_list + (5 + i) * MENU_ENTRY,
                     (DWORD)(ULONG_PTR)g_rec_new_text[i], 0x02, 0);
    rec_page(g_rec_rec_list, REC_RECORDS, g_rec_rec_title, REC_EXTRAS, REC_EXTRAS);
    for (i = 0; i < 6; i++)
        menu_row_set((DWORD)(ULONG_PTR)g_rec_rec_list + (2 + i) * MENU_ENTRY, (DWORD)(ULONG_PTR)g_rec_text[i],
                     i ? 0x02 : 0x12, 0);
    rec_page(g_rec_ach_list, REC_ACH, g_rec_ach_title, REC_EXTRAS, REC_EXTRAS);
    for (i = 0; i < 4; i++)
        menu_row_set((DWORD)(ULONG_PTR)g_rec_ach_list + (2 + i) * MENU_ENTRY, (DWORD)(ULONG_PTR)g_rec_ach_text[i],
                     i ? 0x02 : 0x12, 0);
    rec_texts();
    menu_row_set(REC_TITLE_ROW7, (DWORD)(ULONG_PTR)g_rec_title_row, 0x06, REC_EXTRAS);
    g_rec_on = 1;
    ncp_log("  the title menu's row 7 \"Extras\" opens menu 23 (films), with menu 22 (records) "
            "and menu 14 (achievements); records.ini is read at the first need");
    return 1;
}

/* ------------------------------------------------------------- companion (Phase 7) */

/* An AI companion (docs/engine/coop.md sections 4-6). Off unless [game] companion=1.

   Who: the first creature of the level to start a fight (the first to reach do_perso_phase_attak,
   0x416F80) joins the hero; when it falls, the next creature to start a fight joins.

   How it fights: the engine's ATO pouch (docs/engine/items.md) already makes creatures fight each
   other. While game_pref word 1 bit 0x80000000 is set, do_perso_phase_attak takes the nearest
   other creature (GT_GetNearestPeople 0x4213D0: only creatures active on screen, never the hero)
   as the target (+0 of the record) instead of the hero. The companion's three calls of the
   routine (0x416BAC, 0x417250, 0x417331) go through comp_attak, which sets the bit for that call
   only. With nobody to fight within the mode's range it does nothing that frame.

   Enemies fight back: for every other creature comp_attak runs the routine as it is, then makes the
   companion the target when it is nearer than the hero (and the enemy is not caught by a trap).

   Damage (japan_sub_live, the port's wrapper of the nine GT_GetSubLiveVal calls): the hero's blows
   do nothing to the companion; enemies do half.

   Staying with the hero: creatures act only while the camera sees them (set_people_gestion sets
   aside those clip_perso_screen puts off screen), so a companion left behind freezes. Once a play
   frame the port keeps a trail of where the hero stood (every 4th frame, 64 places, about 8 s).
   When the companion has been out of view for 1 s, or is further from the hero than the mode's
   leash, and is not in a fight, it is put near the hero (comp_bring), then left 2 s. Alt + C (or the pad's Back + Left Shoulder) calls it at once, fight or not.

   Without [game] companion=1 the hooks are in but pass everything through, so Port Options
   (page 6, "Pad & Companion") can switch it on and off during play.

   Modes ([game] companion_mode): 0 passive (fights only what comes within 1,000 units of the
   hero, leash 1,500), 1 balanced (2,000, leash 2,500; the default), 2 aggressive (anything awake
   in view, leash 4,000). */
static int g_comp_sect[8], g_comp_nsect;
#define COMP_SLOTS g_char_table
static BYTE *g_comp_target;
static int g_comp_on, g_comp_hooked, g_comp_mode = 1, g_comp_joins;
static int g_comp_revives = 1, g_comp_rev_left;  /* [game] companion_revives: per level */
/* The partner (tools/port/partner.py, docs/PARTNER.md): a level built with the other hero as a
   character (type 0 or 1 besides the hero) has her or him as the companion from the start, and
   no creature joins instead, even when the partner falls. */
static int g_partner_level;        /* this level has a partner (found at its first frame) */
static int g_partner_looked;
static int g_partner_on = 1;       /* [game] partner (Port Options page 6): from the next level */
static int g_partner_built = -1;   /* MAP0's set 1 names Nadia's page (_SHIR01): built */

static const char *comp_mode_name(int m)
{
    return m == 0 ? "Passive" : m == 2 ? "Aggressive" : "Balanced";
}

/* Port Options: on / off at once (off: the companion, if any, is an enemy again) */
static void comp_set(int on)
{
    g_comp_on = on;
    if (!on && g_partner_level && g_comp) {             /* the partner leaves with the companion */
        BYTE **slots = g_char_table;
        int i;
        for (i = 0; i < NCP_CREATURES; i++)
            if (slots[i] == g_comp)
                slots[i] = NULL;
        g_partner_level = 0;
    }
    if (!on) {
        g_comp = NULL;
        g_comp_target = NULL;
    }
}
static int g_comp_trail[64][5], g_comp_trail_n, g_comp_frame, g_comp_away, g_comp_fight, g_comp_call, g_comp_cool;
static const int g_comp_range[3] = {1000, 2000, 1000000};
static const int g_comp_leash[3] = {1500, 2500, 4000};

static int comp_alive(const BYTE *c)
{
    return c && *(const SHORT *)(c + 0x35A) > 0 && !(*(const DWORD *)(c + 0x2C8) & 0x12080000);
}

static int comp_slot(const BYTE *c)
{
    int i;
    for (i = 0; i < NCP_CREATURES && COMP_SLOTS[i] != c; i++)
        ;
    return i;
}

static double comp_dist(const BYTE *a, const BYTE *b)
{
    double dx = (double)(*(const int *)(a + 0x27C) - *(const int *)(b + 0x27C)) / 256;
    double dz = (double)(*(const int *)(a + 0x284) - *(const int *)(b + 0x284)) / 256;
    return sqrt(dx * dx + dz * dz);
}

static void comp_level_start(void)
{
    int i;

    if (g_comp_nsect)                        /* test logging with companion_sector */
        for (i = 0; i < NCP_CREATURES; i++) {
            BYTE *c = COMP_SLOTS[i];
            const WORD *w;
            char line[200];
            int n, k, len;
            if (!c)
                continue;
            w = *(const WORD *const *)(c + 0x2B8);
            n = w ? w[0] : 0;
            len = wsprintfA(line, "companion: slot %d kind %d at %d, %d flags 0x%08lX wakes on", i,
                            c[0x388], *(int *)(c + 0x27C) >> 8, *(int *)(c + 0x284) >> 8,
                            *(DWORD *)(c + 0x2D0));
            for (k = 1; k <= n && k <= 12 && len < 180; k++)
                len += wsprintfA(line + len, " %u", w[k]);
            if (n && *(BYTE *const *)(ULONG_PTR)0x8EA520) {
                const SHORT *r = (const SHORT *)(*(BYTE *const *)(ULONG_PTR)0x8EA520 + 0x24 * w[1]);
                len += wsprintfA(line + len, " (first at %d, %d)", (r[7] + r[8]) / 2, (r[9] + r[10]) / 2);
            }
            ncp_log("%s", line);
        }
    if (g_comp_nsect && *(BYTE *const *)(ULONG_PTR)0x8EA520) {
        /* the level's end sectors (GT_GameFinish: hero +0x360 in the list at 0x8EFE58, count
           0x8EFE54), with their box centres from maphead (0x8EA520, 36-byte records, +0x0E..+0x14
           x min / max, z min / max) */
        int n = *(const int *)(ULONG_PTR)0x8EFE54;
        for (i = 0; i < n && i < 16; i++) {
            int s = ((const SHORT *)(ULONG_PTR)0x8EFE58)[i];
            const SHORT *r = (const SHORT *)(*(BYTE *const *)(ULONG_PTR)0x8EA520 + 0x24 * s);
            ncp_log("companion: level end sector %d at %d, %d (box %d..%d, %d..%d)", s, (r[7] + r[8]) / 2,
                    (r[9] + r[10]) / 2, r[7], r[8], r[9], r[10]);
        }
    }
    g_comp = g_comp_prev = NULL;
    g_comp_target = NULL;
    g_partner_level = g_partner_looked = 0;
    g_comp_rev_left = g_comp_revives;
    g_comp_trail_n = g_comp_frame = g_comp_away = g_comp_fight = g_comp_cool = 0;
}

/* The two GT_GetNearestPeople calls in do_perso_phase_attak (0x41706A, 0x417085): for the
   companion, nobody beyond the mode's range from the hero. */
static int __fastcall comp_nearest(int self, int *dist, int arg3)
{
    int r = ((int(__fastcall *)(int, int *, int))(ULONG_PTR)0x4213D0)(self, dist, arg3);
    /* the companion: nothing beyond the mode's range from the hero, and no corpse (run "rev 2":
       the creature that joined after the companion fell took the corpse first) */
    if (r && g_comp && (BYTE *)(ULONG_PTR)self == g_comp && NC10_hero &&
        (!comp_alive((BYTE *)(ULONG_PTR)r) || comp_dist((BYTE *)(ULONG_PTR)r, NC10_hero) > g_comp_range[g_comp_mode]))
        r = 0;
    return r;
}

/* Following (runs "nadia 7"-): with nobody to fight the companion used to stand still and be
   brought back when out of view. Now, beyond 600 units from the hero it walks toward the hero the
   way creatures chase: the hero as its target and GT_PeopleDo_FWD (0x4415E0, state 6); within
   350 it stops the way the engine stops a walk (do_PuitRotat 0x417800: state +0x39B 0, +0x39C
   0x7F, +0x38E and +0x38A 0, +0x330 bits 0x18 off). */
static int g_comp_follows;

static void comp_follow(int *p, BYTE *hero)
{
    BYTE *me = (BYTE *)p;
    int d = (int)comp_dist(me, hero);

    if (d > 600) {
        p[0] = (int)(ULONG_PTR)hero;
        if (me[0x39B] != 6) {
            ((unsigned(__fastcall *)(int *))(ULONG_PTR)0x4415E0)(p);
            if (me[0x39B] == 6 && g_comp_follows++ < 20)
                ncp_log("companion: follows the hero (%d away)", d);
        }
    } else if (d < 350 && me[0x39B] == 6) {
        me[0x39C] = 0x7F;
        *(DWORD *)(me + 0x330) &= ~0x18u;
        me[0x39B] = 0;
        me[0x38E] = 0;
        me[0x38A] = 0;
    }
}

static void __fastcall comp_attak(int *p, int dist, int arg3)
{
    DWORD *pref = NC10_game_pref;
    BYTE *me = (BYTE *)p, *hero = NC10_hero;
    DWORD had;
    int d = 0;

    if (!g_comp_on || !pref || (pref[0] & 0x30) || !hero) {
        ((void(__fastcall *)(int *, int, int))(ULONG_PTR)0x416F80)(p, dist, arg3);
        return;
    }
    if (!g_comp && !g_partner_level && me[0x388] != 6 && comp_alive(me)) {
        g_comp = me;
        g_comp_joins++;
        g_comp_away = 0;
        ncp_log("companion: the first creature to fight (slot %d, kind %d, health %d) joins the hero",
                comp_slot(me), me[0x388], *(SHORT *)(me + 0x35A));
    }
    if (me != g_comp) {
        ((void(__fastcall *)(int *, int, int))(ULONG_PTR)0x416F80)(p, dist, arg3);
        if ((BYTE *)(ULONG_PTR)p[0] == hero && comp_alive(g_comp) &&
            !(*(DWORD *)(me + 0x2D0) & 0x40000) && comp_dist(me, g_comp) < comp_dist(me, hero))
            p[0] = (int)(ULONG_PTR)g_comp;          /* enemies fight back */
        return;
    }
    if (!comp_nearest((int)(ULONG_PTR)p, &d, 0)) {
        comp_follow(p, hero);                       /* nobody to fight: it keeps up */
        return;
    }
    had = pref[1] & 0x80000000;
    pref[1] |= 0x80000000;
    ((void(__fastcall *)(int *, int, int))(ULONG_PTR)0x416F80)(p, dist, arg3);
    if (!had)
        pref[1] &= ~0x80000000;
    g_comp_fight = 8;                                /* in a fight for the next 8 frames */
    /* the engine puts the hero back as every creature's target between decisions; only a
       new creature target is logged */
    if ((BYTE *)(ULONG_PTR)p[0] != g_comp_target && (BYTE *)(ULONG_PTR)p[0] != hero) {
        BYTE *t = (BYTE *)(ULONG_PTR)p[0];
        g_comp_target = t;
        if (t)
            ncp_log("companion: fights slot %d (kind %d, health %d)", comp_slot(t), t[0x388],
                    *(SHORT *)(t + 0x35A));
    }
}

/* japan_sub_live asks this for every blow (who is hit, by whom; by = 0: not a creature). */
static unsigned comp_hit(int who, int by, unsigned r, unsigned *value)
{
    if (!g_comp || (BYTE *)(ULONG_PTR)who != g_comp || !by)
        return r;
    if ((BYTE *)(ULONG_PTR)by == NC10_hero) {
        *value = 0;
        return 0;
    }
    *value >>= 1;
    return r >> 1;
}

/* Put the companion near the hero: the newest trail place (a floor the hero walked) at least 250
   units from the hero and within half the mode's leash; with none (the hero stood still, or has
   just come a long way at once), the hero's own spot (the characters' collision pushes them
   apart: HYPOTHESIS). The height (+0x2DC: GT_CalOtPerso draws by it, GT_GetNearestPeople skips
   characters more than 0xD0 apart in it) and the sector (+0x360) go with the place. Then 2 s (g_comp_cool) before the next automatic bring-back. */
static void comp_bring(const char *why)
{
    int n = g_comp_trail_n < 64 ? g_comp_trail_n : 64, back;
    double lim = g_comp_leash[g_comp_mode] / 2.0;
    const int *q = NULL;

    if (!g_comp || !NC10_hero)
        return;
    for (back = 0; back < n; back++) {
        const int *c = g_comp_trail[(g_comp_trail_n - 1 - back) & 63];
        double dx = (double)(c[0] - *(int *)(NC10_hero + 0x27C)) / 256;
        double dz = (double)(c[2] - *(int *)(NC10_hero + 0x284)) / 256;
        double d2 = dx * dx + dz * dz;
        if (d2 >= 250.0 * 250.0 && d2 <= lim * lim) {
            q = c;
            break;
        }
    }
    if (q) {
        *(int *)(g_comp + 0x27C) = q[0];
        *(int *)(g_comp + 0x280) = q[1];
        *(int *)(g_comp + 0x284) = q[2];
        *(int *)(g_comp + 0x2DC) = q[3];
        *(SHORT *)(g_comp + 0x360) = (SHORT)q[4];
    } else {
        *(int *)(g_comp + 0x27C) = *(int *)(NC10_hero + 0x27C);
        *(int *)(g_comp + 0x280) = *(int *)(NC10_hero + 0x280);
        *(int *)(g_comp + 0x284) = *(int *)(NC10_hero + 0x284);
        *(int *)(g_comp + 0x2DC) = *(int *)(NC10_hero + 0x2DC);
        *(SHORT *)(g_comp + 0x360) = *(SHORT *)(NC10_hero + 0x360);
    }
    g_comp_away = 0;
    g_comp_cool = 60;
    ncp_log("companion: %s (to %d, %d%s; health %d)", why, *(int *)(g_comp + 0x27C) >> 8,
            *(int *)(g_comp + 0x284) >> 8, q ? "" : ", the hero's spot", *(SHORT *)(g_comp + 0x35A));
}

/* At a level's first frame: a character of a hero's type besides the hero is the partner
   (tools/port/partner.py). With the companion and the partner on, it joins; otherwise it is taken
   out of the level (its slot in game data +0x130 emptied: the engine walks the slots every frame
   and skips empty ones), so it never fights the hero as a creature. */
static void partner_check(BYTE *hero)
{
    BYTE **slots = g_char_table;                                     /* game data +0x130, or ours */
    int i;

    g_partner_looked = 1;
    for (i = 0; i < NCP_CREATURES; i++) {
        BYTE *p = slots[i];
        if (!p || p == hero || (p[0x388] != 0 && p[0x388] != 1))
            continue;
        if (!g_comp_on || !g_partner_on) {
            slots[i] = NULL;
            ncp_log("companion: the partner (%s, slot %d) is left out: %s", p[0x388] ? "Nadia" : "Ignatius",
                    i, !g_comp_on ? "the companion is off" : "[game] partner=0");
            return;
        }
        g_partner_level = 1;
        g_comp = p;
        g_comp_joins++;
        g_comp_away = 0;
        *(DWORD *)(p + 0x2D0) &= ~0x1120u;                           /* awake */
        ncp_log("companion: the partner (%s, slot %d, health %d) joins the hero",
                p[0x388] ? "Nadia" : "Ignatius", i, *(SHORT *)(p + 0x35A));
        comp_bring("the partner at the start");
        return;
    }
}

/* Test aid [log] partner_sounds=1 (runs "voice 1"-): GT_KeyOn (0x420CC0; ecx = the sample's
   Sound entry; the third stack argument = the character it belongs to) is called from GT_IntPlaySound (0x420C5B) and GT_IntPlaySound_Pitch
   (0x420CB1); the wrapper logs the samples the companion plays. */
static LONG g_snd_logged;

static void __fastcall snd_keyon(BYTE *entry, int pitch, int a1, int a2, int who)
{
    /* the entry of sound n (1-based) is 0x8F13B4 + 12 n; the bank's headers are freed after the
       load (GT_Trans_BF_Sram ends with GTfree), so the number is logged, not the name */
    if (g_comp && (BYTE *)(ULONG_PTR)who == g_comp && InterlockedIncrement(&g_snd_logged) <= 80)
        ncp_log("companion: sound %d", (int)(((ULONG_PTR)entry - 0x8F13B4) / 12));
    ((void(__fastcall *)(BYTE *, int, int, int, int))(ULONG_PTR)0x420CC0)(entry, pitch, a1, a2, who);
}

static int comp_call_pressed(void)
{
    int now = ((GetKeyState(VK_MENU) & 0x8000) && (GetKeyState('C') & 0x8000)) ||
              (g_xs.buttons & (NCP_X_BACK | NCP_X_LB)) == (NCP_X_BACK | NCP_X_LB);
    int fire = now && !g_comp_call;
    g_comp_call = now;
    return fire;
}

static void comp_frame(BYTE *hero)
{
    DWORD *pref = NC10_game_pref;
    int k;

    if (!g_partner_looked && hero && pref && !(pref[0] & 0x30) && REC_MENU_NOW == 0)
        partner_check(hero);
    if (!g_comp_on || !hero || !pref || (pref[0] & 0x30) || REC_MENU_NOW != 0)
        return;
    if ((g_comp_frame++ & 3) == 0) {
        k = g_comp_trail_n++ & 63;
        g_comp_trail[k][0] = *(int *)(hero + 0x27C);
        g_comp_trail[k][1] = *(int *)(hero + 0x280);
        g_comp_trail[k][2] = *(int *)(hero + 0x284);
        g_comp_trail[k][3] = *(int *)(hero + 0x2DC);   /* height (compared by GT_GetNearestPeople) */
        g_comp_trail[k][4] = *(SHORT *)(hero + 0x360); /* sector */
    }
    if (!g_comp)
        return;
    if (!comp_alive(g_comp)) {
        ncp_log("companion: fell (slot %d); %s", comp_slot(g_comp),
                g_partner_level ? "the partner is gone for this level" : "the next creature to fight joins");
        g_comp_prev = g_comp;
        g_comp = NULL;
        g_comp_target = NULL;
        return;
    }
    if (g_comp_fight)
        g_comp_fight--;
    if (comp_call_pressed()) {
        comp_bring("called");
        return;
    }
    /* +0x2C8 bit 0x40000: put on the active list by set_people_gestion last frame (in view) */
    g_comp_away = (*(DWORD *)(g_comp + 0x2C8) & 0x40000) ? 0 : g_comp_away + 1;
    if (g_comp_cool)
        g_comp_cool--;
    else if (!g_comp_fight && (g_comp_away >= 30 || comp_dist(g_comp, hero) > g_comp_leash[g_comp_mode]))
        comp_bring(g_comp_away >= 30 ? "out of view: brought back" : "too far: brought back");
}

/* Test aid [game] companion_sector=N[,N...]: the wake test of GT_GestionStBySect (its call of
   GT_IsPersoOnSector at 0x4413CC, the hero's sector +0x360 against the creature's list) also
   passes for these sectors, as if the hero stood there, so creatures wake in the engine's own
   way without the hero moving. */
static int __fastcall comp_onsect(int c, int sect, int idx)
{
    int i;
    int r = ((int(__fastcall *)(int, int, int))(ULONG_PTR)0x441130)(c, sect, idx);
    for (i = 0; !r && i < g_comp_nsect; i++)
        if (((int(__fastcall *)(int, int, int))(ULONG_PTR)0x441130)(c, g_comp_sect[i], idx)) {
            BYTE *b = (BYTE *)(ULONG_PTR)c;
            ncp_log("companion: test wake by sector %d (kind %d at %d, %d)", g_comp_sect[i], b[0x388],
                    *(int *)(b + 0x27C) >> 8, *(int *)(b + 0x284) >> 8);
            r = 1;
        }
    return r;
}

/* The companion's health bar. set_board_prim (the HUD) calls set_board_live_regl (0x40A7B0) at
   0x40B254, 0x40B399, 0x40B41A and 0x40B45A; the hero's bar is set_board_live_bar's flat
   rectangles at x 30..120, y 210..215 (at most 90 wide). After the original, two more flat
   rectangles (F4, OBJprimF4 0x8E87C4, the same way the PC draws its own) go 6 units below it:
   green for the companion's health over its full health, grey for what it lost. Full health is
   the kind's maximum (GT_SetPersoLive's sum: the byte at 0x8F0650 + kind x 8, x 4,096 / 255,
   halved by +0x2CC 0x400), or the health it joined with when that is half of it (within 2) or
   more than it (Chelsea's slot 7 joins with 803 of 1,606: HYPOTHESIS, creatures placed at half). Only while there is a
   companion and the switch is on. */
static void comp_rect(int x0, int x1, int y0, int y1, unsigned color)
{
    volatile DWORD *prim_p = (volatile DWORD *)(ULONG_PTR)0x8E87C4;     /* OBJprimF4 */
    volatile int *count = (volatile int *)(ULONG_PTR)0x8E87B8;          /* OBJnF4 */
    BYTE *prim;

    if (x1 <= x0 || *count >= 0x80)
        return;
    prim = (BYTE *)(ULONG_PTR)*prim_p;
    *(DWORD *)prim = (*(DWORD *)prim & 0xFFFFFF) | 0x5000000;
    *(DWORD *)(prim + 4) = color;               /* 0x00BBGGRR */
    prim[7] = 0x28;
    *(SHORT *)(prim + 0x08) = *(SHORT *)(prim + 0x10) = (SHORT)x0;
    *(SHORT *)(prim + 0x0C) = *(SHORT *)(prim + 0x14) = (SHORT)x1;
    *(SHORT *)(prim + 0x0A) = *(SHORT *)(prim + 0x0E) = (SHORT)y0;
    *(SHORT *)(prim + 0x12) = *(SHORT *)(prim + 0x16) = (SHORT)y1;
    ((void(__fastcall *)(DWORD, void *))(ULONG_PTR)0x44EF60)(*(volatile DWORD *)(ULONG_PTR)0x8E8784, prim);
    *prim_p += 0x18;
    *count += 1;
}

/* the companion's full health: the kind's maximum, or the health it joined with when that is
   half of it (within 2) or more than it */
static int comp_full(void)
{
    static BYTE *seen;
    static int max;
    int add, h;

    if (!g_comp)
        return 0;
    if (seen != g_comp) {
        seen = g_comp;
        h = *(SHORT *)(g_comp + 0x35A);
        max = jup_max_health((int)(ULONG_PTR)g_comp, 0, &add);
        if (h > max || (h >= max / 2 - 2 && h <= max / 2 + 2))
            max = h;
    }
    return max;
}

static void comp_board(void)
{
    ((void(*)(void))(ULONG_PTR)0x40A7B0)();                                 /* set_board_live_regl */
    if (g_comp_on && g_comp && comp_alive(g_comp) && NC10_game_pref && !(NC10_game_pref[0] & 0x30)) {
        static int logged;
        int h = *(SHORT *)(g_comp + 0x35A), w, max = comp_full();
        if (max <= 0)
            return;
        if (h < 0)
            h = 0;
        w = h >= max ? 90 : h * 90 / max;
        comp_rect(30, 30 + w, 219, 223, 0x30C030);
        comp_rect(30 + w, 120, 219, 223, 0x505050);
        if (!logged) {
            logged = 1;
            ncp_log("companion: health bar drawn (health %d of %d, %d of 90 wide)", h, max, w);
        }
    }
}

/* The revive. Every death of a character goes through GT_PersoKilled (0x421580, __thiscall with
   one pushed flag, ret 4), called at 0x418383 (do_Yeti), 0x422135 (GT_PersoCutedCheckPlay: a
   blow that takes the health below 0, hits the head, cuts the legs...), 0x422A7C and 0x422A97
   (GT_PersoTouchePersoPower) and 0x43BA1B (set_obj_move). When the companion is the one and a
   revive is left for this level, the kill is not passed on: its health is set to full and it is
   brought back beside the hero. Cut limbs stay cut. With none left it dies as before and the
   next creature to fight joins. */
static void __fastcall comp_killed(int perso, int edx, unsigned flag)
{
    if (g_comp_on && g_comp && (BYTE *)(ULONG_PTR)perso == g_comp && g_comp_rev_left > 0 && NC10_hero) {
        char why[64];
        g_comp_rev_left--;
        *(SHORT *)(g_comp + 0x35A) = (SHORT)comp_full();
        g_comp_fight = 0;
        snprintf(why, sizeof why, "revived (flag 0x%X; %d left this level)", flag, g_comp_rev_left);
        comp_bring(why);
        return;
    }
    ((void(__fastcall *)(int, int, unsigned))(ULONG_PTR)0x421580)(perso, edx, flag);
}

static int apply_companion(HMODULE exe)
{
    char sl[80], *s;

    (void)exe;
    g_comp_mode = (int)GetPrivateProfileIntA("game", "companion_mode", 1, ncp_ini);
    if (g_comp_mode < 0 || g_comp_mode > 2)
        g_comp_mode = 1;
    if (!hero_hit_install() || !on_level_start(comp_level_start) || !on_play_frame(comp_frame) ||
        !call_to(0x416BAC, 0x416F80, (void *)(ULONG_PTR)comp_attak) ||
        !call_to(0x417250, 0x416F80, (void *)(ULONG_PTR)comp_attak) ||
        !call_to(0x417331, 0x416F80, (void *)(ULONG_PTR)comp_attak) ||
        !call_to(0x41706A, 0x4213D0, (void *)(ULONG_PTR)comp_nearest) ||
        !call_to(0x417085, 0x4213D0, (void *)(ULONG_PTR)comp_nearest) ||
        !call_to(0x40B254, 0x40A7B0, (void *)(ULONG_PTR)comp_board) ||
        !call_to(0x40B399, 0x40A7B0, (void *)(ULONG_PTR)comp_board) ||
        !call_to(0x40B41A, 0x40A7B0, (void *)(ULONG_PTR)comp_board) ||
        !call_to(0x40B45A, 0x40A7B0, (void *)(ULONG_PTR)comp_board) ||
        !call_to(0x418383, 0x421580, (void *)(ULONG_PTR)comp_killed) ||
        !call_to(0x422135, 0x421580, (void *)(ULONG_PTR)comp_killed) ||
        !call_to(0x422A7C, 0x421580, (void *)(ULONG_PTR)comp_killed) ||
        !call_to(0x422A97, 0x421580, (void *)(ULONG_PTR)comp_killed) ||
        !call_to(0x43BA1B, 0x421580, (void *)(ULONG_PTR)comp_killed))
        return 0;
    g_comp_revives = (int)GetPrivateProfileIntA("game", "companion_revives", 1, ncp_ini);
    if (g_comp_revives < 0 || g_comp_revives > 3)
        g_comp_revives = 1;
    g_comp_rev_left = g_comp_revives;
    GetPrivateProfileStringA("game", "companion_sector", "", sl, sizeof sl, ncp_ini);
    for (s = sl; *s && g_comp_nsect < 8;) {
        g_comp_sect[g_comp_nsect++] = atoi(s);
        while (*s && *s != ',')
            s++;
        if (*s)
            s++;
    }
    if (g_comp_nsect && !call_to(0x4413CC, 0x441130, (void *)(ULONG_PTR)comp_onsect))
        return 0;
    if (GetPrivateProfileIntA("log", "partner_sounds", 0, ncp_ini) &&
        (!call_to(0x420C5B, 0x420CC0, (void *)(ULONG_PTR)snd_keyon) ||
         !call_to(0x420CB1, 0x420CC0, (void *)(ULONG_PTR)snd_keyon)))
        return 0;
    g_comp_on = GetPrivateProfileIntA("game", "companion", 0, ncp_ini) == 1;
    g_partner_on = GetPrivateProfileIntA("game", "partner", 1, ncp_ini) != 0;
    g_comp_hooked = 1;
    ncp_log("  %s ([game] companion=%d, Port Options page 6); mode %s; %d revives a level; %d test wake sectors",
            g_comp_on ? "on: the first creature to fight joins the hero" : "ready, off", g_comp_on,
            comp_mode_name(g_comp_mode), g_comp_revives, g_comp_nsect);
    return 1;
}

/* ------------------------------------------------------------------ restart (Phase 6 task 4) */

/* Restart from the checkpoint. The 1997 engine saves only the state at the start of a level
   (the save record: level, hero, lives, health, weapon level and chosen item, the item counts
   and the kinds had; docs/formats/saves.md), so the port's checkpoint is that state for the level
   being played, taken at its start (after init_board_val, outside the demos). Mid-level the
   engine's own rebirth puts the hero back at a recent safe place while lives remain
   (GT_RebornHeroRepos), which the port keeps as it is.
   The pause menu's empty row 7 becomes "Restart Level". It opens the game's "Quit Current
   Level ?" box (menu 2) with its title changed to "Restart Level ?"; its Yes goes to menu 0x65,
   which unpauses and makes set_menu_prim return 1 (quit), as Quit Level does. The three calls of
   set_menu_prim in game_main_loop (0x4266FD, 0x4268A3, 0x4268CB) go through restart_menu_prim:
   when the restart was asked for, the checkpoint is written back (the health into 0x933514, the
   value a loaded save hands to the next level), game_pref+4 bit 0x200 ("a saved game was
   loaded") and game_pref bit 0x10000 (keep lives and stock) are set, and 9 is returned instead.
   PSX_main moves on to the next level only for 3, 4, 6 and 7 and leaves for 1, 2 and 5, so 9
   loads the same level again (CONFIRMED in code). A restart costs no life. */
#define RESTART_ROW       (0x4BB650 + 7 * MENU_ENTRY)   /* pause menu (1), row 7: empty */
#define QUIT_BOX_TITLE    0x4BB750                      /* menu 2, row 0 */
#define TEXT_QUIT_TITLE   0x4BFEE0                      /* "Quit Current Level ?" */
static int g_restart_on, g_restart_armed;
static void menu_row_set(DWORD at, DWORD text, DWORD flags, SHORT target);
static char g_restart_text[] = "Restart Level";
static char g_restart_title[] = "Restart Level ?";
static struct {
    int valid;
    SHORT level, hero, lives, health;
    DWORD board;                    /* 0x933500: chosen item (low), weapon level (high) */
    BYTE counts[34], had[34];       /* 0x933564, 0x9335A8 */
} g_cp;

static void cp_level_start(void)
{
    DWORD *pref = NC10_game_pref;
    BYTE *hero = NC10_hero;

    if (!pref || (pref[0] & 0x30) || !hero || *(volatile SHORT *)(hero + 0x35A) <= 0)
        return;                                     /* demos; the title screen's level */
    g_cp.level = NC10_level;
    g_cp.hero = *(volatile SHORT *)(ULONG_PTR)0x8F09BE;
    g_cp.lives = *(volatile SHORT *)(ULONG_PTR)0x933512;
    g_cp.health = *(volatile SHORT *)(hero + 0x35A);
    g_cp.board = *(volatile DWORD *)(ULONG_PTR)0x933500;
    memcpy(g_cp.counts, (const void *)(ULONG_PTR)0x933564, 34);
    memcpy(g_cp.had, (const void *)(ULONG_PTR)0x9335A8, 34);
    g_cp.valid = 1;
    ncp_log("restart: checkpoint at the start of level %d (lives %d, health %d, weapon level %d)",
            g_cp.level, g_cp.lives, g_cp.health, (int)(g_cp.board >> 16));
}

static void restart_title(int restart)
{
    *(volatile DWORD *)(ULONG_PTR)QUIT_BOX_TITLE =
        restart ? (DWORD)(ULONG_PTR)g_restart_title : TEXT_QUIT_TITLE;
}

/* after build_menu_action (menu_action_hook): the box opened from row 7 is the restart box */
static void restart_after_action(LONG before)
{
    LONG now = *(volatile LONG *)(ULONG_PTR)0x4D0BE8;

    if (now == 2 && before == 1) {
        g_restart_armed = *(SHORT *)(ULONG_PTR)(0x4BDC98 + 12 * 1 + 10) == 7;
        restart_title(g_restart_armed);
    } else if (now != 2 && now != 0x65 && g_restart_armed) {
        g_restart_armed = 0;
        restart_title(0);
    }
}

static int restart_menu_prim(void)
{
    int r = ((int(*)(void))(ULONG_PTR)0x435FA0)();
    DWORD *pref = NC10_game_pref;

    if (r == 1 && g_restart_armed) {
        g_restart_armed = 0;
        restart_title(0);
        if (g_cp.valid && g_cp.level == NC10_level && pref) {
            *(volatile SHORT *)(ULONG_PTR)0x8F09BE = g_cp.hero;
            *(volatile SHORT *)(ULONG_PTR)0x933512 = g_cp.lives;
            *(volatile SHORT *)(ULONG_PTR)0x933514 = g_cp.health;
            *(volatile DWORD *)(ULONG_PTR)0x933500 = g_cp.board;
            memcpy((void *)(ULONG_PTR)0x933564, g_cp.counts, 34);
            memcpy((void *)(ULONG_PTR)0x9335A8, g_cp.had, 34);
            pref[1] |= 0x200;
            pref[0] |= 0x10000;
            ncp_log("restart: level %d again from its checkpoint", g_cp.level);
            return 9;
        }
        ncp_log("restart: no checkpoint for level %d: the level is quit instead", NC10_level);
    }
    return r;
}

static int apply_restart(HMODULE exe)
{
    static const DWORD calls[3] = {0x4266FD, 0x4268A3, 0x4268CB};
    const DWORD *row = (const DWORD *)(ULONG_PTR)RESTART_ROW;
    int i;
    (void)exe;

    if (row[0] != 0x4D0A44 || row[1] != 0 ||           /* the empty text, no flags */
        *(const DWORD *)(ULONG_PTR)QUIT_BOX_TITLE != TEXT_QUIT_TITLE) {
        ncp_log("  the pause menu is not what the patch expects: not changed");
        return 0;
    }
    if (!menu_hook_install() || !on_level_start(cp_level_start))
        return 0;
    for (i = 0; i < 3; i++)
        if (!call_to(calls[i], 0x435FA0, (void *)(ULONG_PTR)restart_menu_prim))
            return 0;
    menu_row_set(RESTART_ROW, (DWORD)(ULONG_PTR)g_restart_text, 0x06, 2);
    g_restart_on = 1;
    ncp_log("  pause menu: \"Restart Level\" (row 7) restarts the level from its checkpoint");
    return 1;
}

/* ------------------------------------------------------------------ port_menu */

/* An in-game screen for the port's settings that are off by default or take a value, so that no
   one has to edit ncport.ini by hand (docs/PROXY.md, "port_menu"). The PC never opens menu 26
   (the PS1's Sound Management, docs/engine/menus.md 7); its nine rows become "Port Options":
     row 0  the title;
     rows 2-5  Hit Counter Fix (hit_counter, B36), Combo Damage Fix (combo_29, B37), Frame Rate
            (30 / 25, [timing] fps) and Lower Res On Crash ([video] crash_fallback);
     row 7  "More Options", which opens page 2;
     row 8  its own "ESC = Back To Options Menu".
   Page 2 is menu 27 (the PS1's screen position screen, also never opened on the PC): its title,
   rows 2-7 for the console features (now Adrenaline, [game] adrenaline; Combo Hints, Easy /
   On / Off, [game] combo_hints; Fight View, Short / Full, [game] fight_view; Difficulty Rules, PC /
   Japan, [game] japan_easy; Upgrades, PC / Japan, [game] japan_upgrades;
   Blood, Red / Black, [game] blood; each needs its patch), and "ESC = Previous" back to page 1
   (g_page_rows lists what each row holds).
   A "Port Options" row that opens it goes into the empty row 7 of Options (menu 25) and the empty
   row 5 of the pause options (menu 3); the screen's back link (record +6) is set to the menu it
   was opened from. Enter, Left or Right on a row switches it the way the game's own switches
   work ("Music : On"); the change is made at once where it can be (the two combat fixes swap
   their bytes, the frame cap changes its rate) and written to ncport.ini at once.
   Lower Res On Crash is read when the game starts, so it counts from the next start.
   The rows are acted on in the hook after build_menu_action that music_volume uses as well
   (menu_action_hook): only when the screen was open before the call and still is, so the Enter
   that opens it does not switch its first row. */
#define NC10_menu_now   (*(volatile LONG *)(ULONG_PTR)0x4D0BE8)  /* the menu being shown */
#define MENU_RECORD(n)  ((BYTE *)(ULONG_PTR)(0x4BDC98 + 12 * (n)))
#define PORT_MENU       26
#define PORT_LIST       0x4BC9B8   /* menu 26's nine rows */
#define M25_ROW7        0x4BC97C   /* Options: the empty row 7 */
#define M3_ROW5         0x4BB8A4   /* pause options: the empty row 5 */
#define EMPTY_TEXT      0x4D0A44   /* the empty text of empty rows */
#define TEXT_BACK_25    0x4BFAA8   /* "ESC = Back To Options Menu" */
#define TEXT_BACK_3     0x4BFE80   /* "ESC = Previous" */
#define PORT_FIRST_ROW  2
#define MORE_MENU       27
#define MORE_LIST       0x4BCAB8   /* menu 27's nine rows (the PS1's screen position, never opened) */
#define EXTRA_MENU      37
#define EXTRA_LIST      0x4BCF98   /* menu 37's nine rows (the analog stick calibration, never opened) */
#define TEXT_ACCEPT_37  0x4BF9CC   /* its bottom line, "} Accept  { Cancel" */
#define FOURTH_MENU     35         /* the old "Choose Level" box, never opened; gets the port's list */
#define FIFTH_MENU      24         /* the third password screen: no menu leads to it (menus.md 7) */
#define FIFTH_LIST      0x4BC7B8   /* its nine rows */
#define SIXTH_MENU      7          /* Move Screen: only through an entry no code shows; no code tests
                                      its number (menus.md 7) */
#define SIXTH_LIST      0x4BBA50   /* its seven rows (the port gives it nine of its own) */
#define SEVENTH_MENU    13         /* the PS1's second control page: no entry leads to it (menus.md
                                      7); one code test, at 0x4340B3, patched out below */
#define SEVENTH_LIST    0x4BBE50   /* its eight rows (the port gives it nine of its own) */
#define EIGHTH_MENU     12         /* the PS1's first control page: no entry leads to it (menus.md
                                      7); one code test, at 0x4340AE, patched out below */
#define EIGHTH_LIST     0x4BBD38   /* its ten rows (the port shows nine) */
#define PAGE_SLOTS      6          /* rows 2-7 of a page */
#define KEY_CONFIRM     0x10
#define KEY_RIGHT       0x40
#define KEY_LEFT        0x80

static int g_gallery_once;
enum { ROW_HIT, ROW_COMBO, ROW_FPS, ROW_CRASH, ROW_ADREN, ROW_HINTS, ROW_FIGHT, ROW_JEASY, ROW_JUP, ROW_BLOOD, ROW_MODE, ROW_GAT, ROW_TOP, ROW_ATR, ROW_GALLERY, ROW_KIT, ROW_SCARE, ROW_PROG, ROW_PARRY, ROW_MANCHE, ROW_ASSIST, ROW_SHAKE, ROW_SUBS, ROW_VIB, ROW_STICK, ROW_START, ROW_COMP, ROW_COMP_MODE, ROW_COMP_REV, ROW_PARTNER, ROW_PIC, ROW_BLEND, ROW_MOTION, ROW_SOUND, ROW_QSAVE, ROW_ORIGINAL, ROW_SHARP, ROW_HUD, PORT_ROWS };
static char g_port_title[] = "Port Options";
static char g_port_link[] = "Port Options";
static char g_more_title[] = "More Options";
static char g_more_link[] = "More Options";
static char g_extra_title[] = "Extra Options";
static char g_extra_link[] = "Extra Options";
static char g_fourth_title[] = "New & More";
static char g_fourth_link[] = "New & More";
static char g_fifth_title[] = "Assist & Access";
static char g_fifth_link[] = "Assist & Access";
static char g_sixth_title[] = "Pad & Companion";
static char g_sixth_link[] = "Pad & Companion";
static char g_seventh_title[] = "Modern Engine";
static char g_seventh_link[] = "Modern Engine";
static char g_eighth_title[] = "Modern Picture";
static char g_eighth_link[] = "Modern Picture";
static DWORD g_seventh_list[10 * MENU_ENTRY / 4]; /* page 7's ten rows (menu 13 had eight) */
static DWORD g_sixth_list[9 * MENU_ENTRY / 4];    /* page 6's nine rows (menu 7 had seven) */
static DWORD g_fourth_list[9 * MENU_ENTRY / 4];   /* page 4's nine rows (menu 35 had three) */
static char g_port_text[PORT_ROWS][40];
/* which setting each of rows 2-7 of the two pages holds (-1: none, or page 1's link row 7) */
#define PAGES 8
static const int g_page_rows[PAGES][PAGE_SLOTS] = {
    {ROW_HIT, ROW_COMBO, ROW_FPS, ROW_CRASH, ROW_MODE, -1},    /* menu 26: Port Options */
    {ROW_ADREN, ROW_HINTS, ROW_FIGHT, ROW_JEASY, ROW_JUP, -1},  /* menu 27: More Options (row 7: link) */
    {ROW_BLOOD, ROW_GAT, ROW_TOP, ROW_ATR, ROW_GALLERY, -1},   /* menu 37: Extra Options (row 7: link) */
    {ROW_KIT, ROW_SCARE, ROW_PROG, ROW_PARRY, ROW_MANCHE, -1},   /* menu 35: New & More (row 7: link) */
    {ROW_ASSIST, ROW_SHAKE, ROW_SUBS, ROW_VIB, ROW_STICK, -1},  /* menu 24: Assist & Access (row 7: link) */
    {ROW_START, ROW_COMP, ROW_COMP_MODE, ROW_COMP_REV, ROW_PARTNER, -1},  /* menu 7: Pad & Companion (row 7: link) */
    {ROW_PIC, ROW_BLEND, ROW_MOTION, ROW_SOUND, ROW_QSAVE, ROW_ORIGINAL},  /* menu 13: Modern Engine (row 8: link) */
    {ROW_SHARP, ROW_HUD, -1, -1, -1, -1}};                    /* menu 12: Modern Picture */
static DWORD g_page_list[PAGES] = {PORT_LIST, MORE_LIST, EXTRA_LIST, 0, FIFTH_LIST, 0, 0, EIGHTH_LIST};
static int g_port_menu_on;
static int g_menu_hooked;
static int g_mode, g_mode_saved;           /* [game] mode: below, before the patch list */
static const char *mode_name(int mode);

/* Page 7, Modern Engine (Phase 8's switches; portmenu.h NCP_ENGINE): what ncport.ini holds now,
   and what this run started with. The picture, the mixer and quick save hook the game at the
   start, so they count from the next start; Blending and Sound's Surround count at once. */
static NCP_ENGINE g_eng_saved, g_eng_now;

static void eng_read(void)
{
    char s[16];
    int pic = GetPrivateProfileIntA("patches", "render_d3d11", 0, ncp_ini) != 0;
    GetPrivateProfileStringA("render", "output", "image", s, sizeof s, ncp_ini);
    g_eng_saved.pic = pic && (!lstrcmpiA(s, "screen") || !lstrcmpiA(s, "backbuffer"));
    GetPrivateProfileStringA("render", "blend", "pc", s, sizeof s, ncp_ini);
    g_eng_saved.blend = !lstrcmpiA(s, "ps1");
    g_eng_saved.motion = GetPrivateProfileIntA("render", "tween", 0, ncp_ini) != 0;
    g_eng_saved.sound = !GetPrivateProfileIntA("patches", "sound_mixer", 0, ncp_ini) ? 0 :
                        GetPrivateProfileIntA("sound", "surround", 0, ncp_ini) ? 2 : 1;
    g_eng_saved.qs = GetPrivateProfileIntA("patches", "quick_save", 0, ncp_ini) != 0;
    g_eng_saved.sharp = GetPrivateProfileIntA("render", "sharp_2d", 0, ncp_ini) != 0;
    GetPrivateProfileStringA("render", "hud", "center", s, sizeof s, ncp_ini);
    g_eng_saved.edges = !lstrcmpiA(s, "edges");
    g_eng_now = g_eng_saved;
    if (g_mode == 1)                           /* Classic leaves every Phase 8 patch out */
        memset(&g_eng_now, 0, sizeof g_eng_now);
}

static void eng_text(int row, const char *label, const char *value, int saved, int now)
{
    ncp_value_text(g_port_text[row], sizeof g_port_text[0], label, value,
                   g_mode_saved == 1 ? "Classic" : saved != now ? "Next Start" : "");
}

static void port_menu_texts(void)
{
    ncp_switch_text(g_port_text[ROW_HIT], sizeof g_port_text[0], "Hit Counter Fix", g_hit_on);
    ncp_switch_text(g_port_text[ROW_COMBO], sizeof g_port_text[0], "Combo Damage Fix", g_combo_on);
    snprintf(g_port_text[ROW_FPS], sizeof g_port_text[0], "Frame Rate : %d", g_cap_fps);
    ncp_switch_text(g_port_text[ROW_CRASH], sizeof g_port_text[0], "Lower Res On Crash",
                    g_crash_fallback);
    ncp_switch_text(g_port_text[ROW_ADREN], sizeof g_port_text[0], "Adrenaline", !g_adren_off);
    snprintf(g_port_text[ROW_HINTS], sizeof g_port_text[0], "Combo Hints : %s",
             combo_hints_name(g_hints_mode));
    snprintf(g_port_text[ROW_FIGHT], sizeof g_port_text[0], "Fight View : %s",
             g_fight_full ? "Full" : "Short");
    snprintf(g_port_text[ROW_JEASY], sizeof g_port_text[0], "Difficulty Rules : %s",
             g_jeasy_on ? "Japan" : "PC");
    snprintf(g_port_text[ROW_JUP], sizeof g_port_text[0], "Upgrades : %s",
             g_jup_on ? "Japan" : "PC");
    snprintf(g_port_text[ROW_BLOOD], sizeof g_port_text[0], "Blood : %s",
             g_black_on ? "Black" : "Red");
    /* MAP20, the developers' portrait gallery (UNUSED_CONTENT.md L1): game_pref word 1 bit
       0x4000 is the nameless cheat, which makes PSX_main start new games there */
    snprintf(g_port_text[ROW_KIT], sizeof g_port_text[0], "Level Start Kit : %s",
             g_kit_on ? "Console" : "Pistol Only");
    snprintf(g_port_text[ROW_GALLERY], sizeof g_port_text[0], "Gallery : %s",
             NC10_game_pref && (NC10_game_pref[1] & 0x4000) ? "Next New Game" : "Off");
    snprintf(g_port_text[ROW_ATR], sizeof g_port_text[0], "ATR Item : %s%s",
             g_atr_on ? "In Levels" : "Cut", g_atr_on && !g_atr_hooked ? " (Next Start)" : "");
    snprintf(g_port_text[ROW_TOP], sizeof g_port_text[0], "Camera : %s",
             g_top_on ? "Top-Down" : "Normal");
    snprintf(g_port_text[ROW_GAT], sizeof g_port_text[0], "GAT Gun : %s",
             g_gat_on ? "Fires" : "As Released");
    /* the port's own new content is marked as such on the row (PROJECT_BRIEF Phase 5) */
    snprintf(g_port_text[ROW_SCARE], sizeof g_port_text[0], "Scares (New) : %s",
             g_scares_on ? "On" : "Off");
    snprintf(g_port_text[ROW_PROG], sizeof g_port_text[0], "Progression (New) : %s",
             g_prog_on ? "On" : "Off");
    snprintf(g_port_text[ROW_PARRY], sizeof g_port_text[0], "Parry & Dodge (New) : %s",
             g_parry_on ? "On" : "Off");
    /* "Manche Tube (Recreated) : Next New Game" ran off the screen; the hero named is the one
       the next new game starts the level with */
    snprintf(g_port_text[ROW_MANCHE], sizeof g_port_text[0], "Manche (Recreated) : %s",
             !g_manche_hooked ? "Off" : g_manche_ready == 0 ? "Not Built" :
             !g_manche_armed ? "Off" : g_manche_map != MANCHE_MAP ? "Crowley" : "Ignatius");
    snprintf(g_port_text[ROW_MODE], sizeof g_port_text[0], "Mode : %s%s", mode_name(g_mode_saved),
             g_mode_saved != g_mode ? " (Next Start)" : "");
    /* page 5, Assist & Access (Phase 6) */
    snprintf(g_port_text[ROW_ASSIST], sizeof g_port_text[0], "Assist Mode : %s",
             g_assist == 2 ? "Quarter Damage" : g_assist ? "Half Damage" : "Off");
    snprintf(g_port_text[ROW_SHAKE], sizeof g_port_text[0], "Screen Shake : %s",
             g_shake >= 100 ? "Full" : g_shake > 0 ? "Low" : "Off");
    ncp_switch_text(g_port_text[ROW_SUBS], sizeof g_port_text[0], "Subtitles", g_sub_on);
    snprintf(g_port_text[ROW_VIB], sizeof g_port_text[0], "Vibration : %s",
             g_vib_percent >= 100 ? "Full" : g_vib_percent > 0 ? "Half" : "Off");
    snprintf(g_port_text[ROW_STICK], sizeof g_port_text[0], "Pad Stick : %s",
             g_pad_analog ? "Analog" : "Digital");
    snprintf(g_port_text[ROW_START], sizeof g_port_text[0], "Pad Start : %s",
             g_pad_start_pause ? "Pauses" : "Back Only");
    /* page 6 (Phase 7) */
    snprintf(g_port_text[ROW_COMP], sizeof g_port_text[0], "Companion : %s",
             !g_comp_hooked ? "Not Loaded" : g_comp_on ? "On" : "Off");
    snprintf(g_port_text[ROW_COMP_MODE], sizeof g_port_text[0], "Ally Mode : %s",
             comp_mode_name(g_comp_mode));
    snprintf(g_port_text[ROW_COMP_REV], sizeof g_port_text[0], "Revives : %d", g_comp_revives);
    if (g_partner_built < 0) {
        char path[MAX_PATH], head[0x228], *slash;
        HANDLE f = INVALID_HANDLE_VALUE;
        DWORD got = 0;
        int k;
        g_partner_built = 0;
        if (GetModuleFileNameA(NULL, path, MAX_PATH) && (slash = strrchr(path, '\\')) != NULL) {
            snprintf(slash, (size_t)(path + sizeof path - slash), "\\MAP0\\MAP0.001");
            f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        }
        if (f != INVALID_HANDLE_VALUE) {
            if (ReadFile(f, head, sizeof head, &got, NULL) && got == sizeof head)
                for (k = 0; k < 32; k++)
                    if (!memcmp(head + 0x28 + 16 * k, "_SHIR01", 7))
                        g_partner_built = 1;
            CloseHandle(f);
        }
    }
    snprintf(g_port_text[ROW_PARTNER], sizeof g_port_text[0], "Partner Hero : %s",
             !g_partner_built ? "Not Built" : g_partner_on ? "On" : "Off");
    /* page 7 (Phase 8): a Classic mode shows the 1997 values, which it keeps */
    {
        static const NCP_ENGINE none = {0, 0, 0, 0, 0, 0, 0};
        const NCP_ENGINE *d = g_mode_saved == 1 ? &none : &g_eng_saved, *n = &g_eng_now;
        static const char *const snd[3] = {"Original", "Modern", "Surround"};
        eng_text(ROW_PIC, "Picture", d->pic ? "Modern" : "Original", d->pic, n->pic);
        eng_text(ROW_BLEND, "Blending", ncp_engine_blend(d) ? "PS1" : "PC", ncp_engine_blend(d),
                 ncp_engine_blend(n));
        eng_text(ROW_MOTION, "Motion", ncp_engine_motion(d) ? "Smooth" : "Original",
                 ncp_engine_motion(d), ncp_engine_motion(n));
        eng_text(ROW_SOUND, "Sound", snd[d->sound], d->sound, n->sound);
        eng_text(ROW_QSAVE, "Quick Save", d->qs ? "On" : "Off", d->qs, n->qs);
        eng_text(ROW_SHARP, "Sprites", ncp_engine_sharp(d) ? "Sharp" : "Original",
                 ncp_engine_sharp(d), ncp_engine_sharp(n));
        eng_text(ROW_HUD, "HUD", ncp_engine_edges(d) ? "Wide" : "Original", ncp_engine_edges(d),
                 ncp_engine_edges(n));
        lstrcpynA(g_port_text[ROW_ORIGINAL], g_mode_saved == 1 ? "All Original (Classic)" :
                  !ncp_engine_original(d) ? "Set All To Original" :
                  !ncp_engine_original(n) ? "All Original (Next Start)" : "All Original",
                  sizeof g_port_text[0]);
    }
}

static void port_menu_save(const char *section, const char *key, int value)
{
    char text[16];

    snprintf(text, sizeof text, "%d", value);
    if (WritePrivateProfileStringA(section, key, text, ncp_ini))
        ncp_log("port_menu: [%s] %s=%d saved", section, key, value);
    else
        ncp_log("port_menu: [%s] %s=%d could not be saved to ncport.ini (error %lu); it holds "
                "until the game ends", section, key, value, GetLastError());
}

static void port_menu_save_text(const char *section, const char *key, const char *value)
{
    if (WritePrivateProfileStringA(section, key, value, ncp_ini))
        ncp_log("port_menu: [%s] %s=%s saved", section, key, value);
    else
        ncp_log("port_menu: [%s] %s=%s could not be saved to ncport.ini (error %lu)", section, key,
                value, GetLastError());
}

/* a Modern Engine row: the new values written (only the keys that changed), and the two that
   can change at once changed */
static int eng_switch(int row)
{
    NCP_ENGINE was = g_eng_saved;
    char s[16];

    if (g_mode_saved == 1)                     /* Classic keeps the 1997 game: Mode first */
        return 0;
    if (row == ROW_ORIGINAL && ncp_engine_original(&g_eng_saved))
        return 0;                              /* nothing to put back */
    ncp_engine_switch(&g_eng_saved, row - ROW_PIC);
    if (g_eng_saved.pic != was.pic) {
        port_menu_save("patches", "render_d3d11", g_eng_saved.pic);
        GetPrivateProfileStringA("render", "output", "image", s, sizeof s, ncp_ini);
        if (g_eng_saved.pic && lstrcmpiA(s, "screen") && lstrcmpiA(s, "backbuffer"))
            port_menu_save_text("render", "output", "screen");
    }
    if (g_eng_saved.blend != was.blend)
        port_menu_save_text("render", "blend", g_eng_saved.blend ? "ps1" : "pc");
    if (g_eng_saved.motion != was.motion)
        port_menu_save("render", "tween", g_eng_saved.motion);
    if ((g_eng_saved.sound != 0) != (was.sound != 0))
        port_menu_save("patches", "sound_mixer", g_eng_saved.sound != 0);
    if ((g_eng_saved.sound == 2) != (was.sound == 2))
        port_menu_save("sound", "surround", g_eng_saved.sound == 2);
    if (g_eng_saved.qs != was.qs)
        port_menu_save("patches", "quick_save", g_eng_saved.qs);
    if (g_eng_saved.sharp != was.sharp)
        port_menu_save("render", "sharp_2d", g_eng_saved.sharp);
    if (g_eng_saved.edges != was.edges)
        port_menu_save_text("render", "hud", g_eng_saved.edges ? "edges" : "center");
    /* at once: the blend modes in a running Direct3D 11 picture, the rear speakers in a running
       mixer (switching the mixer itself off waits for the next start) */
    if (g_eng_now.pic && g_eng_now.blend != g_eng_saved.blend) {
        ncp_r11_set_blend(g_eng_saved.blend);
        g_eng_now.blend = g_eng_saved.blend;
        ncp_log("port_menu: blending %s from now on", g_eng_now.blend ? "as on the PS1" : "as on the PC");
    }
    if (g_eng_now.pic && (g_eng_now.sharp != g_eng_saved.sharp || g_eng_now.edges != g_eng_saved.edges)) {
        g_eng_now.sharp = g_eng_saved.sharp;
        g_eng_now.edges = g_eng_saved.edges;
        ncp_r11_set_2d(g_eng_now.sharp, g_eng_now.edges);
        ncp_log("port_menu: sprites %s, HUD %s from now on", g_eng_now.sharp ? "sharp" : "as drawn",
                g_eng_now.edges ? "at a wide screen's edges" : "in the 4:3 area");
    }
    if (g_eng_now.sound && g_eng_now.sound != (g_eng_saved.sound ? g_eng_saved.sound : 1)) {
        /* Modern <-> Surround; Surround -> Original turns the rear speakers off at once too */
        g_eng_now.sound = g_eng_saved.sound ? g_eng_saved.sound : 1;
        ncp_mx_set_surround(g_eng_now.sound == 2);
        ncp_log("port_menu: surround %s from now on", g_eng_now.sound == 2 ? "on" : "off");
    }
    return 1;
}

static void port_menu_switch(int row)
{
    /* a Classic run keeps the two fight fixes out (the other rows' patches are simply not in) */
    if (g_mode == 1 && (row == ROW_HIT || row == ROW_COMBO))
        return;
    switch (row) {
    case ROW_HIT:
        if (!hit_counter_set(!g_hit_on))
            return;
        port_menu_save("patches", "hit_counter", g_hit_on);
        break;
    case ROW_COMBO:
        if (!combo_29_set(!g_combo_on))
            return;
        port_menu_save("patches", "combo_29", g_combo_on);
        break;
    case ROW_FPS:
        g_cap_fps = ncp_next_fps(g_cap_fps);
        if (g_cap_on)
            ncp_timing_init(g_cap_fps);
        port_menu_save("timing", "fps", g_cap_fps);
        break;
    case ROW_CRASH:
        g_crash_fallback = !g_crash_fallback;
        port_menu_save("video", "crash_fallback", g_crash_fallback);
        break;
    case ROW_ADREN:
        if (!g_adren_hooked)
            return;
        g_adren_off = !g_adren_off;
        port_menu_save("game", "adrenaline", !g_adren_off);
        break;
    case ROW_HINTS:
        if (!g_hints_hooked || !combo_hints_set((g_hints_mode + 1) % 3))
            return;
        port_menu_save("game", "combo_hints", g_hints_mode);
        break;
    case ROW_FIGHT:
        if (!g_fight_hooked || !fight_view_set(!g_fight_full))
            return;
        port_menu_save("game", "fight_view", g_fight_full);
        break;
    case ROW_JEASY:
        if (!g_jeasy_hooked)
            return;
        g_jeasy_on = !g_jeasy_on;
        port_menu_save("game", "japan_easy", g_jeasy_on);
        break;
    case ROW_JUP:
        if (!g_jup_hooked)
            return;
        g_jup_on = !g_jup_on;
        if (!g_jup_on)
            g_jup_spare = 0;
        else
            jup_level_start();
        port_menu_save("game", "japan_upgrades", g_jup_on);
        break;
    case ROW_BLOOD:
        if (!g_black_hooked)
            return;
        black_blood_set(!g_black_on);
        port_menu_save("game", "blood", g_black_on);
        break;
    case ROW_KIT:
        if (!g_kit_hooked)
            return;
        g_kit_on = !g_kit_on;
        port_menu_save("game", "level_kit", g_kit_on);
        break;
    case ROW_GALLERY:                          /* the nameless cheat's flag, for one new game */
        if (!NC10_game_pref)
            return;
        NC10_game_pref[1] ^= 0x4000;
        g_gallery_once = (NC10_game_pref[1] & 0x4000) != 0;
        ncp_log("port_menu: the developers' gallery %s", NC10_game_pref[1] & 0x4000 ?
                "opens at the next new game" : "is off");
        break;
    case ROW_ATR:                              /* hooked only from a start with it on */
        g_atr_on = !g_atr_on;                  /* the test value 2 becomes 0 */
        port_menu_save("game", "atr_item", g_atr_on);
        break;
    case ROW_TOP:
        if (!g_top_hooked)
            return;
        top_down_set(!g_top_on);
        port_menu_save("game", "top_down", g_top_on);
        break;
    case ROW_GAT:
        if (!g_gat_hooked)
            return;
        gat_set(!g_gat_on);
        port_menu_save("game", "gat_gun", g_gat_on);
        break;
    case ROW_SCARE:                            /* read at every level start */
        g_scares_on = !g_scares_on;
        port_menu_save("game", "scares", g_scares_on);
        break;
    case ROW_PROG:                             /* read at every hit and pick-up */
        g_prog_on = !g_prog_on;
        port_menu_save("game", "progression", g_prog_on);
        break;
    case ROW_PARRY:                            /* read at every hit */
        g_parry_on = !g_parry_on;
        port_menu_save("game", "parry", g_parry_on);
        break;
    case ROW_MANCHE:                           /* for the next new game, as the gallery row */
        /* Off -> Next New Game (Ignatius) -> As Crowley (when his map 23 is built) -> Off;
           the hero choice is kept as [game] manche_hero */
        if (!g_manche_hooked || !manche_ready())
            return;
        if (!g_manche_armed) {
            g_manche_armed = 1;
            g_manche_map = MANCHE_MAP;
            port_menu_save("game", "manche_hero", 0);
        } else if (g_manche_map == MANCHE_MAP && manche_hero_built()) {
            g_manche_map = MANCHE_MAP + 1;
            port_menu_save("game", "manche_hero", 1);
        } else
            g_manche_armed = 0;
        ncp_log("port_menu: the recreated Manche Tube %s", !g_manche_armed ? "is off" :
                g_manche_map != MANCHE_MAP ? "opens at the next new game, with Crowley as the hero" :
                "opens at the next new game");
        break;
    case ROW_ASSIST:                           /* read at every hit */
        g_assist = (g_assist + 1) % 3;
        port_menu_save("game", "assist", g_assist);
        break;
    case ROW_SHAKE:                            /* read every frame of a quake */
        g_shake = g_shake >= 100 ? 25 : g_shake > 0 ? 0 : 100;
        port_menu_save("access", "shake", g_shake);
        break;
    case ROW_SUBS:                             /* the next movie */
        g_sub_on = !g_sub_on;
        port_menu_save("access", "subtitles", g_sub_on);
        break;
    case ROW_VIB:                              /* every frame (needs the gamepad patch at start) */
        g_vib_percent = g_vib_percent >= 100 ? 50 : g_vib_percent > 0 ? 0 : 100;
        port_menu_save("input", "vibration", g_vib_percent);
        break;
    case ROW_STICK:                            /* every frame */
        g_pad_analog = !g_pad_analog;
        port_menu_save("input", "analog", g_pad_analog);
        break;
    case ROW_START:                            /* every frame */
        g_pad_start_pause = !g_pad_start_pause;
        port_menu_save("input", "start_pauses", g_pad_start_pause);
        break;
    case ROW_COMP:                             /* at once */
        if (!g_comp_hooked)
            return;
        comp_set(!g_comp_on);
        port_menu_save("game", "companion", g_comp_on);
        break;
    case ROW_COMP_MODE:                        /* at once */
        g_comp_mode = (g_comp_mode + 1) % 3;
        port_menu_save("game", "companion_mode", g_comp_mode);
        break;
    case ROW_PARTNER:                          /* from the next level (or restart) */
        g_partner_on = !g_partner_on;
        port_menu_save("game", "partner", g_partner_on);
        break;
    case ROW_COMP_REV:                         /* from the next level (or restart) */
        g_comp_revives = (g_comp_revives + 1) % 4;
        port_menu_save("game", "companion_revives", g_comp_revives);
        break;
    case ROW_MODE:                             /* Custom, Classic, Enhanced: from the next start */
        g_mode_saved = (g_mode_saved + 1) % 3;
        port_menu_save("game", "mode", g_mode_saved);
        break;
    case ROW_PIC: case ROW_BLEND: case ROW_MOTION: case ROW_SOUND: case ROW_QSAVE: case ROW_ORIGINAL:
    case ROW_SHARP: case ROW_HUD:
        if (!eng_switch(row))
            return;
        break;
    default:
        return;
    }
    /* the menu sound, as build_menu_action plays it (GT_IntPlaySound) */
    ((void(__fastcall *)(int, int, int, int))(ULONG_PTR)0x420C20)(*(SHORT *)(ULONG_PTR)0x8F1834,
                                                                  0x2FFF, 2, 0);
    port_menu_texts();
}

/* A page's rows measured again after their texts changed (portmenu.h ncp_text_width): the game
   lays a menu out only when it opens, so a longer text grew to the right only and a selected
   row (drawn larger) could run off the screen */
static void port_menu_center(int page)
{
    const unsigned char *glyph = (const unsigned char *)(ULONG_PTR)0x4BB550;
    int hires = NC10_game_pref && (NC10_game_pref[0] & 0x20000000) != 0, i;
    BYTE *e;

    if (page < 0 || page >= PAGES || !g_page_list[page])
        return;
    for (i = 0; i < PAGE_SLOTS; i++) {
        int w;
        if (g_page_rows[page][i] < 0)
            continue;
        e = (BYTE *)(ULONG_PTR)(g_page_list[page] + (PORT_FIRST_ROW + i) * MENU_ENTRY);
        w = ncp_text_width(glyph, g_port_text[g_page_rows[page][i]], hires);
        *(SHORT *)(e + 0xC) = (SHORT)w;
        *(SHORT *)(e + 0xA) = (SHORT)ncp_center_x(hires ? 640 : 320, w);
    }
}

static void port_menu_after_action(LONG before, unsigned keys)
{
    LONG now = NC10_menu_now;

    int page;

    if (now != PORT_MENU && now != MORE_MENU && now != EXTRA_MENU && now != FOURTH_MENU &&
        now != FIFTH_MENU && now != SIXTH_MENU && now != SEVENTH_MENU && now != EIGHTH_MENU)
        return;
    page = now == MORE_MENU ? 1 : now == EXTRA_MENU ? 2 : now == FOURTH_MENU ? 3 :
           now == FIFTH_MENU ? 4 : now == SIXTH_MENU ? 5 : now == SEVENTH_MENU ? 6 :
           now == EIGHTH_MENU ? 7 : 0;
    if (before != now) {
        /* just opened: page 1 comes back to where it was opened from (page 2 always to page 1) */
        if (now == PORT_MENU && (before == 3 || before == 25)) {
            DWORD *back_row = (DWORD *)(ULONG_PTR)(PORT_LIST + 8 * MENU_ENTRY);
            *(SHORT *)(MENU_RECORD(PORT_MENU) + 6) = (SHORT)before;
            back_row[0] = before == 3 ? TEXT_BACK_3 : TEXT_BACK_25;
            ((SHORT *)back_row)[7] = (SHORT)before;            /* +14: target */
        }
        port_menu_texts();
        port_menu_center(page);
        return;
    }
    if (keys & (KEY_CONFIRM | KEY_LEFT | KEY_RIGHT)) {
        int slot = *(SHORT *)(MENU_RECORD(now) + 10) - PORT_FIRST_ROW;
        if (slot >= 0 && slot < PAGE_SLOTS && g_page_rows[page][slot] >= 0) {
            port_menu_switch(g_page_rows[page][slot]);
            port_menu_center(page);
        }
    }
}

/* In place of the two calls of build_menu_action (the menus outside a level, 0x434588, and the
   pause menus, 0x43787F): the call, then music_volume's sliders and port_menu's rows. */
static void __fastcall menu_action_hook(void *menu, unsigned keys)
{
    LONG before = NC10_menu_now;

    ((void(__fastcall *)(void *, unsigned))(ULONG_PTR)0x434600)(menu, keys);
    if (g_music_menu_on)
        music_after_action();
    if (g_port_menu_on)
        port_menu_after_action(before, keys);
    if (g_restart_on)
        restart_after_action(before);
    if (g_rec_on)
        rec_after_action(before, keys);
}

static int menu_hook_install(void)
{
    static const BYTE c2[5] = {0xE8, 0x73, 0x00, 0x00, 0x00};      /* 0x434588 call build_menu_action */
    static const BYTE c3[5] = {0xE8, 0x7C, 0xCD, 0xFF, 0xFF};      /* 0x43787F */

    if (g_menu_hooked)
        return 1;
    if (!patch_code(0x434588, c2, 5, 0xE8, (void *)(ULONG_PTR)menu_action_hook) ||
        !patch_code(0x43787F, c3, 5, 0xE8, (void *)(ULONG_PTR)menu_action_hook))
        return 0;
    g_menu_hooked = 1;
    return 1;
}

static void menu_row_set(DWORD at, DWORD text, DWORD flags, SHORT target)
{
    DWORD *e = (DWORD *)(ULONG_PTR)at;

    memset(e, 0, MENU_ENTRY);
    e[0] = text;
    e[1] = flags;
    ((SHORT *)e)[7] = target;                                  /* +14 */
}

/* The gallery row sets the nameless cheat's flag for one game: once a level has started (the
   gallery, since PSX_main chose it already) the port clears the flag again, but only if the port
   set it (the cheat menu's own entry stays as the player left it). Leaving the gallery does not
   read the flag (result 7 goes on with chtlevel). */
static void gallery_level_start(void)
{
    if (g_gallery_once && NC10_game_pref) {
        NC10_game_pref[1] &= ~(DWORD)0x4000;
        g_gallery_once = 0;
        ncp_log("port_menu: the gallery flag cleared again at the level start");
    }
}

static int apply_port_menu(HMODULE exe)
{
    const DWORD *r25 = (const DWORD *)(ULONG_PTR)M25_ROW7, *r3 = (const DWORD *)(ULONG_PTR)M3_ROW5;
    const DWORD *list = (const DWORD *)(ULONG_PTR)PORT_LIST;
    BYTE *rec = MENU_RECORD(PORT_MENU), *more = MENU_RECORD(MORE_MENU), *extra = MENU_RECORD(EXTRA_MENU);
    const DWORD *mlist = (const DWORD *)(ULONG_PTR)MORE_LIST, *xlist = (const DWORD *)(ULONG_PTR)EXTRA_LIST;
    int i, page;
    (void)exe;

    /* the rows it takes, checked before anything is changed */
    if (*(DWORD *)rec != PORT_LIST || *(SHORT *)(rec + 4) != 9 || *(SHORT *)(rec + 6) != 25 ||
        r25[0] != EMPTY_TEXT || r25[1] != 0 || r3[0] != EMPTY_TEXT || r3[1] != 0 ||
        list[8 * 7] != TEXT_BACK_25 || list[8 * 7 + 1] != 0x20000004) {
        ncp_log("  the menu rows are not what the patch expects: not changed");
        return 0;
    }
    for (i = 0; i < 4; i++)
        if (list[7 * i] != EMPTY_TEXT || list[7 * i + 1] != 0) {
            ncp_log("  menu 26 row %d is not empty: not changed", i);
            return 0;
        }
    if (*(DWORD *)more != MORE_LIST || *(SHORT *)(more + 4) != 9 || *(SHORT *)(more + 6) != 25 ||
        mlist[8 * 7] != TEXT_BACK_25 || mlist[8 * 7 + 1] != 0x20000004) {
        ncp_log("  menu 27 is not what the patch expects: not changed");
        return 0;
    }
    if (!menu_hook_install() || !on_level_start(gallery_level_start))
        return 0;
    /* build_menu_prim 0x436B5D "cmp current_menu, 25h": menu 37 was the analog stick calibration,
       which sends the player straight back (set_menu_disp(0x20)) when the pad is not analog, as
       on every PC. The PC never opens it; for page 3 the test becomes "menu -1" (never true) */
    {
        static const BYTE m37[1] = {0x25}, never[1] = {0xFF};
        if (!patch_raw(0x436B63, m37, never, 1))
            return 0;
    }
    /* menu 35, the old "Choose Level" box: Enter there starts the chosen level (build_menu_action
       0x43464D "cmp ecx, 23h"); for page 4 that test also becomes "menu -1". Its record gets the
       port's nine-row list (it had three), with page 3 as the way back */
    {
        static const BYTE m35[1] = {0x23}, never[1] = {0xFF};
        BYTE *four = MENU_RECORD(FOURTH_MENU);
        if (*(SHORT *)(four + 4) != 3 || *(SHORT *)(four + 6) != 0xFF) {
            ncp_log("  menu 35 is not what the patch expects: not changed");
            return 0;
        }
        if (!patch_raw(0x43464F, m35, never, 1))
            return 0;
        g_page_list[3] = (DWORD)(ULONG_PTR)g_fourth_list;
        *(DWORD *)four = g_page_list[3];
        *(SHORT *)(four + 4) = 9;
        *(SHORT *)(four + 6) = EXTRA_MENU;
    }
    /* menu 24, the third password screen (no menu leads to it; no code tests its number:
       CONFIRMED as code, menus.md 7), becomes page 5 with its own nine rows written over */
    {
        BYTE *five = MENU_RECORD(FIFTH_MENU);
        if (*(DWORD *)five != FIFTH_LIST || *(SHORT *)(five + 4) != 9 || *(SHORT *)(five + 6) != 10) {
            ncp_log("  menu 24 is not what the patch expects: not changed");
            return 0;
        }
        *(SHORT *)(five + 6) = FOURTH_MENU;
        *(SHORT *)(five + 10) = PORT_FIRST_ROW;
    }
    /* menu 7, Move Screen (unreachable), becomes page 6 with the port's nine rows */
    {
        BYTE *six = MENU_RECORD(SIXTH_MENU);
        if (*(DWORD *)six != SIXTH_LIST || *(SHORT *)(six + 4) != 7 || *(SHORT *)(six + 6) != 3) {
            ncp_log("  menu 7 is not what the patch expects: not changed");
            return 0;
        }
        g_page_list[5] = (DWORD)(ULONG_PTR)g_sixth_list;
        *(DWORD *)six = g_page_list[5];
        *(SHORT *)(six + 4) = 9;
        *(SHORT *)(six + 6) = FIFTH_MENU;
        *(SHORT *)(six + 10) = PORT_FIRST_ROW;
    }
    /* menu 13, the PS1's second control page (no entry leads to it), becomes page 7. The one
       code test of its number (init_menu_sel's end, 0x4340B3 "cmp eax, 0Dh": menus 12 and 13 get
       no cursor flag when no row is chosen) becomes "menu -1" too, so it opens like the others */
    {
        static const BYTE m13[1] = {0x0D}, never[1] = {0xFF};
        BYTE *seven = MENU_RECORD(SEVENTH_MENU);
        if (*(DWORD *)seven != SEVENTH_LIST || *(SHORT *)(seven + 4) != 8 || *(SHORT *)(seven + 6) != 1) {
            ncp_log("  menu 13 is not what the patch expects: not changed");
            return 0;
        }
        if (!patch_raw(0x4340B5, m13, never, 1))
            return 0;
        g_page_list[6] = (DWORD)(ULONG_PTR)g_seventh_list;
        *(DWORD *)seven = g_page_list[6];
        *(SHORT *)(seven + 4) = 10;
        *(SHORT *)(seven + 6) = SIXTH_MENU;
        *(SHORT *)(seven + 10) = PORT_FIRST_ROW;
    }
    /* menu 12, the PS1's first control page (no entry leads to it), becomes page 8 with its own
       rows written over (nine of its ten shown). Its one code test, init_menu_sel's "cmp eax,
       0Ch" at 0x4340AE (as menu 13's beside it), becomes "menu -1" too */
    {
        static const BYTE m12[1] = {0x0C}, never[1] = {0xFF};
        BYTE *eight = MENU_RECORD(EIGHTH_MENU);
        if (*(DWORD *)eight != EIGHTH_LIST || *(SHORT *)(eight + 4) != 10 || *(SHORT *)(eight + 6) != 1) {
            ncp_log("  menu 12 is not what the patch expects: not changed");
            return 0;
        }
        if (!patch_raw(0x4340B0, m12, never, 1))
            return 0;
        *(SHORT *)(eight + 4) = 9;
        *(SHORT *)(eight + 6) = SEVENTH_MENU;
        *(SHORT *)(eight + 10) = PORT_FIRST_ROW;
    }
    eng_read();
    g_crash_fallback = (int)GetPrivateProfileIntA("video", "crash_fallback", 0, ncp_ini);
    port_menu_texts();
    if (*(DWORD *)extra != EXTRA_LIST || *(SHORT *)(extra + 4) != 9 || *(SHORT *)(extra + 6) != 25 ||
        xlist[8 * 7] != TEXT_ACCEPT_37) {
        ncp_log("  menu 37 is not what the patch expects: not changed");
        return 0;
    }
    for (page = 0; page < PAGES; page++) {
        DWORD at = g_page_list[page];
        int first = 1;
        menu_row_set(at, (DWORD)(ULONG_PTR)(page == 7 ? g_eighth_title :
                                            page == 6 ? g_seventh_title :
                                            page == 5 ? g_sixth_title : page == 4 ? g_fifth_title :
                                            page == 3 ? g_fourth_title :
                                            page == 2 ? g_extra_title :
                                            page ? g_more_title : g_port_title),
                     0x20000000, 0);
        menu_row_set(at + MENU_ENTRY, EMPTY_TEXT, 0, 0);
        for (i = 0; i < PAGE_SLOTS; i++) {
            int row = g_page_rows[page][i];
            DWORD e = at + (PORT_FIRST_ROW + i) * MENU_ENTRY;
            if (row >= 0) {
                menu_row_set(e, (DWORD)(ULONG_PTR)g_port_text[row], first ? 0x12 : 0x02, 0);
                first = 0;                                     /* 0x12: selectable, cursor here */
            } else
                menu_row_set(e, EMPTY_TEXT, 0, 0);
        }
    }
    /* page 1's row 7 opens page 2; page 2's last row and back link lead to page 1 */
    menu_row_set(PORT_LIST + 7 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_more_link, 0x06, MORE_MENU);
    menu_row_set(MORE_LIST + 8 * MENU_ENTRY, TEXT_BACK_3, 0x20000004, PORT_MENU);
    *(SHORT *)(more + 6) = PORT_MENU;
    /* page 2's row 7 opens page 3; page 3's last row and back link lead to page 2 */
    menu_row_set(MORE_LIST + 7 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_extra_link, 0x06, EXTRA_MENU);
    menu_row_set(EXTRA_LIST + 8 * MENU_ENTRY, TEXT_BACK_3, 0x20000004, MORE_MENU);
    *(SHORT *)(extra + 6) = MORE_MENU;
    /* page 3's row 7 opens page 4; page 4's last row leads back to page 3 */
    menu_row_set(EXTRA_LIST + 7 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_fourth_link, 0x06, FOURTH_MENU);
    menu_row_set(g_page_list[3] + 8 * MENU_ENTRY, TEXT_BACK_3, 0x20000004, EXTRA_MENU);
    /* page 4's row 7 opens page 5; page 5's last row leads back to page 4 */
    menu_row_set(g_page_list[3] + 7 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_fifth_link, 0x06, FIFTH_MENU);
    menu_row_set(FIFTH_LIST + 8 * MENU_ENTRY, TEXT_BACK_3, 0x20000004, FOURTH_MENU);
    /* page 5's row 7 opens page 6; page 6's last row leads back to page 5 */
    menu_row_set(FIFTH_LIST + 7 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_sixth_link, 0x06, SIXTH_MENU);
    menu_row_set(g_page_list[5] + 8 * MENU_ENTRY, TEXT_BACK_3, 0x20000004, FIFTH_MENU);
    /* page 6's row 7 opens page 7; page 7's last row leads back to page 6 */
    menu_row_set(g_page_list[5] + 7 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_seventh_link, 0x06, SEVENTH_MENU);
    /* page 7 has ten rows: row 8 opens page 8, row 9 leads back to page 6; page 8's last row
       leads back to page 7 */
    menu_row_set(g_page_list[6] + 8 * MENU_ENTRY, (DWORD)(ULONG_PTR)g_eighth_link, 0x06, EIGHTH_MENU);
    menu_row_set(g_page_list[6] + 9 * MENU_ENTRY, TEXT_BACK_3, 0x20000004, SIXTH_MENU);
    menu_row_set(EIGHTH_LIST + 8 * MENU_ENTRY, TEXT_BACK_3, 0x20000004, SEVENTH_MENU);
    menu_row_set(M25_ROW7, (DWORD)(ULONG_PTR)g_port_link, 0x06, PORT_MENU);   /* selectable goto */
    menu_row_set(M3_ROW5, (DWORD)(ULONG_PTR)g_port_link, 0x06, PORT_MENU);
    g_port_menu_on = 1;
    ncp_log("  menus 25 and 3: \"Port Options\" opens menu 26, whose \"More Options\" opens menu "
            "27; %d switches (now: %s, %s, %s, %s, %s; %s, %s, %s, %s, %s)", PORT_ROWS, g_port_text[0], g_port_text[1], g_port_text[2],
            g_port_text[3], g_port_text[ROW_MODE], g_port_text[4], g_port_text[5], g_port_text[6],
            g_port_text[7], g_port_text[8]);
    ncp_log("  menu 27's \"Extra Options\" opens menu 37 (%s, %s, %s, %s)", g_port_text[ROW_BLOOD],
            g_port_text[ROW_GAT], g_port_text[ROW_TOP], g_port_text[ROW_ATR]);
    ncp_log("  and %s; its \"New & More\" opens menu 35 (%s, %s, %s, %s, %s)", g_port_text[ROW_GALLERY],
            g_port_text[ROW_KIT], g_port_text[ROW_SCARE], g_port_text[ROW_PROG], g_port_text[ROW_PARRY],
            g_port_text[ROW_MANCHE]);
    ncp_log("  menu 7's \"Modern Engine\" opens menu 13 (%s, %s, %s, %s, %s, %s)", g_port_text[ROW_PIC],
            g_port_text[ROW_BLEND], g_port_text[ROW_MOTION], g_port_text[ROW_SOUND],
            g_port_text[ROW_QSAVE], g_port_text[ROW_ORIGINAL]);
    ncp_log("  menu 13's \"Modern Picture\" opens menu 12 (%s, %s)", g_port_text[ROW_SHARP],
            g_port_text[ROW_HUD]);
    return 1;
}

/* ------------------------------------------------------------------ the patch list */

/* ------------------------------------------------------------------ limits (limit adjuster) */

/* The engine's fixed limits, lifted one at a time (docs/engine/limits.md). Like a limit
   adjuster for other games: the game's own tables and pools are replaced by larger ones the
   port allocates, and every place that names the old size is rewritten.

   1. The memory pool (MMU_InitHeap, 0x4016C0). Everything a level loads (the unpacked .004,
      the sounds, the run-time lists) comes from one pool of 4,000,000 bytes, which
      MMU_InitHeap takes from the LS allocator (LS_GetMem) and gives back (LS_Release) before
      each level. Runs "heap 1" and "heap 2" (Chelsea, Highgate Cemetery) left 3,003,784 and
      2,821,868 of the 4,000,000 bytes free once the level was loaded. The port gives the pool a block of its own, [limits] heap_mb (64 by
      default; 0 = the game's own 4,000,000 bytes), allocated once and kept, and writes that
      size into the three places that hold it: the request (0x4016DD), the first free block's
      size (0x40172B, the size less the 0x1C-byte list head) and the free counter (0x401738). */
static DWORD g_heap_size;
static void *g_heap_block;

static void *__fastcall lim_heap_get(DWORD size)
{
    (void)size;
    return g_heap_block;
}

static void __fastcall lim_heap_release(void *block)
{
    (void)block;                                  /* kept for the next level */
}

/* 2. The animation directory. A level names its animations in 192 slots of game_data
      (+0x0F00, 0x8EB440); the loader fixes each slot's links (0x420276-0x420290) and
      GT_AskNewAnim (0x402480) finds an animation by its 8-byte name there (a character's move
      table holds names). Nothing else reads the directory (CONFIRMED: the only two references
      to 0x8EB440 in NC.EXE). The port's extension: slot 191, which no level uses (the fullest
      has 157), may link to a header shaped as an animation record the game can fix harmlessly
      (name "NCPXANM", no keys, events or channels, no links), followed by
        +0x24 u32 count, +0x28 u32 state (0: links, 1: fixed), +0x2C count links to ANM records.
      GT_AskNewAnim is replaced by a search of the 192 slots and then of that list; the list's
      links are fixed by the game's own add_lffcd_file_ANM the first time it is searched after
      a level load (each level's data is fresh, with state 0). Written by tools/level/extend.py. */
#define LIM_ANM_DIR   ((BYTE **)(ULONG_PTR)0x8EB440)
#define LIM_ANM_SLOTS 192
static LONG g_lim_ext_notes;

static BYTE *__fastcall lim_ask_anim(const DWORD *name)
{
    BYTE **dir = LIM_ANM_DIR, *ext;
    DWORD *list, n, i;
    int k;

    for (k = 0; k < LIM_ANM_SLOTS; k++)
        if (dir[k] && ((DWORD *)dir[k])[0] == name[0] && ((DWORD *)dir[k])[1] == name[1])
            return dir[k];
    ext = dir[LIM_ANM_SLOTS - 1];
    if (!ext || memcmp(ext, "NCPXANM", 8) != 0)
        return NULL;
    n = *(DWORD *)(ext + 0x24);
    list = (DWORD *)(ext + 0x2C);
    if (*(DWORD *)(ext + 0x28) == 0) {
        for (i = 0; i < n; i++)
            if (list[i])
                ((void(__fastcall *)(DWORD *))(ULONG_PTR)0x41FA30)(&list[i]);  /* add_lffcd_file_ANM */
        *(DWORD *)(ext + 0x28) = 1;
        if (InterlockedIncrement(&g_lim_ext_notes) <= 20)
            ncp_log("limits: this level has %lu more animations (the extension directory)", n);
    }
    for (i = 0; i < n; i++)
        if (list[i] && ((DWORD *)(ULONG_PTR)list[i])[0] == name[0] &&
            ((DWORD *)(ULONG_PTR)list[i])[1] == name[1])
            return (BYTE *)(ULONG_PTR)list[i];
    return NULL;
}

static int lim_apply_anims(void)
{
    static const BYTE ask[8] = {0x53, 0x56, 0x57, 0xBA, 0x40, 0xB4, 0x8E, 0x00};

    if (!patch_jump(0x402480, ask, 8, (void *)(ULONG_PTR)lim_ask_anim))
        return 0;
    ncp_log("  animations: 192 slots and any number more through the extension directory (slot 191)");
    return 1;
}

/* Phase 8 step 1: the character table (docs/engine/limits.md section 5). game_data +0x130
   (0x8EA670) holds 41 links copied from the level's .003: creatures 0-39, then the hero (slot 40,
   the same record as game_data +0). Every one of the 54 instructions that names the table
   (chartab_sites.h) is pointed at a larger table of ours with the same order: creatures 0 to
   capacity-1 (the first 40 keep their numbers: level scripts name creatures by slot), the hero
   last. The table is filled from the file's right after the .003 block is copied in
   (load_ffcd_file 0x4200BC), so the loader's own link fix-ups and flag loops run on it, and cleared
   with game_data (0x425F08, 0x425F48). [limits] characters = capacity (40-127; 0 = the game's own
   table). The 127 cap: the count compare at 0x4205B4 has a one-byte operand. */
typedef struct {
    DWORD at;
    BYTE len;
    BYTE bytes[8];
    BYTE off;
    BYTE kind;
} CT_SITE;
enum { CT_BASE, CT_FIRST4, CT_CREND, CT_END };
typedef struct {
    DWORD at;
    BYTE len;
    BYTE bytes[8];
    BYTE off;
    BYTE kind;
    short slot;
} OB_SITE;
enum { OB_LEVEL, OB_END, OB_TEMPLATE, OB_ALLEND };
#include "chartab_sites.h"

#define CT_FILE ((BYTE *const *)(ULONG_PTR)0x8EA670)
static BYTE *g_pl_store[3][128];   /* the three per-frame lists, moved with the table */
static int g_tp_n;                 /* the model pool's size (below) */
static BYTE *g_ct_store[128];
static int g_ct_cap = 40;      /* creature slots; the hero is at [g_ct_cap] */

/* The object table (limits.md section 6): 0x8EAD54, the level's objects in slots 0-319, the 43
   effect templates in 320-362. Moved with [limits] objects = N level slots (320-2048): ours keeps
   the order, level objects 0 to N-1 (the file's 320 first, then the extension list's), the
   templates after them. */
#define OB_FILE ((BYTE *const *)(ULONG_PTR)0x8EAD54)
#define OB_MAX 2048
static BYTE *g_ob_store[OB_MAX + 43];
static int g_ob_cap;                /* 0: the game's own table */
static int g_ob_shift;              /* g_ob_cap - 320: where the templates moved */
static int g_ct_on;

static void __cdecl ct_fill(void)
{
    if (g_ct_on) {
        memset(g_ct_store, 0, sizeof g_ct_store);
        memcpy(g_ct_store, CT_FILE, 40 * sizeof(BYTE *));
        g_ct_store[g_ct_cap] = CT_FILE[40];
    }
    if (g_ob_cap) {
        memset(g_ob_store, 0, sizeof g_ob_store);
        memcpy(g_ob_store, OB_FILE, 320 * sizeof(BYTE *));
        memcpy(g_ob_store + g_ob_cap, OB_FILE + 320, 43 * sizeof(BYTE *));
    }
}

static void __cdecl ct_clear(void)
{
    g_tp_n = 0;
    memset(g_ct_store, 0, sizeof g_ct_store);
    memset(g_ob_store, 0, sizeof g_ob_store);
}

/* in place of "mov ecx, eax; call GTfree" after the .003 block is copied to game_data */
static __declspec(naked) void ct_fill_stub(void)
{
    __asm {
        pushad
        call ct_fill
        popad
        mov ecx, eax
        push 0x4207C0          ; GTfree, returning to the caller's next instruction
        ret
    }
}

/* Creatures past 40: the extension record NCPXANM (animation directory slot 191, already an
   address here: the loader's animation loop runs before its character loop) may carry, after its
   animation list, "u32 count, count file-relative links" (tools/level/extend.py add_creatures).
   They go into slots 40 and up just before the loader's character loop (0x420309), which then
   fixes them up and clears their flags like the file's own. */
static LONG g_ct_notes;

/* More models per creature type (limits.md section 5). Each type has 4 model instances ("trees")
   in game_data's table at 0x8EA714 (38 types x 4 x {tree, owner}); a creature acts and is drawn
   only while it holds one (GT_People_Ask_Tree). Extra instances come from the extension record's
   third list (u32 count, then count {u32 type, u32 tree link}; extend.py add_models) and wait in
   this pool. When a type's 4 are taken, ask/free put a pool instance into the row's entry 0 for
   the length of a call to the original routine, so the game's own code does the work. */
typedef struct {
    BYTE *tree;
    BYTE *owner;
    BYTE type;
} TP_ENTRY;
#define TP_MAX 1024
static TP_ENTRY g_tp[TP_MAX];
#define TP_ROW(type) ((DWORD *)(ULONG_PTR)(0x8EA714 + 0x20 * (DWORD)(type)))

static void __cdecl ct_ext(void)
{
    BYTE *ext = ((BYTE **)(ULONG_PTR)0x8EB440)[191];
    DWORD n, m, size, i, room, k, at;
    const DWORD *list;

    g_tp_n = 0;
    if (!ext || memcmp(ext, "NCPXANM", 8) != 0)
        return;
    n = *(DWORD *)(ext + 0x24);
    size = *(WORD *)(ext + 0x0C);
    if (size < 0x2C + 4 * n + 4)
        return;                                     /* animations only */
    m = *(DWORD *)(ext + 0x2C + 4 * n);
    list = (const DWORD *)(ext + 0x2C + 4 * n + 4);
    room = (DWORD)(g_ct_cap - 40);
    for (i = 0; i < m && i < room; i++)
        g_ct_store[40 + i] = (BYTE *)(ULONG_PTR)list[i];
    if (m && InterlockedIncrement(&g_ct_notes) <= 40)
        ncp_log("limits: this level has %lu more creatures (the extension list): %lu in slots 40-%lu%s",
                m, i, 39 + i, i < m ? "; the rest left out ([limits] characters too small)" : "");
    at = 0x2C + 4 * n + 4 + 4 * m;                      /* the model list, if the record has one */
    if (size < at + 4)
        return;
    k = *(DWORD *)(ext + at);
    for (i = 0; i < k && g_tp_n < TP_MAX; i++) {
        DWORD *pair = (DWORD *)(ext + at + 4 + 8 * i);
        if (pair[0] >= 38 || !pair[1])
            continue;
        ((void(__fastcall *)(DWORD *))(ULONG_PTR)0x41FB20)(&pair[1]);   /* add_lffcd_file_MY_TREE */
        g_tp[g_tp_n].tree = (BYTE *)(ULONG_PTR)pair[1];
        g_tp[g_tp_n].owner = NULL;
        g_tp[g_tp_n].type = (BYTE)pair[0];
        g_tp_n++;
    }
    if (InterlockedIncrement(&g_ct_notes) <= 40)
        ncp_log("limits: this level has %lu more creature models (the extension list), %d taken", k, g_tp_n);
}

/* The originals' first 7 bytes, then on into them (__fastcall, ecx = the character). */
static __declspec(naked) int tp_ask_orig(void)
{
    __asm {
        push ebp
        push esi
        mov esi, ecx
        xor eax, eax
        push edi
        push 0x43D247
        ret
    }
}

static __declspec(naked) void tp_free_orig(void)
{
    __asm {
        push ebx
        push ebp
        push esi
        mov esi, ecx
        xor eax, eax
        push 0x43D387
        ret
    }
}

static int __fastcall tp_ask(BYTE *p)
{
    int i, r;
    BYTE type = p[0x388];
    DWORD *row, r0, r1;

    for (i = 0; i < g_tp_n; i++)
        if (g_tp[i].owner == p && g_tp[i].type == type)
            return 1;
    r = ((int(__fastcall *)(BYTE *))(ULONG_PTR)tp_ask_orig)(p);
    if (r || type >= 38)
        return r;
    for (i = 0; i < g_tp_n; i++)
        if (!g_tp[i].owner && g_tp[i].type == type)
            break;
    if (i == g_tp_n)
        return 0;
    row = TP_ROW(type);
    r0 = row[0];
    r1 = row[1];
    row[0] = (DWORD)(ULONG_PTR)g_tp[i].tree;
    row[1] = 0;
    r = ((int(__fastcall *)(BYTE *))(ULONG_PTR)tp_ask_orig)(p);
    row[0] = r0;
    row[1] = r1;
    if (r) {
        static LONG notes;
        g_tp[i].owner = p;
        if (InterlockedIncrement(&notes) <= 60) {
            int k, held = 0;
            for (k = 0; k < g_tp_n; k++)
                held += g_tp[k].owner != NULL;
            ncp_log("limits: a type-%u creature takes extra model %d (the type's 4 are in use; %d extra in use)",
                    (unsigned)type, i, held);
        }
    }
    return r;
}

static void __fastcall tp_free(BYTE *p)
{
    BYTE *tree = *(BYTE **)(p + 0x20);
    int i;
    DWORD *row, r0, r1;

    for (i = 0; tree && i < g_tp_n; i++)
        if (g_tp[i].tree == tree && g_tp[i].type == p[0x388])
            break;
    if (!tree || i >= g_tp_n || p[0x388] >= 38) {
        ((void(__fastcall *)(BYTE *))(ULONG_PTR)tp_free_orig)(p);
        return;
    }
    row = TP_ROW(p[0x388]);
    r0 = row[0];
    r1 = row[1];
    row[0] = (DWORD)(ULONG_PTR)tree;
    row[1] = (DWORD)(ULONG_PTR)p;
    ((void(__fastcall *)(BYTE *))(ULONG_PTR)tp_free_orig)(p);
    row[0] = r0;
    row[1] = r1;
    g_tp[i].owner = NULL;
}

/* make_game_trap (0x43D0A0, ecx = a type) scales the type's 4 models; the pool's too. */
static void __fastcall tp_trap(int type)
{
    int i;
    ((void(__fastcall *)(int))(ULONG_PTR)0x43D0A0)(type);
    for (i = 0; i < g_tp_n; i++)
        if (g_tp[i].type == type)
            ((void(__fastcall *)(BYTE *, int))(ULONG_PTR)0x43CE60)(g_tp[i].tree, 0);  /* people_scale_tree_atm */
}

/* in place of "mov esi, <the table>" at the start of the loader's character loop */
static __declspec(naked) void ct_ext_stub(void)
{
    __asm {
        pushad
        call ct_ext
        popad
        mov esi, offset g_ct_store
        ret
    }
}

/* in place of "mov edi, offset game_data; rep stosd" (eax = 0, ecx = 0x1911) */
static __declspec(naked) void ct_clear_stub(void)
{
    __asm {
        mov edi, 0x8EA540
        rep stosd
        pushad
        call ct_clear
        popad
        ret
    }
}

/* The primitive ("points") buffer: the PlayStation-style list every drawn polygon goes through
   each frame, 0x4D1EB0-0x533930 (400,000 bytes). Full, the game stops with "Trop de points" (run
   "objs 1": 300 pick-ups in view). Moved to a block of [limits] points_kb (0 = the game's own). */
static DWORD g_pt_start, g_pt_end;

/* ok (0x451AA0, ecx = 0x4D1EB0, [esp+4] = a pointer): is it between the buffer's start and the
   write pointer (the original reads that at ecx + 0x61A80, which is 0x533930 only for the old
   base: the 17 callers keep loading the old base). */
static __declspec(naked) void pt_ok(void)
{
    __asm {
        mov eax, dword ptr [esp + 4]
        cmp eax, g_pt_start
        jb no
        cmp eax, dword ptr ds:[0x533930]
        ja no
        mov eax, 1
        ret 4
    no:
        xor eax, eax
        ret 4
    }
}

/* in ajoute (0x451F10, 0x467410): "lea esi, [ecx + 0x61A80]" (the write pointer's address, kept),
   then the full check against the new end; the jb after the call is the original's */
static __declspec(naked) void pt_bound(void)
{
    __asm {
        lea esi, [ecx + 0x61A80]
        cmp eax, g_pt_end
        ret
    }
}

static int lim_apply_points(void)
{
    int kb = (int)GetPrivateProfileIntA("limits", "points_kb", 0, ncp_ini);
    BYTE *buf;
    DWORD start, end;
    size_t i;

    if (kb <= 390) {
        ncp_log("  points: the game's own primitive buffer (400,000 bytes; [limits] points_kb=0)");
        return 1;
    }
    if (kb > 65536)
        kb = 65536;
    buf = (BYTE *)VirtualAlloc(NULL, (SIZE_T)kb * 1024 + 4096, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!buf)
        return 0;
    start = (DWORD)(ULONG_PTR)buf;
    end = start + (DWORD)kb * 1024;
    g_pt_start = start;
    g_pt_end = end;
    {
        static const BYTE ok_old[6] = {0x8B, 0x44, 0x24, 0x04, 0x3B, 0xC1};
        static const BYTE aj_old[10] = {0x8D, 0xB1, 0x80, 0x1A, 0x06, 0x00, 0x3B, 0xC6, 0x72, 0x0F};
        static const DWORD aj[2] = {0x451F17, 0x467417};
        int k;
        if (!patch_jump(0x451AA0, ok_old, 6, (void *)(ULONG_PTR)pt_ok))
            return 0;
        for (k = 0; k < 2; k++) {
            BYTE rep[10] = {0xE8, 0, 0, 0, 0, 0x72, 0x12, 0x90, 0x90, 0x90};
            *(DWORD *)(rep + 1) = (DWORD)(ULONG_PTR)pt_bound - (aj[k] + 5);
            if (!patch_raw(aj[k], aj_old, rep, 10))
                return 0;
        }
    }
    for (i = 0; i < sizeof pt_sites / sizeof pt_sites[0]; i++) {
        BYTE repl[10];
        if (pt_sites[i].bytes[0] == 0xB9)
            continue;                                   /* mov ecx, 0x4D1EB0: the base of ok / ajoute */
        memcpy(repl, pt_sites[i].bytes, pt_sites[i].len);
        *(DWORD *)(repl + pt_sites[i].off) = pt_sites[i].kind ? end : start;
        if (!patch_raw(pt_sites[i].at, pt_sites[i].bytes, repl, pt_sites[i].len))
            return 0;
    }
    *(DWORD *)(ULONG_PTR)0x533930 = start;              /* the write pointer, in case it was set */
    ncp_log("  points: the primitive buffer %d KB instead of 400,000 bytes (%u sites; [limits] points_kb)",
            kb, (unsigned)(sizeof pt_sites / sizeof pt_sites[0]));
    return 1;
}

/* The fill after the .003 copy and the two clears, shared by the character and object tables. */
static int lim_hooks(void)
{
    static const BYTE fill[7] = {0x8B, 0xC8, 0xE8, 0xFD, 0x06, 0x00, 0x00};
    static const BYTE clr[7] = {0xBF, 0x40, 0xA5, 0x8E, 0x00, 0xF3, 0xAB};
    static int done;
    if (done)
        return 1;
    done = 1;
    return patch_code(0x4200BC, fill, 7, 0xE8, (void *)(ULONG_PTR)ct_fill_stub) &&
           patch_code(0x425F08, clr, 7, 0xE8, (void *)(ULONG_PTR)ct_clear_stub) &&
           patch_code(0x425F48, clr, 7, 0xE8, (void *)(ULONG_PTR)ct_clear_stub);
}

/* Objects past 320: the extension record's fourth list (after the models: u32 count, count
   links; extend.py add_objects) into slots 320 and up, just before the loader's object loop
   (0x420292; its animation loop has run). */
static void __cdecl ob_ext(void)
{
    BYTE *ext = ((BYTE **)(ULONG_PTR)0x8EB440)[191];
    DWORD size, at, n, i;
    const DWORD *list;
    static LONG notes;

    if (!ext || memcmp(ext, "NCPXANM", 8) != 0)
        return;
    size = *(WORD *)(ext + 0x0C);
    at = 0x2C + 4 * *(DWORD *)(ext + 0x24);                 /* after the animations */
    if (size < at + 4)
        return;
    at += 4 + 4 * *(DWORD *)(ext + at);                     /* after the creatures */
    if (size < at + 4)
        return;
    at += 4 + 8 * *(DWORD *)(ext + at);                     /* after the models */
    if (size < at + 4)
        return;
    n = *(DWORD *)(ext + at);
    list = (const DWORD *)(ext + at + 4);
    for (i = 0; i < n && 320 + i < (DWORD)g_ob_cap; i++)
        g_ob_store[320 + i] = (BYTE *)(ULONG_PTR)list[i];
    if (n && InterlockedIncrement(&notes) <= 40)
        ncp_log("limits: this level has %lu more objects (the extension list): %lu in slots 320-%lu%s", n, i,
                319 + i, i < n ? "; the rest left out ([limits] objects too small)" : "");
}

static __declspec(naked) void ob_ext_stub(void)
{
    __asm {
        pushad
        call ob_ext
        popad
        mov esi, offset g_ob_store
        ret
    }
}

/* The eight reads by object number ("mov dst, [idx*4 + table]"): numbers 320 and up are effect
   templates (set_it_board_defs puts 348-353 into the board's list at 0x93360E), which moved to
   after the level slots, so the number is shifted. */
static __declspec(naked) void ob_ix_esi_esi(void)
{
    __asm {
        cmp esi, 320
        jb lo
        add esi, g_ob_shift
    lo:
        mov esi, dword ptr g_ob_store[esi*4]
        ret
    }
}

static __declspec(naked) void ob_ix_esi_edx(void)
{
    __asm {
        cmp edx, 320
        jb lo
        push edx
        add edx, g_ob_shift
        mov esi, dword ptr g_ob_store[edx*4]
        pop edx
        ret
    lo:
        mov esi, dword ptr g_ob_store[edx*4]
        ret
    }
}

static __declspec(naked) void ob_ix_edi_edx(void)
{
    __asm {
        cmp edx, 320
        jb lo
        push edx
        add edx, g_ob_shift
        mov edi, dword ptr g_ob_store[edx*4]
        pop edx
        ret
    lo:
        mov edi, dword ptr g_ob_store[edx*4]
        ret
    }
}

static __declspec(naked) void ob_ix_esi_ecx(void)
{
    __asm {
        cmp ecx, 320
        jb lo
        push ecx
        add ecx, g_ob_shift
        mov esi, dword ptr g_ob_store[ecx*4]
        pop ecx
        ret
    lo:
        mov esi, dword ptr g_ob_store[ecx*4]
        ret
    }
}

static __declspec(naked) void ob_ix_edx_eax(void)
{
    __asm {
        cmp eax, 320
        jb lo
        push eax
        add eax, g_ob_shift
        mov edx, dword ptr g_ob_store[eax*4]
        pop eax
        ret
    lo:
        mov edx, dword ptr g_ob_store[eax*4]
        ret
    }
}

static __declspec(naked) void ob_ix_eax_eax(void)
{
    __asm {
        cmp eax, 320
        jb lo
        add eax, g_ob_shift
    lo:
        mov eax, dword ptr g_ob_store[eax*4]
        ret
    }
}

static const struct { DWORD at; BYTE bytes[7]; void (*stub)(void); } ob_ix[] = {
    {0x409B95, {0x8B, 0x34, 0xB5, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_esi_esi},
    {0x40BA30, {0x8B, 0x34, 0x95, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_esi_edx},
    {0x40BEAE, {0x8B, 0x34, 0x95, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_esi_edx},
    {0x43EBB2, {0x8B, 0x3C, 0x95, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_edi_edx},
    {0x440CB2, {0x8B, 0x34, 0x8D, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_esi_ecx},
    {0x44121C, {0x8B, 0x34, 0x95, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_esi_edx},
    {0x444613, {0x8B, 0x14, 0x85, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_edx_eax},
    {0x444628, {0x8B, 0x04, 0x85, 0x54, 0xAD, 0x8E, 0x00}, ob_ix_eax_eax},
};

/* GT_PersoFiolCollect (0x440470, ecx = the hero; the pick-up at hero +0x1C): logged with the
   object's slot, so a pick-up past 320 can be seen to go through the game's own code. */
static void __fastcall ob_collect(BYTE *hero)
{
    BYTE *obj = *(BYTE **)(hero + 0x1C);
    DWORD before = obj ? *(DWORD *)(obj + 0x2C) : 0;
    static LONG notes;
    int i, slot = -1;

    ((void(__fastcall *)(BYTE *))(ULONG_PTR)0x440470)(hero);
    if (!obj || !(before & 4) || (*(DWORD *)(obj + 0x2C) & 4))
        return;
    for (i = 0; i < g_ob_cap; i++)
        if (g_ob_store[i] == obj)
            slot = i;
    if (InterlockedIncrement(&notes) <= 40)
        ncp_log("limits: the hero picks up the object in slot %d (ID %u)%s", slot, (unsigned)*(WORD *)(obj + 0x58),
                slot >= 320 ? ", past the game's 320" : "");
}

static int lim_apply_objects(void)
{
    int cap = (int)GetPrivateProfileIntA("limits", "objects", 0, ncp_ini);
    size_t i;

    if (cap <= 0) {
        ncp_log("  objects: the game's own table (320 + 43 effect templates; [limits] objects=0)");
        return 1;
    }
    if (cap < 320)
        cap = 320;
    if (cap > OB_MAX)
        cap = OB_MAX;
    g_ob_cap = cap;
    g_ob_shift = cap - 320;
    for (i = 0; i < sizeof ob_ix / sizeof ob_ix[0]; i++)
        if (!patch_code(ob_ix[i].at, ob_ix[i].bytes, 7, 0xE8, (void *)(ULONG_PTR)ob_ix[i].stub))
            return 0;
    for (i = 0; i < sizeof ob_sites / sizeof ob_sites[0]; i++) {
        const OB_SITE *s = &ob_sites[i];
        DWORD v = (DWORD)(ULONG_PTR)g_ob_store;
        size_t j;
        for (j = 0; j < sizeof ob_ix / sizeof ob_ix[0] && ob_ix[j].at != s->at; j++)
            ;
        if (j < sizeof ob_ix / sizeof ob_ix[0])
            continue;                                   /* a read by number: the stubs above */
        if (s->kind == OB_LEVEL)
            v += 4u * (DWORD)s->slot;
        else if (s->kind == OB_END)
            v += 4u * (DWORD)cap;
        else if (s->kind == OB_TEMPLATE)
            v += 4u * (DWORD)(cap + s->slot - 320);
        else
            v += 4u * (DWORD)(cap + 43);
        if (!patch_imm32(s->at, s->bytes, s->len, s->off, v))
            return 0;
    }
    {
        BYTE at[5] = {0xBE};                            /* mov esi, <our table> (just patched) */
        *(DWORD *)(at + 1) = (DWORD)(ULONG_PTR)g_ob_store;
        if (!patch_code(0x420292, at, 5, 0xE8, (void *)(ULONG_PTR)ob_ext_stub))
            return 0;
    }
    if (!lim_hooks() || !call_to(0x4034A9, 0x440470, (void *)(ULONG_PTR)ob_collect) ||
        !call_to(0x44050C, 0x440470, (void *)(ULONG_PTR)ob_collect))
        return 0;
    ncp_log("  objects: %d level object slots + the 43 effect templates instead of 320 + 43 (%u sites, %u of them reads by number; [limits] objects)",
            cap, (unsigned)(sizeof ob_sites / sizeof ob_sites[0]), (unsigned)(sizeof ob_ix / sizeof ob_ix[0]));
    return 1;
}

static int lim_apply_chars(void)
{
    static const BYTE cnt[3] = {0x83, 0xF9, 0x28};                           /* cmp ecx, 40 */
    BYTE cnt_new[3] = {0x83, 0xF9, 0x28};
    int cap = (int)GetPrivateProfileIntA("limits", "characters", 0, ncp_ini);
    size_t i;

    if (cap <= 0) {
        ncp_log("  characters: the game's own table (40 + the hero; [limits] characters=0)");
        return 1;
    }
    if (cap < 40)
        cap = 40;
    if (cap > 127)
        cap = 127;
    g_ct_cap = cap;
    for (i = 0; i < sizeof ct_sites / sizeof ct_sites[0]; i++) {
        const CT_SITE *s = &ct_sites[i];
        DWORD v = (DWORD)(ULONG_PTR)g_ct_store;
        if (s->kind == CT_FIRST4)
            v += 4 * sizeof(BYTE *);
        else if (s->kind == CT_CREND)
            v += (DWORD)cap * sizeof(BYTE *);
        else if (s->kind == CT_END)
            v += (DWORD)(cap + 1) * sizeof(BYTE *);
        if (!patch_imm32(s->at, s->bytes, s->len, s->off, v))
            return 0;
    }
    for (i = 0; i < sizeof pl_sites / sizeof pl_sites[0]; i++) {
        const CT_SITE *s = &pl_sites[i];
        if (!patch_imm32(s->at, s->bytes, s->len, s->off, (DWORD)(ULONG_PTR)g_pl_store[s->kind]))
            return 0;
    }
    {
        BYTE at[5] = {0xBE};                            /* mov esi, <our table> (just patched) */
        *(DWORD *)(at + 1) = (DWORD)(ULONG_PTR)g_ct_store;
        if (!patch_code(0x420309, at, 5, 0xE8, (void *)(ULONG_PTR)ct_ext_stub))
            return 0;
    }
    {
        static const BYTE ask[7] = {0x55, 0x56, 0x8B, 0xF1, 0x33, 0xC0, 0x57};
        static const BYTE fre[7] = {0x53, 0x55, 0x56, 0x8B, 0xF1, 0x33, 0xC0};
        if (!patch_jump(0x43D240, ask, 7, (void *)(ULONG_PTR)tp_ask) ||
            !patch_jump(0x43D380, fre, 7, (void *)(ULONG_PTR)tp_free) ||
            !call_to(0x43C191, 0x43D0A0, (void *)(ULONG_PTR)tp_trap) ||
            !call_to(0x43C1A3, 0x43D0A0, (void *)(ULONG_PTR)tp_trap))
            return 0;
    }
    cnt_new[2] = (BYTE)cap;
    if (!patch_raw(0x4205B4, cnt, cnt_new, 3) || !lim_hooks())
        return 0;
    g_ct_on = 1;
    g_char_table = g_ct_store;
    g_char_count = cap + 1;
    ncp_log("  characters: %d creature slots + the hero instead of 40 + 1, the three per-frame lists 128 each (%u + %u sites; [limits] characters)",
            cap, (unsigned)(sizeof ct_sites / sizeof ct_sites[0]), (unsigned)(sizeof pl_sites / sizeof pl_sites[0]));
    return 1;
}

static int apply_limits(HMODULE exe)
{
    static const BYTE req[5] = {0xB9, 0x00, 0x09, 0x3D, 0x00};             /* mov ecx, 4000000 */
    static const BYTE head[7] = {0xC7, 0x42, 0x10, 0xE4, 0x08, 0x3D, 0x00}; /* [edx+10h], 3D08E4h */
    static const BYTE fre[10] = {0xC7, 0x05, 0x50, 0x0A, 0x4D, 0x00, 0x00, 0x09, 0x3D, 0x00};
    BYTE fre_new[10];
    int mb = (int)GetPrivateProfileIntA("limits", "heap_mb", 64, ncp_ini);
    (void)exe;

    if (mb <= 0) {
        ncp_log("  memory pool: the game's own 4,000,000 bytes ([limits] heap_mb=0)");
        return lim_apply_anims() && lim_apply_chars() && lim_apply_objects() && lim_apply_points();
    }
    if (mb < 4)
        mb = 4;
    if (mb > 512)
        mb = 512;
    g_heap_size = (DWORD)mb << 20;
    /* at a fixed place if it is free (0x20000000: above the program and its heaps, below the
       system's DLLs), so that a quick save of another run finds its pointers valid (qsave.c) */
    g_heap_block = VirtualAlloc((void *)(ULONG_PTR)0x20000000, g_heap_size + 16, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!g_heap_block)
        g_heap_block = VirtualAlloc(NULL, g_heap_size + 16, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!g_heap_block) {
        ncp_log("  memory pool: %d MB could not be allocated (error %lu): the game's own kept", mb,
                GetLastError());
        return 0;
    }
    memcpy(fre_new, fre, sizeof fre);
    *(DWORD *)(fre_new + 6) = g_heap_size;
    if (!patch_imm32(0x4016DD, req, 5, 1, g_heap_size) ||
        !patch_imm32(0x40172B, head, 7, 3, g_heap_size - 0x1C) ||
        !patch_raw(0x401738, fre, fre_new, 10) ||
        !call_to(0x4016D8, 0x44C030, (void *)(ULONG_PTR)lim_heap_release) ||
        !call_to(0x4016E2, 0x44BCA0, (void *)(ULONG_PTR)lim_heap_get))
        return 0;
    ncp_log("  memory pool: %d MB instead of 4,000,000 bytes ([limits] heap_mb), at %p", mb, g_heap_block);
    return lim_apply_anims() && lim_apply_chars() && lim_apply_objects() && lim_apply_points();
}


/* ---- render_capture (Phase 8 step 2: docs/engine/renderer.md section 8) ----
   A test aid for the renderer work: every [render] capture_every frames (up to capture_max) the
   Direct3D renderer's frame lists are written to RCAPnnnn.BIN in the game folder just before
   D3D_DrawFaceList draws them, and the game's own screenshot of that frame to RCAPnnnn.TGA just
   after. The lists (CONFIRMED in code): D3DTLVERTEX vertices at 0x6CEF98 (0x20 bytes each),
   solid faces at 0x74EF98 and see-through faces at 0x76CF98 (0x14 bytes each: texture handle,
   flags, ?, vertex count, first vertex), lines at 0x771F98 (first vertex of each pair); counts at
   0x772F98 (vertices), 0x772F9C, 0x772FA0, 0x772FA4. The texture handles are explained by a log
   of every D3D_GetHandle answer of the frame: (handle, texture page, palette, u, v asked, base u,
   base v, size, blend mode). tools/render/rcap_view.py draws a capture back. */
typedef struct { long handle, tpage, clut, u_in, v_in, u0, v0, size, mode; } RCAP_HANDLE;
#define RCAP_HMAX 8192
static RCAP_HANDLE g_rcap_h[RCAP_HMAX];
static int g_rcap_hn, g_rcap_every, g_rcap_max, g_rcap_done, g_rcap_on, g_r11_on, g_rcap_from;
static DWORD g_rcap_frame;

static __declspec(naked) long rcap_gethandle_orig(void)
{
    __asm {
        mov eax, dword ptr ds:[0x5D575C]
        push ebx
        push esi
        push 0x461CB7
        ret
    }
}

static long __fastcall rcap_gethandle(long tpage, long clut, long *u, long *v, long *size, long mode)
{
    long uin = *u, vin = *v, h;
    h = ((long(__fastcall *)(long, long, long *, long *, long *, long))(ULONG_PTR)rcap_gethandle_orig)(
        tpage, clut, u, v, size, mode);
    ncp_r11_tile(h, tpage, clut, *u, *v, *size, mode);
    if (g_rcap_on && g_rcap_hn < RCAP_HMAX) {
        RCAP_HANDLE *e = &g_rcap_h[g_rcap_hn++];
        e->handle = h; e->tpage = tpage; e->clut = clut; e->u_in = uin; e->v_in = vin;
        e->u0 = *u; e->v0 = *v; e->size = *size; e->mode = mode;
    }
    return h;
}

/* A mirror of the PlayStation's video memory (1024 x 512 16-bit words), kept from the game's
   LoadTPage (0x451690: pixels, colour mode 0/1/2 = 4/8/16 bits, abr, x, y in words, w, h in
   texels) and LoadClut (0x451730: 16 colours at x, y) calls; written at the end of each capture
   so the viewer can cut each texture tile out of it as the console would. */
#define g_vram ncp_vram

static __declspec(naked) void rcap_tpage_orig(void)
{
    __asm {
        push ebx
        push ebp
        push esi
        mov esi, dword ptr [esp + 0x1C]
        push 0x451697
        ret
    }
}

static __declspec(naked) void rcap_clut_orig(void)
{
    __asm {
        mov eax, dword ptr [esp + 4]
        push eax
        push edx
        push 0x451736
        ret
    }
}

static void __fastcall rcap_tpage(const BYTE *pix, int mode, long abr, long x, long y, int w, int h)
{
    int words = (w << (mode & 3)) / 4, row, n;

    ((void(__fastcall *)(const BYTE *, int, long, long, long, int, int))(ULONG_PTR)rcap_tpage_orig)(
        pix, mode, abr, x, y, w, h);
    if (!pix || x < 0 || y < 0 || x >= 1024 || words <= 0)
        return;
    n = words;
    if (x + n > 1024)
        n = 1024 - x;
    for (row = 0; row < h && y + row < 512; row++)
        memcpy(&g_vram[y + row][x], pix + (size_t)row * words * 2, (size_t)n * 2);
    InterlockedExchange(&ncp_vram_dirty, 1);
    ncp_r11_vram(x, y, n, row);
}

static void __fastcall rcap_clut(const WORD *pal, long x, long y)
{
    ((void(__fastcall *)(const WORD *, long, long))(ULONG_PTR)rcap_clut_orig)(pal, x, y);
    if (pal && x >= 0 && x + 16 <= 1024 && y >= 0 && y < 512)
    {
        memcpy(&g_vram[y][x], pal, 32);
        InterlockedExchange(&ncp_vram_dirty, 1);
        ncp_r11_vram(x, y, 16, 1);
    }
}

static void rcap_path(char *out, const char *prefix, int n, const char *ext)
{
    char *slash;
    if (!GetModuleFileNameA(NULL, out, MAX_PATH) || !(slash = strrchr(out, '\\'))) {
        out[0] = 0;
        return;
    }
    wsprintfA(slash + 1, "%s%04d.%s", prefix, n, ext);
}

static void __cdecl rcap_draw(void)
{
    DWORD nv = *(DWORD *)(ULONG_PTR)0x772F98, nf = *(DWORD *)(ULONG_PTR)0x772F9C;
    DWORD nt = *(DWORD *)(ULONG_PTR)0x772FA0, nl = *(DWORD *)(ULONG_PTR)0x772FA4;
    int take = g_rcap_on && g_rcap_every > 0 && g_rcap_done < g_rcap_max && ++g_rcap_frame % (DWORD)g_rcap_every == 0 &&
               g_rcap_frame >= (DWORD)g_rcap_from;
    char path[MAX_PATH];

    if (take) {
        HANDLE f;
        DWORD hdr[8], w;
        rcap_path(path, "RCAP", g_rcap_done + 1, "BIN");
        f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (f != INVALID_HANDLE_VALUE) {
            memcpy(hdr, "NCPRCAP1", 8);
            hdr[2] = g_rcap_frame; hdr[3] = nv; hdr[4] = nf; hdr[5] = nt; hdr[6] = nl; hdr[7] = (DWORD)g_rcap_hn;
            WriteFile(f, hdr, sizeof hdr, &w, NULL);
            WriteFile(f, (void *)(ULONG_PTR)0x6CEF98, nv * 0x20, &w, NULL);
            WriteFile(f, (void *)(ULONG_PTR)0x74EF98, nf * 0x14, &w, NULL);
            WriteFile(f, (void *)(ULONG_PTR)0x76CF98, nt * 0x14, &w, NULL);
            WriteFile(f, (void *)(ULONG_PTR)0x771F98, nl * 4, &w, NULL);
            WriteFile(f, g_rcap_h, (DWORD)g_rcap_hn * sizeof g_rcap_h[0], &w, NULL);
            WriteFile(f, g_vram, sizeof g_vram, &w, NULL);
            CloseHandle(f);
        }
    }
    ncp_tw_frame();
    if (!g_r11_on || !ncp_r11_frame())
        ((void(__fastcall *)(void))(ULONG_PTR)0x46E170)();                  /* D3D_DrawFaceList */
    if (take) {
        if (g_r11_on) {
            rcap_path(path, "R11C", g_rcap_done + 1, "TGA");
            ncp_r11_save(path);
        }
        rcap_path(path, "RCAP", ++g_rcap_done, "TGA");
        ((void(__fastcall *)(const char *, void *, int, int))(ULONG_PTR)0x4568D0)(  /* LS_SaveTGA */
            path, *(void **)(ULONG_PTR)0x5B3458, 0, 0);
        ncp_log("render capture %d: frame %lu, %lu vertices, %lu solid faces, %lu see-through, %lu lines, %d handle answers",
                g_rcap_done, g_rcap_frame, nv, nf, nt, nl, g_rcap_hn);
    }
    g_rcap_hn = 0;
}

/* the four hooks render_capture and render_d3d11 share, put in once */
static int render_hooks(void)
{
    static const BYTE draw[5] = {0xE8, 0x77, 0x68, 0x01, 0x00};            /* call D3D_DrawFaceList */
    static const BYTE gh[7] = {0xA1, 0x5C, 0x57, 0x5D, 0x00, 0x53, 0x56};
    static const BYTE tp[7] = {0x53, 0x55, 0x56, 0x8B, 0x74, 0x24, 0x1C};
    static const BYTE cl[6] = {0x8B, 0x44, 0x24, 0x04, 0x50, 0x52};
    static int done;
    if (done)
        return 1;
    done = patch_code(0x4578F4, draw, 5, 0xE8, (void *)(ULONG_PTR)rcap_draw) &&
           patch_jump(0x461CB0, gh, 7, (void *)(ULONG_PTR)rcap_gethandle) &&
           patch_jump(0x451690, tp, 7, (void *)(ULONG_PTR)rcap_tpage) &&
           patch_jump(0x451730, cl, 6, (void *)(ULONG_PTR)rcap_clut);
    return done;
}

static int apply_render_capture(HMODULE exe)
{
    (void)exe;
    g_rcap_every = (int)GetPrivateProfileIntA("render", "capture_every", 300, ncp_ini);
    g_rcap_from = (int)GetPrivateProfileIntA("render", "capture_from", 0, ncp_ini);   /* the first frame that may be taken */
    g_rcap_max = (int)GetPrivateProfileIntA("render", "capture_max", 6, ncp_ini);
    ncp_log("  every %d frames, at most %d ([render] capture_every, capture_max)", g_rcap_every, g_rcap_max);
    g_rcap_on = 1;
    return render_hooks();
}

/* Phase 8 step 2, first stage: our Direct3D 11 drawer (render11.c) draws every frame's lists into
   an image of its own beside the game's renderer; with render_capture on, that image is saved as
   R11Cnnnn.TGA next to each RCAPnnnn.TGA. The screen is still the game's. */
/* [render] output=screen: the game's flip (D3D_LOW_SwapScreen 0x457A50: UpdateCriticalEvent, then
   D3_ScreenSwitch), its films (BN_PlayMovie 0x449ED0, name in ecx) and its software text
   (D3D_LOW_DrawString 0x457A90, __fastcall text, x, y) pass by our presenter first */
static __declspec(naked) long r11_swap_orig(void)
{
    __asm {
        mov eax, 0x46B970
        call eax
        push 0x457A55
        ret
    }
}

/* D3D_LOW_SwapScreen without the flip: only its UpdateCriticalEvent call, then "done" (1) */
static __declspec(naked) long r11_swap_noflip(void)
{
    __asm {
        mov eax, 0x46B970
        call eax
        mov eax, 1
        ret
    }
}

static long __fastcall r11_swap_hook(void)
{
    LONGLONG t0;
    long r;
    if (ncp_r11_swap()) {
        /* our window showed the frame: the game's flip is not needed */
        t0 = ncp_r11_now();
        r = r11_swap_noflip();
        ncp_r11_time(2, t0);
        return r;
    }
    t0 = ncp_r11_now();
    r = ((long(__fastcall *)(void))(ULONG_PTR)r11_swap_orig)();
    ncp_r11_time(2, t0);
    return r;
}

static __declspec(naked) long r11_film_orig(void)
{
    __asm {
        sub esp, 0x100
        push 0x449ED6
        ret
    }
}

static long __fastcall r11_film_hook(const char *name)
{
    long r;
    ncp_r11_film(1);
    r = ((long(__fastcall *)(const char *))(ULONG_PTR)r11_film_orig)(name);
    ncp_r11_film(0);
    return r;
}

static __declspec(naked) long r11_text_orig(void)
{
    __asm {
        mov eax, dword ptr [esp + 4]
        push 0
        push eax
        push 0x457A97
        ret
    }
}

static long __fastcall r11_text_hook(const char *s, long x, long y)
{
    ncp_r11_text(s);
    return ((long(__fastcall *)(const char *, long, long))(ULONG_PTR)r11_text_orig)(s, x, y);
}

static int tween_hooks(void);

static int apply_render_d3d11(HMODULE exe)
{
    static const BYTE swap[5] = {0xE8, 0x1B, 0x3F, 0x01, 0x00};
    static const BYTE film[6] = {0x81, 0xEC, 0x00, 0x01, 0x00, 0x00};
    static const BYTE text[7] = {0x8B, 0x44, 0x24, 0x04, 0x6A, 0x00, 0x50};
    (void)exe;
    g_r11_on = ncp_r11_settings();
    if (!render_hooks())
        return 0;
    if (ncp_r11_tween_on()) {
        if (!tween_hooks())
            return 0;
        ncp_tw_start(0, 1);
    }
    if (!ncp_r11_screen())
        return 1;
    return patch_jump(0x457A50, swap, 5, (void *)(ULONG_PTR)r11_swap_hook) &&
           patch_jump(0x449ED0, film, 6, (void *)(ULONG_PTR)r11_film_hook) &&
           patch_jump(0x457A90, text, 7, (void *)(ULONG_PTR)r11_text_hook);
}

/* Phase 8 step 3 (frame timing), the study (tween.c, docs/engine/tween.md): the routines that load
   the imitation geometry chip's matrix are taken over (SetRotMatrix, SetTransMatrix: the same copy
   in C) or passed by first (rotAllVertexObj, rotAllVertexPerso: their own code, with the five
   stolen bytes "sub esp, 8 / push ebx / push ebp" run here), so that tween.c knows which matrix
   put each vertex of the frame on screen */
static __declspec(naked) void tw_obj_orig(void)
{
    __asm {
        sub esp, 8
        push ebx
        push ebp
        push 0x438F85
        ret
    }
}

static __declspec(naked) void tw_node_orig(void)
{
    __asm {
        sub esp, 8
        push ebx
        push ebp
        push 0x439255
        ret
    }
}

static void __fastcall tw_obj_hook(const BYTE *mesh, const BYTE *rec, void *out)
{
    ncp_tw_rotall(rec, 0);
    ((void(__fastcall *)(const BYTE *, const BYTE *, void *))(ULONG_PTR)tw_obj_orig)(mesh, rec, out);
}

static void __fastcall tw_node_hook(const BYTE *mesh, const BYTE *rec, void *out)
{
    ncp_tw_rotall(rec, 1);
    ((void(__fastcall *)(const BYTE *, const BYTE *, void *))(ULONG_PTR)tw_node_orig)(mesh, rec, out);
}

extern void *g_caller;   /* tween.c: GTELOW_pers's caller, for the study log */

/* in front of GTELOW_pers (0x44C260, __fastcall vector, out, factor on the stack): ecx and edx
   kept, then the six stolen bytes "sub esp, 0x14 / mov eax, [ecx + 8]" */
static __declspec(naked) void tw_pers_hook(void)
{
    __asm {
        push ecx
        push edx
        mov eax, dword ptr [esp + 8]
        mov g_caller, eax
        call ncp_tw_pers
        pop edx
        pop ecx
        sub esp, 0x14
        mov eax, dword ptr [ecx + 8]
        push 0x44C266
        ret
    }
}

static int tween_hooks(void)
{
    static const BYTE rot[7] = {0x56, 0x57, 0xB8, 0x38, 0x39, 0x53, 0x00};
    static const BYTE trans[8] = {0x8B, 0x41, 0x14, 0xA3, 0x58, 0x39, 0x53, 0x00};
    static const BYTE all[5] = {0x83, 0xEC, 0x08, 0x53, 0x55};
    static const BYTE pers[6] = {0x83, 0xEC, 0x14, 0x8B, 0x41, 0x08};
    static int done;
    if (done)
        return 1;
    done = render_hooks() &&
           patch_jump(0x44C7F0, rot, 7, (void *)(ULONG_PTR)ncp_tw_setrot) &&
           patch_jump(0x44C840, trans, 8, (void *)(ULONG_PTR)ncp_tw_settrans) &&
           patch_jump(0x438F80, all, 5, (void *)(ULONG_PTR)tw_obj_hook) &&
           patch_jump(0x439250, all, 5, (void *)(ULONG_PTR)tw_node_hook) &&
           patch_jump(0x44C260, pers, 6, (void *)(ULONG_PTR)tw_pers_hook);
    return done;
}

static int apply_tween_study(HMODULE exe)
{
    (void)exe;
    if (!tween_hooks())
        return 0;
    ncp_tw_start(1, 0);
    return 1;
}

/* ------------------------------------------------------------------ quick_save (Phase 8 step 5) */

/* qsave.c keeps the program's data and the level pool; the game state that lives in this DLL is
   handed over here by name (the moved tables of [limits], the companion, parry, the records'
   counters, the rumble's baselines, the demo replay's camera clock). Settings and Windows
   handles are not. After a load the sounds are made to fit the voice records (mixer.c). */
static void qs_sound_after_load(void)
{
    ncp_mx_after_load();
}

static int apply_quick_save(HMODULE exe)
{
    int n;
    BYTE *vt;
    (void)exe;
#define QS(v) ncp_qs_add(#v, (void *)&(v), (DWORD)sizeof(v))
    QS(g_pl_store); QS(g_ct_store); QS(g_ob_store); QS(g_tp);
    QS(g_comp); QS(g_comp_prev); QS(g_comp_target); QS(g_comp_sect); QS(g_comp_nsect); QS(g_comp_joins);
    QS(g_comp_rev_left); QS(g_comp_trail); QS(g_comp_trail_n); QS(g_comp_frame); QS(g_comp_away);
    QS(g_comp_fight); QS(g_comp_call); QS(g_comp_cool); QS(g_comp_follows);
    QS(g_partner_level); QS(g_partner_looked);
    QS(g_guard_at); QS(g_dodge_at); QS(g_riposte_until); QS(g_dodge_move); QS(g_spent_by);
    QS(g_spent_until); QS(g_riposte_blow);
    QS(g_jup_spare); QS(g_jeasy_blocks); QS(g_jeasy_blocks_set);
    QS(g_level_fresh); QS(g_restart_armed);
    QS(g_rec_slot); QS(g_rec_dead); QS(g_rec_health); QS(g_rec_hit); QS(g_rec_done); QS(g_rec_in_level);
    QS(g_vib_health); QS(g_vib_counts); QS(g_vib_base);
    QS(g_demo_frame); QS(g_cam_virtual); QS(g_cam_at_demo); QS(g_cam_started);
#undef QS
    vt = ncp_mx_voices(&n);
    if (vt != (BYTE *)(ULONG_PTR)0x8F0F00) ncp_qs_add("sound voices", vt, (DWORD)n * 0x14);
    ncp_qs_after_load(qs_sound_after_load);
    if (!ncp_qs_start())
        return 0;
    if (!on_level_start(ncp_qs_level_start))
        return 0;
    return call_to(0x426A1B, 0x43C740, (void *)(ULONG_PTR)ncp_qs_frame);
}

typedef struct {
    const char *name;          /* its line in [patches] of ncport.ini */
    const char *what;          /* for the log */
    int on_by_default;         /* when ncport.ini has no line for it */
    int (*apply)(HMODULE exe); /* returns 1 if the patch is fully in place */
} NCP_PATCH;

static const NCP_PATCH patches[] = {
    {"registry_log", "log the game's registry calls (watch only: nothing changes)", 1,
     apply_registry_log},
    {"render_capture", "test aid: the Direct3D renderer's frame lists and a screenshot written every [render] capture_every frames (RCAP*.BIN / .TGA)", 0, apply_render_capture},
    {"tween_study", "Phase 8 step 3 study: logs which matrix put each vertex on screen (tween.c; measuring only, the picture is unchanged)", 0, apply_tween_study},
    {"render_d3d11", "Phase 8 renderer, first stage: our Direct3D 11 drawer draws each frame beside the game's ([render] scale, blend, filter; saved with render_capture)", 0, apply_render_d3d11},
    {"limits", "a limit adjuster: the engine's fixed pools and tables made larger ([limits]; docs/engine/limits.md)", 1, apply_limits},
    {"no_cd", "no CD needed: no CD check, the films from the game folder's CRH", 1,
     apply_no_cd},
    {"settings_per_user", "the settings in HKEY_CURRENT_USER instead of HKEY_LOCAL_MACHINE", 1,
     apply_settings_per_user},
    {"saves_per_user", "the saves in a folder of the user's instead of the game folder", 1,
     apply_saves_per_user},
    {"game_clock", "the game clock at the consoles' rate: 60 steps a second, evenly (B01)", 1,
     apply_game_clock},
    {"frame_cap", "a frame cap, as the PlayStation's VSync(2): 30 frames a second by default "
     "(B26)", 1, apply_frame_cap},
    {"video_modes", "video memory read unsigned (R04) and the saved mode kept (B28)", 1,
     apply_video_modes},
    {"widescreen", "wide modes offered; in one the view widens at the sides (Hor+) and 2D stays 4:3 in the middle ([video] widescreen)", 1, apply_widescreen},
    {"direct3d_default", "Direct3D without the setup program's HAL\\EnableHAL", 1,
     apply_direct3d_default},
    {"attract_demos", "the title menu plays PS1 Europe's attract demos", 1, apply_attract_demos},
    {"focus_restore", "a lost focus no longer ends the game (B40)", 1, apply_focus_restore},
    {"registry_bounds", "a registry value too long for the game is refused, not written past its buffer (B41)", 1, apply_registry_bounds},
    {"reduce_slots", "the Reduce cheat no longer crashes a level's start on modern Windows (B49)", 1, apply_reduce_slots},
    {"music_resume", "the music goes on where it paused, and a stinger stays a stinger (B43, B44)", 1, apply_music_resume},
    {"music_fades", "the music fades in and out as the game asks (B42)", 1, apply_music_fades},
    {"music_volume", "a Music Volume slider in place of Music On / Off, as on the PS1 (B42)", 1, apply_music_volume},
    {"no_speed_key", "the leftover debug key V no longer slows the game clock (B07)", 1, apply_no_speed_key},
    {"key_names", "Right Alt, F1-F12 and the punctuation keys can be chosen in the key menus (B30)", 1, apply_key_names},
    {"sound_names", "the crate, pulley and barrel sounds are heard (B20)", 1, apply_sound_names},
    {"sound_mixer", "Phase 8 step 4: our own sound mixer (mixer.c, XAudio2): a voice of its own for each sound, the PS1's pitch (random footsteps, the Reduce cheat), the PC's loudness kept", 0, apply_sound_mixer},
    {"dpad", "a game pad's d-pad moves like its stick (B27)", 1, apply_dpad},
    {"assist", "an assist mode: the hero takes half or a quarter of the damage, on either difficulty ([game] assist; Phase 6)", 1, apply_assist},
    {"shake", "the earthquake camera shake can be lowered or turned off ([access] shake; Phase 6)", 1, apply_shake},
    {"companion", "an AI companion: the first creature to fight takes the hero's side ([game] companion=1; Phase 7)", 1,
     apply_companion},
    {"records", "statistics, achievements and the Extras (films, records, achievements) on the "
     "title menu (Phase 6)", 1, apply_records},
    {"restart", "the pause menu's Restart Level: the level again from its start, with what the hero had then (Phase 6)", 1, apply_restart},
    {"subtitles", "movies show subtitles from SUBTITLE\\<movie>.TXT when such a file exists (the engine's own unused feature; Phase 6)", 1, apply_subtitles},
    {"gamepad", "XInput pads (Xbox and alike): all buttons and both triggers, the PS1's analog stick, vibration after PS1 Japan, keyboard and pad at once ([input]; Phase 6)", 1, apply_gamepad},
    {"item_count", "using an item never takes its count below 0, as on PS1 Japan (B04)", 1, apply_item_count},
    {"map_lines", "the map screen joins line pieces only within one group, as on PS1 Japan (B05)", 1, apply_map_lines},
    {"boss_cut", "with the Cut Body cheat on, the final Boss can still be cut, as on PS1 Japan (B38)", 1, apply_boss_cut},
    {"hit_counter", "the hit counter starts again after 1.25 s without a hit, as its code means (B36; changes fights)", 0, apply_hit_counter},
    {"combo_29", "the combo step of action 29 deals its attack 20 (B37; changes fights)", 0, apply_combo_29},
    {"camera_speed", "the follow camera's speed limit as on the PS1: 41 units per 1/30 s, not 1.5 times that", 1, apply_camera_speed},
    {"adrenaline", "the N64's Adrenaline switch: with [game] adrenaline=0, no second bar and no health drain", 1, apply_adrenaline},
    {"fight_view", "the draw distance while a fight is framed: 1,750 or the N64's 3,050 ([game] fight_view)", 1, apply_fight_view},
    {"japan_easy", "PS1 Japan's difficulty rules, with [game] japan_easy=1: on Easy half damage to the hero, half the blocks, slower knives and fireballs, no boss helpers; on Hard the item lock below weapon level 2", 1, apply_japan_easy},
    {"japan_walls", "PS1 Japan's 14 invisible walls (B21): sectors in Chelsea, Thames Tunnel and Smithfield closed to the hero", 1, apply_japan_walls},
    {"japan_upgrades", "PS1 Japan's weapon-upgrade rewards, with [game] japan_upgrades=1: 5 more of every item per upgrade, a spare life at level 3", 1, apply_japan_upgrades},
    {"black_blood", "PS1 Germany's black blood, with [game] blood=1", 1, apply_black_blood},
    {"gat_gun", "the GAT gun (item 8) fires with the pistol's rules, with [game] gat_gun=1 (B03; the port's completion of an unfinished weapon)", 1, apply_gat_gun},
    {"screenshots", "Alt + S saves the screen in Direct3D too, without the developers' WIN.INI switch (L19)", 1, apply_screenshots},
    {"level_kit", "a game started on a later level gets that level's own item kit, as the consoles' password starts (L14)", 1, apply_level_kit},
    {"atr_item", "the cut ATR item in the levels, with [game] atr_item=1 (L12)", 1, apply_atr_item},
    {"top_down", "the unused top-down camera, with [game] top_down=1 (L16)", 1, apply_top_down},
    {"scares", "new scripted scare events built from the engine's own triggers, with [game] scares=1 (Phase 5 task 2; new content)", 1, apply_scares},
    {"progression", "reworked weapon progression, with [game] progression=1: a second upgrade of a level rewards, steeper damage steps, the hero tougher per level (Phase 5 task 3; new content)", 1, apply_progression},
    {"parry", "an optional Parry & Dodge mode, with [game] parry=1: a guard raised just in time parries any blow and opens a riposte, the first moments of a side or back jump avoid blows (Phase 5 task 3; new content)", 1, apply_parry},
    {"manche_tube", "the RECREATED Manche Tube level (new content, built by tools/port/manche_tube.py from your MAP1): Port Options page 4 starts a new game there (Phase 5 task 4)", 1, apply_manche_tube},
    {"combo_hints", "the combo hint on Easy only, on either difficulty or never ([game] combo_hints, as Japan's and the N64's View Combos)", 1, apply_combo_hints},
    /* after the patches whose state it shows */
    {"port_menu", "a Port Options screen in Options and the pause options, to switch the port's optional settings in the game", 1, apply_port_menu},    /* last: after every patch whose state it keeps */
    {"quick_save", "Phase 8 step 5: quick save (F5) and quick load (F9) anywhere in a level: a snapshot of the game's whole state (qsave.c; docs/engine/quicksave.md)", 0, apply_quick_save},
};

/* [game] mode (Phase 4 step 5), read once at start, before the patches:
     0 Custom (default): each patch's [patches] line decides, as always;
     1 Classic: the PC game of 1997 as it was, only made to run on today's Windows: the patches
       in g_classic_keep below and nothing else, whatever [patches] says. Every bug fix,
       behaviour change and console feature is left out, so the [game] switches have no effect
       and Port Options shows the PC's values;
     2 Enhanced: every patch on, whatever [patches] says, except those in g_own_line: hit_counter
       and combo_29 (they change fights; off by the user's decision of 2026-12-12), Phase 8's
       engine parts (Port Options' Modern Engine page: they replace the original look and sound,
       so they are the player's choice) and the test aids, which keep their own lines.
       The [game] switches (console variants) stay the player's choice.
   Port Options' "Mode" row writes it; it counts from the next start. */
/* g_mode: the mode this run started with; g_mode_saved: what ncport.ini holds now (declared
   above the port menu) */

static const char *const g_classic_keep[] = {
    "registry_log", "no_cd", "settings_per_user", "saves_per_user", "frame_cap", "video_modes",
    "direct3d_default", "focus_restore", "registry_bounds", "reduce_slots", "dpad", "port_menu"};

/* the patches Enhanced does not turn on: each by its own [patches] line */
static const char *const g_own_line[] = {
    "hit_counter", "combo_29", "render_d3d11", "sound_mixer", "quick_save",
    "render_capture", "tween_study"};

static const char *mode_name(int mode)
{
    return mode == 1 ? "Classic" : mode == 2 ? "Enhanced" : "Custom";
}

/* 1 if the patch is to be applied in this run; *why says when the mode decided it */
static int patch_wanted(const NCP_PATCH *p, const char **why)
{
    int i;

    *why = "";
    if (g_mode == 1) {
        for (i = 0; i < (int)(sizeof g_classic_keep / sizeof g_classic_keep[0]); i++)
            if (!strcmp(p->name, g_classic_keep[i]))
                return GetPrivateProfileIntA("patches", p->name, p->on_by_default, ncp_ini) != 0;
        *why = " (Classic mode)";
        return 0;
    }
    if (g_mode == 2) {
        for (i = 0; i < (int)(sizeof g_own_line / sizeof g_own_line[0]); i++)
            if (!strcmp(p->name, g_own_line[i]))
                return GetPrivateProfileIntA("patches", p->name, p->on_by_default, ncp_ini) != 0;
        *why = " (Enhanced mode)";
        return 1;
    }
    return GetPrivateProfileIntA("patches", p->name, p->on_by_default, ncp_ini) != 0;
}

void ncp_patches_apply(void)
{
    HMODULE exe = GetModuleHandleA(NULL);
    char why[160];
    int i;

    if (!is_nc10(exe, why, sizeof why)) {
        ncp_log("host: not NC.EXE 1.0 (%s): calls are passed on, no patches", why);
        return;
    }
    ncp_log("host: NC.EXE 1.0 (time stamp, image size and code CRC32 0x%08lX agree): patches "
            "allowed", NC10_CODE_CRC);
    g_mode = (int)GetPrivateProfileIntA("game", "mode", 0, ncp_ini);
    if (g_mode < 0 || g_mode > 2)
        g_mode = 0;
    g_mode_saved = g_mode;
    ncp_log("mode: %s ([game] mode=%d)%s", mode_name(g_mode), g_mode,
            g_mode == 1 ? ": only what the 1997 program needs to run" :
            g_mode == 2 ? ": every fix and feature patch; the two fight fixes, the Modern Engine parts and the test aids by their own lines" :
            ": each patch by its [patches] line");
    for (i = 0; i < (int)(sizeof patches / sizeof patches[0]); i++) {
        const NCP_PATCH *p = &patches[i];
        const char *by;
        if (!patch_wanted(p, &by)) {
            ncp_log("patch %s: off%s", p->name, by);
            continue;
        }
        ncp_log("patch %s: on%s: %s", p->name, by, p->what);
        if (!p->apply(exe))
            ncp_log("patch %s: NOT FULLY APPLIED (see the lines above)", p->name);
    }
}
