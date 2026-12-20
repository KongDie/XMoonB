#pragma once
#include <cstdint>
#include <filesystem>
#include <functional>
#include <memory>
#include <string>
#include <type_traits>
#include <vector>
namespace nxe {
struct ModuleInfo { std::string id,version,status; bool active; };
class Runtime {
    struct Impl;
    std::unique_ptr<Impl> p;
public:
    using Log=std::function<void(const std::string&)>;
    explicit Runtime(std::filesystem::path appDirectory, Log logger={});
    ~Runtime();
    Runtime(const Runtime&)=delete;
    Runtime& operator=(const Runtime&)=delete;
    // Register the game's own stable service tables before start(). They outlive stop().
    void service(const std::string& id,uint32_t version,uint32_t bytes,const void* api);
    template<class T> void service(const std::string& id,T& api,uint32_t version=1) {
        service(id,version,sizeof(T),&api);
    }
    void reserve(const std::string& command);
    template<class T> void action(const std::string& id,uint32_t version=1) {
        static_assert(std::is_standard_layout<T>::value && std::is_trivially_copyable<T>::value,
                      "Use a plain C action structure");
        declareAction(id,version,sizeof(T));
    }
    // Only commit the edited record if all filters allow the action.
    template<class T> bool apply(const std::string& id,T& data,uint32_t version=1) {
        static_assert(std::is_standard_layout<T>::value && std::is_trivially_copyable<T>::value,
                      "Use a plain C action structure");
        T draft=data;
        if(!filterDraft(id,version,sizeof(T),&draft)) return false;
        data=draft;
        return true;
    }
    void start(const std::vector<std::string>& disabled={},bool vanilla=false);
    bool publish(const std::string& topic,const std::string& text={});
    void update(double seconds);
    bool execute(const std::string& commandLine);
    std::vector<std::string> commands() const;
    std::vector<ModuleInfo> modules() const;
    void stop();
    // Low-level binding API. Pass a private, correctly aligned draft and discard on false.
    void declareAction(const std::string&,uint32_t,uint32_t);
    bool filterDraft(const std::string&,uint32_t,uint32_t,void*);
};
}
