#ifndef FOREVER_IR_V2_COMPILER_CONTEXT_H
#define FOREVER_IR_V2_COMPILER_CONTEXT_H

/*
 * Private source-compiler bookkeeping for IR v2 lowering.
 * This header is intentionally not part of the public IR ABI.
 */
#include "ir_v2.h"

#include <stddef.h>
#include <stdint.h>

#define FOREVER_IR_V2_SOURCE_NAME_CAPACITY 64u
#define FOREVER_IR_V2_NO_SCOPE UINT32_MAX

typedef struct {
    size_t start;
    size_t end;
} ForeverIRV2SourceSpan;

typedef struct {
    uint32_t id;
    uint32_t parent_id;
} ForeverIRV2SourceScope;

typedef struct {
    uint32_t id;
    uint32_t scope_id;
    char name[FOREVER_IR_V2_SOURCE_NAME_CAPACITY];
    ForeverIRV2Type type;
    uint32_t current_value_id;
    ForeverIRV2SourceSpan declaration_span;
    int is_mutable;
    int initialized;
} ForeverIRV2SourceSymbol;

typedef struct {
    ForeverIRV2SourceSymbol *symbols;
    size_t symbol_capacity;
    size_t symbol_count;
    ForeverIRV2SourceScope *scopes;
    size_t scope_capacity;
    size_t scope_count;
    uint32_t current_scope_id;
    uint32_t next_symbol_id;
    uint32_t next_scope_id;
} ForeverIRV2CompilerContext;

/* Initialize caller-owned fixed-capacity storage and create the root scope. */
int forever_ir_v2_context_init(ForeverIRV2CompilerContext *context,
                               ForeverIRV2SourceSymbol *symbols,
                               size_t symbol_capacity,
                               ForeverIRV2SourceScope *scopes,
                               size_t scope_capacity,
                               ForeverIRV2Error *error);

/* Enter a child lexical scope. Scope IDs are stable for the context lifetime. */
int forever_ir_v2_context_push_scope(ForeverIRV2CompilerContext *context,
                                     ForeverIRV2Error *error);

/* Leave the current child scope; the root scope cannot be popped. */
int forever_ir_v2_context_pop_scope(ForeverIRV2CompilerContext *context,
                                    ForeverIRV2Error *error);

/* Declare a symbol in the current scope. Same-scope duplicates are rejected. */
int forever_ir_v2_context_declare(ForeverIRV2CompilerContext *context,
                                  const char *name,
                                  ForeverIRV2Type type,
                                  int is_mutable,
                                  int initialized,
                                  uint32_t initial_value_id,
                                  ForeverIRV2SourceSpan declaration_span,
                                  uint32_t *out_symbol_id,
                                  ForeverIRV2Error *error);

/* Resolve the nearest visible declaration, walking from current scope outward. */
const ForeverIRV2SourceSymbol *forever_ir_v2_context_lookup(
    const ForeverIRV2CompilerContext *context, const char *name);

/*
 * Read the nearest visible binding. An uninitialized inner declaration
 * shadows an initialized outer declaration and therefore produces an error.
 */
int forever_ir_v2_context_read(const ForeverIRV2CompilerContext *context,
                               const char *name,
                               ForeverIRV2SourceSpan read_span,
                               uint32_t *out_value_id,
                               ForeverIRV2Type *out_type,
                               ForeverIRV2Error *error);

/* Update the current SSA value of the nearest mutable, same-typed symbol. */
int forever_ir_v2_context_assign(ForeverIRV2CompilerContext *context,
                                 const char *name,
                                 ForeverIRV2Type type,
                                 uint32_t value_id,
                                 ForeverIRV2SourceSpan assignment_span,
                                 ForeverIRV2Error *error);

/*
 * Clone a compiler context into independent caller-owned storage. This is
 * intended for compiling sibling control-flow branches from the same baseline.
 * Destination arrays must not overlap the source arrays and must fit all live
 * symbols and scopes. IDs and lexical-scope relationships are preserved.
 */
int forever_ir_v2_context_clone(ForeverIRV2CompilerContext *destination,
                                ForeverIRV2SourceSymbol *destination_symbols,
                                size_t symbol_capacity,
                                ForeverIRV2SourceScope *destination_scopes,
                                size_t scope_capacity,
                                const ForeverIRV2CompilerContext *source,
                                ForeverIRV2Error *error);

/*
 * Merge active bindings in the parent's current lexical environment after
 * compiling both branches. A binding initialized on both paths receives a
 * caller-supplied fresh, unique SSA join ID; one initialized on neither path stays
 * uninitialized; initialization on only one path is rejected. Symbols in
 * exited scopes are ignored. join_value_ids is indexed by parent symbol slot.
 * Validation precedes all parent writes.
 */
int forever_ir_v2_context_merge(ForeverIRV2CompilerContext *parent,
                                const ForeverIRV2CompilerContext *then_context,
                                const ForeverIRV2CompilerContext *else_context,
                                const uint32_t *join_value_ids,
                                size_t join_value_capacity,
                                ForeverIRV2Error *error);

#endif
