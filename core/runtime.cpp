#include "runtime.hpp"
#include <nxe/abi.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <cmath>
#include <deque>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <utility>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <dlfcn.h>
#endif

namespace nxe {
namespace {
namespace fs=std::filesystem;
using std::string;
using std::runtime_error;
using Strings=std::map<string,string>;
#ifdef _WIN32
const string suffix=".xmb.dll", legacySuffix=".nxmod.dll";
#else
const string suffix=".xmb.so", legacySuffix=".nxmod.so";
#endif
bool idOK(const string& id) {
    return id.size()<=64 && !id.empty() && id[0]>='a' && id[0]<='z' &&
        id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789._-")==string::npos;
}
bool safeEntry(const fs::path& p) {
#ifdef _WIN32
    auto a=GetFileAttributesW(p.c_str());
    return a!=INVALID_FILE_ATTRIBUTES && (a&FILE_ATTRIBUTE_REPARSE_POINT)==0;
#else
    return !fs::is_symlink(fs::symlink_status(p));
#endif
}
#ifdef _WIN32
// Plain DLLs may be dependencies. Inspect only the opt-in resource as data:
// neither DllMain nor imported libraries run during discovery.
bool markedPlugin(const fs::path& file,const string& id) {
    if(!idOK(id) || !safeEntry(file) || !fs::is_regular_file(fs::symlink_status(file))) return false;
    HMODULE image=LoadLibraryExW(file.c_str(),nullptr,
        LOAD_LIBRARY_AS_IMAGE_RESOURCE | LOAD_LIBRARY_AS_DATAFILE_EXCLUSIVE);
    if(!image) return false;
    auto resource=FindResourceW(image,L"XMOONB_ABI2",MAKEINTRESOURCEW(10));
    bool matches=false;
    if(resource && SizeofResource(image,resource)==id.size()) {
        auto block=LoadResource(image,resource);
        auto data=block?LockResource(block):nullptr;
        matches=data && std::memcmp(data,id.data(),id.size())==0;
    }
    FreeLibrary(image);
    return matches;
}
#endif
void ensure(const fs::path& dir) {
    if(!fs::exists(fs::symlink_status(dir))) fs::create_directory(dir);
    if(!safeEntry(dir) || !fs::is_directory(dir)) throw runtime_error("invalid directory: "+dir.u8string());
}
std::array<int,3> version(const string& text) {
    std::array<int,3> v{};
    size_t pos=0;
    for(int i=0;i<3;i++) {
        auto end=text.find('.',pos);
        auto part=text.substr(pos,end-pos);
        if((end==string::npos)!=(i==2) || part.empty() || part.size()>6 ||
           part.find_first_not_of("0123456789")!=string::npos) throw runtime_error("invalid version: "+text);
        v[i]=std::stoi(part);
        pos=end+1;
    }
    return v;
}
Strings dependencies(const string& spec) {
    Strings list;
    if(!spec.empty() && spec.back()==',') throw runtime_error("trailing dependency separator");
    for(size_t pos=0;pos<spec.size();) {
        auto end=spec.find(',',pos);
        auto pair=spec.substr(pos,end-pos);
        auto at=pair.find('@');
        auto name=pair.substr(0,at),minimum=pair.substr(at+1);
        if(at==string::npos || !idOK(name) || !list.emplace(name,minimum).second)
            throw runtime_error("invalid dependency: "+pair);
        version(minimum);
        if(end==string::npos) break;
        pos=end+1;
    }
    return list;
}
struct Library {
#ifdef _WIN32
    HMODULE handle{};
#else
    void* handle{};
#endif
    Library()=default;
    Library(const Library&)=delete;
    ~Library() {
        if(!handle) return;
#ifdef _WIN32
        FreeLibrary(handle);
#else
        dlclose(handle);
#endif
    }
    const NXModule* open(const fs::path& path) {
        if(!safeEntry(path) || !fs::is_regular_file(fs::symlink_status(path))) throw runtime_error("expected regular file");
        NXQuery entry=nullptr;
#ifdef _WIN32
        handle=LoadLibraryExW(path.c_str(),nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
        if(!handle) throw runtime_error("load failed, Win32 code "+std::to_string(GetLastError()));
        auto address=GetProcAddress(handle,"nxe_query_v2");
        static_assert(sizeof(entry)==sizeof(address));
        std::memcpy(&entry,&address,sizeof(entry));
#else
        handle=dlopen(path.c_str(),RTLD_LOCAL|RTLD_NOW);
        if(!handle) throw runtime_error(dlerror());
        entry=reinterpret_cast<NXQuery>(dlsym(handle,"nxe_query_v2"));
#endif
        if(!entry) throw runtime_error("missing nxe_query_v2");
        auto m=entry();
        if(!m || m->abi!=NX_ABI || m->size<sizeof(NXModule)) throw runtime_error("unsupported ABI");
        if(!m->id || !m->name || !m->version || !m->load || !m->unload)
            throw runtime_error("incomplete descriptor");
        return m;
    }
};
struct Config {
    fs::path path;
    Strings values;
    string original;
    string read() const {
        if(!fs::exists(fs::symlink_status(path))) return {};
        if(!safeEntry(path) || !fs::is_regular_file(path) || fs::file_size(path)>65536)
            throw runtime_error("invalid config file");
        std::ifstream in(path,std::ios::binary);
        if(!in) throw runtime_error("config not readable");
        return string(std::istreambuf_iterator<char>(in),{});
    }
    void init(fs::path file) {
        path=std::move(file); original=read();
        for(size_t pos=0;pos<original.size();) {
            auto e=original.find('\n',pos);
            auto line=original.substr(pos,e-pos);
            if(!line.empty() && line.back()=='\r') line.pop_back();
            if(!line.empty()) {
                auto sep=line.find('=');
                auto key=line.substr(0,sep);
                if(sep==string::npos || !idOK(key) || !values.emplace(key,line.substr(sep+1)).second)
                    throw runtime_error("invalid or duplicate config key");
            }
            if(e==string::npos) break;
            pos=e+1;
        }
    }
    bool save(const string& key,const string& value) {
        if(!idOK(key) || value.size()>4096 || value.find_first_of("\r\n")!=string::npos) return false;
        ensure(path.parent_path());
        if(read()!=original) return false;
        auto next=values; next[key]=value;
        string content;
        for(auto& kv:next) content+=kv.first+"="+kv.second+"\n";
        if(content.size()>65536) return false;
        auto stage=path.parent_path()/(".writing-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
        if(!fs::create_directory(stage)) return false;
        auto tmp=stage/"config.tmp";
        bool ok=false;
        try {
            std::ofstream out(tmp,std::ios::binary);
            out<<content;out.close();
            if(!out.fail() && original==read()) {
#ifdef _WIN32
                ok=MoveFileExW(tmp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)!=0;
#else
                fs::rename(tmp,path);ok=true;
#endif
            }
        } catch(...) {}
        std::error_code ec;fs::remove(tmp,ec);fs::remove(stage,ec);
        if(ok) {original=std::move(content);values=std::move(next);}
        return ok;
    }
};
} // anonymous namespace

struct Runtime::Impl {
    struct Filter {NXFilter callback;void* user;};
    struct Action {uint32_t abi,bytes;};
    std::map<string,Action> actions;
    struct Slot {
        Impl* runtime;
        string id,ver="",status="discovered";
        Library library;
        const NXModule* mod=nullptr;
        Config config;
        Strings deps;
        std::set<string> topics;
        NXContext api{};
        std::map<string,Filter> filters;
        void* state=nullptr;
        int visited=0;
        bool loading=false,active=false,closing=false;
        Slot(Impl* rt,string key):runtime(rt),id(std::move(key)) {}
    };
    struct Service {Slot* owner; uint32_t version,bytes; const void* table;};
    struct Command {Slot* owner;string help;};
    struct Message {string sender,topic,payload;};
    fs::path root;
    Runtime::Log logger;
    std::map<string,std::unique_ptr<Slot>> slots;
    std::map<string,Service> services;
    std::map<string,Command> commands;
    std::set<string> reserved;
    std::vector<Slot*> order,stack;
    std::deque<Message> queue;
    bool started=false,dispatching=false,stopping=false;
    explicit Impl(fs::path dir,Runtime::Log out):root(fs::absolute(dir)),logger(std::move(out)) {}
    void write(const string& id,const string& text) const noexcept {
        try {
            string line="["+id+"] "+text;
            if(logger) logger(line);else std::cout<<line<<std::endl;
        } catch(...) {}
    }
    bool send(const string& from,const string& name,const string& data) {
        if(!started || stopping || !idOK(name) || data.size()>16384 || queue.size()>=1024) return false;
        queue.push_back({from,name,data});return true;
    }
    static Slot& slot(void* user) {return *static_cast<Slot*>(user);}
    static void NX_CALL log(void* user,const char* text) {
        try {auto& s=slot(user);s.runtime->write(s.id,text?text:"");}catch(...) {}
    }
    static const void* NX_CALL find(void* user,const char* id,uint32_t abi,uint32_t bytes) {
        try {
            auto& s=slot(user);
            if(!id) return nullptr;
            auto& list=s.runtime->services;
            auto i=list.find(id);
            if(i==list.end() || i->second.version!=abi || i->second.bytes<bytes) return nullptr;
            auto owner=i->second.owner;
            if(owner && owner!=&s && (!owner->active || !s.deps.count(owner->id))) return nullptr;
            return i->second.table;
        } catch(...) {return nullptr;}
    }
    static int NX_CALL provide(void* user,const char* name,uint32_t abi,uint32_t bytes,const void* table) {
        try {
            auto& s=slot(user);
            return s.loading && name && idOK(name) && abi && bytes && table &&
                s.runtime->services.emplace(name,Service{&s,abi,bytes,table}).second;
        } catch(...) {return 0;}
    }
    static int NX_CALL before(void* user,const char* name,uint32_t abi,uint32_t bytes,NXFilter fn,void* data) {
        try {
            auto& s=slot(user);
            if(!s.loading || !name || !fn) return 0;
            auto i=s.runtime->actions.find(name);
            return i!=s.runtime->actions.end() && i->second.abi==abi && i->second.bytes==bytes &&
                   s.filters.emplace(name,Filter{fn,data}).second;
        }catch(...){return 0;}
    }
    static int NX_CALL listen(void* user,const char* name) {
        try {
            auto& s=slot(user);
            if(!s.loading || !s.mod->event || !name || !idOK(name)) return 0;
            s.topics.insert(name);return 1;
        } catch(...) {return 0;}
    }
    static int NX_CALL emit(void* user,const char* name,const char* payload) {
        try {
            auto& s=slot(user);
            return !s.closing && name && s.runtime->send(s.id,name,payload?payload:"");
        } catch(...) {return 0;}
    }
    static int NX_CALL command(void* user,const char* name,const char* help) {
        try {
            auto& s=slot(user);
            return s.loading && s.mod->command && name && idOK(name) && !s.runtime->reserved.count(name) &&
                s.runtime->commands.emplace(name,Command{&s,help?help:""}).second;
        } catch(...) {return 0;}
    }
    static const char* NX_CALL setting(void* user,const char* key,const char* fallback) {
        try {
            auto& cfg=slot(user).config.values;
            auto it=cfg.find(key?key:"");
            if(it!=cfg.end()) return it->second.c_str();
        }catch(...) {}
        return fallback?fallback:"";
    }
    static int NX_CALL save(void* user,const char* key,const char* value) {
        try {return key && value && slot(user).config.save(key,value);}catch(...) {return 0;}
    }
    void fail(Slot& s,const string& reason) {
        s.status=reason;write(s.id,"skipped: "+reason);
    }
    void visit(Slot& s) {
        if(s.visited==2 || s.status!="discovered") return;
        if(s.visited==1) {
            auto i=std::find(stack.begin(),stack.end(),&s);
            for(;i!=stack.end();++i) fail(**i,"dependency cycle");
            return;
        }
        s.visited=1;stack.push_back(&s);
        for(auto& dep:s.deps) {
            auto it=slots.find(dep.first);
            if(it==slots.end()) {fail(s,"missing "+dep.first);break;}
            auto& provider=*it->second;
            visit(provider);
            if(s.status!="discovered") break;
            if(provider.status!="planned") {fail(s,"blocked by "+dep.first);break;}
            if(version(provider.ver)<version(dep.second)) {fail(s,"requires "+dep.first+" >= "+dep.second);break;}
        }
        stack.pop_back();s.visited=2;
        if(s.status=="discovered") {s.status="planned";order.push_back(&s);}
    }
    void close(Slot& s) {
        s.closing=true;
        if(s.state || s.active) {
            try{s.mod->unload(s.state);}catch(...){}
            s.state=nullptr;
        }
        s.active=false;s.filters.clear();s.topics.clear();
        for(auto i=commands.begin();i!=commands.end();)
            if(i->second.owner==&s)i=commands.erase(i);else ++i;
        for(auto i=services.begin();i!=services.end();)
            if(i->second.owner==&s)i=services.erase(i);else ++i;
        queue.erase(std::remove_if(queue.begin(),queue.end(),[&](const Message& e){return e.sender==s.id;}),queue.end());
    }
    void fault(Slot& s,const string& reason) {
        std::set<string> drop{s.id};
        for(auto* q:order) if(q->active) for(auto& d:q->deps)
            if(drop.count(d.first)) drop.insert(q->id);
        for(auto it=order.rbegin();it!=order.rend();++it)
            if(drop.count((*it)->id)) {
                auto& q=**it;close(q);fail(q,&q==&s?reason:"provider stopped: "+s.id);
            }
    }
    template<class F> bool invoke(Slot& s,const char* op,F f) {
        try {if(f()) return true;}catch(...){}
        fault(s,string(op)+" failed");return false;
    }
    void flush() {
        if(dispatching) return;
        dispatching=true;
        unsigned limit=1024;
        while(!queue.empty() && limit) {
            --limit;
            auto e=std::move(queue.front());queue.pop_front();
            for(auto* p:order) if(p->active && p->topics.count(e.topic) && p->mod->event)
                invoke(*p,"event",[&]{return p->mod->event(p->state,e.sender.c_str(),e.topic.c_str(),e.payload.c_str());});
        }
        if(!queue.empty()) {write("core","event limit reached, remaining events dropped");queue.clear();}
        dispatching=false;
    }
    void start(const std::vector<string>& disabled,bool vanilla) {
        if(started) throw runtime_error("already running");
        started=true;
        if(vanilla) return;
        ensure(root/"plugin");ensure(root/"config");
        // Resolve all filename collisions before opening any binary.
        std::map<string,std::vector<fs::path>> files;
        size_t count=0;
        std::vector<const string*> extensions{&suffix,&legacySuffix};
#ifdef _WIN32
        // An unmarked .dll may be a dependency. Never run its DllMain merely
        // to discover whether it is a mod. Only opt in named ABI 2 libraries.
        std::set<string> plain;
        const auto allow=root/"config"/"plain-dll.txt";
        if(safeEntry(allow) && fs::is_regular_file(allow) && fs::file_size(allow)<=65536) {
            std::ifstream in(allow);
            string line;
            while(std::getline(in,line)) {
                if(line.compare(0,3,"\xef\xbb\xbf")==0) line.erase(0,3);
                auto start=line.find_first_not_of(" \t\r");
                if(start==string::npos || line[start]=='#') continue;
                auto id=line.substr(start,line.find_last_not_of(" \t\r")-start+1);
                if(idOK(id)) plain.insert(id);
                else write("core","ignored invalid plain DLL id: "+id);
            }
        }
        const string plainSuffix=".dll";
        extensions.push_back(&plainSuffix);
#endif
        for(auto& e:fs::directory_iterator(root/"plugin")) {
            auto file=e.path().filename().u8string();
            auto normalized=file;
#ifdef _WIN32
            // Windows accepts case variants of file extensions. Keep the ID strict.
            for(auto& ch:normalized) if(ch>='A' && ch<='Z') ch=static_cast<char>(ch+'a'-'A');
#endif
            for(const auto* ext:extensions){
                if(normalized.size()<=ext->size() || normalized.compare(normalized.size()-ext->size(),ext->size(),*ext)) continue;
                auto id=file.substr(0,file.size()-ext->size());
#ifdef _WIN32
                if(ext==&plainSuffix) {
                    id=normalized.substr(0,normalized.size()-ext->size());
                    if(!plain.count(id) && !markedPlugin(e.path(),id)) break;
                }
#endif
                if(!idOK(id)) {write("core","ignored filename "+file);break;}
                if(++count>256) throw runtime_error("too many modules");
                files[id].push_back(e.path());
                break;
            }
        }
        for(auto& group:files) {
            const auto& id=group.first;
            auto& s=*(slots[id]=std::make_unique<Slot>(this,id));
            if(group.second.size()!=1){fail(s,"duplicate module ID");continue;}
            const auto& file=group.second.front();
            if(id=="host" || id=="core"){fail(s,"reserved module ID");continue;}
            if(std::find(disabled.begin(),disabled.end(),id)!=disabled.end()) {s.status="disabled";continue;}
            try {
                s.mod=s.library.open(file);
                if(s.id!=s.mod->id) throw runtime_error("filename and ID differ");
                s.ver=s.mod->version;version(s.ver);
                s.deps=dependencies(s.mod->dependencies?s.mod->dependencies:"");
                s.config.init(root/"config"/("mod."+s.id+".ini"));
            }catch(const std::exception& e){fail(s,e.what());}
            catch(...){fail(s,"descriptor error");}
        }
        for(auto& x:slots) visit(*x.second);
        for(auto* p:order) {
            for(auto& dep:p->deps) if(!slots.at(dep.first)->active){fail(*p,"provider unavailable: "+dep.first);break;}
            if(p->status!="planned") continue;
            p->api={NX_ABI,sizeof(NXContext),p,log,find,provide,listen,emit,command,setting,save,before};
            p->loading=true;
            bool ok=false;
            try {ok=p->mod->load(&p->api,&p->state)!=0;} catch(...) {}
            p->loading=false;
            if(!ok) {close(*p);fail(*p,"load failed");continue;}
            p->active=true;p->status="active";write(p->id,string(p->mod->name)+" "+p->ver+" loaded");
        }
        for(auto* p:order) if(p->active && p->mod->ready)
            invoke(*p,"ready",[&]{return p->mod->ready(p->state);});
        flush();
    }
    void stop() {
        if(!started || stopping)return;
        stopping=true;
        for(auto i=order.rbegin();i!=order.rend();++i) if((*i)->active) close(**i);
        queue.clear();order.clear();stack.clear();slots.clear();started=false;stopping=false;
    }
};
Runtime::Runtime(fs::path dir,Log log):p(new Impl(std::move(dir),std::move(log))) {}
Runtime::~Runtime(){p->stop();}
void Runtime::service(const string& id,uint32_t abi,uint32_t bytes,const void* table) {
    if(p->started || !idOK(id) || !abi || !bytes || !table ||
       !p->services.emplace(id,Impl::Service{nullptr,abi,bytes,table}).second)
        throw runtime_error("invalid service: "+id);
}
void Runtime::reserve(const string& name){
    if(p->started || !idOK(name)) throw runtime_error("invalid command reservation");
    p->reserved.insert(name);
}
void Runtime::declareAction(const string& id,uint32_t abi,uint32_t bytes){
    if(p->started || !idOK(id) || !abi || !bytes ||
       !p->actions.emplace(id,Impl::Action{abi,bytes}).second) throw runtime_error("invalid action: "+id);
}
bool Runtime::filterDraft(const string& id,uint32_t abi,uint32_t bytes,void* draft){
    auto i=p->actions.find(id);
    if(!p->started || p->stopping || i==p->actions.end() || i->second.abi!=abi || i->second.bytes!=bytes)
        throw runtime_error("undeclared action or unexpected schema: "+id);
    for(auto* q:p->order) if(q->active) {
        auto f=q->filters.find(id);
        if(f==q->filters.end()) continue;
        int result=NX_FAILED;
        try {result=f->second.callback(f->second.user,draft);}catch(...) {}
        if(result!=NX_CONTINUE) {
            if(result!=NX_CANCEL) p->fault(*q,"action failed");
            return false;
        }
    }
    return true;
}
void Runtime::start(const std::vector<string>& disabled,bool vanilla){
    if(p->started) throw runtime_error("already running");
    try {p->start(disabled,vanilla);}
    catch(...) {p->stop();throw;}
}
void Runtime::stop(){p->stop();}
bool Runtime::publish(const string& topic,const string& payload){
    bool ok=p->send("host",topic,payload);p->flush();return ok;
}
void Runtime::update(double dt){
    if(!std::isfinite(dt) || dt<0) throw runtime_error("invalid delta");
    for(auto* q:p->order) if(q->active && q->mod->update)
        p->invoke(*q,"update",[&]{return q->mod->update(q->state,dt);});
    p->flush();
}
bool Runtime::execute(const string& line) {
    auto pos=line.find(' ');
    auto name=line.substr(0,pos);
    auto i=p->commands.find(name);
    if(i==p->commands.end()) return false;
    auto* q=i->second.owner;
    auto args=pos==string::npos?string():line.substr(pos+1);
    if(q->mod->command) p->invoke(*q,"command",[&]{return q->mod->command(q->state,name.c_str(),args.c_str());});
    p->flush();return true;
}
std::vector<string> Runtime::commands() const {
    std::vector<string> out;
    for(auto& kv:p->commands) out.push_back(kv.first+"  "+kv.second.help+" ["+kv.second.owner->id+"]");
    return out;
}
std::vector<ModuleInfo> Runtime::modules() const {
    std::vector<ModuleInfo> out;
    for(auto& kv:p->slots) {auto& s=*kv.second;out.push_back({s.id,s.ver,s.status,s.active});}
    return out;
}
}
