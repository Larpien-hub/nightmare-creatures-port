/* extras.c: the port's extras on the player's PC, by recipe (included by installer.c).

   The extras are files our Python tools build from the game's own files: the partner hero in every
   level (tools/port/partner.py), the recreated Manche Tube level MAP22 and the creature-hero
   prototype MAP23 (tools/port/manche_tube.py), and PS1 Europe's attract demos (tools/port/
   test_install.py demos). They are mostly the game's data, so they cannot be shipped built. Instead
   tools/publish/make_recipes.py writes a recipe for each (port/installer/extras.bin, a resource of
   the installer): COPY bytes from one of the player's original files, or ADD our own bytes. Here:

   1. Each source (an original level file, or a file of the PS1 Europe disc) is read and checked by
      its SHA-256; a packed level file (.004/.008/.012) is unpacked (DecodeRS, as NC.EXE does).
   2. Each output is put together from its recipe, packed again where it was packed (an exact copy
      of tools/level/rs_pack.py, so the bytes are the same), and checked by its SHA-256.
   3. Outputs are written as NAME.ncnew first. A level whose files did not all come out right is
      left as it was (its .ncnew files deleted); the others replace their files at the end, so a
      source is always read as the player's original.
   4. The loading pictures of MAP22 / MAP23 (PIC/IMAGE22.JPG, IMAGE23.JPG) are drawn here, as
      make_picture() in manche_tube.py does: the player's IMAGE1.JPG blurred and darkened, with a
      caption (Windows' GDI+ reads and writes the JPEG, GDI draws the text).
*/

#include <compressapi.h>

#define IDR_EXTRAS 103

/* ------------------------------------------------------------------ RS unpack / pack */

static unsigned char *rs_unpack_c(const unsigned char *src, size_t n, size_t *outn)
{
    if (n < 8) return NULL;
    size_t size = src[0] | src[1] << 8 | (size_t)src[2] << 16, s = 4, d = 0;
    unsigned char *out = (unsigned char *)malloc(size ? size : 1);
    if (!out) return NULL;
    while (d < size) {
        if (s + 4 > n) { free(out); return NULL; }
        unsigned ctrl = (unsigned)src[s] << 24 | src[s + 1] << 16 | src[s + 2] << 8 | src[s + 3];
        int mode = src[s + 3] & 3;
        s += 4;
        for (int k = 0; k < 30; k++) {
            if (ctrl & 0x80000000u) {
                if (s + 2 > n) { free(out); return NULL; }
                unsigned code = src[s] << 8 | src[s + 1];
                s += 2;
                size_t len = (code >> (14 - mode)) + 3, back = (code & (0x3FFFu >> mode)) + 1;
                if (back > d) { free(out); return NULL; }
                for (size_t i = 0; i < len && d < size; i++, d++) out[d] = out[d - back];
                /* the Python unpacker writes a whole copy; DecodeRS stops at the size: the same
                   result for every file (a copy never runs past the end in the game's files) */
            } else {
                if (s >= n) { free(out); return NULL; }
                out[d++] = src[s++];
            }
            if (d >= size) break;
            ctrl <<= 1;
        }
    }
    *outn = size;
    return out;
}

static const int RS_MAX_LEN[4] = { 6, 10, 18, 34 };
static const int RS_MAX_DIST[4] = { 16384, 8192, 4096, 2048 };
#define RS_CHAIN 24

typedef struct { unsigned char len[4]; unsigned short dist[4]; unsigned char has; } RsBest;

/* tools/level/rs_pack.py pack(), step for step (its chain of earlier positions with the same
   3 bytes, newest first, at most 24 looked at; the same tie rules), so the bytes are the same. */
