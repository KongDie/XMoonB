#pragma once
#include <xmoonb/game.hpp>
#include <xmoonb/game_host.h>
#include <algorithm>
#include <map>
#include <memory>
#include <thread>

namespace nxe {
// Application-owned, single-thread registry. One instance per runtime.
// Register only game members that form part of the public modding contract.
class GameRegistry {
    using Handler=std::function<int(uint32_t,const NXGameValue*,uint32_t,NXGameValue&)>;
    struct Member {NXGameMember def; std::shared_ptr<Handler> fn;};
    struct Record {NXGameInfo info; std::map<std::string,Member> members; std::vector<NXGameId> children;};
    std::map<NXGameId,Record> records;
    std::map<std::string,NXGameId> paths;
    std::vector<NXGameId> roots;
    const std::thread::id owner=std::this_thread::get_id();
    NXGameId last=0;
    void thread() const {
        if(owner!=std::this_thread::get_id()) throw GameError(NXG_WRONG_THREAD);
    }
    static void demand(bool ok,int code=NXG_BAD_ARGUMENT) {
        if(!ok) throw GameError(code);
    }
    template<class F> static int guard(void* self,F f) noexcept {
        if(!self) return NXG_BAD_ARGUMENT;
        try {
            auto& r=*static_cast<GameRegistry*>(self);
            r.thread();f(r);return NXG_OK;
        } catch(const GameError& e){return e.code;}
        catch(...){return NXG_HOST_ERROR;}
    }
    template<size_t N> static void copy(char (&out)[N],const std::string& s) {
        demand(s.size()<N && !s.empty() && s.find('\0')==std::string::npos);
        std::memcpy(out,s.c_str(),s.size()+1);
    }
    Record& at(NXGameId id) {
        auto it=records.find(id);
        if(it==records.end()) throw GameError(NXG_STALE);
        return it->second;
    }
    std::vector<NXGameId>& below(NXGameId parent){return parent?at(parent).children:roots;}
    NXGameId insert(const std::string& name,const std::string& type,NXGameId parent) {
        thread();
        demand(name.find('/')==std::string::npos && name!="." && name!="..");
        const auto path=parent?std::string(at(parent).info.path)+"/"+name:name;
        demand(!name.empty() && last!=(std::numeric_limits<NXGameId>::max)());
        demand(!paths.count(path),NXG_CONFLICT);
        NXGameInfo info{};
        copy(info.path,path);copy(info.type,type);
        info.id=++last;info.parent=parent;
        records.emplace(info.id,Record{info,{},{}});
        try {
            paths.emplace(path,info.id);
            below(parent).push_back(info.id);
        } catch(...){records.erase(info.id);paths.erase(path);throw;}
        return info.id;
    }
    void discard(NXGameId id) {
        auto& node=at(id);
        for(auto child:node.children) discard(child);
        paths.erase(node.info.path);records.erase(id);
    }
    void bind(NXGameId id,const NXGameMember& d,Handler fn) {
        thread();
        demand(d.name[0] && std::memchr(d.name,0,sizeof(d.name)) && d.count<=NXG_MAX_ARGS);
        demand(d.result<=NXG_VEC3);
        if(d.flags==NXG_CALL) {
            for(uint32_t i=0;i<d.count;++i) demand(d.args[i]>=NXG_BOOL && d.args[i]<=NXG_VEC3);
        } else demand((d.flags==NXG_GET || d.flags==(NXG_GET|NXG_SET)) && d.result!=NXG_VOID && d.count==0);
        demand(at(id).members.emplace(d.name,Member{d,std::make_shared<Handler>(std::move(fn))}).second,NXG_CONFLICT);
    }
    void access(NXGameId id,uint32_t op,const char* key,const NXGameValue* args,uint32_t n,uint32_t expected,NXGameValue* out) {
        demand(key && out && (args || !n) && n<=NXG_MAX_ARGS);
        demand(op==NXG_GET || op==NXG_SET || op==NXG_CALL);
        auto& table=at(id).members;
        auto iter=table.find(key);
        demand(iter!=table.end(),NXG_UNKNOWN_MEMBER);
        // Retain the callback through a self-removal. Never use the iterator after dispatch.
        auto entry=iter->second;
        const auto& d=entry.def;
        if(op==NXG_SET && d.flags==NXG_GET) throw GameError(NXG_READ_ONLY);
        demand((op&d.flags)!=0,NXG_TYPE_ERROR);
        demand(n==(op==NXG_SET?1u:d.count),NXG_TYPE_ERROR);
        demand(expected==(op==NXG_SET?0u:d.result),NXG_TYPE_ERROR);
        for(uint32_t i=0;i<n;++i) {
            demand(args[i].kind==(op==NXG_SET?d.result:d.args[i]),NXG_TYPE_ERROR);
            demand(game_detail::valid(args[i]));
        }
        NXGameValue result{};
        game_detail::check((*entry.fn)(op,args,n,result));
        demand(result.kind==(op==NXG_SET?0u:d.result) && game_detail::valid(result),NXG_HOST_ERROR);
        *out=result;
    }
    template<class T,class... A,class F,size_t... I>
    static int invoke(F& fn,const NXGameValue* args,NXGameValue& result,std::index_sequence<I...>) {
        (void)args;(void)result;
        if constexpr(std::is_void_v<T>) fn(game_detail::unpack<A>(args[I])...);
        else result=game_detail::pack<T>(fn(game_detail::unpack<A>(args[I])...));
        return NXG_OK;
    }
    NXGameV1 api{this,
        [](void* p,const char* path,NXGameId* out){
            return guard(p,[&](GameRegistry& r){
                demand(path && out);
                auto it=r.paths.find(path);
                demand(it!=r.paths.end(),NXG_MISSING);*out=it->second;
            });
        },
        [](void* p,NXGameId id,NXGameInfo* out){
            return guard(p,[&](GameRegistry& r){demand(out!=nullptr);*out=r.at(id).info;});
        },
        [](void* p,NXGameId parent,NXGameNodeVisitor visit,void* user){
            return guard(p,[&](GameRegistry& r){
                demand(visit!=nullptr);
                auto ids=r.below(parent);
                for(auto id:ids) {
                    auto i=r.records.find(id);
                    if(i==r.records.end()) continue;
                    auto info=i->second.info;
                    if(!visit(user,&info)) break;
                }
            });
        },
        [](void* p,NXGameId id,NXGameMemberVisitor visit,void* user){
            return guard(p,[&](GameRegistry& r){
                demand(visit!=nullptr);
                std::vector<NXGameMember> all;
                for(const auto& m:r.at(id).members) all.push_back(m.second.def);
                for(auto& d:all) if(!visit(user,&d)) break;
            });
        },
        [](void* p,NXGameId id,uint32_t op,const char* name,const NXGameValue* a,uint32_t n,uint32_t expected,NXGameValue* out){
            return guard(p,[&](GameRegistry& r){r.access(id,op,name,a,n,expected,out);});
        }};
    NXGameBindingsV1 host{this,
        [](void* p,NXGameId parent,const char* name,const char* type,NXGameId* out){
            return guard(p,[&](GameRegistry& r){demand(out && name && type);*out=r.insert(name,type,parent);});
        },
        [](void* p,NXGameId id,const NXGameMember* def,NXGameBinding cb,void* ctx){
            return guard(p,[&](GameRegistry& r){
                demand(def && cb);
                r.bind(id,*def,[=](uint32_t op,const NXGameValue* a,uint32_t n,NXGameValue& out){
                    return cb(ctx,op,a,n,&out);
                });
            });
        },
        [](void* p,NXGameId id){return guard(p,[&](GameRegistry& r){r.remove(id);});},
        [](void* p){return guard(p,[](GameRegistry& r){r.reset();});}};
public:
    GameRegistry()=default;
    GameRegistry(const GameRegistry&)=delete;
    GameRegistry& operator=(const GameRegistry&)=delete;
    const NXGameV1& service() const {return api;}
    const NXGameBindingsV1& bindings() const {return host;}
    class Node {
        GameRegistry& reg;
        NXGameId key;
        friend class GameRegistry;
        Node(GameRegistry& r,NXGameId id):reg(r),key(id){}
    public:
        NXGameId id() const {return key;}
        template<class T,class F> Node& read(const std::string& name,F get){
            NXGameMember d{};copy(d.name,name);d.flags=NXG_GET;d.result=game_detail::kind<T>();
            reg.bind(key,d,[get=std::move(get)](uint32_t,const NXGameValue*,uint32_t,NXGameValue& out) mutable {
                out=game_detail::pack<T>(get());return NXG_OK;
            });
            return *this;
        }
        template<class T,class F,class S> Node& property(const std::string& name,F get,S set){
            NXGameMember d{};copy(d.name,name);d.flags=NXG_GET|NXG_SET;d.result=game_detail::kind<T>();
            reg.bind(key,d,[get=std::move(get),set=std::move(set)](uint32_t op,const NXGameValue* a,uint32_t,NXGameValue& out) mutable {
                if(op==NXG_SET) return set(game_detail::unpack<T>(*a))?NXG_OK:NXG_REJECTED;
                out=game_detail::pack<T>(get());return NXG_OK;
            });
            return *this;
        }
        template<class T,class... A,class F> Node& method(const std::string& name,F fn){
            static_assert(sizeof...(A)<=NXG_MAX_ARGS,"Too many arguments");
            NXGameMember d{};copy(d.name,name);d.flags=NXG_CALL;d.result=game_detail::kind<T>();
            ((d.args[d.count++]=game_detail::kind<A>()),...);
            reg.bind(key,d,[fn=std::move(fn)](uint32_t,const NXGameValue* a,uint32_t,NXGameValue& out) mutable {
                return invoke<T,A...>(fn,a,out,std::index_sequence_for<A...>{});
            });
            return *this;
        }
    };
    Node add(const std::string& name,const std::string& type,NXGameId parent=0){
        return Node(*this,insert(name,type,parent));
    }
    void remove(NXGameId id){
        thread();auto& list=below(at(id).info.parent);
        list.erase(std::remove(list.begin(),list.end(),id),list.end());
        discard(id);
    }
    void reset(){thread();roots.clear();paths.clear();records.clear();}
};
}
