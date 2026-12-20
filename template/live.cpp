// In Orchard, run: community.hello farm/apple
// For another host, use gameapi <path> first and adapt the member names.
#include <xmoonb/game.hpp>

class LiveExample final : public xmoonb::Mod {
public:
    void onLoad(xmoonb::Context& c) override {
        c.command("community.hello","<path>  move a public node one unit along X");
    }
    void onCommand(xmoonb::Context& c,const std::string&,const std::string& path) override {
        auto service=c.find<NXGameV1>(NX_GAME,NX_GAME_VERSION);
        if(!service){c.log("Missing nxe.game");return;}
        try {
            auto node=xmoonb::Game(*service).find(path);
            auto before=node.get<xmoonb::Vec3>("position");
            auto after=node.call<xmoonb::Vec3>("moveBy",xmoonb::Vec3{1,0,0});
            c.log("x="+std::to_string(before.x)+" -> "+std::to_string(after.x));
        }catch(const xmoonb::GameError& e){c.log(e.what());}
    }
};
XMOONB_MOD(LiveExample,"community.hello","Live object mod","1.0.0","")
