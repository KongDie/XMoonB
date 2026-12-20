#pragma once
// Optional helpers for schema-driven clients. Uses only the public Game API.
#include "game.hpp"
#include "objects.h"
#include <algorithm>
#include <iomanip>
#include <map>
#include <sstream>
#include <locale>

namespace nxe {
inline std::string valueText(const NXGameValue& v) {
    std::ostringstream text;
    text.imbue(std::locale::classic());
    text<<std::setprecision(15);
    switch(v.kind) {
        case NXG_VOID: return "ok";
        case NXG_TEXT: return v.data.text;
        case NXG_BOOL: return v.data.integer?"true":"false";
        case NXG_INT: return std::to_string(v.data.integer);
        case NXG_NUMBER: text<<v.data.number;break;
        case NXG_VEC3: text<<v.data.vec.x<<","<<v.data.vec.y<<","<<v.data.vec.z;break;
        default: throw GameError(NXG_TYPE_ERROR);
    }
    return text.str();
}
inline const char* kindName(uint32_t k){
    constexpr const char* names[]={"void","bool","int64","double","string","Vec3"};
    return k<6?names[k]:"unknown";
}
inline std::string signature(const NXGameMember& m){
    std::string text=m.flags==NXG_CALL?"call ":((m.flags&NXG_SET)?"get/set ":"get ");
    text+=kindName(m.result);text+=" ";text+=m.name;
    if(m.flags==NXG_CALL){
        text+="(";
        for(uint32_t i=0;i<m.count && i<NXG_MAX_ARGS;++i){if(i)text+=", ";text+=kindName(m.args[i]);}
        text+=")";
    }
    return text;
}
class ObjectView {
    Game game;
    static int NX_CALL legacyInspect(void* user,const char* id,NXFieldVisitor cb,void* arg) noexcept {
        if(!id || !cb) return 0;
        try {
            auto item=static_cast<ObjectView*>(user)->resolve(id);
            for(auto& m:item.members()) if(m.flags&NXG_GET) {
                auto s=valueText(item.access(NXG_GET,m.name,nullptr,0,m.result));
                cb(arg,m.name,s.c_str());
            }
            return 1;
        } catch(...) {return 0;}
    }
    static void NX_CALL legacyList(void* user,NXObjectVisitor cb,void* arg) noexcept {
        if(!cb) return;
        try{
            auto& view=*static_cast<ObjectView*>(user);
            const auto nodes=view.all();
            std::map<std::string,size_t> counts;
            for(const auto& item:nodes){
                std::string path=item.info().path;
                ++counts[path.substr(path.rfind('/')+1)];
            }
            for(const auto& item:nodes){
                auto info=item.info();
                std::string path=info.path;
                auto pos=path.rfind('/');
                auto parent=pos==std::string::npos?std::string():path.substr(0,pos);
                auto leaf=path.substr(pos+1);
                // Preserve short names only when unambiguous.
                auto id=counts.at(leaf)==1?leaf:path;
                cb(arg,id.c_str(),info.type,parent.c_str());
            }
        }catch(...){}
    }
    NXObjectsV1 legacy{this,legacyList,legacyInspect};
public:
    explicit ObjectView(const NXGameV1& service):game(service){}
    ObjectView(const ObjectView&)=delete;
    ObjectView& operator=(const ObjectView&)=delete;
    const NXObjectsV1& browse() const {return legacy;}
    std::vector<GameObject> all() const {
        auto list=game.roots();
        for(size_t i=0;i<list.size();++i){
            auto next=list[i].children();
            list.insert(list.end(),next.begin(),next.end());
        }
        return list;
    }
    GameObject resolve(const std::string& path) const {
        if(path.empty()) throw GameError(NXG_BAD_ARGUMENT);
        if(path.front()=='#' && path.size()>1 && path.find_first_not_of("0123456789",1)==std::string::npos) {
            NXGameId id=0;
            std::istringstream in(path.substr(1));
            if(!(in>>id) || !id) throw GameError(NXG_BAD_ARGUMENT);
            return game.fromId(id);
        }
        if(auto exact=game.tryFind(path)) return *exact;
        if(path.find('/')!=std::string::npos) throw GameError(NXG_MISSING);
        std::optional<GameObject> match;
        for(auto& item:all()){
            std::string full=item.info().path;
            if(full.substr(full.rfind('/')+1)==path){
                if(match) throw GameError(NXG_CONFLICT);
                match=item;
            }
        }
        if(!match) throw GameError(NXG_MISSING);
        return *match;
    }
};
}
