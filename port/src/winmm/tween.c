/* tween.c: Phase 8 step 3 (frame timing), the study part.

   The plan (docs/engine/tween.md): the game's logic stays at 30 ticks a second; between two ticks
   our Direct3D 11 drawer draws extra pictures with every 3D vertex moved part of the way from where
   it was at the last tick to where it is now. To move a vertex we need to know which matrix put it
   on screen, and that matrix's value at the last tick.

   What the game gives (CONFIRMED in the code, tween.md):
   * every 3D vertex is projected by GTELOW_pers into a PSXVERTEX record of the pool pointsEcran
     (0x4D1EB0, 0x28 bytes a record, write pointer at 0x533930, emptied by DrawOTag right after our
     drawer ran): screen x, y, a perspective factor, then the vertex's view-space x, y, z;
   * the matrix in use is the imitation geometry chip's (rotation 9 shorts at 0x533938, translation
     3 ints at 0x533958), loaded by SetRotMatrix / SetTransMatrix (a MATRIX at ecx), or by
     rotAllVertexObj / rotAllVertexPerso from a record of the object or of a skeleton node (rotation
     at +0x18, translation at +0x2C). The camera's own matrix is at 0x9270D8.

   A vertex's matrix is told by its value when GTELOW_pers projects it (the stretches between two
   loads cannot be trusted: set_perso_lie loads a skeleton node's matrix for each corner of a
   joint polygon, Init_perso0_prim copies the camera's by hand, the map's sectors change the
   translation; run "tw a": 99 % of the stretches were changed by such writes):
   * the chip's rotation is the camera's: the static world (map sectors with their own
     translation, objects drawn with the camera's matrix);
   * the chip's matrix is one an object or skeleton-node record carried this frame (registered when
     rotAllVertexObj / rotAllVertexPerso loaded it): that record;
   * the matrix of the last SetRotMatrix, from a fixed address: that address;
   * the matrix of the last SetRotMatrix from the stack: built for the moment (effects);
   * none of these: unknown.
   Anything that does not move in the world needs only the camera's motion; a named record also
   gives the motion of what moves (characters, moving objects).

   With [render] tween=1 (and our drawer's own window) each frame's Direct3D vertices get their
   position now and at the last tick (ncp_tw_frame), and the drawer asks for any point in between
   (ncp_tw_prepare, ncp_tw_get): the in-between pictures shown while the frame cap waits.

   With [patches] tween_study=1 it also measures, once every 300 frames:
   * how many of the frame's vertices fall in each class;
   * whether last frame had the same record (needed to move the vertex);
   * whether Direct3D's vertex list (0x6CEF98) can be traced back to the pool by screen position. */
#include <windows.h>
#include <string.h>
#include <stdio.h>
#include "ncport.h"

#define TW_POOL      ((const BYTE *)(ULONG_PTR)0x4D1EB0)
#define TW_POOL_PTR  (*(BYTE *volatile *)(ULONG_PTR)0x533930)
#define TW_ROT       ((short *)(ULONG_PTR)0x533938)
#define TW_TRANS     ((int *)(ULONG_PTR)0x533958)
#define TW_CAMERA    0x9270D8ul
#define TW_REC       0x28

enum { K_CAM, K_OBJ, K_NODE, K_MEM, K_STACK, K_NONE, K_NOPERS, K_COUNT };
static const char *const kind_name[K_COUNT] = {"camera's rotation (static)", "object record", "skeleton node",
                                               "other fixed matrix", "stack", "unknown matrix",
                                               "not from GTELOW_pers"};

typedef struct { short r[9], pad; int t[3]; } TW_MAT;   /* pad kept 0: matrices are compared whole */

static int g_on, g_study, g_tween;

/* the records whose matrix was loaded this frame, by value (open addressing; id 0 = empty) */
#define TW_HASH 8192
static ULONG_PTR g_rec_id[TW_HASH];
static int g_rec_kind[TW_HASH];
static TW_MAT g_rec_m[TW_HASH];
static int g_nrec;
/* the records of the last frame, by address */
static ULONG_PTR g_prev[TW_HASH], g_cur[TW_HASH];
static TW_MAT g_prev_m[TW_HASH], g_cur_mm[TW_HASH];
static BYTE g_cur_bad[TW_HASH];          /* the address carried two matrices this frame */
static TW_MAT g_cam_now, g_cam_before;
static int g_cam_have;

/* the last SetRotMatrix */
static ULONG_PTR g_last_id;
static int g_last_stack;
static TW_MAT g_last_m;

