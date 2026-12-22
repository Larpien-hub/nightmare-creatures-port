/* installer.c: the player's installer for the Nightmare Creatures port.

   What it does
   ------------
   It installs the game from the player's OWN copy (the Windows CD, version 1.0) and adds the
   port. It contains no game files: only the port's WINMM.dll and ncport.ini (our own work,
   embedded as resources, see installer.rc), and the recipes of the extras (extras.c: the partner
   hero in every level, the recreated Manche Tube level, the Crowley prototype and, from the PS1
   Europe disc if the player gives it, the attract demos), which rebuild them from the player's
   own files and check each against the files built by our Python tools.

   1. The source, one of:
        * a CD drive or any folder with the CD's layout (DATA\NC.EXE, CRH\...), such as a
          mounted image or a copy of the CD's files;
        * a disc image: a .cue sheet with its .bin file(s), or a plain .iso (no music in an .iso);
        * an installed copy of the game (NC.EXE at the top; the films and music then come only
          if a CRH or MUSIC folder is there too).
   2. Copies the CD's DATA folder (the game) to the chosen folder and checks that NC.EXE is the
      1997-12-04 build of version 1.0, the only one the port patches. Copies the films (CRH).
   3. Writes the CD's music, audio tracks 2 to 25, as MUSIC\track02.wav ... track25.wav, which
      the port plays instead of CD audio. From a .cue/.bin image it reads the tracks directly. The
      widely shared 2011 rebuild of the CD has every track boundary from track 3 on about 1.8 s
      late (docs/INVENTORY.md 4.6); the installer measures where each song starts and corrects
      that. From a physical CD it reads the audio with the drive's raw read.
   4. Gets dgVoodoo2 (a free DirectX wrapper the game needs on modern Windows) from its official
      GitHub release, checks its SHA-256, and takes DDraw.dll, D3DImm.dll and dgVoodoo.conf out
      of it with Windows' own tar.exe. dgVoodoo.conf gets our settings (full screen through
      dgVoodoo2, aspect ratio kept, no watermark, the game not allowed to switch the display).
   4b. Builds the extras by recipe (extras.c).
   5. Writes WINMM.dll and ncport.ini (an existing ncport.ini is kept: the player's settings),
      shortcuts on the desktop and in the Start menu, and install.log + ncport_files.txt.

   Uninstall removes exactly the files listed in ncport_files.txt, the empty folders left and the
   shortcuts. Saves and settings stay (Saved Games\Nightmare Creatures and the registry key
   HKCU\Software\Activision\Nightmare Creatures).

   Command line (for testing; the window is the normal way):
     NightmareCreaturesPort-Setup.exe /install /source=<path> /target=<folder> [/dgvoodoo=<zip>]
                                      [/ps1eur=<PS1 Europe .cue>] [/nomusic] [/noshortcuts]
     NightmareCreaturesPort-Setup.exe /uninstall /target=<folder>
   Exit code 0 = done. The log goes to <folder>\install.log either way.

   Build: port/build.py installer. */

#define WIN32_LEAN_AND_MEAN
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <winioctl.h>
#include <ntddcdrm.h>
#include <commctrl.h>
#include <commdlg.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <urlmon.h>
#include <bcrypt.h>
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#pragma comment(linker, "\"/manifestdependency:type='win32' name='Microsoft.Windows.Common-Controls' version='6.0.0.0' processorArchitecture='*' publicKeyToken='6595b64144ccf1df' language='*'\"")

#define IDR_WINMM 101
#define IDR_INI   102

#define APP_TITLE L"Nightmare Creatures port: installer"
#define SHORTCUT_NAME L"Nightmare Creatures (port)"
#define DEFAULT_TARGET L"C:\\Games\\Nightmare Creatures"
#define FILES_LIST L"ncport_files.txt"

/* NC.EXE as pressed on the CD: version 1.0, linked 1997-12-04 (docs/INVENTORY.md). */
static const char NC_EXE_SHA256[] = "15101c877e3fae8376e434847fb07b773fac0f34a8357288946305c1d5bcfd14";
/* dgVoodoo2 2.87.6, the version the port was tested with (tools/setup/get_third_party.sh). */
static const wchar_t DGV_URL[] = L"https://github.com/dege-diosg/dgVoodoo2/releases/download/2.87.6/dgVoodoo2_87_6.zip";
static const char DGV_SHA256[] = "9afa493396feec7108f42a2d97661eef96bbaac5addf0dfb5cfbc3001cd76a0a";

#define SECTOR 2352
#define FIRST_TRACK 2
#define LAST_TRACK 25

/* ------------------------------------------------------------------ state, log, progress */

typedef struct {
    wchar_t source[MAX_PATH];
    wchar_t target[MAX_PATH];
    wchar_t dgv_zip[MAX_PATH];   /* a dgVoodoo2 zip given by the player; empty = download */
    wchar_t ps1eur[MAX_PATH];    /* optional: the PS1 Europe disc's .cue, for the attract demos */
    int music, shortcuts;
} Options;

static HWND g_wnd, g_log, g_progress;
static FILE *g_logfile;
static FILE *g_list;             /* ncport_files.txt: every file we write */
static volatile LONG g_busy;
static int g_quiet;
static unsigned long long g_done, g_total;
static wchar_t g_target[MAX_PATH];

#define WM_APP_LOG  (WM_APP + 1)
#define WM_APP_PROG (WM_APP + 2)
#define WM_APP_DONE (WM_APP + 3)

static void say(const wchar_t *fmt, ...)
{
    wchar_t buf[1024];
    va_list ap;
    va_start(ap, fmt);
    _vsnwprintf(buf, 1023, fmt, ap);
    buf[1023] = 0;
    va_end(ap);
    if (g_logfile) {
        char u8[4096];
        WideCharToMultiByte(CP_UTF8, 0, buf, -1, u8, sizeof u8, NULL, NULL);
        fprintf(g_logfile, "%s\n", u8);
        fflush(g_logfile);
    }
    if (g_wnd && !g_quiet) {
        size_t n = wcslen(buf) + 3;
        wchar_t *copy = (wchar_t *)malloc(n * sizeof(wchar_t));
        if (copy) {
            swprintf(copy, n, L"%s\r\n", buf);
            PostMessageW(g_wnd, WM_APP_LOG, 0, (LPARAM)copy);
        }
    }
}

static void progress(unsigned long long add)
{
    g_done += add;
    if (g_wnd && !g_quiet && g_total) {
        int pct = (int)(g_done * 1000 / g_total);
        PostMessageW(g_wnd, WM_APP_PROG, pct > 1000 ? 1000 : pct, 0);
    }
}

/* Record a written file (relative to the target) for the uninstaller. */
static void listed(const wchar_t *full)
{
    if (!g_list) return;
    size_t n = wcslen(g_target);
    const wchar_t *rel = (_wcsnicmp(full, g_target, n) == 0 && full[n] == L'\\') ? full + n + 1 : full;
    char u8[MAX_PATH * 3];
    WideCharToMultiByte(CP_UTF8, 0, rel, -1, u8, sizeof u8, NULL, NULL);
    fprintf(g_list, "%s\n", u8);
    fflush(g_list);
}

/* ------------------------------------------------------------------ small helpers */

