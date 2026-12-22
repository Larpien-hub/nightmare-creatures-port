/* qsave.c: quick save and quick load (Phase 8 step 5, docs/engine/quicksave.md).

   The game saves only at a level's start (its own save files hold the hero's kit and the level
   reached). A quick save here is a snapshot of the game's whole live state, the way an emulator
   saves a state, taken at one safe point of the frame and written back at the same point:

     * where: game_main_loop's call of get_pad at the end of each pass (0x426A1B). The frame is
       built and handed to the screen, nothing of the game's is half done, and the loop keeps
       nothing of its own but constants in registers;
     * what: the program's data section (0x4B6000-0x949730: every table, list and counter of the
       game), the level's memory pool (MMU, the block of [limits] heap_mb: everything the level
       loaded and made, up to its last block in use), and the parts of our DLL that hold game state
       of their own (the moved tables, the companion, parry, ...), registered by name;
     * what not: Windows' and the system layer's objects (textures, sound buffers, the window).
       Within one level's play these stay where they are, so writing back their pointers changes
       nothing. When the level was loaded again since (the hero died, or another run of the game)
       they are new: so each level start keeps a reference image of the same memory, the save
       file holds its own, and a word that differs between the two reference images and points at
       system memory now is left as it is. Everything else comes back.

   Keys: F5 quick save, F9 quick load ([save] quick_save_key / quick_load_key, Windows key codes).
   The save is kept in memory and written to "quick.ncs" in the saves folder by a worker thread,
   so neither costs the game a frame. A quick load is refused (logged) in another level. */

#include <windows.h>
#include <stdio.h>
#include <string.h>
#include "ncport.h"

/* the game's own variables in the program's data section (the PlayStation code's C globals, by
   the symbol table: the system layer's C++ variables, the C runtime's and the libraries' lie
   between them and are not touched: the renderer's texture cache, DirectSound, the films) */
#define QS_DATA_LO   0x4B6070u          /* its tables: _tmdname ... _game_speed */
#define QS_DATA_HI   0x4C0158u
#define QS_VARS_LO   0x4D0A40u          /* _control ... _chtlevel: the pool, the clock, level */
#define QS_VARS_HI   0x4D0C84u
#define QS_BSS_LO    0x8E77C0u          /* _SCam ... _inverse_pal: characters, objects, camera, ... */
#define QS_BSS_HI    0x93B9E0u
#define QS_FIXED     4                  /* [0] tables, [1] the pool, [2] variables, [3] the block */
#define QS_LEVEL     (*(const volatile LONG *)(ULONG_PTR)0x4D0C78)   /* level (the map number) */
#define QS_MEMPC     (*(BYTE *const volatile *)(ULONG_PTR)0x4D0A54)   /* memoryPC: the pool */
#define QS_MMULIST   (*(BYTE *const volatile *)(ULONG_PTR)0x933704)   /* MMU_List: its first block */
#define QS_GAMEDATA  (*(const volatile DWORD *)(ULONG_PTR)0x8EA540)
#define QS_MAXREG    96
#define QS_MAGIC     0x5351434Eu        /* "NCQS" */
#define QS_VERSION   2

typedef struct {
    char name[24];
    BYTE *at;
    DWORD size;                         /* for the pool: its size now (worked out at each use) */
} QS_REGION;

typedef struct {                        /* a region's bytes as kept: state, and the level start's */
    DWORD size, ref_size;
    BYTE *data, *ref;
} QS_IMAGE;

static QS_REGION g_reg[QS_MAXREG];
static int g_nreg = QS_FIXED;           /* the game's (QS_FIXED), then ours */
static QS_IMAGE g_ref[QS_MAXREG];       /* the reference images of this level start */
static DWORD g_session;                 /* counts level starts in this process */
static int g_ref_wanted;                /* a level started: the reference image at the next frame */
static int g_vk_save = VK_F5, g_vk_load = VK_F9;
static int g_down_save, g_down_load;
static int g_click = 1;                 /* [save] sound */
static int g_test_save_at, g_test_load_at, g_test_survey, g_test_frames, g_test_load_from;
static DWORD g_frame;                   /* frames of play since the level started */
static void (*g_after_load)(void);

/* the save in memory: all regions, with the reference images of its level start */
static struct {
    int valid;
    LONG level;
    DWORD session, pid, frame;
    BYTE *pool;
    QS_IMAGE img[QS_MAXREG];
    char names[QS_MAXREG][24];
    int n;
} g_save;