/* each pool record's class and id this frame */
#define TW_PMAX 10000
static BYTE g_pkind[TW_PMAX];
static ULONG_PTR g_pid[TW_PMAX];
static TW_MAT g_pm[TW_PMAX];
static void *g_pcall[TW_PMAX];           /* the routine that projected it (GTELOW_pers's return address) */             /* the chip's matrix when the record was written */

/* totals over the study window */
static double g_by_kind[K_COUNT], g_total, g_found, g_found_of;
static double g_tl, g_tl_hit;
static DWORD g_frames;
static int g_sample_logged, g_rec_over, g_unk_logged, g_nopers_logged;
void *g_caller;
static ULONG_PTR g_call[64];
static DWORD g_call_n[64][K_COUNT];
static int g_ncall;

static int on_stack(ULONG_PTR p)
{
    NT_TIB *tib = (NT_TIB *)NtCurrentTeb();
    return p >= (ULONG_PTR)tib->StackLimit && p < (ULONG_PTR)tib->StackBase;
}

static void chip(TW_MAT *m)
{
    m->pad = 0;
    memcpy(m->r, TW_ROT, sizeof m->r);
    memcpy(m->t, TW_TRANS, sizeof m->t);
}

static unsigned hash_mat(const TW_MAT *m)
{
    const DWORD *w = (const DWORD *)m;
    DWORD h = 2166136261u;
    int i;
    for (i = 0; i < (int)(sizeof *m / 4); i++) h = (h ^ w[i]) * 16777619u;
    return h & (TW_HASH - 1);
}

void __fastcall ncp_tw_setrot(const BYTE *mat)
{
    memcpy(TW_ROT, mat, 18);
    memcpy(TW_TRANS, mat + 0x14, 12);
    if (!g_on) return;
    g_last_id = (ULONG_PTR)mat;
    g_last_stack = on_stack((ULONG_PTR)mat);
    chip(&g_last_m);
}

void __fastcall ncp_tw_settrans(const BYTE *mat)
{
    memcpy(TW_TRANS, mat + 0x14, 12);
    if (!g_on) return;
    if ((ULONG_PTR)mat != g_last_id) g_last_stack = 1;   /* a mix of two: no name */
    chip(&g_last_m);
}

/* rotAllVertexObj / rotAllVertexPerso load the record's matrix themselves, then project */
void ncp_tw_rotall(const BYTE *rec, int node)
{
    TW_MAT m;
    unsigned h;
    if (!g_on || on_stack((ULONG_PTR)rec)) return;
    m.pad = 0;
    memcpy(m.r, rec + 0x18, 18);
    memcpy(m.t, rec + 0x2C, 12);
    if (g_nrec >= TW_HASH / 2) { g_rec_over++; return; }
    h = hash_mat(&m);
    while (g_rec_id[h]) {
        if (memcmp(&g_rec_m[h], &m, sizeof m) == 0) return;   /* the same value already named */
        h = (h + 1) & (TW_HASH - 1);
    }
    g_rec_id[h] = (ULONG_PTR)rec; g_rec_kind[h] = node ? K_NODE : K_OBJ; g_rec_m[h] = m; g_nrec++;
}

/* in front of GTELOW_pers: the record it is about to write gets the chip's matrix's class */
void ncp_tw_pers(void)
{
    const BYTE *at = TW_POOL_PTR;
    int i, kind = K_NONE;
    ULONG_PTR id = 0;
    TW_MAT m;
    if (!g_on) return;
    i = (int)((at - TW_POOL) / TW_REC);
    if (i < 0 || i >= TW_PMAX) return;
    chip(&m);
    if (memcmp(m.r, (const void *)(ULONG_PTR)TW_CAMERA, 18) == 0) {
        kind = K_CAM; id = TW_CAMERA;
    } else {
        unsigned h = hash_mat(&m);
        while (g_rec_id[h]) {
            if (memcmp(&g_rec_m[h], &m, sizeof m) == 0) { kind = g_rec_kind[h]; id = g_rec_id[h]; break; }
            h = (h + 1) & (TW_HASH - 1);
        }
        if (kind == K_NONE && g_last_id && memcmp(&g_last_m, &m, sizeof m) == 0) {
            kind = g_last_stack ? K_STACK : K_MEM;
            id = g_last_id;     /* a stack matrix: the same stack place each frame for the same work */
        }
    }
    g_pkind[i] = (BYTE)kind; g_pid[i] = id; g_pm[i] = m; g_pcall[i] = g_caller;
    {   /* vertices by the routine that projected them, and their class */
        int j;
        for (j = 0; j < g_ncall && g_call[j] != (ULONG_PTR)g_caller; j++) ;
        if (j == g_ncall && g_ncall < 64) { g_call[g_ncall++] = (ULONG_PTR)g_caller; }
        if (j < 64) g_call_n[j][kind]++;
    }
    if (kind == K_NONE && g_unk_logged < 0 && g_frames > 200) {
        const short *c = (const short *)(ULONG_PTR)TW_CAMERA;
        g_unk_logged++;
        ncp_log("tween study: unknown matrix rot %d %d %d / %d %d %d / %d %d %d t %d %d %d; camera rot %d %d %d / "
                "%d %d %d / %d %d %d; last SetRotMatrix %p%s; caller %p",
                m.r[0], m.r[1], m.r[2], m.r[3], m.r[4], m.r[5], m.r[6], m.r[7], m.r[8], m.t[0], m.t[1], m.t[2],
                c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], (void *)g_last_id,
                g_last_stack ? " (stack)" : "", g_caller);
    }
}