static int exists_file(const wchar_t *p)
{
    DWORD a = GetFileAttributesW(p);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static int exists_dir(const wchar_t *p)
{
    DWORD a = GetFileAttributesW(p);
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
}

static void join(wchar_t *out, const wchar_t *a, const wchar_t *b)
{
    size_t n = wcslen(a);
    swprintf(out, MAX_PATH, (n && a[n - 1] == L'\\') ? L"%s%s" : L"%s\\%s", a, b);
}

static int make_dirs(const wchar_t *path)
{
    wchar_t tmp[MAX_PATH];
    wcsncpy(tmp, path, MAX_PATH - 1);
    tmp[MAX_PATH - 1] = 0;
    for (wchar_t *p = tmp + 3; *p; p++) {
        if (*p == L'\\') {
            *p = 0;
            CreateDirectoryW(tmp, NULL);
            *p = L'\\';
        }
    }
    return CreateDirectoryW(tmp, NULL) || GetLastError() == ERROR_ALREADY_EXISTS;
}

static void parent_dirs(const wchar_t *file)
{
    wchar_t d[MAX_PATH];
    wcsncpy(d, file, MAX_PATH - 1);
    d[MAX_PATH - 1] = 0;
    wchar_t *s = wcsrchr(d, L'\\');
    if (s) { *s = 0; make_dirs(d); }
}

static const wchar_t *ext_of(const wchar_t *p)
{
    const wchar_t *d = wcsrchr(p, L'.'), *s = wcsrchr(p, L'\\');
    return (d && (!s || d > s)) ? d : L"";
}

/* SHA-256 of a file, as lowercase hex, through Windows' own BCrypt. */
static int sha256_file(const wchar_t *path, char hex[65])
{
    BCRYPT_ALG_HANDLE alg = NULL;
    BCRYPT_HASH_HANDLE h = NULL;
    unsigned char digest[32];
    int ok = 0;
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return 0;
    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, NULL, 0) == 0 &&
        BCryptCreateHash(alg, &h, NULL, 0, NULL, 0, 0) == 0) {
        static unsigned char buf[1 << 20];
        DWORD got;
        ok = 1;
        while (ReadFile(f, buf, sizeof buf, &got, NULL) && got)
            if (BCryptHashData(h, buf, got, 0)) { ok = 0; break; }
        if (ok && BCryptFinishHash(h, digest, 32, 0) == 0) {
            for (int i = 0; i < 32; i++) sprintf(hex + 2 * i, "%02x", digest[i]);
            hex[64] = 0;
        } else ok = 0;
    }
    if (h) BCryptDestroyHash(h);
    if (alg) BCryptCloseAlgorithmProvider(alg, 0);
    CloseHandle(f);
    return ok;
}

static int write_all(const wchar_t *path, const void *data, DWORD size)
{
    parent_dirs(path);
    HANDLE f = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return 0;
    DWORD put = 0;
    int ok = WriteFile(f, data, size, &put, NULL) && put == size;
    CloseHandle(f);
    if (ok) listed(path);
    return ok;
}

/* Copy one file; existing files are replaced. Read-only flags from a CD are dropped. */
static int copy_one(const wchar_t *src, const wchar_t *dst)
{
    parent_dirs(dst);
    SetFileAttributesW(dst, FILE_ATTRIBUTE_NORMAL);
    if (!CopyFileW(src, dst, FALSE)) {
        say(L"  could not copy %s (error %lu)", src, GetLastError());
        return 0;
    }
    SetFileAttributesW(dst, FILE_ATTRIBUTE_NORMAL);
    listed(dst);
    WIN32_FILE_ATTRIBUTE_DATA fa;
    if (GetFileAttributesExW(dst, GetFileExInfoStandard, &fa))
        progress(((unsigned long long)fa.nFileSizeHigh << 32) | fa.nFileSizeLow);
    return 1;
}

/* Copy a folder tree. Returns the number of files, or -1 on an error. */
static int copy_tree(const wchar_t *src, const wchar_t *dst)
{
    wchar_t pat[MAX_PATH], s[MAX_PATH], d[MAX_PATH];
    WIN32_FIND_DATAW fd;
    int n = 0;
    join(pat, src, L"*");
    HANDLE h = FindFirstFileW(pat, &fd);
    if (h == INVALID_HANDLE_VALUE) return 0;
    make_dirs(dst);
    do {
        if (!wcscmp(fd.cFileName, L".") || !wcscmp(fd.cFileName, L"..")) continue;
        join(s, src, fd.cFileName);
        join(d, dst, fd.cFileName);
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            int k = copy_tree(s, d);
            if (k < 0) { FindClose(h); return -1; }
            n += k;
        } else {
            if (!copy_one(s, d)) { FindClose(h); return -1; }
            n++;
        }
    } while (FindNextFileW(h, &fd));
    FindClose(h);
    return n;
}

static unsigned long long tree_size(const wchar_t *dir)
{
    wchar_t pat[MAX_PATH], s[MAX_PATH];
    WIN32_FIND_DATAW fd;
    unsigned long long n = 0;
    join(pat, dir, L"*");
    HANDLE h = FindFirstFileW(pat, &fd);
    if (h == INVALID_HANDLE_VALUE) return 0;
    do {
        if (!wcscmp(fd.cFileName, L".") || !wcscmp(fd.cFileName, L"..")) continue;
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            join(s, dir, fd.cFileName);
            n += tree_size(s);
        } else n += ((unsigned long long)fd.nFileSizeHigh << 32) | fd.nFileSizeLow;
    } while (FindNextFileW(h, &fd));
    FindClose(h);
    return n;
}

/* WAV header for 44.1 kHz 16-bit stereo, the CD's audio. */
static void wav_header(unsigned char h[44], DWORD bytes)
{
    DWORD v;
    memcpy(h, "RIFF", 4); v = bytes + 36; memcpy(h + 4, &v, 4);
    memcpy(h + 8, "WAVEfmt ", 8); v = 16; memcpy(h + 16, &v, 4);
    WORD w = 1; memcpy(h + 20, &w, 2); w = 2; memcpy(h + 22, &w, 2);
    v = 44100; memcpy(h + 24, &v, 4); v = 44100 * 4; memcpy(h + 28, &v, 4);
    w = 4; memcpy(h + 32, &w, 2); w = 16; memcpy(h + 34, &w, 2);
    memcpy(h + 36, "data", 4); memcpy(h + 40, &bytes, 4);
}

/* ------------------------------------------------------------------ disc images */

typedef struct {
    int number, audio, user_size, user_off; /* user_size 2048 for data; payload offset in a sector */
    int sector;                             /* bytes per sector in the file: 2352 or 2048 */
    wchar_t file[MAX_PATH];
    long long file_index1, file_end;        /* sectors inside the file */
    long long lba;                          /* disc address of INDEX 01 */
    long long file_base;                    /* disc address of the file's first sector */
} Track;

typedef struct {
    Track t[100];
    int n;
    HANDLE fh;                              /* the data track's file */
    int data;                               /* index of the data track */
} Image;

static int msf(const char *s)
{
    int m, se, f;
    return sscanf(s, "%d:%d:%d", &m, &se, &f) == 3 ? (m * 60 + se) * 75 + f : -1;
}

static long long file_size(const wchar_t *p)
{
    WIN32_FILE_ATTRIBUTE_DATA fa;
    if (!GetFileAttributesExW(p, GetFileExInfoStandard, &fa)) return -1;
    return ((long long)fa.nFileSizeHigh << 32) | fa.nFileSizeLow;
}

