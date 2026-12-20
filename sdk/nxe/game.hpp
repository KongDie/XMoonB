#pragma once
#include "game.h"
#include "mod.hpp"
#include <array>
#include <cmath>
#include <cstring>
#include <limits>
#include <optional>
#include <vector>

namespace nxe {
using Vec3=NXGameVec3;
struct GameError : std::runtime_error {
    int code;
    static const char* message(int c) {
        switch(c){
        case NXG_MISSING:return "object not found";
        case NXG_STALE:return "stale object";
        case NXG_UNKNOWN_MEMBER:return "unknown member";
        case NXG_READ_ONLY:return "read only";
        case NXG_TYPE_ERROR:return "type mismatch";
        case NXG_REJECTED:return "rejected by host";
        case NXG_WRONG_THREAD:return "wrong thread";
        case NXG_BAD_ARGUMENT:return "invalid argument";
        case NXG_CONFLICT:return "duplicate binding";
        default:return "host callback failed";
        }
    }
    explicit GameError(int c):std::runtime_error(message(c)),code(c){}
};
namespace game_detail {
inline void check(int code){ if(code!=NXG_OK) throw GameError(code); }
inline const char* key(const std::string& s) {
    if(s.empty() || s.find('\0')!=std::string::npos) throw GameError(NXG_BAD_ARGUMENT);
    return s.c_str();
}
template<class T> constexpr uint32_t kind() {
    using U=std::decay_t<T>;
    if constexpr(std::is_same_v<U,void>) return NXG_VOID;
    else if constexpr(std::is_same_v<U,bool>) return NXG_BOOL;
    else if constexpr(std::is_integral_v<U> && std::is_signed_v<U> && sizeof(U)<=8) return NXG_INT;
    else if constexpr(std::is_same_v<U,double>) return NXG_NUMBER;
    else if constexpr(std::is_same_v<U,std::string> || std::is_same_v<U,const char*> || std::is_same_v<U,char*>) return NXG_TEXT;
    else if constexpr(std::is_same_v<U,Vec3>) return NXG_VEC3;
    else static_assert(!sizeof(U),"Use a signed integer, bool, double, std::string or nxe::Vec3");
}
inline bool valid(const NXGameValue& v) {
    switch(v.kind) {
        case NXG_VOID:case NXG_INT:return true;
        case NXG_BOOL:return v.data.integer==0 || v.data.integer==1;
        case NXG_NUMBER:return std::isfinite(v.data.number);
        case NXG_TEXT:return std::memchr(v.data.text,0,sizeof(v.data.text))!=nullptr;
        case NXG_VEC3:return std::isfinite(v.data.vec.x)&&std::isfinite(v.data.vec.y)&&std::isfinite(v.data.vec.z);
        default:return false;
    }
}
template<class T> NXGameValue pack(const T& x){
    NXGameValue v{};
    v.kind=kind<T>();
    if constexpr(kind<T>()==NXG_BOOL || kind<T>()==NXG_INT) v.data.integer=x;
    else if constexpr(kind<T>()==NXG_NUMBER) v.data.number=x;
    else if constexpr(kind<T>()==NXG_VEC3) v.data.vec=x;
    else {
        if constexpr(std::is_pointer_v<T>) if(!x) throw GameError(NXG_BAD_ARGUMENT);
        std::string s(x);
        if(s.size()>=sizeof(v.data.text) || s.find('\0')!=std::string::npos) throw GameError(NXG_BAD_ARGUMENT);
        std::memcpy(v.data.text,s.c_str(),s.size()+1);
    }
    if(!valid(v)) throw GameError(NXG_BAD_ARGUMENT);
    return v;
}
template<class T> T unpack(const NXGameValue& v){
    static_assert(!std::is_reference_v<T> && !std::is_pointer_v<T>,"Read text as std::string");
    if(v.kind!=kind<T>() || !valid(v)) throw GameError(NXG_TYPE_ERROR);
    if constexpr(kind<T>()==NXG_VOID) return;
    else if constexpr(kind<T>()==NXG_INT){
        if(v.data.integer<(std::numeric_limits<T>::min)() || v.data.integer>(std::numeric_limits<T>::max)())
            throw GameError(NXG_TYPE_ERROR);
        return static_cast<T>(v.data.integer);
    } else if constexpr(kind<T>()==NXG_BOOL) return v.data.integer!=0;
    else if constexpr(kind<T>()==NXG_NUMBER) return v.data.number;
    else if constexpr(kind<T>()==NXG_VEC3) return v.data.vec;
    else return std::string(v.data.text);
}
template<class T> struct Collect {
    std::vector<T> items;
    bool failed=false;
    static int NX_CALL append(void* p,const T* item) noexcept {
        auto& c=*static_cast<Collect*>(p);
        try {c.items.push_back(*item);return 1;} catch(...){c.failed=true;return 0;}
    }
    std::vector<T> take(){
        if(failed) throw std::bad_alloc();
        return std::move(items);
    }
};
}
class Game;
class GameObject {
    friend class Game;
    const NXGameV1* api;
    NXGameId handle;
    GameObject(const NXGameV1& service,NXGameId id):api(&service),handle(id){}
    template<class T,class... Args> T invoke(uint32_t op,const std::string& key,const Args&... args) const {
        static_assert(sizeof...(Args)<=NXG_MAX_ARGS,"Too many arguments");
        std::array<NXGameValue,sizeof...(Args)> values{game_detail::pack(args)...};
        return game_detail::unpack<T>(access(op,key,values.data(),static_cast<uint32_t>(values.size()),
                                             game_detail::kind<T>()));
    }
    static std::vector<GameObject> list(const NXGameV1& service,NXGameId parent) {
        game_detail::Collect<NXGameInfo> c;
        game_detail::check(service.children(service.self,parent,c.append,&c));
        std::vector<GameObject> result;
        for(const auto& desc:c.take()) result.push_back(GameObject(service,desc.id));
        return result;
    }
public:
    // Metadata-driven clients can dispatch a member without a compile-time signature.
    NXGameValue access(uint32_t op,const std::string& key,const NXGameValue* values,
                       uint32_t count,uint32_t expected) const {
        NXGameValue out{};
        game_detail::check(api->access(api->self,handle,op,game_detail::key(key),
                                       values,count,expected,&out));
        if(out.kind!=expected || !game_detail::valid(out)) throw GameError(NXG_HOST_ERROR);
        return out;
    }
    NXGameId id() const {return handle;}
    bool alive() const {
        NXGameInfo info{};
        int rc=api->info(api->self,handle,&info);
        if(rc==NXG_STALE) return false;
        game_detail::check(rc);return true;
    }
    NXGameInfo info() const {
        NXGameInfo v{};game_detail::check(api->info(api->self,handle,&v));return v;
    }
    std::optional<GameObject> parent() const {
        auto p=info().parent;
        if(!p) return std::nullopt;
        return GameObject(*api,p);
    }
    std::vector<GameObject> children() const {return list(*api,handle);}
    std::vector<NXGameMember> members() const {
        game_detail::Collect<NXGameMember> c;
        game_detail::check(api->members(api->self,handle,c.append,&c));
        return c.take();
    }
    template<class T> T get(const std::string& name) const {return invoke<T>(NXG_GET,name);}
    template<class T> void set(const std::string& name,const T& value) const {invoke<void>(NXG_SET,name,value);}
    template<class T=void,class... Args> T call(const std::string& name,const Args&... args) const {
        return invoke<T>(NXG_CALL,name,args...);
    }
};
class Game {
    const NXGameV1* api;
public:
    explicit Game(const Context& ctx):Game(ctx.require<NXGameV1>(NX_GAME,NX_GAME_VERSION)) {}
    explicit Game(const NXGameV1& service):api(&service){}
    std::optional<GameObject> tryFind(const std::string& path) const {
        NXGameId id=0;
        int rc=api->find(api->self,game_detail::key(path),&id);
        if(rc==NXG_MISSING) return std::nullopt;
        game_detail::check(rc);return GameObject(*api,id);
    }
    GameObject find(const std::string& path) const {
        auto obj=tryFind(path);
        if(!obj) throw GameError(NXG_MISSING);
        return *obj;
    }
    GameObject fromId(NXGameId id) const {
        GameObject obj(*api,id);
        obj.info();
        return obj;
    }
    std::vector<GameObject> roots() const {return GameObject::list(*api,0);}
    std::vector<GameObject> byType(const std::string& type) const {
        auto todo=roots();
        std::vector<GameObject> out;
        for(size_t i=0;i<todo.size();++i){
            if(type==todo[i].info().type) out.push_back(todo[i]);
            auto children=todo[i].children();
            todo.insert(todo.end(),children.begin(),children.end());
        }
        return out;
    }
};
}