static unsigned hash_id(ULONG_PTR id) { return (unsigned)((id >> 2) * 2654435761u) & (TW_HASH - 1); }

static void cur_add(ULONG_PTR id, const TW_MAT *m)
{
    unsigned h = hash_id(id);
    while (g_cur[h] && g_cur[h] != id) h = (h + 1) & (TW_HASH - 1);
    if (!g_cur[h]) { g_cur[h] = id; g_cur_mm[h] = *m; g_cur_bad[h] = 0; }
    else if (memcmp(&g_cur_mm[h], m, sizeof *m) != 0) g_cur_bad[h] = 1;
}

static const TW_MAT *cur_get(ULONG_PTR id)
{
    unsigned h = hash_id(id);
    while (g_cur[h]) { if (g_cur[h] == id) return g_cur_bad[h] ? NULL : &g_cur_mm[h]; h = (h + 1) & (TW_HASH - 1); }
    return NULL;
}

static const TW_MAT *prev_get(ULONG_PTR id)
{
    unsigned h = hash_id(id);
    while (g_prev[h]) { if (g_prev[h] == id) return &g_prev_m[h]; h = (h + 1) & (TW_HASH - 1); }
    return NULL;
}

static int prev_has(ULONG_PTR id)
{
    unsigned h = hash_id(id);
    while (g_prev[h]) { if (g_prev[h] == id) return 1; h = (h + 1) & (TW_HASH - 1); }
    return 0;
}

/* Direct3D's vertices back to the pool: by screen x and y */
#define TW_PHASH 32768
static unsigned short g_pidx[TW_PHASH];   /* record index + 1 */

static unsigned hash_xy(const float *xy)
{
    DWORD a, b;
    memcpy(&a, xy, 4); memcpy(&b, xy + 1, 4);
    return ((a * 2654435761u) ^ (b * 40503u)) & (TW_PHASH - 1);
}

/* ---- the drawing part ---- */

/* v = A p + T with A = rotation / 4096 (the chip's 4.12 fixed point); a matrix's inverse */
typedef struct { double a[9], t[3]; } TW_AFF;

static void aff_of(const TW_MAT *m, TW_AFF *f)
{
    int i;
    for (i = 0; i < 9; i++) f->a[i] = m->r[i] / 4096.0;
    for (i = 0; i < 3; i++) f->t[i] = m->t[i];
}

static int aff_inv(const TW_AFF *f, TW_AFF *o)
{
    const double *a = f->a;
    double d = a[0] * (a[4] * a[8] - a[5] * a[7]) - a[1] * (a[3] * a[8] - a[5] * a[6]) + a[2] * (a[3] * a[7] - a[4] * a[6]);
    int i;
    if (d > -1e-6 && d < 1e-6) return 0;
    o->a[0] = (a[4] * a[8] - a[5] * a[7]) / d; o->a[1] = (a[2] * a[7] - a[1] * a[8]) / d; o->a[2] = (a[1] * a[5] - a[2] * a[4]) / d;
    o->a[3] = (a[5] * a[6] - a[3] * a[8]) / d; o->a[4] = (a[0] * a[8] - a[2] * a[6]) / d; o->a[5] = (a[2] * a[3] - a[0] * a[5]) / d;
    o->a[6] = (a[3] * a[7] - a[4] * a[6]) / d; o->a[7] = (a[1] * a[6] - a[0] * a[7]) / d; o->a[8] = (a[0] * a[4] - a[1] * a[3]) / d;
    for (i = 0; i < 3; i++)
        o->t[i] = -(o->a[i * 3] * f->t[0] + o->a[i * 3 + 1] * f->t[1] + o->a[i * 3 + 2] * f->t[2]);
    return 1;
}