/* Read a .cue sheet (FILE / TRACK / INDEX / PREGAP), laid out as tools/disc/cdimage.py does. */
static int parse_cue(const wchar_t *cue, Image *im)
{
    FILE *f = _wfopen(cue, L"rb");
    if (!f) return 0;
    wchar_t base[MAX_PATH], bin[MAX_PATH] = L"";
    wcsncpy(base, cue, MAX_PATH - 1);
    base[MAX_PATH - 1] = 0;
    wchar_t *sl = wcsrchr(base, L'\\');
    if (sl) sl[1] = 0; else base[0] = 0;
    char line[512];
    long long idx0[100], pregap[100];
    memset(im, 0, sizeof *im);
    im->data = -1;
    while (fgets(line, sizeof line, f)) {
        char *p = line;
        while (*p == ' ' || *p == '\t') p++;
        if (!_strnicmp(p, "FILE", 4)) {
            char name[400] = "";
            char *q = strchr(p, '"');
            if (q) { char *e = strchr(q + 1, '"'); if (e) { *e = 0; strncpy(name, q + 1, 399); } }
            else sscanf(p + 4, "%399s", name);
            char *b = strrchr(name, '\\'), *b2 = strrchr(name, '/');
            if (b2 > b) b = b2;
            wchar_t wname[400];
            MultiByteToWideChar(CP_ACP, 0, b ? b + 1 : name, -1, wname, 400);
            swprintf(bin, MAX_PATH, L"%s%s", base, wname);
        } else if (!_strnicmp(p, "TRACK", 5) && im->n < 100) {
            Track *t = &im->t[im->n];
            char mode[32] = "";
            sscanf(p + 5, "%d %31s", &t->number, mode);
            t->audio = !_stricmp(mode, "AUDIO");
            t->sector = strstr(mode, "2048") ? 2048 : SECTOR;
            t->user_off = !_strnicmp(mode, "MODE2", 5) && t->sector == SECTOR ? 24 : (t->sector == SECTOR ? 16 : 0);
            t->user_size = 2048;
            wcsncpy(t->file, bin, MAX_PATH - 1);
            t->file_index1 = -1;
            idx0[im->n] = -1;
            pregap[im->n] = 0;
            im->n++;
        } else if (!_strnicmp(p, "INDEX", 5) && im->n) {
            int i;
            char pos[32];
            if (sscanf(p + 5, "%d %31s", &i, pos) == 2) {
                if (i == 1) im->t[im->n - 1].file_index1 = msf(pos);
                if (i == 0) idx0[im->n - 1] = msf(pos);
            }
        } else if (!_strnicmp(p, "PREGAP", 6) && im->n) {
            char pos[32];
            if (sscanf(p + 6, "%31s", pos) == 1) pregap[im->n - 1] = msf(pos);
        }
    }
    fclose(f);
    if (!im->n) return 0;
    long long disc = 0;
    for (int i = 0; i < im->n;) {
        int j = i;
        while (j < im->n && !wcscmp(im->t[j].file, im->t[i].file)) j++;
        long long size = file_size(im->t[i].file);
        if (size < 0) { say(L"  missing image file: %s", im->t[i].file); return 0; }
        long long nsect = size / im->t[i].sector, missing = 0;
        for (int k = i; k < j; k++) {
            Track *t = &im->t[k];
            if (t->file_index1 < 0) return 0;
            missing += pregap[k];
            t->file_base = disc + missing;
            t->file_end = k + 1 < j ? (idx0[k + 1] >= 0 ? idx0[k + 1] : im->t[k + 1].file_index1) : nsect;
            t->lba = t->file_base + t->file_index1;
        }
        disc += nsect + missing;
        i = j;
    }
    for (int i = 0; i < im->n; i++)
        if (!im->t[i].audio) { im->data = i; break; }
    return im->data >= 0;
}

static int open_iso(const wchar_t *iso, Image *im)
{
    memset(im, 0, sizeof *im);
    Track *t = &im->t[0];
    t->number = 1; t->sector = 2048; t->user_off = 0; t->user_size = 2048;
    wcsncpy(t->file, iso, MAX_PATH - 1);
    long long size = file_size(iso);
    if (size < 2048 * 18) return 0;
    t->file_end = size / 2048;
    im->n = 1;
    im->data = 0;
    return 1;
}

