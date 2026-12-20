#ifndef NXE_HOST_C_API
#define NXE_HOST_C_API
#include "abi.h"
/* Called by application code only. The app creates and destroys its own runtime.
   No process-global instance. One caller thread. Do not re-enter from callbacks.
   A service table and its callback targets must live until destroy returns. */
#ifdef __cplusplus
extern "C" {
#endif
#ifdef NX_STATIC_RUNTIME
#define NX_HOST_API
#elif defined(NX_BUILD_RUNTIME)
#define NX_HOST_API NX_EXPORT
#elif defined(_WIN32)
#define NX_HOST_API __declspec(dllimport)
#else
#define NX_HOST_API
#endif
typedef struct NXHost NXHost;
typedef void (NX_CALL *NXLogSink)(void*,const char*);
typedef void (NX_CALL *NXStatusSink)(void*,const char* id,const char* version,const char* status,int active);
NX_HOST_API NXHost* NX_CALL nx_host_v2_create(const char* absolute_directory,NXLogSink,void*);
NX_HOST_API void NX_CALL nx_host_v2_destroy(NXHost*);
/* Functions returning int use -1 for errors, 1 for success. Zero means an
   unhandled command, rejected event or cancelled action. */
NX_HOST_API int NX_CALL nx_host_v2_service(NXHost*,const char*,uint32_t abi,uint32_t bytes,const void*);
NX_HOST_API int NX_CALL nx_host_v2_reserve(NXHost*,const char* command);
NX_HOST_API int NX_CALL nx_host_v2_action(NXHost*,const char*,uint32_t abi,uint32_t bytes);
NX_HOST_API int NX_CALL nx_host_v2_start(NXHost*,const char* const* disabled,uint32_t count,int vanilla);
NX_HOST_API int NX_CALL nx_host_v2_commands(NXHost*,NXLogSink,void*);
NX_HOST_API int NX_CALL nx_host_v2_report(NXHost*,NXStatusSink,void*);
NX_HOST_API int NX_CALL nx_host_v2_update(NXHost*,double seconds);
NX_HOST_API int NX_CALL nx_host_v2_publish(NXHost*,const char* topic,const char* data);
NX_HOST_API int NX_CALL nx_host_v2_execute(NXHost*,const char* line);
/* Give apply an aligned temporary copy. Only commit its fields on return 1. */
NX_HOST_API int NX_CALL nx_host_v2_apply(NXHost*,const char*,uint32_t abi,uint32_t bytes,void* draft);
NX_HOST_API int NX_CALL nx_host_v2_stop(NXHost*);
#ifdef __cplusplus
}
#endif
#endif