static void aff_mul(const TW_AFF *x, const TW_AFF *y, TW_AFF *o)   /* o = x after y */
{
    int i, j;
    for (i = 0; i < 3; i++) {
        for (j = 0; j < 3; j++)
            o->a[i * 3 + j] = x->a[i * 3] * y->a[j] + x->a[i * 3 + 1] * y->a[3 + j] + x->a[i * 3 + 2] * y->a[6 + j];
        o->t[i] = x->a[i * 3] * y->t[0] + x->a[i * 3 + 1] * y->t[1] + x->a[i * 3 + 2] * y->t[2] + x->t[i];
    }
}

static void aff_apply(const TW_AFF *f, const float *v, float *o)
{
    int i;
    for (i = 0; i < 3; i++)
        o[i] = (float)(f->a[i * 3] * v[0] + f->a[i * 3 + 1] * v[1] + f->a[i * 3 + 2] * v[2] + f->t[i]);
}

/* the motion from this tick back to the last: before o now^-1 */
static int aff_back(const TW_MAT *now, const TW_MAT *before, TW_AFF *o)
{
    TW_AFF n, b, ni;
    aff_of(now, &n); aff_of(before, &b);
    if (!aff_inv(&n, &ni)) return 0;
    aff_mul(&b, &ni, o);
    return 1;
}

/* every matrix each name (record or stack address) carried, this frame and the last: one
   scratch record serves many objects of a kind, so a name can carry dozens of matrices a frame */
#define TW_LMAX 8192
typedef struct { ULONG_PTR id[TW_LMAX]; TW_MAT m[TW_LMAX]; unsigned short next[TW_LMAX]; unsigned short head[TW_HASH]; int n; } TW_LIST;
static TW_LIST g_la, g_lb, *g_lnow = &g_la, *g_lbefore = &g_lb;

static void list_add(TW_LIST *l, ULONG_PTR id, const TW_MAT *m)
{
    unsigned h = hash_id(id);
    int k;
    for (k = l->head[h]; k; k = l->next[k - 1])
        if (l->id[k - 1] == id && memcmp(&l->m[k - 1], m, sizeof *m) == 0) return;
    if (l->n >= TW_LMAX) return;
    l->id[l->n] = id; l->m[l->n] = *m; l->next[l->n] = l->head[h];
    l->n++;
    l->head[h] = (unsigned short)l->n;
}

/* last frame's matrix of this name nearest to m (position first, then turn); NULL if none */
static const TW_MAT *list_near(const TW_LIST *l, ULONG_PTR id, const TW_MAT *m)
{
    const TW_MAT *best = NULL;
    double bs = 0;
    int k;
    for (k = l->head[hash_id(id)]; k; k = l->next[k - 1]) {
        const TW_MAT *c = &l->m[k - 1];
        double s = 0, d;
        int i;
        if (l->id[k - 1] != id) continue;
        for (i = 0; i < 3; i++) { d = (double)c->t[i] - m->t[i]; s += d * d; }
        for (i = 0; i < 9; i++) { d = (double)c->r[i] - m->r[i]; s += d * d * 0.25; }
        if (!best || s < bs) { best = c; bs = s; }
    }
    return best;
}

#define TW_VMAX 16384
static float g_now[TW_VMAX][3], g_before[TW_VMAX][3], g_k[TW_VMAX];
static int g_ref[TW_VMAX];              /* -1: stays; itself: moves; another: follows its screen shift */
static float g_out[TW_VMAX][3];         /* ncp_tw_prepare's answer: x, y, rhw */
static float g_tl_xy[TW_VMAX][2];
static DWORD g_tw_nv;
static int g_tw_ok;                     /* this frame can be drawn in between */
static float g_px, g_py, g_ox, g_oy;    /* screen x = px x / z + ox (and y) */
static float g_bpx, g_bpy, g_box, g_boy; /* the same at last tick (a hit's shake moves the centre) */
enum { F_NEW, F_TWO, F_STACK, F_FIXED, F_NONE, F_N };
static const char *const g_fname[F_N] = {"new", "two matrices", "stack", "fixed", "unknown"};
static void *g_fcall[32];
static DWORD g_fcall_n[32][F_N], g_fcall_k;
static void fall_note(void *c, int why)
{
    DWORD j;
    for (j = 0; j < g_fcall_k && g_fcall[j] != c; j++) ;
    if (j == g_fcall_k) { if (g_fcall_k == 32) return; g_fcall[g_fcall_k++] = c; }
    g_fcall_n[j][why]++;
}
static double g_tw_ms, g_tw_ms_max;
static DWORD g_tw_centre, g_tw_zoom, g_tw_fx;
static DWORD g_tw_moved, g_tw_follow, g_tw_still, g_tw_camfall, g_tw_cuts, g_tw_frames, g_tw_badproj, g_tw_jump;

