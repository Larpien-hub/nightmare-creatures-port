/* peruser.c: where the game's settings and saves go with the patches settings_per_user and
   saves_per_user (docs/PROXY.md), and the one-time copy of the old ones.

   The hooks that catch the game's calls are in patches.c; this file only decides where each call
   goes. It is a file of its own so that proxytest.exe can check it outside the game.

   Settings. NC.EXE 1.0 keeps them in HKEY_LOCAL_MACHINE\SOFTWARE\Activision\Nightmare Creatures,
   which only an administrator may change on Windows Vista and later. Without that right Windows
   either sends the writes to a hidden per-user copy (UAC's registry virtualisation) or refuses
   them, and then the game stops at its first settings read (docs/PC_RUNS.md, run 1). With
   settings_per_user the game's key and every folder in it are under HKEY_CURRENT_USER\Software\
   Activision\Nightmare Creatures instead: always writable, one set of settings per Windows user.

   Saves. NC.EXE 1.0 writes NIGHTMARE.0 to NIGHTMARE.5 into its install folder, which is not
   writable either when the game is installed under Program Files (Windows then sends them to
   %LOCALAPPDATA%\VirtualStore, or refuses them). With saves_per_user they go to a folder of the
   user's: by default "Nightmare Creatures" in the user's Saved Games folder.

   The first start. When the per-user key or the saves folder does not exist yet, the old
   settings or saves are copied into it, once: first from where the game kept them, then from
   UAC's per-user copy, which wins because that is what Windows showed the game. The old ones stay
   where they are: nothing is moved or deleted. */
#define _CRT_SECURE_NO_WARNINGS
#include "ncport.h"
#include <stdio.h>
#include <string.h>
#include <wchar.h>

/* `text` in UTF-8, for the log, so that any folder name can be shown */
const char *ncp_utf8(const WCHAR *text, char *buf, int size)
{
    if (!WideCharToMultiByte(CP_UTF8, 0, text, -1, buf, size, NULL, NULL))
        snprintf(buf, (size_t)size, "(a name of %u characters)", (unsigned)wcslen(text));
    return buf;
}

/* `a` + `b` + `c` into `out` (`count` characters); 0 if that does not fit */
static int join3(WCHAR *out, size_t count, const WCHAR *a, const WCHAR *b, const WCHAR *c)
{
    size_t na = wcslen(a), nb = wcslen(b), nc = wcslen(c);

    if (na + nb + nc + 1 > count)
        return 0;
    wmemcpy(out, a, na);
    wmemcpy(out + na, b, nb);
    wmemcpy(out + na + nb, c, nc + 1);
    return 1;
}

/* ------------------------------------------------------------------------------ settings */

#define GAME_KEY_LM "SOFTWARE\\Activision\\Nightmare Creatures"  /* the game's own, in HKLM */

int ncp_settings_map(HKEY root, const char *sub, HKEY *new_root, char *new_sub, size_t size)
{
    size_t n = sizeof GAME_KEY_LM - 1;

    if (root != HKEY_LOCAL_MACHINE || !sub || _strnicmp(sub, GAME_KEY_LM, n) != 0 ||
        (sub[n] && sub[n] != '\\'))
        return 0;
    if (sizeof NCP_GAME_KEY - 1 + strlen(sub + n) + 1 > size)
        return 0;
    *new_root = HKEY_CURRENT_USER;
    snprintf(new_sub, size, "%s%s", NCP_GAME_KEY, sub + n);   /* the same folder, if any */
    return 1;
}

static const char *type_name(DWORD type, char *buf, size_t size)
{
    switch (type) {
    case REG_SZ:
        return "REG_SZ";
    case REG_EXPAND_SZ:
        return "REG_EXPAND_SZ";
    case REG_BINARY:
        return "REG_BINARY";
    case REG_DWORD:
        return "REG_DWORD";
    case REG_MULTI_SZ:
        return "REG_MULTI_SZ";
    }
    snprintf(buf, size, "type %lu", type);
    return buf;
}

/* List the values of the open key `from` and of its folders in the log; `where` is the folder's
   place in the game's key. Returns the number of values. */
