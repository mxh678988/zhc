/* 由 zhc 中文编译器生成，请勿手工修改 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
/* 目标 wasm32-wasi：Win32 面由内联垫片提供，不依赖 windows.h */
/* zhc wasm32-wasip1 垫片：把 ZHC 运行库用到的 Win32 面映射到 wasi-libc。
   由 zhc.py 在目标为 wasm32-wasi 时内联进中间 C，x86-64 目标不引用本文件。
   口径：UTF-8 <-> UTF-32（wchar_t 在 wasi 下为 4 字节）；桥一律不可用（无子进程）。 */
#ifndef ZHC_WASM_SHIM_H
#define ZHC_WASM_SHIM_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <wchar.h>
#include <sys/stat.h>
#include <time.h>
#include <wasi/api.h>

typedef int BOOL;
typedef unsigned int DWORD;
typedef unsigned int UINT;
typedef void* HANDLE;
typedef wchar_t* LPWSTR;
typedef const wchar_t* LPCWSTR;

#ifndef TRUE
#define TRUE 1
#endif
#ifndef FALSE
#define FALSE 0
#endif
#ifndef NULL
#define NULL ((void*)0)
#endif

#define CP_UTF8 65001
#define CP_ACP 0
#define MB_ERR_INVALID_CHARS 8
#define MB_OK 0
#define MB_ICONINFORMATION 64
#define STD_INPUT_HANDLE  ((DWORD)0xFFFFFFF6u)
#define STD_OUTPUT_HANDLE ((DWORD)0xFFFFFFF5u)
#define STD_ERROR_HANDLE  ((DWORD)0xFFFFFFF4u)
#define INVALID_FILE_ATTRIBUTES ((DWORD)0xFFFFFFFFu)
#define FILE_ATTRIBUTE_DIRECTORY 0x10u
#define FILE_ATTRIBUTE_NORMAL 0x80u
#define HANDLE_FLAG_INHERIT 1u
#define STARTF_USESTDHANDLES 0x100u
#define CREATE_NO_WINDOW 0x08000000u
#define WAIT_OBJECT_0 0u
#define WAIT_TIMEOUT 258u

typedef struct { DWORD nLength; void* lpSecurityDescriptor; BOOL bInheritHandle; } SECURITY_ATTRIBUTES;

typedef struct {
    DWORD cb;
    LPWSTR lpReserved;
    LPWSTR lpDesktop;
    LPWSTR lpTitle;
    DWORD dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
    unsigned short wShowWindow;
    unsigned short cbReserved2;
    unsigned char* lpReserved2;
    HANDLE hStdInput, hStdOutput, hStdError;
} STARTUPINFOW;

typedef struct { HANDLE hProcess, hThread; DWORD dwProcessId, dwThreadId; } PROCESS_INFORMATION;

#ifndef ZeroMemory
#define ZeroMemory(p, n) memset((void*)(p), 0, (size_t)(n))
#endif

/* ---- MSVC 安全 CRT -> wasi-libc ---- */
#define sprintf_s(buf, sz, ...) snprintf((char*)(buf), (size_t)(sz), __VA_ARGS__)
#define strcpy_s(dst, sz, src)  snprintf((char*)(dst), (size_t)(sz), "%s", (const char*)(src))
#define fopen_s(ppf, path, mode) ((*(ppf) = fopen((path), (mode))) ? 0 : 1)

#define _TRUNCATE ((size_t)-1)
#define _snprintf_s(buf, sz, cnt, ...) snprintf((char*)(buf), (size_t)(sz), __VA_ARGS__)

/* 宽字符安全格式化：仅桥命令构造使用，而 wasi 无子进程、该路径不可达。
   保底写成空串并返回 -1（等价「无法构造命令」），不在垫片里复刻整条宽格式化语义。 */
static inline int _snwprintf_s(wchar_t* buf, size_t sz, size_t cnt, const wchar_t* fmt, ...) {
    (void)cnt; (void)fmt;
    if (buf && sz) buf[0] = 0;
    return -1;
}

static inline int zhc_shim_stricmp(const char* a, const char* b) {
    while (*a && *b) {
        int x = (*a >= 'A' && *a <= 'Z') ? *a + 32 : *a;
        int y = (*b >= 'A' && *b <= 'Z') ? *b + 32 : *b;
        if (x != y) return x - y;
        a++; b++;
    }
    return (int)(unsigned char)*a - (int)(unsigned char)*b;
}
#define _stricmp(a, b) zhc_shim_stricmp((const char*)(a), (const char*)(b))

static inline int zhc_shim_strcat_s(char* dst, size_t sz, const char* src) {
    size_t used = strlen(dst);
    if (used >= sz) return 1;
    snprintf(dst + used, sz - used, "%s", src);
    return 0;
}
#define strcat_s(dst, sz, src) zhc_shim_strcat_s((char*)(dst), (size_t)(sz), (const char*)(src))

/* ---- UTF-8 <-> UTF-32 ---- */
/* n < 0 表示按 NUL 结尾处理（含结尾 NUL 计入返回值）；dst 为 NULL 或容量不足时只报所需长度 */
static inline int zhc_shim_u8_to_u32(const char* s, int n, wchar_t* dst, int cap) {
    int need = 0, i = 0, o = 0;
    if (n < 0) n = (int)strlen(s) + 1;
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        unsigned int cp;
        int k;
        if (c < 0x80) { cp = (unsigned int)c; k = 0; }
        else if ((c & 0xE0) == 0xC0) { cp = (unsigned int)(c & 0x1Fu); k = 1; }
        else if ((c & 0xF0) == 0xE0) { cp = (unsigned int)(c & 0x0Fu); k = 2; }
        else if ((c & 0xF8) == 0xF0) { cp = (unsigned int)(c & 0x07u); k = 3; }
        else return 0;
        if (i + k >= n) return 0;
        for (int j = 1; j <= k; j++) cp = (cp << 6) | ((unsigned int)s[i + j] & 0x3Fu);
        if (dst && o < cap) dst[o] = (wchar_t)cp;
        o++;
        need = o;
        i += k + 1;
    }
    return need;
}

static inline int zhc_shim_u32_to_u8(const wchar_t* w, int n, char* dst, int cap) {
    int need = 0, i, o = 0;
    if (n < 0) { n = 0; while (w[n]) n++; n++; }
    for (i = 0; i < n; i++) {
        unsigned int cp = (unsigned int)w[i];
        if (cp < 0x80u) need += 1;
        else if (cp < 0x800u) need += 2;
        else if (cp < 0x10000u) need += 3;
        else need += 4;
    }
    if (!dst || cap < need) return need;
    for (i = 0; i < n; i++) {
        unsigned int cp = (unsigned int)w[i];
        if (cp < 0x80u) { dst[o++] = (char)cp; }
        else if (cp < 0x800u) {
            dst[o++] = (char)(0xC0u | (cp >> 6));
            dst[o++] = (char)(0x80u | (cp & 0x3Fu));
        } else if (cp < 0x10000u) {
            dst[o++] = (char)(0xE0u | (cp >> 12));
            dst[o++] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
            dst[o++] = (char)(0x80u | (cp & 0x3Fu));
        } else {
            dst[o++] = (char)(0xF0u | (cp >> 18));
            dst[o++] = (char)(0x80u | ((cp >> 12) & 0x3Fu));
            dst[o++] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
            dst[o++] = (char)(0x80u | (cp & 0x3Fu));
        }
    }
    return need;
}

static inline int MultiByteToWideChar(UINT cp, DWORD flags, const char* src, int n, wchar_t* dst, int cap) {
    (void)flags;
    /* wasi 无代码页：只认 UTF-8；对 GBK 等老代码页按「无法转换」处理（与 Windows 上转换失败路径同构） */
    if (cp != CP_UTF8) return 0;
    if (!src) return 0;
    return zhc_shim_u8_to_u32(src, n, dst, cap);
}

static inline int WideCharToMultiByte(UINT cp, DWORD flags, const wchar_t* src, int n, char* dst, int cap,
                                      const char* dflt, BOOL* used) {
    (void)flags; (void)dflt; (void)used;
    if (cp != CP_UTF8) return 0;
    if (!src) return 0;
    return zhc_shim_u32_to_u8(src, n, dst, cap);
}

/* ---- 控制台 ---- */
static inline HANDLE GetStdHandle(DWORD which) { return (HANDLE)(uintptr_t)which; }

static inline BOOL WriteConsoleW(HANDLE h, const wchar_t* w, DWORD n, DWORD* written, void* reserved) {
    (void)reserved;
    char stackbuf[4096];
    char* buf = stackbuf;
    int need = zhc_shim_u32_to_u8(w, (int)n, NULL, 0);
    if (need <= 0) { if (written) *written = 0; return 1; }
    if (need > (int)sizeof(stackbuf)) {
        buf = (char*)malloc((size_t)need);
        if (!buf) return 0;
    }
    zhc_shim_u32_to_u8(w, (int)n, buf, need);
    FILE* f = ((uintptr_t)h == (uintptr_t)STD_ERROR_HANDLE) ? stderr : stdout;
    fwrite(buf, 1, (size_t)need, f);
    fflush(f);
    if (buf != stackbuf) free(buf);
    if (written) *written = n;
    return 1;
}

static inline BOOL WriteFile(HANDLE h, const void* buf, DWORD n, DWORD* written, void* ov) {
    (void)h; (void)buf; (void)n; (void)written; (void)ov;
    return 0;
}

static inline BOOL ReadFile(HANDLE h, void* buf, DWORD n, DWORD* got, void* ov) {
    (void)h; (void)buf; (void)n; (void)ov;
    if (got) *got = 0;
    return 0;
}

static inline int MessageBoxW(HANDLE h, LPCWSTR t, LPCWSTR c, UINT type) {
    (void)h; (void)t; (void)c; (void)type;
    return 0; /* wasi 无图形界面：弹窗按「用户关闭」处理 */
}

/* ---- 文件系统 ---- */
static inline DWORD GetFileAttributesA(const char* path) {
    struct stat st;
    if (!path || stat(path, &st) != 0) return INVALID_FILE_ATTRIBUTES;
    return S_ISDIR(st.st_mode) ? FILE_ATTRIBUTE_DIRECTORY : FILE_ATTRIBUTE_NORMAL;
}

static inline DWORD GetFileAttributesW(const wchar_t* path) {
    char buf[4096];
    int need;
    if (!path) return INVALID_FILE_ATTRIBUTES;
    need = zhc_shim_u32_to_u8(path, -1, buf, (int)sizeof(buf));
    if (need <= 0 || need > (int)sizeof(buf)) return INVALID_FILE_ATTRIBUTES;
    return GetFileAttributesA(buf);
}

static inline BOOL CreateDirectoryW(const wchar_t* path, SECURITY_ATTRIBUTES* sa) {
    char buf[4096];
    int need;
    (void)sa;
    if (!path) return 0;
    need = zhc_shim_u32_to_u8(path, -1, buf, (int)sizeof(buf));
    if (need <= 0 || need > (int)sizeof(buf)) return 0;
    return mkdir(buf, 0777) == 0 ? 1 : 0;
}