/* User data (2048 bytes each) of COUNT data-track sectors from disc address LBA. */
static int read_user(Image *im, long long lba, int count, unsigned char *out)
{
    static unsigned char raw[64 * SECTOR];
    Track *t = &im->t[im->data];
    if (!im->fh) {
        im->fh = CreateFileW(t->file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        if (im->fh == INVALID_HANDLE_VALUE) { im->fh = NULL; return 0; }
    }
    while (count > 0) {
        int n = count > 64 ? 64 : count;
        long long k = lba - t->file_base;
        if (k < 0 || k + n > t->file_end) return 0;
        LARGE_INTEGER off;
        off.QuadPart = k * t->sector;
        DWORD got = 0;
        if (!SetFilePointerEx(im->fh, off, NULL, FILE_BEGIN) ||
            !ReadFile(im->fh, raw, n * t->sector, &got, NULL) || got != (DWORD)(n * t->sector))
            return 0;
        for (int i = 0; i < n; i++) {
            unsigned char *s = raw + i * t->sector;
            int uo = t->user_off;
            if (t->sector == SECTOR && s[15] == 2) uo = 24;      /* Mode 2 Form 1 */
            else if (t->sector == SECTOR && s[15] == 1) uo = 16;
            memcpy(out + i * 2048, s + uo, 2048);
        }
        out += n * 2048;
        lba += n;
        count -= n;
    }
    return 1;
}

/* Names on the disc are untrusted: keep plain characters only. */
static void safe_name(const unsigned char *raw, int len, wchar_t *out)
{
    int o = 0;
    for (int i = 0; i < len && o < 200; i++) {
        unsigned char c = raw[i];
        if (c == ';') break;
        if (c < 32 || strchr("<>:\"/\\|?*", c)) c = '_';
        out[o++] = c;
    }
    while (o && out[o - 1] == L'.') o--;
    out[o] = 0;
    if (!o || !wcscmp(out, L".") || !wcscmp(out, L"..")) wcscpy(out, L"_");
}

/* Extract the directory at LBA/SIZE into DEST (recursively). Returns files, or -1 on error.
   Only counts bytes when MEASURE is set. */
static int iso_extract(Image *im, long long lba, unsigned size, const wchar_t *dest, int depth,
                       int measure, unsigned long long *bytes)
{
    if (depth > 16) return 0;
    unsigned nsec = (size + 2047) / 2048;
    if (nsec > 256) return -1;
    unsigned char *dir = (unsigned char *)malloc((size_t)nsec * 2048);
    if (!dir || !read_user(im, lba, nsec, dir)) { free(dir); return -1; }
    int files = 0;
    if (!measure) make_dirs(dest);
    for (unsigned s = 0; s < nsec; s++) {
        unsigned char *d = dir + s * 2048;
        int o = 0;
        while (o < 2048 && d[o]) {
            int L = d[o];
            if (o + L > 2048 || L < 34) break;
            int nlen = d[o + 32];
            const unsigned char *nm = d + o + 33;
            if (!(nlen == 1 && (nm[0] == 0 || nm[0] == 1))) {
                unsigned elba = d[o + 2] | d[o + 3] << 8 | d[o + 4] << 16 | (unsigned)d[o + 5] << 24;
                unsigned esz = d[o + 10] | d[o + 11] << 8 | d[o + 12] << 16 | (unsigned)d[o + 13] << 24;
                wchar_t name[MAX_PATH], path[MAX_PATH];
                safe_name(nm, nlen, name);
                join(path, dest, name);
                if (d[o + 25] & 2) {
                    int k = iso_extract(im, elba, esz, path, depth + 1, measure, bytes);
                    if (k < 0) { free(dir); return -1; }
                    files += k;
                } else if (measure) {
                    *bytes += esz;
                    files++;
                } else {
                    HANDLE f = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
                    if (f == INVALID_HANDLE_VALUE) { say(L"  could not write %s", path); free(dir); return -1; }
                    static unsigned char buf[64 * 2048];
                    unsigned left = esz;
                    long long at = elba;
                    while (left) {
                        unsigned n = (left + 2047) / 2048;
                        if (n > 64) n = 64;
                        if (!read_user(im, at, n, buf)) { CloseHandle(f); say(L"  read error in %s", path); free(dir); return -1; }
                        DWORD want = left < n * 2048 ? left : n * 2048, put;
                        WriteFile(f, buf, want, &put, NULL);
                        left -= want;
                        at += n;
                        progress(want);
                    }
                    CloseHandle(f);
                    listed(path);
                    files++;
                }
            }
            o += L;
        }
    }
    free(dir);
    return files;
}

/* Find a top-level folder (DATA, CRH) of the image's file system. */
static int iso_find_root(Image *im, const char *want, long long *lba, unsigned *size)
{
    unsigned char pvd[2048], dir[2048 * 8];
    if (!read_user(im, im->t[im->data].lba + 16, 1, pvd) || pvd[0] != 1 || memcmp(pvd + 1, "CD001", 5))
        return 0;
    unsigned rl = pvd[156 + 2] | pvd[156 + 3] << 8 | pvd[156 + 4] << 16 | (unsigned)pvd[156 + 5] << 24;
    unsigned rs = pvd[156 + 10] | pvd[156 + 11] << 8 | pvd[156 + 12] << 16 | (unsigned)pvd[156 + 13] << 24;
    unsigned nsec = (rs + 2047) / 2048;
    if (nsec > 8 || !read_user(im, rl, nsec, dir)) return 0;
    for (unsigned s = 0; s < nsec; s++) {
        unsigned char *d = dir + s * 2048;
        int o = 0;
        while (o < 2048 && d[o]) {
            int L = d[o];
            if (o + L > 2048 || L < 34) break;
            int nlen = d[o + 32];
            if ((d[o + 25] & 2) && nlen == (int)strlen(want) && !_strnicmp((char *)d + o + 33, want, nlen)) {
                *lba = d[o + 2] | d[o + 3] << 8 | d[o + 4] << 16 | (unsigned)d[o + 5] << 24;
                *size = d[o + 10] | d[o + 11] << 8 | d[o + 12] << 16 | (unsigned)d[o + 13] << 24;
                return 1;
            }
            o += L;
        }
    }
    return 0;
}

/* Per-sector loudness around a track start, to find where the song really begins. Returns the
   offset in sectors of the first loud sector after a quiet one, searched from 400 sectors before
   the given start up to 30 after; 1000 when nothing was found. */
static int sound_start(HANDLE f, long long at, int sector)
{
    enum { BACK = 400, SPAN = 460 };
    static unsigned char buf[SPAN * SECTOR];
    if (at < BACK) return 1000;
    LARGE_INTEGER off;
    off.QuadPart = (at - BACK) * (long long)sector;
    DWORD got = 0;
    if (!SetFilePointerEx(f, off, NULL, FILE_BEGIN) || !ReadFile(f, buf, SPAN * SECTOR, &got, NULL) ||
        got != SPAN * SECTOR)
        return 1000;
    int quiet[SPAN], best = 1000;
    for (int i = 0; i < SPAN; i++) {
        const short *s = (const short *)(buf + i * SECTOR);
        double sum = 0;
        for (int k = 0; k < SECTOR / 2; k++) sum += (double)s[k] * s[k];
        quiet[i] = sum / (SECTOR / 2) < 400.0;     /* RMS under 20 of 32768: about -64 dBFS */
    }
    for (int i = 1; i <= BACK + 30; i++)
        if (quiet[i - 1] && !quiet[i]) best = i - BACK;
    return best;
}

static int music_from_image(Image *im, const wchar_t *dest)
{
    int start[100], have = 0;
    long long s0[100], s1[100];
    Track *tr[100];
    for (int i = 0; i < im->n; i++) {
        Track *t = &im->t[i];
        if (t->audio && t->number >= FIRST_TRACK && t->number <= LAST_TRACK) tr[have++] = t;
    }
    if (have != LAST_TRACK - FIRST_TRACK + 1) {
        say(L"Music: the image has %d of the 24 music tracks; music skipped.", have);
        return 0;
    }
    /* The 2011 rebuild's boundaries are late: measure each song's start (tracks 3 on). */
    int late = 0, measured = 0;
    for (int i = 0; i < have; i++) {
        s0[i] = tr[i]->file_index1;
        s1[i] = tr[i]->file_end;
        start[i] = 1000;
    }
    for (int i = 1; i < have; i++) {
        if (wcscmp(tr[i]->file, tr[i - 1]->file)) continue;   /* one file per track: fine as is */
        HANDLE f = CreateFileW(tr[i]->file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        if (f == INVALID_HANDLE_VALUE) continue;
        start[i] = sound_start(f, tr[i]->file_index1, SECTOR);
        CloseHandle(f);
        measured++;
        if (start[i] >= -160 && start[i] <= -100) late++;
    }
    if (measured && late * 10 >= measured * 6) {
        say(L"Music: this image's track boundaries are about 1.8 s late (%d of %d tracks); corrected.", late, measured);
        for (int i = 1; i < have; i++) {
            if (wcscmp(tr[i]->file, tr[i - 1]->file)) continue;
            s0[i] -= 140;
            s1[i - 1] = s0[i];
        }
    }
    for (int i = 0; i < have; i++) {
        wchar_t name[32], path[MAX_PATH];
        swprintf(name, 32, L"track%02d.wav", tr[i]->number);
        join(path, dest, name);
        parent_dirs(path);
        HANDLE in = CreateFileW(tr[i]->file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        HANDLE out = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (in == INVALID_HANDLE_VALUE || out == INVALID_HANDLE_VALUE) {
            if (in != INVALID_HANDLE_VALUE) CloseHandle(in);
            if (out != INVALID_HANDLE_VALUE) CloseHandle(out);
            say(L"  could not write %s", path);
            return -1;
        }
        DWORD bytes = (DWORD)((s1[i] - s0[i]) * SECTOR), put;
        unsigned char h[44];
        wav_header(h, bytes);
        WriteFile(out, h, 44, &put, NULL);
        LARGE_INTEGER off;
        off.QuadPart = s0[i] * SECTOR;
        SetFilePointerEx(in, off, NULL, FILE_BEGIN);
        static unsigned char buf[256 * SECTOR];
        DWORD left = bytes;
        while (left) {
            DWORD n = left < sizeof buf ? left : sizeof buf, got = 0;
            if (!ReadFile(in, buf, n, &got, NULL) || got != n) { say(L"  read error in track %d", tr[i]->number); break; }
            WriteFile(out, buf, n, &put, NULL);
            left -= n;
            progress(n);
        }
        CloseHandle(in);
        CloseHandle(out);
        listed(path);
    }
    say(L"Music: 24 tracks written to MUSIC.");
    return 1;
}

/* ------------------------------------------------------------------ physical CD audio */

static int music_from_cd(wchar_t drive, const wchar_t *dest)
{
    wchar_t dev[16];
    swprintf(dev, 16, L"\\\\.\\%c:", drive);
    HANDLE h = CreateFileW(dev, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) { say(L"Music: cannot open drive %c: (error %lu).", drive, GetLastError()); return 0; }
    CDROM_TOC toc;
    DWORD got;
    if (!DeviceIoControl(h, IOCTL_CDROM_READ_TOC, NULL, 0, &toc, sizeof toc, &got, NULL)) {
        say(L"Music: the drive did not give the disc's track list (error %lu).", GetLastError());
        CloseHandle(h);
        return 0;
    }
    int ntracks = toc.LastTrack - toc.FirstTrack + 1;
    long long start[100];
    for (int i = 0; i <= ntracks && i < 100; i++) {
        UCHAR *a = toc.TrackData[i].Address;
        start[i] = ((long long)a[1] * 60 + a[2]) * 75 + a[3] - 150;
    }
    int written = 0;
    for (int n = FIRST_TRACK; n <= LAST_TRACK; n++) {
        int i = n - toc.FirstTrack;
        if (i < 0 || i >= ntracks || (toc.TrackData[i].Control & 4)) continue;   /* data track */
        wchar_t name[32], path[MAX_PATH];
        swprintf(name, 32, L"track%02d.wav", n);
        join(path, dest, name);
        parent_dirs(path);
        HANDLE out = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (out == INVALID_HANDLE_VALUE) { CloseHandle(h); return -1; }
        long long count = start[i + 1] - start[i];
        DWORD bytes = (DWORD)(count * SECTOR), put;
        unsigned char hd[44];
        wav_header(hd, bytes);
        WriteFile(out, hd, 44, &put, NULL);
        static unsigned char buf[26 * SECTOR];
        int failed = 0;
        for (long long at = start[i]; at < start[i] + count;) {
            DWORD k = (DWORD)(start[i] + count - at < 26 ? start[i] + count - at : 26);
            RAW_READ_INFO r;
            r.DiskOffset.QuadPart = at * 2048;
            r.SectorCount = k;
            r.TrackMode = CDDA;
            int tries = 0;
            while (!DeviceIoControl(h, IOCTL_CDROM_RAW_READ, &r, sizeof r, buf, k * SECTOR, &got, NULL)) {
                if (++tries == 5) { failed = 1; break; }
                Sleep(200);
            }
            if (failed) break;
            WriteFile(out, buf, k * SECTOR, &put, NULL);
            progress(k * SECTOR);
            at += k;
        }
        CloseHandle(out);
        listed(path);
        if (failed) { say(L"Music: read error in track %d; music incomplete.", n); CloseHandle(h); return 0; }
        written++;
    }
    CloseHandle(h);
    say(L"Music: %d tracks read from the CD in drive %c:.", written, drive);
    return written == LAST_TRACK - FIRST_TRACK + 1;
}

/* ------------------------------------------------------------------ dgVoodoo2 */

static int run_wait(wchar_t *cmd)
{
    STARTUPINFOW si = { sizeof si };
    PROCESS_INFORMATION pi;
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) return -1;
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    return (int)code;
}

/* Set KEY = VALUE in dgVoodoo.conf's text (keys are unique in that file). */
static int conf_set(char *text, size_t cap, const char *key, const char *value)
{
    size_t kl = strlen(key);
    for (char *p = text; (p = strstr(p, key)) != NULL; p += kl) {
        if (p != text && p[-1] != '\n') continue;
        char *q = p + kl;
        while (*q == ' ' || *q == '\t') q++;
        if (*q != '=') continue;
        char *end = strpbrk(q, "\r\n");
        if (!end) end = q + strlen(q);
        char line[128];
        snprintf(line, sizeof line, "= %s", value);
        size_t old = (size_t)(end - q), neu = strlen(line);
        if (strlen(text) - old + neu + 1 > cap) return 0;
        memmove(q + neu, end, strlen(end) + 1);
        memcpy(q, line, neu);
        return 1;
    }
    return 0;
}

static int install_dgvoodoo(const Options *o)
{
    wchar_t tmp[MAX_PATH], zip[MAX_PATH], dir[MAX_PATH], cmd[1024];
    char hex[65];
    GetTempPathW(MAX_PATH, tmp);
    join(dir, tmp, L"ncport_dgvoodoo");
    if (o->dgv_zip[0]) {
        wcscpy(zip, o->dgv_zip);
    } else {
        join(zip, tmp, L"ncport_dgVoodoo2_87_6.zip");
        if (!exists_file(zip) || !sha256_file(zip, hex) || strcmp(hex, DGV_SHA256)) {
            say(L"dgVoodoo2: downloading version 2.87.6 from its official GitHub page...");
            HRESULT hr = URLDownloadToFileW(NULL, DGV_URL, zip, 0, NULL);
            if (FAILED(hr)) {
                say(L"dgVoodoo2: the download failed (0x%08lx). Download dgVoodoo2_87_6.zip yourself from", (unsigned long)hr);
                say(L"  %s", DGV_URL);
                say(L"  put it next to this installer and run it again.");
                return 0;
            }
        }
    }
    if (!sha256_file(zip, hex) || strcmp(hex, DGV_SHA256)) {
        say(L"dgVoodoo2: %s is not the expected file (SHA-256 differs); not used.", zip);
        return 0;
    }
    make_dirs(dir);
    wchar_t sys[MAX_PATH];
    GetSystemDirectoryW(sys, MAX_PATH);
    swprintf(cmd, 1024, L"\"%s\\tar.exe\" -xf \"%s\" -C \"%s\" MS/x86/DDraw.dll MS/x86/D3DImm.dll dgVoodoo.conf", sys, zip, dir);
    if (run_wait(cmd) != 0) {
        say(L"dgVoodoo2: could not unpack the zip (Windows' tar.exe, Windows 10 1803 or later, is needed).");
        return 0;
    }
    static const wchar_t *dlls[] = { L"DDraw.dll", L"D3DImm.dll" };
    for (int i = 0; i < 2; i++) {
        wchar_t s[MAX_PATH], d[MAX_PATH], sub[64];
        swprintf(sub, 64, L"MS\\x86\\%s", dlls[i]);
        join(s, dir, sub);
        join(d, o->target, dlls[i]);
        if (!copy_one(s, d)) return 0;
    }
    /* dgVoodoo.conf with our settings */
    wchar_t cs[MAX_PATH], cd[MAX_PATH];
    join(cs, dir, L"dgVoodoo.conf");
    join(cd, o->target, L"dgVoodoo.conf");
    FILE *f = _wfopen(cs, L"rb");
    if (!f) return 0;
    static char text[200000];
    size_t n = fread(text, 1, sizeof text - 4096, f);
    fclose(f);
    text[n] = 0;
    int ok = conf_set(text, sizeof text, "FullScreenMode", "true")     /* dgVoodoo2's full screen */
          && conf_set(text, sizeof text, "ScalingMode", "stretched_ar")  /* fill the screen, keep the shape */
          && conf_set(text, sizeof text, "AppControlledScreenMode", "false") /* the game may not switch modes */
          && conf_set(text, sizeof text, "dgVoodooWatermark", "false");
    if (!ok) { say(L"dgVoodoo2: its settings file has an unexpected layout."); return 0; }
    if (!write_all(cd, text, (DWORD)strlen(text))) return 0;
    say(L"dgVoodoo2: DDraw.dll, D3DImm.dll and dgVoodoo.conf in place (full screen, aspect ratio kept).");
    return 1;
}

/* ------------------------------------------------------------------ the port's own files */

static int write_resource(int id, const wchar_t *path, int keep_existing)
{
    if (keep_existing && exists_file(path)) {
        say(L"Kept your existing %s.", wcsrchr(path, L'\\') + 1);
        listed(path);
        return 1;
    }
    HRSRC r = FindResourceW(NULL, MAKEINTRESOURCEW(id), (LPCWSTR)RT_RCDATA);
    if (!r) return 0;
    HGLOBAL g = LoadResource(NULL, r);
    DWORD size = SizeofResource(NULL, r);
    return g && write_all(path, LockResource(g), size);
}

static int make_shortcut(const wchar_t *lnk, const wchar_t *exe, const wchar_t *dir)
{
    IShellLinkW *sl = NULL;
    IPersistFile *pf = NULL;
    int ok = 0;
    if (SUCCEEDED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&sl))) {
        sl->lpVtbl->SetPath(sl, exe);
        sl->lpVtbl->SetWorkingDirectory(sl, dir);
        sl->lpVtbl->SetIconLocation(sl, exe, 0);
        sl->lpVtbl->SetDescription(sl, L"Nightmare Creatures with the definitive PC port");
        if (SUCCEEDED(sl->lpVtbl->QueryInterface(sl, &IID_IPersistFile, (void **)&pf))) {
            ok = SUCCEEDED(pf->lpVtbl->Save(pf, lnk, TRUE));
            pf->lpVtbl->Release(pf);
        }
        sl->lpVtbl->Release(sl);
    }
    return ok;
}

