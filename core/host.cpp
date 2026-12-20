#define NX_BUILD_RUNTIME
#include <nxe/host.h>
#include "runtime.hpp"
#include "../bindings/game_registry.hpp"
#include <thread>
#include <stdexcept>

struct NXHost {
    std::unique_ptr<nxe::GameRegistry> game;
    nxe::Runtime runtime;
    std::thread::id thread=std::this_thread::get_id();
    bool busy=false;
    bool running=false;
    NXHost(const std::filesystem::path& dir,NXLogSink log,void* user)
        :runtime(dir,log?nxe::Runtime::Log([=](const std::string& s){log(user,s.c_str());}):nxe::Runtime::Log{}) {}
    bool available() const {return thread==std::this_thread::get_id() && !busy;}
};
namespace {
template<class Fn> int call(NXHost* host,Fn fn) noexcept {
    if(!host || !host->available()) return -1;
    host->busy=true;
    int code=-1;
    try {code=fn(host->runtime);} catch(...) {}
    host->busy=false;
    return code;
}
}
extern "C" {
NXHost* NX_CALL nx_host_v2_create(const char* path,NXLogSink sink,void* arg) {
    if(!path) return nullptr;
    try {
        auto dir=std::filesystem::u8path(path);
        if(!dir.is_absolute() || !std::filesystem::is_directory(dir)) return nullptr;
        return new NXHost(dir,sink,arg);
    } catch(...) {return nullptr;}
}
void NX_CALL nx_host_v2_destroy(NXHost* h) {
    if(h && h->available()) {
        h->busy=true;
        h->runtime.stop();
        delete h;
    }
}
const NXGameBindingsV1* NX_CALL nx_host_v2_game(NXHost* h) {
    if(!h || !h->available() || h->running) return nullptr;
    try {
        if(!h->game) {
            auto game=std::make_unique<nxe::GameRegistry>();
            h->runtime.service(NX_GAME,game->service(),NX_GAME_VERSION);
            h->game=std::move(game);
        }
        return &h->game->bindings();
    }catch(...) {return nullptr;}
}
int NX_CALL nx_host_v2_service(NXHost* h,const char* id,uint32_t abi,uint32_t bytes,const void* api){
    return call(h,[&](nxe::Runtime& r){
        if(!id) return -1;
        r.service(id,abi,bytes,api);return 1;
    });
}
int NX_CALL nx_host_v2_reserve(NXHost* h,const char* command) {
    return call(h,[&](nxe::Runtime& r){
        if(!command) return -1;
        r.reserve(command);return 1;
    });
}
int NX_CALL nx_host_v2_action(NXHost* h,const char* id,uint32_t abi,uint32_t bytes){
    return call(h,[&](nxe::Runtime& r){
        if(!id) return -1;
        r.declareAction(id,abi,bytes);return 1;
    });
}
int NX_CALL nx_host_v2_start(NXHost* h,const char* const* ids,uint32_t count,int vanilla){
    return call(h,[&](nxe::Runtime& r){
        if(h->running || (count && !ids)) return -1;
        std::vector<std::string> disabled;
        for(uint32_t i=0;i<count;++i) {
            if(!ids[i]) return -1;
            disabled.emplace_back(ids[i]);
        }
        r.start(disabled,vanilla!=0);
        h->running=true;
        return 1;
    });
}
int NX_CALL nx_host_v2_commands(NXHost* h,NXLogSink sink,void* user) {
    return call(h,[&](nxe::Runtime& r){
        if(!sink) return -1;
        for(const auto& command:r.commands()) sink(user,command.c_str());
        return 1;
    });
}
int NX_CALL nx_host_v2_report(NXHost* h,NXStatusSink sink,void* user) {
    return call(h,[&](nxe::Runtime& r){
        if(!sink) return -1;
        for(auto& m:r.modules()) sink(user,m.id.c_str(),m.version.c_str(),m.status.c_str(),m.active?1:0);
        return 1;
    });
}
int NX_CALL nx_host_v2_publish(NXHost* h,const char* topic,const char* payload){
    return call(h,[&](nxe::Runtime& r)->int {
        if(!h->running || !topic) return -1;
        return r.publish(topic,payload?payload:"");
    });
}
int NX_CALL nx_host_v2_execute(NXHost* h,const char* line){
    return call(h,[&](nxe::Runtime& r)->int {
        if(!h->running || !line) return -1;
        return r.execute(line);
    });
}
int NX_CALL nx_host_v2_update(NXHost* h,double seconds){
    return call(h,[&](nxe::Runtime& r){
        if(!h->running) return -1;
        r.update(seconds);return 1;
    });
}
int NX_CALL nx_host_v2_apply(NXHost* h,const char* id,uint32_t abi,uint32_t bytes,void* draft){
    return call(h,[&](nxe::Runtime& r)->int {
        if(!h->running || !id || !draft) return -1;
        return r.filterDraft(id,abi,bytes,draft);
    });
}
int NX_CALL nx_host_v2_stop(NXHost* h){
    return call(h,[&](nxe::Runtime& r){r.stop();h->running=false;return 1;});
}
}
