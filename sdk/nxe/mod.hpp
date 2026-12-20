#pragma once
#include "abi.h"
#include <exception>
#include <string>
#include <functional>
#include <list>
#include <utility>
#include <stdexcept>
#include <type_traits>

namespace nxe {
class Context {
    const NXContext* ctx{};
    struct Handler {
        Context* owner;
        std::function<bool(void*)> callback;
        static int NX_CALL call(void* arg,void* data) noexcept {
            auto& h=*static_cast<Handler*>(arg);
            try {return h.callback(data)?NX_CONTINUE:NX_CANCEL;}
            catch(const std::exception& e) {h.owner->ctx->log(h.owner->ctx->self,e.what());}
            catch(...) {}
            return NX_FAILED;
        }
    };
    std::list<Handler> filters;
public:
    explicit Context(const NXContext* api):ctx(api){}
    void log(const std::string& message) const { ctx->log(ctx->self,message.c_str()); }
    template<class T> const T* find(const char* id,uint32_t abi=1) const {
        static_assert(std::is_standard_layout<T>::value,"Use C-compatible service tables");
        return static_cast<const T*>(ctx->find(ctx->self,id,abi,sizeof(T)));
    }
    template<class T> const T& require(const char* id,uint32_t abi=1) const {
        auto t=find<T>(id,abi);
        if(!t) throw std::runtime_error(std::string("missing service ")+id);
        return *t;
    }
    template<class T> void provide(const char* id,T& table,uint32_t abi=1) const {
        static_assert(std::is_standard_layout<T>::value,"Use C-compatible service tables");
        if(!ctx->provide(ctx->self,id,abi,sizeof(T),&table)) throw std::runtime_error("service registration failed");
    }
    Context(const Context&)=delete;
    Context& operator=(const Context&)=delete;
    template<class T,class F> void before(const char* action,F callback,uint32_t abi=1) {
        static_assert(std::is_standard_layout<T>::value && std::is_trivially_copyable<T>::value,
                      "Use a plain C action structure");
        filters.push_back({this,[f=std::move(callback)](void* value) mutable -> bool {
            return f(*static_cast<T*>(value));
        }});
        if(!ctx->before(ctx->self,action,abi,sizeof(T),Handler::call,&filters.back())) {
            filters.pop_back();
            throw std::runtime_error("action registration failed");
        }
    }
    void listen(const char* topic) const {
        if(!ctx->listen(ctx->self,topic)) throw std::runtime_error("event subscription failed");
    }
    bool emit(const char* topic,const std::string& data={}) const { return ctx->emit(ctx->self,topic,data.c_str())!=0; }
    void command(const char* name,const char* help) const {
        if(!ctx->command(ctx->self,name,help)) throw std::runtime_error(std::string("command unavailable: ")+name);
    }
    std::string setting(const char* key,const std::string& fallback={}) const {
        return ctx->setting(ctx->self,key,fallback.c_str());
    }
    bool save(const char* key,const std::string& value) const {return ctx->save(ctx->self,key,value.c_str())!=0;}
};
struct Mod {
    virtual ~Mod()=default;
    virtual void onLoad(Context&) {}
    virtual void onReady(Context&) {}
    virtual void onUpdate(Context&,double) {}
    virtual void onEvent(Context&,const std::string&,const std::string&,const std::string&) {}
    virtual void onCommand(Context&,const std::string&,const std::string&) {}
    virtual void onUnload(Context&) {}
};
namespace detail {
template<class T> struct Bind {
    Context ctx;
    T mod;
    explicit Bind(const NXContext* c):ctx(c){}
    template<class F> static int invoke(void* state,F fn) noexcept {
        auto& b=*static_cast<Bind*>(state);
        try { fn(b.mod,b.ctx);return 1; }
        catch(const std::exception& e) {b.ctx.log(e.what());}
        catch(...) {b.ctx.log("unknown callback error");}
        return 0;
    }
    static int NX_CALL load(const NXContext* h,void** out) noexcept {
        if(!h || h->abi!=NX_ABI || h->size<sizeof(NXContext) || !out) return 0;
        try { *out=new Bind(h); } catch(...) {return 0;}
        return invoke(*out,[](Mod& m,Context& c){m.onLoad(c);});
    }
    static int NX_CALL ready(void* s){return invoke(s,[](Mod& m,Context& c){m.onReady(c);});}
    static int NX_CALL update(void* s,double dt){return invoke(s,[&](Mod& m,Context& c){m.onUpdate(c,dt);});}
    static int NX_CALL event(void* s,const char* sender,const char* topic,const char* payload){
        return invoke(s,[&](Mod& m,Context& c){m.onEvent(c,sender,topic,payload);});
    }
    static int NX_CALL command(void* s,const char* cmd,const char* args){
        return invoke(s,[&](Mod& m,Context& c){m.onCommand(c,cmd,args);});
    }
    static void NX_CALL unload(void* s) noexcept {
        if(!s) return;
        invoke(s,[](Mod& m,Context& c){m.onUnload(c);});
        delete static_cast<Bind*>(s);
    }
};
}
}
// One export per shared library. Dependencies: "first.mod@1.0.0,second.mod@2.0.0".
#define NXE_MOD(Type,Id,Name,Version,Needs) \
extern "C" NX_EXPORT const NXModule* NX_CALL nxe_query_v2() { \
    using B=nxe::detail::Bind<Type>; \
    static const NXModule mod={NX_ABI,sizeof(NXModule),Id,Name,Version,Needs, \
        B::load,B::ready,B::update,B::event,B::command,B::unload}; \
    return &mod; \
}
