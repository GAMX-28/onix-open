/*
 * Onix.exe: Ónix como app de Windows de verdad.
 *
 * - Si Ónix ya está abierto: le avisa que abra su menú y se cierra al instante (sin cargar Python).
 * - Si no: carga Python DENTRO de este mismo proceso (con el entorno .venv de Ónix) y corre app.py.
 *   Así en la barra de tareas y en el Administrador de tareas sale "Ónix" con su icono, no "Python".
 * - Si algo de Python no está donde debe, cae al arranque de siempre (.venv\Scripts\pythonw.exe app.py).
 *
 * Modos:  Onix.exe              lo abriste tú: abre Ónix (o su menú si ya estaba abierto)
 *         Onix.exe --inicio     arranque con Windows: sin abrir el menú
 *         Onix.exe --reiniciar  reinicio: espera a que se cierre el anterior (lo hace app.py)
 *         Onix.exe otra.py ...  se comporta como pythonw (para scripts y subprocesos)
 *
 * Compilar (Linux):  ver construir.sh
 *
 * Con -DARRIBA sale OnixArriba.exe: el mismo lanzador con uiAccess, para que la isla quede encima de todo en Windows.
 * Ese vive en C:\Program Files\Onix\Onix.exe (lo pone INSTALAR_ENCIMA.bat, firmado con una llave que se borra al
 * firmar) y lee de raiz.txt dónde está Ónix (C:\dev\onix). Como el código de Python sigue en C:\dev\onix, las
 * actualizaciones no tocan Program Files ni piden permiso: solo se reinstala si cambia este lanzador.
 * Windows no deja abrir un exe con uiAccess con CreateProcess (error 740): aquí todo se abre con ShellExecuteEx, y lo
 * que el proceso padre le pasaba al hijo por variables de entorno va en la línea de comandos (--hijo T0 REVIVIDO).
 */
#include <windows.h>
#include <shellapi.h>
#ifdef ARRIBA
#include <objbase.h>
#include <sddl.h>
#include <aclapi.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define LARGO 2048
typedef int (*PyMainFn)(int, wchar_t **);

static wchar_t raiz[LARGO];        /* carpeta de Onix.exe: C:\dev\onix */
static wchar_t yo[LARGO];          /* ruta completa de Onix.exe */

static void unir(wchar_t *out, const wchar_t *a, const wchar_t *b) {
    _snwprintf(out, LARGO - 1, L"%ls\\%ls", a, b);
    out[LARGO - 1] = 0;
}

static int existe(const wchar_t *ruta) {
    DWORD a = GetFileAttributesW(ruta);
    return a != INVALID_FILE_ATTRIBUTES;
}

static void error(const wchar_t *texto) {
    MessageBoxW(NULL, texto, L"\x00D3nix", MB_OK | MB_ICONWARNING);
}

/* ---------------------------------------------------------------- ¿ya está abierto? */
static int ya_abierto(void) {
    HANDLE m = OpenMutexW(SYNCHRONIZE, FALSE, L"Onix_instancia_unica");
    if (!m) return 0;
    CloseHandle(m);
    return 1;
}

static void pedir_menu(void) {
    /* deja que el Ónix abierto ponga su ventana al frente (Windows solo se lo deja a quien diste clic) */
    AllowSetForegroundWindow(ASFW_ANY);
    HANDLE e = OpenEventW(EVENT_MODIFY_STATE, FALSE, L"Onix_mostrar_menu");
    if (e) {
        SetEvent(e);
        CloseHandle(e);
    }
}

#ifdef ARRIBA
/* ---------------------------------------------------------------- solo OnixArriba.exe */
/* Un proceso con uiAccess queda un escalón de integridad arriba del tuyo, y así REINICIAR.bat, el vigilante y el
   Administrador de tareas ya no lo podían cerrar. Se baja la etiqueta del proceso a la normal: lo cierra quien antes
   lo cerraba. */
static void bajar_etiqueta(void) {
    PSECURITY_DESCRIPTOR sd = NULL;
    if (!ConvertStringSecurityDescriptorToSecurityDescriptorW(L"S:(ML;;NW;;;ME)", SDDL_REVISION_1, &sd, NULL)) return;
    PACL sacl = NULL;
    BOOL hay = FALSE, por_omision = FALSE;
    if (GetSecurityDescriptorSacl(sd, &hay, &sacl, &por_omision) && hay && sacl)
        SetSecurityInfo(GetCurrentProcess(), SE_KERNEL_OBJECT, LABEL_SECURITY_INFORMATION, NULL, NULL, NULL, sacl);
    LocalFree(sd);
}