static int list_key(HKEY from, const WCHAR *where, int depth)
{
    WCHAR name[256], path[512];
    char text[600], kind[32];
    DWORD i, name_len, size, type;
    HKEY a;
    LONG r;
    int values = 0;

    for (i = 0;; i++) {
        name_len = sizeof name / sizeof name[0];
        r = RegEnumValueW(from, i, name, &name_len, NULL, &type, NULL, &size);
        if (r == ERROR_NO_MORE_ITEMS)
            break;
        if (r != ERROR_SUCCESS ||
            !join3(path, sizeof path / sizeof path[0], where, *where ? L"\\" : L"", name))
            continue;
        values++;
        ncp_log("settings:     %s (%s, %lu bytes as Windows stores it)",
                ncp_utf8(path, text, sizeof text), type_name(type, kind, sizeof kind), size);
    }
    if (depth >= 4)   /* the game's key holds one level of folders: this only stops a loop */
        return values;
    for (i = 0;; i++) {
        name_len = sizeof name / sizeof name[0];
        r = RegEnumKeyExW(from, i, name, &name_len, NULL, NULL, NULL, NULL);
        if (r == ERROR_NO_MORE_ITEMS)
            break;
        if (r != ERROR_SUCCESS ||
            !join3(path, sizeof path / sizeof path[0], where, *where ? L"\\" : L"", name) ||
            RegOpenKeyExW(from, name, 0, KEY_READ, &a) != ERROR_SUCCESS)
            continue;
        values += list_key(a, path, depth + 1);
        RegCloseKey(a);
    }
    return values;
}

/* Copy the open key `from`, its values and folders, into the open key `to`; values that `to`
   already has are replaced. Returns the number of values copied, or -1.
   RegCopyTreeW copies each value's bytes exactly as Windows stores them. The obvious copy, read
   then write, is not exact for the game's binary values: the game stores them as REG_MULTI_SZ
   text, and on writing such text Windows may or may not add a closing zero, depending on the byte
   that happens to follow the data in memory. proxytest showed both: the same 72 bytes, written
   twice the same way, were stored once as 144 bytes and once as 146, and the second reads back to
   the game one byte longer (73). The game ignores a value of the wrong size (B45); to_binary
   below makes the copies exact. */
static int copy_key(HKEY from, HKEY to)
{
    int values = list_key(from, L"", 0);
    LONG r = RegCopyTreeW(from, NULL, to);

    if (r != ERROR_SUCCESS) {
        ncp_log("settings:     NOT copied (error %ld)", r);
        return -1;
    }
    return values;
}

/* The size LoadConfiguration (0x449430) wants for each of the game's binary values: a value of
   any other size is ignored and the default kept (CONFIRMED in code: the compare after each
   LSYS_RegGetValue). The game stores them as REG_MULTI_SZ text; see ncp_settings_binary. */
static const struct {
    const WCHAR *name;
    DWORD size;
} binary_sizes[] = {
    {L"Gamma", 1}, {L"CD", 1}, {L"Effect", 1}, {L"Selection", 4}, {L"Joystick", 72},
    {L"Keyboard", 72},
};

/* Turn every REG_MULTI_SZ value in the open key `key` and its folders into REG_BINARY holding
   the bytes the game wrote. The text is turned back into the game's bytes with Windows' ANSI
   conversion, the one the game's own reads would make. A closing zero that Windows added on its
   own makes a value one byte too long: zero bytes beyond the size the game wants are cut. */
