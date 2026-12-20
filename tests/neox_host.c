// Real import-table load of the local version.dll in an isolated test EXE.
#include <windows.h>
#include <winver.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    wchar_t path[MAX_PATH];
    if(!GetSystemDirectoryW(path,MAX_PATH-16)) return 10;
    wcscat(path,L"\\kernel32.dll");
    DWORD unused=0;
    DWORD size=GetFileVersionInfoSizeW(path,&unused);
    if(!size) return 11;
    void* data=malloc(size);
    if(!data || !GetFileVersionInfoW(path,0,size,data)) return 12;
    VS_FIXEDFILEINFO* info=NULL;
    UINT len=0;
    if(!VerQueryValueW(data,L"\\",(void**)&info,&len) || !info || info->dwSignature!=0xfeef04bd) return 13;
    free(data);
    HMODULE m=GetModuleHandleW(L"version.dll");
    int (*state)(void);
    int (*post)(const char*);
    void (*stop)(void);
    FARPROC p=GetProcAddress(m,"XMoonB_Status");
    memcpy(&state,&p,sizeof(p));
    p=GetProcAddress(m,"XMoonB_PostCommand");
    memcpy(&post,&p,sizeof(p));
    p=GetProcAddress(m,"XMoonB_RequestStop");
    memcpy(&stop,&p,sizeof(p));
    if(!state || !post || !stop) return 14;
    Sleep(120);
    if(state()!=0) return 15;
    if(!LoadLibraryExW(L"neox_engine.dll",NULL,LOAD_LIBRARY_SEARCH_APPLICATION_DIR)) return 16;
    for(int i=0;i<250 && state()==0;i++) Sleep(10);
    if(state()!=1 || !post("hello")) return 17;
    Sleep(200);
    stop();
    for(int i=0;i<250 && state()==1;i++) Sleep(10);
    return state()==2?0:18;
}
