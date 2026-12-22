/* render11.c: our own Direct3D 11 drawer under the game's frame lists (Phase 8 step 2).

   docs/engine/renderer.md section 8 has the draw path. Each frame the game's PC renderer fills
   lists (D3DTLVERTEX vertices, triangle-fan faces with a texture handle and flags) and then
   D3D_DrawFaceList hands them to Direct3D 5 one fan at a time. This file draws the same lists
   with Direct3D 11, in the same order (no depth buffer: the game sorts like the PlayStation).

   Textures, as a modern PS1 emulator's GPU renderer does it: the game still loads its art as
   PlayStation texture pages and palettes (LoadTPage / LoadClut), and patches.c keeps a copy of that
   16-bit "video memory" (ncp_vram, 1024 x 512 words). The whole copy goes to the GPU as one texture;
   the pixel shader finds each texel itself: the handle names a tile (page, palette, base u, v,
   size 64 or 128), 4-bit and 8-bit texels index the palette, colour 0x0000 is see-through. So
   there is no texture cache to keep in step with the game's.

   Two rule sets ([render] blend):
     pc   the game's own look, rule for rule: modulate (texture x vertex colour), blending source
          alpha / inverse source alpha, ONE/ONE for the add modes, and the texture variant the game
          makes per PS1 blend mode (D3D_LOCAL_TEXT::preprocess: half = alpha 0x80; subtract = black
          with alpha 2 x the brightest channel, its stand-in for subtract, bug B35).
     ps1  the four PlayStation modes for real: B/2+F/2, B+F, B-F, B+F/4, on the texels whose colour
          has bit 15 (the PS1's semi-transparency bit); other texels of those faces are opaque.

   Where the picture goes ([render] output):
     image       an image of our own only (the game still draws the screen); render_capture saves it
                 next to the game's screenshot (R11Cnnnn.TGA beside RCAPnnnn.TGA) so
                 tools/render/r11_compare.py can compare them;
     backbuffer  on screen at the game's resolution: the game's screen bitmap (what this frame
                 already holds) is loaded into our image, the faces are drawn over it, and the result
                 is written back; the game's own D3D_DrawFaceList is skipped. Text, loading pictures,
                 films and the window stay the game's (and dgVoodoo2's).
     screen      our own picture: a child window over the game window's inside with its own swap
                 chain (dgVoodoo2 keeps the game window underneath). At each flip of the game
                 (D3D_LOW_SwapScreen) a 3D frame is shown from our image at [render] scale (auto:
                 enough to fill the window), the aspect kept with black bars; a frame without lists
                 (loading pictures) from the game's screen bitmap, scaled up; text the game wrote by
                 software (DrawString) laid over our image. Our window hides while a film plays.
                 [render] window = game | 2x | 3x ... | desktop (borderless, the whole monitor). */

#define COBJMACROS
#define CINTERFACE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#pragma warning(push)
#pragma warning(disable : 4201) /* nameless unions in the SDK headers */
#include <d3d11.h>
#include <d3dcompiler.h>
#pragma warning(pop)
#include "ncport.h"

WORD ncp_vram[512][1024];
volatile LONG ncp_vram_dirty = 1;

typedef struct { WORD page, clut; BYTE u0, v0; WORD size; signed char mode; BYTE set; short slot; } R11_TILE;
#define R11_TILES 65536
static R11_TILE g_tile[R11_TILES];

typedef struct { float x, y, z, rhw; DWORD color; float u, v; DWORD t0, t1, t2, t3; } R11_VERT;
#define R11_VMAX 131072
static R11_VERT g_v[R11_VMAX];
/* [render] tween (tween.c): each vertex's Direct3D vertex, the frame's count, the in-between copy */
static DWORD g_vsrc[R11_VMAX];
static R11_VERT g_vt[R11_VMAX];
static UINT g_vn_frame;
static int g_tween, g_tw_have, g_tw_text, g_tw_shown;
/* 2D (sprites: the HUD, menu text): [render] sharp_2d, hud (docs/engine/renderer.md 8.9) */
static int g_sharp2d, g_hud_edges;
static DWORD g_n2d, g_hud_moved;
static float g_fit[4];                    /* where the picture goes in our window */
static LONGLONG g_refresh_qpc, g_tick_qpc; /* the monitor's refresh and the game's tick, in counter counts */
static DWORD g_tw_pics, g_tw_ticks, g_tw_none;
typedef struct { UINT start, count, blend; } R11_DRAW;
#define R11_DMAX 32768
static R11_DRAW g_d[R11_DMAX];

/* The mipmap cache ([render] filter = trilinear / anisotropic): each tile a frame uses is decoded
   on the CPU from ncp_vram (as the shader's texel() does: palette look-up, colour 0 see-through)
   into one slice of a texture array per tile size (64, 128, 256), with every mip level made by
   2 x 2 averaging. Colour and alpha are averaged as they are, so a see-through texel (black,
   alpha 0) counts like the bilinear filter counts it: the look of the game's own filtering, only
   without the shimmer far away. A second array (R8) holds the PS1 semi-transparency bit for
   [render] blend = ps1. When the game loads pixels or a palette (LoadTPage / LoadClut,
   ncp_r11_vram), the slices that read from there are decoded again at their next use. */
#define R11_CLASSES 3
static const int g_cls_size[R11_CLASSES] = {64, 128, 256};
static const int g_cls_mips[R11_CLASSES] = {7, 8, 9};
static const int g_cls_n[R11_CLASSES] = {512, 256, 48};
typedef struct { DWORD k0, k1, used; BYTE valid, depth; WORD px0, px1, py0, py1, cx0, cx1, cy; } R11_SLOT;
static R11_SLOT *g_slots[R11_CLASSES];
static ID3D11Texture2D *mip_tex[R11_CLASSES], *stp_tex[R11_CLASSES];
static ID3D11ShaderResourceView *mip_srv[R11_CLASSES * 2];
static ID3D11SamplerState *smp_tex;
static BYTE *g_dec;                       /* decode buffer: 256 x 256 RGBA + R8, all levels */
static int g_mip = 1, g_aniso = 16;
static DWORD g_fills, g_evicts, g_stale, g_full;
static UINT g_dn;                         /* this frame's draws, for r11_redraw */
static UINT g_vbase, g_vpos;              /* the vertex ring: this frame's first vertex, the next free */
static ID3D11Query *g_lap;                /* GPU event at the end of the ring's last lap */
static int g_vb_fresh = 1;

/* time spent per frame, reported every 900 flips: our drawing, our presenting, the game's own
   flip (through dgVoodoo2) */
enum { TM_DRAW, TM_PRESENT, TM_FLIP, TM_VRAM, TM_FACES, TM_SUBMIT, TM_VB, TM_COUNT };
static LONGLONG g_tm_sum[TM_COUNT], g_tm_max[TM_COUNT], g_tm_freq;
static DWORD g_tm_n, g_tm_over[TM_COUNT];
static LONGLONG r11_now(void)
{
    LARGE_INTEGER c;
    QueryPerformanceCounter(&c);
    return c.QuadPart;
}
void ncp_r11_time(int which, LONGLONG since)
{
    LONGLONG d = r11_now() - since;
    if (which < 0 || which >= TM_COUNT)
        return;
    g_tm_sum[which] += d;
    if (d > g_tm_max[which]) g_tm_max[which] = d;
    if (!g_tm_freq) {
        LARGE_INTEGER f;
        QueryPerformanceFrequency(&f);
        g_tm_freq = f.QuadPart;
    }
    if (d * 1000 > g_tm_freq * 8) g_tm_over[which]++;
    if (which == TM_FLIP && ++g_tm_n == 900) {
        double k = 1000.0 / (double)g_tm_freq;
        ncp_log("Direct3D 11 drawer: the last 900 flips, ms a frame (mean / longest / frames over 8 ms): "
                "our drawing %.2f / %.2f / %lu, our present %.2f / %.2f / %lu, the game's flip %.2f / %.2f / %lu",
                g_tm_sum[0] * k / 900, g_tm_max[0] * k, g_tm_over[0], g_tm_sum[1] * k / 900, g_tm_max[1] * k, g_tm_over[1],
                g_tm_sum[2] * k / 900, g_tm_max[2] * k, g_tm_over[2]);
        ncp_log("  of our drawing: video-memory upload %.2f / %.2f / %lu, faces and tile decoding %.2f / %.2f / %lu, "
                "handing the draws to Direct3D %.2f / %.2f / %lu (of it the vertices %.2f / %.2f / %lu)",
                g_tm_sum[3] * k / 900, g_tm_max[3] * k, g_tm_over[3], g_tm_sum[4] * k / 900, g_tm_max[4] * k, g_tm_over[4],
                g_tm_sum[5] * k / 900, g_tm_max[5] * k, g_tm_over[5], g_tm_sum[6] * k / 900, g_tm_max[6] * k, g_tm_over[6]);
        ZeroMemory(g_tm_sum, sizeof g_tm_sum); ZeroMemory(g_tm_max, sizeof g_tm_max);
        ZeroMemory(g_tm_over, sizeof g_tm_over); g_tm_n = 0;
    }
}
LONGLONG ncp_r11_now(void) { return r11_now(); }
#define R11_RECTS 256
typedef struct { WORD x0, x1, y0, y1; } R11_RECT;
static R11_RECT g_rects[R11_RECTS];
static int g_nrects, g_rects_over;
static CRITICAL_SECTION g_rect_cs;
static LONG g_rect_cs_ready;

enum { BL_NORMAL, BL_ADD, BL_HALF, BL_SUB, BL_COUNT };

static int g_on, g_failed, g_scale = 1, g_ps1, g_bilinear = 1, g_backbuffer, g_bb_warned;
static int g_screen, g_scale_auto, g_window = 2, g_vsync = 1, g_rt_scale, g_game_flip;
static int g_msaa = 4, g_msaa_got = 1, g_rt_msaa;   /* [render] msaa asked; the samples the image got */
static volatile int g_drew, g_text, g_film;
static int g_resizes, g_sc_w, g_sc_h, g_text_logged;
static HWND g_child;
static IDXGISwapChain *sc;
static ID3D11RenderTargetView *sc_rtv;
static ID3D11ShaderResourceView *rt_srv, *bg_srv;
static ID3D11Texture2D *bg_tex;
static ID3D11VertexShader *vs_blit;
static ID3D11PixelShader *ps_blit, *ps_over, *ps_sharp;
static ID3D11SamplerState *smp_lin, *smp_pt;
static DWORD *g_px;   /* [render] output=backbuffer: the screen picture as BGRA, w x h */
static int g_w, g_h;
static DWORD g_frames, g_missing, g_big_handle;
static ID3D11Device *dev;
static ID3D11DeviceContext *ctx;
static ID3D11Texture2D *rt_tex, *staging;
static ID3D11RenderTargetView *rtv;
/* multisampling: the faces are drawn into ms_tex (g_msaa_got samples a pixel) and resolved into
   rt_tex after the last face, so everything that reads rt_tex is unchanged. draw_rtv is ms_rtv
   with multisampling, rtv without */
static ID3D11Texture2D *ms_tex;
static ID3D11RenderTargetView *ms_rtv, *draw_rtv;
static ID3D11Texture2D *vram_tex;
static ID3D11ShaderResourceView *vram_srv;
static ID3D11Buffer *vb, *cb;
static ID3D11InputLayout *layout;
static ID3D11VertexShader *vs;
static ID3D11PixelShader *ps;
static ID3D11BlendState *blend[BL_COUNT];
static ID3D11RasterizerState *rs;

static const char hlsl[] =
"Texture2D<uint> vram : register(t0);\n"
"cbuffer K : register(b0) { float4 scr; uint4 opt; };\n"
"Texture2DArray<float4> m64 : register(t2); Texture2DArray<float4> m128 : register(t3);\n"
"Texture2DArray<float4> m256 : register(t4); Texture2DArray<float> s64 : register(t5);\n"
"Texture2DArray<float> s128 : register(t6); Texture2DArray<float> s256 : register(t7);\n"
"SamplerState tsm : register(s1);\n"
/* SampleGrad on a texture array takes 2-component gradients (u, v); Wine's compiler (vkd3d-shader,
   Wine 10) asks for 3, the array index too. r11_compile tries again with NCP_GRAD3 when the first
   try fails: the index's gradient is 0 */
