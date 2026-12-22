/* winekeys.c: presses keys in Nightmare Creatures from inside Wine (Linux runs, plan step 7).

   Usage (run under Wine, in the same Wine prefix and on the same Wine desktop as the game):
       winekeys.exe [log:FILE] STEP...

   If the game runs in a Wine virtual desktop (wine explorer /desktop=NAME,WxH NC.EXE), start this
   program the same way (wine explorer /desktop=NAME,WxH winekeys.exe ...): a program on another
   Wine desktop cannot see the game's window. Started like that, its printed lines are lost, so
   log:FILE (first) sends them to FILE instead.

   run_game.py presses keys from Windows by joining the game's window thread (AttachThreadInput)
   and marking keys held in that thread's own key state (SetKeyboardState), which the game reads
   once a frame with GetKeyboardState. Nothing is typed into other windows. Under Wine the game
   lives in Wine's own window system, so a Windows program cannot reach it; this program does the
   same thing from inside Wine.

   It waits up to 60 s for the game's window (class "Libsys2"), then runs the steps in order:
       wait:S            wait S seconds (decimals allowed)
       KEY               press KEY once (held 0.12 s): RETURN, ESCAPE, SPACE, UP, DOWN, LEFT,
                         RIGHT, CONTROL, SHIFT, MENU (Alt)
       KEY*N/S           press KEY N times, one press every S seconds
       hold:KEY:S        hold KEY for S seconds
       close             ask the game to quit (WM_CLOSE to its window)
   Each press is printed with the seconds since the window was found.

   Example: winekeys.exe wait:20 RETURN*40/0.7 hold:UP:30
*/
#define _CRT_SECURE_NO_WARNINGS /* sscanf below: every string has a width limit */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static HWND game_window;
static DWORD start_ms;

static double now_s(void) { return (GetTickCount() - start_ms) / 1000.0; }

static int key_code(const char *name)
{
    static const struct { const char *name; int vk; } keys[] = {
        {"RETURN", VK_RETURN}, {"ESCAPE", VK_ESCAPE}, {"SPACE", VK_SPACE}, {"UP", VK_UP},
        {"DOWN", VK_DOWN}, {"LEFT", VK_LEFT}, {"RIGHT", VK_RIGHT}, {"CONTROL", VK_CONTROL},
        {"SHIFT", VK_SHIFT}, {"MENU", VK_MENU},
    };
    int i;
    for (i = 0; i < (int)(sizeof keys / sizeof keys[0]); i++)
        if (_stricmp(name, keys[i].name) == 0)
            return keys[i].vk;
    return 0;
}

/* Marks the key held or released in the game thread's key state. */
static int set_key(int vk, int down)
{
    BYTE state[256];
    DWORD own = GetCurrentThreadId();
    DWORD game = GetWindowThreadProcessId(game_window, NULL);
    if (!game || !AttachThreadInput(own, game, TRUE))
        return 0;
    GetKeyboardState(state);
    state[vk] = down ? 0x80 : 0;
    SetKeyboardState(state);
    AttachThreadInput(own, game, FALSE);
    return 1;
}

static void press(const char *name, int vk, double hold)
{
    if (!set_key(vk, 1)) {
        printf("%8.2f s  could not reach the game's thread for %s\n", now_s(), name);
        return;
    }
    Sleep((DWORD)(hold * 1000));
    set_key(vk, 0);
    printf("%8.2f s  pressed %s%s\n", now_s(), name, hold > 0.2 ? " (held)" : "");
    fflush(stdout);
}

int main(int argc, char **argv)
{
    int i = 1;
    DWORD t0 = GetTickCount();
    if (argc > 1 && strncmp(argv[1], "log:", 4) == 0) {
        if (!freopen(argv[1] + 4, "w", stdout))
            return 3;
        i = 2;
    }
    while (!(game_window = FindWindowA("Libsys2", NULL)) && GetTickCount() - t0 < 60000)
        Sleep(200);
    if (!game_window) {
        printf("no game window (class Libsys2) within 60 s\n");
        return 1;
    }
    start_ms = GetTickCount();
    printf("game window found after %.1f s\n", (start_ms - t0) / 1000.0);
    for (; i < argc; i++) {
        char name[32];
        int n;
        double s;
        const char *a = argv[i];
        if (strncmp(a, "wait:", 5) == 0) {
            Sleep((DWORD)(atof(a + 5) * 1000));
        } else if (strcmp(a, "close") == 0) {
            PostMessageA(game_window, WM_CLOSE, 0, 0);
            printf("%8.2f s  asked the game to quit\n", now_s());
        } else if (sscanf(a, "hold:%31[A-Za-z]:%lf", name, &s) == 2 && key_code(name)) {
            press(name, key_code(name), s);
        } else if (sscanf(a, "%31[A-Za-z]*%d/%lf", name, &n, &s) == 3 && key_code(name)) {
            while (n-- > 0 && IsWindow(game_window)) {
                press(name, key_code(name), 0.12);
                if (n > 0 && s > 0.12)
                    Sleep((DWORD)((s - 0.12) * 1000));
            }
        } else if (key_code(a)) {
            press(a, key_code(a), 0.12);
        } else {
            printf("unknown step: %s\n", a);
            return 2;
        }
        if (!IsWindow(game_window)) {
            printf("%8.2f s  the game window is gone\n", now_s());
            return 0;
        }
    }
    return 0;
}