/* raiz.txt, junto a este exe: la carpeta de Ónix (una línea, UTF-8). Solo un administrador lo puede cambiar. */
static int leer_raiz(void) {
    wchar_t carpeta[LARGO], archivo[LARGO];
    wcscpy(carpeta, yo);
    wchar_t *b = wcsrchr(carpeta, L'\\');
    if (b) *b = 0;
    unir(archivo, carpeta, L"raiz.txt");
    HANDLE f = CreateFileW(archivo, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return 0;
    char buf[LARGO];
    DWORD n = 0;
    ReadFile(f, buf, sizeof(buf) - 1, &n, NULL);
    CloseHandle(f);
    buf[n] = 0;
    char *p = buf;
    if ((unsigned char)p[0] == 0xEF && (unsigned char)p[1] == 0xBB && (unsigned char)p[2] == 0xBF) p += 3;
    char *fin = p + strlen(p);
    while (fin > p && (fin[-1] == '\r' || fin[-1] == '\n' || fin[-1] == ' ' || fin[-1] == '\\')) *--fin = 0;
    if (!*p) return 0;
    MultiByteToWideChar(CP_UTF8, 0, p, -1, raiz, LARGO);
    wchar_t app_py[LARGO];
    unir(app_py, raiz, L"app.py");
    return existe(app_py);
}

/* Se abre a sí mismo como hijo: --hijo T0 REVIVIDO y luego tus argumentos. */
static HANDLE abrir_hijo(const wchar_t *t0, int revivido, int argc, wchar_t **argv) {
    static wchar_t params[LARGO * 2];
    _snwprintf(params, LARGO * 2 - 1, L"--hijo \"%ls\" %d", (t0 && *t0) ? t0 : L"-", revivido);
    for (int i = 0; i < argc; i++) {
        wcsncat(params, L" \"", LARGO * 2 - wcslen(params) - 1);
        wcsncat(params, argv[i], LARGO * 2 - wcslen(params) - 1);
        wcsncat(params, L"\"", LARGO * 2 - wcslen(params) - 1);
    }
    SHELLEXECUTEINFOW sei;
    ZeroMemory(&sei, sizeof(sei));
    sei.cbSize = sizeof(sei);
    sei.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_FLAG_NO_UI | SEE_MASK_NOASYNC;
    sei.lpVerb = L"open";
    sei.lpFile = yo;
    sei.lpParameters = params;
    sei.lpDirectory = raiz;
    sei.nShow = SW_SHOWNORMAL;
    if (!ShellExecuteExW(&sei) || !sei.hProcess) return NULL;
    return sei.hProcess;
}
#endif

/* ---------------------------------------------------------------- pyvenv.cfg */
static int leer_cfg(const wchar_t *archivo, wchar_t *home, int *mayor, int *menor) {
    HANDLE f = CreateFileW(archivo, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return 0;
    char buf[8192];
    DWORD n = 0;
    ReadFile(f, buf, sizeof(buf) - 1, &n, NULL);
    CloseHandle(f);
    buf[n] = 0;
    home[0] = 0;
    *mayor = *menor = 0;
    char *linea = strtok(buf, "\r\n");
    while (linea) {
        char *igual = strchr(linea, '=');
        if (igual) {
            char clave[64] = {0};
            int k = 0;
            for (char *p = linea; p < igual && k < 63; p++)
                if (*p != ' ' && *p != '\t') clave[k++] = *p;
            char *valor = igual + 1;
            while (*valor == ' ' || *valor == '\t') valor++;
            char *fin = valor + strlen(valor);
            while (fin > valor && (fin[-1] == ' ' || fin[-1] == '\t')) *--fin = 0;
            if (_stricmp(clave, "home") == 0)
                MultiByteToWideChar(CP_UTF8, 0, valor, -1, home, LARGO);
            else if ((_stricmp(clave, "version") == 0 || _stricmp(clave, "version_info") == 0) && !*mayor)
                sscanf(valor, "%d.%d", mayor, menor);
        }
        linea = strtok(NULL, "\r\n");
    }
    size_t l = wcslen(home);
    while (l > 0 && (home[l - 1] == L'\\' || home[l - 1] == L'/')) home[--l] = 0;
    return home[0] != 0;
}

/* ---------------------------------------------------------------- plan B: el arranque de siempre */
static int arranque_clasico(int argc, wchar_t **argv) {
    wchar_t pyw[LARGO], app[LARGO], cmd[LARGO * 2];
    unir(pyw, raiz, L".venv\\Scripts\\pythonw.exe");
    unir(app, raiz, L"app.py");
    if (!existe(pyw)) {
        error(L"Falta el entorno de \x00D3nix (la carpeta .venv). Corre INSTALAR.bat en C:\\dev\\onix.");
        return 1;
    }
    _snwprintf(cmd, LARGO * 2 - 1, L"\"%ls\" \"%ls\"", pyw, app);
    for (int i = 1; i < argc; i++) {
        wcsncat(cmd, L" \"", LARGO * 2 - wcslen(cmd) - 1);
        wcsncat(cmd, argv[i], LARGO * 2 - wcslen(cmd) - 1);
        wcsncat(cmd, L"\"", LARGO * 2 - wcslen(cmd) - 1);
    }
    STARTUPINFOW si;
    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES;              /* sin manijas de consola, igual que el modo normal */
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(pyw, cmd, NULL, NULL, FALSE, 0, NULL, raiz, &si, &pi)) {
        error(L"No pude abrir \x00D3nix. Revisa C:\\dev\\onix\\onix.log");
        return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}

static int es_modo_app(int argc, wchar_t **argv) {
    if (argc < 2) return 1;
    return wcscmp(argv[1], L"--inicio") == 0 || wcscmp(argv[1], L"--reiniciar") == 0 ||
           wcscmp(argv[1], L"--menu") == 0;
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, LPWSTR linea, int mostrar) {
    (void)inst; (void)prev; (void)linea; (void)mostrar;
    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return 1;

    GetModuleFileNameW(NULL, yo, LARGO);
#ifdef ARRIBA
    bajar_etiqueta();
    if (!leer_raiz()) {
        error(L"No encuentro \x00D3nix. Corre INSTALAR_ENCIMA.bat otra vez desde la carpeta de \x00D3nix.");
        return 1;
    }
    int soy_hijo = 0;
    if (argc >= 4 && wcscmp(argv[1], L"--hijo") == 0) {   /* lo abrió el padre: lo de las variables viene aquí */
        soy_hijo = 1;
        if (wcscmp(argv[2], L"-") != 0) SetEnvironmentVariableW(L"ONIX_T0", argv[2]);
        if (wcscmp(argv[3], L"1") == 0) SetEnvironmentVariableW(L"ONIX_REVIVIDO", L"1");
        argv[3] = argv[0];
        argv += 3;
        argc -= 3;
    }
#else
    wcscpy(raiz, yo);
    wchar_t *barra = wcsrchr(raiz, L'\\');
    if (barra) *barra = 0;
    int soy_hijo = GetEnvironmentVariableW(L"ONIX_HIJO", NULL, 0) != 0;
#endif

    int app = es_modo_app(argc, argv);
    int reinicio = argc >= 2 && wcscmp(argv[1], L"--reiniciar") == 0;

    /* Ya abierto: abre su menú y listo. Esto es lo que hace que el icono responda al instante. */
    if (app && !reinicio && ya_abierto()) {
        if (argc < 2 || wcscmp(argv[1], L"--inicio") != 0) pedir_menu();
        return 0;
    }

    /* Como app: Python corre en un proceso hijo limpio (sin manijas de consola heredadas de quien lo
       abrió, igual que el pythonw del .venv). Este se cierra en cuanto el hijo arranca. */
    if (app && !soy_hijo) {
        if (!GetEnvironmentVariableW(L"ONIX_T0", NULL, 0)) {     /* desde el clic, para medir el arranque */
            FILETIME ft;
            GetSystemTimeAsFileTime(&ft);
            ULONGLONG t = ((ULONGLONG)ft.dwHighDateTime << 32) | ft.dwLowDateTime;
            wchar_t t0[64];
            _snwprintf(t0, 63, L"%.3f", (double)(t - 116444736000000000ULL) / 1e7);
            SetEnvironmentVariableW(L"ONIX_T0", t0);
        }
#ifdef ARRIBA
        CoInitializeEx(NULL, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
        wchar_t t0[64] = {0};
        GetEnvironmentVariableW(L"ONIX_T0", t0, 63);
        HANDLE proc = abrir_hijo(t0, 0, argc - 1, argv + 1);
        if (proc) {
            AllowSetForegroundWindow(GetProcessId(proc));
            DWORD std[3] = {STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE};
            for (int k = 0; k < 3; k++) {
                HANDLE h = GetStdHandle(std[k]);
                if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h);
                SetStdHandle(std[k], NULL);
            }
            int rapidos = 0;                        /* el mismo vigilante que abajo */
            wchar_t *reiniciar[1] = {L"--reiniciar"};
            for (;;) {
                DWORD inicio = GetTickCount();
                WaitForSingleObject(proc, INFINITE);
                DWORD codigo = 0;
                GetExitCodeProcess(proc, &codigo);
                CloseHandle(proc);
                if (codigo == 0) return 0;
                if (GetTickCount() - inicio < 30000) {
                    if (++rapidos >= 3) return (int)codigo;
                } else {
                    rapidos = 0;
                }
                Sleep(4000);
                proc = abrir_hijo(L"-", 1, 1, reiniciar);
                if (!proc) return (int)codigo;
            }
        }
        /* no se pudo: sigue en este mismo proceso */
#else
        SetEnvironmentVariableW(L"ONIX_HIJO", L"1");
        STARTUPINFOW si;
        ZeroMemory(&si, sizeof(si));
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESTDHANDLES;          /* manijas vacías a propósito */
        PROCESS_INFORMATION pi;
        wchar_t *cmd = _wcsdup(GetCommandLineW());
        if (CreateProcessW(yo, cmd, NULL, NULL, FALSE, 0, NULL, raiz, &si, &pi)) {
            AllowSetForegroundWindow(pi.dwProcessId);
            CloseHandle(pi.hThread);
            /* El vigilante se queda vivo: que no se quede con las manijas que heredó de quien lo abrió (un .bat
               con su salida a un archivo dejaba ese archivo agarrado y la siguiente actualización ya no arrancaba). */
            DWORD std[3] = {STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE};
            for (int k = 0; k < 3; k++) {
                HANDLE h = GetStdHandle(std[k]);
                if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h);
                SetStdHandle(std[k], NULL);
            }
            /* Vigilante: si Ónix se cierra por un error (no porque lo cerraste o se reinició), lo vuelve a
               abrir. Si se cae 3 veces seguidas recién abierto, se rinde para no entrar en un ciclo. */
            int rapidos = 0;
            for (;;) {
                DWORD inicio = GetTickCount();
                WaitForSingleObject(pi.hProcess, INFINITE);
                DWORD codigo = 0;
                GetExitCodeProcess(pi.hProcess, &codigo);
                CloseHandle(pi.hProcess);
                if (codigo == 0) return 0;              /* cerrado a propósito, o se reinició él solo */
                if (GetTickCount() - inicio < 30000) {
                    if (++rapidos >= 3) return (int)codigo;
                } else {
                    rapidos = 0;
                }
                Sleep(4000);                            /* si fue REINICIAR/QUITAR.bat, a este también lo cierran */
                wchar_t otra[LARGO + 32];
                _snwprintf(otra, LARGO + 31, L"\"%ls\" --reiniciar", yo);
                SetEnvironmentVariableW(L"ONIX_REVIVIDO", L"1");
                if (!CreateProcessW(yo, otra, NULL, NULL, FALSE, 0, NULL, raiz, &si, &pi)) return (int)codigo;
                CloseHandle(pi.hThread);
            }
        }
        free(cmd);                                  /* no se pudo: sigue en este mismo proceso */
#endif
    }
    SetEnvironmentVariableW(L"ONIX_HIJO", NULL);

    /* Python del entorno de Ónix */
    wchar_t venv[LARGO], cfg[LARGO], home[LARGO], dll[LARGO], os_py[LARGO], pyw[LARGO], sitio[LARGO];
    int mayor = 0, menor = 0;
    unir(venv, raiz, L".venv");
    unir(cfg, venv, L"pyvenv.cfg");
    unir(pyw, venv, L"Scripts\\pythonw.exe");
    unir(sitio, venv, L"Lib\\site-packages");
    if (!leer_cfg(cfg, home, &mayor, &menor) || mayor != 3 || !existe(sitio) || !existe(pyw))
        return app ? arranque_clasico(argc, argv) : 1;
    _snwprintf(dll, LARGO - 1, L"%ls\\python%d%d.dll", home, mayor, menor);
    unir(os_py, home, L"Lib\\os.py");
    if (!existe(dll) || !existe(os_py))
        return app ? arranque_clasico(argc, argv) : 1;

    SetDllDirectoryW(home);
    HMODULE py = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    PyMainFn Py_Main = py ? (PyMainFn)(void *)GetProcAddress(py, "Py_Main") : NULL;
    if (!Py_Main)
        return app ? arranque_clasico(argc, argv) : 1;

    /* Lo mismo que hace el pythonw.exe del .venv: con esto Python usa las librerías de Ónix */
    SetEnvironmentVariableW(L"__PYVENV_LAUNCHER__", pyw);

    if (!app) {                                   /* Onix.exe script.py ...: como pythonw */
        argv[0] = yo;
        return Py_Main(argc, argv);
    }

    /* para que app.py sepa que es la app */
    SetEnvironmentVariableW(L"ONIX_EXE", yo);
#ifdef ARRIBA
    SetEnvironmentVariableW(L"ONIX_ARRIBA", L"1");   /* ya viene de Program Files: que no se vuelva a pasar */
#endif
    SetCurrentDirectoryW(raiz);

    wchar_t app_py[LARGO];
    unir(app_py, raiz, L"app.py");
    wchar_t *args[8];
    int n = 0;
    args[n++] = yo;
    args[n++] = app_py;
    for (int i = 1; i < argc && n < 7; i++) args[n++] = argv[i];
    args[n] = NULL;
    return Py_Main(n, args);
}