static int to_binary(HKEY key, const WCHAR *where, int depth)
{
    WCHAR name[256], path[512], text_w[2048];
    BYTE bytes[4096];
    char text[600];
    DWORD i, name_len, size, type, k;
    int n, changed = 0;
    HKEY a;
    LONG r;

    for (i = 0;; i++) {
        name_len = sizeof name / sizeof name[0];
        size = sizeof text_w;
        r = RegEnumValueW(key, i, name, &name_len, NULL, &type, (BYTE *)text_w, &size);
        if (r == ERROR_NO_MORE_ITEMS)
            break;
        if (r != ERROR_SUCCESS || type != REG_MULTI_SZ ||
            !join3(path, sizeof path / sizeof path[0], where, *where ? L"\\" : L"", name))
            continue;
        n = size / 2 ? WideCharToMultiByte(CP_ACP, 0, text_w, (int)(size / 2), (char *)bytes,
                                           sizeof bytes, NULL, NULL) : 0;
        for (k = 0; k < sizeof binary_sizes / sizeof binary_sizes[0]; k++)
            if (!_wcsicmp(name, binary_sizes[k].name))
                while ((DWORD)n > binary_sizes[k].size && bytes[n - 1] == 0)
                    n--;
        if (RegSetValueExW(key, name, 0, REG_BINARY, bytes, (DWORD)n) == ERROR_SUCCESS) {
            changed++;
            ncp_log("settings:     %s: REG_MULTI_SZ text (%lu bytes) stored as REG_BINARY, %d "
                    "bytes", ncp_utf8(path, text, sizeof text), size, n);
        }
    }
    if (depth >= 4)
        return changed;
    for (i = 0;; i++) {
        name_len = sizeof name / sizeof name[0];
        r = RegEnumKeyExW(key, i, name, &name_len, NULL, NULL, NULL, NULL);
        if (r == ERROR_NO_MORE_ITEMS)
            break;
        if (r != ERROR_SUCCESS ||
            !join3(path, sizeof path / sizeof path[0], where, *where ? L"\\" : L"", name) ||
            RegOpenKeyExW(key, name, 0, KEY_READ | KEY_WRITE, &a) != ERROR_SUCCESS)
            continue;
        changed += to_binary(a, path, depth + 1);
        RegCloseKey(a);
    }
    return changed;
}

int ncp_settings_copy_old(HKEY to_root, const WCHAR *to, const NCP_REG_PLACE *from, int count)
{
    HKEY dst = NULL, src;
    int i, n, copied = 0;

    if (RegOpenKeyExW(to_root, to, 0, KEY_READ, &src) == ERROR_SUCCESS) {
        RegCloseKey(src);
        return -1;
    }
    for (i = 0; i < count; i++) {
        if (RegOpenKeyExW(from[i].root, from[i].path, 0, KEY_READ, &src) != ERROR_SUCCESS) {
            ncp_log("settings:   %s: none", from[i].label);
            continue;
        }
        if (!dst && RegCreateKeyExW(to_root, to, 0, NULL, 0, KEY_ALL_ACCESS, NULL, &dst,
                                    NULL) != ERROR_SUCCESS) {
            ncp_log("settings:   the per-user key cannot be made: nothing copied");
            RegCloseKey(src);
            return 0;
        }
        ncp_log("settings:   %s:", from[i].label);
        n = copy_key(src, dst);
        if (n > 0)
            copied += n;
        RegCloseKey(src);
    }
    if (dst) {
        ncp_log("settings:   the game's binary values, made exact:");
        to_binary(dst, L"", 0);
        RegCloseKey(dst);
    }
    return copied;
}

void ncp_settings_first_start(void)
{
    /* In this order, so that UAC's per-user copy wins: it is what Windows showed the game. A
       32-bit program's HKLM\SOFTWARE is HKLM\SOFTWARE\WOW6432Node on 64-bit Windows; Windows
       does that by itself for this DLL, as it does for the game. */
    static const NCP_REG_PLACE old[] = {
        {"the machine key, HKLM\\" GAME_KEY_LM, HKEY_LOCAL_MACHINE, L"" GAME_KEY_LM},
        {"UAC's per-user copy (32-bit Windows), HKCU\\Software\\Classes\\VirtualStore\\MACHINE"
         "\\" GAME_KEY_LM, HKEY_CURRENT_USER,
         L"Software\\Classes\\VirtualStore\\MACHINE\\" GAME_KEY_LM},
        {"UAC's per-user copy (64-bit Windows), HKCU\\Software\\Classes\\VirtualStore\\MACHINE"
         "\\SOFTWARE\\WOW6432Node\\Activision\\Nightmare Creatures", HKEY_CURRENT_USER,
         L"Software\\Classes\\VirtualStore\\MACHINE\\SOFTWARE\\WOW6432Node\\Activision"
         L"\\Nightmare Creatures"},
    };
    HKEY k;
    int n;

    if (RegOpenKeyExW(HKEY_CURRENT_USER, L"" NCP_GAME_KEY, 0, KEY_READ, &k) == ERROR_SUCCESS) {
        RegCloseKey(k);
        ncp_log("settings: the game's settings are in HKCU\\%s", NCP_GAME_KEY);
        return;
    }
    ncp_log("settings: HKCU\\%s does not exist yet: the old settings are copied into it, once",
            NCP_GAME_KEY);
    n = ncp_settings_copy_old(HKEY_CURRENT_USER, L"" NCP_GAME_KEY, old,
                              (int)(sizeof old / sizeof old[0]));
    if (n > 0)
        ncp_log("settings: %d values copied; the game's settings are in HKCU\\%s from now on", n,
                NCP_GAME_KEY);
    else
        ncp_log("settings: no old values: the game makes its settings in HKCU\\%s itself, with "
                "its defaults", NCP_GAME_KEY);
}