static CRITICAL_SECTION g_lock;
static HANDLE g_writer;
static WCHAR g_file[MAX_PATH];

/* ------------------------------------------------------------------ the regions */

void ncp_qs_add(const char *name, void *at, DWORD size)
{
    if (g_nreg >= QS_MAXREG || !at || !size) return;
    lstrcpynA(g_reg[g_nreg].name, name, sizeof g_reg[0].name);
    g_reg[g_nreg].at = (BYTE *)at;
    g_reg[g_nreg].size = size;
    g_nreg++;
}

void ncp_qs_after_load(void (*fn)(void)) { g_after_load = fn; }

/* the pool in use: from its start to the end of its last block (MMU_List: +0 the block's whole
   size, +0x18 the next; first fit from the start, so the end of the furthest block is enough) */
static DWORD qs_pool_used(void)
{
    BYTE *base = QS_MEMPC, *b = QS_MMULIST, *end = NULL;
    int guard = 0;
    if (!base || !b) return 0;
    while (b && guard++ < 1000000) {
        BYTE *e = b + *(const DWORD *)b;
        if (*(const DWORD *)(b + 0xC)) e = *(BYTE *const *)(b + 0xC);     /* its free tail starts here */
        if (e > end) end = e;
        b = *(BYTE *const *)(b + 0x18);
    }
    if (!end || end < base) return 0;
    return (DWORD)(end - base + 0x1C + 16) & ~3u;
}

static void qs_regions_now(void)
{
    g_reg[1].at = QS_MEMPC;
    g_reg[1].size = qs_pool_used();
}

static int qs_copy(QS_IMAGE *im, int ref, const BYTE *from, DWORD size)
{
    BYTE **p = ref ? &im->ref : &im->data;
    DWORD *n = ref ? &im->ref_size : &im->size;
    if (*p && *n < size) { VirtualFree(*p, 0, MEM_RELEASE); *p = NULL; }
    if (!*p) *p = (BYTE *)VirtualAlloc(NULL, size ? size : 1, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!*p) return 0;
    memcpy(*p, from, size);
    *n = size;
    return 1;
}

/* ------------------------------------------------------------------ system pointers */

/* a word that points at memory that is not the game's own: not the program's image, not the
   pool, not one of our regions; committed now */
static int qs_sys_ptr(DWORD v)
{
    MEMORY_BASIC_INFORMATION mi;
    int r;
    if (v < 0x100000 || (v >= 0x400000 && v < 0x94E000)) return 0;     /* small values: plain numbers */
    if (g_reg[1].at && v >= (DWORD)(ULONG_PTR)g_reg[1].at && v < (DWORD)(ULONG_PTR)g_reg[1].at + 0x10000000u)
        return 0;
    for (r = QS_FIXED; r < g_nreg; r++)
        if (v >= (DWORD)(ULONG_PTR)g_reg[r].at && v < (DWORD)(ULONG_PTR)g_reg[r].at + g_reg[r].size) return 0;
    if (!VirtualQuery((void *)(ULONG_PTR)v, &mi, sizeof mi)) return 0;
    return mi.State == MEM_COMMIT;
}

/* the pool's blocks at a level start, from a reference image: their places and sizes in a row.
   Two level starts can share the save's system words only if the level was laid out the same */
static int qs_chain(const QS_IMAGE *im, DWORD pool, DWORD *out, int max)
{
    const QS_IMAGE *b3 = im + 3, *p1 = im + 1;
    DWORD b = *(const DWORD *)(b3->ref + (0x933704u - QS_BSS_LO)), n = 0;
    if (b3->ref_size < 0x933708u - QS_BSS_LO) return -1;
    while (b && (int)n + 2 <= max) {
        DWORD off = b - pool;
        if (b < pool || off + 0x1C > p1->ref_size) return -1;
        out[n++] = b;
        out[n++] = *(const DWORD *)(p1->ref + off);
        b = *(const DWORD *)(p1->ref + off + 0x18);
    }
    return (int)n;
}

/* ------------------------------------------------------------------ the file */

