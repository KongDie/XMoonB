#ifndef NX_PUBLIC_OBJECTS
#define NX_PUBLIC_OBJECTS
#include "abi.h"
/* Optional, application-provided object browsing interface. All strings are
   borrowed for this visitor call only. A game may omit this service entirely. */
#define NX_OBJECTS "nxe.objects"
typedef void (NX_CALL *NXObjectVisitor)(void*,const char* id,const char* type,const char* parent);
typedef void (NX_CALL *NXFieldVisitor)(void*,const char* name,const char* value);
typedef struct NXObjectsV1 {
    void* self;
    void (NX_CALL *enumerate)(void*,NXObjectVisitor,void*);
    int (NX_CALL *inspect)(void*,const char* id,NXFieldVisitor,void*);
} NXObjectsV1;
#endif