/* --------------------------------------------------------------------------------- saves */

static CRITICAL_SECTION g_lock;
static int g_lock_ready;
static int g_state;                /* 0: not set up yet; 1: ready; -1: not usable */
static char g_game[MAX_PATH];      /* the game folder, as the game names its files (ANSI) */
static WCHAR g_game_w[MAX_PATH];   /* the same in Unicode; neither ends in a backslash */
static WCHAR g_setting[MAX_PATH];  /* [saves] folder, as written in ncport.ini */
static WCHAR g_saves[MAX_PATH];    /* the saves folder, once set up */

static void drop_final_backslash(WCHAR *path)
{
    size_t n = wcslen(path);

    if (n > 1 && (path[n - 1] == L'\\' || path[n - 1] == L'/'))
        path[n - 1] = 0;
}

/* 1 if `name` is NIGHTMARE.<digits>, in any case: a save slot's file */
static int is_save_name(const char *name)
{
    if (_strnicmp(name, "NIGHTMARE.", 10) != 0 || !name[10])
        return 0;
    for (name += 10; *name; name++)
        if (*name < '0' || *name > '9')
            return 0;
    return 1;
}

static int is_save_name_w(const WCHAR *name)
{
    if (_wcsnicmp(name, L"NIGHTMARE.", 10) != 0 || !name[10])
        return 0;
    for (name += 10; *name; name++)
        if (*name < L'0' || *name > L'9')
            return 0;
    return 1;
}

int ncp_saves_init(const WCHAR *game_folder, const WCHAR *setting)
{
    WCHAR full[MAX_PATH];
    DWORD n;

    if (!g_lock_ready) {
        InitializeCriticalSection(&g_lock);
        g_lock_ready = 1;
    }
    g_game[0] = 0;
    n = GetFullPathNameW(game_folder, MAX_PATH, full, NULL);
    if (!n || n >= MAX_PATH)
        return 0;
    drop_final_backslash(full);
    /* the game's own paths are ANSI: the same conversion Windows makes for it */
    if (!WideCharToMultiByte(CP_ACP, 0, full, -1, g_game, MAX_PATH, NULL, NULL))
        return 0;
    wcscpy(g_game_w, full);
    lstrcpynW(g_setting, setting ? setting : L"", MAX_PATH);
    g_saves[0] = 0;
    g_state = 0;
    return 1;
}

int ncp_saves_default_folder(WCHAR *out, size_t count, int create)
{
    typedef HRESULT(WINAPI * GETKNOWNFOLDER)(const GUID *, DWORD, HANDLE, WCHAR **);
    typedef void(WINAPI * TASKFREE)(void *);
    /* FOLDERID_SavedGames, {4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4}: "Saved Games" in the profile */
    static const GUID saved_games = {0x4C5C32FF, 0xBB9D, 0x43B0,
                                     {0xB5, 0xB4, 0x2D, 0x72, 0xE5, 0x4E, 0xAA, 0xA4}};
    HMODULE shell = LoadLibraryW(L"shell32.dll"), ole = LoadLibraryW(L"ole32.dll");
    GETKNOWNFOLDER get_folder = NULL;
    TASKFREE task_free = NULL;
    WCHAR *folder = NULL;
    int ok;

    /* Loaded here, at the game's first save access, and not when the DLL starts: Windows does
       not allow loading other DLLs while it is still starting this one. */
    if (shell)
        get_folder = (GETKNOWNFOLDER)(ULONG_PTR)GetProcAddress(shell, "SHGetKnownFolderPath");
    if (ole)
        task_free = (TASKFREE)(ULONG_PTR)GetProcAddress(ole, "CoTaskMemFree");
    if (!get_folder || !task_free)
        return 0;
    /* 0x8000 = KF_FLAG_CREATE: make the Saved Games folder if it is missing */
    if (FAILED(get_folder(&saved_games, create ? 0x8000u : 0u, NULL, &folder)) || !folder)
        return 0;
    ok = join3(out, count, folder, L"\\", L"Nightmare Creatures");
    task_free(folder);
    return ok;
}

