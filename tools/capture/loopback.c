/* loopback.c: record what this PC plays (its default sound output) into a WAV file.

   Windows' sound system (WASAPI) can hand a program a copy of everything it mixes for a sound
   output: "loopback" capture. This tool asks for that copy from the default output and writes it
   as 16-bit PCM, at the output's own sample rate and channel count (usually 48 kHz stereo). The
   capture tools use it to record the sound of a game run (tools/port/run_game.py).

   It records every program's sound, not only the game's: picking one program needs Windows 10
   build 20348 or later. So a run should have no other program making sounds.

   Loopback capture delivers nothing while nothing plays, which would leave holes in the time
   line. The tool therefore plays silence on the same output for as long as it records, which
   keeps Windows' mixer running and the recording continuous.

   Usage:
       loopback OUT.wav SECONDS   records for SECONDS
       loopback OUT.wav           records until its input ends or receives a line "q"
                                  (how run_game.py stops it), or until Ctrl+C
   It prints "recording" once the capture runs, and at the end the length, the peak level and the
   loudness (RMS) in dB below full scale, and how many times Windows reported lost samples.
   Exit code 0 when the file was written.

   Build: .venv\Scripts\python.exe -I port\build.py tools  (into port\build\loopback.exe) */
#define _CRT_SECURE_NO_WARNINGS
#define COBJMACROS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmreg.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* the COM class and interfaces used, written out here so that no extra library is needed */
static const GUID CLSID_Enumerator =
    {0xBCDE0395, 0xE52F, 0x467C, {0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E}};
static const GUID IID_Enumerator =
    {0xA95664D2, 0x9614, 0x4F35, {0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6}};
static const GUID IID_Client =
    {0x1CB9AD4C, 0xDBFA, 0x4C32, {0xB1, 0x78, 0xC2, 0xF5, 0x68, 0xA7, 0x03, 0xB2}};
static const GUID IID_Capture =
    {0xC8ADBD64, 0xE71E, 0x48A0, {0xA4, 0xDE, 0x18, 0x5C, 0x39, 0x5C, 0xD3, 0x17}};
static const GUID IID_Render =
    {0xF294ACFC, 0x3146, 0x4483, {0xA7, 0xBF, 0xAD, 0xDC, 0xA7, 0xC2, 0x60, 0xE2}};
static const GUID SUBTYPE_FLOAT =
    {0x00000003, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71}};
static const GUID SUBTYPE_PCM =
    {0x00000001, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71}};

#define BUFFER_100NS 10000000   /* Windows' buffers: 1 s */

static volatile LONG g_stop;

static BOOL WINAPI on_ctrl(DWORD type)
{
    (void)type;
    InterlockedExchange(&g_stop, 1);
    return TRUE;
}

/* Waits for the end of the input or a line starting with "q". */
static DWORD WINAPI watch_input(LPVOID unused)
{
    char line[64];

    (void)unused;
    while (fgets(line, sizeof line, stdin))
        if (line[0] == 'q' || line[0] == 'Q')
            break;
    InterlockedExchange(&g_stop, 1);
    return 0;
}

static void put16(BYTE *p, DWORD v)
{
    p[0] = (BYTE)v;
    p[1] = (BYTE)(v >> 8);
}

static void put32(BYTE *p, DWORD v)
{
    put16(p, v & 0xFFFF);
    put16(p + 2, v >> 16);
}

static void wav_header(BYTE *h, DWORD rate, WORD channels, DWORD data_bytes)
{
    memcpy(h, "RIFF", 4);
    put32(h + 4, 36 + data_bytes);
    memcpy(h + 8, "WAVEfmt ", 8);
    put32(h + 16, 16);
    put16(h + 20, WAVE_FORMAT_PCM);
    put16(h + 22, channels);
    put32(h + 24, rate);
    put32(h + 28, rate * channels * 2);
    put16(h + 32, (DWORD)channels * 2);
    put16(h + 34, 16);
    memcpy(h + 36, "data", 4);
    put32(h + 40, data_bytes);
}

static int fail(const char *what, HRESULT hr)
{
    fprintf(stderr, "loopback: %s failed (0x%08lX)\n", what, (unsigned long)hr);
    return 1;
}

