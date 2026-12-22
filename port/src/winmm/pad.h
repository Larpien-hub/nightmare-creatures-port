/* pad.h - the d-pad (POV hat) as stick directions (patch dpad, bug B27).

   NC.EXE reads each DirectInput pad's state (DIJOYSTATE2) but never its d-pad field, so the
   d-pad does nothing. ncp_dpad_fold() writes a pressed d-pad into the stick's X and Y, which the
   game does read: a d-pad direction sets that axis to the end of the range the game asked for
   (-1000 .. 1000); an axis the d-pad does not press keeps the stick's value.

   DirectInput gives the d-pad as an angle in hundredths of a degree, clockwise from up (0 up,
   9000 right, 18000 down, 27000 left), or 0xFFFF in the low word when it is centred. Each of the
   eight positions sits in a 45-degree slice, so a diagonal presses two axes. Header-only so that
   proxytest.c can check it without the DLL exporting anything extra. */
#ifndef NCP_PAD_H
#define NCP_PAD_H

static __inline void ncp_dpad_fold(unsigned long pov, long *x, long *y)
{
    unsigned long a = pov;

    if ((pov & 0xFFFF) == 0xFFFF || a >= 36000)
        return;                                  /* centred (or nonsense): the stick alone */
    if (a > 2250 && a < 15750)
        *x = 1000;                               /* right, up-right, down-right */
    else if (a > 20250 && a < 33750)
        *x = -1000;                              /* left, down-left, up-left */
    if (a < 6750 || a > 29250)
        *y = -1000;                              /* up (DirectInput's Y grows downwards) */
    else if (a > 11250 && a < 24750)
        *y = 1000;                               /* down */
}

/* ---------------------------------------------------------------- XInput pads (patch gamepad)

   An XInput pad (Xbox 360 / One / Series and the pads that copy them) gives its state as one
   block: 14 buttons in a 16-bit word, two triggers 0..255 and two sticks -32768..32767 with up
   positive. These helpers turn it into what NC.EXE reads (docs/engine/controls.md 4.5):
   * a DirectInput pad of 12 buttons, numbered as Windows numbers an Xbox pad's buttons
     (1 A, 2 B, 3 X, 4 Y, 5 LB, 6 RB, 7 Back, 8 Start, 9 left stick click, 10 right stick
     click) plus 11 the left trigger and 12 the right trigger, so the two triggers can be two
     different controls (report R06);
   * the stick in DirectInput's range -1000..1000, down positive;
   * the PS1 analog pad's stick bytes, 0..255 with 0x80 the middle and up 0. */

typedef struct {
    unsigned long packet;
    unsigned short buttons;
    unsigned char left_trigger, right_trigger;
    short lx, ly, rx, ry;
} NCP_XSTATE;

#define NCP_X_UP     0x0001
#define NCP_X_DOWN   0x0002
#define NCP_X_LEFT   0x0004
#define NCP_X_RIGHT  0x0008
#define NCP_X_START  0x0010
#define NCP_X_BACK   0x0020
#define NCP_X_LSTICK 0x0040
#define NCP_X_RSTICK 0x0080
#define NCP_X_LB     0x0100
#define NCP_X_RB     0x0200
#define NCP_X_A      0x1000
#define NCP_X_B      0x2000
#define NCP_X_X      0x4000
#define NCP_X_Y      0x8000
#define NCP_X_TRIGGER_ON 30      /* XInput's own threshold for a trigger used as a button */

/* The 12 buttons in DirectInput order (out[i] is button i + 1): 0x80 held, 0 not. */
static __inline void ncp_x_buttons(const NCP_XSTATE *s, unsigned char out[12])
{
    static const unsigned short bit[10] = {NCP_X_A, NCP_X_B, NCP_X_X, NCP_X_Y, NCP_X_LB, NCP_X_RB,
                                           NCP_X_BACK, NCP_X_START, NCP_X_LSTICK, NCP_X_RSTICK};
    int i;
    for (i = 0; i < 10; i++)
        out[i] = (unsigned char)((s->buttons & bit[i]) ? 0x80 : 0);
    out[10] = (unsigned char)(s->left_trigger >= NCP_X_TRIGGER_ON ? 0x80 : 0);
    out[11] = (unsigned char)(s->right_trigger >= NCP_X_TRIGGER_ON ? 0x80 : 0);
}

/* The d-pad as DirectInput's angle (hundredths of a degree clockwise from up, 0xFFFF centred),
   so that ncp_dpad_fold() can treat it as it treats any pad's d-pad. */