/* ---- 时间 ---- */
static inline DWORD GetTickCount(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (DWORD)((uint64_t)ts.tv_sec * 1000ull + (uint64_t)(ts.tv_nsec / 1000000));
}

static inline void Sleep(DWORD ms) {
    struct timespec ts;
    ts.tv_sec = (time_t)(ms / 1000u);
    ts.tv_nsec = (long)((ms % 1000u) * 1000000u);
    nanosleep(&ts, NULL);
}

/* ---- 命令行参数 ---- */
static wchar_t** zhc_shim_argv = NULL;
static int zhc_shim_argc = 0;

static inline void zhc_shim_load_args(void) {
    size_t n = 0, sz = 0;
    char** raw;
    char* data;
    if (zhc_shim_argv) return;
    if (__wasi_args_sizes_get(&n, &sz) != 0 || n == 0) { zhc_shim_argv = NULL; zhc_shim_argc = 0; return; }
    raw = (char**)malloc(sizeof(char*) * n);
    data = (char*)malloc(sz ? sz : 1);
    if (!raw || !data) { free(raw); free(data); return; }
    if (__wasi_args_get((uint8_t**)raw, (uint8_t*)data) != 0) { free(raw); free(data); return; }
    zhc_shim_argv = (wchar_t**)malloc(sizeof(wchar_t*) * n);
    if (!zhc_shim_argv) { free(raw); free(data); return; }
    for (size_t i = 0; i < n; i++) {
        int need = zhc_shim_u8_to_u32(raw[i], -1, NULL, 0);
        wchar_t* w = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)(need > 0 ? need : 1));
        if (!w) { zhc_shim_argc = 0; return; }
        if (need > 0) zhc_shim_u8_to_u32(raw[i], -1, w, need);
        else w[0] = 0;
        zhc_shim_argv[i] = w;
    }
    zhc_shim_argc = (int)n;
    free(raw);
    free(data);
}

static inline LPCWSTR GetCommandLineW(void) {
    static wchar_t buf[8192];
    size_t o = 0;
    zhc_shim_load_args();
    buf[0] = 0;
    for (int i = 0; i < zhc_shim_argc; i++) {
        const wchar_t* w = zhc_shim_argv[i];
        if (i && o + 1 < sizeof(buf) / sizeof(buf[0])) buf[o++] = L' ';
        while (w && *w && o + 1 < sizeof(buf) / sizeof(buf[0])) buf[o++] = *w++;
    }
    buf[o] = 0;
    return buf;
}

static inline LPWSTR* CommandLineToArgvW(LPCWSTR cmd, int* argc) {
    LPWSTR* out;
    (void)cmd; /* 直接取 wasi 真实 argv，避免自行切分与运行环境口径分叉 */
    zhc_shim_load_args();
    if (argc) *argc = zhc_shim_argc;
    if (zhc_shim_argc <= 0) return NULL;
    out = (LPWSTR*)malloc(sizeof(LPWSTR) * (size_t)zhc_shim_argc);
    if (!out) return NULL;
    for (int i = 0; i < zhc_shim_argc; i++) out[i] = zhc_shim_argv[i];
    return out;
}

static inline HANDLE LocalFree(HANDLE p) {
    free(p);
    return NULL;
}

/* ---- 桥（子进程）：wasi 无子进程能力，一律不可用 ---- */
static inline BOOL CreatePipe(HANDLE* r, HANDLE* w, SECURITY_ATTRIBUTES* sa, DWORD size) {
    (void)sa; (void)size;
    if (r) *r = NULL;
    if (w) *w = NULL;
    return 0;
}

static inline BOOL SetHandleInformation(HANDLE h, DWORD mask, DWORD flags) {
    (void)h; (void)mask; (void)flags;
    return 0;
}

static inline BOOL CreateProcessW(LPCWSTR app, LPWSTR cmd, void* pa, void* ta, BOOL inherit,
                                  DWORD flags, void* env, LPCWSTR dir, STARTUPINFOW* si, PROCESS_INFORMATION* pi) {
    (void)app; (void)cmd; (void)pa; (void)ta; (void)inherit; (void)flags;
    (void)env; (void)dir; (void)si;
    if (pi) ZeroMemory(pi, sizeof(PROCESS_INFORMATION));
    return 0;
}

static inline BOOL PeekNamedPipe(HANDLE h, void* buf, DWORD n, DWORD* got, DWORD* avail, DWORD* left) {
    (void)h; (void)buf; (void)n;
    if (got) *got = 0;
    if (avail) *avail = 0;
    if (left) *left = 0;
    return 0;
}

static inline DWORD WaitForSingleObject(HANDLE h, DWORD ms) {
    (void)h; (void)ms;
    return WAIT_TIMEOUT;
}

static inline BOOL TerminateProcess(HANDLE h, UINT code) {
    (void)h; (void)code;
    return 0;
}

static inline BOOL FlushFileBuffers(HANDLE h) {
    (void)h;
    return 0;
}

static inline BOOL CloseHandle(HANDLE h) {
    (void)h;
    return 1;
}

static inline void SetConsoleOutputCP(UINT cp) { (void)cp; }
static inline void SetConsoleCP(UINT cp) { (void)cp; }

/* ================= P0：Win32 虚拟内存语义 -> wasm 线性内存 =================
   背景：ZHC 中文关键字「申请内存 / 释放内存」在内核内置函数 _bi_alloc / _bi_free
         中硬编码展开为 VirtualAlloc / VirtualFree（不区分编译目标）。x86-64 目标
         由 Windows 头提供该 API；wasm32-wasip1 目标无此 API，故此前「内存操作」
         类源码在 wasm 下构建失败（rc=2，7 error）。
   语义对齐要点：
     1) 零初始化：MEM_COMMIT|MEM_RESERVE 提交的页恒为零填充，故用 calloc 而非
        malloc —— 保证「申请后未写先读」在 x86 与 wasm 下同为 0，而非未定义值。
     2) 释放粒度：MEM_RELEASE 整块释放，与 free 一致；VirtualFree 第二参数
        （区域大小）在 RELEASE 语义下无意义，忽略。
     3) 失败语义：VirtualAlloc 失败返回 NULL，calloc 失败亦返回 NULL，一致；
        VirtualFree 成功返回非 0，此处返回 1。
     4) 地址参数：ZHC 不暴露非 NULL 地址提交保留页的能力，addr 恒为 NULL，忽略。
   影响面：仅 wasm 垫片内生效，#define 不影响 x86-64 分支（该分支不含本头）。 */
/* SIZE_T 在 x86-64 分支由 Windows 头提供，wasm 垫片此前缺失；
   而内核 _bi_alloc 生成的 C 含 (SIZE_T) 强制转换，故必须补齐。 */
#ifndef _ZHC_SHIM_SIZE_T_DEFINED
typedef size_t SIZE_T;
#define _ZHC_SHIM_SIZE_T_DEFINED
#endif

#ifndef ZH_MEM_COMMIT
#define ZH_MEM_COMMIT     0x00001000u
#endif
#ifndef ZH_MEM_RESERVE
#define ZH_MEM_RESERVE    0x00002000u
#endif
#ifndef ZH_MEM_RELEASE
#define ZH_MEM_RELEASE    0x00008000u
#endif
#ifndef ZH_PAGE_READWRITE
#define ZH_PAGE_READWRITE 0x04u
#endif

static inline void* zhc_shim_VirtualAlloc(void* addr, SIZE_T size, DWORD type, DWORD protect) {
    (void)addr; (void)type; (void)protect;
    if (size == 0) return NULL;
    return calloc(1, (size_t)size);
}

static inline int zhc_shim_VirtualFree(void* addr, SIZE_T size, DWORD type) {
    (void)size; (void)type;
    if (addr == NULL) return 0;
    free(addr);
    return 1;
}

#define MEM_COMMIT     ZH_MEM_COMMIT
#define MEM_RESERVE    ZH_MEM_RESERVE
#define MEM_RELEASE    ZH_MEM_RELEASE
#define PAGE_READWRITE ZH_PAGE_READWRITE
#define VirtualAlloc   zhc_shim_VirtualAlloc
#define VirtualFree    zhc_shim_VirtualFree
/* ================= P0 补丁结束 ================= */


#endif /* ZHC_WASM_SHIM_H */


#define ZHC_BRIDGE_HOME_BURN "C:\\Users\\15266\\AppData\\Roaming\\Tencent\\Marvis\\User\\oAN1i2Rl9l9-Oz2ndrGkoT6RNZhw\\workspace\\conv_218a0423cfa14b1eb65ee3c1af82487f\\temp\\pair\\桥"
#define ZHC_PY_BURN "E:\\Program Files\\Tencent\\Marvis\\MarvisAgent\\1.60.3400.795\\runtime\\python311\\python.exe"


/* ---- zhc 运行库 ---- */
static int zhc_msgbox(const char* s, const char* t) {
    int n1 = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    wchar_t* w1 = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)(n1 > 0 ? n1 : 1));
    if (n1 > 0) MultiByteToWideChar(CP_UTF8, 0, s, -1, w1, n1);
    int n2 = MultiByteToWideChar(CP_UTF8, 0, t, -1, NULL, 0);
    wchar_t* w2 = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)(n2 > 0 ? n2 : 1));
    if (n2 > 0) MultiByteToWideChar(CP_UTF8, 0, t, -1, w2, n2);
    int r = MessageBoxW(NULL, w1, w2, MB_OK | MB_ICONINFORMATION);
    free(w1); free(w2);
    return r;
}

static const char* zhc_getenv(const char* n) {
    const char* v = getenv(n);
    return v ? v : "";
}

static const char* zhc_addr(uintptr_t p) {
    static char b[24];
    sprintf(b, "0x%llX", (unsigned long long)p);
    return b;
}

/* ---- 控制台输入 ---- */
static char zhc_inbuf[8192];
static char zhc_inbuf2[8192];

static void zhc_wputs(const char* s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    if (n <= 0) return;
    wchar_t* w = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)n);
    if (!w) return;
    MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);
    DWORD wr = 0;
    WriteConsoleW(GetStdHandle(STD_OUTPUT_HANDLE), w, (DWORD)(n - 1), &wr, NULL);
    free(w);
}

static int zhc_utf8_ok(const unsigned char* s, size_t n) {
    size_t i = 0;
    while (i < n) {
        unsigned char c = s[i];
        if (c < 0x80) { i++; continue; }
        int k;
        if ((c & 0xE0) == 0xC0) k = 1;
        else if ((c & 0xF0) == 0xE0) k = 2;
        else if ((c & 0xF8) == 0xF0) k = 3;
        else return 0;
        for (int j = 1; j <= k; j++) {
            if (i + (size_t)j >= n) return 0;
            if ((s[i + (size_t)j] & 0xC0) != 0x80) return 0;
        }
        i += (size_t)k + 1;
    }
    return 1;
}