/* the saves folder that the settings ask for, as a full path; 0 and the reason if there is none */
static int saves_folder(WCHAR *out, char *why, size_t why_size)
{
    WCHAR expanded[MAX_PATH], joined[MAX_PATH];
    DWORD n;

    if (!g_setting[0]) {
        if (ncp_saves_default_folder(out, MAX_PATH, 1))
            return 1;
        snprintf(why, why_size, "Windows did not give the Saved Games folder");
        return 0;
    }
    n = ExpandEnvironmentStringsW(g_setting, expanded, MAX_PATH);
    if (!n || n > MAX_PATH) {
        snprintf(why, why_size, "the [saves] folder setting is too long");
        return 0;
    }
    /* a relative path is taken from the game folder */
    if (expanded[0] == L'\\' || expanded[0] == L'/' || (expanded[0] && expanded[1] == L':'))
        lstrcpynW(joined, expanded, MAX_PATH);
    else if (!join3(joined, MAX_PATH, g_game_w, L"\\", expanded)) {
        snprintf(why, why_size, "the [saves] folder path is too long");
        return 0;
    }
    n = GetFullPathNameW(joined, MAX_PATH, out, NULL);
    if (!n || n >= MAX_PATH) {
        snprintf(why, why_size, "the [saves] folder path is not usable");
        return 0;
    }
    drop_final_backslash(out);
    return 1;
}

/* Make folder `path` (a full path) and the folders above it that are missing. */
static int make_folder(const WCHAR *path)
{
    WCHAR part[MAX_PATH];
    size_t i;
    DWORD attr;

    for (i = 0; path[i] && i < MAX_PATH - 1; i++) {
        part[i] = path[i];
        if (!path[i + 1] || path[i + 1] == L'\\' || path[i + 1] == L'/') {
            part[i + 1] = 0;
            CreateDirectoryW(part, NULL);  /* fails, harmlessly, for a drive and existing folders */
        }
    }
    attr = GetFileAttributesW(path);
    return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY);
}

