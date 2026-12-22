/* regprobe.c: how Windows answers NC.EXE's registry calls, without running the game.

   NC.EXE keeps its settings under HKEY_LOCAL_MACHINE\SOFTWARE\Activision\Nightmare Creatures and
   opens every key and folder with the old RegCreateKeyA (docs/engine/pc-system.md). This probe is
   a 32-bit program without a manifest, like NC.EXE, so Windows treats it the same way: on 64-bit
   Windows its HKLM\SOFTWARE is the WOW6432Node branch, and without administrator rights UAC may
   send its writes to a per-user copy (registry virtualisation).

   Without arguments it only reads: the process's virtualisation flags, and whether the game's key
   and its folders can be opened for reading (what NC.EXE tries first).

   With "create" it then makes NC.EXE's own call, RegCreateKeyA on the game's key (that call asks
   for "maximum allowed" access), then the same request (RegCreateKeyExA) with three explicit
   access masks (full access, read and write, write only), then RegCreateKeyA on the HAL folder. Every key it can
   create is the game's own key, in the place Windows chooses for it. Delete
   HKCU\Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\Activision to undo it.

   Build (x86 Developer Command Prompt of Visual Studio, from the project root):
       cl /nologo /W4 /O2 tools\port\regprobe.c /Fe:port\build\regprobe.exe /Fo:port\build\
          /link /MANIFEST:NO advapi32.lib
   Run:
       port\build\regprobe.exe [create]
       port\build\regprobe.exe read PATH      (read only: can this program open HKLM\PATH?)
*/
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <stdio.h>
#include <string.h>

static const char *GAME_KEY = "SOFTWARE\\Activision\\Nightmare Creatures";
static const char *FOLDERS[] = {"HAL", "VideoMode", "Sound", "Control"};
static const struct { const char *name; REGSAM mask; } MASKS[] = {
    {"full access", KEY_ALL_ACCESS},
    {"read and write", KEY_READ | KEY_WRITE},
    {"write only", KEY_WRITE},
};

static const char *result(LONG r)
{
    static char text[64];
    switch (r) {
    case ERROR_SUCCESS: return "0 (success)";
    case ERROR_FILE_NOT_FOUND: return "2 (not found)";
    case ERROR_ACCESS_DENIED: return "5 (access denied)";
    default: sprintf(text, "%ld", r); return text;
    }
}

static void token_flags(void)
{
    HANDLE tok;
    DWORD allowed = 0, enabled = 0, n;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) {
        printf("token: cannot open (%lu)\n", GetLastError());
        return;
    }
    GetTokenInformation(tok, TokenVirtualizationAllowed, &allowed, sizeof allowed, &n);
    GetTokenInformation(tok, TokenVirtualizationEnabled, &enabled, sizeof enabled, &n);
    CloseHandle(tok);
    printf("this process: virtualisation allowed %lu, enabled %lu\n", allowed, enabled);
}

static void try_read(const char *path)
{
    HKEY h;
    LONG r = RegOpenKeyExA(HKEY_LOCAL_MACHINE, path, 0, KEY_READ, &h);
    printf("  read  HKLM\\%s: %s\n", path, result(r));
    if (r == ERROR_SUCCESS)
        RegCloseKey(h);
}

int main(int argc, char **argv)
{
    char path[256];
    size_t i;
    HKEY h;
    LONG r;
    DWORD disposition = 0;

    token_flags();
    if (argc >= 3 && strcmp(argv[1], "read") == 0) {   /* read any HKLM key: regprobe read PATH */
        try_read(argv[2]);
        return 0;
    }
    try_read(GAME_KEY);
    for (i = 0; i < sizeof FOLDERS / sizeof FOLDERS[0]; i++) {
        sprintf(path, "%s\\%s", GAME_KEY, FOLDERS[i]);
        try_read(path);
    }
    if (argc < 2 || strcmp(argv[1], "create") != 0)
        return 0;

    r = RegCreateKeyA(HKEY_LOCAL_MACHINE, GAME_KEY, &h);
    printf("  RegCreateKeyA   HKLM\\%s (the game's call): %s\n", GAME_KEY, result(r));
    if (r == ERROR_SUCCESS)
        RegCloseKey(h);

    for (i = 0; i < sizeof MASKS / sizeof MASKS[0]; i++) {
        r = RegCreateKeyExA(HKEY_LOCAL_MACHINE, GAME_KEY, 0, NULL, REG_OPTION_NON_VOLATILE,
                            MASKS[i].mask, NULL, &h, &disposition);
        printf("  RegCreateKeyExA HKLM\\%s (%s, 0x%08lX): %s%s\n", GAME_KEY, MASKS[i].name,
               (unsigned long)MASKS[i].mask, result(r), r == ERROR_SUCCESS ?
               (disposition == REG_CREATED_NEW_KEY ? ", created" : ", existed") : "");
        if (r == ERROR_SUCCESS)
            RegCloseKey(h);
    }

    sprintf(path, "%s\\%s", GAME_KEY, FOLDERS[0]);
    r = RegCreateKeyA(HKEY_LOCAL_MACHINE, path, &h);
    printf("  RegCreateKeyA   HKLM\\%s (the game's call): %s\n", path, result(r));
    if (r == ERROR_SUCCESS)
        RegCloseKey(h);
    return 0;
}
