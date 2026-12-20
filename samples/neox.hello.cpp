// Optional smoke-test mod. Its only side effect is writing to the host log.
#include <xmoonb/game.hpp>

class HelloNeoX final:public xmoonb::Mod {
    bool first=true;
public:
    void onLoad(xmoonb::Context& c) override {
        c.listen("neox.ready");
        c.command("neox.hello","log the active NeoX host");
    }
    void onEvent(xmoonb::Context& c,const std::string& from,const std::string& topic,
                 const std::string& engine) override {
        if(from=="host" && topic=="neox.ready") c.log("ready: "+engine);
    }
    void onUpdate(xmoonb::Context& c,double) override {
        if(first) {
            first=false;
            c.log("first update");
        }
    }
    void onCommand(xmoonb::Context& c,const std::string&,const std::string&) override {
        auto info=xmoonb::Game(c).find("neox");
        c.log(info.get<std::string>("engine")+
              (info.get<bool>("pythonThread")?" / Python":" / worker"));
    }
    void onUnload(xmoonb::Context& c) override { c.log("unloaded"); }
};
XMOONB_MOD(HelloNeoX,"neox.hello","Hello NeoX","1.0.0","")
