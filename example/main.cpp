// Tiny developer-owned game. The same executable runs without any mods.
#include "runtime.hpp"
#include "../bindings/game_registry.hpp"
#include "orchard.h"
#include <nxe/view.hpp>
#include <iostream>
#include <map>
#include <algorithm>
#include <chrono>
#include <cstring>
#include <stdexcept>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif
using std::string;
namespace fs=std::filesystem;
struct Game {
    struct Fruit {
        int price;
        int sold=0;
        bool active=true;
        bool fromScene=false;
        nxe::Vec3 position{};
        NXGameId handle=0;
    };
    std::map<string,Fruit> crops{{"apple",{5,0}}};
    long long wallet=0;
    nxe::GameRegistry scene;
    NXGameId root=0;
    void bindFruit(const string& name) {
        auto item=scene.add(name,"Fruit",root);
        auto& fruit=crops.at(name);
        fruit.handle=item.id();
        try {
            item.read<int>("sold",[&fruit]{return fruit.sold;});
            item.read<string>("name",[name]{return name;});
            item.property<int64_t>("price",[&fruit]{return fruit.price;},[&fruit](int64_t v){
                if(v<1 || v>1000) return false;
                fruit.price=static_cast<int>(v);return true;
            });
            item.property<bool>("active",[&fruit]{return fruit.active;},[&fruit](bool v){fruit.active=v;return true;});
            item.property<nxe::Vec3>("position",[&fruit]{return fruit.position;},[&fruit](nxe::Vec3 v){
                if(!validLocation(v)) return false;
                fruit.position=v;return true;
            });
            item.method<nxe::Vec3,nxe::Vec3>("moveBy",[&fruit](nxe::Vec3 delta){
                auto p=fruit.position;
                nxe::Vec3 next{p.x+delta.x,p.y+delta.y,p.z+delta.z};
                if(!validLocation(next)) throw nxe::GameError(NXG_REJECTED);
                return fruit.position=next;
            });
            item.method<int64_t,int64_t>("quote",[&fruit](int64_t qty){
                if(qty<1 || qty>10000) throw nxe::GameError(NXG_REJECTED);
                return qty*fruit.price;
            });
        } catch(...){scene.remove(item.id());throw;}
    }
    static bool validLocation(nxe::Vec3 v){
        return std::abs(v.x)<=10000 && std::abs(v.y)<=10000 && std::abs(v.z)<=10000;
    }
    void loadScene(){
        scene.reset();
        auto farm=scene.add("farm","Farm");
        root=farm.id();
        farm.read<int64_t>("crops",[this]{return static_cast<int64_t>(crops.size());});
        farm.read<int64_t>("wallet",[this]{return wallet;});
        farm.method<bool,string,int64_t>("create",[this](const string& key,int64_t value){
            if(value<1 || value>1000 || !add(this,key.c_str(),static_cast<int>(value))) return false;
            crops.at(key).fromScene=true;
            return true;
        });
        farm.method<bool,string>("remove",[this](const string& key){
            auto i=crops.find(key);
            return i!=crops.end() && i->second.fromScene && remove(this,key.c_str())!=0;
        });
        for(auto& kv:crops) bindFruit(kv.first);
    }
    static Game& from(void* self) {return *static_cast<Game*>(self);}
    static int NX_CALL price(void* self,const char* name) noexcept {
        if(!name) return 0;
        try {return from(self).crops.at(name).price;}catch(...) {return 0;}
    }
    static int NX_CALL setPrice(void* self,const char* name,int value) noexcept {
        if(!name || value<1 || value>1000) return 0;
        try {from(self).crops.at(name).price=value;return 1;}catch(...) {return 0;}
    }
    static int NX_CALL add(void* self,const char* name,int value) noexcept {
        try {
            if(!name) return 0;
            string key(name);
            if(key.empty() || key=="farm" || key.size()>32 || key.find_first_not_of("abcdefghijklmnopqrstuvwxyz_-")!=string::npos ||
               value<1 || value>1000) return 0;
            auto& game=from(self);
            if(!game.crops.emplace(key,Fruit{value,0}).second) return 0;
            try {if(game.root) game.bindFruit(key);}
            catch(...){game.crops.erase(key);throw;}
            return 1;
        }catch(...) {return 0;}
    }
    static int NX_CALL remove(void* self,const char* name) noexcept {
        if(!name) return 0;
        try {
            auto& game=from(self);
            auto it=game.crops.find(name);
            if(it==game.crops.end() || it->first=="apple") return 0;
            if(it->second.handle) game.scene.remove(it->second.handle);
            game.crops.erase(it);
            return 1;
        }catch(...) {return 0;}
    }
    OrchardV1 catalog{this,price,setPrice,add,remove};
    nxe::ObjectView objects{scene.service()};
    void print() const {
        std::cout<<"wallet="<<wallet;
        for(auto& kv:crops) std::cout<<" "<<kv.first<<"="<<kv.second.price;
        std::cout<<"\n";
    }
    void harvest(const string& id,nxe::Runtime& mods) {
        auto i=crops.find(id);
        if(i==crops.end()) {std::cout<<"unknown crop: "<<id<<"\n";return;}
        if(!i->second.active) {std::cout<<"inactive crop: "<<id<<"\n";return;}
        auto expected=i->second.handle;
        OrchardRewardV1 reward{};
        std::copy(id.begin(),id.end(),reward.fruit);
        reward.coins=i->second.price;
        if(!mods.apply(ORCHARD_REWARD,reward)) {std::cout<<"harvest cancelled\n";return;}
        // A callback can also call the catalog service. Re-resolve before committing.
        i=crops.find(id);
        if(i==crops.end() || !i->second.active || expected!=i->second.handle || reward.coins<1 || reward.coins>10000) {
            std::cout<<"invalid harvest\n";return;
        }
        ++i->second.sold;wallet+=reward.coins;
        std::cout<<"harvest "<<id<<" +"<<reward.coins<<" wallet="<<wallet<<"\n";
        mods.publish("orchard.harvested",id);
    }
};
static fs::path appDirectory() {
#ifdef _WIN32
    std::wstring path(32768,L'\0');
    auto n=GetModuleFileNameW(nullptr,&path[0],(DWORD)path.size());
    if(!n || n>=path.size()) throw std::runtime_error("cannot locate application");
    return fs::path(path.substr(0,n)).parent_path();
#else
    return fs::canonical("/proc/self/exe").parent_path();
#endif
}
int main(int argc,char** argv) {
    try {
        bool vanilla=false,check=false,view=true,live=true;
        std::vector<string> disabled;
        for(int i=1;i<argc;++i) {
            string flag=argv[i];
            if(flag=="--vanilla") vanilla=true;
            else if(flag=="--check") check=true;
            else if(flag=="--no-object-api") view=false;
            else if(flag=="--no-game-api") live=false;
            else if(flag=="--disable" && i+1<argc) disabled.push_back(argv[++i]);
            else throw std::runtime_error("Options: --vanilla, --check, --disable <id>, --no-object-api, --no-game-api");
        }
        Game game;
        nxe::Runtime mods(appDirectory());
        game.loadScene();
        if(live) mods.service(NX_GAME,game.scene.service(),NX_GAME_VERSION);
        mods.service(ORCHARD_SERVICE,game.catalog);
        mods.action<OrchardRewardV1>(ORCHARD_REWARD);
        if(view) mods.service(NX_OBJECTS,game.objects.browse());
        for(auto name:{"help","harvest","status","mods","exit","quit","reload"}) mods.reserve(name);
        mods.start(disabled,vanilla);
        mods.publish("host.started","orchard");
        auto report=[&] {
            for(auto& m:mods.modules()) std::cout<<m.id<<" "<<m.version<<" "<<m.status<<"\n";
        };
        auto help=[&] {
            std::cout<<"Commands: status, harvest <fruit>, reload, mods, help, quit\n";
            for(auto& line:mods.commands()) std::cout<<"  "<<line<<"\n";
        };
        game.print();
        if(check) {
            report();
            int rc=0; for(auto& m:mods.modules()) if(!m.active && m.status!="disabled") rc=2;
            mods.stop();return rc;
        }
        help();
        auto last=std::chrono::steady_clock::now();
        for(string line;std::getline(std::cin,line);) {
            if(!line.empty() && line.back()=='\r') line.pop_back();
            if(line=="quit" || line=="exit") break;
            auto now=std::chrono::steady_clock::now();
            mods.update(std::chrono::duration<double>(now-last).count());last=now;
            if(line=="status") game.print();
            else if(line=="reload") {
                game.loadScene();
                mods.publish("game.scene","farm");
                std::cout<<"scene reloaded\n";
            }
            else if(line=="mods") report();
            else if(line=="help") help();
            else if(line.rfind("harvest ",0)==0) game.harvest(line.substr(8),mods);
            else if(!line.empty() && !mods.execute(line)) std::cout<<"unknown command: "<<line<<"\n";
        }
        mods.publish("host.stopping");mods.stop();
        std::cout<<"after unload: ";game.print();
    }catch(const std::exception& e){std::cerr<<"error: "<<e.what()<<"\n";return 1;}
}
