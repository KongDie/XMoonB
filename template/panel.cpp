// This plugin uses only public services. It works in the terminal as well.
#include <xmoonb/desktop.hpp>
#include <xmoonb/game.hpp>
class Dashboard final : public xmoonb::Mod {
    xmoonb::Panel panel;
    void draw(xmoonb::Context& c,bool move) {
        panel.post("begin");
        panel.post("text","Scene marker");
        try {
            xmoonb::Game game(c);
            auto node=game.find("scene/marker");
            auto p=move ? node.call<xmoonb::Vec3>("moveBy",xmoonb::Vec3{1,0,0})
                        : node.get<xmoonb::Vec3>("position");
            auto value=std::to_string(p.x);
            panel.post("value","Position X",value);
            panel.post("button","Move +1","community.hello move");
            if(move || !panel) c.log("Position X = "+value);
        }catch(const std::exception& e){
            panel.post("text",e.what());
            if(!panel) c.log(e.what());
        }
        panel.post("button","Refresh","community.hello");
        panel.post("end");
    }
public:
    void onLoad(xmoonb::Context& c) override {
        c.command("community.hello","[move]  show marker position or move one unit");
        c.listen("game.scene");
        panel.mount(c,"community.hello","form","Marker");
    }
    void onReady(xmoonb::Context& c) override {if(panel) draw(c,false);}
    void onEvent(xmoonb::Context& c,const std::string& sender,const std::string&,const std::string&) override {
        if(sender=="host" && panel) draw(c,false);
    }
    void onCommand(xmoonb::Context& c,const std::string&,const std::string& args) override {
        draw(c,args=="move");
    }
    void onUnload(xmoonb::Context&) override {panel.unmount();}
};
XMOONB_MOD(Dashboard,"community.hello","Marker tools","1.0.0","")
