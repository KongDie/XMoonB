#pragma once
#include "mod.hpp"
// Borrowed UTF-8 strings. The host buffers records and never calls a plugin
// recursively. Headless hosts need not offer these optional services.
struct XMBDesktopV1 {
    void* self;
    void (NX_CALL *post)(void*, const char* owner, const char* verb, const char* a,
                         const char* b, const char* c, const char* d);
};
struct XMBPythonV1 {
    void* self;
    // Synchronous, opt-in local developer console. The result is copied before return.
    int (NX_CALL *run)(void*, const char*, void (NX_CALL *)(void*,const char*),void*);
};
namespace nxe {
class Panel {
    const XMBDesktopV1* bridge=nullptr;
    std::string owner;
public:
    void post(const char* verb,const std::string& a={},const std::string& b={},
              const std::string& c={},const std::string& d={}) const {
        if(bridge) bridge->post(bridge->self,owner.c_str(),verb,a.c_str(),b.c_str(),c.c_str(),d.c_str());
    }
    void mount(Context& c,const char* id,const char* view,const char* title,const char* refresh=""){
        owner=id;
        bridge=c.find<XMBDesktopV1>("xmoonb.desktop");
        post("mount",view,title,refresh);
    }
    void unmount(){post("unmount");bridge=nullptr;}
    explicit operator bool() const {return bridge!=nullptr;}
};
}
