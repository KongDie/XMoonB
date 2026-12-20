// Version APIs keep working independently of the mod host.
#include <windows.h>
#include <winver.h>
#include <atomic>
#include <cstring>

static_assert(sizeof(void*)==8, "Build the NeoX package for Windows x64");

namespace {
HMODULE systemVersion() {
    static std::atomic<HMODULE> cached{nullptr};
    if(auto module=cached.load()) return module;
    wchar_t path[MAX_PATH+1];
    const UINT n=GetSystemDirectoryW(path,MAX_PATH+1);
    constexpr wchar_t tail[]=L"\\version.dll";
    if(!n || n+sizeof(tail)/sizeof(wchar_t)>MAX_PATH+1) return nullptr;
    std::memcpy(path+n,tail,sizeof(tail));
    HMODULE loaded=LoadLibraryExW(path,nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
    HMODULE previous=nullptr;
    if(loaded && !cached.compare_exchange_strong(previous,loaded)) {
        FreeLibrary(loaded);
        return previous;
    }
    return loaded;
}

template<class F,class... Args>
auto forwardVersion(const char* name, Args... args) -> decltype(F{}(args...)) {
    DWORD error=GetLastError();
    auto module=systemVersion();
    auto proc=module?GetProcAddress(module,name):nullptr;
    if(!proc) {
        SetLastError(ERROR_PROC_NOT_FOUND);
        return 0;
    }
    F fn;
    static_assert(sizeof(fn)==sizeof(proc));
    std::memcpy(&fn,&proc,sizeof(fn));
    SetLastError(error);
    return fn(args...);
}
}

#define FORWARD(result, name, params, ...) \
    extern "C" result WINAPI name params { \
        return forwardVersion<decltype(&name)>(#name,__VA_ARGS__); \
    }
FORWARD(DWORD,GetFileVersionInfoSizeA,(LPCSTR a,LPDWORD b),a,b)
FORWARD(DWORD,GetFileVersionInfoSizeW,(LPCWSTR a,LPDWORD b),a,b)
FORWARD(DWORD,GetFileVersionInfoSizeExA,(DWORD a,LPCSTR b,LPDWORD c),a,b,c)
FORWARD(DWORD,GetFileVersionInfoSizeExW,(DWORD a,LPCWSTR b,LPDWORD c),a,b,c)
FORWARD(BOOL,GetFileVersionInfoA,(LPCSTR a,DWORD b,DWORD c,LPVOID d),a,b,c,d)
FORWARD(BOOL,GetFileVersionInfoW,(LPCWSTR a,DWORD b,DWORD c,LPVOID d),a,b,c,d)
FORWARD(BOOL,GetFileVersionInfoExA,(DWORD a,LPCSTR b,DWORD c,DWORD d,LPVOID e),a,b,c,d,e)
FORWARD(BOOL,GetFileVersionInfoExW,(DWORD a,LPCWSTR b,DWORD c,DWORD d,LPVOID e),a,b,c,d,e)
FORWARD(BOOL,VerQueryValueA,(LPCVOID a,LPCSTR b,LPVOID* c,PUINT d),a,b,c,d)
FORWARD(BOOL,VerQueryValueW,(LPCVOID a,LPCWSTR b,LPVOID* c,PUINT d),a,b,c,d)
FORWARD(DWORD,VerFindFileA,(DWORD a,LPSTR b,LPSTR c,LPSTR d,LPSTR e,PUINT f,LPSTR g,PUINT h),a,b,c,d,e,f,g,h)
FORWARD(DWORD,VerFindFileW,(DWORD a,LPWSTR b,LPWSTR c,LPWSTR d,LPWSTR e,PUINT f,LPWSTR g,PUINT h),a,b,c,d,e,f,g,h)
FORWARD(DWORD,VerInstallFileA,(DWORD a,LPSTR b,LPSTR c,LPSTR d,LPSTR e,LPSTR f,LPSTR g,PUINT h),a,b,c,d,e,f,g,h)
FORWARD(DWORD,VerInstallFileW,(DWORD a,LPWSTR b,LPWSTR c,LPWSTR d,LPWSTR e,LPWSTR f,LPWSTR g,PUINT h),a,b,c,d,e,f,g,h)
#undef FORWARD