static __inline unsigned long ncp_x_pov(unsigned short b)
{
    int up = (b & NCP_X_UP) != 0, down = (b & NCP_X_DOWN) != 0;
    int left = (b & NCP_X_LEFT) != 0, right = (b & NCP_X_RIGHT) != 0;
    if (up && down) up = down = 0;
    if (left && right) left = right = 0;
    if (up) return right ? 4500 : left ? 31500 : 0;
    if (down) return right ? 13500 : left ? 22500 : 18000;
    if (right) return 9000;
    if (left) return 27000;
    return 0xFFFF;
}

/* A stick with a round dead zone: inside `dead` (0..32767) it is at rest; beyond it the push is
   scaled so that the edge of the dead zone is 0 and a full push is `range`. *ox, *oy get
   -range..range, x right positive and y UP positive (as XInput). */
static __inline void ncp_x_stick(short x, short y, long dead, long range, long *ox, long *oy)
{
    double fx = x, fy = y, m = fx * fx + fy * fy, len, k;

    *ox = *oy = 0;
    if (dead < 0) dead = 0;
    if (dead > 32000) dead = 32000;
    if (m <= (double)dead * dead)
        return;
    {   /* square root by Newton's method: no C runtime maths needed in the header */
        double r = m > 1.0 ? m : 1.0;
        int i;
        for (i = 0; i < 40; i++)
            r = 0.5 * (r + m / r);
        len = r;
    }
    k = (len - dead) / (32767.0 - dead);
    if (k > 1.0) k = 1.0;
    k = k * range / len;
    fx *= k;
    fy *= k;
    *ox = (long)(fx < 0 ? fx - 0.5 : fx + 0.5);
    *oy = (long)(fy < 0 ? fy - 0.5 : fy + 0.5);
    if (*ox > range) *ox = range;
    if (*ox < -range) *ox = -range;
    if (*oy > range) *oy = range;
    if (*oy < -range) *oy = -range;
}

/* The stick as the PS1 analog pad's two bytes: 0x80 at rest, 0 left / up, 255 right / down.
   The PS1 code tests each axis on its own against its limits, as a square, so the round push
   is stretched to the square: a full push on a diagonal reaches the corner (both axes full),
   not 71 % of each. */
static __inline void ncp_x_stick_ps1(short x, short y, long dead, unsigned char *bx,
                                     unsigned char *by)
{
    long ox, oy, ax, ay, big;
    ncp_x_stick(x, y, dead, 1000, &ox, &oy);
    ax = ox < 0 ? -ox : ox;
    ay = oy < 0 ? -oy : oy;
    big = ax > ay ? ax : ay;
    if (big > 0) {
        /* length / largest axis = sqrt(ax^2 + ay^2) / big; Newton again */
        double m = (double)ax * ax + (double)ay * ay, r = big, k;
        int i;
        for (i = 0; i < 30; i++)
            r = 0.5 * (r + m / r);
        k = r / big * 128.0 / 1000.0;
        ox = (long)(ox * k + (ox < 0 ? -0.5 : 0.5));
        oy = (long)(oy * k + (oy < 0 ? -0.5 : 0.5));
    }
    ox += 0x80;
    oy = 0x80 - oy;
    *bx = (unsigned char)(ox < 0 ? 0 : ox > 255 ? 255 : ox);
    *by = (unsigned char)(oy < 0 ? 0 : oy > 255 ? 255 : oy);
}

/* The joypad bindings (joy_tab entries 0..8: Strike, Kick, Block, Jump, Side Jump Left, Side
   Jump Right, Use Item, Browse Item, Map). A joypad binding is 0xFF | 0x8000 (the "Joy" naming
   flag) | joystick << 8 | button << 24, the button counted from 1. The PC's 1997 defaults were
   made for the pads of its day; on an Xbox pad they put Jump on LB, the side jumps on Back and
   Start and the map on the right stick click (docs/engine/controls.md 4.6). The modern layout
   is the PS1's: Strike X (Square), Kick A (Cross), Block B (Circle), Jump Y (Triangle), the
   side jumps LB / RB (L1 / R1), Use Item the right trigger (R2), Browse Item the left trigger
   (L2), Map Back (Select); Start pauses. */
#define NCP_JOY_CODE(joy, button) (0x80FFul | ((unsigned long)(joy) << 8) | \
                                   ((unsigned long)(button) << 24))
static const unsigned char ncp_joy_old_buttons[9] = {4, 1, 2, 5, 7, 8, 3, 6, 10};
static const unsigned char ncp_joy_new_buttons[9] = {3, 1, 2, 4, 5, 6, 12, 11, 7};

/* 1 if entries 0..8 are still the 1997 defaults (on the first joystick) */
static __inline int ncp_joy_is_old_default(const unsigned long *tab)
{
    int i;
    for (i = 0; i < 9; i++)
        if (tab[i] != NCP_JOY_CODE(0, ncp_joy_old_buttons[i]))
            return 0;
    return 1;
}