static unsigned char *rs_pack_c(const unsigned char *d, size_t n, size_t *outn)
{
    if (n >= (1u << 24)) return NULL;
    int *head = (int *)calloc((size_t)1 << 24, sizeof(int));
    int *prev = (int *)malloc((n + 1) * sizeof(int));
    RsBest *best = (RsBest *)calloc(n + 1, sizeof(RsBest));
    unsigned char *out = (unsigned char *)malloc(n + n / 4 + 4096);
    size_t *marks_in = (size_t *)malloc((n + 2) * sizeof(size_t));
    size_t *marks_out = (size_t *)malloc((n + 2) * sizeof(size_t));
    if (!head || !prev || !best || !out || !marks_in || !marks_out) goto fail;
    for (size_t p = 0; p + 2 < n; p++) {
        unsigned key = d[p] << 16 | d[p + 1] << 8 | d[p + 2];
        int c1 = head[key];
        if (c1) {
            RsBest *r = &best[p];
            r->has = 1;
            int limit = (int)(n - p < 34 ? n - p : 34);
            int looked = 0;
            for (int c = c1 - 1; c >= 0 && looked < RS_CHAIN; c = prev[c] - 1, looked++) {
                size_t dist = p - (size_t)c;
                if (dist > 16384) break;
                int ln = 3;
                while (ln < limit && d[c + ln] == d[p + ln]) ln++;
                for (int m = 0; m < 4; m++) {
                    if (dist <= (size_t)RS_MAX_DIST[m]) {
                        int l2 = ln < RS_MAX_LEN[m] ? ln : RS_MAX_LEN[m];
                        if (l2 > r->len[m]) { r->len[m] = (unsigned char)l2; r->dist[m] = (unsigned short)dist; }
                    }
                }
                if (ln == limit) break;
            }
        }
        prev[p] = c1;
        head[key] = (int)p + 1;
    }
    size_t o = 0, p = 0, nb = 0;
    out[o++] = (unsigned char)n; out[o++] = (unsigned char)(n >> 8); out[o++] = (unsigned char)(n >> 16); out[o++] = 0;
    unsigned char blk[4][4 + 60];
    while (p < n) {
        double score = -1;
        int pick = 0;
        size_t qs[4], ls[4];
        for (int mode = 0; mode < 4; mode++) {
            unsigned flags = 0;
            size_t q = p, bl = 4;
            int items = 0;
            while (items < 30 && q < n) {
                RsBest *m = &best[q];
                if (m->has && m->len[mode] >= 3) {
                    unsigned code = (unsigned)(m->len[mode] - 3) << (14 - mode) | (unsigned)(m->dist[mode] - 1);
                    blk[mode][bl++] = (unsigned char)(code >> 8);
                    blk[mode][bl++] = (unsigned char)code;
                    flags |= 1u << (31 - items);
                    q += m->len[mode];
                } else {
                    blk[mode][bl++] = d[q++];
                }
                items++;
            }
            unsigned ctrl = flags | (unsigned)mode;
            blk[mode][0] = (unsigned char)(ctrl >> 24); blk[mode][1] = (unsigned char)(ctrl >> 16);
            blk[mode][2] = (unsigned char)(ctrl >> 8); blk[mode][3] = (unsigned char)ctrl;
            qs[mode] = q;
            ls[mode] = bl;
            double sc = (double)(q - p) / (double)bl;
            if (sc > score) { score = sc; pick = mode; }
        }
        memcpy(out + o, blk[pick], ls[pick]);
        o += ls[pick];
        p = qs[pick];
        marks_in[nb] = o;
        marks_out[nb] = p;
        nb++;
    }
    /* the game unpacks in place: the packed file at buffer[U + 0x800 - P], the output from 0 */
    {
        size_t start = n + 0x800 - o, prev_in = 4;
        for (size_t i = 0; i < nb; i++) {
            if (marks_out[i] > start + prev_in) goto fail;
            prev_in = marks_in[i];
        }
    }
    free(head); free(prev); free(best); free(marks_in); free(marks_out);
    while (o % 2048) out[o++] = 0;          /* as extend.save_set: whole 2 KB sectors */
    *outn = o;
    return out;
fail:
    free(head); free(prev); free(best); free(out); free(marks_in); free(marks_out);
    return NULL;
}

