// Built independently from the public SDK. No dependency on an inspector.
#include <xmoonb/mod.hpp>
#include <orchard.h>

class Day final : public xmoonb::Mod {
    unsigned harvested=0;
public:
    void onLoad(xmoonb::Context& c) override {
        c.listen("orchard.harvested");
        c.command("nextday","reset the daily limit and first-harvest bonus");
        c.before<OrchardRewardV1>(ORCHARD_REWARD,[this](OrchardRewardV1& reward){
            if(harvested>=3) return false;
            if(harvested==0 && reward.coins<=9997) reward.coins+=3;
            return true;
        });
    }
    void onEvent(xmoonb::Context& c,const std::string& sender,const std::string& topic,const std::string&) override {
        if(sender=="host" && topic=="orchard.harvested" && ++harvested==3)
            c.log("Daily limit reached. Use nextday to continue.");
    }
    void onCommand(xmoonb::Context& c,const std::string&,const std::string&) override {
        harvested=0;c.log("New day");
    }
};
XMOONB_MOD(Day,"community.day","Daily harvest rules","1.0.0","")
