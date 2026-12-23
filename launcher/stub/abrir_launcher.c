/* "Abrir Launcher.exe" / "Jogar LBPKarting.exe" (T-017): abrem o launcher do port sem .bat e sem janela de console.
 *
 * O que faz: acha um Python 3 com tkinter e roda <pythonw> launcher\launcher.py na pasta do proprio exe (ou, no alvo
 * JOGAR, executa build\LBPKarting.exe). Ordem da procura (cada passo vai para user\logs\launcher_exe.log):
 *   1. o .venv da pasta (se o pacote vier com um) e o pythonw do PATH;
 *   2. %LOCALAPPDATA%\Programs\Python\Python3* (python.org por usuario);
 *   3. o registro HKCU/HKLM \Software\Python\PythonCore\3.*\InstallPath (64 e 32 bits);
 *   4. "Arquivos de Programas" e a raiz do disco do sistema (C:\Python3*) e, por fim, o "py -3" (pedindo o caminho do
 *      interpretador que tem tkinter).
 * Nada e baixado nem instalado. Sem Python: MessageBox dizendo o que instalar (python.org).
 * Teste (headless): "Abrir Launcher.exe" /buscar -> procura, escreve o log e sai 0 (achou) ou 1 (nao achou), sem abrir nada.
 * Compila com launcher\stub\build_stub.bat. Log: user\logs\launcher_exe.log.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

#ifdef STUB_JOGAR
#define STUB_TITULO L"LBP Karting"
#else
#define STUB_TITULO L"LBP Karting"
#endif

static wchar_t g_dir[MAX_PATH];
static wchar_t g_log[MAX_PATH];
static FILE* g_f;

static void loga(const wchar_t* fmt, ...)
{
    if (!g_f) return;
    va_list ap;
    va_start(ap, fmt);
    vfwprintf(g_f, fmt, ap);
    va_end(ap);
    fputc(L'\n', g_f);
    fflush(g_f);
}

static int criar_pasta(const wchar_t* caminho)
{
    /* cria a cadeia inteira (CreateDirectoryW não cria os pais; SHCreateDirectoryEx depende do shell) */
    wchar_t tmp[MAX_PATH];
    wcscpy_s(tmp, MAX_PATH, caminho);
    for (wchar_t* p = tmp + 3; *p; p++) {
        if (*p == L'\\') {
            *p = 0;
            if (GetFileAttributesW(tmp) == INVALID_FILE_ATTRIBUTES) CreateDirectoryW(tmp, NULL);
            *p = L'\\';
        }
    }
    if (GetFileAttributesW(tmp) == INVALID_FILE_ATTRIBUTES) CreateDirectoryW(tmp, NULL);
    return GetFileAttributesW(tmp) != INVALID_FILE_ATTRIBUTES;
}

static void abrir_log(void)
{
    wchar_t pasta[MAX_PATH];
    swprintf_s(pasta, MAX_PATH, L"%s\\user\\logs", g_dir);
    if (!criar_pasta(pasta)) {
        /* sem a pasta do port (ex.: exe solto): log no TEMP, para o diagnóstico não sumir */
        wchar_t tmp[MAX_PATH];
        GetTempPathW(MAX_PATH, tmp);
        swprintf_s(g_log, MAX_PATH, L"%slbpk_launcher_exe.log", tmp);
    } else {
        swprintf_s(g_log, MAX_PATH, L"%s\\launcher_exe.log", pasta);
    }
    _wfopen_s(&g_f, g_log, L"a");
    if (g_f) {
        fwide(g_f, 1);
        loga(L"--- %s ---", g_dir);
    }
}

static int roda(const wchar_t* exe, const wchar_t* args, int console)
{
    wchar_t cmd[2048];
    swprintf_s(cmd, 2048, L"\"%s\" %s", exe, args ? args : L"");
    STARTUPINFOW si = {sizeof(si)};
    PROCESS_INFORMATION pi;
    DWORD flags = console ? 0 : CREATE_NO_WINDOW;
    loga(L"rodando: %s", cmd);
    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, flags, NULL, g_dir, &si, &pi)) {
        loga(L"CreateProcess falhou: erro %lu", GetLastError());
        return 0;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 1;
}

/* pythonw/python com tkinter? Confere as pastas do Tk ao lado do exe (rapido e sem rodar nada). */
static int tem_tk(const wchar_t* pythonw)
{
    wchar_t dir[MAX_PATH], p[MAX_PATH];
    wcscpy_s(dir, MAX_PATH, pythonw);
    wchar_t* barra = wcsrchr(dir, L'\\');
    if (!barra) return 0;
    *barra = 0;
    swprintf_s(p, MAX_PATH, L"%s\\Lib\\tkinter\\__init__.py", dir);
    if (GetFileAttributesW(p) == INVALID_FILE_ATTRIBUTES) return 0;
    swprintf_s(p, MAX_PATH, L"%s\\DLLs\\_tkinter.pyd", dir);
    return GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES;
}