static void shortcut_paths(wchar_t desk[MAX_PATH], wchar_t start[MAX_PATH])
{
    wchar_t *p = NULL;
    desk[0] = start[0] = 0;
    if (SUCCEEDED(SHGetKnownFolderPath(&FOLDERID_Desktop, 0, NULL, &p))) {
        swprintf(desk, MAX_PATH, L"%s\\%s.lnk", p, SHORTCUT_NAME);
        CoTaskMemFree(p);
    }
    if (SUCCEEDED(SHGetKnownFolderPath(&FOLDERID_Programs, 0, NULL, &p))) {
        swprintf(start, MAX_PATH, L"%s\\%s.lnk", p, SHORTCUT_NAME);
        CoTaskMemFree(p);
    }
}

#include "extras.c"

/* ------------------------------------------------------------------ install */

typedef enum { SRC_NONE, SRC_CUE, SRC_ISO, SRC_CDTREE, SRC_INSTALLED } SourceKind;

static SourceKind source_kind(const wchar_t *src, wchar_t root[MAX_PATH])
{
    wchar_t p[MAX_PATH];
    const wchar_t *e = ext_of(src);
    wcsncpy(root, src, MAX_PATH - 1);
    root[MAX_PATH - 1] = 0;
    if (exists_file(src)) {
        if (!_wcsicmp(e, L".cue")) return SRC_CUE;
        if (!_wcsicmp(e, L".iso")) return SRC_ISO;
        if (!_wcsicmp(e, L".bin")) {          /* a .bin chosen by mistake: use its .cue */
            wcscpy(p, src);
            wcscpy(p + (ext_of(p) - p), L".cue");
            if (exists_file(p)) { wcscpy(root, p); return SRC_CUE; }
        }
        return SRC_NONE;
    }
    size_t n = wcslen(root);
    while (n > 3 && root[n - 1] == L'\\') root[--n] = 0;
    if (n == 2 && root[1] == L':') wcscat(root, L"\\");
    join(p, root, L"DATA\\NC.EXE");
    if (exists_file(p)) return SRC_CDTREE;
    join(p, root, L"NC.EXE");
    if (exists_file(p)) return SRC_INSTALLED;
    return SRC_NONE;
}

