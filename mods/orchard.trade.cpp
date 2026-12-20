#include <xmoonb/mod.hpp>
#include "orchard.h"
#include "api/trade.h"

class Trade final : public xmoonb::Mod {
    const OrchardV1* shop=nullptr;
    int base=0, multiplier=2;
    static int NX_CALL rate(const void* self) {return static_cast<const Trade*>(self)->multiplier;}
    TradeV1 exports{this,rate};
    static int fromText(const std::string& s){
        return s.size()==1 && s[0]>='1' && s[0]<='5'?s[0]-'0':0;
    }
    bool apply(int value){
        if(!shop->set_price(shop->self,"apple",base*value)) return false;
        multiplier=value;return true;
    }
public:
    void onLoad(xmoonb::Context& c) override {
        shop=&c.require<OrchardV1>(ORCHARD_SERVICE);
        base=shop->price(shop->self,"apple");
        int saved=fromText(c.setting("multiplier","2"));
        if(!base || !apply(saved?saved:2)) throw std::runtime_error("cannot set apple price");
        c.provide("trade.pricing",exports);
        c.command("rate","<1..5>  set and save the market multiplier");
    }
    void onCommand(xmoonb::Context& c,const std::string&,const std::string& arg) override {
        int next=fromText(arg),previous=multiplier;
        if(!next || !apply(next)) {c.log("usage: rate <1..5>");return;}
        if(!c.save("multiplier",arg)) {
            apply(previous);c.log("config changed or unavailable, original rate retained");return;
        }
        c.emit("trade.changed",arg);
        c.log("rate="+arg);
    }
    void onUnload(xmoonb::Context&) override {
        if(shop && base) shop->set_price(shop->self,"apple",base);
    }
};
XMOONB_MOD(Trade,"orchard.trade","Market rates","1.1.0","")
