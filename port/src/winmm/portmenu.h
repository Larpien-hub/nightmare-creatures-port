/* portmenu.h - the texts and value steps of the in-game "Port Options" screen (patch port_menu).

   The screen shows the port's settings that are off by default, or that take a value, as rows the
   player switches with Enter, Left or Right; each change is saved to ncport.ini at once. These
   helpers make a row's text and the next frame rate. Header-only so that proxytest.c can check
   them without the DLL exporting anything extra. */
#ifndef NCP_PORTMENU_H
#define NCP_PORTMENU_H

#include <stdio.h>

/* "Label : On" or "Label : Off", the way the game writes its own switches ("Music : On"). */
static __inline void ncp_switch_text(char *out, size_t size, const char *label, int on)
{
    snprintf(out, size, "%s : %s", label, on ? "On" : "Off");
}

/* The frame rate row steps between the PlayStation's two rates: 30 (USA, Japan) and 25 (Europe).
   Any other value from ncport.ini (allowed there: 10 to 240) goes to 30 first. */
static __inline int ncp_next_fps(int fps)
{
    return fps == 30 ? 25 : 30;
}

/* "Label : Value" or "Label : Value (Note)", for rows with words rather than On / Off. */
static __inline void ncp_value_text(char *out, size_t size, const char *label, const char *value,
                                    const char *note)
{
    if (note && *note)
        snprintf(out, size, "%s : %s (%s)", label, value, note);
    else
        snprintf(out, size, "%s : %s", label, value);
}

/* A menu row's width and x, as the game works them out when a menu opens (0x4341F0): the sum
   of each character's width from its table (0x4BB550, one byte per character code), twice that
   in the high-resolution menus (game_pref word 0 bit 0x20000000, screen width 640 instead of
   320), and x = (screen width - width) / 2, rounded toward 0 as the game's "cdq; sub; sar".
   The port rewrites its rows' texts while a menu is open, so it measures them again. */
static __inline int ncp_text_width(const unsigned char *glyph, const char *s, int hires)
{
    int w = 0;
    for (; *s; s++)
        w += glyph[(unsigned char)*s];
    return hires ? 2 * w : w;
}

static __inline int ncp_center_x(int screen_w, int width)
{
    return (screen_w - width) / 2;
}

/* The "Modern Engine" page (Phase 8's switches). Every value 0 is the 1997 PC game:
     pic     [patches] render_d3d11 with [render] output=screen: our Direct3D 11 picture;
     blend   [render] blend=ps1: the PS1's blend modes (needs pic);
     motion  [render] tween: pictures in between the game's ticks (needs pic);
     sound   [patches] sound_mixer (1) and [sound] surround (2): our mixer, then rear speakers;
     qs      [patches] quick_save: F5 / F9;
     sharp   [render] sharp_2d: sprites, HUD and menu text with crisp texels (needs pic; page 8);
     edges   [render] hud=edges: the HUD at a wide screen's edges (needs pic; page 8). */
typedef struct { int pic, blend, motion, sound, qs, sharp, edges; } NCP_ENGINE;
enum { NCP_E_PIC, NCP_E_BLEND, NCP_E_MOTION, NCP_E_SOUND, NCP_E_QS, NCP_E_ORIGINAL, NCP_E_SHARP,
       NCP_E_EDGES };

/* blend and motion count only with the picture on: what the player gets */
static __inline int ncp_engine_blend(const NCP_ENGINE *e) { return e->pic && e->blend; }
static __inline int ncp_engine_motion(const NCP_ENGINE *e) { return e->pic && e->motion; }
static __inline int ncp_engine_sharp(const NCP_ENGINE *e) { return e->pic && e->sharp; }
static __inline int ncp_engine_edges(const NCP_ENGINE *e) { return e->pic && e->edges; }

/* 1 when the page asks for nothing beyond the 1997 game */
static __inline int ncp_engine_original(const NCP_ENGINE *e)
{
    return !e->pic && !e->sound && !e->qs;
}

/* A row chosen (Enter, Left or Right). Blending, Motion, Sprites or HUD chosen while the picture
   is the original one turns the picture on with it (they need it); "Set All To Original" puts
   all back. */
static __inline void ncp_engine_switch(NCP_ENGINE *e, int row)
{
    switch (row) {
    case NCP_E_PIC: e->pic = !e->pic; break;
    case NCP_E_BLEND:
        if (!e->pic) { e->pic = 1; e->blend = 1; } else e->blend = !e->blend;
        break;
    case NCP_E_MOTION:
        if (!e->pic) { e->pic = 1; e->motion = 1; } else e->motion = !e->motion;
        break;
    case NCP_E_SOUND: e->sound = (e->sound + 1) % 3; break;
    case NCP_E_SHARP:
        if (!e->pic) { e->pic = 1; e->sharp = 1; } else e->sharp = !e->sharp;
        break;
    case NCP_E_EDGES:
        if (!e->pic) { e->pic = 1; e->edges = 1; } else e->edges = !e->edges;
        break;
    case NCP_E_QS: e->qs = !e->qs; break;
    case NCP_E_ORIGINAL:
        e->pic = e->blend = e->motion = e->sound = e->qs = e->sharp = e->edges = 0;
        break;
    }
}

#endif