static int check_exe(const wchar_t *target)
{
    wchar_t exe[MAX_PATH];
    char hex[65];
    join(exe, target, L"NC.EXE");
    if (!sha256_file(exe, hex)) { say(L"NC.EXE is missing after the copy."); return 0; }
    if (strcmp(hex, NC_EXE_SHA256)) {
        say(L"This copy's NC.EXE is not the original Windows CD version 1.0 (English, 1997-12-04).");
        say(L"The port only works with that version: a patched, no-CD or other-language NC.EXE");
        say(L"will not be changed by it. Install from an original CD or an exact image of one.");
        return 0;
    }
    say(L"NC.EXE: the original version 1.0 of 1997-12-04. Good.");
    return 1;
}

static int do_install(Options *o)
{
    wchar_t root[MAX_PATH], p[MAX_PATH], q[MAX_PATH];
    if (!make_dirs(o->target)) { say(L"Cannot create the folder %s.", o->target); return 0; }
    wcscpy(g_target, o->target);
    join(p, o->target, L"install.log");
    g_logfile = _wfopen(p, L"ab");
    SourceKind kind = source_kind(o->source, root);
    if (kind == SRC_NONE) {
        say(L"The source is not a Nightmare Creatures CD, disc image (.cue or .iso) or game folder:");
        say(L"  %s", o->source);
        return 0;
    }
    {
        wchar_t a[MAX_PATH], b[MAX_PATH];
        GetFullPathNameW(root, MAX_PATH, a, NULL);
        GetFullPathNameW(o->target, MAX_PATH, b, NULL);
        size_t n = wcslen(b);
        if (!_wcsicmp(a, b) || (!_wcsnicmp(a, b, n) && a[n] == L'\\')) {
            say(L"Choose an install folder that is not the source itself.");
            return 0;
        }
    }
    join(p, o->target, FILES_LIST);
    g_list = _wfopen(p, L"ab");
    say(L"=== Installing from %s into %s", root, o->target);
    ULARGE_INTEGER freeb;
    if (GetDiskFreeSpaceExW(o->target, &freeb, NULL, NULL) && freeb.QuadPart < 800ull * 1024 * 1024)
        say(L"Warning: under 800 MB free on that drive; the game with music needs about 700 MB.");

    Image im;
    memset(&im, 0, sizeof im);
    int music_done = 0, films = 0;
    g_done = 0;
    if (kind == SRC_CUE || kind == SRC_ISO) {
        if (!(kind == SRC_CUE ? parse_cue(root, &im) : open_iso(root, &im))) {
            say(L"The disc image could not be read: %s", root);
            return 0;
        }
        long long lba;
        unsigned size;
        unsigned long long bytes = 0;
        if (!iso_find_root(&im, "DATA", &lba, &size)) { say(L"The image has no DATA folder: it is not the game's Windows CD."); return 0; }
        iso_extract(&im, lba, size, o->target, 0, 1, &bytes);
        long long cl; unsigned cs;
        if (iso_find_root(&im, "CRH", &cl, &cs)) iso_extract(&im, cl, cs, o->target, 0, 1, &bytes);
        g_total = bytes + (o->music && kind == SRC_CUE ? 520ull * 1024 * 1024 : 0);
        say(L"Copying the game from the image...");
        int n = iso_extract(&im, lba, size, o->target, 0, 0, NULL);
        if (n <= 0) { say(L"Copying the game failed."); return 0; }
        say(L"Game: %d files.", n);
        if (!check_exe(o->target)) return 0;
        if (iso_find_root(&im, "CRH", &cl, &cs)) {
            join(q, o->target, L"CRH");
            films = iso_extract(&im, cl, cs, q, 0, 0, NULL);
        }
        if (im.fh) { CloseHandle(im.fh); im.fh = NULL; }
        if (o->music) {
            join(q, o->target, L"MUSIC");
            if (kind == SRC_CUE) music_done = music_from_image(&im, q) > 0;
            else say(L"Music: an .iso image holds no CD audio, so there is no music. Use the .cue/.bin image or the CD for music.");
        }
    } else {
        wchar_t data[MAX_PATH];
        if (kind == SRC_CDTREE) join(data, root, L"DATA"); else wcscpy(data, root);
        join(p, root, L"CRH");
        g_total = tree_size(data) + (exists_dir(p) ? tree_size(p) : 0) +
                  (o->music ? 520ull * 1024 * 1024 : 0);
        say(L"Copying the game...");
        int n = copy_tree(data, o->target);
        if (n <= 0) { say(L"Copying the game failed."); return 0; }
        say(L"Game: %d files.", n);
        if (!check_exe(o->target)) return 0;
        if (exists_dir(p) && kind == SRC_CDTREE) {
            join(q, o->target, L"CRH");
            films = copy_tree(p, q);
        } else if (kind == SRC_INSTALLED) {
            join(q, o->target, L"CRH");
            if (exists_dir(q)) films = 4;
        }
        if (o->music) {
            join(q, o->target, L"MUSIC");
            join(p, root, L"MUSIC");
            if (kind == SRC_INSTALLED && exists_dir(p) && _wcsicmp(root, o->target)) {
                music_done = copy_tree(p, q) >= 24;
            } else if (GetDriveTypeW(root) == DRIVE_CDROM && wcslen(root) <= 3) {
                say(L"Reading the music from the CD (this takes a few minutes)...");
                music_done = music_from_cd(root[0], q) > 0;
            } else if (kind == SRC_CDTREE && wcslen(root) <= 3) {
                say(L"Music: drive %c: is not a CD drive with CD audio (a mounted .iso?), so no music.", root[0]);
            } else {
                say(L"Music: a folder holds no CD audio. Use the CD or a .cue/.bin image for music.");
            }
        }
    }
    say(films > 0 ? L"Films: %d files." : L"Films: none found (the game skips its videos).", films);
    extras_apply(o->target, o->ps1eur);

    say(L"Adding the port...");
    join(p, o->target, L"WINMM.dll");
    if (!write_resource(IDR_WINMM, p, 0)) { say(L"Could not write WINMM.dll."); return 0; }
    join(p, o->target, L"ncport.ini");
    if (!write_resource(IDR_INI, p, 1)) { say(L"Could not write ncport.ini."); return 0; }
    say(L"WINMM.dll and ncport.ini in place.");
    if (!install_dgvoodoo(o)) {
        say(L"The game is installed, but without dgVoodoo2 it may not draw on modern Windows.");
    }

    if (o->shortcuts) {
        wchar_t desk[MAX_PATH], start[MAX_PATH], exe[MAX_PATH];
        join(exe, o->target, L"NC.EXE");
        shortcut_paths(desk, start);
        int a = desk[0] && make_shortcut(desk, exe, o->target);
        int b = start[0] && make_shortcut(start, exe, o->target);
        say(L"Shortcuts: %s%s%s.", a ? L"desktop" : L"", a && b ? L" and " : L"", b ? L"Start menu" : L"");
    }
    say(L"Done. %s", music_done ? L"" : L"(No music: see above.)");
    say(L"Start the game with the \"%s\" shortcut or NC.EXE in %s.", SHORTCUT_NAME, o->target);
    say(L"In the game: Options > Port Options for the port's settings. Problems: send install.log and ncport.log from that folder.");
    return 1;
}

/* ------------------------------------------------------------------ uninstall */