"#ifdef NCP_GRAD3\n#define GR(g) float3(g, 0)\n#else\n#define GR(g) g\n#endif\n"
"struct VI { float4 p : POSITION; float4 c : COLOR; float2 uv : TEXCOORD0; uint3 t : TEXCOORD1; uint m : TEXCOORD2; };\n"
"struct PI { float4 p : SV_Position; float4 c : COLOR; float2 uv : TEXCOORD0; nointerpolation uint3 t : TEXCOORD1; nointerpolation uint m : TEXCOORD2; };\n"
/* D3DTLVERTEX: x, y in the game's pixels (Direct3D 5 puts pixel centres on whole numbers, 11 on
   halves: +0.5), z 0..1, rhw = 1/w; w goes back in so texture and colour are perspective-correct */
"PI vs_main(VI i) {\n"
"  PI o; float w = i.p.w > 1e-8 ? 1.0 / i.p.w : 1.0;\n"
"  o.p = float4(((i.p.x + 0.5) * scr.x - 1.0) * w, (1.0 - (i.p.y + 0.5) * scr.y) * w, saturate(i.p.z) * w, w);\n"
"  o.c = i.c; o.uv = i.uv; o.t = i.t; o.m = i.m; return o;\n"
"}\n"
"uint word(int x, int y) { return vram.Load(int3(x & 1023, y & 511, 0)); }\n"
/* t.x: page | palette << 16; t.y: base u | base v << 8 | size << 16; t.z: tile mode + 2 (0 = no
   texture) | face flags << 8 | pass << 16 | PS1 mode << 18 */
"float4 texel(uint3 t, int u, int v, int size, out float stp) {\n"
"  u = int(t.y & 255) + (u & (size - 1)); v = int((t.y >> 8) & 255) + (v & (size - 1));\n"
"  uint page = t.x & 0xFFFF, clut = t.x >> 16;\n"
"  int px = int(page & 15) * 64, py = int((page >> 4) & 1) * 256, depth = int((page >> 7) & 3);\n"
"  int cx = int(clut & 63) * 16, cy = int((clut >> 6) & 511);\n"
"  uint c;\n"
"  if (depth == 0) { uint w = word(px + (u >> 2), py + v); c = word(cx + int((w >> ((u & 3) * 4)) & 15), cy); }\n"
"  else if (depth == 1) { uint w = word(px + (u >> 1), py + v); c = word(cx + int((w >> ((u & 1) * 8)) & 255), cy); }\n"
"  else c = word(px + u, py + v);\n"
"  float4 r = float4(c & 31, (c >> 5) & 31, (c >> 10) & 31, 0) * (8.0 / 255.0);\n"
"  r.a = c != 0 ? 1.0 : 0.0;\n"
"  stp = float((c >> 15) & 1);\n"
"  int m = int(t.z & 255) - 2;\n"
"  if (opt.y == 0) {\n"
"    if (m == 0) r.a *= 128.0 / 255.0;\n"
"    else if (m == 2) { r.a *= min(1.0, 2.0 * max(r.r, max(r.g, r.b))); r.rgb = 0; }\n"
"  }\n"
"  return r;\n"
"}\n"
"float4 ps_main(PI i) : SV_Target {\n"
"  uint pa = (i.t.z >> 16) & 3, abr = (i.t.z >> 18) & 3;\n"
"  float4 tex = 1; float s = 1;\n"
"  float2 gx = ddx(i.uv), gy = ddy(i.uv);\n"
/* t.z bit 20: a 2D face (sprite); opt.w bit 0: [render] sharp_2d. Sharp bilinear: each texel a
   solid block, smoothed only over about one screen pixel at its edges (k = screen pixels a texel,
   and at k <= 1 plain bilinear) */
"  uint sharp = (opt.w & 1) != 0 && ((i.t.z >> 20) & 1) != 0 ? 1 : 0;\n"
"  float2 fw = abs(gx) + abs(gy);\n"
/* the mipmap cache: i.m = slice | size class << 16 (0xFFFFFFFF: not in the cache) */
"  if ((i.t.z & 255) != 0 && opt.z != 0 && i.m != 0xFFFFFFFF) {\n"
"    uint k = i.m >> 16; float3 q = float3(i.uv, float(i.m & 0xFFFF));\n"
"    if (k == 0) { tex = m64.SampleGrad(tsm, q, GR(gx), GR(gy)); s = s64.SampleGrad(tsm, q, GR(gx), GR(gy)); }\n"
"    else if (k == 1) { tex = m128.SampleGrad(tsm, q, GR(gx), GR(gy)); s = s128.SampleGrad(tsm, q, GR(gx), GR(gy)); }\n"
"    else { tex = m256.SampleGrad(tsm, q, GR(gx), GR(gy)); s = s256.SampleGrad(tsm, q, GR(gx), GR(gy)); }\n"
"    int m = int(i.t.z & 255) - 2;\n"
"    if (opt.y == 0) {\n"
"      if (m == 0) tex.a *= 128.0 / 255.0;\n"
"      else if (m == 2) { float3 c = tex.a > 0 ? tex.rgb / tex.a : 0; tex.a *= min(1.0, 2.0 * max(c.r, max(c.g, c.b))); tex.rgb = 0; }\n"
"    }\n"
"  } else if ((i.t.z & 255) != 0) {\n"
"    int size = int(i.t.y >> 16);\n"
"    float2 st = i.uv * size;\n"
"    if (opt.x != 0 || sharp != 0) {\n"
"      st -= 0.5; int2 b = int2(floor(st)); float2 f = st - b; float s0, s1, s2, s3;\n"
"      if (sharp != 0) { float2 k = max(1.0, 1.0 / max(fw * size, 1e-6)); f = saturate((f - 0.5) * k + 0.5); }\n"
"      float4 a0 = texel(i.t, b.x, b.y, size, s0), a1 = texel(i.t, b.x + 1, b.y, size, s1);\n"
"      float4 a2 = texel(i.t, b.x, b.y + 1, size, s2), a3 = texel(i.t, b.x + 1, b.y + 1, size, s3);\n"
"      tex = lerp(lerp(a0, a1, f.x), lerp(a2, a3, f.x), f.y);\n"
"      s = lerp(lerp(s0, s1, f.x), lerp(s2, s3, f.x), f.y);\n"
"    } else { int2 b = int2(floor(st)); tex = texel(i.t, b.x, b.y, size, s); }\n"
"  }\n"
"  float3 F = tex.rgb * i.c.rgb; float a = tex.a * i.c.a;\n"
"  if (pa == 0) return float4(F, a);\n"
"  if (pa == 1) return float4(F, a * (1.0 - s));\n"
"  float k = a * s;\n"
"  if (abr == 0) return float4(F * 0.5 * k, 0.5 * k);\n"
"  if (abr == 3) return float4(F * 0.5 * k, 0);\n"   /* the game already halved the colour: B + F/4 */
"  return float4(F * k, 0);\n"
"}\n"
/* the presenter: a full-screen triangle that copies a picture (our image, or the game's screen
   bitmap) into the swap chain, filtered; ps_over lays the game's software text over our image */
"Texture2D<float4> pic : register(t1);\n"
"SamplerState smp : register(s0);\n"
"struct BI { float4 p : SV_Position; float2 uv : TEXCOORD0; };\n"
"BI vs_blit(uint id : SV_VertexID) {\n"
"  BI o; float2 t = float2((id << 1) & 2, id & 2); o.uv = t;\n"
"  o.p = float4(t * float2(2, -2) + float2(-1, 1), 0, 1); return o;\n"
"}\n"
"float4 ps_blit(BI i) : SV_Target { return float4(pic.Sample(smp, i.uv).rgb, 1); }\n"
/* a picture of the game's own (loading pictures, the briefing) filtered up sharp: [render] sharp_2d */
"float4 ps_sharp(BI i) : SV_Target {\n"
"  float2 d; pic.GetDimensions(d.x, d.y);\n"
"  float2 st = i.uv * d - 0.5, b = floor(st), f = st - b;\n"
"  float2 k = max(1.0, 1.0 / max(fwidth(st), 1e-6));\n"
"  f = saturate((f - 0.5) * k + 0.5);\n"
"  return float4(pic.Sample(smp, (b + f + 0.5) / d).rgb, 1);\n"
"}\n"
"float4 ps_over(BI i) : SV_Target {\n"
"  float4 c = pic.Sample(smp, i.uv);\n"
"  if (max(c.r, max(c.g, c.b)) <= 0) discard;\n"
"  return float4(c.rgb, 1);\n"
"}\n";

void ncp_r11_tile(long handle, long tpage, long clut, long u0, long v0, long size, long mode)
{
    R11_TILE *t;
    if (!g_on)
        return;
    if (handle <= 0 || handle >= R11_TILES) {
        if (handle >= R11_TILES)
            g_big_handle++;
        return;
    }
    t = &g_tile[handle];
    if (t->page != (WORD)tpage || t->clut != (WORD)clut || t->u0 != (BYTE)u0 || t->v0 != (BYTE)v0 || t->size != (WORD)size)
        t->slot = 0;
    t->page = (WORD)tpage; t->clut = (WORD)clut; t->u0 = (BYTE)u0; t->v0 = (BYTE)v0;
    t->size = (WORD)size; t->mode = (signed char)mode; t->set = 1;
}

int ncp_r11_settings(void)
{
    char s[16];
    g_scale = (int)GetPrivateProfileIntA("render", "scale", 1, ncp_ini);
    if (g_scale < 1) g_scale = 1;
    if (g_scale > 8) g_scale = 8;
    GetPrivateProfileStringA("render", "blend", "pc", s, sizeof s, ncp_ini);
    g_ps1 = lstrcmpiA(s, "ps1") == 0;
    GetPrivateProfileStringA("render", "filter", "anisotropic", s, sizeof s, ncp_ini);
    g_bilinear = lstrcmpiA(s, "nearest") != 0;
    g_mip = lstrcmpiA(s, "trilinear") == 0 ? 1 : lstrcmpiA(s, "anisotropic") == 0 ? 2 : 0;
    g_aniso = (int)GetPrivateProfileIntA("render", "anisotropy", 16, ncp_ini);
    if (g_aniso < 1) g_aniso = 1;
    if (g_aniso > 16) g_aniso = 16;
    /* multisampling: polygon edges smoothed; 1 = off. Rounded down to 2, 4 or 8 */
    g_msaa = (int)GetPrivateProfileIntA("render", "msaa", 4, ncp_ini);
    g_msaa = g_msaa >= 8 ? 8 : g_msaa >= 4 ? 4 : g_msaa >= 2 ? 2 : 1;
    GetPrivateProfileStringA("render", "output", "image", s, sizeof s, ncp_ini);
    g_backbuffer = lstrcmpiA(s, "backbuffer") == 0;
    g_screen = lstrcmpiA(s, "screen") == 0;
    if (g_backbuffer)
        g_scale = 1;
    if (g_screen && GetPrivateProfileIntA("render", "scale", 0, ncp_ini) == 0) {
        g_scale_auto = 1;
        g_scale = 1;
    }
    GetPrivateProfileStringA("render", "window", "2x", s, sizeof s, ncp_ini);
    g_window = lstrcmpiA(s, "desktop") == 0 ? -1 : lstrcmpiA(s, "game") == 0 ? 0 : atoi(s);
    if (g_window > 8) g_window = 8;
    g_vsync = (int)GetPrivateProfileIntA("render", "vsync", 1, ncp_ini) ? 1 : 0;
    /* the game's own flip under our window: left out by default. Under Wine a child window draws
       into its parent's X window, so the game's flip (an empty frame: its face drawing is skipped)
       and ours took turns on screen, a flicker (runs "linux r11 d"); on Windows it only cost time */
    g_game_flip = (int)GetPrivateProfileIntA("render", "game_flip", 0, ncp_ini) ? 1 : 0;
    /* pictures in between the game's ticks (Phase 8 step 3, tween.c): only in our own window */
    g_tween = (int)GetPrivateProfileIntA("render", "tween", 0, ncp_ini) ? 1 : 0;
    /* 2D: sharp sampling for sprites and the game's own pictures; the HUD at a wide screen's edges */
    g_sharp2d = (int)GetPrivateProfileIntA("render", "sharp_2d", 0, ncp_ini) ? 1 : 0;
    GetPrivateProfileStringA("render", "hud", "center", s, sizeof s, ncp_ini);
    g_hud_edges = lstrcmpiA(s, "edges") == 0;
    if (g_screen && GetProcAddress(GetModuleHandleA("ntdll.dll"), "wine_get_version"))
        ncp_log("  under Wine: the game's DirectDraw is Wine's own (port/linux/ncport.sh), dgVoodoo.conf not read");
    else if (g_screen) {
        /* our window needs the game windowed under it: with dgVoodoo2's AppControlledScreenMode
           on (its default) the game's request for exclusive full screen wins, and Windows then
           shows no other window over it. Then fall back to the back buffer. */
        char conf[MAX_PATH], v[16], *slash;
        lstrcpynA(conf, ncp_ini, MAX_PATH);
        slash = strrchr(conf, '\\');
        if (slash) {
            lstrcpyA(slash + 1, "dgVoodoo.conf");
            GetPrivateProfileStringA("DirectX", "AppControlledScreenMode", "true", v, sizeof v, conf);
            if (GetFileAttributesA(conf) != INVALID_FILE_ATTRIBUTES && lstrcmpiA(v, "false") != 0) {
                ncp_log("  dgVoodoo.conf lets the game take the screen (AppControlledScreenMode = %s): "
                        "output=screen needs it false; using output=backbuffer", v);
                g_screen = 0; g_backbuffer = 1; g_scale_auto = 0; g_scale = 1;
            }
        }
    }
    g_on = 1;
    ncp_log("  Direct3D 11 drawer: output %s, scale %s%d, blend %s, filter %s ([render] output, scale, blend, filter)",
            g_screen ? "screen (our own window)" : g_backbuffer ? "backbuffer (on screen)" : "image",
            g_scale_auto ? "auto from " : "", g_scale, g_ps1 ? "ps1" : "pc",
            g_mip == 2 ? "anisotropic with mipmaps" : g_mip ? "trilinear (mipmaps)" : g_bilinear ? "bilinear" : "nearest");
    if (g_mip == 2)
        ncp_log("  anisotropy %d ([render] anisotropy)", g_aniso);
    ncp_log("  multisampling: %d samples a pixel asked ([render] msaa; 1 = off)", g_msaa);
    if (g_sharp2d || g_hud_edges)
        ncp_log("  2D: %s; HUD %s ([render] sharp_2d, hud)", g_sharp2d ? "sprites and pictures sharp (texels kept as blocks)"
                : "sprites filtered as 3D", g_hud_edges ? "at a wide screen's edges" : "4:3 in the middle");
    if (g_tween && !g_screen) {
        ncp_log("  tween: needs output=screen (our own window); off");
        g_tween = 0;
    } else if (g_tween)
        ncp_log("  tween: pictures in between the game's ticks, at the monitor's rate ([render] tween)");
    if (g_screen)
        ncp_log("  window %s, vsync %d ([render] window, vsync)",
                g_window < 0 ? "desktop (borderless)" : g_window == 0 ? "as the game makes it" : s, g_vsync);
    return 1;
}