/* 把 src 从代码页 cp 转为 UTF-8 写入 dst，失败返回 0 */
static int zhc_cp_to_utf8(const char* src, int n, char* dst, int cap, UINT cp) {
    int wl, ul, ok = 0;
    wchar_t* w;
    if (n <= 0) { if (cap > 0) dst[0] = 0; return 1; }
    wl = MultiByteToWideChar(cp, MB_ERR_INVALID_CHARS, src, n, NULL, 0);
    if (wl <= 0) return 0;
    w = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)wl);
    if (!w) return 0;
    MultiByteToWideChar(cp, 0, src, n, w, wl);
    ul = WideCharToMultiByte(CP_UTF8, 0, w, wl, NULL, 0, NULL, NULL);
    if (ul > 0 && ul < cap) {
        WideCharToMultiByte(CP_UTF8, 0, w, wl, dst, ul, NULL, NULL);
        dst[ul] = 0;
        ok = 1;
    }
    free(w);
    return ok;
}

/* 提示语后读一行；中文输入若为 ANSI/GBK 编码则自动转 UTF-8。返回值下次调用会被覆盖 */
static const char* zhc_input(const char* prompt) {
    size_t n;
    if (prompt && prompt[0]) zhc_wputs(prompt);
    if (!fgets(zhc_inbuf, (int)sizeof zhc_inbuf, stdin)) { zhc_inbuf[0] = 0; return zhc_inbuf; }
    n = strlen(zhc_inbuf);
    while (n > 0 && (zhc_inbuf[n - 1] == '\n' || zhc_inbuf[n - 1] == '\r')) zhc_inbuf[--n] = 0;
    if (zhc_utf8_ok((const unsigned char*)zhc_inbuf, n)) return zhc_inbuf;
    if (zhc_cp_to_utf8(zhc_inbuf, (int)n, zhc_inbuf2, (int)sizeof zhc_inbuf2, CP_ACP)) return zhc_inbuf2;
    if (CP_ACP != 936 && zhc_cp_to_utf8(zhc_inbuf, (int)n, zhc_inbuf2, (int)sizeof zhc_inbuf2, 936))
        return zhc_inbuf2;
    return zhc_inbuf;
}

/* ---- 文件读写 ---- */
static const char* zhc_read_file(const char* path) {
    char* b;
    FILE* f;
    long n;
    size_t got;
    f = fopen(path, "rb");
    if (!f) { b = (char*)malloc(1); if (b) b[0] = 0; return b; }
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n < 0) n = 0;
    b = (char*)malloc((size_t)n + 1);
    if (!b) { fclose(f); return NULL; }
    got = fread(b, 1, (size_t)n, f);
    fclose(f);
    b[got] = 0;
    /* 去掉 UTF-8 BOM，避免输出时出现不可见前缀 */
    if (got >= 3 && (unsigned char)b[0] == 0xEF && (unsigned char)b[1] == 0xBB
        && (unsigned char)b[2] == 0xBF) {
        memmove(b, b + 3, got - 2);
        got -= 3;
    }
    /* 老式 GBK 文本：转为 UTF-8 后再交给程序 */
    if (got > 0 && !zhc_utf8_ok((const unsigned char*)b, got)) {
        int wl = MultiByteToWideChar(936, 0, b, (int)got, NULL, 0);
        if (wl > 0) {
            wchar_t* w = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)wl);
            if (w) {
                int ul;
                MultiByteToWideChar(936, 0, b, (int)got, w, wl);
                ul = WideCharToMultiByte(CP_UTF8, 0, w, wl, NULL, 0, NULL, NULL);
                if (ul > 0) {
                    char* u = (char*)malloc((size_t)ul + 1);
                    if (u) {
                        WideCharToMultiByte(CP_UTF8, 0, w, wl, u, ul, NULL, NULL);
                        u[ul] = 0;
                        free(b);
                        free(w);
                        return u;
                    }
                }
                free(w);
            }
        }
    }
    return b;
}

static int zhc_write_file(const char* path, const char* s, int append) {
    FILE* f = fopen(path, append ? "ab" : "wb");
    if (!f) return -1;
    if (!s) s = "";
    size_t n = strlen(s);
    size_t w = fwrite(s, 1, n, f);
    fclose(f);
    return (int)w;
}

static int zhc_file_exists(const char* path) {
    DWORD a = GetFileAttributesA(path);
    return (a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY)) ? 1 : 0;
}

/* 数值/逻辑 临时转文本：8 槽环形缓冲，专供 写文件 / 写行 这类即用即弃的场景，调用方不得保存指针 */
static const char* zhc_tmp_i(int64_t v) {
    static char b[8][32];
    static int i = 0;
    i = (i + 1) & 7;
    sprintf_s(b[i], sizeof(b[i]), "%lld", (long long)v);
    return b[i];
}

static const char* zhc_tmp_d(double v) {
    static char b[8][64];
    static int i = 0;
    i = (i + 1) & 7;
    sprintf_s(b[i], sizeof(b[i]), "%.15g", v);
    return b[i];
}

static const char* zhc_tmp_b(int v) {
    return v ? "真" : "假";
}

/* 追加一行：内容后自动补换行，省掉手工拼接换行符 */
static int zhc_write_line(const char* path, const char* s) {
    FILE* f;
    size_t n, w, w2;
    if (!s) s = "";
    f = fopen(path, "ab");
    if (!f) return -1;
    n = strlen(s);
    w = fwrite(s, 1, n, f);
    w2 = fwrite("\n", 1, 1, f);
    fclose(f);
    return (int)(w + w2);
}

/* 文件字节数，失败返回 -1 */
static int64_t zhc_file_size(const char* path) {
    FILE* f = fopen(path, "rb");
    long sz;
    if (!f) return -1;
    fseek(f, 0, SEEK_END);
    sz = ftell(f);
    fclose(f);
    return (int64_t)sz;
}

static void zhc_free_text(const char* s) {
    if (s) free((void*)s);
}

/* ---- 文本处理：拼接 / 转文本 / 长度 / 比较 ---- */
static const char* zhc_dup(const char* s) {
    size_t n;
    char* r;
    if (!s) s = "";
    n = strlen(s);
    r = (char*)malloc(n + 1);
    if (!r) return "";
    memcpy(r, s, n + 1);
    return r;
}

static const char* zhc_concat(const char* a, const char* b) {
    size_t na, nb;
    char* r;
    if (!a) a = "";
    if (!b) b = "";
    na = strlen(a);
    nb = strlen(b);
    r = (char*)malloc(na + nb + 1);
    if (!r) return a;
    memcpy(r, a, na);
    memcpy(r + na, b, nb + 1);
    return r;
}

static const char* zhc_num2str(int64_t v) {
    char b[32];
    sprintf_s(b, sizeof(b), "%lld", (long long)v);
    return zhc_dup(b);
}

static const char* zhc_num2str_d(double v) {
    char b[64];
    sprintf_s(b, sizeof(b), "%.15g", v);
    return zhc_dup(b);
}

static const char* zhc_bool2str(int v) {
    return zhc_dup(v ? "真" : "假");
}

static int64_t zhc_textlen(const char* s) {
    int n;
    if (!s) return 0;
    n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    return n > 0 ? (int64_t)(n - 1) : 0;
}

static int zhc_text_eq(const char* a, const char* b) {
    if (!a) a = "";
    if (!b) b = "";
    return strcmp(a, b) == 0 ? 1 : 0;
}

/* ---- 命令行参数（宽字符读入后转 UTF-8） ---- */
static int zhc_argc_n = 0;
static char** zhc_argv = NULL;

static void zhc_init_args(void) {
    LPWSTR* w = CommandLineToArgvW(GetCommandLineW(), &zhc_argc_n);
    if (!w || zhc_argc_n <= 0) { zhc_argc_n = 0; return; }
    zhc_argv = (char**)malloc(sizeof(char*) * (size_t)zhc_argc_n);
    for (int i = 0; i < zhc_argc_n; i++) {
        int n = WideCharToMultiByte(CP_UTF8, 0, w[i], -1, NULL, 0, NULL, NULL);
        char* b = (char*)malloc((size_t)(n > 0 ? n : 1));
        if (n > 0) WideCharToMultiByte(CP_UTF8, 0, w[i], -1, b, n, NULL, NULL);
        else b[0] = 0;
        zhc_argv[i] = b;
    }
    LocalFree(w);
}

static const char* zhc_arg(int i) {
    if (!zhc_argv || i < 0 || i >= zhc_argc_n) return "";
    return zhc_argv[i];
}

/* ==== 容器运行时：表／记录／列表统一为动态值 ====
   内存由运行时托管（只分配不回收，进程退出由系统整体回收），因此容器可在变量间自由传递，
   不会出现悬垂指针或二次释放。文本所有权：写入容器的文本都会被复制一份。 */

#define ZHC_T_NULL 0
#define ZHC_T_BOOL 1
#define ZHC_T_INT  2
#define ZHC_T_FLT  3
#define ZHC_T_STR  4
#define ZHC_T_TAB  5
#define ZHC_T_REC  6
#define ZHC_T_ARR  7

typedef struct zhc_val zhc_val;
typedef struct zhc_kv { char* k; zhc_val* v; } zhc_kv;

struct zhc_val {
    int t;
    int b;
    int64_t i;
    double d;
    char* s;
    char** col;   int* cty;  int ncol, ccol;   /* 表：列名 / 列类型码 */
    zhc_val** row; int nrow, crow;             /* 表：行（每行是一个记录） */
    zhc_kv* kv;    int nkv, ckv;               /* 记录 */
    zhc_val** it;  int nit, cit;               /* 列表 */
};

static void zhc_rt_err(const char* code, const char* func, const char* msg) {
    fprintf(stderr, "[%s] 运行期错误：%s %s\n", code, func, msg);
    fflush(stderr);
}

static const char* zhc_tname(int t) {
    switch (t) {
    case ZHC_T_NULL: return "空";
    case ZHC_T_BOOL: return "逻辑";
    case ZHC_T_INT:  return "整数";
    case ZHC_T_FLT:  return "浮点";
    case ZHC_T_STR:  return "文本";
    case ZHC_T_TAB:  return "表";
    case ZHC_T_REC:  return "记录";
    case ZHC_T_ARR:  return "列表";
    }
    return "未知";
}

/* 中文类型名 -> 运行期类型码；非法返回 -1 */
static int zhc_tcode(const char* cn) {
    if (!cn) return -1;
    if (strcmp(cn, "整数") == 0) return ZHC_T_INT;
    if (strcmp(cn, "浮点") == 0) return ZHC_T_FLT;
    if (strcmp(cn, "文本") == 0) return ZHC_T_STR;
    if (strcmp(cn, "逻辑") == 0) return ZHC_T_BOOL;
    if (strcmp(cn, "字节") == 0) return ZHC_T_INT;
    if (strcmp(cn, "无符号") == 0) return ZHC_T_INT;
    if (strcmp(cn, "指针") == 0) return ZHC_T_INT;
    if (strcmp(cn, "表") == 0) return ZHC_T_TAB;
    if (strcmp(cn, "记录") == 0) return ZHC_T_REC;
    if (strcmp(cn, "列表") == 0) return ZHC_T_ARR;
    return -1;
}

static zhc_val* zhc_newv(int t) {
    zhc_val* v = (zhc_val*)calloc(1, sizeof(zhc_val));
    if (v) v->t = t;
    return v;
}