/* Copy every save file of `folder` into the saves folder, replacing a copy already there. */
static int copy_saves_from(const WCHAR *folder, const char *label)
{
    WIN32_FIND_DATAW found;
    WCHAR pattern[MAX_PATH], from[MAX_PATH], to[MAX_PATH];
    char text[3 * MAX_PATH], name[3 * MAX_PATH];
    HANDLE h;
    int copied = 0;

    if (!join3(pattern, MAX_PATH, folder, L"\\", L"NIGHTMARE.*"))
        return 0;
    h = FindFirstFileW(pattern, &found);
    ncp_log("saves:   %s, %s%s", label, ncp_utf8(folder, text, sizeof text),
            h == INVALID_HANDLE_VALUE ? ": none" : ":");
    if (h == INVALID_HANDLE_VALUE)
        return 0;
    do {
        if ((found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || !is_save_name_w(found.cFileName) ||
            !join3(from, MAX_PATH, folder, L"\\", found.cFileName) ||
            !join3(to, MAX_PATH, g_saves, L"\\", found.cFileName))
            continue;
        if (CopyFileW(from, to, FALSE)) {
            copied++;
            ncp_log("saves:     %s (%lu bytes): copied", ncp_utf8(found.cFileName, name, sizeof name),
                    found.nFileSizeLow);
        } else
            ncp_log("saves:     %s: NOT copied (error %lu)",
                    ncp_utf8(found.cFileName, name, sizeof name), GetLastError());
    } while (FindNextFileW(h, &found));
    FindClose(h);
    return copied;
}

static void copy_old_saves(void)
{
    WCHAR local[MAX_PATH], store[MAX_PATH];
    DWORD n;
    int copied;

    ncp_log("saves: the folder is new: the old saves are copied into it, once");
    copied = copy_saves_from(g_game_w, "the game folder");
    /* Where UAC's file virtualisation kept the game's writes when the game folder was not
       writable: %LOCALAPPDATA%\VirtualStore\<the game folder without its drive>. The game read
       its saves from there too, so these copies come second and win. */
    n = GetEnvironmentVariableW(L"LOCALAPPDATA", local, MAX_PATH);
    if (n && n < MAX_PATH && g_game_w[0] && g_game_w[1] == L':' && g_game_w[2] == L'\\' &&
        join3(store, MAX_PATH, local, L"\\VirtualStore", g_game_w + 2))
        copied += copy_saves_from(store, "UAC's per-user copy of the game folder");
    ncp_log("saves: %d old save file%s copied", copied, copied == 1 ? "" : "s");
}

static int saves_setup(void)
{
    WCHAR folder[MAX_PATH];
    char text[3 * MAX_PATH], why[160];
    DWORD attr;
    int made;

    if (!saves_folder(folder, why, sizeof why)) {
        ncp_log("saves: %s: the saves stay in the game folder", why);
        return 0;
    }
    attr = GetFileAttributesW(folder);
    made = attr == INVALID_FILE_ATTRIBUTES;
    if (!made && !(attr & FILE_ATTRIBUTE_DIRECTORY)) {
        ncp_log("saves: %s is a file, not a folder: the saves stay in the game folder",
                ncp_utf8(folder, text, sizeof text));
        return 0;
    }
    if (made && !make_folder(folder)) {
        ncp_log("saves: %s cannot be made (error %lu): the saves stay in the game folder",
                ncp_utf8(folder, text, sizeof text), GetLastError());
        return 0;
    }
    wcscpy(g_saves, folder);
    ncp_log("saves: the game's saves are in %s%s", ncp_utf8(folder, text, sizeof text),
            made ? " (made now)" : "");
    if (made)
        copy_old_saves();
    return 1;
}

/* A file of the port's own (the quick save) in the saves folder: the folder is set up as for the
   game's first save. 0 when saves_per_user is off or the folder is not usable. */
int ncp_saves_file(const WCHAR *name, WCHAR *out, size_t count)
{
    int state;
    if (!g_game[0] || !g_lock_ready)
        return 0;
    EnterCriticalSection(&g_lock);
    if (!g_state)
        g_state = saves_setup() ? 1 : -1;
    state = g_state;
    LeaveCriticalSection(&g_lock);
    if (state != 1)
        return 0;
    return join3(out, count, g_saves, L"\\", name);
}

int ncp_saves_map(const char *path, WCHAR *out, size_t count)
{
    char full[MAX_PATH], *name = NULL;
    const char *p, *last;
    size_t len, i;
    DWORD n;
    int state;

    if (!path || !g_game[0])
        return 0;
    /* The name alone first: this is where nearly every call of the game stops. */
    for (last = p = path; *p; p++)
        if (*p == '\\' || *p == '/' || *p == ':')
            last = p + 1;
    if (!is_save_name(last))
        return 0;
    n = GetFullPathNameA(path, sizeof full, full, &name);
    if (!n || n >= sizeof full || !name || name == full || !is_save_name(name))
        return 0;
    name[-1] = 0;                    /* `full` is now the file's folder */
    if (lstrcmpiA(full, g_game) != 0)
        return 0;                    /* a file of that name elsewhere: not one of the game's saves */
    EnterCriticalSection(&g_lock);
    if (!g_state)
        g_state = saves_setup() ? 1 : -1;
    state = g_state;
    LeaveCriticalSection(&g_lock);
    len = wcslen(g_saves);
    if (state != 1 || len + 1 + strlen(name) + 1 > count)
        return 0;
    wcscpy(out, g_saves);
    out[len++] = L'\\';
    for (i = 0; name[i]; i++)
        out[len++] = (WCHAR)(unsigned char)name[i];   /* the name is plain ASCII */
    out[len] = 0;
    return 1;
}