static int r11_fail(const char *what, HRESULT hr)
{
    ncp_log("Direct3D 11 drawer: %s failed (0x%08lX); drawer off", what, (unsigned long)hr);
    g_failed = 1;
    return 0;
}

static int r11_target(int w, int h)
{
    D3D11_TEXTURE2D_DESC td;
    HRESULT hr;
    if (rtv) { ID3D11RenderTargetView_Release(rtv); rtv = NULL; }
    if (rt_srv) { ID3D11ShaderResourceView_Release(rt_srv); rt_srv = NULL; }
    if (bg_srv) { ID3D11ShaderResourceView_Release(bg_srv); bg_srv = NULL; }
    if (bg_tex) { ID3D11Texture2D_Release(bg_tex); bg_tex = NULL; }
    if (rt_tex) { ID3D11Texture2D_Release(rt_tex); rt_tex = NULL; }
    if (staging) { ID3D11Texture2D_Release(staging); staging = NULL; }
    if (ms_rtv) { ID3D11RenderTargetView_Release(ms_rtv); ms_rtv = NULL; }
    if (ms_tex) { ID3D11Texture2D_Release(ms_tex); ms_tex = NULL; }
    draw_rtv = NULL;
    ZeroMemory(&td, sizeof td);
    td.Width = (UINT)(w * g_scale); td.Height = (UINT)(h * g_scale);
    td.MipLevels = 1; td.ArraySize = 1; td.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT;
    td.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
    hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &rt_tex);
    if (FAILED(hr)) return r11_fail("the image", hr);
    hr = ID3D11Device_CreateRenderTargetView(dev, (ID3D11Resource *)rt_tex, NULL, &rtv);
    if (FAILED(hr)) return r11_fail("the image view", hr);
    hr = ID3D11Device_CreateShaderResourceView(dev, (ID3D11Resource *)rt_tex, NULL, &rt_srv);
    if (FAILED(hr)) return r11_fail("the image's shader view", hr);
    draw_rtv = rtv;
    g_msaa_got = 1;
    if (g_msaa > 1) {
        /* the most samples up to [render] msaa that the card takes for this format, and no more
           than 512 MB for the multisampled image (scale 8 at 640x480 with 8 samples would be 629) */
        UINT n = (UINT)g_msaa, q = 0;
        double bytes = (double)td.Width * td.Height * 4;
        while (n > 1 && (bytes * n > 512.0 * 1024 * 1024 ||
                         FAILED(ID3D11Device_CheckMultisampleQualityLevels(dev, td.Format, n, &q)) || q == 0))
            n /= 2;
        if (n > 1) {
            D3D11_TEXTURE2D_DESC md = td;
            md.SampleDesc.Count = n; md.SampleDesc.Quality = 0; md.BindFlags = D3D11_BIND_RENDER_TARGET;
            hr = ID3D11Device_CreateTexture2D(dev, &md, NULL, &ms_tex);
            if (SUCCEEDED(hr))
                hr = ID3D11Device_CreateRenderTargetView(dev, (ID3D11Resource *)ms_tex, NULL, &ms_rtv);
            if (SUCCEEDED(hr)) {
                draw_rtv = ms_rtv;
                g_msaa_got = (int)n;
            } else {
                ncp_log("Direct3D 11 drawer: the multisampled image (%u samples) failed (0x%08lX); "
                        "drawing without", n, (unsigned long)hr);
                if (ms_tex) { ID3D11Texture2D_Release(ms_tex); ms_tex = NULL; }
            }
        }
    }
    td.Width = (UINT)w; td.Height = (UINT)h; td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &bg_tex);
    if (SUCCEEDED(hr))
        hr = ID3D11Device_CreateShaderResourceView(dev, (ID3D11Resource *)bg_tex, NULL, &bg_srv);
    if (FAILED(hr)) return r11_fail("the screen-bitmap texture", hr);
    td.Width = (UINT)(w * g_scale); td.Height = (UINT)(h * g_scale);
    td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &staging);
    if (FAILED(hr)) return r11_fail("the read-back image", hr);
    if (g_px)
        HeapFree(GetProcessHeap(), 0, g_px);
    g_px = (DWORD *)HeapAlloc(GetProcessHeap(), 0, (SIZE_T)w * h * 4);
    if (!g_px) return r11_fail("the screen copy", E_OUTOFMEMORY);
    g_w = w; g_h = h; g_rt_scale = g_scale; g_rt_msaa = g_msaa;
    ncp_log("Direct3D 11 drawer: image %dx%d (game %dx%d), %d sample%s a pixel", w * g_scale, h * g_scale, w, h,
            g_msaa_got, g_msaa_got > 1 ? "s" : "");
    return 1;
}

/* compile one entry point of hlsl[]; see NCP_GRAD3 above for the second try */
static pD3DCompile g_compile;
static int g_grad3;
static HRESULT r11_compile(const char *entry, const char *target, ID3DBlob **code)
{
    static const D3D_SHADER_MACRO grad3[] = {{"NCP_GRAD3", "1"}, {NULL, NULL}};
    ID3DBlob *err = NULL;
    HRESULT hr = g_compile(hlsl, sizeof hlsl - 1, "render11", g_grad3 ? grad3 : NULL, NULL, entry, target, 0, 0, code, &err);
    if (FAILED(hr) && !g_grad3) {
        if (err) ID3D10Blob_Release(err);
        err = NULL;
        hr = g_compile(hlsl, sizeof hlsl - 1, "render11", grad3, NULL, entry, target, 0, 0, code, &err);
        if (SUCCEEDED(hr)) {
            g_grad3 = 1;
            ncp_log("Direct3D 11 drawer: the shader compiler wants 3-component gradients for texture arrays "
                    "(Wine's); compiled that way");
        }
    }
    if (FAILED(hr))
        ncp_log("%s: %s", entry, err ? (const char *)ID3D10Blob_GetBufferPointer(err) : "?");
    if (err) ID3D10Blob_Release(err);
    return hr;
}