static void tw_vertices(int n)
{
    DWORD nv = *(DWORD *)(ULONG_PTR)0x772F98, j;
    const BYTE *tl = (const BYTE *)(ULONG_PTR)0x6CEF98;
    float geom = *(const float *)(ULONG_PTR)0x5339C8;
    TW_AFF cam, memo_back;
    TW_MAT memo_m;
    ULONG_PTR memo_id = 0;
    int i, cam_ok, memo_ok = 0, memo_have = 0;
    static const DWORD lists[2][2] = {{0x74EF98, 0x772F9C}, {0x76CF98, 0x772FA0}};
    int l;

    g_tw_ok = 0;
    g_tw_frames++;
    if (nv > TW_VMAX) nv = TW_VMAX;
    g_tw_nv = nv;
    g_bpx = g_px; g_bpy = g_py; g_box = g_ox; g_boy = g_oy;
    g_px = geom * *(const float *)(ULONG_PTR)0x4C0D38;
    g_py = geom * *(const float *)(ULONG_PTR)0x4C0D3C;
    g_ox = *(const float *)(ULONG_PTR)0x5339CC;
    g_oy = *(const float *)(ULONG_PTR)0x5339D0;
    cam_ok = g_cam_have > 1 && aff_back(&g_cam_now, &g_cam_before, &cam);
    if (g_bpx == 0) { g_bpx = g_px; g_bpy = g_py; g_box = g_ox; g_boy = g_oy; }
    if (g_box != g_ox || g_boy != g_oy) g_tw_centre++;
    if (g_bpx != g_px || g_bpy != g_py) g_tw_zoom++;
    if (cam_ok) {
        /* a cut (a new camera place) is not a motion: no pictures in between this time */
        float p[3] = {0, 0, 2000}, q[3], dx, dy, dz;
        aff_apply(&cam, p, q);
        dx = q[0] - p[0]; dy = q[1] - p[1]; dz = q[2] - p[2];
        if (dx * dx + dy * dy + dz * dz > 800.0f * 800.0f) { cam_ok = 0; g_tw_cuts++; }
    }
    /* this frame's matrices by name; last frame's become g_lbefore */
    {
        TW_LIST *x = g_lbefore; g_lbefore = g_lnow; g_lnow = x;
        memset(g_lnow->head, 0, sizeof g_lnow->head); g_lnow->n = 0;
        for (i = 0; i < n; i++)
            if (g_pid[i] && g_pkind[i] != K_CAM && g_pkind[i] != K_NOPERS)
                list_add(g_lnow, g_pid[i], &g_pm[i]);
    }
    /* the pool by screen position */
    memset(g_pidx, 0, sizeof g_pidx);
    for (i = 0; i < n; i++) {
        const float *p = (const float *)(TW_POOL + (size_t)i * TW_REC);
        unsigned h = hash_xy(p);
        while (g_pidx[h]) h = (h + 1) & (TW_PHASH - 1);
        g_pidx[h] = (unsigned short)(i + 1);
    }
    for (j = 0; j < nv; j++) {
        const float *v = (const float *)(tl + (size_t)j * 0x20);
        unsigned h = hash_xy(v);
        const float *p = NULL;
        int rec = -1;
        g_tl_xy[j][0] = v[0]; g_tl_xy[j][1] = v[1];
        g_ref[j] = -2;
        while (g_pidx[h]) {
            const float *q = (const float *)(TW_POOL + (size_t)(g_pidx[h] - 1) * TW_REC);
            if (q[0] == v[0] && q[1] == v[1]) { p = q; rec = g_pidx[h] - 1; break; }
            h = (h + 1) & (TW_PHASH - 1);
        }
        if (!p) continue;                                     /* made by clipping: see below */
        if ((p[5] == 1.0f && p[3] == p[0]) || p[5] <= 1.0f || !cam_ok) { g_ref[j] = -1; continue; }
        {
            /* the game's own projection, checked on this vertex */
            float sx = g_px * p[3] / p[5] + g_ox, sy = g_py * p[4] / p[5] + g_oy;
            const TW_AFF *use = &cam;
            int k = g_pkind[rec];
            if (sx - v[0] > 0.5f || v[0] - sx > 0.5f || sy - v[1] > 0.5f || v[1] - sy > 0.5f) {
                g_ref[j] = -1; g_tw_badproj++; continue;
            }
            if (k != K_CAM && g_pid[rec]) {
                /* its own matrix now (the chip's, kept with the point), and the nearest of what its
                   name carried last frame; worked out once for a run of points with one matrix */
                if (!memo_ok || memo_id != g_pid[rec] || memcmp(&memo_m, &g_pm[rec], sizeof memo_m) != 0) {
                    const TW_MAT *before = list_near(g_lbefore, g_pid[rec], &g_pm[rec]);
                    memo_id = g_pid[rec]; memo_m = g_pm[rec]; memo_ok = 1;
                    memo_have = before && aff_back(&g_pm[rec], before, &memo_back);
                }
                if (memo_have) { use = &memo_back; if (k == K_STACK) g_tw_fx++; }
                else { g_tw_camfall++; fall_note(g_pcall[rec], F_NEW); }
            } else if (k != K_CAM) {
                g_tw_camfall++;
                fall_note(g_pcall[rec], F_NONE);
            }
            g_now[j][0] = p[3]; g_now[j][1] = p[4]; g_now[j][2] = p[5];
            aff_apply(use, g_now[j], g_before[j]);
            {
                /* a jump of more than a sixth of the distance in one tick is no motion (a record
                   used for another thing): the camera's motion instead */
                float dx = g_before[j][0] - p[3], dy = g_before[j][1] - p[4], dz = g_before[j][2] - p[5];
                if (use != &cam && dx * dx + dy * dy + dz * dz > p[5] * p[5] / 36) {
                    aff_apply(&cam, g_now[j], g_before[j]);
                    g_tw_jump++;
                }
            }
            g_k[j] = v[3] * p[5];
            g_ref[j] = (int)j;
            g_tw_moved++;
        }
    }
    /* vertices made by clipping follow a traced vertex of their face */
    for (l = 0; l < 2; l++) {
        const DWORD *f = (const DWORD *)(ULONG_PTR)lists[l][0];
        DWORD nf = *(DWORD *)(ULONG_PTR)lists[l][1], fi, k;
        for (fi = 0; fi < nf; fi++, f += 5) {
            DWORD first = f[4], cnt = f[3];
            int m = -1;
            if (cnt < 3 || first + cnt > nv) continue;
            for (k = 0; k < cnt; k++) if (g_ref[first + k] == (int)(first + k)) { m = (int)(first + k); break; }
            for (k = 0; k < cnt; k++)
                if (g_ref[first + k] == -2) { g_ref[first + k] = m; if (m >= 0) g_tw_follow++; }
        }
    }
    for (j = 0; j < nv; j++) if (g_ref[j] == -2) g_ref[j] = -1;
    for (j = 0; j < nv; j++) if (g_ref[j] == -1) g_tw_still++;
    g_tw_ok = cam_ok;
    if (g_tw_frames % 900 == 0) {
        ncp_log("tween: the last 900 frames, Direct3D vertices: %lu moved (of them %lu by the camera's motion for want "
                "of last tick's matrix, %lu jumps held to it), %lu follow a neighbour (clipped), %lu stay (2D); "
                "%lu off the game's projection; %lu camera cuts",
                g_tw_moved, g_tw_camfall, g_tw_jump, g_tw_follow, g_tw_still, g_tw_badproj, g_tw_cuts);
        {
            DWORD a;
            for (a = 0; a < g_fcall_k; a++) {
                char line[200];
                int w, o = 0;
                for (w = 0; w < F_N; w++)
                    if (g_fcall_n[a][w])
                        o += wsprintfA(line + o, " %s %lu", g_fname[w], g_fcall_n[a][w] / 900);
                if (o) ncp_log("tween: by the camera's motion a frame, from %p:%s", g_fcall[a], line);
            }
            memset(g_fcall_n, 0, sizeof g_fcall_n); g_fcall_k = 0;
        }
        {
            char ms[64];
            sprintf_s(ms, sizeof ms, "%.3f / %.2f", g_tw_ms / 900, g_tw_ms_max);
            ncp_log("tween: the vertices' work at each frame's end, ms (mean / longest): %s; the picture's centre "
                    "moved in %lu ticks, its zoom changed in %lu; %lu vertices of effects (matrices built on the stack) "
                    "moved by their own matrix", ms, g_tw_centre, g_tw_zoom, g_tw_fx);
            g_tw_centre = g_tw_zoom = g_tw_fx = 0;
            g_tw_ms = g_tw_ms_max = 0;
        }
        g_tw_moved = g_tw_camfall = g_tw_jump = g_tw_follow = g_tw_still = g_tw_badproj = g_tw_cuts = 0;
    }
}