typedef LONG (WINAPI *RTLCOMPRESS)(USHORT, const BYTE *, ULONG, BYTE *, ULONG, ULONG, ULONG *, void *);
typedef LONG (WINAPI *RTLDECOMPRESS)(USHORT, BYTE *, ULONG, const BYTE *, ULONG, ULONG *);
typedef LONG (WINAPI *RTLWORKSPACE)(USHORT, ULONG *, ULONG *);
static RTLCOMPRESS g_comp;
static RTLDECOMPRESS g_decomp;
static RTLWORKSPACE g_wsize;
#define QS_LZNT1 0x0002                 /* COMPRESSION_FORMAT_LZNT1 */

typedef struct {
    DWORD magic, version, level, frame, nreg, pool, data_lo, data_hi;
} QS_HEAD;
typedef struct {
    char name[24];
    DWORD size, ref_size, packed, ref_packed;
} QS_REGHEAD;

/* packed size; QS_ZEROS for bytes that are all zero (ntdll says so with STATUS_BUFFER_ALL_ZEROS,
   0x117, and writes nothing); 0 on failure */
#define QS_ZEROS 0xFFFFFFFFu
static DWORD qs_pack(const BYTE *src, DWORD n, BYTE *dst, DWORD cap, void *ws)
{
    ULONG out = 0;
    LONG st;
    if (!n) return 0;
    st = g_comp(QS_LZNT1, src, n, dst, cap, 4096, &out, ws);
    if (st == 0x117) return QS_ZEROS;
    if (st != 0) return 0;
    return out;
}
#define QS_LEN(p) ((p) == QS_ZEROS ? 0 : (p))     /* its bytes in the file */

