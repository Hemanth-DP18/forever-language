#ifndef FOREVER_IR_V2_H
#define FOREVER_IR_V2_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Additive block-based IR. IR v1 remains defined by native/ir.h. */
#define FOREVER_IR_V2_VERSION 2u

typedef enum {
    FOREVER_IR_V2_TYPE_F64 = 1,
    FOREVER_IR_V2_TYPE_BOOL = 2
} ForeverIRV2Type;

typedef enum {
    FOREVER_IR_V2_CONST_F64 = 1,
    FOREVER_IR_V2_CONST_BOOL = 2,
    FOREVER_IR_V2_ADD_F64 = 3,
    FOREVER_IR_V2_SUB_F64 = 4,
    FOREVER_IR_V2_MUL_F64 = 5,
    FOREVER_IR_V2_DIV_F64 = 6,
    FOREVER_IR_V2_EQ_F64 = 7,
    FOREVER_IR_V2_NOT_BOOL = 8,
    FOREVER_IR_V2_PRINT_F64 = 9,
    FOREVER_IR_V2_PRINT_BOOL = 10,
    /* Additive opcodes: existing v2 numeric values remain stable. */
    FOREVER_IR_V2_NE_F64 = 11,
    FOREVER_IR_V2_LT_F64 = 12,
    FOREVER_IR_V2_LE_F64 = 13,
    FOREVER_IR_V2_GT_F64 = 14,
    FOREVER_IR_V2_GE_F64 = 15,
    FOREVER_IR_V2_AND_BOOL = 16,
    FOREVER_IR_V2_OR_BOOL = 17
} ForeverIRV2Opcode;

typedef struct {
    ForeverIRV2Opcode op;
    uint32_t dst;
    uint32_t lhs;
    uint32_t rhs;
    double immediate;
} ForeverIRV2Instruction;

typedef struct {
    uint32_t predecessor_block_id;
    uint32_t value_id;
} ForeverIRV2Incoming;

typedef struct {
    uint32_t value_id;
    ForeverIRV2Type type;
    const ForeverIRV2Incoming *incoming;
    size_t incoming_count;
} ForeverIRV2BlockParameter;

typedef enum {
    FOREVER_IR_V2_JUMP = 1,
    FOREVER_IR_V2_BRANCH_BOOL = 2,
    FOREVER_IR_V2_RETURN_F64 = 3,
    FOREVER_IR_V2_RETURN_BOOL = 4
} ForeverIRV2TerminatorKind;

typedef struct {
    ForeverIRV2TerminatorKind kind;
    uint32_t value_id;
    uint32_t true_target;
    uint32_t false_target;
} ForeverIRV2Terminator;

typedef struct {
    uint32_t id;
    const ForeverIRV2BlockParameter *parameters;
    size_t parameter_count;
    const ForeverIRV2Instruction *instructions;
    size_t instruction_count;
    ForeverIRV2Terminator terminator;
} ForeverIRV2Block;

typedef struct {
    uint32_t version;
    uint32_t value_count;
    const ForeverIRV2Block *blocks;
    size_t block_count;
} ForeverIRV2Program;

typedef struct {
    size_t block_index;
    char message[160];
} ForeverIRV2Error;

typedef struct {
    ForeverIRV2Type type;
    union { double f64; int boolean; } as;
} ForeverIRV2Value;

typedef int (*ForeverIRV2PrintFn)(const ForeverIRV2Value *value, void *context);

/*
 * Validate the v2 control-flow skeleton, SSA definition identities, block
 * reachability, terminators and exact predecessor coverage for block parameters.
 * The structural entry point validates graph shape. The full verifier additionally
 * checks edge-sensitive SSA availability and static operand types.
 */
int forever_ir_v2_verify_structure(const ForeverIRV2Program *program,
                                   ForeverIRV2Error *error);

/* Verify SSA availability along predecessor edges and all static operand types. */
int forever_ir_v2_verify(const ForeverIRV2Program *program,
                         ForeverIRV2Error *error);

/*
 * Compile one numeric or Boolean Forever expression into a single-block IR v2
 * program. Boolean expressions include numeric comparisons and !, &&, ||.
 * The caller owns instruction storage and the block object; out_program points
 * to both and remains valid while they do. This API does not compile statements
 * or conditional control flow.
 */
int forever_ir_v2_compile_expression(const char *source,
                                     ForeverIRV2Instruction *storage,
                                     size_t capacity,
                                     ForeverIRV2Block *block,
                                     ForeverIRV2Program *out_program,
                                     ForeverIRV2Error *error);


/* A source-level binding visible to the bounded IR v2 expression fragment compiler. */
typedef struct {
    const char *name;
    uint32_t value_id;
    ForeverIRV2Type type;
} ForeverIRV2SourceBinding;

/*
 * Lower a numeric expression that may reference previously-defined F64 values.
 * Binding value IDs must be less than first_value_id. New SSA IDs begin at
 * first_value_id. The function emits only expression instructions (no return
 * terminator), allowing a statement compiler to append them to its current
 * block. out_next_value_id is the first unused ID after lowering.
 * The caller owns storage and must ensure the binding values are available
 * at the eventual use according to the IR v2 verifier.
 */
