#pragma once
#include "registry.hpp"
#include <deque>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>

namespace nxe {
// Own this instance in the game. Destroy it BEFORE releasing any bound objects.
// All methods are called by the game thread outside of plugin callbacks.
class Host final {
    using Handle=std::unique_ptr<NXHost,decltype(&nx_host_v2_destroy)>;
    GameRegistry registry;
    std::filesystem::path root;
    bool started=false, forwarding=false;
    std::deque<std::string> pending;
    std::function<void(const char*)> output;
    Handle handle;
    static void NX_CALL receive(void* p,const char* message) noexcept {
        try {
            auto& h=*static_cast<Host*>(p);
            h.output(message);
            if(h.forwarding) return;
            if(h.pending.size()>=4096)h.pending.pop_front();
            h.pending.emplace_back(message);
        }catch(...){}
    }
    static void NX_CALL commandLine(void* p,const char* line) noexcept {
        try {static_cast<Host*>(p)->output(line);} catch(...) {}
    }
    static int check(int result) {
        if(result<0) throw std::runtime_error("XMoonB host call failed");
        return result;
    }
    void drain() {
        forwarding=true;
        while(!pending.empty()){
            auto msg=std::move(pending.front());
            pending.pop_front();
            if(msg.size()<=16384) nx_host_v2_publish(handle.get(),"host.log",msg.c_str());
        }
        forwarding=false;
    }
public:
    struct Entry {std::string id,version,status; bool active;};
    explicit Host(const std::filesystem::path& directory,
                  std::function<void(const char*)> logger=[](const char* text){std::cout<<text<<'\n';})
        :root(std::filesystem::absolute(directory)),
         output(std::move(logger)),
         handle(nx_host_v2_create(root.u8string().c_str(),receive,this),nx_host_v2_destroy) {
        if(!handle) throw std::runtime_error("Cannot create XMoonB runtime");
        check(nx_host_v2_service(handle.get(),NX_GAME,NX_GAME_VERSION,sizeof(NXGameV1),&registry.service()));
        for(auto name:{"help","quit"}) check(nx_host_v2_reserve(handle.get(),name));
    }
    Host(const Host&)=delete;
    Host& operator=(const Host&)=delete;
    ~Host(){if(started)try{stop();}catch(...){}}
    GameRegistry& objects(){return registry;}
    NXHost* native() const {return handle.get();}
    std::vector<Entry> modules(){
        std::vector<Entry> result;
        check(nx_host_v2_report(handle.get(),[](void* p,const char* id,const char* ver,const char* status,int active) noexcept {
            try {static_cast<std::vector<Entry>*>(p)->push_back({id,ver,status,active!=0});} catch(...) {}
        },&result));
        return result;
    }
    void start(std::vector<std::string> disabled={},bool vanilla=false,bool ignoreDisabled=false,
               const std::string& hostName="native") {
        if(started) throw std::logic_error("Host already running");
        const auto file=root/"config"/"disabled.txt";
        if(!vanilla && !ignoreDisabled && std::filesystem::is_regular_file(file) && !std::filesystem::is_symlink(file)){
            std::ifstream in(file);
            std::string key;
            while(std::getline(in,key)) {
                if(key.compare(0,3,"\xef\xbb\xbf")==0)key.erase(0,3);
                auto first=key.find_first_not_of(" \t\r");
                if(first!=std::string::npos && key[first]!='#')
                    disabled.push_back(key.substr(first,key.find_last_not_of(" \t\r")-first+1));
            }
        }
        std::vector<const char*> ids;
        for(auto& id:disabled) ids.push_back(id.c_str());
        check(nx_host_v2_start(handle.get(),ids.data(),static_cast<uint32_t>(ids.size()),vanilla?1:0));
        started=true;
        publish("host.catalog","");
        for(auto& m:modules()) publish("host.catalog",m.id+"\t"+m.version+"\t"+(m.status=="disabled"?"1":"0")+"\t"+m.status);
        publish("host.started",hostName);
    }
    bool publish(const std::string& topic,const std::string& data={}) {
        bool ok=check(nx_host_v2_publish(handle.get(),topic.c_str(),data.c_str()))!=0;
        drain();
        return ok;
    }
    bool execute(const std::string& command) {
        if(command=="help"){
            check(nx_host_v2_commands(handle.get(),commandLine,this));
            output("help");
            output("quit");
            return true;
        }
        bool ok=check(nx_host_v2_execute(handle.get(),command.c_str()))!=0;
        drain();
        return ok;
    }
    void tick(double dt) {
        check(nx_host_v2_update(handle.get(),dt));
        drain();
    }
    void stop() {
        if(!started) return;
        publish("host.stopping");
        check(nx_host_v2_stop(handle.get()));
        pending.clear();
        started=false;
    }
};
}