static zhc_val* zhc_mknull(void) { return zhc_newv(ZHC_T_NULL); }
static zhc_val* zhc_mkbool(int x) { zhc_val* v = zhc_newv(ZHC_T_BOOL); if (v) v->b = x ? 1 : 0; return v; }
static zhc_val* zhc_mkint(int64_t x) { zhc_val* v = zhc_newv(ZHC_T_INT); if (v) v->i = x; return v; }
static zhc_val* zhc_mkflt(double x) { zhc_val* v = zhc_newv(ZHC_T_FLT); if (v) v->d = x; return v; }
static zhc_val* zhc_mkstr(const char* s) { zhc_val* v = zhc_newv(ZHC_T_STR); if (v) v->s = (char*)zhc_dup(s ? s : ""); return v; }

/* 新建("表"|"记录"|"列表") */
static zhc_val* zhc_newof(const char* cn) {
    int t = zhc_tcode(cn);
    if (t != ZHC_T_TAB && t != ZHC_T_REC && t != ZHC_T_ARR) {
        zhc_rt_err("E401", "新建", "类型名必须是 表／记录／列表 之一，收到的是其他文本");
        return zhc_mknull();
    }
    return zhc_newv(t);
}

/* ---- 记录：查找 / 设置 ---- */
static int zhc_rec_find(zhc_val* r, const char* k) {
    int i;
    for (i = 0; i < r->nkv; i++)
        if (strcmp(r->kv[i].k, k) == 0) return i;
    return -1;
}

static zhc_val* zhc_rec_get(zhc_val* r, const char* k) {
    int i = zhc_rec_find(r, k);
    return i < 0 ? NULL : r->kv[i].v;
}

static int zhc_rec_put(zhc_val* r, const char* k, zhc_val* v) {
    int i = zhc_rec_find(r, k);
    if (i >= 0) { r->kv[i].v = v; return i; }
    if (r->nkv == r->ckv) {
        int nc = r->ckv ? r->ckv * 2 : 8;
        zhc_kv* p = (zhc_kv*)realloc(r->kv, sizeof(zhc_kv) * (size_t)nc);
        if (!p) { zhc_rt_err("E000", "置元素", "记录扩容失败"); return -1; }
        r->kv = p; r->ckv = nc;
    }
    r->kv[r->nkv].k = (char*)zhc_dup(k);
    r->kv[r->nkv].v = v;
    return r->nkv++;
}

/* ---- 表：列 ---- */
static int zhc_tab_col(zhc_val* t, const char* name) {
    int i;
    for (i = 0; i < t->ncol; i++)
        if (strcmp(t->col[i], name) == 0) return i;
    return -1;
}

/* 造列：返回 1 成功；0 列名重复；-1 类型名非法；-2 已有数据（E404） */
static int64_t zhc_addcol(zhc_val* t, const char* name, const char* typecn) {
    int tc, i;
    if (!t || t->t != ZHC_T_TAB) { zhc_rt_err("E401", "造列", "第一个参数必须是表"); return -1; }
    if (zhc_tab_col(t, name) >= 0) { zhc_rt_err("E403", "造列", "列名重复"); return 0; }
    if (t->nrow > 0) { zhc_rt_err("E404", "造列", "表里已有数据，不能再增列"); return -2; }
    tc = zhc_tcode(typecn);
    if (tc < 0) { zhc_rt_err("E401", "造列", "类型词非法：须为 整数／浮点／文本／逻辑／字节／无符号／指针／表／记录／列表"); return -1; }
    if (t->ncol == t->ccol) {
        int nc = t->ccol ? t->ccol * 2 : 8;
        char** pc = (char**)realloc(t->col, sizeof(char*) * (size_t)nc);
        int* pt = (int*)realloc(t->cty, sizeof(int) * (size_t)nc);
        if (!pc || !pt) { zhc_rt_err("E000", "造列", "表扩容失败"); return -1; }
        t->col = pc; t->cty = pt; t->ccol = nc;
    }
    t->col[t->ncol] = (char*)zhc_dup(name);
    t->cty[t->ncol] = tc;
    t->ncol++;
    for (i = 0; i < t->nrow; i++) {   /* 不会发生（已拦 nrow>0），保留以防顺序被改 */
        if (zhc_rec_get(t->row[i], name) == NULL) zhc_rec_put(t->row[i], name, zhc_mknull());
    }
    return 1;
}

/* 把 v 按列类型 cty 归一；成功返回 zc（可能是新值），失败返回 NULL */
static zhc_val* zhc_coerce(zhc_val* v, int cty, const char* colname) {
    if (!v) return NULL;
    (void)colname;
    if (v->t == ZHC_T_NULL) return v;
    if (cty == ZHC_T_BOOL) {
        /* 逻辑列单独收紧：以前和整数列共用一个分支，真/假会被压成 1/0，
           导出 JSON 就成数字，下游分不清「在售」到底是布尔还是数量 */
        if (v->t == ZHC_T_BOOL) return v;
        if (v->t == ZHC_T_INT) return zhc_mkbool(v->i != 0);
        if (v->t == ZHC_T_FLT) return zhc_mkbool(v->d != 0.0);
        zhc_rt_err("E402", "追加", "列类型不匹配：该列只接受逻辑值");
        return NULL;
    }
    if (cty == ZHC_T_INT) {
        if (v->t == ZHC_T_INT) return v;
        if (v->t == ZHC_T_BOOL) return zhc_mkint((int64_t)(v->b ? 1 : 0));
        if (v->t == ZHC_T_FLT) {
            if (v->d == (double)(int64_t)v->d) return zhc_mkint((int64_t)v->d);
            zhc_rt_err("E402", "追加", "浮点值不能写入整数列");
            return NULL;
        }
        zhc_rt_err("E402", "追加", "列类型不匹配：该列只接受数值");
        return NULL;
    }
    if (cty == ZHC_T_FLT) {
        if (v->t == ZHC_T_FLT) return v;
        if (v->t == ZHC_T_INT) return zhc_mkflt((double)v->i);
        if (v->t == ZHC_T_BOOL) return zhc_mkflt((double)(v->b ? 1 : 0));
        zhc_rt_err("E402", "追加", "列类型不匹配：该列只接受数值");
        return NULL;
    }
    if (cty == ZHC_T_STR) {
        if (v->t == ZHC_T_STR) return v;
        if (v->t == ZHC_T_INT) return zhc_mkstr(zhc_num2str(v->i));
        if (v->t == ZHC_T_FLT) return zhc_mkstr(zhc_num2str_d(v->d));
        if (v->t == ZHC_T_BOOL) return zhc_mkstr(zhc_bool2str(v->b));
        zhc_rt_err("E402", "追加", "列类型不匹配：该列只接受标量");
        return NULL;
    }
    if (v->t == cty) return v;
    zhc_rt_err("E402", "追加", "列类型不匹配");
    (void)colname;
    return NULL;
}

/* 按记录建列（首行自动推断） */
static void zhc_tab_autocol(zhc_val* t, zhc_val* r) {
    int i;
    for (i = 0; i < r->nkv; i++) {
        int cty;
        zhc_val* v = r->kv[i].v;
        if (!v || v->t == ZHC_T_NULL) cty = ZHC_T_STR;
        else if (v->t == ZHC_T_BOOL) cty = ZHC_T_BOOL;
        else if (v->t == ZHC_T_INT) cty = ZHC_T_INT;
        else if (v->t == ZHC_T_FLT) cty = ZHC_T_FLT;
        else if (v->t == ZHC_T_STR) cty = ZHC_T_STR;
        else cty = v->t;
        zhc_addcol(t, r->kv[i].k, zhc_tname(cty));
    }
}

/* 按列顺序把行归一为记录 */
static zhc_val* zhc_tab_norm(zhc_val* t, zhc_val* r) {
    zhc_val* o;
    int i;
    if (r->t != ZHC_T_REC) return NULL;
    if (t->ncol == 0) zhc_tab_autocol(t, r);
    o = zhc_newv(ZHC_T_REC);
    for (i = 0; i < t->ncol; i++) {
        zhc_val* v = zhc_rec_get(r, t->col[i]);
        zhc_val* c;
        if (v == NULL) { zhc_rt_err("E402", "追加", "记录缺少列键，已补 空"); zhc_rec_put(o, t->col[i], zhc_mknull()); continue; }
        c = zhc_coerce(v, t->cty[i], t->col[i]);
        if (c == NULL) return NULL;
        zhc_rec_put(o, t->col[i], c);
    }
    if (r->nkv != t->ncol) zhc_rt_err("E402", "追加", "记录含表里没有的键，多余键已被丢弃");
    return o;
}

static int64_t zhc_len(zhc_val* v) {
    if (!v) return 0;
    if (v->t == ZHC_T_TAB) return (int64_t)v->nrow;
    if (v->t == ZHC_T_REC) return (int64_t)v->nkv;
    if (v->t == ZHC_T_ARR) return (int64_t)v->nit;
    if (v->t == ZHC_T_STR) return zhc_textlen(v->s);
    zhc_rt_err("E401", "长度", "参数必须是 表／记录／列表");
    return -1;
}

/* 取(容器, 键)：表按行号 -> 行记录（别名，改写立即生效）；记录按键 -> 值；列表按下标 -> 元素 */
static zhc_val* zhc_get(zhc_val* v, zhc_val* k) {
    if (!v) return zhc_mknull();
    if (v->t == ZHC_T_TAB) {
        if (!k || k->t != ZHC_T_INT) { zhc_rt_err("E402", "取元素", "表的下标必须是整数行号"); return zhc_mknull(); }
        if (k->i < 0 || k->i >= (int64_t)v->nrow) { zhc_rt_err("E402", "取元素", "行号越界"); return zhc_mknull(); }
        return v->row[k->i];
    }
    if (v->t == ZHC_T_REC) {
        zhc_val* r;
        if (!k || k->t != ZHC_T_STR) { zhc_rt_err("E402", "取元素", "记录的键必须是文本"); return zhc_mknull(); }
        r = zhc_rec_get(v, k->s);
        return r ? r : zhc_mknull();
    }
    if (v->t == ZHC_T_ARR) {
        if (!k || k->t != ZHC_T_INT) { zhc_rt_err("E402", "取元素", "列表的下标必须是整数"); return zhc_mknull(); }
        if (k->i < 0 || k->i >= (int64_t)v->nit) { zhc_rt_err("E402", "取元素", "下标越界"); return zhc_mknull(); }
        return v->it[k->i];
    }
    zhc_rt_err("E401", "取元素", "第一个参数必须是 表／记录／列表");
    return zhc_mknull();
}