/* ------------------------------------------------------------------ SHA-256 of memory */

static int sha256_mem(const void *data, size_t n, unsigned char out[32])
{
    BCRYPT_ALG_HANDLE alg = NULL;
    BCRYPT_HASH_HANDLE h = NULL;
    int ok = 0;
    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, NULL, 0) == 0 &&
        BCryptCreateHash(alg, &h, NULL, 0, NULL, 0, 0) == 0) {
        const unsigned char *p = (const unsigned char *)data;
        ok = 1;
        while (n) {
            ULONG k = n > (1u << 30) ? (1u << 30) : (ULONG)n;
            if (BCryptHashData(h, (PUCHAR)p, k, 0)) { ok = 0; break; }
            p += k;
            n -= k;
        }
        if (ok) ok = BCryptFinishHash(h, out, 32, 0) == 0;
    }
    if (h) BCryptDestroyHash(h);
    if (alg) BCryptCloseAlgorithmProvider(alg, 0);
    return ok;
}

static unsigned char *read_file(const wchar_t *path, size_t *n)
{
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return NULL;
    LARGE_INTEGER sz;
    unsigned char *b = NULL;
    if (GetFileSizeEx(f, &sz) && sz.QuadPart < (1 << 28)) {
        b = (unsigned char *)malloc((size_t)sz.QuadPart + 1);
        DWORD got = 0;
        if (b && (!ReadFile(f, b, (DWORD)sz.QuadPart, &got, NULL) || got != (DWORD)sz.QuadPart)) { free(b); b = NULL; }
        *n = (size_t)sz.QuadPart;
    }
    CloseHandle(f);
    return b;
}

/* ------------------------------------------------------------------ files of a disc image by path */

/* Find NAME (one path part) in the directory at LBA/SIZE. */
static int iso_dir_find(Image *im, long long lba, unsigned size, const char *name, long long *flba, unsigned *fsize)
{
    unsigned nsec = (size + 2047) / 2048;
    if (nsec > 256) return 0;
    unsigned char *dir = (unsigned char *)malloc((size_t)nsec * 2048);
    if (!dir || !read_user(im, im->t[im->data].file_base + lba, nsec, dir)) { free(dir); return 0; }
    size_t want = strlen(name);
    for (unsigned s = 0; s < nsec; s++) {
        unsigned char *d = dir + s * 2048;
        int o = 0;
        while (o < 2048 && d[o]) {
            int L = d[o];
            if (o + L > 2048 || L < 34) break;
            int nlen = d[o + 32];
            const char *nm = (const char *)d + o + 33;
            int k = 0;
            while (k < nlen && nm[k] != ';') k++;
            if (k && nm[k - 1] == '.') k--;
            if ((size_t)k == want && !_strnicmp(nm, name, want)) {
                *flba = d[o + 2] | d[o + 3] << 8 | d[o + 4] << 16 | (long long)d[o + 5] << 24;
                *fsize = d[o + 10] | d[o + 11] << 8 | d[o + 12] << 16 | (unsigned)d[o + 13] << 24;
                free(dir);
                return 1;
            }
            o += L;
        }
    }
    free(dir);
    return 0;
}

static unsigned char *iso_read_path(Image *im, const char *path, size_t *n)
{
    unsigned char pvd[2048];
    long long base = im->t[im->data].file_base;
    if (!read_user(im, base + 16, 1, pvd) || pvd[0] != 1 || memcmp(pvd + 1, "CD001", 5)) return NULL;
    long long lba = pvd[158] | pvd[159] << 8 | pvd[160] << 16 | (long long)pvd[161] << 24;
    unsigned size = pvd[166] | pvd[167] << 8 | pvd[168] << 16 | (unsigned)pvd[169] << 24;
    char part[64];
    const char *p = path;
    while (*p) {
        size_t k = strcspn(p, "/");
        if (k >= sizeof part) return NULL;
        memcpy(part, p, k);
        part[k] = 0;
        if (!iso_dir_find(im, lba, size, part, &lba, &size)) return NULL;
        p += k;
        if (*p == '/') p++;
    }
    unsigned nsec = (size + 2047) / 2048;
    unsigned char *b = (unsigned char *)malloc((size_t)nsec * 2048 + 1);
    if (!b || !read_user(im, base + lba, nsec, b)) { free(b); return NULL; }
    *n = size;
    return b;
}