static int do_uninstall(const wchar_t *target)
{
    wchar_t list[MAX_PATH], p[MAX_PATH];
    join(list, target, FILES_LIST);
    FILE *f = _wfopen(list, L"rb");
    if (!f) { say(L"No installation of the port found in %s (no %s).", target, FILES_LIST); return 0; }
    char line[MAX_PATH * 3];
    int removed = 0;
    while (fgets(line, sizeof line, f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0] || strstr(line, "..") || strchr(line, ':')) continue;
        wchar_t rel[MAX_PATH];
        MultiByteToWideChar(CP_UTF8, 0, line, -1, rel, MAX_PATH);
        join(p, target, rel);
        SetFileAttributesW(p, FILE_ATTRIBUTE_NORMAL);
        if (DeleteFileW(p)) removed++;
    }
    fclose(f);
    /* the game's own files written while playing, then empty folders */
    static const wchar_t *extra[] = { L"ncport.log", L"install.log", FILES_LIST, L"records.ini" };
    for (int i = 0; i < 4; i++) { join(p, target, extra[i]); DeleteFileW(p); }
    for (int pass = 0; pass < 4; pass++) {
        wchar_t pat[MAX_PATH];
        WIN32_FIND_DATAW fd;
        join(pat, target, L"*");
        HANDLE h = FindFirstFileW(pat, &fd);
        if (h == INVALID_HANDLE_VALUE) break;
        do {
            if ((fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && wcscmp(fd.cFileName, L".") && wcscmp(fd.cFileName, L"..")) {
                join(p, target, fd.cFileName);
                wchar_t sp[MAX_PATH], sub[MAX_PATH];
                join(sp, p, L"*");
                WIN32_FIND_DATAW sd;
                HANDLE hs = FindFirstFileW(sp, &sd);
                if (hs != INVALID_HANDLE_VALUE) {
                    do {
                        if ((sd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && wcscmp(sd.cFileName, L".") && wcscmp(sd.cFileName, L"..")) {
                            join(sub, p, sd.cFileName);
                            RemoveDirectoryW(sub);
                        }
                    } while (FindNextFileW(hs, &sd));
                    FindClose(hs);
                }
                RemoveDirectoryW(p);
            }
        } while (FindNextFileW(h, &fd));
        FindClose(h);
    }
    RemoveDirectoryW(target);
    wchar_t desk[MAX_PATH], start[MAX_PATH];
    shortcut_paths(desk, start);
    if (desk[0]) DeleteFileW(desk);
    if (start[0]) DeleteFileW(start);
    say(L"Uninstalled: %d files removed%s.", removed, exists_dir(target) ? L" (files you added yourself were left in the folder)" : L"");
    say(L"Your saves and settings were kept (Saved Games\\Nightmare Creatures, and the registry key");
    say(L"HKCU\\Software\\Activision\\Nightmare Creatures). Delete them yourself if you want them gone.");
    return 1;
}

/* ------------------------------------------------------------------ window */

enum { ID_SRC = 10, ID_SRCDIR, ID_SRCFILE, ID_EU, ID_EUFILE, ID_DST, ID_DSTDIR, ID_MUSIC, ID_SHORTCUTS, ID_INSTALL, ID_UNINSTALL };
static HWND h_src, h_eu, h_dst, h_music, h_short, h_install, h_uninstall;
static Options g_opt;

static DWORD WINAPI worker(LPVOID uninstall)
{
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    int ok = uninstall ? do_uninstall(g_opt.target) : do_install(&g_opt);
    if (g_list) { fclose(g_list); g_list = NULL; }
    if (g_logfile) { fclose(g_logfile); g_logfile = NULL; }
    CoUninitialize();
    PostMessageW(g_wnd, WM_APP_DONE, ok, (LPARAM)uninstall);
    return 0;
}

static void pick_folder(HWND edit, const wchar_t *title)
{
    IFileOpenDialog *d = NULL;
    if (FAILED(CoCreateInstance(&CLSID_FileOpenDialog, NULL, CLSCTX_INPROC_SERVER, &IID_IFileOpenDialog, (void **)&d))) return;
    DWORD opt;
    d->lpVtbl->GetOptions(d, &opt);
    d->lpVtbl->SetOptions(d, opt | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM);
    d->lpVtbl->SetTitle(d, title);
    if (SUCCEEDED(d->lpVtbl->Show(d, g_wnd))) {
        IShellItem *it;
        if (SUCCEEDED(d->lpVtbl->GetResult(d, &it))) {
            wchar_t *p;
            if (SUCCEEDED(it->lpVtbl->GetDisplayName(it, SIGDN_FILESYSPATH, &p))) {
                SetWindowTextW(edit, p);
                CoTaskMemFree(p);
            }
            it->lpVtbl->Release(it);
        }
    }
    d->lpVtbl->Release(d);
}

static void pick_image(HWND edit)
{
    wchar_t file[MAX_PATH] = L"";
    OPENFILENAMEW of = { sizeof of };
    of.hwndOwner = g_wnd;
    of.lpstrFilter = L"Disc images (*.cue, *.iso)\0*.cue;*.iso\0All files\0*.*\0";
    of.lpstrFile = file;
    of.nMaxFile = MAX_PATH;
    of.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST;
    if (GetOpenFileNameW(&of)) SetWindowTextW(edit, file);
}

/* A CD drive holding the game, for the first guess. */
static void guess_source(void)
{
    wchar_t d[] = L"A:\\", p[MAX_PATH];
    DWORD mask = GetLogicalDrives();
    for (int i = 2; i < 26; i++) {
        if (!(mask & (1u << i))) continue;
        d[0] = (wchar_t)(L'A' + i);
        UINT type = GetDriveTypeW(d);
        if (type != DRIVE_CDROM) continue;
        swprintf(p, MAX_PATH, L"%sDATA\\NC.EXE", d);
        if (exists_file(p)) { SetWindowTextW(h_src, d); return; }
    }
}

static HWND add(const wchar_t *cls, const wchar_t *text, DWORD style, int x, int y, int w, int h, int id)
{
    HWND c = CreateWindowExW(!wcscmp(cls, L"EDIT") ? WS_EX_CLIENTEDGE : 0, cls, text, WS_CHILD | WS_VISIBLE | style,
                             x, y, w, h, g_wnd, (HMENU)(INT_PTR)id, GetModuleHandleW(NULL), NULL);
    SendMessageW(c, WM_SETFONT, (WPARAM)GetStockObject(DEFAULT_GUI_FONT), TRUE);
    return c;
}

static void set_busy(int busy)
{
    EnableWindow(h_install, !busy);
    EnableWindow(h_uninstall, !busy);
    g_busy = busy;
}

static LRESULT CALLBACK wndproc(HWND w, UINT m, WPARAM wp, LPARAM lp)
{
    switch (m) {
    case WM_CREATE:
        g_wnd = w;
        add(L"STATIC", L"Installs Nightmare Creatures from YOUR OWN copy of the Windows CD (version 1.0) and adds the "
            L"definitive PC port. No game files come with this installer. It downloads only dgVoodoo2, a free "
            L"graphics wrapper, from its official GitHub page.", 0, 12, 10, 596, 44, 0);
        add(L"STATIC", L"1. Your game: the CD drive, a disc image (.cue with its .bin, or .iso), or a folder with the CD's files:", 0, 12, 60, 596, 18, 0);
        h_src = add(L"EDIT", L"", ES_AUTOHSCROLL, 12, 80, 380, 24, ID_SRC);
        add(L"BUTTON", L"CD drive or folder...", BS_PUSHBUTTON, 398, 80, 104, 24, ID_SRCDIR);
        add(L"BUTTON", L"Image file...", BS_PUSHBUTTON, 506, 80, 102, 24, ID_SRCFILE);
        add(L"STATIC", L"Optional: the PS1 Europe disc image (.cue), only for its attract demos on the title screen:", 0, 12, 112, 596, 18, 0);
        h_eu = add(L"EDIT", L"", ES_AUTOHSCROLL, 12, 132, 486, 24, ID_EU);
        add(L"BUTTON", L"Image file...", BS_PUSHBUTTON, 506, 132, 102, 24, ID_EUFILE);
        add(L"STATIC", L"2. Install into (a folder you can write to; avoid Program Files):", 0, 12, 166, 596, 18, 0);
        h_dst = add(L"EDIT", DEFAULT_TARGET, ES_AUTOHSCROLL, 12, 186, 486, 24, ID_DST);
        add(L"BUTTON", L"Browse...", BS_PUSHBUTTON, 506, 186, 102, 24, ID_DSTDIR);
        h_music = add(L"BUTTON", L"Copy the music (about 500 MB; needs the CD or a .cue/.bin image)", BS_AUTOCHECKBOX, 12, 218, 596, 20, ID_MUSIC);
        h_short = add(L"BUTTON", L"Shortcuts on the desktop and in the Start menu", BS_AUTOCHECKBOX, 12, 240, 596, 20, ID_SHORTCUTS);
        SendMessageW(h_music, BM_SETCHECK, BST_CHECKED, 0);
        SendMessageW(h_short, BM_SETCHECK, BST_CHECKED, 0);
        h_install = add(L"BUTTON", L"Install", BS_DEFPUSHBUTTON, 12, 268, 120, 30, ID_INSTALL);
        h_uninstall = add(L"BUTTON", L"Uninstall from that folder", BS_PUSHBUTTON, 140, 268, 170, 30, ID_UNINSTALL);
        g_progress = add(PROGRESS_CLASSW, L"", 0, 320, 273, 288, 20, 0);
        SendMessageW(g_progress, PBM_SETRANGE32, 0, 1000);
        g_log = add(L"EDIT", L"", ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL, 12, 306, 596, 220, 0);
        guess_source();
        return 0;
    case WM_COMMAND:
        if (g_busy) return 0;
        switch (LOWORD(wp)) {
        case ID_SRCDIR: pick_folder(h_src, L"Choose the CD drive or the folder with the game"); break;
        case ID_SRCFILE: pick_image(h_src); break;
        case ID_EUFILE: pick_image(h_eu); break;
        case ID_DSTDIR: pick_folder(h_dst, L"Choose where to install"); break;
        case ID_INSTALL:
        case ID_UNINSTALL: {
            int un = LOWORD(wp) == ID_UNINSTALL;
            GetWindowTextW(h_src, g_opt.source, MAX_PATH);
            GetWindowTextW(h_dst, g_opt.target, MAX_PATH);
            GetWindowTextW(h_eu, g_opt.ps1eur, MAX_PATH);
            g_opt.music = SendMessageW(h_music, BM_GETCHECK, 0, 0) == BST_CHECKED;
            g_opt.shortcuts = SendMessageW(h_short, BM_GETCHECK, 0, 0) == BST_CHECKED;
            if (!g_opt.target[0] || (!un && !g_opt.source[0])) {
                MessageBoxW(w, un ? L"Choose the folder to uninstall from." : L"Choose your game and a folder first.", APP_TITLE, MB_ICONINFORMATION);
                break;
            }
            if (un && MessageBoxW(w, L"Remove the game and the port from that folder? Saves and settings are kept.", APP_TITLE, MB_YESNO | MB_ICONQUESTION) != IDYES)
                break;
            SetWindowTextW(g_log, L"");
            SendMessageW(g_progress, PBM_SETPOS, 0, 0);
            set_busy(1);
            CloseHandle(CreateThread(NULL, 0, worker, (LPVOID)(INT_PTR)un, 0, NULL));
            break;
        }
        }
        return 0;
    case WM_APP_LOG: {
        wchar_t *t = (wchar_t *)lp;
        int n = GetWindowTextLengthW(g_log);
        SendMessageW(g_log, EM_SETSEL, n, n);
        SendMessageW(g_log, EM_REPLACESEL, FALSE, (LPARAM)t);
        free(t);
        return 0;
    }
    case WM_APP_PROG:
        SendMessageW(g_progress, PBM_SETPOS, wp, 0);
        return 0;
    case WM_APP_DONE:
        set_busy(0);
        SendMessageW(g_progress, PBM_SETPOS, wp ? 1000 : 0, 0);
        MessageBoxW(w, wp ? (lp ? L"Uninstalled." : L"Installed. Have fun, and please report any bug you find!")
                          : L"It did not finish: see the messages in the window.", APP_TITLE,
                    wp ? MB_ICONINFORMATION : MB_ICONWARNING);
        return 0;
    case WM_CLOSE:
        if (g_busy && MessageBoxW(w, L"Still working. Quit anyway?", APP_TITLE, MB_YESNO | MB_ICONWARNING) != IDYES) return 0;
        DestroyWindow(w);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(w, m, wp, lp);
}

/* ------------------------------------------------------------------ entry */

static const wchar_t *arg_value(int argc, wchar_t **argv, const wchar_t *name)
{
    size_t n = wcslen(name);
    for (int i = 1; i < argc; i++)
        if (!_wcsnicmp(argv[i], name, n) && argv[i][n] == L'=') return argv[i] + n + 1;
    return NULL;
}

static int has_arg(int argc, wchar_t **argv, const wchar_t *name)
{
    for (int i = 1; i < argc; i++) if (!_wcsicmp(argv[i], name)) return 1;
    return 0;
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmdline, int show)
{
    (void)prev; (void)cmdline;
    int argc;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    /* test aid: /rstest=FILE unpacks a packed level file, packs it again with rs_pack_c and writes
       FILE.rstest.txt saying whether the result is the same bytes (tools/level/rs_pack.py's) */
    if (argv && arg_value(argc, argv, L"/rstest")) {
        const wchar_t *f = arg_value(argc, argv, L"/rstest");
        size_t n = 0, un = 0, pn = 0;
        unsigned char *raw = read_file(f, &n), *u = raw ? rs_unpack_c(raw, n, &un) : NULL;
        unsigned char *pk = u ? rs_pack_c(u, un, &pn) : NULL;
        wchar_t rep[MAX_PATH];
        swprintf(rep, MAX_PATH, L"%s.rstest.txt", f);
        FILE *o = _wfopen(rep, L"w");
        int same = pk && pn == n && !memcmp(pk, raw, n);
        if (o) { fprintf(o, "packed %zu, unpacked %zu, repacked %zu: %s\n", n, un, pn, same ? "SAME" : "DIFFERENT"); fclose(o); }
        return same ? 0 : 1;
    }
    if (argv && (has_arg(argc, argv, L"/install") || has_arg(argc, argv, L"/uninstall"))) {
        const wchar_t *s = arg_value(argc, argv, L"/source"), *t = arg_value(argc, argv, L"/target"),
                      *z = arg_value(argc, argv, L"/dgvoodoo"),
                      *e = arg_value(argc, argv, L"/ps1eur");
        g_quiet = 1;
        if (!t) return 2;
        wcsncpy(g_opt.target, t, MAX_PATH - 1);
        if (s) wcsncpy(g_opt.source, s, MAX_PATH - 1);
        if (z) wcsncpy(g_opt.dgv_zip, z, MAX_PATH - 1);
        if (e) wcsncpy(g_opt.ps1eur, e, MAX_PATH - 1);
        g_opt.music = !has_arg(argc, argv, L"/nomusic");
        g_opt.shortcuts = !has_arg(argc, argv, L"/noshortcuts");
        int ok;
        if (has_arg(argc, argv, L"/uninstall")) {
            ok = do_uninstall(g_opt.target);
        } else {
            ok = s && do_install(&g_opt);
        }
        if (g_list) fclose(g_list);
        if (g_logfile) fclose(g_logfile);
        CoUninitialize();
        return ok ? 0 : 1;
    }
    /* A dgVoodoo2 zip next to the installer is used instead of the download. */
    {
        wchar_t me[MAX_PATH], z[MAX_PATH];
        GetModuleFileNameW(NULL, me, MAX_PATH);
        wchar_t *sl = wcsrchr(me, L'\\');
        if (sl) {
            sl[1] = 0;
            join(z, me, L"dgVoodoo2_87_6.zip");
            if (exists_file(z)) wcscpy(g_opt.dgv_zip, z);
        }
    }
    INITCOMMONCONTROLSEX icc = { sizeof icc, ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES };
    InitCommonControlsEx(&icc);
    WNDCLASSW wc = { 0 };
    wc.lpfnWndProc = wndproc;
    wc.hInstance = inst;
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"NCPortInstaller";
    wc.hIcon = LoadIconW(NULL, (LPCWSTR)IDI_APPLICATION);
    RegisterClassW(&wc);
    RECT r = { 0, 0, 620, 538 };
    AdjustWindowRect(&r, WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX, FALSE);
    HWND w = CreateWindowW(L"NCPortInstaller", APP_TITLE, WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX,
                           CW_USEDEFAULT, CW_USEDEFAULT, r.right - r.left, r.bottom - r.top, NULL, NULL, inst, NULL);
    ShowWindow(w, show);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(w, &msg)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    CoUninitialize();
    return 0;
}