static int r11_init(void)
{
    static const D3D_FEATURE_LEVEL levels[] = {D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1,
                                                D3D_FEATURE_LEVEL_10_0};
    D3D_FEATURE_LEVEL got;
    PFN_D3D11_CREATE_DEVICE create;
    pD3DCompile compile;
    HMODULE m;
    ID3DBlob *code = NULL;
    D3D11_TEXTURE2D_DESC td;
    D3D11_BUFFER_DESC bd;
    D3D11_BLEND_DESC bl;
    D3D11_RASTERIZER_DESC rd;
    HRESULT hr;
    int i;
    static const D3D11_INPUT_ELEMENT_DESC el[] = {
        {"POSITION", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"COLOR", 0, DXGI_FORMAT_B8G8R8A8_UNORM, 0, 16, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 20, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 1, DXGI_FORMAT_R32G32B32_UINT, 0, 28, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 2, DXGI_FORMAT_R32_UINT, 0, 40, D3D11_INPUT_PER_VERTEX_DATA, 0}};

    m = LoadLibraryA("d3d11.dll");
    create = m ? (PFN_D3D11_CREATE_DEVICE)(void *)GetProcAddress(m, "D3D11CreateDevice") : NULL;
    if (!create) return r11_fail("loading d3d11.dll", 0);
    hr = create(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, D3D11_CREATE_DEVICE_SINGLETHREADED, levels, 3,
                D3D11_SDK_VERSION, &dev, &got, &ctx);
    if (FAILED(hr)) return r11_fail("D3D11CreateDevice", hr);
    m = LoadLibraryA("d3dcompiler_47.dll");
    compile = m ? (pD3DCompile)(void *)GetProcAddress(m, "D3DCompile") : NULL;
    if (!compile) return r11_fail("loading d3dcompiler_47.dll", 0);
    g_compile = compile;

    hr = r11_compile("vs_main", "vs_4_0", &code);
    if (FAILED(hr))
        return r11_fail("compiling the vertex shader", hr);
    hr = ID3D11Device_CreateVertexShader(dev, ID3D10Blob_GetBufferPointer(code), ID3D10Blob_GetBufferSize(code), NULL, &vs);
    if (SUCCEEDED(hr))
        hr = ID3D11Device_CreateInputLayout(dev, el, 5, ID3D10Blob_GetBufferPointer(code), ID3D10Blob_GetBufferSize(code), &layout);
    ID3D10Blob_Release(code);
    if (FAILED(hr)) return r11_fail("the vertex shader", hr);
    hr = r11_compile("ps_main", "ps_4_0", &code);
    if (FAILED(hr))
        return r11_fail("compiling the pixel shader", hr);
    hr = ID3D11Device_CreatePixelShader(dev, ID3D10Blob_GetBufferPointer(code), ID3D10Blob_GetBufferSize(code), NULL, &ps);
    ID3D10Blob_Release(code);
    if (FAILED(hr)) return r11_fail("the pixel shader", hr);
    {
        static const char *names[4] = {"vs_blit", "ps_blit", "ps_over", "ps_sharp"};
        for (i = 0; i < 4; i++) {
            hr = r11_compile(names[i], i ? "ps_4_0" : "vs_4_0", &code);
            if (FAILED(hr))
                return r11_fail("compiling the presenter's shaders", hr);
            if (i == 0)
                hr = ID3D11Device_CreateVertexShader(dev, ID3D10Blob_GetBufferPointer(code), ID3D10Blob_GetBufferSize(code), NULL, &vs_blit);
            else
                hr = ID3D11Device_CreatePixelShader(dev, ID3D10Blob_GetBufferPointer(code), ID3D10Blob_GetBufferSize(code), NULL,
                                                    i == 1 ? &ps_blit : i == 2 ? &ps_over : &ps_sharp);
            ID3D10Blob_Release(code);
            if (FAILED(hr)) return r11_fail("the presenter's shaders", hr);
        }
    }
    {
        D3D11_SAMPLER_DESC sd;
        ZeroMemory(&sd, sizeof sd);
        sd.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
        sd.AddressU = sd.AddressV = sd.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
        sd.MaxLOD = D3D11_FLOAT32_MAX;
        hr = ID3D11Device_CreateSamplerState(dev, &sd, &smp_lin);
        sd.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
        if (SUCCEEDED(hr))
            hr = ID3D11Device_CreateSamplerState(dev, &sd, &smp_pt);
        if (FAILED(hr)) return r11_fail("the samplers", hr);
    }

    if (g_mip) {
        D3D11_SAMPLER_DESC sd;
        int c;
        for (c = 0; c < R11_CLASSES; c++) {
            ZeroMemory(&td, sizeof td);
            td.Width = td.Height = (UINT)g_cls_size[c]; td.MipLevels = (UINT)g_cls_mips[c];
            td.ArraySize = (UINT)g_cls_n[c]; td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
            td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT; td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
            hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &mip_tex[c]);
            if (SUCCEEDED(hr))
                hr = ID3D11Device_CreateShaderResourceView(dev, (ID3D11Resource *)mip_tex[c], NULL, &mip_srv[c]);
            td.Format = DXGI_FORMAT_R8_UNORM;
            if (SUCCEEDED(hr))
                hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &stp_tex[c]);
            if (SUCCEEDED(hr))
                hr = ID3D11Device_CreateShaderResourceView(dev, (ID3D11Resource *)stp_tex[c], NULL, &mip_srv[R11_CLASSES + c]);
            if (FAILED(hr)) return r11_fail("the mipmap cache", hr);
            g_slots[c] = (R11_SLOT *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(R11_SLOT) * (SIZE_T)g_cls_n[c]);
            if (!g_slots[c]) return r11_fail("the mipmap cache's table", E_OUTOFMEMORY);
        }
        g_dec = (BYTE *)HeapAlloc(GetProcessHeap(), 0, 256 * 256 * 5 * 2);
        if (!g_dec) return r11_fail("the decode buffer", E_OUTOFMEMORY);
        ZeroMemory(&sd, sizeof sd);
        sd.Filter = g_mip == 2 ? D3D11_FILTER_ANISOTROPIC : D3D11_FILTER_MIN_MAG_MIP_LINEAR;
        sd.MaxAnisotropy = g_mip == 2 ? (UINT)g_aniso : 1;
        sd.AddressU = sd.AddressV = sd.AddressW = D3D11_TEXTURE_ADDRESS_WRAP;
        sd.MaxLOD = D3D11_FLOAT32_MAX;
        hr = ID3D11Device_CreateSamplerState(dev, &sd, &smp_tex);
        if (FAILED(hr)) return r11_fail("the texture sampler", hr);
        ncp_log("Direct3D 11 drawer: mipmap cache ready: %d + %d + %d tiles of 64, 128, 256 texels",
                g_cls_n[0], g_cls_n[1], g_cls_n[2]);
    }

    ZeroMemory(&td, sizeof td);
    td.Width = 1024; td.Height = 512; td.MipLevels = 1; td.ArraySize = 1; td.Format = DXGI_FORMAT_R16_UINT;
    td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT; td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    hr = ID3D11Device_CreateTexture2D(dev, &td, NULL, &vram_tex);
    if (SUCCEEDED(hr))
        hr = ID3D11Device_CreateShaderResourceView(dev, (ID3D11Resource *)vram_tex, NULL, &vram_srv);
    if (FAILED(hr)) return r11_fail("the video-memory texture", hr);

    ZeroMemory(&bd, sizeof bd);
    bd.ByteWidth = sizeof g_v; bd.Usage = D3D11_USAGE_DYNAMIC; bd.BindFlags = D3D11_BIND_VERTEX_BUFFER;
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    hr = ID3D11Device_CreateBuffer(dev, &bd, NULL, &vb);
    if (FAILED(hr)) return r11_fail("the vertex buffer", hr);
    bd.ByteWidth = 32; bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    hr = ID3D11Device_CreateBuffer(dev, &bd, NULL, &cb);
    if (FAILED(hr)) return r11_fail("the constant buffer", hr);

    for (i = 0; i < BL_COUNT; i++) {
        D3D11_RENDER_TARGET_BLEND_DESC *t = &bl.RenderTarget[0];
        ZeroMemory(&bl, sizeof bl);
        t->BlendEnable = TRUE;
        t->SrcBlend = i == BL_NORMAL ? D3D11_BLEND_SRC_ALPHA : D3D11_BLEND_ONE;
        t->DestBlend = i == BL_NORMAL || i == BL_HALF ? D3D11_BLEND_INV_SRC_ALPHA : D3D11_BLEND_ONE;
        t->BlendOp = i == BL_SUB ? D3D11_BLEND_OP_REV_SUBTRACT : D3D11_BLEND_OP_ADD;
        t->SrcBlendAlpha = D3D11_BLEND_ONE; t->DestBlendAlpha = D3D11_BLEND_ZERO;
        t->BlendOpAlpha = D3D11_BLEND_OP_ADD;
        t->RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
        hr = ID3D11Device_CreateBlendState(dev, &bl, &blend[i]);
        if (FAILED(hr)) return r11_fail("a blend state", hr);
    }
    ZeroMemory(&rd, sizeof rd);
    rd.FillMode = D3D11_FILL_SOLID; rd.CullMode = D3D11_CULL_NONE; rd.DepthClipEnable = FALSE;
    hr = ID3D11Device_CreateRasterizerState(dev, &rd, &rs);
    if (FAILED(hr)) return r11_fail("the rasterizer state", hr);

    ncp_log("Direct3D 11 drawer: device ready (feature level %X); the game's blend settings: "
            "source %lu, destination %lu, alpha texture blend %lu, can add %lu",
            (unsigned)got, *(DWORD *)(ULONG_PTR)0x5B3580, *(DWORD *)(ULONG_PTR)0x5B3584,
            *(DWORD *)(ULONG_PTR)0x5B3550, *(DWORD *)(ULONG_PTR)0x5B3588);
    return 1;
}

/* LoadTPage / LoadClut wrote video memory here (x, y in 16-bit words): the slices that read it are
   decoded again at their next use */
void ncp_r11_vram(long x, long y, long w, long h)
{
    if (!g_rect_cs_ready) {
        static LONG once;
        if (InterlockedExchange(&once, 1) == 0) {
            InitializeCriticalSection(&g_rect_cs);
            InterlockedExchange(&g_rect_cs_ready, 1);
        } else
            while (!g_rect_cs_ready)
                Sleep(0);
    }
    EnterCriticalSection(&g_rect_cs);
    if (g_nrects < R11_RECTS) {
        R11_RECT *q = &g_rects[g_nrects++];
        q->x0 = (WORD)x; q->x1 = (WORD)(x + w); q->y0 = (WORD)y; q->y1 = (WORD)(y + h);
    } else
        g_rects_over = 1;
    LeaveCriticalSection(&g_rect_cs);
}

static int r11_hit(const R11_SLOT *s, const R11_RECT *q)
{
    if (q->y0 < s->py1 && q->y1 > s->py0 && q->x0 < s->px1 && q->x1 > s->px0)
        return 1;
    return s->cx1 > s->cx0 && q->y0 <= s->cy && q->y1 > s->cy && q->x0 < s->cx1 && q->x1 > s->cx0;
}

static void r11_invalidate(void)
{
    R11_RECT q[R11_RECTS];
    int n, over, c, i, j;
    if (!g_rect_cs_ready)
        return;
    EnterCriticalSection(&g_rect_cs);
    n = g_nrects; over = g_rects_over;
    memcpy(q, g_rects, sizeof(R11_RECT) * (size_t)n);
    g_nrects = 0; g_rects_over = 0;
    LeaveCriticalSection(&g_rect_cs);
    if (!n && !over)
        return;
    for (c = 0; c < R11_CLASSES; c++)
        for (i = 0; i < g_cls_n[c]; i++) {
            R11_SLOT *s = &g_slots[c][i];
            if (!s->valid)
                continue;
            for (j = 0; j < n && !over; j++)
                if (r11_hit(s, &q[j]))
                    break;
            if (over || j < n) {
                s->valid = 0;
                g_stale++;
            }
        }
}

/* decode one tile into g_dec (level 0) and make the smaller levels; upload them */
static void r11_fill(int c, int slot, const R11_TILE *t)
{
    int size = g_cls_size[c], lv, u, v, n = size;
    int px = (t->page & 15) * 64, py = ((t->page >> 4) & 1) * 256, depth = (t->page >> 7) & 3;
    int cx = (t->clut & 63) * 16, cy = (t->clut >> 6) & 511;
    BYTE *col = g_dec, *stp = g_dec + 256 * 256 * 4 * 2;   /* each with room for every level */
    BYTE *cp = col, *sp = stp;
    for (v = 0; v < size; v++)
        for (u = 0; u < size; u++) {
            int x = t->u0 + u, y = (py + t->v0 + v) & 511;
            WORD w, k;
            BYTE *o = col + (v * size + u) * 4;
            if (depth == 0) {
                w = ncp_vram[y][(px + (x >> 2)) & 1023];
                k = ncp_vram[cy][(cx + ((w >> ((x & 3) * 4)) & 15)) & 1023];
            } else if (depth == 1) {
                w = ncp_vram[y][(px + (x >> 1)) & 1023];
                k = ncp_vram[cy][(cx + ((w >> ((x & 1) * 8)) & 255)) & 1023];
            } else
                k = ncp_vram[y][(px + x) & 1023];
            o[0] = (BYTE)((k & 31) * 8); o[1] = (BYTE)(((k >> 5) & 31) * 8); o[2] = (BYTE)(((k >> 10) & 31) * 8);
            o[3] = k ? 255 : 0;
            stp[v * size + u] = (k & 0x8000) ? 255 : 0;
        }
    for (lv = 0; lv < g_cls_mips[c]; lv++) {
        UINT sub = (UINT)(lv + slot * g_cls_mips[c]);
        ID3D11DeviceContext_UpdateSubresource(ctx, (ID3D11Resource *)mip_tex[c], sub, NULL, cp, (UINT)n * 4, 0);
        ID3D11DeviceContext_UpdateSubresource(ctx, (ID3D11Resource *)stp_tex[c], sub, NULL, sp, (UINT)n, 0);
        if (n > 1) {
            int h = n / 2, i;
            BYTE *nc = cp + n * n * 4, *ns = sp + n * n;
            for (v = 0; v < h; v++)
                for (u = 0; u < h; u++) {
                    const BYTE *a = cp + ((v * 2) * n + u * 2) * 4, *b = a + n * 4;
                    for (i = 0; i < 4; i++)
                        nc[(v * h + u) * 4 + i] = (BYTE)((a[i] + a[4 + i] + b[i] + b[4 + i] + 2) >> 2);
                    a = sp + (v * 2) * n + u * 2; b = a + n;
                    ns[v * h + u] = (BYTE)((a[0] + a[1] + b[0] + b[1] + 2) >> 2);
                }
            cp = nc; sp = ns; n = h;
        }
    }
    {
        R11_SLOT *s = &g_slots[c][slot];
        int words = depth == 0 ? 64 : depth == 1 ? 128 : 256;
        s->k0 = t->page | (DWORD)t->clut << 16; s->k1 = t->u0 | (DWORD)t->v0 << 8 | (DWORD)t->size << 16;
        s->valid = 1; s->depth = (BYTE)depth;
        s->px0 = (WORD)px; s->px1 = (WORD)(px + words); s->py0 = (WORD)(py + t->v0); s->py1 = (WORD)(py + t->v0 + size);
        s->cx0 = (WORD)cx; s->cx1 = (WORD)(depth == 2 ? cx : cx + (depth == 0 ? 16 : 256)); s->cy = (WORD)cy;
    }
    g_fills++;
}

