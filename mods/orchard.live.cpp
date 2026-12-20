// Fully standalone mod. No engine headers, Inspector selection, or runtime link.
#include <xmoonb/game.hpp>
#include <sstream>

class Live final:public xmoonb::Mod {
    std::optional<xmoonb::Game> game;
    std::optional<xmoonb::GameObject> current;
    static constexpr const char* help="list | select NAME | show | price N | quote N | move X Y Z | active 0/1 | create NAME N | remove NAME";
    static void show(xmoonb::Context& c,const xmoonb::GameObject& obj) {
        auto p=obj.get<xmoonb::Vec3>("position");
        std::ostringstream out;
        out<<obj.info().path<<" #"<<obj.id()<<" price="<<obj.get<int>("price")
           <<" sold="<<obj.get<int>("sold")<<" active="<<obj.get<bool>("active")
           <<" pos="<<p.x<<","<<p.y<<","<<p.z;
        c.log(out.str());
    }
    template<class... T> static bool parse(std::istringstream& in,T&... args){
        if(!(in >> ... >> args)) return false;
        return (in>>std::ws).eof();
    }
public:
    void onLoad(xmoonb::Context& c) override {
        auto api=c.find<NXGameV1>(NX_GAME,NX_GAME_VERSION);
        if(!api){c.log("Game API unavailable");return;}
        game.emplace(*api);
        c.command("fruit",help);
        c.listen("game.scene");
    }
    void onEvent(xmoonb::Context& c,const std::string& sender,const std::string& topic,const std::string&) override {
        if(sender=="host" && topic=="game.scene") c.log("scene changed, select a new fruit");
    }
    void onCommand(xmoonb::Context& c,const std::string&,const std::string& args) override {
        std::istringstream in(args);
        std::string op,key;int64_t n=0;xmoonb::Vec3 delta{};
        in>>op;
        try {
            if(op=="list") {
                for(auto obj:game->byType("Fruit")) show(c,obj);
            } else if(op=="create" && parse(in,key,n)) {
                c.log(game->find("farm").call<bool>("create",key,n)?"created":"create rejected");
            } else if(op=="remove" && parse(in,key)) {
                c.log(game->find("farm").call<bool>("remove",key)?"removed":"remove rejected");
            } else if(op=="select" && parse(in,key)) {
                current.reset();
                current=game->find("farm/"+key);
                show(c,*current);
            } else if(!current) c.log("Select first. fruit select apple");
            else if(op=="show") show(c,*current);
            else if(op=="price" && parse(in,n)) {current->set("price",n);show(c,*current);}
            else if(op=="active" && parse(in,n) && (n==0 || n==1)){current->set("active",n==1);show(c,*current);}
            else if(op=="quote" && parse(in,n)) c.log("quote="+std::to_string(current->call<int64_t>("quote",n)));
            else if(op=="move" && parse(in,delta.x,delta.y,delta.z)) {
                current->call<xmoonb::Vec3>("moveBy",delta);show(c,*current);
            } else c.log(help);
        } catch(const xmoonb::GameError& e){
            c.log(e.what());
            if(e.code==NXG_STALE) current.reset();
        }
    }
};
XMOONB_MOD(Live,"orchard.live","Live object example","1.0.0","")