/* the frame's vertices at a = 0 (last tick) ... 1 (this tick); 0 if this frame has none */
int ncp_tw_prepare(float a)
{
    DWORD j;
    float px = g_bpx + a * (g_px - g_bpx), py = g_bpy + a * (g_py - g_bpy);
    float ox = g_box + a * (g_ox - g_box), oy = g_boy + a * (g_oy - g_boy);
    if (!g_tw_ok) return 0;
    for (j = 0; j < g_tw_nv; j++) {
        if (g_ref[j] == (int)j) {
            float x = g_before[j][0] + a * (g_now[j][0] - g_before[j][0]);
            float y = g_before[j][1] + a * (g_now[j][1] - g_before[j][1]);
            float z = g_before[j][2] + a * (g_now[j][2] - g_before[j][2]);
            if (z < 16) z = 16;
            g_out[j][0] = px * x / z + ox;
            g_out[j][1] = py * y / z + oy;
            g_out[j][2] = g_k[j] / z;
        }
    }
    return 1;
}

/* one vertex after ncp_tw_prepare: 1 with x, y, rhw (rhw unchanged when it follows a neighbour) */
int ncp_tw_get(DWORD j, float *x, float *y, float *rhw)
{
    int m;
    if (j >= g_tw_nv || (m = g_ref[j]) < 0) return 0;
    if (m == (int)j) { *x = g_out[j][0]; *y = g_out[j][1]; *rhw = g_out[j][2]; return 1; }
    *x = g_tl_xy[j][0] + (g_out[m][0] - g_tl_xy[m][0]);
    *y = g_tl_xy[j][1] + (g_out[m][1] - g_tl_xy[m][1]);
    return 2;
}