/* the cache slice for a tile: slice | size class << 16, or 0xFFFFFFFF (drawn the old way) */
static DWORD r11_slice(R11_TILE *t)
{
    DWORD k0 = t->page | (DWORD)t->clut << 16, k1 = t->u0 | (DWORD)t->v0 << 8 | (DWORD)t->size << 16;
    DWORD now = g_frames + 1, best_used = 0xFFFFFFFF;
    int c = t->size == 64 ? 0 : t->size == 128 ? 1 : t->size == 256 ? 2 : -1, i, best = -1;
    R11_SLOT *s;
    if (c < 0)
        return 0xFFFFFFFF;
    if (t->slot > 0 && t->slot <= g_cls_n[c]) {
        s = &g_slots[c][t->slot - 1];
        if (s->k0 == k0 && s->k1 == k1 && s->used) {
            if (!s->valid)
                r11_fill(c, t->slot - 1, t);
            s->used = now;
            return (DWORD)(t->slot - 1) | (DWORD)c << 16;
        }
    }
    for (i = 0; i < g_cls_n[c]; i++) {
        s = &g_slots[c][i];
        if (s->used && s->k0 == k0 && s->k1 == k1) {
            best = i;
            break;
        }
        if (s->used < best_used) {
            best_used = s->used;
            best = i;
        }
    }
    s = &g_slots[c][best];
    if (!(s->used && s->k0 == k0 && s->k1 == k1) || !s->valid) {
        if (s->used == now) {           /* every slice is in use this frame */
            g_full++;
            return 0xFFFFFFFF;
        }
        if (s->used && !(s->k0 == k0 && s->k1 == k1))
            g_evicts++;
        r11_fill(c, best, t);
    }
    s->used = now;
    t->slot = (short)(best + 1);
    return (DWORD)best | (DWORD)c << 16;
}

/* A 2D face (the HUD, menu text and other sprites): the game gives each vertex of one the same
   rhw, about 22.9, and a z just under 0.09 that steps down face by face; 3D faces never came
   above rhw 6 in 32 captures of menus, demos and play (renderer.md 8.9, CONFIRMED) */
static int r11_is_2d(const BYTE *verts, DWORD first, DWORD n)
{
    const float *v0 = (const float *)(verts + first * 0x20);
    DWORD k;
    if (v0[3] < 10.0f)
        return 0;
    for (k = 1; k < n; k++)
        if (((const float *)(verts + (first + k) * 0x20))[3] != v0[3])
            return 0;
    return 1;
}

/* [render] hud=edges on a wide screen (the widescreen patch keeps 2D 4:3 in the middle): the 2D
   faces are grouped (boxes that touch or nearly touch, in the game's order), and a group whose
   middle is in the left or right third of the 4:3 area moves out by the side bar's width, so
   the HUD sits at the screen's edges; groups in the middle third (centred text) stay. Faces
   wider than half the 4:3 area (fades, frames) neither move nor join. Only in play: not paused
   (game_pref word 0 bit 0x40, set by the main loop's pause at 0x426B95, cleared at 0x426C05) and
   current_menu 0x4D0BE8 one of those seen in play: 0, 31-34 (the small in-play boxes, "Weapon
   Upgraded", the combo hints; the number stays after the box closes), 100 and up (actions, such
   as Resume). The title and option menus (other numbers) and the level-end screens stay as drawn */
#define R11_HUD_MAX 512
static float g_hud_dx[R11_HUD_MAX];     /* the shift of the k-th 2D face of the list */

static void r11_hud_groups(const DWORD *faces, DWORD nf, const BYTE *verts, DWORD nv)
{
    static float bx[R11_HUD_MAX][4];
    static int grp[R11_HUD_MAX];
    float w43 = (float)g_h * 4.0f / 3.0f, side = ((float)g_w - w43) / 2.0f, gap = (float)g_h / 80.0f;
    LONG menu = *(volatile LONG *)(ULONG_PTR)0x4D0BE8;
    const DWORD *pref = *(const DWORD *const *)(ULONG_PTR)0x4C00D0;
    int m = 0, a, b, changed;
    DWORD i, k;
    for (i = 0; i < R11_HUD_MAX; i++)
        g_hud_dx[i] = 0;
    if (!g_hud_edges || side < 1.0f || !pref || (pref[0] & 0x40) ||
        !(menu == 0 || menu >= 100 || (menu >= 31 && menu <= 34)))
        return;
    for (i = 0; i < nf && m < R11_HUD_MAX; i++) {
        const DWORD *f = faces + i * 5;
        DWORD n = f[3], first = f[4];
        if (n < 3 || first + n > nv || !r11_is_2d(verts, first, n))
            continue;
        bx[m][0] = bx[m][1] = 1e9f; bx[m][2] = bx[m][3] = -1e9f;
        for (k = 0; k < n; k++) {
            const float *v = (const float *)(verts + (first + k) * 0x20);
            if (v[0] < bx[m][0]) bx[m][0] = v[0];
            if (v[1] < bx[m][1]) bx[m][1] = v[1];
            if (v[0] > bx[m][2]) bx[m][2] = v[0];
            if (v[1] > bx[m][3]) bx[m][3] = v[1];
        }
        grp[m] = bx[m][2] - bx[m][0] > w43 / 2 ? -1 : m;
        m++;
    }
    do {                                /* groups: join boxes closer than gap, until none change */
        changed = 0;
        for (a = 0; a < m; a++) {
            if (grp[a] < 0) continue;
            for (b = a + 1; b < m; b++) {
                if (grp[b] < 0 || grp[a] == grp[b]) continue;
                if (bx[a][0] - gap <= bx[b][2] && bx[b][0] - gap <= bx[a][2] &&
                    bx[a][1] - gap <= bx[b][3] && bx[b][1] - gap <= bx[a][3]) {
                    int from = grp[b], to = grp[a], c;
                    if (from < to) { int t = from; from = to; to = t; }
                    for (c = 0; c < m; c++)
                        if (grp[c] == from) grp[c] = to;
                    changed = 1;
                }
            }
        }
    } while (changed);
    for (a = 0; a < m; a++) {
        float x0 = 1e9f, x1 = -1e9f, mid, dx;
        if (grp[a] != a) continue;      /* once per group, at its first face */
        for (b = 0; b < m; b++)
            if (grp[b] == a) {
                if (bx[b][0] < x0) x0 = bx[b][0];
                if (bx[b][2] > x1) x1 = bx[b][2];
            }
        mid = ((x0 + x1) / 2 - side) / w43;
        dx = mid < 1.0f / 3 ? -side : mid > 2.0f / 3 ? side : 0;
        if (dx == 0) continue;
        for (b = 0; b < m; b++)
            if (grp[b] == a) {
                g_hud_dx[b] = dx;               /* by the 2D faces' own order */
                g_hud_moved++;
            }
    }
}

/* the faces of one list into triangles and draws */
static void r11_faces(const DWORD *faces, DWORD nf, const BYTE *verts, DWORD nv, UINT *vn, UINT *dn)
{
    DWORD i, n2 = 0;
    r11_hud_groups(faces, nf, verts, nv);
    for (i = 0; i < nf; i++) {
        const DWORD *f = faces + i * 5;
        DWORD h = f[0], flags = f[1], n = f[3], first = f[4], k, pass;
        R11_TILE *t = NULL;
        DWORD t3 = 0xFFFFFFFF;
        int flat;
        float dx;
        DWORD abr = flags & 0x2 ? 0 : flags & 0x4 ? 1 : flags & 0x8 ? 2 : 3;
        int semi = g_ps1 && (flags & 0x1E) != 0;
        if (n < 3 || first + n > nv)
            continue;
        flat = r11_is_2d(verts, first, n);
        g_n2d += flat;
        dx = flat && n2 < R11_HUD_MAX ? g_hud_dx[n2] : 0;
        n2 += flat;
        if (h != 0 && h != 0xFFFFFFFF) {
            if (h < R11_TILES && g_tile[h].set)
                t = &g_tile[h];
            else
                g_missing++;
        }
        if (t && g_mip && !(flat && g_sharp2d))   /* sharp 2D: the exact texels, not the mipmaps */
            t3 = r11_slice(t);
        for (pass = semi ? 1 : 0; pass <= (DWORD)(semi ? 2 : 0); pass++) {
            UINT bl, start = *vn;
            DWORD t0 = 0, t1 = 0, t2;
            if (pass == 0)
                bl = (flags & 0x3E) && (flags & 0x14) ? BL_ADD : BL_NORMAL;
            else if (pass == 1)
                bl = BL_NORMAL;
            else
                bl = abr == 0 ? BL_HALF : abr == 2 ? BL_SUB : BL_ADD;
            if (*vn + (n - 2) * 3 > R11_VMAX)
                return;
            if (t) {
                t0 = t->page | (DWORD)t->clut << 16;
                t1 = t->u0 | (DWORD)t->v0 << 8 | (DWORD)t->size << 16;
            }
            t2 = (t ? (DWORD)(t->mode + 2) & 0xFF : 0) | (flags & 0xFF) << 8 | pass << 16 | abr << 18 |
                 (DWORD)flat << 20;
            for (k = 1; k + 1 < n; k++) {
                DWORD idx[3], j;
                idx[0] = first; idx[1] = first + k; idx[2] = first + k + 1;
                for (j = 0; j < 3; j++) {
                    const float *s = (const float *)(verts + idx[j] * 0x20);
                    R11_VERT *d = &g_v[*vn];
                    g_vsrc[(*vn)++] = idx[j];
                    d->x = s[0] + dx; d->y = s[1]; d->z = s[2]; d->rhw = s[3];
                    d->color = (flags & 0x40) ? ((const DWORD *)s)[4] : ((const DWORD *)(verts + first * 0x20))[4];
                    d->u = s[6]; d->v = s[7];
                    d->t0 = t0; d->t1 = t1; d->t2 = t2; d->t3 = t3;
                }
            }
            if (*dn > 0 && g_d[*dn - 1].blend == bl && g_d[*dn - 1].start + g_d[*dn - 1].count == start)
                g_d[*dn - 1].count += *vn - start;
            else if (*dn < R11_DMAX) {
                g_d[*dn].start = start; g_d[*dn].count = *vn - start; g_d[*dn].blend = bl;
                (*dn)++;
            }
        }
    }
}

/* The game's screen bitmap (_BMAP: +0 bytes per row, +4 width, +8 height, +0xC pixels while
   locked, +0x1C bits per pixel, +0x2C format: 4 / 8 = 5-5-5, 0x10 = 5-6-5; LSI_GetFormatInfo).
   LS_LockBmap 0x456300 / LS_UnlockBmap 0x456370 take it in ecx. */
static int bb_format(const BYTE *bmap)
{
    int f = ((const int *)bmap)[11];
    if (((const int *)bmap)[7] != 16)
        return 0;
    return f == 4 || f == 8 ? 555 : f == 0x10 ? 565 : 0;
}

static void bb_read(const BYTE *pix, int pitch, int fmt)
{
    int x, y;
    for (y = 0; y < g_h; y++) {
        const WORD *s = (const WORD *)(pix + (size_t)y * pitch);
        DWORD *d = g_px + (size_t)y * g_w;
        for (x = 0; x < g_w; x++) {
            DWORD c = s[x], r, g, b;
            if (fmt == 565) {
                r = (c >> 11) & 31; g = (c >> 5) & 63; b = c & 31;
                g = g << 2 | g >> 4;
            } else {
                r = (c >> 10) & 31; g = (c >> 5) & 31; b = c & 31;
                g = g << 3 | g >> 2;
            }
            r = r << 3 | r >> 2; b = b << 3 | b >> 2;
            d[x] = 0xFF000000 | r << 16 | g << 8 | b;
        }
    }
}

static void bb_write(BYTE *pix, int pitch, int fmt, const BYTE *src, UINT src_pitch)
{
    int x, y;
    for (y = 0; y < g_h; y++) {
        const BYTE *s = src + (size_t)y * src_pitch;
        WORD *d = (WORD *)(pix + (size_t)y * pitch);
        for (x = 0; x < g_w; x++, s += 4) {
            DWORD b = s[0], g = s[1], r = s[2];
            d[x] = fmt == 565 ? (WORD)((r >> 3) << 11 | (g >> 2) << 5 | b >> 3)
                              : (WORD)((r >> 3) << 10 | (g >> 3) << 5 | b >> 3);
        }
    }
}