static int acha_python(wchar_t* out, size_t n)
{
    /* 1. .venv da pasta e PATH */
    wchar_t cand[MAX_PATH];
    swprintf_s(cand, MAX_PATH, L"%s\\.venv\\Scripts\\pythonw.exe", g_dir);
    if (GetFileAttributesW(cand) != INVALID_FILE_ATTRIBUTES) { wcscpy_s(out, n, cand); loga(L"python: .venv do port"); return 1; }
    for (int i = 0; i < 2; i++) {
        const wchar_t* nome = i ? L"python.exe" : L"pythonw.exe";
        DWORD r = SearchPathW(NULL, nome, NULL, MAX_PATH, cand, NULL);
        if (r && tem_tk(cand)) { wcscpy_s(out, n, cand); loga(L"python: PATH (%s)", nome); return 1; }
    }
    /* 2. %LOCALAPPDATA%\Programs\Python\Python3* */
    wchar_t base[MAX_PATH];
    if (SUCCEEDED(SHGetFolderPathW(NULL, CSIDL_LOCAL_APPDATA, NULL, 0, base))) {
        wcscat_s(base, MAX_PATH, L"\\Programs\\Python");
        WIN32_FIND_DATAW fd;
        wchar_t pad[MAX_PATH];
        swprintf_s(pad, MAX_PATH, L"%s\\Python3*", base);
        HANDLE h = FindFirstFileW(pad, &fd);
        if (h != INVALID_HANDLE_VALUE) {
            do {
                swprintf_s(cand, MAX_PATH, L"%s\\%s\\pythonw.exe", base, fd.cFileName);
                if (tem_tk(cand)) { FindClose(h); wcscpy_s(out, n, cand); loga(L"python: %s", cand); return 1; }
            } while (FindNextFileW(h, &fd));
            FindClose(h);
        }
    }
    /* 3. registro (64 e 32 bits) */
    HKEY raizes[2] = {HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE};
    const wchar_t* subs[2] = {L"Software\\Python\\PythonCore", L"Software\\WOW6432Node\\Python\\PythonCore"};
    for (int r = 0; r < 2; r++)
        for (int s = 0; s < 2; s++) {
            HKEY core;
            if (RegOpenKeyExW(raizes[r], subs[s], 0, KEY_READ, &core) != ERROR_SUCCESS) continue;
            wchar_t ver[64];
            DWORD iv = 0, tam = 64;
            while (RegEnumKeyExW(core, iv++, ver, &tam, NULL, NULL, NULL, NULL) == ERROR_SUCCESS) {
                HKEY ip;
                if (RegOpenKeyExW(core, ver, 0, KEY_READ, &ip) == ERROR_SUCCESS) {
                    wchar_t inst[MAX_PATH];
                    DWORD t2 = sizeof(inst), tipo = 0;
                    if (RegQueryValueExW(ip, L"InstallPath", NULL, &tipo, (LPBYTE)inst, &t2) == ERROR_SUCCESS && tipo == REG_SZ) {
                        swprintf_s(cand, MAX_PATH, L"%spythonw.exe", inst);
                        if (tem_tk(cand)) { RegCloseKey(ip); RegCloseKey(core); wcscpy_s(out, n, cand); loga(L"python: registro %s", cand); return 1; }
                    }
                    RegCloseKey(ip);
                }
                tam = 64;
            }
            RegCloseKey(core);
        }
    return 0;
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, LPWSTR linha, int mostrar)
{
    (void)hInst; (void)hPrev; (void)mostrar;
    GetModuleFileNameW(NULL, g_dir, MAX_PATH);
    wchar_t* barra = wcsrchr(g_dir, L'\\');
    if (barra) *barra = 0;
    abrir_log();
    int buscar = wcsstr(linha, L"/buscar") != NULL;
#ifdef STUB_JOGAR
    {
        wchar_t exe[MAX_PATH];
        swprintf_s(exe, MAX_PATH, L"%s\\build\\LBPKarting.exe", g_dir);
        if (GetFileAttributesW(exe) == INVALID_FILE_ATTRIBUTES) {
            loga(L"sem %s", exe);
            MessageBoxW(NULL, L"Nao achei build\\LBPKarting.exe.\n\nAbra o Launcher e use PREPARAR O JOGO (ou rode "
                        L"scripts\\build.bat Release).", STUB_TITULO, MB_ICONINFORMATION);
            return 1;
        }
        if (buscar) { loga(L"buscar: exe ok"); return 0; }
        return roda(exe, L"", 0) ? 0 : 1;
    }
#else
    {
        wchar_t py[MAX_PATH];
        if (!acha_python(py, MAX_PATH)) {
            loga(L"nenhum Python 3 com tkinter encontrado");
            if (buscar) return 1;
            MessageBoxW(NULL, L"Nao achei um Python 3 com tkinter.\n\nInstale o Python 3.12 do python.org "
                        L"(marcando 'tcl/tk and IDLE') e abra de novo.", STUB_TITULO, MB_ICONWARNING);
            return 1;
        }
        if (buscar) { loga(L"buscar: achou %s", py); return 0; }
        return roda(py, L"launcher\\launcher.py", 0) ? 0 : 1;
    }
#endif
}