int main(int argc, char **argv)
{
    IMMDeviceEnumerator *enumerator = NULL;
    IMMDevice *device = NULL;
    IAudioClient *capture = NULL, *render = NULL;
    IAudioCaptureClient *capture_client = NULL;
    IAudioRenderClient *render_client = NULL;
    WAVEFORMATEX *mix = NULL;
    WAVEFORMATEXTENSIBLE *ext;
    UINT32 render_frames = 0, padding, packet, frames, i, count;
    DWORD flags, data_bytes = 0, start, limit_ms = 0;
    unsigned __int64 squares = 0, samples = 0;
    int is_float, peak = 0, gaps = 0;
    double gap_at[8];   /* when the first lost samples were reported, in s */
    short *out = NULL;
    size_t out_size = 0;
    BYTE header[44], *data;
    HRESULT hr;
    FILE *f;

    if (argc < 2 || argc > 3) {
        printf("usage: loopback OUT.wav [SECONDS]\n");
        return 2;
    }
    if (argc == 3)
        limit_ms = (DWORD)(atof(argv[2]) * 1000);

    hr = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    if (FAILED(hr))
        return fail("CoInitializeEx", hr);
    hr = CoCreateInstance(&CLSID_Enumerator, NULL, CLSCTX_ALL, &IID_Enumerator,
                          (void **)&enumerator);
    if (FAILED(hr))
        return fail("creating the device list", hr);
    hr = IMMDeviceEnumerator_GetDefaultAudioEndpoint(enumerator, eRender, eConsole, &device);
    if (FAILED(hr))
        return fail("finding the default sound output", hr);
    hr = IMMDevice_Activate(device, &IID_Client, CLSCTX_ALL, NULL, (void **)&capture);
    if (FAILED(hr))
        return fail("opening the sound output", hr);
    hr = IAudioClient_GetMixFormat(capture, &mix);
    if (FAILED(hr))
        return fail("reading the mixer's format", hr);
    ext = (WAVEFORMATEXTENSIBLE *)mix;
    is_float = mix->wFormatTag == WAVE_FORMAT_IEEE_FLOAT ||
               (mix->wFormatTag == WAVE_FORMAT_EXTENSIBLE &&
                IsEqualGUID(&ext->SubFormat, &SUBTYPE_FLOAT));
    if (!(is_float && mix->wBitsPerSample == 32) &&
        !(mix->wBitsPerSample == 16 && (mix->wFormatTag == WAVE_FORMAT_PCM ||
          (mix->wFormatTag == WAVE_FORMAT_EXTENSIBLE &&
           IsEqualGUID(&ext->SubFormat, &SUBTYPE_PCM))))) {
        fprintf(stderr, "loopback: the mixer works in a format this tool does not read "
                "(tag 0x%04X, %u bits)\n", mix->wFormatTag, mix->wBitsPerSample);
        return 1;
    }

    /* the copy of what the output plays */
    hr = IAudioClient_Initialize(capture, AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK,
                                 BUFFER_100NS, 0, mix, NULL);
    if (FAILED(hr))
        return fail("starting the loopback capture", hr);
    hr = IAudioClient_GetService(capture, &IID_Capture, (void **)&capture_client);
    if (FAILED(hr))
        return fail("getting the capture service", hr);

    /* silence of our own, so that the mixer never stops (see the top of this file) */
    hr = IMMDevice_Activate(device, &IID_Client, CLSCTX_ALL, NULL, (void **)&render);
    if (SUCCEEDED(hr))
        hr = IAudioClient_Initialize(render, AUDCLNT_SHAREMODE_SHARED, 0, BUFFER_100NS, 0, mix,
                                     NULL);
    if (SUCCEEDED(hr))
        hr = IAudioClient_GetBufferSize(render, &render_frames);
    if (SUCCEEDED(hr))
        hr = IAudioClient_GetService(render, &IID_Render, (void **)&render_client);
    if (SUCCEEDED(hr))
        hr = IAudioRenderClient_GetBuffer(render_client, render_frames, &data);
    if (SUCCEEDED(hr))
        hr = IAudioRenderClient_ReleaseBuffer(render_client, render_frames,
                                              AUDCLNT_BUFFERFLAGS_SILENT);
    if (FAILED(hr))
        return fail("starting the silence", hr);

    f = fopen(argv[1], "wb");
    if (!f) {
        fprintf(stderr, "loopback: cannot write %s\n", argv[1]);
        return 1;
    }
    memset(header, 0, sizeof header);
    fwrite(header, 1, sizeof header, f);   /* filled in at the end */

    SetConsoleCtrlHandler(on_ctrl, TRUE);
    if (!limit_ms)
        CloseHandle(CreateThread(NULL, 0, watch_input, NULL, 0, NULL));
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_ABOVE_NORMAL);
    hr = IAudioClient_Start(render);
    if (SUCCEEDED(hr))
        hr = IAudioClient_Start(capture);
    if (FAILED(hr))
        return fail("starting", hr);
    start = GetTickCount();
    printf("recording %s: %lu Hz, %u channels\n", argv[1], mix->nSamplesPerSec,
           mix->nChannels);
    fflush(stdout);

    while (!g_stop && (!limit_ms || GetTickCount() - start < limit_ms)) {
        Sleep(10);
        if (SUCCEEDED(IAudioClient_GetCurrentPadding(render, &padding)) &&
            padding < render_frames &&
            SUCCEEDED(IAudioRenderClient_GetBuffer(render_client, render_frames - padding, &data)))
            IAudioRenderClient_ReleaseBuffer(render_client, render_frames - padding,
                                             AUDCLNT_BUFFERFLAGS_SILENT);
        while (SUCCEEDED(IAudioCaptureClient_GetNextPacketSize(capture_client, &packet)) &&
               packet) {
            hr = IAudioCaptureClient_GetBuffer(capture_client, &data, &frames, &flags, NULL,
                                               NULL);
            if (FAILED(hr))
                break;
            /* Windows marks the first packet of a capture this way too: only later ones count */
            if ((flags & AUDCLNT_BUFFERFLAGS_DATA_DISCONTINUITY) && samples) {
                if (gaps < 8)
                    gap_at[gaps] = (double)samples / mix->nChannels / mix->nSamplesPerSec;
                gaps++;
            }
            count = frames * mix->nChannels;
            if (count * sizeof(short) > out_size) {
                out_size = count * sizeof(short) * 2;
                out = (short *)realloc(out, out_size);
                if (!out) {
                    fprintf(stderr, "loopback: out of memory\n");
                    return 1;
                }
            }
            for (i = 0; i < count; i++) {
                int v;
                if (flags & AUDCLNT_BUFFERFLAGS_SILENT)
                    v = 0;
                else if (is_float) {
                    float x = ((const float *)data)[i] * 32767.0f;
                    x += x < 0 ? -0.5f : 0.5f;
                    v = x > 32767.0f ? 32767 : x < -32768.0f ? -32768 : (int)x;
                } else
                    v = ((const short *)data)[i];
                out[i] = (short)v;
                if (abs(v) > peak)
                    peak = abs(v);
                squares += (unsigned __int64)((__int64)v * v);
            }
            samples += count;
            IAudioCaptureClient_ReleaseBuffer(capture_client, frames);
            if (fwrite(out, sizeof(short), count, f) != count) {
                fprintf(stderr, "loopback: cannot write %s\n", argv[1]);
                return 1;
            }
            data_bytes += count * (DWORD)sizeof(short);
        }
    }
    IAudioClient_Stop(capture);
    IAudioClient_Stop(render);

    wav_header(header, mix->nSamplesPerSec, mix->nChannels, data_bytes);
    if (fseek(f, 0, SEEK_SET) || fwrite(header, 1, sizeof header, f) != sizeof header ||
        fclose(f)) {
        fprintf(stderr, "loopback: cannot finish %s\n", argv[1]);
        return 1;
    }
    printf("recorded %.2f s; peak %.1f dB, loudness (RMS) %.1f dB below full scale; "
           "lost samples reported %d times\n",
           (double)samples / mix->nChannels / mix->nSamplesPerSec,
           peak ? 20 * log10(peak / 32768.0) : -99.0,
           samples && squares ? 10 * log10((double)squares / samples / (32768.0 * 32768.0)) : -99.0,
           gaps);
    if (gaps) {
        printf("lost samples reported at");
        for (i = 0; i < (UINT32)gaps && i < 8; i++)
            printf(" %.2f s", gap_at[i]);
        printf("%s (of the recording)\n", gaps > 8 ? " ..." : "");
    }
    CoTaskMemFree(mix);
    IAudioRenderClient_Release(render_client);
    IAudioClient_Release(render);
    IAudioCaptureClient_Release(capture_client);
    IAudioClient_Release(capture);
    IMMDevice_Release(device);
    IMMDeviceEnumerator_Release(enumerator);
    CoUninitialize();
    free(out);
    return 0;
}