int forever_ir_v2_compile_f64_expression_with_bindings(
    const char *source,
    const ForeverIRV2SourceBinding *bindings,
    size_t binding_count,
    uint32_t first_value_id,
    ForeverIRV2Instruction *storage,
    size_t capacity,
    size_t *out_instruction_count,
    uint32_t *out_value_id,
    uint32_t *out_next_value_id,
    ForeverIRV2Error *error);

/*
 * Lower a Boolean expression using BOOL SSA bindings. Supports true/false,
 * identifiers, parentheses, !, && and || with normal precedence. F64 bindings
 * are valid in the environment but rejected if used as Boolean operands.
 * Emits an instruction fragment without a terminator; caller owns storage and
 * must verify the assembled program.
 */
int forever_ir_v2_compile_bool_expression_with_bindings(
    const char *source,
    const ForeverIRV2SourceBinding *bindings,
    size_t binding_count,
    uint32_t first_value_id,
    ForeverIRV2Instruction *storage,
    size_t capacity,
    size_t *out_instruction_count,
    uint32_t *out_value_id,
    uint32_t *out_next_value_id,
    ForeverIRV2Error *error);

/*
 * Lower a numeric or Boolean expression against one mixed typed SSA environment.
 * The result type is reported through out_type. Boolean comparisons may reference
 * F64 bindings and compose with BOOL bindings. Output is copied only on success.
 */
int forever_ir_v2_compile_typed_expression_with_bindings(
    const char *source,
    const ForeverIRV2SourceBinding *bindings,
    size_t binding_count,
    uint32_t first_value_id,
    ForeverIRV2Instruction *storage,
    size_t capacity,
    size_t *out_instruction_count,
    uint32_t *out_value_id,
    uint32_t *out_next_value_id,
    ForeverIRV2Type *out_type,
    ForeverIRV2Error *error);

/*
 * Compile straight-line Forever statements into a single IR v2 block.
 * Supported statements: let/var declarations, reassignment of var bindings,
 * and print. Expressions may be F64 or BOOL. Newlines and semicolons separate
 * statements; // begins a line comment. Conditional CFG lowering is separate.
 * The returned program references caller-owned instruction storage and block.
 */
int forever_ir_v2_compile_statements(const char *source,
                                     ForeverIRV2Instruction *storage,
                                     size_t capacity,
                                     ForeverIRV2Block *block,
                                     ForeverIRV2Program *out_program,
                                     ForeverIRV2Error *error);


/*
 * Compile one bounded if/else source statement with print-only branch bodies.
 * The caller supplies instruction and block arrays; at least four blocks are
 * required. This initial CFG slice does not yet support declarations,
 * assignments, nested conditionals, or branch-value merging.
 */
int forever_ir_v2_compile_if_else_print(
    const char *source, ForeverIRV2Instruction *instruction_storage,
    size_t instruction_capacity, ForeverIRV2Block *block_storage,
    size_t block_capacity, ForeverIRV2Program *out_program,
    ForeverIRV2Error *error);


/*
 * Compile one bounded F64 mutable-binding conditional with a typed join.
 * Source form: var name = expr; if (bool_expr) { name = expr } else
 * { name = expr } print name. Either branch may be empty; an empty branch
 * carries the pre-branch value to the typed join. Only one outer F64 var is
 * supported. Caller owns instruction, block, parameter and incoming-edge storage.
 * Compilation uses private scratch buffers; on failure no partial instructions,
 * parameters or incoming edges are published, and the output program/blocks are cleared.
 */
int forever_ir_v2_compile_if_else_merge_f64(
    const char *source, ForeverIRV2Instruction *instruction_storage,
    size_t instruction_capacity, ForeverIRV2Block *block_storage,
    size_t block_capacity, ForeverIRV2BlockParameter *parameter_storage,
    size_t parameter_capacity, ForeverIRV2Incoming *incoming_storage,
    size_t incoming_capacity, ForeverIRV2Program *out_program,
    ForeverIRV2Error *error);

/*
 * Compile one bounded conditional that merges multiple initialized mutable
 * F64/BOOL bindings through typed IR v2 block parameters. Source subset:
 *   var name = expression; ... if (BOOL-expression) { name = expression; ... }
 *   [else { ... }] print name; ...
 * The else branch is optional; without it, the false edge carries the original
 * values into the join. Every declared variable must be printed exactly once
 * after the join. Each branch may leave variables unchanged. Repeated
 * assignments are supported; each expression reads the latest value produced
 * earlier in that branch. Nested or sequential conditionals and branch-local
 * declarations are not supported. All output is caller-owned; compilation is
 * atomic on failure.
 */
int forever_ir_v2_compile_if_else_merge_bindings(
    const char *source, ForeverIRV2Instruction *instruction_storage,
    size_t instruction_capacity, ForeverIRV2Block *block_storage,
    size_t block_capacity, ForeverIRV2BlockParameter *parameter_storage,
    size_t parameter_capacity, ForeverIRV2Incoming *incoming_storage,
    size_t incoming_capacity, ForeverIRV2Program *out_program,
    ForeverIRV2Error *error);

/* Execute verified IR v2. max_steps bounds loops and counts instructions/terminators. */
int forever_ir_v2_execute(const ForeverIRV2Program *program,
                          ForeverIRV2PrintFn print_fn, void *print_context,
                          size_t max_steps, ForeverIRV2Value *result,
                          ForeverIRV2Error *error);

#ifdef __cplusplus
}
#endif

#endif
