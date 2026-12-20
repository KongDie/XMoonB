#ifndef NXE_PUBLIC_GAME_API
#define NXE_PUBLIC_GAME_API
#include "abi.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Shared by mods and Explorer. No selection dependency. UTF-8.
   Handles are valid only in the issuing service lifetime. Zero is the root list. */
#define NX_GAME "nxe.game"
#define NX_GAME_VERSION 1u
#define NXG_MAX_ARGS 8
typedef uint64_t NXGameId;
enum NXGameStatus {
    NXG_OK=0, NXG_MISSING=1, NXG_STALE=2, NXG_UNKNOWN_MEMBER=3, NXG_READ_ONLY=4,
    NXG_TYPE_ERROR=5, NXG_REJECTED=6, NXG_WRONG_THREAD=7, NXG_BAD_ARGUMENT=8,
    NXG_HOST_ERROR=9, NXG_CONFLICT=10
};
enum NXGameKind {NXG_VOID=0, NXG_BOOL=1, NXG_INT=2, NXG_NUMBER=3, NXG_TEXT=4, NXG_VEC3=5};
enum NXGameOperation {NXG_GET=1, NXG_SET=2, NXG_CALL=4};
typedef struct NXGameVec3 {double x,y,z;} NXGameVec3;
typedef struct NXGameValue {
    uint32_t kind, reserved;
    union {int64_t integer; double number; NXGameVec3 vec; char text[256];} data;
} NXGameValue;
typedef struct NXGameInfo {
    NXGameId id, parent;
    char path[256], type[64];
} NXGameInfo;
/* flags is GET, GET | SET, or CALL. For a property result is its value type.
   For a method result is its return type. Only methods specify argument types. */
typedef struct NXGameMember {
    char name[64];
    uint32_t flags, result, count, args[NXG_MAX_ARGS];
} NXGameMember;
typedef int (NX_CALL *NXGameNodeVisitor)(void*,const NXGameInfo*);
typedef int (NX_CALL *NXGameMemberVisitor)(void*,const NXGameMember*);
/* All operations return NXGameStatus. Visitors borrow the record during the
   callback and return nonzero to continue. For SET use NXG_VOID as the expected result.
   Return type is checked before dispatch so a mismatched call cannot mutate. */
typedef struct NXGameV1 {
    void* self;
    int (NX_CALL *find)(void*,const char* path,NXGameId*);
    int (NX_CALL *info)(void*,NXGameId,NXGameInfo*);
    int (NX_CALL *children)(void*,NXGameId parent,NXGameNodeVisitor,void*);
    int (NX_CALL *members)(void*,NXGameId,NXGameMemberVisitor,void*);
    int (NX_CALL *access)(void*,NXGameId,uint32_t op,const char* member,
                         const NXGameValue* args,uint32_t count,uint32_t expected,NXGameValue* out);
} NXGameV1;
#ifdef __cplusplus
}
#endif
#endif