/* ------------------------------------------------------------------ recipes */

typedef struct {
    int kind, unpacked, last_use, failed;
    char name[64];
    unsigned char sha[32];
    unsigned char *data;
    size_t n;
} XSrc;

typedef struct {
    int group, pack, map, bad;
    char name[64];
    size_t size;
    unsigned char sha[32];
    const unsigned char *ops;
    size_t nops;
    wchar_t temp[MAX_PATH];
} XOut;

static size_t vint(const unsigned char **p, const unsigned char *end)
{
    size_t v = 0;
    int sh = 0;
    while (*p < end) {
        unsigned char b = *(*p)++;
        v |= (size_t)(b & 0x7F) << sh;
        if (!(b & 0x80)) return v;
        sh += 7;
        if (sh > 56) break;
    }
    *p = end + 1;     /* marks an error */
    return 0;
}

static int vname(const unsigned char **p, const unsigned char *end, char out[64])
{
    size_t n = vint(p, end);
    if (*p > end || n >= 64 || *p + n > end) return 0;
    memcpy(out, *p, n);
    out[n] = 0;
    *p += n;
    for (size_t i = 0; i < n; i++)
        if (!(isalnum((unsigned char)out[i]) || out[i] == '/' || out[i] == '.' || out[i] == '_')) return 0;
    return !strstr(out, "..");
}

static int map_of(const char *name)
{
    const char *f = strrchr(name, '/');
    f = f ? f + 1 : name;
    return (!_strnicmp(f, "MAP", 3) && isdigit((unsigned char)f[3])) ? atoi(f + 3) : -1;
}

static void to_path(const wchar_t *target, const char *rel, wchar_t out[MAX_PATH])
{
    wchar_t w[128];
    MultiByteToWideChar(CP_ACP, 0, rel, -1, w, 128);
    for (wchar_t *c = w; *c; c++) if (*c == L'/') *c = L'\\';
    join(out, target, w);
}

static Image g_eu;
static int g_eu_open;

static int load_source(XSrc *s, const wchar_t *target)
{
    if (s->data || s->failed) return s->data != NULL;
    size_t n = 0;
    unsigned char *raw = NULL, h[32];
    if (s->kind == 0) {
        wchar_t p[MAX_PATH];
        to_path(target, s->name, p);
        raw = read_file(p, &n);
    } else if (g_eu_open) {
        raw = iso_read_path(&g_eu, s->name, &n);
    }
    if (!raw || !sha256_mem(raw, n, h) || memcmp(h, s->sha, 32)) {
        wchar_t w[64];
        MultiByteToWideChar(CP_ACP, 0, s->name, -1, w, 64);
        if (raw) say(L"  %s%s differs from the original: extras that need it are skipped.", s->kind ? L"PS1 Europe disc: " : L"", w);
        free(raw);
        s->failed = 1;
        return 0;
    }
    if (s->unpacked) {
        size_t un;
        unsigned char *u = rs_unpack_c(raw, n, &un);
        free(raw);
        if (!u) { s->failed = 1; return 0; }
        raw = u;
        n = un;
    }
    s->data = raw;
    s->n = n;
    return 1;
}