/* 置(容器, 键, 值)：表置整行，记录置键，列表置下标；返回 1 成功 0 失败 */
static int64_t zhc_set(zhc_val* v, zhc_val* k, zhc_val* x) {
    if (!v) { zhc_rt_err("E401", "置元素", "第一个参数必须是 表／记录／列表"); return 0; }
    if (v->t == ZHC_T_TAB) {
        zhc_val* n;
        if (!k || k->t != ZHC_T_INT) { zhc_rt_err("E402", "置元素", "表的下标必须是整数行号"); return 0; }
        if (k->i < 0 || k->i >= (int64_t)v->nrow) { zhc_rt_err("E402", "置元素", "行号越界"); return 0; }
        n = zhc_tab_norm(v, x ? x : zhc_mknull());
        if (!n) { zhc_rt_err("E402", "置元素", "整行替换要求值是记录，且与列定义兼容"); return 0; }
        v->row[k->i] = n;
        return 1;
    }
    if (v->t == ZHC_T_REC) {
        if (!k || k->t != ZHC_T_STR) { zhc_rt_err("E402", "置元素", "记录的键必须是文本"); return 0; }
        return zhc_rec_put(v, k->s, x ? x : zhc_mknull()) < 0 ? 0 : 1;
    }
    if (v->t == ZHC_T_ARR) {
        if (!k || k->t != ZHC_T_INT) { zhc_rt_err("E402", "置元素", "列表的下标必须是整数"); return 0; }
        if (k->i < 0 || k->i >= (int64_t)v->nit) { zhc_rt_err("E402", "置元素", "下标越界"); return 0; }
        v->it[k->i] = x ? x : zhc_mknull();
        return 1;
    }
    zhc_rt_err("E401", "置元素", "第一个参数必须是 表／记录／列表");
    return 0;
}

/* 追加(容器, 值)：表追加一行；列表尾插；记录不支持追加 */
static int64_t zhc_push(zhc_val* v, zhc_val* x) {
    if (!v) { zhc_rt_err("E401", "追加", "第一个参数必须是 表／列表"); return -1; }
    if (v->t == ZHC_T_ARR) {
        if (v->nit == v->cit) {
            int nc = v->cit ? v->cit * 2 : 8;
            zhc_val** p = (zhc_val**)realloc(v->it, sizeof(zhc_val*) * (size_t)nc);
            if (!p) { zhc_rt_err("E000", "追加", "列表扩容失败"); return -1; }
            v->it = p; v->cit = nc;
        }
        v->it[v->nit++] = x ? x : zhc_mknull();
        return (int64_t)v->nit;
    }
    if (v->t == ZHC_T_TAB) {
        zhc_val* n;
        if (x && x->t == ZHC_T_ARR) {     /* 按列顺序的数组行 */
            int i;
            zhc_val* r;
            if (v->ncol == 0) { zhc_rt_err("E404", "追加", "表还没有列，请先用 造列 定义列，或改用记录追加以自动建列"); return -1; }
            if (x->nit != v->ncol) { zhc_rt_err("E402", "追加", "行元素个数与列数不一致"); return -1; }
            r = zhc_newv(ZHC_T_REC);
            for (i = 0; i < v->ncol; i++) zhc_rec_put(r, v->col[i], x->it[i]);
            n = zhc_tab_norm(v, r);
        } else {
            n = zhc_tab_norm(v, x ? x : zhc_mknull());
        }
        if (!n) return -1;
        if (v->nrow == v->crow) {
            int nc = v->crow ? v->crow * 2 : 8;
            zhc_val** p = (zhc_val**)realloc(v->row, sizeof(zhc_val*) * (size_t)nc);
            if (!p) { zhc_rt_err("E000", "追加", "表扩容失败"); return -1; }
            v->row = p; v->crow = nc;
        }
        v->row[v->nrow++] = n;
        return (int64_t)v->nrow;
    }
    zhc_rt_err("E401", "追加", "记录没有追加语义，请改用 置元素");
    return -1;
}

/* 遍历记录用的按键取键 */
static const char* zhc_keyof(zhc_val* v, int64_t i) {
    if (!v || v->t != ZHC_T_REC) { zhc_rt_err("E401", "遍历", "记录遍历的取值必须是记录"); return ""; }
    if (i < 0 || i >= (int64_t)v->nkv) return "";
    return v->kv[i].k;
}

/* ---- 文本缓冲 ---- */
typedef struct { char* p; size_t n, cap; } zhc_sb;

static void zhc_sb_init(zhc_sb* b) {
    b->cap = 128; b->n = 0;
    b->p = (char*)malloc(b->cap);
    if (b->p) b->p[0] = 0;
}

static void zhc_sb_putn(zhc_sb* b, const char* s, size_t n) {
    if (!b->p) return;
    if (b->n + n + 1 > b->cap) {
        size_t nc = b->cap * 2;
        char* q;
        while (nc < b->n + n + 1) nc *= 2;
        q = (char*)realloc(b->p, nc);
        if (!q) return;
        b->p = q; b->cap = nc;
    }
    memcpy(b->p + b->n, s, n);
    b->n += n;
    b->p[b->n] = 0;
}

static void zhc_sb_puts(zhc_sb* b, const char* s) { zhc_sb_putn(b, s, strlen(s)); }
static void zhc_sb_putc(zhc_sb* b, char c) { zhc_sb_putn(b, &c, 1); }

/* ---- JSON 序列化（契约固定口径：浮点 %.15g，缺小数点补 .0；控制字符转 \\u00xx） ---- */
static void zhc_fmt_d(char* out, size_t cap, double v) {
    int k, i;
    if (v != v || v > 1.7976931348623158e308 || v < -1.7976931348623158e308) {
        strcpy_s(out, cap, "null");
        return;
    }
    sprintf_s(out, cap, "%.15g", v);
    k = (int)strlen(out);
    for (i = 0; i < k; i++)
        if (out[i] == '.' || out[i] == 'e' || out[i] == 'E') return;
    if ((size_t)k + 3 <= cap) { out[k] = '.'; out[k + 1] = '0'; out[k + 2] = 0; }
}

static void zhc_json_str(zhc_sb* b, const char* s) {
    const unsigned char* p = (const unsigned char*)(s ? s : "");
    zhc_sb_putc(b, '"');
    for (; *p; p++) {
        unsigned char c = *p;
        switch (c) {
        case '"':  zhc_sb_puts(b, "\\\""); break;
        case '\\': zhc_sb_puts(b, "\\\\"); break;
        case '\n': zhc_sb_puts(b, "\\n"); break;
        case '\r': zhc_sb_puts(b, "\\r"); break;
        case '\t': zhc_sb_puts(b, "\\t"); break;
        case '\b': zhc_sb_puts(b, "\\b"); break;
        case '\f': zhc_sb_puts(b, "\\f"); break;
        default:
            if (c < 0x20) { char t[8]; sprintf_s(t, sizeof t, "\\u%04x", (unsigned)c); zhc_sb_puts(b, t); }
            else zhc_sb_putc(b, (char)c);
        }
    }
    zhc_sb_putc(b, '"');
}

static void zhc_json_wr(zhc_sb* b, zhc_val* v) {
    char t[64];
    int i;
    if (!v) { zhc_sb_puts(b, "null"); return; }
    switch (v->t) {
    case ZHC_T_NULL: zhc_sb_puts(b, "null"); return;
    case ZHC_T_BOOL: zhc_sb_puts(b, v->b ? "true" : "false"); return;
    case ZHC_T_INT:  sprintf_s(t, sizeof t, "%lld", (long long)v->i); zhc_sb_puts(b, t); return;
    case ZHC_T_FLT:  zhc_fmt_d(t, sizeof t, v->d); zhc_sb_puts(b, t); return;
    case ZHC_T_STR:  zhc_json_str(b, v->s); return;
    case ZHC_T_ARR:
        zhc_sb_putc(b, '[');
        for (i = 0; i < v->nit; i++) {
            if (i) zhc_sb_putc(b, ',');
            zhc_json_wr(b, v->it[i]);
        }
        zhc_sb_putc(b, ']');
        return;
    case ZHC_T_REC:
        zhc_sb_putc(b, '{');
        for (i = 0; i < v->nkv; i++) {
            if (i) zhc_sb_putc(b, ',');
            zhc_json_str(b, v->kv[i].k);
            zhc_sb_putc(b, ':');
            zhc_json_wr(b, v->kv[i].v);
        }
        zhc_sb_putc(b, '}');
        return;
    case ZHC_T_TAB:
        zhc_sb_puts(b, "{\"列\":[");
        for (i = 0; i < v->ncol; i++) {
            if (i) zhc_sb_putc(b, ',');
            zhc_sb_puts(b, "{\"名\":");
            zhc_json_str(b, v->col[i]);
            zhc_sb_puts(b, ",\"类型\":");
            zhc_json_str(b, zhc_tname(v->cty[i]));
            zhc_sb_putc(b, '}');
        }
        zhc_sb_puts(b, "],\"行\":[");
        for (i = 0; i < v->nrow; i++) {
            int c;
            if (i) zhc_sb_putc(b, ',');
            zhc_sb_putc(b, '[');
            for (c = 0; c < v->ncol; c++) {
                if (c) zhc_sb_putc(b, ',');
                zhc_json_wr(b, zhc_rec_get(v->row[i], v->col[c]));
            }
            zhc_sb_putc(b, ']');
        }
        zhc_sb_puts(b, "]}");
        return;
    }
    zhc_sb_puts(b, "null");
}

static const char* zhc_tojson(zhc_val* v) {
    zhc_sb b;
    zhc_sb_init(&b);
    if (!b.p) return "";
    zhc_json_wr(&b, v);
    return b.p;
}

/* ---- JSON 解析（严格：非法输入返回 空 并在 stderr 报 E405） ---- */
typedef struct { const char* p; const char* e; int ok; } zhc_jp;

static void zhc_jp_ws(zhc_jp* j) {
    while (j->p < j->e && (*j->p == ' ' || *j->p == '\t' || *j->p == '\n' || *j->p == '\r')) j->p++;
}

static zhc_val* zhc_jp_val(zhc_jp* j);

