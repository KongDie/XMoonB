#ifndef NXE_MOD_ABI_H
#define NXE_MOD_ABI_H
#include <stdint.h>
#ifdef _WIN32
#define NX_CALL __cdecl
#define NX_EXPORT __declspec(dllexport)
#else
#define NX_CALL
#define NX_EXPORT __attribute__((visibility("default")))
#endif
#ifdef __cplusplus
extern "C" {
#endif
#define NX_ABI 2u
/* Callback string arguments are borrowed UTF-8. Copy before returning.
   Descriptors live until library unload. Copy a setting before save().
   Service tables belong to their provider. Calls run on the host thread. */
/* A host explicitly declares an action before start. Each filter edits a
   temporary value, then returns NX_CONTINUE or NX_CANCEL. */
enum { NX_FAILED=-1, NX_CANCEL=0, NX_CONTINUE=1 };
typedef int (NX_CALL *NXFilter)(void* user,void* value);
typedef struct NXContext {
    uint32_t abi, size;
    void* self;
    void (NX_CALL *log)(void*, const char*);
    const void* (NX_CALL *find)(void*, const char*, uint32_t abi, uint32_t min_bytes);
    int (NX_CALL *provide)(void*, const char*, uint32_t abi, uint32_t bytes, const void*);
    int (NX_CALL *listen)(void*, const char* topic);
    int (NX_CALL *emit)(void*, const char* topic, const char* payload);
    int (NX_CALL *command)(void*, const char* name, const char* help);
    const char* (NX_CALL *setting)(void*, const char* key, const char* fallback);
    int (NX_CALL *save)(void*, const char* key, const char* value);
    int (NX_CALL *before)(void*,const char* action,uint32_t abi,uint32_t bytes,NXFilter,void* user);
} NXContext;
typedef struct NXModule {
    uint32_t abi, size;
    const char *id, *name, *version, *dependencies;
    /* Return 1 for success, 0 for failure. Do not throw across this boundary. */
    int (NX_CALL *load)(const NXContext*,void** state);
    int (NX_CALL *ready)(void*);
    int (NX_CALL *update)(void*,double seconds);
    int (NX_CALL *event)(void*,const char* sender,const char* topic,const char* payload);
    int (NX_CALL *command)(void*,const char* name,const char* args);
    void (NX_CALL *unload)(void*);
} NXModule;
typedef const NXModule* (NX_CALL *NXQuery)(void);
#ifdef __cplusplus
}
#endif
#endif
