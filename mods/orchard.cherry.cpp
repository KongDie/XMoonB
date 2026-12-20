#include <xmoonb/mod.hpp>
#include "orchard.h"
#include "api/trade.h"

class Cherry final : public xmoonb::Mod {
    const OrchardV1* shop=nullptr;
    const TradeV1* pricing=nullptr;
    bool added=false;
    int price() const {return 7*pricing->rate(pricing->self);}
public:
    void onLoad(xmoonb::Context& c) override {
        shop=&c.require<OrchardV1>(ORCHARD_SERVICE);
        pricing=&c.require<TradeV1>("trade.pricing");
        added=shop->add(shop->self,"cherry",price())!=0;
        if(!added) throw std::runtime_error("cherry already exists");
        c.listen("trade.changed");
        c.listen("orchard.harvested");
    }
    void onEvent(xmoonb::Context& c,const std::string& sender,const std::string& topic,const std::string& payload) override {
        if(sender=="orchard.trade" && topic=="trade.changed")
            shop->set_price(shop->self,"cherry",price());
        if(sender=="host" && topic=="orchard.harvested" && payload=="cherry")
            c.log("cherry delivered");
    }
    void onUnload(xmoonb::Context&) override {
        if(added) shop->remove_added(shop->self,"cherry");
    }
};
XMOONB_MOD(Cherry,"orchard.cherry","Cherry crop","1.0.0","orchard.trade@1.0.0")