static void zhc_sb_putu(zhc_sb* b, unsigned cp) {
    char t[4];
    if (cp < 0x80) { zhc_sb_putc(b, (char)cp); return; }
    if (cp < 0x800) {
        t[0] = (char)(0xC0 | (cp >> 6));
        t[1] = (char)(0x80 | (cp & 0x3F));
        zhc_sb_putn(b, t, 2);
        return;
    }
    if (cp < 0x10000) {
        t[0] = (char)(0xE0 | (cp >> 12));
        t[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
        t[2] = (char)(0x80 | (cp & 0x3F));
        zhc_sb_putn(b, t, 3);
        return;
    }
    t[0] = (char)(0xF0 | (cp >> 18));
    t[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
    t[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
    t[3] = (char)(0x80 | (cp & 0x3F));
    zhc_sb_putn(b, t, 4);
}

static int zhc_hex4(const char* p, unsigned* out) {
    unsigned v = 0;
    int i;
    for (i = 0; i < 4; i++) {
        char c = p[i];
        v <<= 4;
        if (c >= '0' && c <= '9') v |= (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') v |= (unsigned)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') v |= (unsigned)(c - 'A' + 10);
        else return 0;
    }
    *out = v;
    return 1;
}

static char* zhc_jp_str(zhc_jp* j) {
    zhc_sb b;
    if (j->p >= j->e || *j->p != '"') { j->ok = 0; return NULL; }
    j->p++;
    zhc_sb_init(&b);
    if (!b.p) { j->ok = 0; return NULL; }
    while (j->p < j->e) {
        char c = *j->p;
        if (c == '"') { j->p++; return b.p; }
        if (c == '\\') {
            j->p++;
            if (j->p >= j->e) break;
            c = *j->p++;
            switch (c) {
            case '"':  zhc_sb_putc(&b, '"'); break;
            case '\\': zhc_sb_putc(&b, '\\'); break;
            case '/':  zhc_sb_putc(&b, '/'); break;
            case 'b':  zhc_sb_putc(&b, '\b'); break;
            case 'f':  zhc_sb_putc(&b, '\f'); break;
            case 'n':  zhc_sb_putc(&b, '\n'); break;
            case 'r':  zhc_sb_putc(&b, '\r'); break;
            case 't':  zhc_sb_putc(&b, '\t'); break;
            case 'u': {
                unsigned cp, lo;
                if (j->e - j->p < 4 || !zhc_hex4(j->p, &cp)) { j->ok = 0; return NULL; }
                j->p += 4;
                if (cp >= 0xD800 && cp <= 0xDBFF && j->e - j->p >= 6 && j->p[0] == '\\' && j->p[1] == 'u'
                    && zhc_hex4(j->p + 2, &lo) && lo >= 0xDC00 && lo <= 0xDFFF) {
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    j->p += 6;
                }
                zhc_sb_putu(&b, cp);
                break;
            }
            default: j->ok = 0; return NULL;
            }
            continue;
        }
        zhc_sb_putc(&b, c);
        j->p++;
    }
    j->ok = 0;
    return NULL;
}

/* 判定表签名：恰含「列」「行」两键，且 列 为 {名,类型} 对象数组、行 为数组 */
static int zhc_is_tabsig(zhc_val* o) {
    zhc_val* c;
    zhc_val* r;
    int i;
    if (!o || o->t != ZHC_T_REC || o->nkv != 2) return 0;
    c = zhc_rec_get(o, "列");
    r = zhc_rec_get(o, "行");
    if (!c || c->t != ZHC_T_ARR || !r || r->t != ZHC_T_ARR) return 0;
    for (i = 0; i < c->nit; i++) {
        zhc_val* it = c->it[i];
        zhc_val* n;
        zhc_val* t;
        if (!it || it->t != ZHC_T_REC || it->nkv != 2) return 0;
        n = zhc_rec_get(it, "名");
        t = zhc_rec_get(it, "类型");
        if (!n || n->t != ZHC_T_STR || !t || t->t != ZHC_T_STR) return 0;
        if (zhc_tcode(t->s) < 0) return 0;
    }
    return 1;
}

static zhc_val* zhc_jp_val(zhc_jp* j) {
    zhc_jp_ws(j);
    if (j->p >= j->e) { j->ok = 0; return NULL; }
    if (*j->p == '{') {
        zhc_val* rec = zhc_newv(ZHC_T_REC);
        j->p++;
        zhc_jp_ws(j);
        if (j->p < j->e && *j->p == '}') { j->p++; return rec; }
        for (;;) {
            char* k;
            zhc_val* v;
            zhc_jp_ws(j);
            k = zhc_jp_str(j);
            if (!k) return NULL;
            zhc_jp_ws(j);
            if (j->p >= j->e || *j->p != ':') { j->ok = 0; return NULL; }
            j->p++;
            v = zhc_jp_val(j);
            if (!j->ok) return NULL;
            zhc_rec_put(rec, k, v);
            zhc_jp_ws(j);
            if (j->p < j->e && *j->p == ',') { j->p++; continue; }
            if (j->p < j->e && *j->p == '}') { j->p++; break; }
            j->ok = 0;
            return NULL;
        }
        if (zhc_is_tabsig(rec)) {           /* 表签名 -> 还原成表 */
            zhc_val* tab = zhc_newv(ZHC_T_TAB);
            zhc_val* cs = zhc_rec_get(rec, "列");
            zhc_val* rs = zhc_rec_get(rec, "行");
            int i, c;
            for (i = 0; i < cs->nit; i++) {
                zhc_val* it = cs->it[i];
                zhc_addcol(tab, zhc_rec_get(it, "名")->s, zhc_rec_get(it, "类型")->s);
            }
            for (i = 0; i < rs->nit; i++) {
                zhc_val* r = rs->it[i];
                zhc_val* o;
                if (!r || r->t != ZHC_T_ARR || r->nit != tab->ncol) { j->ok = 0; return NULL; }
                o = zhc_newv(ZHC_T_REC);
                for (c = 0; c < tab->ncol; c++) zhc_rec_put(o, tab->col[c], zhc_coerce(r->it[c], tab->cty[c], tab->col[c]));
                zhc_push(tab, o);
            }
            return tab;
        }
        return rec;
    }
    if (*j->p == '[') {
        zhc_val* arr = zhc_newv(ZHC_T_ARR);
        j->p++;
        zhc_jp_ws(j);
        if (j->p < j->e && *j->p == ']') { j->p++; return arr; }
        for (;;) {
            zhc_val* v = zhc_jp_val(j);
            if (!j->ok) return NULL;
            zhc_push(arr, v);
            zhc_jp_ws(j);
            if (j->p < j->e && *j->p == ',') { j->p++; continue; }
            if (j->p < j->e && *j->p == ']') { j->p++; break; }
            j->ok = 0;
            return NULL;
        }
        return arr;
    }
    if (*j->p == '"') {
        char* s = zhc_jp_str(j);
        if (!s) return NULL;
        return zhc_mkstr(s);
    }
    if (j->e - j->p >= 4 && strncmp(j->p, "true", 4) == 0) { j->p += 4; return zhc_mkbool(1); }
    if (j->e - j->p >= 5 && strncmp(j->p, "false", 5) == 0) { j->p += 5; return zhc_mkbool(0); }
    if (j->e - j->p >= 4 && strncmp(j->p, "null", 4) == 0) { j->p += 4; return zhc_mknull(); }
    {
        const char* st = j->p;
        int isflt = 0;
        char buf[64];
        size_t n;
        if (j->p < j->e && (*j->p == '-' || *j->p == '+')) j->p++;
        while (j->p < j->e && ((*j->p >= '0' && *j->p <= '9') || *j->p == '.' || *j->p == 'e'
               || *j->p == 'E' || *j->p == '-' || *j->p == '+')) {
            if (*j->p == '.' || *j->p == 'e' || *j->p == 'E') isflt = 1;
            j->p++;
        }
        n = (size_t)(j->p - st);
        if (n == 0 || n >= sizeof buf) { j->ok = 0; return NULL; }
        memcpy(buf, st, n);
        buf[n] = 0;
        if (isflt) return zhc_mkflt(atof(buf));
        return zhc_mkint((int64_t)strtoll(buf, NULL, 10));
    }
}

static zhc_val* zhc_fromjson(const char* s) {
    zhc_jp j;
    zhc_val* v;
    j.p = s ? s : "";
    j.e = j.p + strlen(j.p);
    j.ok = 1;
    v = zhc_jp_val(&j);
    if (!j.ok || v == NULL) {
        zhc_rt_err("E405", "解JSON", "文本不是合法 JSON");
        return zhc_mknull();
    }
    zhc_jp_ws(&j);
    if (j.p != j.e) {
        zhc_rt_err("E405", "解JSON", "JSON 之后还有多余内容");
        return zhc_mknull();
    }
    return v;
}

/* ---- 任意值 -> 具体类型的取值适配：供 遍历 绑定变量与容器赋值给标量时使用 ----
   口径：能无损转换就直接转；容器当标量用属于用户写法错误，报 E402 而不是静默取地址。 */
static zhc_val* zhc_iter(zhc_val* v, int64_t i) {
    if (!v || i < 0) return zhc_mknull();
    if (v->t == ZHC_T_TAB) {
        if (i >= (int64_t)v->nrow) return zhc_mknull();
        return v->row[i];
    }
    if (v->t == ZHC_T_ARR) {
        if (i >= (int64_t)v->nit) return zhc_mknull();
        return v->it[i];
    }
    if (v->t == ZHC_T_REC) {
        if (i >= (int64_t)v->nkv) return zhc_mknull();
        return zhc_mkstr(v->kv[i].k);
    }
    zhc_rt_err("E401", "遍历", "目标必须是 表／记录／列表");
    return zhc_mknull();
}

static int64_t zhc_as_int(zhc_val* v) {
    if (!v) return 0;
    if (v->t == ZHC_T_INT) return v->i;
    if (v->t == ZHC_T_BOOL) return (int64_t)(v->b != 0);
    if (v->t == ZHC_T_FLT) return (int64_t)v->d;
    if (v->t == ZHC_T_STR) return (int64_t)strtoll(v->s ? v->s : "", NULL, 10);
    if (v->t == ZHC_T_NULL) return 0;
    zhc_rt_err("E402", "转整数", "容器不能直接当整数用，请先 取元素 到具体元素");
    return 0;
}

static double zhc_as_flt(zhc_val* v) {
    if (!v) return 0.0;
    if (v->t == ZHC_T_FLT) return v->d;
    if (v->t == ZHC_T_INT) return (double)v->i;
    if (v->t == ZHC_T_BOOL) return (double)(v->b != 0);
    if (v->t == ZHC_T_STR) return strtod(v->s ? v->s : "", NULL);
    if (v->t == ZHC_T_NULL) return 0.0;
    zhc_rt_err("E402", "转浮点", "容器不能直接当浮点用，请先 取元素 到具体元素");
    return 0.0;
}

static int zhc_as_bool(zhc_val* v) {
    if (!v) return 0;
    if (v->t == ZHC_T_BOOL) return v->b != 0;
    if (v->t == ZHC_T_INT) return v->i != 0;
    if (v->t == ZHC_T_FLT) return v->d != 0.0;
    if (v->t == ZHC_T_NULL) return 0;
    if (v->t == ZHC_T_STR) {
        const char* s = v->s ? v->s : "";
        if (s[0] == 0) return 0;
        if (strcmp(s, "假") == 0 || strcmp(s, "0") == 0) return 0;
        return 1;
    }
    return zhc_len(v) > 0;
}

/* 任意值 -> 文本：标量按 输出 的口径给可读文本，容器给单行 JSON（与 转JSON 同口径）。
   4 格环形缓冲，允许同一次 输出 里连写几个不同的动态值而不被覆盖。 */
static const char* zhc_as_str(zhc_val* v) {
    static char bufs[4][512];
    static int slot = 0;
    char* b;
    if (!v) return "";
    if (v->t == ZHC_T_STR) return v->s ? v->s : "";
    if (v->t == ZHC_T_NULL) return "空";
    if (v->t == ZHC_T_BOOL) return v->b ? "真" : "假";
    slot = (slot + 1) & 3;
    b = bufs[slot];
    if (v->t == ZHC_T_INT) {
        sprintf_s(b, 512, "%lld", (long long)v->i);
        return b;
    }
    if (v->t == ZHC_T_FLT) {
        zhc_fmt_d(b, 512, v->d);
        return b;
    }
    return zhc_tojson(v);
}

/* 桥：本版本未接后端（BRIDGE-1.0 在 4.1 落地），恒不可用，调用一律返回失败报文 */
/* ================= JSON 桥：常驻子进程，一行一报文 =================
   协议 BRIDGE-1.0：请求 {"版本","模块","方法","参数"}，响应 {"成功","结果"|"错误"}。
   铁律：桥只负责把结构化 IR 落地成文件，编译与运行不依赖桥；
   桥启不起来就返回 B001，让上层走降级路径（xlsx→csv / 文档直接报错），绝不静默吞。 */
#define ZHC_BR_MAX 131072
static HANDLE zhc_br_in = NULL;      /* 写子进程 stdin */
static HANDLE zhc_br_out = NULL;     /* 读子进程 stdout */
static int zhc_br_state = 0;         /* 0 未启动 / 1 就绪 / -1 不可用 */
static PROCESS_INFORMATION zhc_br_pi;
static char zhc_br_req[ZHC_BR_MAX];
static char zhc_br_res[ZHC_BR_MAX];

static const char* zhc_br_home(void) {
    const char* e = getenv("ZHC_BRIDGE_HOME");
    if (e && e[0]) return e;
    return ZHC_BRIDGE_HOME_BURN;
}

static const char* zhc_br_python(void) {
    const char* e = getenv("ZHC_PY");
    if (e && e[0]) return e;
    return ZHC_PY_BURN;
}

static wchar_t* zhc_br_w(const char* s) {
    int n;
    wchar_t* w;
    if (!s) return NULL;
    n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    if (n <= 0) return NULL;
    w = (wchar_t*)calloc((size_t)n, sizeof(wchar_t));
    if (!w) return NULL;
    if (MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n) <= 0) { free(w); return NULL; }
    return w;
}

static int zhc_br_readline(char* dst, int cap, int timeout_ms);
static void zhc_br_stop(void);

static int zhc_br_start(void) {
    SECURITY_ATTRIBUTES sa;
    STARTUPINFOW si;
    HANDLE in_r = NULL, in_w = NULL, out_r = NULL, out_w = NULL;
    wchar_t wcmd[4096];
    wchar_t* wpy;
    wchar_t* whome;
    const char* home;
    const char* py;
    if (zhc_br_state != 0) return zhc_br_state == 1;
    zhc_br_state = -1;
    home = zhc_br_home();
    py = zhc_br_python();
    if (!home || !home[0] || !py || !py[0]) return 0;

    /* 桥脚本不存在就别白起进程：CreateProcessW 对「python + 不存在的脚本」照样成功，
       随后 python 立刻退出，会把 桥可用() 误报成真。这里先查文件，直接判不可用。 */
    {
        wchar_t wchk[4096];
        wchar_t* wh0 = zhc_br_w(home);
        DWORD attr;
        if (!wh0) return 0;
        _snwprintf_s(wchk, 4096, _TRUNCATE, L"%ls\\zhc_bridge.py", wh0);
        free(wh0);
        attr = GetFileAttributesW(wchk);
        if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY)) return 0;
    }

    ZeroMemory(&sa, sizeof(sa));
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;
    if (!CreatePipe(&in_r, &in_w, &sa, 65536)) return 0;
    if (!CreatePipe(&out_r, &out_w, &sa, 65536)) {
        CloseHandle(in_r); CloseHandle(in_w);
        return 0;
    }
    /* 只让子进程继承「读请求」和「写响应」两个端，父进程这两端不可继承 */
    SetHandleInformation(in_w, HANDLE_FLAG_INHERIT, 0);
    SetHandleInformation(out_r, HANDLE_FLAG_INHERIT, 0);

    /* 路径可能含中文（工作区目录、桥目录都可能是），一律 UTF-8 → UTF-16 走宽字符 API，
       用 A 版 API 会把 GBK 当命令行的解释规则，中文路径直接开不起来 */
    wpy = zhc_br_w(py);
    whome = zhc_br_w(home);
    if (!wpy || !whome) {
        if (wpy) free(wpy);
        if (whome) free(whome);
        CloseHandle(in_r); CloseHandle(in_w);
        CloseHandle(out_r); CloseHandle(out_w);
        return 0;
    }
    _snwprintf_s(wcmd, 4096, _TRUNCATE, L"\"%ls\" -X utf8 -u \"%ls\\zhc_bridge.py\"", wpy, whome);
    free(wpy);
    free(whome);

    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = in_r;
    si.hStdOutput = out_w;
    si.hStdError = GetStdHandle(STD_ERROR_HANDLE);

    ZeroMemory(&zhc_br_pi, sizeof(zhc_br_pi));
    if (!CreateProcessW(NULL, wcmd, NULL, NULL, TRUE,
                        CREATE_NO_WINDOW, NULL, NULL, &si, &zhc_br_pi)) {
        CloseHandle(in_r); CloseHandle(in_w);
        CloseHandle(out_r); CloseHandle(out_w);
        return 0;
    }
    CloseHandle(in_r);
    CloseHandle(out_w);
    zhc_br_in = in_w;
    zhc_br_out = out_r;
    zhc_br_state = 1;
    /* 启动后握手：真发一次 桥.版本，能回协议 JSON 才算可用。否则「python 起来了但
       脚本语法错／解释器不匹配／立刻退出」会被误判成可用，上层就不会走降级。 */
    {
        static const char 探测[] = "{\"版本\":\"1.0\",\"模块\":\"桥\",\"方法\":\"版本\",\"参数\":{}}\n";
        DWORD wr = 0;
        int rr;
        if (!WriteFile(zhc_br_in, 探测, (DWORD)(sizeof(探测) - 1), &wr, NULL)) {
            zhc_br_stop();
            return 0;
        }
        FlushFileBuffers(zhc_br_in);
        rr = zhc_br_readline(zhc_br_res, (int)sizeof(zhc_br_res), 10000);
        if (rr < 0 || zhc_br_res[0] != '{' || strstr(zhc_br_res, "\"成功\"") == NULL) {
            zhc_br_stop();
            return 0;
        }
    }
    return 1;
}

