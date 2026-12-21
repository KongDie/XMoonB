#include "settings.hpp"
#include <xmoonb/host.hpp>
#include <atomic>
#include <chrono>
#include <cstring>

namespace neox {
using Clock=std::chrono::steady_clock;
using Millis=std::chrono::milliseconds;
enum State { Failed=-1, Waiting=0, Active=1, Stopped=2 };
std::atomic<int> status{Waiting};
std::atomic<bool> stopping{false};
SRWLOCK lock=SRWLOCK_INIT;
char command[4096]{};

// Borrow only the engine's already loaded interpreter. Never initialize or
// finalize it. Keep the exporting image alive while using its C API.
struct Python {
    HMODULE module=nullptr;
    using Call=int(*)(void*);
    int (*initialized)()=nullptr;
    int (*finalizing)()=nullptr;
    int (*post)(Call,void*)=nullptr;
    void* (*modules)()=nullptr;
    void* (*get)(void*,const char*)=nullptr;
    Python()=default;
    Python(const Python&)=delete;
    ~Python(){detach();}
    void detach(){if(module) FreeLibrary(module); module=nullptr;}
    template<class F> void bind(F& fn,const char* name) {
        auto p=GetProcAddress(module,name);
        static_assert(sizeof(fn)==sizeof(p));
        std::memcpy(&fn,&p,sizeof(fn));
    }
    void attach(const wstring& name) {
        if(module || !GetModuleHandleExW(0,name.c_str(),&module)) return;
        bind(initialized,"Py_IsInitialized");
        bind(finalizing,"Py_IsFinalizing");
        bind(post,"Py_AddPendingCall");
        bind(modules,"PyImport_GetModuleDict");
        bind(get,"PyDict_GetItemString");
    }
    bool alive() const {return initialized && initialized() && !(finalizing && finalizing());}
};

struct Session {
    fs::path root;
    Settings cfg;
    std::ofstream log;
    wstring engine;
    Python py;
    bool pythonReady=false,mainThread=false,done=false;
    std::unique_ptr<xmoonb::Host> host;
    Clock::time_point last,modulesSince{};
    DWORD owner=0;
    explicit Session(HMODULE self):root(moduleFile(self).parent_path()/L"XMoonB"),cfg(root) {}
    void write(const string& line) {
        if(log) log<<line<<std::endl;
        else OutputDebugStringA(("[XMoonB] "+line+"\n").c_str());
    }
    bool prepare() {
        auto attr=GetFileAttributesW(root.c_str());
        if(attr==INVALID_FILE_ATTRIBUTES || (attr&FILE_ATTRIBUTE_REPARSE_POINT) || !cfg.enabled()) return false;
        const auto path=root/L"LogOutput.log";
        if(!fs::is_symlink(fs::symlink_status(path))) log.open(path,std::ios::trunc);
        write("[boot] XMoonB 3.0 Preview 1 NeoX x64 | "+moduleFile(nullptr).filename().u8string());
        cfg.read();
        auto deadline=Clock::now()+Millis(cfg.timeout);
        auto detected=deadline;
        write("[boot] waiting for NeoX");
        while(!stopping && Clock::now()<deadline) {
            if(engine.empty()) {
                for(auto& name:cfg.engines) if(GetModuleHandleW(name.c_str())) {
                    engine=name;
                    detected=Clock::now();
                    write("[boot] engine="+fs::path(engine).u8string());
                    break;
                }
            }
            if(!engine.empty()) {
                if(cfg.mode!=L"off") py.attach(cfg.python.empty()?engine:cfg.python);
                pythonReady=py.alive();
                if(Clock::now()-detected>=Millis(cfg.settle) &&
                   (pythonReady || cfg.mode==L"off" || (cfg.mode==L"auto" && !py.initialized))) break;
            }
            Sleep(50);
        }
        if(stopping) return false;
        if(engine.empty() || !GetModuleHandleW(engine.c_str())) throw runtime_error("NeoX engine not found before timeout");
        if(Clock::now()-detected<Millis(cfg.settle)) throw runtime_error("engine settle timeout");
        if(!pythonReady && cfg.mode==L"required") throw runtime_error("Python initialization timeout");
        if(cfg.mode==L"required" && !py.post) throw runtime_error("Py_AddPendingCall unavailable");
        if(!cfg.ready.empty() && (!py.modules || !py.get))
            throw runtime_error("ReadyModules needs the Python module dictionary APIs");
        mainThread=pythonReady && py.post;
        if(!mainThread) {
            py.detach();
            write("[boot] native worker mode");
        }
        return true;
    }
    bool modulesReady() {
        if(cfg.ready.empty()) return true;
        // This path only runs in a pending call, with the interpreter lock held.
        auto dict=py.modules();
        if(!dict) return false;
        for(auto& name:cfg.ready) if(!py.get(dict,name.c_str())) {
            modulesSince={};
            return false;
        }
        if(modulesSince==Clock::time_point{}) modulesSince=Clock::now();
        return Clock::now()-modulesSince>=Millis(cfg.settle);
    }
    void start() {
        owner=GetCurrentThreadId();
        host=std::make_unique<xmoonb::Host>(root,[this](const char* s){write(s);});
        auto node=host->objects().add("neox","NeoX");
        node.read<string>("engine",[this]{return fs::path(engine).u8string();});
        node.read<bool>("pythonReady",[this]{return pythonReady;});
        node.read<bool>("pythonThread",[this]{return mainThread;});
        node.read<int64_t>("threadId",[this]{return static_cast<int64_t>(owner);});
        write(mainThread?"[boot] starting on Python main thread":"[boot] starting on native worker");
        host->start({},false,false,"neox");
        size_t active=0;
        auto list=host->modules();
        for(auto& m:list) {
            if(m.active) ++active;
            write("[plugin] "+m.id+" "+m.version+" "+m.status);
        }
        host->publish("neox.ready",fs::path(engine).u8string());
        write("[boot] ready "+std::to_string(active)+"/"+std::to_string(list.size()));
        last=Clock::now();
        status=Active;
    }
    // Never move an active Host between the worker and Python's main thread.
    void step() noexcept {
        try {
            if(owner && owner!=GetCurrentThreadId()) throw runtime_error("callback thread changed");
            if(stopping) {
                host.reset();
                write("[boot] stopped");
                done=true;
            } else if(!host) {
                if(modulesReady()) start();
            } else {
                char line[sizeof(command)];
                AcquireSRWLockExclusive(&lock);
                std::memcpy(line,command,sizeof(line));
                command[0]=0;
                ReleaseSRWLockExclusive(&lock);
                if(line[0] && !host->execute(line)) write("[command] unknown command");
                auto now=Clock::now();
                host->tick(std::chrono::duration<double>(now-last).count());
                last=now;
            }
        } catch(const std::exception& e) {
            write(string("[error] ")+e.what());
            status=Failed;
            done=true;
            if(owner==GetCurrentThreadId()) host.reset();
        } catch(...) {
            status=Failed;
            done=true;
            if(owner==GetCurrentThreadId()) host.reset();
        }
    }
};

// At most one interpreter callback is outstanding. A canceled callback must
// never dereference the old Session, even if Python resumes much later.
enum Slot { Idle, Queued, Executing, Canceled };
std::atomic<int> slot{Idle};
int pendingCall(void* context) {
    int expected=Queued;
    if(slot.compare_exchange_strong(expected,Executing)) {
        static_cast<Session*>(context)->step();
        slot=Idle;
    }
    return 0;
}

void drive(Session& s,bool& retain) {
    const auto deadline=Clock::now()+Millis(s.cfg.timeout);
    Clock::time_point queueFullSince{};
    while(!s.done) {
        if(!GetModuleHandleW(s.engine.c_str())) stopping=true;
        if(!s.host && Clock::now()>=deadline) throw runtime_error("readiness timeout, check ReadyModules");
        if(!s.mainThread) {
            s.step();
        } else {
            if(!s.py.alive()) throw runtime_error("interpreter is shutting down");
            // A scene load can pause Python for many seconds. Only switch to
            // native dispatch before creating the Host, never after activation.
            const bool active=bool(s.host);
            const auto posted=Clock::now();
            bool timedOut=false;
            slot=Queued;
            if(s.py.post(pendingCall,&s)!=0) {
                slot=Idle;
                if(queueFullSince==Clock::time_point{}) queueFullSince=posted;
                timedOut=(!active || stopping) && posted-queueFullSince>=Millis(s.cfg.pending);
            } else {
                queueFullSince={};
                while(slot!=Idle) {
                    if(Clock::now()-posted>=Millis(s.cfg.pending) &&
                       (!active || stopping || !s.py.alive())) {
                        int expected=Queued;
                        if(slot.compare_exchange_strong(expected,Canceled)) {
                            retain=true; // Python may still call pendingCall after timeout.
                            timedOut=true;
                            break;
                        }
                    }
                    Sleep(active?10:5);
                }
            }
            if(timedOut) {
                if(s.host || s.cfg.mode==L"required") throw runtime_error("Python pending call timeout");
                s.write("[boot] Python not pumping callbacks, using native worker");
                s.mainThread=false;
                s.py.detach();
            }
        }
        if(!s.done) Sleep(s.cfg.tick);
    }
}

DWORD WINAPI worker(void* context) {
    bool retain=false;
    try {
        auto session=std::make_unique<Session>(static_cast<HMODULE>(context));
        auto& s=*session;
        try {
            if(s.prepare()) drive(s,retain);
        } catch(const std::exception& e) {
            s.write(string("[error] ")+e.what());
            status=Failed;
        }
        if(s.host && s.owner!=GetCurrentThreadId()) {
            // The interpreter stopped dispatching. Calling mod destructors
            // on the wrong thread or under the loader lock is unsafe.
            s.write("[boot] owner thread unavailable, leaving modules until process exit");
            s.log.close();
            session.release(); // keep callback targets alive with the abandoned Host
            retain=true;
        }
    } catch(...) {
        status=Failed;
        OutputDebugStringA("[XMoonB] startup failed\n");
    }
    if(status!=Failed) status=Stopped;
    if(!retain) FreeLibraryAndExitThread(static_cast<HMODULE>(context),0);
    return 0;
}
}

extern "C" int XMoonB_Status() {return neox::status.load();}
extern "C" void XMoonB_RequestStop() {neox::stopping=true;}
extern "C" int XMoonB_PostCommand(const char* line) {
    using namespace neox;
    if(!line || !*line || status!=Active || stopping) return 0;
    auto n=std::strlen(line);
    if(n>=sizeof(command)) return 0;
    AcquireSRWLockExclusive(&lock);
    bool accepted=!command[0];
    if(accepted) std::memcpy(command,line,n+1);
    ReleaseSRWLockExclusive(&lock);
    return accepted?1:0;
}

BOOL WINAPI DllMain(HMODULE module,DWORD reason,LPVOID) {
    if(reason==DLL_PROCESS_ATTACH) {
        // Take a reference before handing off. No I/O, loading, blocking
        // waits, runtime callbacks or interpreter work under the loader lock.
        HMODULE owned=nullptr;
        if(GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
                              reinterpret_cast<LPCWSTR>(module),&owned)) {
            HANDLE thread=CreateThread(nullptr,0,neox::worker,owned,0,nullptr);
            if(thread) CloseHandle(thread);
            else neox::status=neox::Failed;
        } else neox::status=neox::Failed;
    }
    return TRUE;
}