/* returns 1 when it put the frame on screen itself (the game's D3D_DrawFaceList is then skipped) */
static int r11_frame(void);
/* the drawing pipeline as ncp_r11_frame sets it (also for the in-between pictures) */
static void r11_bind(void)
{
    D3D11_VIEWPORT vp;
    UINT stride = sizeof(R11_VERT), offset = 0;
    vp.TopLeftX = 0; vp.TopLeftY = 0; vp.Width = (float)(g_w * g_rt_scale); vp.Height = (float)(g_h * g_rt_scale);
    vp.MinDepth = 0; vp.MaxDepth = 1;
    ID3D11DeviceContext_OMSetRenderTargets(ctx, 1, &draw_rtv, NULL);
    ID3D11DeviceContext_RSSetViewports(ctx, 1, &vp);
    ID3D11DeviceContext_RSSetState(ctx, rs);
    ID3D11DeviceContext_IASetInputLayout(ctx, layout);
    ID3D11DeviceContext_IASetPrimitiveTopology(ctx, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D11DeviceContext_IASetVertexBuffers(ctx, 0, 1, &vb, &stride, &offset);
    ID3D11DeviceContext_VSSetShader(ctx, vs, NULL, 0);
    ID3D11DeviceContext_VSSetConstantBuffers(ctx, 0, 1, &cb);
    ID3D11DeviceContext_PSSetShader(ctx, ps, NULL, 0);
    ID3D11DeviceContext_PSSetConstantBuffers(ctx, 0, 1, &cb);
    ID3D11DeviceContext_PSSetShaderResources(ctx, 0, 1, &vram_srv);
    if (g_mip) {
        ID3D11DeviceContext_PSSetShaderResources(ctx, 2, R11_CLASSES * 2, mip_srv);
        ID3D11DeviceContext_PSSetSamplers(ctx, 1, 1, &smp_tex);
    }
}

/* upload vn vertices into the ring; g_vbase is where they start.
   The vertex buffer as a ring: each frame writes after the last one without disturbing what
   the GPU may still be reading (NO_OVERWRITE), and starts from the front only when the ring
   is full (DISCARD). Discarding all 5.6 MB every frame made the driver find a fresh buffer
   each time: the drawer's longest waits */
static void r11_upload(const R11_VERT *src, UINT vn)
{
    D3D11_MAPPED_SUBRESOURCE map;
    {
        LONGLONG tv = r11_now();
        D3D11_MAP how = D3D11_MAP_WRITE_NO_OVERWRITE;
        if (g_vb_fresh) {
            how = D3D11_MAP_WRITE_DISCARD;  /* the first write: a buffer starts with a discard */
            g_vb_fresh = 0;
        } else if (g_vpos + vn > R11_VMAX) {
            /* back to the front: the frames that used it were drawn a whole lap ago (dozens of
               frames); an event query at each lap's end makes sure the GPU is past them, so no
               discard is needed (a discard of the whole buffer took 5-9 ms, run "r11 u") */
            if (g_lap) {
                while (ID3D11DeviceContext_GetData(ctx, (ID3D11Asynchronous *)g_lap, NULL, 0, 0) == S_FALSE)
                    SwitchToThread();
            } else {
                D3D11_QUERY_DESC qd;
                qd.Query = D3D11_QUERY_EVENT; qd.MiscFlags = 0;
                if (FAILED(ID3D11Device_CreateQuery(dev, &qd, &g_lap)))
                    how = D3D11_MAP_WRITE_DISCARD;
            }
            g_vpos = 0;
        }
        g_vbase = g_vpos;
        if (vn && SUCCEEDED(ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)vb, 0, how, 0, &map))) {
            memcpy((BYTE *)map.pData + (size_t)g_vbase * sizeof(R11_VERT), src, vn * sizeof(R11_VERT));
            ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)vb, 0);
            g_vpos += vn;
        }
        if (g_lap && g_vpos + 16384 * 3 > R11_VMAX)  /* likely the lap's last frame: mark it */
            ID3D11DeviceContext_End(ctx, (ID3D11Asynchronous *)g_lap);
        ncp_r11_time(TM_VB, tv);
    }
}

static void r11_blit(ID3D11RenderTargetView *to, float x, float y, float w, float h,
                     ID3D11PixelShader *shader, ID3D11ShaderResourceView *from, ID3D11SamplerState *smp);
static int r11_tween_draw(float a);

int ncp_r11_frame(void)
{
    LONGLONG t0 = r11_now();
    int r = r11_frame();
    if (r)
        ncp_r11_time(TM_DRAW, t0);
    return r;
}

static int r11_frame(void)
{
    const BYTE *bmap = *(const BYTE **)(ULONG_PTR)0x5B3458;
    const BYTE *verts = (const BYTE *)(ULONG_PTR)0x6CEF98;
    DWORD nv = *(DWORD *)(ULONG_PTR)0x772F98, nf = *(DWORD *)(ULONG_PTR)0x772F9C;
    DWORD nt = *(DWORD *)(ULONG_PTR)0x772FA0;
    UINT vn = 0, dn = 0, i;
    D3D11_MAPPED_SUBRESOURCE map;
    float zero[4] = {0, 0, 0, 1}, k[8];
    int w, h;

    BYTE *pix = NULL;
    int fmt = 0;
    LONGLONG tq;

    if (!g_on || g_failed || !bmap)
        return 0;
    if (!dev && !r11_init())
        return 0;
    w = ((const int *)bmap)[1]; h = ((const int *)bmap)[2];
    if (w <= 0 || h <= 0 || w > 4096 || h > 4096)
        return 0;
    if ((w != g_w || h != g_h || g_scale != g_rt_scale || g_msaa != g_rt_msaa) && !r11_target(w, h))
        return 0;
    if (g_screen && !sc && g_frames > 0)
        return 0;                       /* the presenter is not up (yet): the game draws */
    if (g_backbuffer) {
        fmt = bb_format(bmap);
        if (!fmt) {
            if (!g_bb_warned++)
                ncp_log("Direct3D 11 drawer: screen format %d, %d bits not handled; the game draws",
                        ((const int *)bmap)[11], ((const int *)bmap)[7]);
            return 0;
        }
        if (!((int(__fastcall *)(const BYTE *))(ULONG_PTR)0x456300)(bmap))       /* LS_LockBmap */
            return 0;
        pix = *(BYTE **)(bmap + 0xC);
        if (!pix) {
            ((int(__fastcall *)(const BYTE *))(ULONG_PTR)0x456370)(bmap);
            return 0;
        }
        bb_read(pix, ((const int *)bmap)[0], fmt);
        ID3D11DeviceContext_UpdateSubresource(ctx, (ID3D11Resource *)rt_tex, 0, NULL, g_px, (UINT)w * 4, 0);
    }
    tq = r11_now();
    if (InterlockedExchange(&ncp_vram_dirty, 0))
        ID3D11DeviceContext_UpdateSubresource(ctx, (ID3D11Resource *)vram_tex, 0, NULL, ncp_vram, 2048, 0);
    ncp_r11_time(TM_VRAM, tq);
    tq = r11_now();

    if (g_mip)
        r11_invalidate();
    if (nv > 16384) nv = 16384;
    r11_faces((const DWORD *)(ULONG_PTR)0x74EF98, nf, verts, nv, &vn, &dn);
    r11_faces((const DWORD *)(ULONG_PTR)0x76CF98, nt, verts, nv, &vn, &dn);
    ncp_r11_time(TM_FACES, tq);
    tq = r11_now();

    k[0] = 2.0f / (float)w; k[1] = 2.0f / (float)h; k[2] = k[3] = 0;
    ((UINT *)k)[4] = (UINT)g_bilinear; ((UINT *)k)[5] = (UINT)g_ps1; ((UINT *)k)[6] = (UINT)g_mip; ((UINT *)k)[7] = (UINT)g_sharp2d;
    if (SUCCEEDED(ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)cb, 0, D3D11_MAP_WRITE_DISCARD, 0, &map))) {
        memcpy(map.pData, k, sizeof k);
        ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)cb, 0);
    }
    r11_upload(g_v, vn);
    g_vn_frame = vn;

    if (!g_backbuffer)
        ID3D11DeviceContext_ClearRenderTargetView(ctx, draw_rtv, zero);
    else if (ms_rtv)                    /* the game's screen under our faces, into every sample */
        r11_blit(ms_rtv, 0, 0, (float)w, (float)h, ps_blit, rt_srv, smp_pt);
    r11_bind();
    for (i = 0; i < dn; i++) {
        ID3D11DeviceContext_OMSetBlendState(ctx, blend[g_d[i].blend], NULL, 0xFFFFFFFF);
        ID3D11DeviceContext_Draw(ctx, g_d[i].count, g_vbase + g_d[i].start);
    }
    if (ms_tex)
        ID3D11DeviceContext_ResolveSubresource(ctx, (ID3D11Resource *)rt_tex, 0, (ID3D11Resource *)ms_tex, 0,
                                               DXGI_FORMAT_B8G8R8A8_UNORM);
    g_dn = dn;
    ncp_r11_time(TM_SUBMIT, tq);
    if (++g_frames == 1 || g_frames % 1800 == 0)
        ncp_log("Direct3D 11 drawer: frame %lu, %u vertices, %u draws; handles without a tile so far %lu, "
                "handles too large %lu; 2D faces so far %lu, moved to the edges %lu", g_frames, vn, dn, g_missing,
                g_big_handle, g_n2d, g_hud_moved);
    if (g_mip && (g_frames == 1 || g_frames % 1800 == 0))
        ncp_log("Direct3D 11 drawer: mipmap cache: %lu tiles decoded, %lu pushed out, %lu made stale by loads, "
                "%lu faces drawn the old way (cache full)", g_fills, g_evicts, g_stale, g_full);
    if (g_backbuffer) {
        ID3D11DeviceContext_CopyResource(ctx, (ID3D11Resource *)staging, (ID3D11Resource *)rt_tex);
        if (SUCCEEDED(ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)staging, 0, D3D11_MAP_READ, 0, &map))) {
            bb_write(pix, ((const int *)bmap)[0], fmt, (const BYTE *)map.pData, map.RowPitch);
            ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)staging, 0);
        }
        ((int(__fastcall *)(const BYTE *))(ULONG_PTR)0x456370)(bmap);               /* LS_UnlockBmap */
        return 1;
    }
    if (g_screen) {
        g_drew = 1;
        return 1;
    }
    return 0;
}

/* our image as a 32-bit TGA (top-left origin) */
/* draw this frame again, with the mipmap cache on or off (the pipeline is still set up from
   ncp_r11_frame): render_capture saves both, for a comparison on the very same frame */
static void r11_redraw(UINT mip, int ms)
{
    ID3D11RenderTargetView *to = ms ? draw_rtv : rtv;
    D3D11_MAPPED_SUBRESOURCE map;
    float zero[4] = {0, 0, 0, 1}, k[8];
    UINT i;
    k[0] = 2.0f / (float)g_w; k[1] = 2.0f / (float)g_h; k[2] = k[3] = 0;
    ((UINT *)k)[4] = (UINT)g_bilinear; ((UINT *)k)[5] = (UINT)g_ps1; ((UINT *)k)[6] = mip; ((UINT *)k)[7] = (UINT)g_sharp2d;
    if (SUCCEEDED(ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)cb, 0, D3D11_MAP_WRITE_DISCARD, 0, &map))) {
        memcpy(map.pData, k, sizeof k);
        ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)cb, 0);
    }
    ID3D11DeviceContext_OMSetRenderTargets(ctx, 1, &to, NULL);
    ID3D11DeviceContext_ClearRenderTargetView(ctx, to, zero);
    for (i = 0; i < g_dn; i++) {
        ID3D11DeviceContext_OMSetBlendState(ctx, blend[g_d[i].blend], NULL, 0xFFFFFFFF);
        ID3D11DeviceContext_Draw(ctx, g_d[i].count, g_vbase + g_d[i].start);
    }
    if (ms && ms_tex)
        ID3D11DeviceContext_ResolveSubresource(ctx, (ID3D11Resource *)rt_tex, 0, (ID3D11Resource *)ms_tex, 0,
                                               DXGI_FORMAT_B8G8R8A8_UNORM);
}

static int r11_save_one(const char *path);

/* R11Cnnnn.TGA; with the mipmap cache on also R11Bnnnn.TGA, the same frame filtered the old way
   (bilinear, no mipmaps); with multisampling on also R11Annnn.TGA, the same frame drawn with one
   sample a pixel */