/* at the end of each frame, before our drawer (the pool still holds the frame) */
void ncp_tw_frame(void)
{
    const BYTE *end = TW_POOL_PTR;
    int n = (int)((end - TW_POOL) / TW_REC), i;
    DWORD nv = *(DWORD *)(ULONG_PTR)0x772F98;
    const BYTE *tl = (const BYTE *)(ULONG_PTR)0x6CEF98;
    if (!g_on) return;
    if (n < 0 || n > TW_PMAX) n = 0;
    g_cam_before = g_cam_now; g_cam_now.pad = 0;
    memcpy(g_cam_now.r, (const void *)(ULONG_PTR)TW_CAMERA, 18);
    memcpy(g_cam_now.t, (const void *)(ULONG_PTR)(TW_CAMERA + 0x14), 12);
    g_cam_have++;
    memset(g_cur, 0, sizeof g_cur);
    for (i = 0; i < n; i++) {
        int k = g_pkind[i];
        const float *p = (const float *)(TW_POOL + (size_t)i * TW_REC);
        if (p[5] == 1.0f && p[3] == p[0]) continue;      /* a 2D point (sprites, HUD): not projected */
        if (k == K_NOPERS && g_nopers_logged < 3 && g_frames > 200) {
            g_nopers_logged++;
            ncp_log("tween study: a record not from GTELOW_pers, %d of %d: %.2f %.2f %.4f / %.2f %.2f %.4f / %.4f %.4f %.4f %.4f",
                    i, n, p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9]);
        }
        g_by_kind[k]++;
        g_total++;
        if (k == K_OBJ || k == K_NODE || k == K_MEM) {
            g_found_of++;
            if (prev_has(g_pid[i])) g_found++;
            cur_add(g_pid[i], &g_pm[i]);
        }
    }
    if (g_tween) {
        LARGE_INTEGER a, b, f;
        double ms;
        QueryPerformanceCounter(&a);
        tw_vertices(n);
        QueryPerformanceCounter(&b); QueryPerformanceFrequency(&f);
        ms = (double)(b.QuadPart - a.QuadPart) * 1000.0 / (double)f.QuadPart;
        g_tw_ms += ms;
        if (ms > g_tw_ms_max) g_tw_ms_max = ms;
    }
    memcpy(g_prev, g_cur, sizeof g_prev);
    memcpy(g_prev_m, g_cur_mm, sizeof g_prev_m);
    for (i = 0; i < TW_HASH; i++)
        if (g_cur_bad[i]) g_prev[i] = 0;          /* no single matrix: not used next frame */
    /* g_prev may now have holes from the line above: lookups stop at a hole, so rebuild it */
    {
        static ULONG_PTR ids[TW_HASH];
        static TW_MAT ms[TW_HASH];
        int c = 0;
        for (i = 0; i < TW_HASH; i++) if (g_prev[i]) { ids[c] = g_prev[i]; ms[c] = g_prev_m[i]; c++; }
        memset(g_prev, 0, sizeof g_prev);
        for (i = 0; i < c; i++) {
            unsigned h = hash_id(ids[i]);
            while (g_prev[h]) h = (h + 1) & (TW_HASH - 1);
            g_prev[h] = ids[i]; g_prev_m[h] = ms[i];
        }
    }
    if (!g_study) {
        memset(g_rec_id, 0, sizeof g_rec_id); g_nrec = 0;
        memset(g_pkind, K_NOPERS, sizeof g_pkind);
        return;
    }
    /* Direct3D's vertices: x, y, z, rhw at 0, 4, 8, 12 */
    memset(g_pidx, 0, sizeof g_pidx);
    for (i = 0; i < n; i++) {
        const float *p = (const float *)(TW_POOL + (size_t)i * TW_REC);
        unsigned h = hash_xy(p);
        while (g_pidx[h]) h = (h + 1) & (TW_PHASH - 1);
        g_pidx[h] = (unsigned short)(i + 1);
    }
    if (nv > 16384) nv = 16384;
    for (i = 0; i < (int)nv; i++) {
        const float *v = (const float *)(tl + (size_t)i * 0x20);
        unsigned h = hash_xy(v);
        g_tl++;
        while (g_pidx[h]) {
            const float *p = (const float *)(TW_POOL + (size_t)(g_pidx[h] - 1) * TW_REC);
            if (p[0] == v[0] && p[1] == v[1]) {
                g_tl_hit++;
                if (!g_sample_logged && p[5] > 1) {
                    g_sample_logged = 1;
                    ncp_log("tween study: a vertex: Direct3D x %.2f y %.2f z %.6f rhw %.6f; pool x %.2f y %.2f "
                            "k %.4f view %.1f %.1f %.1f",
                            v[0], v[1], v[2], v[3], p[0], p[1], p[2], p[3], p[4], p[5]);
                }
                break;
            }
            h = (h + 1) & (TW_PHASH - 1);
        }
    }

    if (++g_frames % 300 == 0 && g_total > 0) {
        char s[512];
        int k, len = 0;
        for (k = 0; k < K_COUNT; k++)
            len += wsprintfA(s + len, "%s%s %d.%d %%", k ? ", " : "", kind_name[k],
                             (int)(g_by_kind[k] * 100 / g_total), (int)(g_by_kind[k] * 1000 / g_total) % 10);
        ncp_log("tween study, %lu frames, %.0f projected vertices a frame: %s", g_frames, g_total / 300, s);
        ncp_log("tween study: of the vertices with a named record, %.1f %% had it last frame too; "
                "%d records over the table; Direct3D vertices traced to the pool by screen position %.1f %%",
                g_found_of ? g_found * 100 / g_found_of : 0.0, g_rec_over,
                g_tl ? g_tl_hit * 100 / g_tl : 0.0);
        {
            int j;
            for (j = 0; j < g_ncall; j++)
                ncp_log("tween study:   called from %08lX: camera %lu, object %lu, node %lu, fixed %lu, stack %lu, unknown %lu",
                        (unsigned long)g_call[j], g_call_n[j][K_CAM] / 300, g_call_n[j][K_OBJ] / 300, g_call_n[j][K_NODE] / 300,
                        g_call_n[j][K_MEM] / 300, g_call_n[j][K_STACK] / 300, g_call_n[j][K_NONE] / 300);
            memset(g_call_n, 0, sizeof g_call_n);
        }
        memset(g_by_kind, 0, sizeof g_by_kind);
        g_total = g_found = g_found_of = g_tl = g_tl_hit = 0;
        g_rec_over = 0;
    }
    memset(g_rec_id, 0, sizeof g_rec_id); g_nrec = 0;
    memset(g_pkind, K_NOPERS, sizeof g_pkind);
}

void ncp_tw_start(int study, int tween)
{
    memset(g_pkind, K_NOPERS, sizeof g_pkind);
    g_study |= study; g_tween |= tween;
    g_on = 1;
}