static __inline void ncp_joy_set_modern(unsigned long *tab, int joy)
{
    int i;
    for (i = 0; i < 9; i++)
        tab[i] = NCP_JOY_CODE(joy, ncp_joy_new_buttons[i]);
}

/* ---------------------------------------------------------------- vibration (patch gamepad)

   PS1 Japan's DualShock design (docs/engine/versions.md "New in Japan"; its table at
   0x800D96A0, routines 0x80070C5C-0x8007112C): 14 effects, each with a strength for the big
   motor and an on/off small motor. Game events start and stop them; every frame the strongest
   effect running drives both motors (the small one only if that effect uses it, the big one only
   if that effect uses it), and effect 10 fades by 100/128 a frame. The values below are Japan's
   own (its routine 0x80070EE0): {big strength, small motor, big motor}. */
#define NCP_RUMBLE_FX 14
static const unsigned char ncp_rumble_table[NCP_RUMBLE_FX][3] = {
    {0xFF, 1, 1},   /*  0 earthquake (GT_SetCameraQuake .. QuakeCam) */
    {100, 0, 1},    /*  1 bouncing objects */
    {0x50, 0, 1},   /*  2 bouncing objects */
    {0x78, 0, 1},   /*  3 bouncing objects */
    {0xFF, 0, 1},   /*  4 bouncing objects; a vial bursting near the hero */
    {0xF0, 0, 1},   /*  5 a gun (GT_PersoAct, the second path) */
    {0x50, 1, 0},   /*  6 using an item (GT_UseHeroBoardItem): small motor only */
    {0xB4, 1, 1},   /*  7 the hero killed (GT_PersoKilled .. GT_RebornHero) */
    {0x28, 1, 1},   /*  8 an explosion effect (efx_add_explos .. play_efx_explos) */
    {0xFF, 1, 1},   /*  9 an object exploding (add_obj_expl) */
    {100, 1, 1},    /* 10 a hit on the hero (GT_PersoTouchePersoPower): fades */
    {0xF0, 0, 1},   /* 11 a gun (GT_PersoAct, the first path) */
    {0xB4, 0, 1},   /* 12 rolling objects */
    {0x3C, 0, 1},   /* 13 bouncing objects */
};

typedef struct {
    unsigned char now[NCP_RUMBLE_FX];   /* the strength now, 0 = not running */
    int frames[NCP_RUMBLE_FX];          /* frames left; 0 = until stopped */
} NCP_RUMBLE;

/* start effect `fx` at `strength` (0: the table's) for `frames` frames (0: until stopped) */
static __inline void ncp_rumble_start(NCP_RUMBLE *r, int fx, int strength, int frames)
{
    if (fx < 0 || fx >= NCP_RUMBLE_FX)
        return;
    if (strength <= 0) strength = ncp_rumble_table[fx][0];
    if (strength > 255) strength = 255;
    r->now[fx] = (unsigned char)strength;
    r->frames[fx] = frames;
}

static __inline void ncp_rumble_stop(NCP_RUMBLE *r, int fx)
{
    if (fx >= 0 && fx < NCP_RUMBLE_FX)
        r->now[fx] = 0;
}

/* One frame: the motor speeds for XInput (0..65535; left = the big, slow motor, right = the
   small, fast one), scaled by `percent`; then the fades and timers move on. Japan picks the
   strongest running effect, the later one on a tie. */
static __inline void ncp_rumble_frame(NCP_RUMBLE *r, int percent, unsigned short *left,
                                      unsigned short *right)
{
    int i, best = -1;
    unsigned big = 0, fast = 0;

    for (i = 0; i < NCP_RUMBLE_FX; i++)
        if (r->now[i] && (best < 0 || r->now[i] >= r->now[best]))
            best = i;
    if (best >= 0) {
        if (ncp_rumble_table[best][2])
            big = r->now[best];
        if (ncp_rumble_table[best][1])
            fast = 0xFF;
    }
    if (percent < 0) percent = 0;
    if (percent > 100) percent = 100;
    *left = (unsigned short)(big * 257u * (unsigned)percent / 100u);
    *right = (unsigned short)(fast * 257u * (unsigned)percent / 100u);
    for (i = 0; i < NCP_RUMBLE_FX; i++) {
        if (!r->now[i])
            continue;
        if (i == 10)
            r->now[i] = (unsigned char)(r->now[i] * 100 >> 7);
        if (r->frames[i] > 0 && --r->frames[i] == 0)
            r->now[i] = 0;
    }
}

#endif