static void zhc_br_stop(void) {
    if (zhc_br_in) { CloseHandle(zhc_br_in); zhc_br_in = NULL; }
    if (zhc_br_out) { CloseHandle(zhc_br_out); zhc_br_out = NULL; }
    if (zhc_br_pi.hProcess) {
        TerminateProcess(zhc_br_pi.hProcess, 0);
        CloseHandle(zhc_br_pi.hProcess);
        CloseHandle(zhc_br_pi.hThread);
        ZeroMemory(&zhc_br_pi, sizeof(zhc_br_pi));
    }
    zhc_br_state = -1;
}

/* 读一行：逐字节读，遇 \n 结束；超时到点抛 B006，不无限阻塞。
   PeekNamedPipe 先探再读，避免子进程卡死把整个程序拖住。 */
static int zhc_br_readline(char* dst, int cap, int timeout_ms) {
    int n = 0;
    DWORD t0 = GetTickCount();
    for (;;) {
        DWORD avail = 0;
        char ch;
        DWORD got = 0;
        if (!PeekNamedPipe(zhc_br_out, NULL, 0, NULL, &avail, NULL)) return -1;
        if (avail == 0) {
            DWORD used = GetTickCount() - t0;
            if ((int)used >= timeout_ms) return -2;
            if (WaitForSingleObject(zhc_br_pi.hProcess, 0) == WAIT_OBJECT_0) return -1;
            Sleep(2);
            continue;
        }
        if (!ReadFile(zhc_br_out, &ch, 1, &got, NULL) || got == 0) return -1;
        if (ch == '\n') break;
        if (ch != '\r') {
            if (n < cap - 1) dst[n++] = ch;
        }
    }
    dst[n] = '\0';
    return n;
}

static const char* zhc_br_fail(const char* code, const char* info) {
    zhc_sb b;
    zhc_sb_init(&b);
    if (!b.p) return "";
    zhc_sb_puts(&b, "{\"成功\":false,\"错误\":{\"码\":\"");
    zhc_sb_puts(&b, code);
    zhc_sb_puts(&b, "\",\"信息\":\"");
    zhc_sb_puts(&b, info);
    zhc_sb_puts(&b, "\"}}");
    return b.p;
}

static int zhc_bridge_ok(void) {
    if (zhc_br_state == 1) return 1;
    if (zhc_br_state == -1) return 0;
    return zhc_br_start();
}

static const char* zhc_bridge_call(const char* mod, const char* meth, const char* args) {
    zhc_sb b;
    DWORD wr = 0;
    int r;
    if (!zhc_bridge_ok()) return zhc_br_fail("B001", "后端不存在或无法启动");
    if (!args || !args[0]) args = "{}";
    zhc_sb_init(&b);
    if (!b.p) return zhc_br_fail("B005", "内存不足");
    zhc_sb_puts(&b, "{\"版本\":\"1.0\",\"模块\":");
    zhc_json_str(&b, mod ? mod : "");
    zhc_sb_puts(&b, ",\"方法\":");
    zhc_json_str(&b, meth ? meth : "");
    zhc_sb_puts(&b, ",\"参数\":");
    zhc_sb_puts(&b, args);
    zhc_sb_putc(&b, '}');
    if (!b.p) return zhc_br_fail("B005", "内存不足");
    _snprintf_s(zhc_br_req, sizeof(zhc_br_req), _TRUNCATE, "%s\n", b.p);
    if (!WriteFile(zhc_br_in, zhc_br_req, (DWORD)strlen(zhc_br_req), &wr, NULL)) {
        zhc_br_stop();
        return zhc_br_fail("B001", "后端已断开");
    }
    FlushFileBuffers(zhc_br_in);
    r = zhc_br_readline(zhc_br_res, (int)sizeof(zhc_br_res), 30000);
    if (r == -2) return zhc_br_fail("B006", "调用超时（30s）");
    if (r < 0) { zhc_br_stop(); return zhc_br_fail("B001", "后端已退出"); }
    /* 契约 3.3：后端返回非协议 JSON 一律判 B002，绝不把垃圾文本当结果往上抛 */
    if (zhc_br_res[0] != '{' || strstr(zhc_br_res, "\"成功\"") == NULL)
        return zhc_br_fail("B002", "报文非法：后端响应不是协议 JSON");
    return zhc_br_res;
}

/* ---- 导出降级（OFFICE-WEB 契约 2.4 硬性条款）----
   桥不可用且目标为「表.导出xlsx」时，ZHC 自身写 CSV 顶替并返回 降级:true，
   保证无桥环境仍能出数据产物；文档／页面 不降级，原样透传 B001，绝不静默吞。
   单元格文本口径与桥侧 _单元文本 完全一致：空→""、布尔→true/false、
   浮点→最短往返表示（整数样值补 .0）、整数→十进制。 */