int ncp_r11_save(const char *path)
{
    char alt[MAX_PATH], *at;
    int ok = r11_save_one(path);
    if (ok && g_tween && !g_backbuffer) {
        /* [render] tween: this frame drawn at last tick's positions (alpha 0), R11Tnnnn.TGA: with
           capture_every=1 it can be compared with the previous frame's R11C */
        char tw[MAX_PATH], *c;
        lstrcpynA(tw, path, MAX_PATH);
        c = strrchr(tw, '\\');
        c = c ? c + 1 : tw;
        if (c[0] == 'R' && c[3] == 'C' && r11_tween_draw(0)) {
            c[3] = 'T';
            r11_save_one(tw);
            r11_redraw((UINT)g_mip, 1);
        }
    }
    if (!ok || g_backbuffer || (!g_mip && !ms_tex))
        return ok;
    lstrcpynA(alt, path, MAX_PATH);
    at = strrchr(alt, '\\');
    at = at ? at + 1 : alt;
    if (at[0] == 'R' && at[1] == '1' && at[2] == '1' && at[3] == 'C') {
        if (g_mip) {
            at[3] = 'B';
            r11_redraw(0, 1);
            r11_save_one(alt);
        }
        if (ms_tex) {
            at[3] = 'A';
            r11_redraw((UINT)g_mip, 0);
            r11_save_one(alt);
        }
        r11_redraw((UINT)g_mip, 1);
    }
    return ok;
}

static int r11_save_one(const char *path)
{
    D3D11_MAPPED_SUBRESOURCE map;
    BYTE hdr[18];
    HANDLE f;
    DWORD wr;
    int y, ok = 0, w = g_w * g_scale, h = g_h * g_scale;
    if (!dev || !rt_tex || g_failed)
        return 0;
    ID3D11DeviceContext_CopyResource(ctx, (ID3D11Resource *)staging, (ID3D11Resource *)rt_tex);
    if (FAILED(ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)staging, 0, D3D11_MAP_READ, 0, &map)))
        return 0;
    f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f != INVALID_HANDLE_VALUE) {
        ZeroMemory(hdr, sizeof hdr);
        hdr[2] = 2; hdr[12] = (BYTE)w; hdr[13] = (BYTE)(w >> 8); hdr[14] = (BYTE)h; hdr[15] = (BYTE)(h >> 8);
        hdr[16] = 32; hdr[17] = 0x28;
        WriteFile(f, hdr, sizeof hdr, &wr, NULL);
        for (y = 0; y < h; y++)
            WriteFile(f, (const BYTE *)map.pData + (size_t)y * map.RowPitch, (DWORD)w * 4, &wr, NULL);
        CloseHandle(f);
        ok = 1;
    }
    ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)staging, 0);
    return ok;
}

/* ---- the presenter ([render] output=screen) ---- */

static LRESULT CALLBACK r11_child_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    if (msg == WM_NCHITTEST)
        return HTTRANSPARENT;           /* the mouse goes to the game window underneath */
    return DefWindowProcA(hwnd, msg, wp, lp);
}

static BOOL CALLBACK r11_list_child(HWND hwnd, LPARAM lp)
{
    char cls[64];
    RECT rc;
    (void)lp;
    GetClassNameA(hwnd, cls, sizeof cls);
    GetWindowRect(hwnd, &rc);
    ncp_log("  child window %p \"%s\" %ldx%ld%s%s", (void *)hwnd, cls, rc.right - rc.left, rc.bottom - rc.top,
            IsWindowVisible(hwnd) ? ", visible" : "", hwnd == g_child ? " (ours)" : "");
    return TRUE;
}