static int build_output(XOut *o, XSrc *src, int nsrc, const wchar_t *target)
{
    unsigned char *buf = (unsigned char *)malloc(o->size + 1);
    if (!buf) return 0;
    const unsigned char *p = o->ops, *end = o->ops + 0x7FFFFFFF;
    size_t at = 0;
    for (size_t i = 0; i < o->nops; i++) {
        int op = *p++;
        if (op == 0) {
            size_t si = vint(&p, end), off = vint(&p, end), len = vint(&p, end);
            if ((int)si >= nsrc || !load_source(&src[si], target) || off + len > src[si].n || at + len > o->size) { free(buf); return 0; }
            memcpy(buf + at, src[si].data + off, len);
            at += len;
        } else {
            size_t len = vint(&p, end);
            if (at + len > o->size) { free(buf); return 0; }
            memcpy(buf + at, p, len);
            p += len;
            at += len;
        }
    }
    if (at != o->size) { free(buf); return 0; }
    unsigned char *file = buf;
    size_t fn = o->size;
    if (o->pack) {
        file = rs_pack_c(buf, o->size, &fn);
        free(buf);
        if (!file) return 0;
    }
    unsigned char h[32];
    int ok = sha256_mem(file, fn, h) && !memcmp(h, o->sha, 32);
    if (ok) {
        wchar_t p2[MAX_PATH];
        to_path(target, o->name, p2);
        swprintf(o->temp, MAX_PATH, L"%s.ncnew", p2);
        parent_dirs(o->temp);
        HANDLE f = CreateFileW(o->temp, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        DWORD put = 0;
        ok = f != INVALID_HANDLE_VALUE && WriteFile(f, file, (DWORD)fn, &put, NULL) && put == fn;
        if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
        if (!ok) DeleteFileW(o->temp);
    } else {
        wchar_t w[64];
        MultiByteToWideChar(CP_ACP, 0, o->name, -1, w, 64);
        say(L"  %s did not come out as expected.", w);
    }
    free(file);
    if (!ok) o->temp[0] = 0;
    return ok;
}

static int make_picture(const wchar_t *target, int map_no, const wchar_t *extra);

/* Returns a bit mask: 1 = partner levels, 2 = Manche Tube, 4 = creature hero, 8 = demos. */
static int extras_apply(const wchar_t *target, const wchar_t *ps1eur)
{
    HRSRC r = FindResourceW(NULL, MAKEINTRESOURCEW(IDR_EXTRAS), (LPCWSTR)RT_RCDATA);
    HGLOBAL g = r ? LoadResource(NULL, r) : NULL;
    const unsigned char *res = g ? (const unsigned char *)LockResource(g) : NULL;
    DWORD rn = r ? SizeofResource(NULL, r) : 0;
    if (!res || rn < 12 || memcmp(res, "NCXR", 4)) { say(L"Extras: none in this installer."); return 0; }
    DWORD bodyn;
    memcpy(&bodyn, res + 8, 4);
    unsigned char *body = (unsigned char *)malloc(bodyn + 1);
    DECOMPRESSOR_HANDLE dh = NULL;
    SIZE_T got = 0;
    if (!body || !CreateDecompressor(COMPRESS_ALGORITHM_LZMS, NULL, &dh) ||
        !Decompress(dh, res + 12, rn - 12, body, bodyn, &got) || got != bodyn) {
        if (dh) CloseDecompressor(dh);
        free(body);
        say(L"Extras: the recipes could not be read.");
        return 0;
    }
    CloseDecompressor(dh);
    const unsigned char *p = body, *end = body + bodyn;
    int nsrc = (int)vint(&p, end);
    XSrc *src = (XSrc *)calloc(nsrc + 1, sizeof(XSrc));
    for (int i = 0; i < nsrc && p <= end; i++) {
        src[i].kind = *p++;
        src[i].unpacked = *p++;
        if (!vname(&p, end, src[i].name) || p + 32 > end) { p = end + 1; break; }
        memcpy(src[i].sha, p, 32);
        p += 32;
    }
    int nout = (int)vint(&p, end);
    XOut *out = (XOut *)calloc(nout + 1, sizeof(XOut));
    for (int i = 0; i < nout && p <= end; i++) {
        XOut *o = &out[i];
        o->group = *p++;
        o->pack = *p++;
        if (!vname(&p, end, o->name)) { p = end + 1; break; }
        o->size = vint(&p, end);
        if (p + 32 > end) { p = end + 1; break; }
        memcpy(o->sha, p, 32);
        p += 32;
        o->nops = vint(&p, end);
        o->ops = p;
        o->map = map_of(o->name);
        for (size_t k = 0; k < o->nops && p <= end; k++) {        /* skip, noting each source's last use */
            int op = *p++;
            if (op == 0) {
                size_t si = vint(&p, end);
                vint(&p, end);
                vint(&p, end);
                if ((int)si < nsrc) src[si].last_use = i;
            } else {
                size_t len = vint(&p, end);
                p += len;
            }
        }
    }
    if (p != end) {
        say(L"Extras: the recipes are damaged.");
        free(src); free(out); free(body);
        return 0;
    }
    g_eu_open = 0;
    if (ps1eur && ps1eur[0]) {
        if (parse_cue(ps1eur, &g_eu) && !g_eu.t[g_eu.data].audio) {
            g_eu_open = 1;
        } else {
            say(L"Extras: the PS1 Europe image could not be read (choose its .cue file); no attract demos.");
        }
    }
    say(L"Building the extras (partner hero, Manche Tube%s); this takes a minute or two...",
        g_eu_open ? L", attract demos" : L"");
    int made = 0, groups_skipped = 0;
    for (int i = 0; i < nout; i++) {
        XOut *o = &out[i];
        if (o->group == 1 && !g_eu_open) { o->bad = 2; continue; }
        if (o->bad) continue;
        if (!build_output(o, src, nsrc, target)) {
            for (int k = 0; k < nout; k++)            /* the whole level (or demo pair) is left out */
                if (out[k].group == o->group && out[k].map == o->map) {
                    if (out[k].temp[0]) { DeleteFileW(out[k].temp); out[k].temp[0] = 0; }
                    out[k].bad = 1;
                }
            groups_skipped++;
        } else {
            made++;
        }
        for (int k = 0; k < nsrc; k++)
            if (src[k].data && src[k].last_use <= i) { free(src[k].data); src[k].data = NULL; }
        progress(0);
        if (g_wnd && !g_quiet) PostMessageW(g_wnd, WM_APP_PROG, (WPARAM)((i + 1) * 1000 / nout), 0);
    }
    int mask = 0, levels = 0;
    for (int i = 0; i < nout; i++) {
        XOut *o = &out[i];
        if (o->bad || !o->temp[0]) continue;
        wchar_t final[MAX_PATH];
        to_path(target, o->name, final);
        SetFileAttributesW(final, FILE_ATTRIBUTE_NORMAL);
        if (MoveFileExW(o->temp, final, MOVEFILE_REPLACE_EXISTING)) {
            listed(final);
            if (o->group == 1) mask |= 8;
            else if (o->map == 22) mask |= 2;
            else if (o->map == 23) mask |= 4;
            else { mask |= 1; levels++; }
        }
    }
    if (g_eu_open && g_eu.fh) { CloseHandle(g_eu.fh); g_eu.fh = NULL; }
    for (int k = 0; k < nsrc; k++) free(src[k].data);
    free(src);
    free(out);
    free(body);
    if (mask & 2) make_picture(target, 22, NULL);
    if (mask & 4) make_picture(target, 23, L"playing as Crowley - a recreated character");
    say(L"Extras: %s%s%s%s%s", mask & 1 ? L"partner hero in the levels; " : L"",
        mask & 2 ? L"Manche Tube (recreated level); " : L"", mask & 4 ? L"Crowley prototype; " : L"",
        mask & 8 ? L"PS1 Europe attract demos; " : L"",
        groups_skipped ? L"some were skipped (see above)." : L"all built and checked.");
    (void)made; (void)levels;
    return mask;
}

/* ------------------------------------------------------------------ loading pictures (GDI+) */

typedef struct { UINT32 version; void *callback; BOOL noThread, noCodecs; } XGdipStartup;
typedef struct { UINT w, h; INT stride; INT fmt; void *scan0; UINT_PTR reserved; } XBitmapData;
typedef struct { GUID guid; ULONG count; ULONG type; void *value; } XEncParam;
typedef struct { UINT count; XEncParam p[1]; } XEncParams;
typedef struct { INT x, y, w, h; } XRect;
int WINAPI GdiplusStartup(ULONG_PTR *, const XGdipStartup *, void *);
void WINAPI GdiplusShutdown(ULONG_PTR);
int WINAPI GdipCreateBitmapFromFile(const WCHAR *, void **);
int WINAPI GdipGetImageWidth(void *, UINT *);
int WINAPI GdipGetImageHeight(void *, UINT *);
int WINAPI GdipBitmapLockBits(void *, const XRect *, UINT, INT, XBitmapData *);
int WINAPI GdipBitmapUnlockBits(void *, XBitmapData *);
int WINAPI GdipCreateBitmapFromScan0(INT, INT, INT, INT, BYTE *, void **);
int WINAPI GdipSaveImageToFile(void *, const WCHAR *, const CLSID *, const XEncParams *);
int WINAPI GdipDisposeImage(void *);
#define XPF_32RGB 0x00022009

static void box_blur(unsigned char *px, int w, int h, int r)
{
    int n = w > h ? w : h;
    int *acc = (int *)malloc((size_t)(n + 1) * 3 * sizeof(int));
    unsigned char *line = (unsigned char *)malloc((size_t)n * 3);
    if (!acc || !line) { free(acc); free(line); return; }
    for (int pass = 0; pass < 2; pass++) {
        int lines = pass ? w : h, len = pass ? h : w;
        for (int l = 0; l < lines; l++) {
            for (int i = 0; i < len; i++) {
                unsigned char *s = pass ? px + ((size_t)i * w + l) * 4 : px + ((size_t)l * w + i) * 4;
                line[3 * i] = s[0]; line[3 * i + 1] = s[1]; line[3 * i + 2] = s[2];
            }
            acc[0] = acc[1] = acc[2] = 0;
            for (int i = 0; i < len; i++)
                for (int c = 0; c < 3; c++) acc[3 * (i + 1) + c] = acc[3 * i + c] + line[3 * i + c];
            for (int i = 0; i < len; i++) {
                int a = i - r < 0 ? 0 : i - r, b = i + r + 1 > len ? len : i + r + 1;
                unsigned char *s = pass ? px + ((size_t)i * w + l) * 4 : px + ((size_t)l * w + i) * 4;
                for (int c = 0; c < 3; c++) s[c] = (unsigned char)((acc[3 * b + c] - acc[3 * a + c]) / (b - a));
            }
        }
    }
    free(acc);
    free(line);
}

static int make_picture(const wchar_t *target, int map_no, const wchar_t *extra)
{
    wchar_t src[MAX_PATH], dst[MAX_PATH], name[32];
    join(src, target, L"PIC\\IMAGE1.JPG");
    swprintf(name, 32, L"PIC\\IMAGE%d.JPG", map_no);
    join(dst, target, name);
    XGdipStartup si = { 1, NULL, FALSE, FALSE };
    ULONG_PTR tok;
    if (GdiplusStartup(&tok, &si, NULL)) return 0;
    void *bmp = NULL, *outb = NULL;
    int ok = 0;
    if (GdipCreateBitmapFromFile(src, &bmp) == 0) {
        UINT w, h;
        GdipGetImageWidth(bmp, &w);
        GdipGetImageHeight(bmp, &h);
        XRect rc = { 0, 0, (INT)w, (INT)h };
        XBitmapData bd;
        BITMAPINFO bi = { { sizeof(BITMAPINFOHEADER), (LONG)w, -(LONG)h, 1, 32, BI_RGB } };
        void *bits = NULL;
        HDC dc = CreateCompatibleDC(NULL);
        HBITMAP dib = CreateDIBSection(dc, &bi, DIB_RGB_COLORS, &bits, NULL, 0);
        if (dib && GdipBitmapLockBits(bmp, &rc, 1, XPF_32RGB, &bd) == 0) {
            for (UINT y = 0; y < h; y++) memcpy((unsigned char *)bits + (size_t)y * w * 4, (unsigned char *)bd.scan0 + (size_t)y * bd.stride, (size_t)w * 4);
            GdipBitmapUnlockBits(bmp, &bd);
            unsigned char *px = (unsigned char *)bits;
            for (int k = 0; k < 3; k++) box_blur(px, (int)w, (int)h, 9);   /* about a Gaussian of 9 */
            for (size_t i = 0; i < (size_t)w * h * 4; i++) if ((i & 3) != 3) px[i] = (unsigned char)(px[i] * 0.4);
            HGDIOBJ old = SelectObject(dc, dib);
            SetBkMode(dc, TRANSPARENT);
            int bigh = (int)h / 12 > 16 ? (int)h / 12 : 16, smallh = (int)h / 28 > 10 ? (int)h / 28 : 10;
            HFONT fbig = CreateFontW(-bigh, 0, 0, 0, FW_BOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0, ANTIALIASED_QUALITY, 0, L"Arial");
            HFONT fsmall = CreateFontW(-smallh, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, ANTIALIASED_QUALITY, 0, L"Arial");
            struct { const wchar_t *t; HFONT f; double y; } lines[4] = {
                { L"MANCHE TUBE", fbig, 0.38 }, { L"a recreated level - new content for this port,", fsmall, 0.56 },
                { L"not part of the 1997 game", fsmall, 0.63 }, { extra, fsmall, 0.72 } };
            for (int i = 0; i < 4; i++) {
                if (!lines[i].t) continue;
                SelectObject(dc, lines[i].f);
                SIZE sz;
                GetTextExtentPoint32W(dc, lines[i].t, (int)wcslen(lines[i].t), &sz);
                int x = ((int)w - sz.cx) / 2, y = (int)(h * lines[i].y);
                SetTextColor(dc, RGB(0, 0, 0));
                TextOutW(dc, x + 2, y + 2, lines[i].t, (int)wcslen(lines[i].t));
                SetTextColor(dc, RGB(230, 210, 170));
                TextOutW(dc, x, y, lines[i].t, (int)wcslen(lines[i].t));
            }
            GdiFlush();
            SelectObject(dc, old);
            DeleteObject(fbig);
            DeleteObject(fsmall);
            if (GdipCreateBitmapFromScan0((INT)w, (INT)h, (INT)w * 4, XPF_32RGB, (BYTE *)bits, &outb) == 0) {
                static const CLSID jpeg = { 0x557CF401, 0x1A04, 0x11D3, { 0x9A, 0x73, 0x00, 0x00, 0xF8, 0x1E, 0xF3, 0x2E } };
                ULONG q = 92;
                XEncParams ep = { 1, { { { 0x1D5BE4B5, 0xFA4A, 0x452D, { 0x9C, 0xDD, 0x5D, 0xB3, 0x51, 0x05, 0xE7, 0xEB } }, 1, 4, &q } } };
                ok = GdipSaveImageToFile(outb, dst, &jpeg, &ep) == 0;
                GdipDisposeImage(outb);
            }
        }
        if (dib) DeleteObject(dib);
        DeleteDC(dc);
        GdipDisposeImage(bmp);
    }
    GdiplusShutdown(tok);
    if (ok) listed(dst);
    else say(L"  the loading picture IMAGE%d.JPG could not be made (the level works without it).", map_no);
    return ok;
}
