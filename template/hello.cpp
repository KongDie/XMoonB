// Copy this file to mods/<id>.cpp, update the ID below, then build just this module.
#include <xmoonb/mod.hpp>
class Hello final : public xmoonb::Mod {
    int updates=0;
public:
    void onLoad(xmoonb::Context& c) override {
        c.command("hello","say hello and print the update count");
        c.listen("host.started");
    }
    void onEvent(xmoonb::Context& c,const std::string& sender,const std::string& topic,const std::string&) override {
        if(sender=="host" && topic=="host.started") c.log("Hello, host!");
    }
    void onUpdate(xmoonb::Context&, double) override {++updates;}
    void onCommand(xmoonb::Context& c,const std::string&,const std::string&) override {
        c.log("Hello, updates="+std::to_string(updates));
    }
    void onUnload(xmoonb::Context& c) override {c.log("Goodbye");}
};
XMOONB_MOD(Hello,"community.hello","Hello","1.0.0","")