/* diagnostics: what the game's process is told about the monitor, what DXGI says, the children */
static void r11_diag(HWND p)
{
    MONITORINFO mi;
    IDXGIDevice *dd = NULL;
    IDXGIAdapter *ad = NULL;
    IDXGIOutput *out = NULL;
    DXGI_OUTPUT_DESC od;
    UINT i;
    mi.cbSize = sizeof mi;
    if (GetMonitorInfoA(MonitorFromWindow(p, MONITOR_DEFAULTTONEAREST), &mi))
        ncp_log("Direct3D 11 drawer: GetMonitorInfo says monitor %ldx%ld, work area %ldx%ld; GetSystemMetrics %dx%d",
                mi.rcMonitor.right - mi.rcMonitor.left, mi.rcMonitor.bottom - mi.rcMonitor.top,
                mi.rcWork.right - mi.rcWork.left, mi.rcWork.bottom - mi.rcWork.top,
                GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
    if (SUCCEEDED(ID3D11Device_QueryInterface(dev, &IID_IDXGIDevice, (void **)&dd)) &&
        SUCCEEDED(IDXGIDevice_GetAdapter(dd, &ad)))
        for (i = 0; SUCCEEDED(IDXGIAdapter_EnumOutputs(ad, i, &out)); i++) {
            if (SUCCEEDED(IDXGIOutput_GetDesc(out, &od)))
                ncp_log("Direct3D 11 drawer: DXGI output %u: %ld,%ld %ldx%ld", i, od.DesktopCoordinates.left,
                        od.DesktopCoordinates.top, od.DesktopCoordinates.right - od.DesktopCoordinates.left,
                        od.DesktopCoordinates.bottom - od.DesktopCoordinates.top);
            IDXGIOutput_Release(out);
        }
    if (ad) IDXGIAdapter_Release(ad);
    if (dd) IDXGIDevice_Release(dd);
    ncp_log("Direct3D 11 drawer: the game window's children, top first:");
    EnumChildWindows(p, r11_list_child, 0);
}

/* the game window ([0x944E70], made by LSYS; sized by LS_SetWindowMode 0x459D50) to the size
   [render] window asks for; at most 20 times, so we never fight another program over it */
static void r11_size_window(HWND p, int gw, int gh)
{
    MONITORINFO mi;
    RECT cr, want;
    LONG st = GetWindowLongA(p, GWL_STYLE), ex = GetWindowLongA(p, GWL_EXSTYLE);
    int cw, ch, mw, mh, x, y;

    if (g_window == 0 || g_resizes >= 20 || IsIconic(p))
        return;
    mi.cbSize = sizeof mi;
    if (!GetMonitorInfoA(MonitorFromWindow(p, MONITOR_DEFAULTTONEAREST), &mi))
        return;
    GetClientRect(p, &cr);
    if (g_window < 0) {
        mw = mi.rcMonitor.right - mi.rcMonitor.left; mh = mi.rcMonitor.bottom - mi.rcMonitor.top;
        if (!(st & (WS_CAPTION | WS_THICKFRAME)) && cr.right == mw && cr.bottom == mh)
            return;
        SetWindowLongA(p, GWL_STYLE, (st & ~(WS_CAPTION | WS_THICKFRAME)) | WS_POPUP);
        SetWindowPos(p, NULL, mi.rcMonitor.left, mi.rcMonitor.top, mw, mh,
                     SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
        g_resizes++;
        ncp_log("Direct3D 11 drawer: game window made borderless, %dx%d (the whole monitor)", mw, mh);
        return;
    }
    mw = mi.rcWork.right - mi.rcWork.left; mh = mi.rcWork.bottom - mi.rcWork.top;
    cw = gw * g_window; ch = gh * g_window;
    want.left = 0; want.top = 0; want.right = cw; want.bottom = ch;
    AdjustWindowRectEx(&want, (DWORD)st, FALSE, (DWORD)ex);
    while ((want.right - want.left > mw || want.bottom - want.top > mh) && cw > gw) {
        cw = cw * 9 / 10; ch = cw * gh / gw;     /* larger than the screen: shrink, aspect kept */
        want.left = 0; want.top = 0; want.right = cw; want.bottom = ch;
        AdjustWindowRectEx(&want, (DWORD)st, FALSE, (DWORD)ex);
    }
    if (cr.right == cw && cr.bottom == ch)
        return;
    x = mi.rcWork.left + (mw - (want.right - want.left)) / 2;
    y = mi.rcWork.top + (mh - (want.bottom - want.top)) / 2;
    if (x < mi.rcWork.left) x = mi.rcWork.left;
    if (y < mi.rcWork.top) y = mi.rcWork.top;
    SetWindowPos(p, NULL, x, y, want.right - want.left, want.bottom - want.top, SWP_NOZORDER | SWP_NOACTIVATE);
    g_resizes++;
    ncp_log("Direct3D 11 drawer: game window set to %dx%d inside (game %dx%d)", cw, ch, gw, gh);
}

static int r11_sc_view(void)
{
    ID3D11Texture2D *bb = NULL;
    HRESULT hr = IDXGISwapChain_GetBuffer(sc, 0, &IID_ID3D11Texture2D, (void **)&bb);
    if (FAILED(hr)) return r11_fail("the swap chain's buffer", hr);
    hr = ID3D11Device_CreateRenderTargetView(dev, (ID3D11Resource *)bb, NULL, &sc_rtv);
    ID3D11Texture2D_Release(bb);
    if (FAILED(hr)) return r11_fail("the swap chain's view", hr);
    return 1;
}

static int r11_presenter(HWND p, int cw, int ch)
{
    WNDCLASSA wc;
    IDXGIDevice *dd = NULL;
    IDXGIAdapter *ad = NULL;
    IDXGIFactory *fa = NULL;
    DXGI_SWAP_CHAIN_DESC d;
    HRESULT hr;

    ZeroMemory(&d, sizeof d);
    ZeroMemory(&wc, sizeof wc);
    wc.lpfnWndProc = r11_child_proc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "NCPortD3D11";
    wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
    RegisterClassA(&wc);
    g_child = CreateWindowExA(0, "NCPortD3D11", "", WS_CHILD | WS_VISIBLE | WS_DISABLED | WS_CLIPSIBLINGS,
                              0, 0, cw, ch, p, NULL, wc.hInstance, NULL);
    if (!g_child) return r11_fail("our window", (HRESULT)GetLastError());
    hr = ID3D11Device_QueryInterface(dev, &IID_IDXGIDevice, (void **)&dd);
    if (SUCCEEDED(hr)) hr = IDXGIDevice_GetAdapter(dd, &ad);
    if (SUCCEEDED(hr)) hr = IDXGIAdapter_GetParent(ad, &IID_IDXGIFactory, (void **)&fa);
    if (SUCCEEDED(hr)) {
        ZeroMemory(&d, sizeof d);
        d.BufferDesc.Width = (UINT)cw; d.BufferDesc.Height = (UINT)ch;
        d.BufferDesc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        d.SampleDesc.Count = 1; d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; d.BufferCount = 2;
        d.OutputWindow = g_child; d.Windowed = TRUE;
        /* the flip model: our window gets a surface of its own, composed over dgVoodoo2's (a
           child window has none with the older blit model: it draws into the parent's surface,
           which dgVoodoo2's own flip-model swap chain covers) */
        d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
        hr = IDXGIFactory_CreateSwapChain(fa, (IUnknown *)dev, &d, &sc);
        if (FAILED(hr)) {
            d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;      /* Windows 8 */
            hr = IDXGIFactory_CreateSwapChain(fa, (IUnknown *)dev, &d, &sc);
        }
        if (FAILED(hr)) {
            d.SwapEffect = DXGI_SWAP_EFFECT_DISCARD; d.BufferCount = 1;
            hr = IDXGIFactory_CreateSwapChain(fa, (IUnknown *)dev, &d, &sc);
        }
        if (SUCCEEDED(hr))
            IDXGIFactory_MakeWindowAssociation(fa, g_child, DXGI_MWA_NO_WINDOW_CHANGES | DXGI_MWA_NO_ALT_ENTER);
    }
    if (SUCCEEDED(hr) && g_tween) {
        /* the pictures in between: one waiting picture at most, so that each Present waits for
           a refresh; and the monitor's refresh rate */
        IDXGIDevice1 *d1 = NULL;
        MONITORINFOEXA mi;
        DEVMODEA dm;
        LARGE_INTEGER f;
        DWORD hz = 60;
        if (SUCCEEDED(ID3D11Device_QueryInterface(dev, &IID_IDXGIDevice1, (void **)&d1))) {
            IDXGIDevice1_SetMaximumFrameLatency(d1, 1);
            IDXGIDevice1_Release(d1);
        }
        ZeroMemory(&mi, sizeof mi); mi.cbSize = sizeof mi;
        ZeroMemory(&dm, sizeof dm); dm.dmSize = sizeof dm;
        if (GetMonitorInfoA(MonitorFromWindow(p, MONITOR_DEFAULTTONEAREST), (MONITORINFO *)&mi) &&
            EnumDisplaySettingsA(mi.szDevice, ENUM_CURRENT_SETTINGS, &dm) && dm.dmDisplayFrequency > 1)
            hz = dm.dmDisplayFrequency;
        QueryPerformanceFrequency(&f);
        g_refresh_qpc = f.QuadPart / hz;
        g_tick_qpc = f.QuadPart / 30;
        ncp_log("Direct3D 11 drawer: tween: the monitor refreshes %lu times a second: %lu pictures a tick of 1/30 s",
                hz, (unsigned long)((hz + 29) / 30));
    }
    if (fa) IDXGIFactory_Release(fa);
    if (ad) IDXGIAdapter_Release(ad);
    if (dd) IDXGIDevice_Release(dd);
    if (FAILED(hr)) {
        DestroyWindow(g_child);
        g_child = NULL;
        return r11_fail("the swap chain", hr);
    }
    g_sc_w = cw; g_sc_h = ch;
    ncp_log("Direct3D 11 drawer: our window and swap chain up, %dx%d, %s model", cw, ch,
            d.SwapEffect == DXGI_SWAP_EFFECT_DISCARD ? "blit" : "flip");
    r11_diag(p);
    return r11_sc_view();
}

/* the game's screen bitmap into bg_tex (sized as our image's game size) */
static int r11_read_screen(const BYTE *bmap)
{
    int fmt = bb_format(bmap);
    BYTE *pix;
    if (!fmt || !((int(__fastcall *)(const BYTE *))(ULONG_PTR)0x456300)(bmap))
        return 0;
    pix = *(BYTE **)(bmap + 0xC);
    if (pix) {
        bb_read(pix, ((const int *)bmap)[0], fmt);
        ID3D11DeviceContext_UpdateSubresource(ctx, (ID3D11Resource *)bg_tex, 0, NULL, g_px, (UINT)g_w * 4, 0);
    }
    ((int(__fastcall *)(const BYTE *))(ULONG_PTR)0x456370)(bmap);
    return pix != NULL;
}

static void r11_blit(ID3D11RenderTargetView *to, float x, float y, float w, float h,
                     ID3D11PixelShader *shader, ID3D11ShaderResourceView *from, ID3D11SamplerState *smp)
{
    D3D11_VIEWPORT vp;
    ID3D11ShaderResourceView *none = NULL;
    vp.TopLeftX = x; vp.TopLeftY = y; vp.Width = w; vp.Height = h; vp.MinDepth = 0; vp.MaxDepth = 1;
    ID3D11DeviceContext_OMSetRenderTargets(ctx, 1, &to, NULL);
    ID3D11DeviceContext_RSSetViewports(ctx, 1, &vp);
    ID3D11DeviceContext_RSSetState(ctx, rs);
    ID3D11DeviceContext_OMSetBlendState(ctx, NULL, NULL, 0xFFFFFFFF);
    ID3D11DeviceContext_IASetInputLayout(ctx, NULL);
    ID3D11DeviceContext_IASetPrimitiveTopology(ctx, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D11DeviceContext_VSSetShader(ctx, vs_blit, NULL, 0);
    ID3D11DeviceContext_PSSetShader(ctx, shader, NULL, 0);
    ID3D11DeviceContext_PSSetSamplers(ctx, 0, 1, &smp);
    ID3D11DeviceContext_PSSetShaderResources(ctx, 1, 1, &from);
    ID3D11DeviceContext_Draw(ctx, 3, 0);
    ID3D11DeviceContext_PSSetShaderResources(ctx, 1, 1, &none);
}

/* the frame drawn again with every 3D vertex at a (0 = last tick, 1 = this tick); tween.c */
static int r11_tween_draw(float a)
{
    float zero[4] = {0, 0, 0, 1};
    UINT k, i, base;
    if (!g_vn_frame || !ncp_tw_prepare(a))
        return 0;
    for (k = 0; k < g_vn_frame; k++) {
        float x, y, rhw;
        int got;
        g_vt[k] = g_v[k];
        got = ncp_tw_get(g_vsrc[k], &x, &y, &rhw);
        if (got) {
            g_vt[k].x = x; g_vt[k].y = y;
            if (got == 1) g_vt[k].rhw = rhw;
        }
    }
    base = g_vbase;                     /* the frame's own vertices stay where they are */
    r11_upload(g_vt, g_vn_frame);
    r11_bind();
    ID3D11DeviceContext_ClearRenderTargetView(ctx, draw_rtv, zero);
    for (i = 0; i < g_dn; i++) {
        ID3D11DeviceContext_OMSetBlendState(ctx, blend[g_d[i].blend], NULL, 0xFFFFFFFF);
        ID3D11DeviceContext_Draw(ctx, g_d[i].count, g_vbase + g_d[i].start);
    }
    if (ms_tex)
        ID3D11DeviceContext_ResolveSubresource(ctx, (ID3D11Resource *)rt_tex, 0, (ID3D11Resource *)ms_tex, 0,
                                               DXGI_FORMAT_B8G8R8A8_UNORM);
    g_vbase = base;
    return 1;
}

/* while the frame cap waits for the next tick (timing.c, until = counter value): the pictures in
   between, one a refresh of the monitor (the swap chain lets one picture wait, so Present paces
   them), at the moments they will be seen: the k-th one, one refresh after the k-1-th */
void ncp_r11_between(LONGLONG until)
{
    float black[4] = {0, 0, 0, 1};
    if (!g_tw_have || !sc || g_film || g_failed || !g_refresh_qpc || !g_tick_qpc)
        return;
    for (;;) {
        LONGLONG now = r11_now();
        float a = (float)((double)(g_tw_shown + 1) * g_refresh_qpc / g_tick_qpc);
        if (a > 0.999f || until - now < g_refresh_qpc * 3 / 4)
            break;
        if (!r11_tween_draw(a))
            break;
        if (g_tw_text)
            r11_blit(rtv, 0, 0, (float)(g_w * g_rt_scale), (float)(g_h * g_rt_scale), ps_over, bg_srv, smp_pt);
        ID3D11DeviceContext_ClearRenderTargetView(ctx, sc_rtv, black);
        r11_blit(sc_rtv, g_fit[0], g_fit[1], g_fit[2], g_fit[3], ps_blit, rt_srv, smp_lin);
        IDXGISwapChain_Present(sc, (UINT)g_vsync, 0);
        g_tw_shown++;
        g_tw_pics++;
        if (!g_vsync)                    /* no refresh to pace them: wait one */
            while (r11_now() - now < g_refresh_qpc) SwitchToThread();
    }
    if (g_tw_ticks >= 900) {
        ncp_log("Direct3D 11 drawer: tween: the last %lu ticks, %lu pictures in between (%.2f a tick), "
                "%lu ticks without (a camera cut or no 3D)", g_tw_ticks, g_tw_pics,
                (double)g_tw_pics / g_tw_ticks, g_tw_none);
        g_tw_ticks = g_tw_pics = g_tw_none = 0;
    }
}

/* at each flip of the game (D3D_LOW_SwapScreen), before it */
int ncp_r11_tween_on(void) { return g_on && g_tween; }

/* Port Options' Blending row: read at every draw and every frame's constants, so it counts at once */
void ncp_r11_set_blend(int ps1) { g_ps1 = ps1 != 0; }
void ncp_r11_set_2d(int sharp, int edges) { g_sharp2d = sharp != 0; g_hud_edges = edges != 0; }

int ncp_r11_swap(void)
{
    const BYTE *bmap = *(const BYTE **)(ULONG_PTR)0x5B3458;
    HWND p = *(HWND *)(ULONG_PTR)0x944E70;
    float black[4] = {0, 0, 0, 1}, fw, fh, k;
    RECT cr;
    int cw, ch, gw, gh, drew = g_drew, text = g_text;
    HRESULT hr;

    g_drew = 0; g_text = 0;
    if (!g_on || !g_screen || g_failed || g_film || !bmap || !p || !IsWindow(p))
        return 0;
    if (!dev && !r11_init())
        return 0;
    gw = ((const int *)bmap)[1]; gh = ((const int *)bmap)[2];
    if (gw <= 0 || gh <= 0 || gw > 4096 || gh > 4096)
        return 0;
    r11_size_window(p, gw, gh);
    GetClientRect(p, &cr);
    cw = cr.right; ch = cr.bottom;
    if (cw <= 0 || ch <= 0)
        return 0;
    if (sc && (!IsWindow(g_child) || GetParent(g_child) != p)) {
        /* the game window was made anew (its old one, and our child with it, gone): start again */
        ncp_log("Direct3D 11 drawer: the game window changed; our window made again");
        if (sc_rtv) { ID3D11RenderTargetView_Release(sc_rtv); sc_rtv = NULL; }
        ID3D11DeviceContext_ClearState(ctx);
        ID3D11DeviceContext_Flush(ctx);
        IDXGISwapChain_Release(sc); sc = NULL;
        if (IsWindow(g_child)) DestroyWindow(g_child);
        g_child = NULL;
    }
    if (!sc && !r11_presenter(p, cw, ch))
        return 0;
    if (cw != g_sc_w || ch != g_sc_h) {
        MoveWindow(g_child, 0, 0, cw, ch, FALSE);
        ID3D11RenderTargetView_Release(sc_rtv); sc_rtv = NULL;
        hr = IDXGISwapChain_ResizeBuffers(sc, 0, (UINT)cw, (UINT)ch, DXGI_FORMAT_UNKNOWN, 0);
        if (FAILED(hr)) { r11_fail("resizing the swap chain", hr); ShowWindow(g_child, SW_HIDE); return 0; }
        if (!r11_sc_view()) { ShowWindow(g_child, SW_HIDE); return 0; }
        g_sc_w = cw; g_sc_h = ch;
        ncp_log("Direct3D 11 drawer: swap chain %dx%d", cw, ch);
    }
    /* the picture fitted to the window, aspect kept */
    k = (float)cw / gw < (float)ch / gh ? (float)cw / gw : (float)ch / gh;
    fw = gw * k; fh = gh * k;
    if (g_scale_auto) {
        int s = (int)((fh + gh - 1) / gh);
        g_scale = s < 1 ? 1 : s > 8 ? 8 : s;
    }
    if ((gw != g_w || gh != g_h) && !r11_target(gw, gh))
        return 0;
    /* [render] tween: this tick's picture starts from last tick's positions (alpha 0); the
       pictures while the frame cap waits move them on (ncp_r11_between) */
    g_tw_have = drew && g_tween && !g_backbuffer;
    g_tw_text = drew && text;
    g_tw_shown = 0;
    if (g_tw_have) {
        g_tw_ticks++;
        if (!r11_tween_draw(0)) { g_tw_have = 0; g_tw_none++; }
    }
    g_fit[0] = ((float)cw - fw) / 2; g_fit[1] = ((float)ch - fh) / 2; g_fit[2] = fw; g_fit[3] = fh;
    if (!drew || text) {
        if (!r11_read_screen(bmap))
            return 0;
        if (drew)                   /* text the game wrote by software, over our image */
            r11_blit(rtv, 0, 0, (float)(g_w * g_rt_scale), (float)(g_h * g_rt_scale), ps_over, bg_srv, smp_pt);
    }
    ID3D11DeviceContext_ClearRenderTargetView(ctx, sc_rtv, black);
    r11_blit(sc_rtv, ((float)cw - fw) / 2, ((float)ch - fh) / 2, fw, fh, !drew && g_sharp2d ? ps_sharp : ps_blit,
             drew ? rt_srv : bg_srv, smp_lin);
    {
        LONGLONG t0 = r11_now();
        IDXGISwapChain_Present(sc, (UINT)g_vsync, 0);
        ncp_r11_time(TM_PRESENT, t0);
    }
    return g_game_flip ? 0 : 1;      /* 1: shown, the game's own flip is left out */
}

void ncp_r11_film(int playing)
{
    g_film = playing;
    if (g_child)
        ShowWindow(g_child, playing ? SW_HIDE : SW_SHOWNA);
    if (g_screen)
        ncp_log("Direct3D 11 drawer: a film %s; our window %s", playing ? "starts" : "ended",
                playing ? "hidden" : "back");
}

void ncp_r11_text(const char *s)
{
    g_text = 1;
    if (g_screen && g_text_logged < 12) {
        g_text_logged++;
        ncp_log("Direct3D 11 drawer: the game writes text by software: \"%.60s\"", s ? s : "");
    }
}

int ncp_r11_screen(void)
{
    return g_on && g_screen;
}
