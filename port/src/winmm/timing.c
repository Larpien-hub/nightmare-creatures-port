/* timing.c: the game clock at the consoles' rate, and the frame cap (docs/PROXY.md, patches
   game_clock and frame_cap; docs/engine/timing.md).

   The game clock. The PlayStation counts one step per screen refresh, 60 a second in the USA and
   Japan, and the game turns steps into time units (1,200 a second). The PC imitates the refresh
   in DrawSync: it reads the Windows millisecond counter, hands out one step per whole 16 ms and
   keeps the rest for the next frame. 16 ms is not 1/60 s, so the PC's clock runs 4 % fast (B01),
   and the millisecond counter itself only moves every 15.6 ms or so, so the steps arrive
   unevenly. ncp_game_clock gives DrawSync (and VSyncCallback, which sets its starting point) a
   clock that counts 960 units a second instead of 1,000: 16 of them are exactly 1/60 s. It is
   read from Windows' performance counter, which is precise to well under a microsecond. The
   game's own arithmetic (whole steps, the rest kept, at most 3 steps a frame) is not changed.

   The frame cap. The PlayStation ends every frame with VSync(2): wait until two screen refreshes
   have passed since the last call, so the game draws at most 30 frames a second (25 in Europe).
   The PC's VSync returns at once, so the game draws as fast as it can (B26). ncp_vsync is the
   PC's VSync done the PlayStation's way: VSync(n) waits until n "refreshes" of 1/(2 x fps)
   seconds have passed since the last wait ended; VSync(0) returns at once, as on the console.
   A frame that took longer than its time keeps the rhythm if it is less than one frame late,
   and restarts it otherwise: a slow frame is never followed by a burst of fast ones.

   Waiting precisely: Windows' Sleep is only as fine as the system timer, often 15.6 ms. The wait
   uses a high-resolution waitable timer (Windows 10 version 1803 and later) up to shortly before
   the moment, then spins for the rest. Without such a timer it sleeps in whole steps while more
   than 17 ms remain and spins for the rest.

   Every 30 seconds of waiting, a line in ncport.log gives the frames a second, the late frames
   and, if the patch passed the game's step counter (ncp_timing_watch), its steps a second. */
#include "ncport.h"
#include <string.h>

#ifndef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
#define CREATE_WAITABLE_TIMER_HIGH_RESOLUTION 0x00000002
#endif

#define CLOCK_UNITS 960      /* a second: 16 units = 1/60 s, one PlayStation refresh */
#define SPIN_LAST_US 2000    /* the timer wakes this long before the moment; spin the rest */
#define REPORT_EVERY 30      /* seconds */

static LARGE_INTEGER g_freq;             /* performance counter counts a second */
static LONGLONG g_clock_start;           /* counter at the clock's first reading */
static DWORD g_clock_base;               /* the game's own timer value at that moment */
static int g_clock_ready;

static LONGLONG g_refresh;               /* counter counts per "refresh" (VSync(1)) */
static LONGLONG g_last;                  /* counter at the end of the last wait, 0: none yet */
static HANDLE g_timer;                   /* high-resolution waitable timer, or NULL */
static int g_fps;

static volatile LONG *g_steps;           /* the game's step counter, for the report */
static LONGLONG g_report_at;
static LONG g_report_steps;
static NCP_TIMING_STATS g_stats, g_period;

static LONGLONG now_counter(void)
{
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return t.QuadPart;
}

static LONGLONG counts(LONGLONG units, LONGLONG per_second)
{
    /* units / per_second seconds in performance counter counts, without overflow */
    return units / per_second * g_freq.QuadPart + units % per_second * g_freq.QuadPart / per_second;
}

DWORD ncp_game_clock(DWORD (*start_value)(void))
{
    LONGLONG t = now_counter(), d;

    if (!g_clock_ready) {
        if (!g_freq.QuadPart)
            QueryPerformanceFrequency(&g_freq);
        g_clock_start = t;
        g_clock_base = start_value ? start_value() : GetTickCount();
        g_clock_ready = 1;
    }
    d = t - g_clock_start;
    return g_clock_base + (DWORD)(d / g_freq.QuadPart * CLOCK_UNITS +
                                  d % g_freq.QuadPart * CLOCK_UNITS / g_freq.QuadPart);
}

int ncp_timing_init(int fps)
{
    QueryPerformanceFrequency(&g_freq);
    g_fps = fps;
    g_refresh = fps > 0 ? counts(1, 2LL * fps) : 0;
    g_last = 0;
    memset(&g_stats, 0, sizeof g_stats);
    memset(&g_period, 0, sizeof g_period);
    g_report_at = 0;
    if (!g_timer)
        g_timer = CreateWaitableTimerExW(NULL, NULL, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                         TIMER_ALL_ACCESS);
    return g_timer != NULL;
}

void ncp_timing_watch(volatile LONG *steps)
{
    g_steps = steps;
}

void ncp_timing_stats(NCP_TIMING_STATS *out)
{
    *out = g_stats;
}

static void wait_until(LONGLONG target)
{
    LONGLONG left = target - now_counter();
    LONGLONG spin = counts(SPIN_LAST_US, 1000000);

    if (g_timer && left > spin) {
        LARGE_INTEGER due;
        /* relative, in 100 ns units (negative = relative) */
        due.QuadPart = -((left - spin) * 10000000 / g_freq.QuadPart);
        if (due.QuadPart < 0 && SetWaitableTimer(g_timer, &due, 0, NULL, NULL, FALSE))
            WaitForSingleObject(g_timer, 1000);
    } else if (!g_timer) {
        LONGLONG step = counts(17, 1000);
        while (target - now_counter() > step)
            Sleep(1);
    }
    while (now_counter() < target)
        YieldProcessor();
}

static void report(LONGLONG t)
{
    double seconds;

    if (!g_report_at) {
        g_report_at = t;
        g_report_steps = g_steps ? *g_steps : 0;
        return;
    }
    if (t - g_report_at < REPORT_EVERY * g_freq.QuadPart)
        return;
    seconds = (double)(t - g_report_at) / (double)g_freq.QuadPart;
    if (g_steps) {
        LONG steps = *g_steps;
        ncp_log("timing: the last %.1f s: %.2f frames a second (cap %d), %lu late, %lu "
                "restarted; the game's clock %.2f steps a second", seconds,
                g_period.frames / seconds, g_fps, g_period.late, g_period.restarts,
                (steps - g_report_steps) / seconds);
        g_report_steps = steps;
    } else {
        ncp_log("timing: the last %.1f s: %.2f frames a second (cap %d), %lu late, %lu restarted",
                seconds, g_period.frames / seconds, g_fps, g_period.late, g_period.restarts);
    }
    memset(&g_period, 0, sizeof g_period);
    g_report_at = t;
}

int __fastcall ncp_vsync(int n)
{
    LONGLONG t, target;

    if (n <= 0 || !g_refresh)
        return n;
    t = now_counter();
    target = g_last + n * g_refresh;
    g_stats.frames++;
    g_period.frames++;
    if (!g_last || t - target >= n * g_refresh) {
        /* the first wait, or a whole frame late or more: start the rhythm again from now */
        if (g_last) {
            g_stats.restarts++;
            g_period.restarts++;
        }
        g_last = t;
    } else if (t >= target) {
        /* late, but by less than a frame: keep the rhythm, the next frame catches up */
        g_stats.late++;
        g_period.late++;
        g_last = target;
    } else {
        ncp_r11_between(target);          /* [render] tween: pictures in between, then wait */
        wait_until(target);
        g_last = target;
    }
    report(g_last);
    return n;
}
