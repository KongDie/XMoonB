#pragma once
#include <windows.h>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <vector>

namespace neox {
namespace fs=std::filesystem;
using std::string;
using std::wstring;
using std::runtime_error;

inline fs::path moduleFile(HMODULE module) {
    wstring path(32768,0);
    DWORD n=GetModuleFileNameW(module,path.data(),static_cast<DWORD>(path.size()));
    if(!n || n>=path.size()) throw runtime_error("cannot locate module");
    path.resize(n);
    return fs::path(path);
}

struct Settings {
    fs::path file;
    explicit Settings(const fs::path& root):file(root/L"loader.ini"){}
    wstring get(const wchar_t* key,const wchar_t* fallback=L"") const {
        wchar_t text[1024];
        DWORD n=GetPrivateProfileStringW(L"NeoX",key,fallback,text,1024,file.c_str());
        if(n>=1023) throw runtime_error("option too long");
        return {text,n};
    }
    int number(const wchar_t* key,int fallback,int low,int high) const {
        auto s=get(key,std::to_wstring(fallback).c_str());
        if(s.empty() || s.size()>8 || s.find_first_not_of(L"0123456789")!=wstring::npos)
            throw runtime_error("expected an integer");
        int n=std::stoi(s);
        if(n<low || n>high) throw runtime_error("option out of range");
        return n;
    }
    static std::vector<wstring> list(const wstring& s) {
        std::vector<wstring> items;
        for(size_t pos=0;pos<s.size();) {
            auto end=s.find(L',',pos);
            auto item=s.substr(pos,end-pos);
            item.erase(0,item.find_first_not_of(L" \t"));
            item.erase(item.find_last_not_of(L" \t")+1);
            if(item.empty() || item.size()>180 || item.find_first_of(L"/\\:")!=wstring::npos)
                throw runtime_error("expected a name without a path");
            items.push_back(item);
            if(end==wstring::npos) break;
            pos=end+1;
        }
        return items;
    }
    bool enabled() const {
        if(!fs::is_regular_file(file) || fs::is_symlink(file) || get(L"Enabled")!=L"1") return false;
        auto exe=get(L"Executable");
        return exe.empty() || !_wcsicmp(moduleFile(nullptr).filename().c_str(),exe.c_str());
    }
    int timeout=0,settle=0,tick=0,pending=0;
    wstring mode,python;
    std::vector<wstring> engines;
    std::vector<string> ready;
    void read() {
        timeout=number(L"TimeoutMs",90000,100,600000);
        settle=number(L"SettleMs",2000,0,60000);
        tick=number(L"TickMs",33,10,1000);
        pending=number(L"PendingMs",3000,100,60000);
        engines=list(get(L"EngineModules",L"neox_engine.dll"));
        if(engines.empty()) throw runtime_error("empty EngineModules");
        for(auto& name:engines) {
            if(_wcsicmp(fs::path(name).extension().c_str(),L".dll")) throw runtime_error("expected engine DLL name");
        }
        mode=get(L"Python",L"auto");
        if(mode!=L"auto" && mode!=L"off" && mode!=L"required") throw runtime_error("invalid Python mode");
        python=get(L"PythonModule");
        if(!python.empty() && (list(python).size()!=1 || _wcsicmp(fs::path(python).extension().c_str(),L".dll")))
            throw runtime_error("invalid PythonModule");
        for(auto& name:list(get(L"ReadyModules"))) ready.push_back(fs::path(name).u8string());
        if(!ready.empty()) {
            if(mode==L"off") throw runtime_error("ReadyModules requires Python");
            mode=L"required";
        }
    }
};
}