static void zhc_fmt_d_rt(double v, char* out, size_t cap) {
    char s[64];
    char dig[32];
    char fin[80];
    char es[16];
    const char* p;
    int prec, i, k, n, neg = 0, ex = 0, exp10, point, dlen;
    if (v != v) { sprintf_s(out, cap, "nan"); return; }
    if (v > 1.7976931348623157e308) { sprintf_s(out, cap, "inf"); return; }
    if (v < -1.7976931348623157e308) { sprintf_s(out, cap, "-inf"); return; }
    /* IR 口径对齐：JSON 落地用 %.15g，桥侧拿到的是该文本解析出的 double。
       降级写盘必须先做一次同样的往返，否则同一份 IR 经桥与经降级两条路的字节不一致。 */
    {
        char ir[64];
        sprintf_s(ir, sizeof(ir), "%.15g", v);
        v = strtod(ir, NULL);
    }
    if (v == 0.0) { sprintf_s(out, cap, (1.0 / v < 0.0) ? "-0.0" : "0.0"); return; }
    /* 第一步：找出能整值往返的最短有效位数（等价 Python 的 shortest repr 搜索） */
    for (prec = 1; prec <= 17; prec++) {
        sprintf_s(s, sizeof(s), "%.*e", prec - 1, v);
        if (strtod(s, NULL) == v) break;
    }
    /* 第二步：把 d.dddde±XX 拆成 数字串 dig 与十进制指数 exp10，再按 Python 规则重排。
       Python 的判据：-4 <= exp10 < 16 用定点（整数值补 .0），否则用 d.ddde±XX。 */
    p = s;
    if (*p == '-') { neg = 1; p++; }
    k = 0;
    for (; *p && *p != 'e' && *p != 'E'; p++) {
        if (*p == '.') continue;
        if (k < (int)sizeof(dig) - 1) dig[k++] = *p;
    }
    dig[k] = 0;
    if (*p == 'e' || *p == 'E') ex = atoi(p + 1);
    while (k > 1 && dig[k - 1] == '0') dig[--k] = 0;
    exp10 = ex;
    dlen = k;
    fin[0] = 0;
    if (exp10 >= -4 && exp10 < 16) {
        point = exp10 + 1;
        if (point <= 0) {
            k = 0;
            fin[k++] = '0'; fin[k++] = '.';
            for (i = 0; i < -point; i++) fin[k++] = '0';
            for (i = 0; i < dlen; i++) fin[k++] = dig[i];
            fin[k] = 0;
        } else if (point >= dlen) {
            k = 0;
            for (i = 0; i < dlen; i++) fin[k++] = dig[i];
            for (i = 0; i < point - dlen; i++) fin[k++] = '0';
            fin[k++] = '.'; fin[k++] = '0'; fin[k] = 0;
        } else {
            k = 0;
            for (i = 0; i < dlen; i++) {
                if (i == point) fin[k++] = '.';
                fin[k++] = dig[i];
            }
            fin[k] = 0;
        }
    } else {
        k = 0;
        fin[k++] = dig[0];
        if (dlen > 1) {
            fin[k++] = '.';
            for (i = 1; i < dlen; i++) fin[k++] = dig[i];
        }
        fin[k] = 0;
    }
    if (exp10 >= -4 && exp10 < 16) {
        sprintf_s(out, cap, "%s%s", neg ? "-" : "", fin);
    } else {
        sprintf_s(es, sizeof(es), "e%+03d", exp10);
        sprintf_s(out, cap, "%s%s%s", neg ? "-" : "", fin, es);
    }
}

static void zhc_cell_txt(zhc_val* v, char* out, size_t cap) {
    if (!v || v->t == ZHC_T_NULL) { out[0] = 0; return; }
    switch (v->t) {
    case ZHC_T_BOOL: sprintf_s(out, cap, "%s", v->b ? "true" : "false"); return;
    case ZHC_T_INT:  sprintf_s(out, cap, "%lld", (long long)v->i); return;
    case ZHC_T_FLT:  zhc_fmt_d_rt(v->d, out, cap); return;
    case ZHC_T_STR:  sprintf_s(out, cap, "%s", v->s ? v->s : ""); return;
    default:         sprintf_s(out, cap, "%s", zhc_tojson(v)); return;
    }
}

static void zhc_csv_fld(zhc_sb* b, const char* s) {
    int need, i, n;
    if (!s) s = "";
    need = (strpbrk(s, ",\"\r\n") != NULL);
    if (need) zhc_sb_putc(b, '"');
    n = (int)strlen(s);
    for (i = 0; i < n; i++) {
        if (s[i] == '"') zhc_sb_putc(b, '"');
        zhc_sb_putc(b, s[i]);
    }
    if (need) zhc_sb_putc(b, '"');
}

/* 逐级建父目录：路径统一 UTF-8 → UTF-16 走宽字符 API，中文目录名不会失真 */
static void zhc_mkpath_u(const char* path) {
    char tmp[2048];
    int i, n;
    wchar_t* w;
    if (!path) return;
    n = (int)strlen(path);
    if (n <= 0 || n >= (int)sizeof(tmp)) return;
    memcpy(tmp, path, (size_t)n + 1);
    for (i = 0; i < n; i++) {
        if (tmp[i] == '/' || tmp[i] == '\\') {
            char c;
            if (i == 0) continue;
            if (i == 2 && tmp[1] == ':') continue;
            c = tmp[i];
            tmp[i] = 0;
            w = zhc_br_w(tmp);
            if (w) { CreateDirectoryW(w, NULL); free(w); }
            tmp[i] = c;
        }
    }
}

/* 表 IR 落地成 utf-8-sig CSV，行尾 CRLF（与桥侧 csv.writer 默认一致）
   返回写盘字节数；任何一步写不进去就返回 -1，绝不假报成功。 */
static int zhc_tab_csv(zhc_val* t, const char* path) {
    zhc_sb b;
    char cell[16384];
    int i, j, bytes, w;
    if (!t || t->t != ZHC_T_TAB) return -1;
    zhc_sb_init(&b);
    if (!b.p) return -1;
    for (i = 0; i < t->ncol; i++) {
        if (i) zhc_sb_putc(&b, ',');
        zhc_csv_fld(&b, (t->col && t->col[i]) ? t->col[i] : "");
    }
    zhc_sb_puts(&b, "\r\n");
    for (i = 0; i < t->nrow; i++) {
        zhc_val* r = t->row[i];
        for (j = 0; j < t->ncol; j++) {
            zhc_val* v = NULL;
            int k;
            if (j) zhc_sb_putc(&b, ',');
            if (r && r->t == ZHC_T_REC) {
                k = zhc_rec_find(r, (t->col && t->col[j]) ? t->col[j] : "");
                if (k >= 0) v = r->kv[k].v;
            }
            zhc_cell_txt(v, cell, sizeof(cell));
            zhc_csv_fld(&b, cell);
        }
        zhc_sb_puts(&b, "\r\n");
    }
    bytes = (int)b.n + 3;
    zhc_mkpath_u(path);
    w = zhc_write_file(path, "\xEF\xBB\xBF", 0);
    if (w != 3) { free(b.p); return -1; }
    w = zhc_write_file(path, b.p, 1);
    if (w != (int)b.n) { free(b.p); return -1; }
    free(b.p);
    return bytes;
}

static int zhc_json_false(const char* s, const char* key) {
    char pat[64];
    const char* p;
    if (!s || !key) return 0;
    sprintf_s(pat, sizeof(pat), "\"%s\"", key);
    p = strstr(s, pat);
    if (!p) return 0;
    p += strlen(pat);
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
    if (*p != ':') return 0;
    p++;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
    return (*p == 'f' || *p == 'F') ? 1 : 0;
}

static const char* zhc_export_call(const char* mod, const char* meth, const char* args) {
    const char* r;
    const char* m = mod ? mod : "";
    const char* f = meth ? meth : "";
    zhc_val* req;
    zhc_val* tab = NULL;
    zhc_val* pv = NULL;
    char csv[1024];
    char tail[128];
    zhc_sb out;
    int n, k, bytes;

    r = zhc_bridge_call(m, f, args);
    if (strcmp(m, "表") != 0 || strcmp(f, "导出xlsx") != 0) return r;
    if (!zhc_json_false(r, "成功")) return r;
    /* 只对「后端不可用(B001)」与「缺依赖(B003)」降级；参数错/写盘错/超时属于
       调用方或环境问题，必须原样暴露，严禁用 CSV 掩盖真实故障。 */
    if (strstr(r, "B001") == NULL && strstr(r, "B003") == NULL) return r;
    req = zhc_fromjson((args && args[0]) ? args : "{}");
    if (!req || req->t != ZHC_T_REC) return r;
    k = zhc_rec_find(req, "表");
    if (k >= 0) tab = req->kv[k].v;
    k = zhc_rec_find(req, "路径");
    if (k >= 0) pv = req->kv[k].v;
    if (!tab || tab->t != ZHC_T_TAB) return r;
    if (!pv || pv->t != ZHC_T_STR || !pv->s || !pv->s[0]) return r;
    sprintf_s(csv, sizeof(csv), "%s", pv->s);
    n = (int)strlen(csv);
    if (n > 4 && _stricmp(csv + n - 4, ".csv") == 0) {
        /* 已是 csv 后缀，直接沿用，绝不叠成 .csv.csv */
    } else {
        if (n > 5 && _stricmp(csv + n - 5, ".xlsx") == 0) { csv[n - 5] = 0; }
        strcat_s(csv, sizeof(csv), ".csv");
    }
    bytes = zhc_tab_csv(tab, csv);
    if (bytes < 0) return zhc_br_fail("B005", "降级写盘失败：目录不可创建或磁盘不可写");
    zhc_sb_init(&out);
    if (!out.p) return r;
    zhc_sb_puts(&out, "{\"成功\":true,\"降级\":true,\"实际格式\":\"csv\",\"原因\":");
    zhc_json_str(&out, r);
    zhc_sb_puts(&out, ",\"结果\":{\"路径\":");
    zhc_json_str(&out, csv);
    sprintf_s(tail, sizeof(tail), ",\"行数\":%d,\"列数\":%d,\"字节\":%d}}", tab->nrow, tab->ncol, bytes);
    zhc_sb_puts(&out, tail);
    return out.p;
}



int main(void) {
    zhc_init_args();
    SetConsoleOutputCP(65001);
    SetConsoleCP(65001);
    const char* v1 = "";
    const char* v2 = zhc_read_file((const char*)("\x73\x71\x75\x61\x72\x65\x2e\x74\x78\x74"));
    zhc_concat((const char*)(v1),(const char*)(v2));
    int64_t v3 = 0LL;
    {
    int64_t _b = 1LL, _e = 5LL, _s = 1LL;
    for (int64_t v4 = _b; _s > 0 ? v4 <= _e : v4 >= _e; v4 += _s) {
    zhc_write_line((const char*)("\x73\x71\x75\x61\x72\x65\x2e\x74\x78\x74"),(const char*)(zhc_tmp_i((int64_t)(((v4) * (v4))))));
    }
    }
    v2 = zhc_read_file((const char*)("\x73\x71\x75\x61\x72\x65\x2e\x74\x78\x74"));
    zhc_concat((const char*)(v1),(const char*)(v2));
    printf("%s", (const char*)("\xe6\x96\x87\xe4\xbb\xb6\xe5\xad\x97\xe7\xac\xa6\xe6\x95\xb0\xef\xbc\x9a"));
    printf("%lld", (long long)(zhc_textlen((const char*)(zhc_free_text((const char*)(v1))))));
    printf("\n");
    printf("%s", (const char*)(v2));
    printf("\n");
    return 0;
}