/* the writer: the save in memory, packed, to quick.ncs (a new file renamed over the old) */
static DWORD WINAPI qs_write(void *unused)
{
    WCHAR tmp[MAX_PATH];
    ULONG ws1 = 0, ws2 = 0;
    void *ws;
    BYTE *buf = NULL;
    DWORD cap = 0, done, t0 = GetTickCount(), total = 0;
    HANDLE f;
    QS_HEAD h;
    int i, ok = 1;
    (void)unused;

    EnterCriticalSection(&g_lock);
    if (!g_save.valid || !g_comp || !g_file[0]) { LeaveCriticalSection(&g_lock); return 0; }
    g_wsize(QS_LZNT1, &ws1, &ws2);
    ws = HeapAlloc(GetProcessHeap(), 0, ws1 ? ws1 : 1);
    swprintf(tmp, MAX_PATH, L"%ls.new", g_file);
    f = CreateFileW(tmp, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE || !ws) ok = 0;
    if (ok) {
        h.magic = QS_MAGIC; h.version = QS_VERSION; h.level = (DWORD)g_save.level; h.frame = g_save.frame;
        h.nreg = (DWORD)g_save.n; h.pool = (DWORD)(ULONG_PTR)g_save.pool;
        h.data_lo = QS_DATA_LO; h.data_hi = QS_DATA_HI;
        ok = WriteFile(f, &h, sizeof h, &done, NULL);
        total += sizeof h;
    }
    for (i = 0; ok && i < g_save.n; i++) {
        QS_IMAGE *im = &g_save.img[i];
        QS_REGHEAD rh;
        DWORD need = (im->size > im->ref_size ? im->size : im->ref_size) + (im->size >> 3) + 4096;
        if (need > cap) {
            if (buf) VirtualFree(buf, 0, MEM_RELEASE);
            cap = need;
            buf = (BYTE *)VirtualAlloc(NULL, cap, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            if (!buf) { ok = 0; break; }
        }
        memset(&rh, 0, sizeof rh);
        memcpy(rh.name, g_save.names[i], sizeof rh.name);
        rh.size = im->size;
        rh.ref_size = im->ref_size;
        rh.packed = qs_pack(im->data, im->size, buf, cap, ws);
        if (im->size && !rh.packed) { ok = 0; break; }
        /* the region's packed bytes go right after its head; the reference's after them */
        rh.ref_packed = 0;
        ok = WriteFile(f, &rh, sizeof rh, &done, NULL) && WriteFile(f, buf, QS_LEN(rh.packed), &done, NULL);
        total += sizeof rh + QS_LEN(rh.packed);
        if (ok && im->ref_size) {
            LONG pos;
            DWORD rp = qs_pack(im->ref, im->ref_size, buf, cap, ws);
            if (!rp) { ok = 0; break; }
            ok = WriteFile(f, buf, QS_LEN(rp), &done, NULL);
            total += QS_LEN(rp);
            /* the head again, now with the reference's packed size */
            rh.ref_packed = rp;
            pos = -(LONG)(sizeof rh + QS_LEN(rh.packed) + QS_LEN(rp));
            SetFilePointer(f, pos, NULL, FILE_CURRENT);
            ok = ok && WriteFile(f, &rh, sizeof rh, &done, NULL);
            SetFilePointer(f, 0, NULL, FILE_END);
        }
    }
    LeaveCriticalSection(&g_lock);
    if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
    if (buf) VirtualFree(buf, 0, MEM_RELEASE);
    if (ws) HeapFree(GetProcessHeap(), 0, ws);
    if (ok) ok = MoveFileExW(tmp, g_file, MOVEFILE_REPLACE_EXISTING);
    {
        char name[MAX_PATH * 3];
        DWORD err = ok ? 0 : GetLastError();
        ncp_log("quick_save: %s %s, %lu KB, %lu ms (error %lu)", ok ? "written to" : "could not be written to",
                ncp_utf8(g_file, name, sizeof name), total >> 10, GetTickCount() - t0, err);
    }
    if (!ok) DeleteFileW(tmp);
    return 0;
}

/* quick.ncs into g_save (nothing is kept if it does not fit this build) */
static int qs_read(void)
{
    HANDLE f = CreateFileW(g_file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    QS_HEAD h;
    DWORD done;
    BYTE *buf = NULL;
    DWORD cap = 0;
    int i, ok;

    if (f == INVALID_HANDLE_VALUE) return 0;
    ok = ReadFile(f, &h, sizeof h, &done, NULL) && done == sizeof h && h.magic == QS_MAGIC &&
         h.version == QS_VERSION && h.nreg == (DWORD)g_nreg && h.data_lo == QS_DATA_LO && h.data_hi == QS_DATA_HI;
    if (!ok) ncp_log("quick_save: %s", "the quick save file is not one of this build: not loaded");
    for (i = 0; ok && i < (int)h.nreg; i++) {
        QS_REGHEAD rh;
        QS_IMAGE *im = &g_save.img[i];
        ULONG out;
        ok = ReadFile(f, &rh, sizeof rh, &done, NULL) && done == sizeof rh && !strncmp(rh.name, g_reg[i].name, 24);
        if (ok && i != 1 && rh.size != g_reg[i].size) ok = 0;
        if (!ok) { ncp_log("quick_save: the region %.24s does not fit this build: not loaded", rh.name); break; }
        memcpy(g_save.names[i], rh.name, 24);
        if (QS_LEN(rh.packed) + QS_LEN(rh.ref_packed) > cap) {
            if (buf) VirtualFree(buf, 0, MEM_RELEASE);
            cap = QS_LEN(rh.packed) + QS_LEN(rh.ref_packed) + 16;
            buf = (BYTE *)VirtualAlloc(NULL, cap, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            if (!buf) { ok = 0; break; }
        }
        ok = ReadFile(f, buf, QS_LEN(rh.packed) + QS_LEN(rh.ref_packed), &done, NULL) &&
             done == QS_LEN(rh.packed) + QS_LEN(rh.ref_packed);
        if (ok) {
            if (im->data && im->size < rh.size) { VirtualFree(im->data, 0, MEM_RELEASE); im->data = NULL; }
            if (!im->data) im->data = (BYTE *)VirtualAlloc(NULL, rh.size + 1, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            if (im->ref && im->ref_size < rh.ref_size) { VirtualFree(im->ref, 0, MEM_RELEASE); im->ref = NULL; }
            if (!im->ref) im->ref = (BYTE *)VirtualAlloc(NULL, rh.ref_size + 1, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            ok = im->data && im->ref;
            if (ok && rh.size) {
                if (rh.packed == QS_ZEROS) memset(im->data, 0, rh.size);
                else ok = g_decomp(QS_LZNT1, im->data, rh.size, buf, rh.packed, &out) == 0 && out == rh.size;
            }
            if (ok && rh.ref_size) {
                if (rh.ref_packed == QS_ZEROS) memset(im->ref, 0, rh.ref_size);
                else ok = g_decomp(QS_LZNT1, im->ref, rh.ref_size, buf + QS_LEN(rh.packed), rh.ref_packed, &out) == 0 &&
                          out == rh.ref_size;
            }
            im->size = rh.size;
            im->ref_size = rh.ref_size;
        }
    }
    CloseHandle(f);
    if (buf) VirtualFree(buf, 0, MEM_RELEASE);
    if (!ok) { g_save.valid = 0; return 0; }
    g_save.valid = 1;
    g_save.n = (int)h.nreg;
    g_save.level = (LONG)h.level;
    g_save.frame = h.frame;
    g_save.pool = (BYTE *)(ULONG_PTR)h.pool;
    g_save.session = 0;                 /* another session: the reference images decide */
    g_save.pid = 0;
    return 1;
}

/* ------------------------------------------------------------------ save and load */

static void qs_hero(const char *when)
{
    const BYTE *h = *(BYTE *const *)(ULONG_PTR)0x8EA540;
    if (h) ncp_log("quick_save: %s the hero is at %ld %ld %ld, health %d", when, *(const LONG *)(h + 0x27C) >> 8,
                   *(const LONG *)(h + 0x280) >> 8, *(const LONG *)(h + 0x284) >> 8, (int)*(const SHORT *)(h + 0x35A));
}

/* the game's menu sound (as build_menu_action plays it: GT_IntPlaySound with the sample at
   0x8F1834), so that a save or a load is heard; after the snapshot is taken or written back, so a
   load plays it from the same state as the save did */
static void qs_click(void)
{
    if (g_click)
        ((void(__fastcall *)(int, int, int, int))(ULONG_PTR)0x420C20)(*(const SHORT *)(ULONG_PTR)0x8F1834, 0x2FFF, 2, 0);
}

static void qs_take_ref(void)
{
    int i;
    qs_regions_now();
    for (i = 0; i < g_nreg; i++) qs_copy(&g_ref[i], 1, g_reg[i].at, g_reg[i].size);
}

static void qs_save(void)
{
    DWORD t0 = GetTickCount();
    int i, ok = 1;

    qs_regions_now();
    if (!g_reg[1].at || !g_reg[1].size) { ncp_log("quick_save: no level pool: not saved"); return; }
    if (g_writer) { WaitForSingleObject(g_writer, INFINITE); CloseHandle(g_writer); g_writer = NULL; }
    EnterCriticalSection(&g_lock);
    for (i = 0; ok && i < g_nreg; i++) {
        ok = qs_copy(&g_save.img[i], 0, g_reg[i].at, g_reg[i].size) &&
             qs_copy(&g_save.img[i], 1, g_ref[i].ref, g_ref[i].ref_size);
        memcpy(g_save.names[i], g_reg[i].name, 24);
    }
    g_save.valid = ok;
    g_save.n = g_nreg;
    g_save.level = QS_LEVEL;
    g_save.session = g_session;
    g_save.pid = GetCurrentProcessId();
    g_save.frame = g_frame;
    g_save.pool = g_reg[1].at;
    LeaveCriticalSection(&g_lock);
    qs_hero("at the save");
    ncp_log("quick_save: saved: level %ld, frame %lu of its play, pool %lu KB in use, %d regions, %lu ms",
            g_save.level, g_frame, g_reg[1].size >> 10, g_nreg, GetTickCount() - t0);
    if (ok) qs_click();
    if (ok && g_file[0]) g_writer = CreateThread(NULL, 0, qs_write, NULL, 0, NULL);
}

static void qs_load(void)
{
    DWORD t0 = GetTickCount(), kept = 0, words = 0;
    int i, same;

    if (g_writer) { WaitForSingleObject(g_writer, INFINITE); CloseHandle(g_writer); g_writer = NULL; }
    if (!g_save.valid && !qs_read()) { ncp_log("quick_save: nothing to load"); return; }
    qs_regions_now();
    if (g_save.level != QS_LEVEL) {
        ncp_log("quick_save: the quick save is of level %ld, this is level %ld: not loaded", g_save.level, QS_LEVEL);
        return;
    }
    if (g_save.pool != g_reg[1].at) {
        ncp_log("quick_save: the pool is at %p now, it was at %p: not loaded", g_reg[1].at, g_save.pool);
        return;
    }
    same = g_save.pid == GetCurrentProcessId() && g_save.session == g_session;
    if (!same) {
        static DWORD ca[8192], cb[8192];
        int na = qs_chain(g_save.img, (DWORD)(ULONG_PTR)g_save.pool, ca, 8192);
        int nb = qs_chain(g_ref, (DWORD)(ULONG_PTR)g_save.pool, cb, 8192);
        if (na < 0 || na != nb || memcmp(ca, cb, (size_t)na * 4) != 0) {
            ncp_log("quick_save: the level was laid out otherwise at this start (%d and %d pool blocks): not loaded",
                    na / 2, nb / 2);
            return;
        }
    }
    for (i = 0; i < g_save.n; i++) {
        QS_IMAGE *im = &g_save.img[i];
        BYTE *to = g_reg[i].at;
        DWORD n = im->size, w, lim;
        if (!to || !n) continue;
        if (same) { memcpy(to, im->data, n); continue; }
        /* another level start: a word that differs between the two reference images and points
           at system memory now stays as it is (a texture, a sound buffer, ... made again) */
        lim = n < im->ref_size ? n : im->ref_size;
        if (lim > g_ref[i].ref_size) lim = g_ref[i].ref_size;
        for (w = 0; w + 4 <= n; w += 4) {
            DWORD v = *(const DWORD *)(im->data + w);
            if (w + 4 <= lim) {
                DWORD a = *(const DWORD *)(im->ref + w), b = *(const DWORD *)(g_ref[i].ref + w);
                if (a != b && qs_sys_ptr(b)) {
                    words++;
                    if (*(const DWORD *)(to + w) == b || qs_sys_ptr(*(const DWORD *)(to + w))) { kept++; continue; }
                }
            }
            *(DWORD *)(to + w) = v;
        }
        for (; w < n; w++) to[w] = im->data[w];
    }
    g_frame = g_save.frame;
    if (g_after_load) g_after_load();
    qs_hero("after the load");
    qs_click();
    ncp_log("quick_save: loaded: level %ld, frame %lu, %s, %lu ms", g_save.level, g_save.frame,
            same ? "the same level start (everything written back)" : "another level start", GetTickCount() - t0);
    if (!same)
        ncp_log("quick_save:   %lu words differ between the two level starts and point at system memory; %lu kept as now",
                words, kept);
}

/* ------------------------------------------------------------------ test aid: the survey */

/* which memory outside the program, the pool and our regions do the game's words point at
   (by allocation, with how many words point there): state the snapshot would miss */
static void qs_survey(void)
{
    struct { DWORD base, size, refs, first; } t[64];
    int nt = 0, r, k;
    for (r = 0; r < QS_FIXED; r++) {
        const BYTE *p = g_reg[r].at;
        DWORD n = g_reg[r].size, w;
        for (w = 0; p && w + 4 <= n; w += 4) {
            DWORD v = *(const DWORD *)(p + w);
            MEMORY_BASIC_INFORMATION mi;
            if (!qs_sys_ptr(v) || !VirtualQuery((void *)(ULONG_PTR)v, &mi, sizeof mi)) continue;
            for (k = 0; k < nt && t[k].base != (DWORD)(ULONG_PTR)mi.AllocationBase; k++) ;
            if (k == nt) {
                if (nt == 64) continue;
                t[nt].base = (DWORD)(ULONG_PTR)mi.AllocationBase;
                t[nt].size = (DWORD)mi.RegionSize + (DWORD)((ULONG_PTR)mi.BaseAddress - (ULONG_PTR)mi.AllocationBase);
                t[nt].refs = 0;
                t[nt].first = (DWORD)(ULONG_PTR)(p + w);
                nt++;
            }
            t[k].refs++;
            if (mi.Type == MEM_IMAGE) t[k].size |= 0x80000000u;
        }
    }
    ncp_log("quick_save: survey: %d allocations outside the program and the pool are pointed at", nt);
    for (k = 0; k < nt; k++)
        ncp_log("quick_save:   %08lX (%s%lu KB): %lu words, the first at %08lX", t[k].base,
                t[k].size & 0x80000000u ? "a module's image, " : "", (t[k].size & 0x7FFFFFFF) >> 10, t[k].refs, t[k].first);
}

/* ------------------------------------------------------------------ the hooks */

void ncp_qs_level_start(void)
{
    g_ref_wanted = 1;
    g_session++;
    g_frame = 0;
}

static int qs_key(int vk, int *down)
{
    int now = (GetAsyncKeyState(vk) & 0x8000) != 0, hit;
    DWORD pid = 0;
    HWND fg = GetForegroundWindow();
    if (fg) GetWindowThreadProcessId(fg, &pid);
    if (pid != GetCurrentProcessId()) now = 0;
    hit = now && !*down;
    *down = now;
    return hit;
}

/* game_main_loop's get_pad at the end of a pass (0x426A1B) */
int __cdecl ncp_qs_frame(void)
{
    if (QS_GAMEDATA) {
        if (g_ref_wanted) {
            g_ref_wanted = 0;
            qs_take_ref();
            ncp_log("quick_save: level %ld started (level start %lu of this run): its reference image taken, pool %lu KB; "
                    "game_pref points at %08lX", QS_LEVEL, g_session, g_reg[1].size >> 10, *(const DWORD *)(ULONG_PTR)0x4C00D0);
        }
        g_frame++;
        if (g_test_survey && g_frame == (DWORD)g_test_survey) { qs_regions_now(); qs_survey(); }
        if (g_test_save_at && g_frame == (DWORD)g_test_save_at) { g_test_save_at = 0; qs_save(); }
        else if (g_test_load_at && g_frame == (DWORD)g_test_load_at && g_session > (DWORD)g_test_load_from) {
            if (--g_test_frames <= 0) g_test_load_at = 0;
            qs_load();
        }
        if (qs_key(g_vk_save, &g_down_save)) qs_save();
        else if (qs_key(g_vk_load, &g_down_load)) qs_load();
    }
    return ((int(*)(void))(ULONG_PTR)0x43C740)();      /* get_pad */
}

int ncp_qs_start(void)
{
    HMODULE nt = GetModuleHandleA("ntdll.dll");
    WCHAR game[MAX_PATH];

    InitializeCriticalSection(&g_lock);
    if (nt) {
        g_comp = (RTLCOMPRESS)(ULONG_PTR)GetProcAddress(nt, "RtlCompressBuffer");
        g_decomp = (RTLDECOMPRESS)(ULONG_PTR)GetProcAddress(nt, "RtlDecompressBuffer");
        g_wsize = (RTLWORKSPACE)(ULONG_PTR)GetProcAddress(nt, "RtlGetCompressionWorkSpaceSize");
    }
    if (!g_comp || !g_decomp || !g_wsize) g_comp = NULL;
    /* the game's: its three ranges of the program's data, and the pool (its place and size are
       worked out at each use) */
    lstrcpynA(g_reg[0].name, "game tables", 24);
    g_reg[0].at = (BYTE *)(ULONG_PTR)QS_DATA_LO;
    g_reg[0].size = QS_DATA_HI - QS_DATA_LO;
    lstrcpynA(g_reg[1].name, "level pool", 24);
    lstrcpynA(g_reg[2].name, "game variables", 24);
    g_reg[2].at = (BYTE *)(ULONG_PTR)QS_VARS_LO;
    g_reg[2].size = QS_VARS_HI - QS_VARS_LO;
    lstrcpynA(g_reg[3].name, "game block", 24);
    g_reg[3].at = (BYTE *)(ULONG_PTR)QS_BSS_LO;
    g_reg[3].size = QS_BSS_HI - QS_BSS_LO;
    g_vk_save = (int)GetPrivateProfileIntA("save", "quick_save_key", VK_F5, ncp_ini);
    g_vk_load = (int)GetPrivateProfileIntA("save", "quick_load_key", VK_F9, ncp_ini);
    g_test_save_at = (int)GetPrivateProfileIntA("save", "test_save_at", 0, ncp_ini);
    g_test_load_at = (int)GetPrivateProfileIntA("save", "test_load_at", 0, ncp_ini);
    g_test_frames = (int)GetPrivateProfileIntA("save", "test_loads", 1, ncp_ini);
    g_test_survey = (int)GetPrivateProfileIntA("save", "test_survey", 0, ncp_ini);
    g_click = (int)GetPrivateProfileIntA("save", "sound", 1, ncp_ini);
    g_test_load_from = (int)GetPrivateProfileIntA("save", "test_load_after", 0, ncp_ini);   /* level starts first */
    if (ncp_saves_file(L"quick.ncs", g_file, MAX_PATH) == 0 && GetCurrentDirectoryW(MAX_PATH, game))
        swprintf(g_file, MAX_PATH, L"%ls\\quick.ncs", game);
    ncp_log("  quick_save: key %d saves, key %d loads (Windows key codes; F5 and F9 by default); %d regions "
            "(the game's three data ranges, the level pool, %d of ours)%s", g_vk_save, g_vk_load, g_nreg, g_nreg - QS_FIXED,
            g_comp ? "" : "; no compression in ntdll: the save stays in memory only");
    if (!g_comp) g_file[0] = 0;
    return 1;
}
