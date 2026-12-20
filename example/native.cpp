// Explicit native startup. No Python interpreter, Qt or desktop is required.
#include <xmoonb/host.hpp>
#include <chrono>
#ifdef _WIN32
#include <windows.h>
#endif
namespace fs=std::filesystem;
static fs::path directory(){
#ifdef _WIN32
    std::wstring path(32768,L'\0');
    auto n=GetModuleFileNameW(nullptr,path.data(),static_cast<DWORD>(path.size()));
    if(!n || n>=path.size())throw std::runtime_error("Cannot locate executable");
    path.resize(n);
    return fs::path(path).parent_path();
#else
    return fs::canonical("/proc/self/exe").parent_path();
#endif
}
struct Marker {
    xmoonb::Vec3 position{3.5,1,-2};
    std::string label="Spawn point";
    int64_t moves=0;
    bool set(xmoonb::Vec3 p){
        if(std::abs(p.x)>10000 || std::abs(p.y)>10000 || std::abs(p.z)>10000)return false;
        position=p;
        return true;
    }
    void expose(xmoonb::GameRegistry& objects){
        auto scene=objects.add("scene","Scene");
        auto node=objects.add("marker","Marker",scene.id());
        node.property<xmoonb::Vec3>("position",[this]{return position;},[this](auto p){return set(p);});
        node.property<std::string>("label",[this]{return label;},[this](auto s){label=s;return true;});
        node.read<int64_t>("moves",[this]{return moves;});
        node.method<xmoonb::Vec3,xmoonb::Vec3>("moveBy",[this](auto p){
            if(!set({position.x+p.x,position.y+p.y,position.z+p.z}))throw xmoonb::GameError(NXG_REJECTED);
            ++moves;
            return position;
        });
    }
};
int main(int argc,char** argv){
    try {
        bool vanilla=false,ignore=false,check=false;
        std::vector<std::string> disabled;
        for(int i=1;i<argc;++i){
            std::string arg=argv[i];
            if(arg=="--disable" && i+1<argc)disabled.emplace_back(argv[++i]);
            else if(arg=="--vanilla")vanilla=true;
            else if(arg=="--ignore-disabled")ignore=true;
            else if(arg=="--check")check=true;
            else throw std::runtime_error("Expected --check, --vanilla, --disable ID or --ignore-disabled");
        }
        Marker marker;
        xmoonb::Host app(directory());
        marker.expose(app.objects());
        app.start(disabled,vanilla,ignore);
        if(check){
            int status=0;
            for(auto& m:app.modules()){
                std::cout<<m.id<<' '<<m.version<<' '<<m.status<<'\n';
                if(!m.active && m.status!="disabled")status=2;
            }
            return status;
        }
        std::cout<<"XMoonB 3.0  /  Native console  /  help or quit\n";
        using clock=std::chrono::steady_clock;
        auto last=clock::now();
        std::string line;
        while(std::getline(std::cin,line) && line!="quit"){
            auto now=clock::now();
            app.tick(std::chrono::duration<double>(now-last).count());
            last=now;
            if(!line.empty() && !app.execute(line)) std::cout<<"Unknown command "<<line<<'\n';
        }
        app.stop();
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
