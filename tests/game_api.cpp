#include "../bindings/game_registry.hpp"
#include <iostream>
#include <thread>

namespace {
void require(bool success) {
    if(!success) throw std::runtime_error("Game API invariant failed");
}
template<class F> void error(int code,F fn) {
    try {fn();} catch(const nxe::GameError& e){require(e.code==code);return;}
    throw std::runtime_error("Missing Game API error "+std::to_string(code));
}
}
int main(){
    nxe::GameRegistry scene;
    nxe::Game game(scene.service());
    auto root=scene.add("Scene","World");
    auto item=scene.add("物件","Block",root.id());
    int64_t value=5;
    std::string label="方块";
    bool active=true;
    double zoom=1;
    int calls=0;
    item.read<int>("count",[&]{return calls;});
    item.property<int64_t>("value",[&]{return value;},[&](int64_t v){
        if(v<0 || v>100) return false;
        value=v;return true;
    });
    item.property<std::string>("label",[&]{return label;},[&](auto v){label=v;return true;});
    item.property<bool>("active",[&]{return active;},[&](bool v){active=v;return true;});
    item.property<double>("zoom",[&]{return zoom;},[&](double v){zoom=v;return true;});
    item.method<nxe::Vec3,nxe::Vec3,double>("scale",[&](nxe::Vec3 p,double f){
        ++calls;return nxe::Vec3{p.x*f,p.y*f,p.z*f};
    });
    item.method<void>("bad",[]{throw std::runtime_error("failure");});
    item.method<void>("deleteSelf",[&]{scene.remove(item.id());});
    auto obj=game.find("Scene/物件");
    require(game.roots().size()==1 && !game.roots().at(0).parent());
    require(game.byType("Block").at(0).id()==item.id() && obj.parent()->id()==root.id());
    require(obj.parent()->children().at(0).id()==item.id() && obj.members().size()==8);
    require(!game.tryFind("missing") && obj.alive());
    error(NXG_MISSING,[&]{game.find("missing");});
    error(NXG_CONFLICT,[&]{scene.add("Scene","Another");});
    error(NXG_CONFLICT,[&]{item.read<int>("value",[]{return 5;});});
    error(NXG_BAD_ARGUMENT,[&]{scene.add("bad/name","Node");});
    error(NXG_READ_ONLY,[&]{obj.set("count",2);});
    error(NXG_TYPE_ERROR,[&]{obj.set("value",true);});
    error(NXG_TYPE_ERROR,[&]{obj.get<bool>("value");});
    error(NXG_UNKNOWN_MEMBER,[&]{obj.get<int>("private");});
    error(NXG_REJECTED,[&]{obj.set("value",-1);});
    error(NXG_BAD_ARGUMENT,[&]{obj.set("label",std::string(256,'x'));});
    error(NXG_BAD_ARGUMENT,[&]{obj.set("zoom",std::numeric_limits<double>::quiet_NaN());});
    error(NXG_HOST_ERROR,[&]{obj.call("bad");});
    error(NXG_TYPE_ERROR,[&]{obj.call<nxe::Vec3>("scale",nxe::Vec3{1,2,3},2);});
    error(NXG_TYPE_ERROR,[&]{obj.call<bool>("scale",nxe::Vec3{1,2,3},2.0);});
    require(calls==0 && value==5 && label=="方块" && zoom==1);
    auto p=obj.call<nxe::Vec3>("scale",nxe::Vec3{1,2,3},2.0);
    require(p.y==4 && calls==1);
    obj.set("label","测试");obj.set("zoom",2.5);obj.set("value",21);obj.set("active",false);
    require(!active && zoom==2.5 && value==21 && label=="测试");
    value=23;require(obj.get<int>("value")==23 && obj.get<std::string>("label")=="测试");
    int wrong=0;
    std::thread worker([&]{try {obj.set("value",30);}catch(const nxe::GameError& e){wrong=e.code;}});
    worker.join();require(wrong==NXG_WRONG_THREAD && value==23);
    obj.call("deleteSelf");
    require(!obj.alive() && !game.tryFind("Scene/物件"));
    error(NXG_STALE,[&]{obj.set("value",99);});
    auto replacement=scene.add("物件","Block",root.id());
    require(replacement.id()!=obj.id());
    auto second=game.find("Scene/物件");
    scene.remove(root.id());require(!second.alive() && game.roots().empty());
    scene.add("Scene","World");auto old=game.find("Scene");
    scene.reset();scene.add("Scene","World");
    require(!old.alive() && game.find("Scene").id()!=old.id());
    std::cout<<"typed registry checks passed\n";
}
