/* KH Control.exe: runs app.py inside this program, so Windows shows its own name and icon in the taskbar and firewall. */
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>
typedef int (*main_t)(int, wchar_t **);

static int fail(const wchar_t *what) { MessageBoxW(NULL, what, L"KH Control", MB_ICONERROR); return 1; }

int WINAPI wWinMain(HINSTANCE me, HINSTANCE old, PWSTR line, int show) {
    static wchar_t dir[4096], dll[4200], app[4200]; wchar_t *args[64]; int n, k = 0;
    if (!GetModuleFileNameW(NULL, dir, 4096)) return fail(L"KH Control couldn't find its own folder.");
    wchar_t **in = CommandLineToArgvW(GetCommandLineW(), &n);
    args[k++] = _wcsdup(dir); *wcsrchr(dir, L'\\') = 0;
    swprintf(dll, 4200, L"%ls\\python\\python313.dll", dir); swprintf(app, 4200, L"%ls\\app\\app.py", dir);
    HMODULE py = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    main_t run = py ? (main_t)(void *)GetProcAddress(py, "Py_Main") : NULL;
    if (!run) return fail(L"Some of KH Control's files are missing. Please install it again.");
    args[k++] = app; for (int i = 1; i < n && k < 63; i++) args[k++] = in[i];
    args[k] = NULL; return run(k, args);
}
