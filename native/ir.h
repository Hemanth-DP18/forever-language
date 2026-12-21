#ifndef FOREVER_IR_H
#define FOREVER_IR_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Forever's version-1 native intermediate representation.
 *
 * Registers are single-assignment. Instructions execute in array order.
 * The original numeric opcodes remain stable. Additive typed opcodes provide
 * Boolean constants, numeric comparisons and Boolean logical operations; typed execution uses a separate
 * value API so existing numeric callers keep their ABI.
 */
#define FOREVER_IR_VERSION 1u

typedef enum {
    FOREVER_IR_CONST_F64 = 1,
    FOREVER_IR_ADD_F64 = 2,
    FOREVER_IR_PRINT_F64 = 3,
    FOREVER_IR_RETURN_F64 = 4,
    FOREVER_IR_SUB_F64 = 5,
    FOREVER_IR_MUL_F64 = 6,
    FOREVER_IR_DIV_F64 = 7,
    FOREVER_IR_CONST_BOOL = 8,
    FOREVER_IR_EQ_F64 = 9,
    FOREVER_IR_NE_F64 = 10,
    FOREVER_IR_LT_F64 = 11,
    FOREVER_IR_LE_F64 = 12,
    FOREVER_IR_GT_F64 = 13,
    FOREVER_IR_GE_F64 = 14,
    FOREVER_IR_PRINT_BOOL = 15,
    FOREVER_IR_RETURN_BOOL = 16,
    FOREVER_IR_NOT_BOOL = 17,
    FOREVER_IR_AND_BOOL = 18,
    FOREVER_IR_OR_BOOL = 19,
    /* Typed control flow: immediate stores a forward instruction index. */
    FOREVER_IR_BRANCH_FALSE_BOOL = 20,
    FOREVER_IR_JUMP = 21
} ForeverIROp;

typedef struct {
    ForeverIROp op;
    uint32_t dst;
    uint32_t lhs;
    uint32_t rhs;
    double immediate;
} ForeverIRInstruction;

typedef struct {
    uint32_t version;
    uint32_t register_count;
    const ForeverIRInstruction *instructions;
    size_t instruction_count;
} ForeverIRProgram;

typedef struct {
    size_t instruction_index;
    char message[160];
} ForeverIRError;

/* Register types are metadata kept separate from the stable IR v1 instruction ABI. */
typedef enum {
    FOREVER_IR_TYPE_INVALID = 0,
    FOREVER_IR_TYPE_F64 = 1,
    FOREVER_IR_TYPE_BOOL = 2
} ForeverIRType;

typedef struct {
    ForeverIRProgram program;
    const ForeverIRType *register_types;
    size_t type_count;
} ForeverIRTypedProgram;

typedef struct {
    ForeverIRType type;
    union { double f64; int boolean; } as;
} ForeverIRValue;

typedef int (*ForeverIRPrintValueFn)(const ForeverIRValue *value, void *context);

/* A print callback returns nonzero on success and zero on failure. */
typedef int (*ForeverIRPrintFn)(double value, void *context);

/*
 * Verify structural and register invariants.
 * Returns 1 for a valid program and 0 on failure. On failure, error (when
 * non-NULL) identifies the first invalid instruction. No program memory is
 * modified. A valid program has exactly one final F64 or BOOL return instruction.
 */
int forever_ir_verify(const ForeverIRProgram *program, ForeverIRError *error);

/*
 * Verify the type table associated with an otherwise valid IR v1 program.
 * The table must contain exactly one entry per register. Typed opcodes may define and consume F64 and BOOL values. The legacy executor
 * remains limited to the original numeric opcode set.
 * This check does not change execution or the layout of ForeverIRProgram.
 */
int forever_ir_verify_typed(const ForeverIRTypedProgram *program,
                            ForeverIRError *error);

/* Execute typed IR with real Boolean values; the legacy double executor is unchanged. */
int forever_ir_execute_typed(const ForeverIRTypedProgram *program,
                             ForeverIRPrintValueFn print_fn, void *print_context,
                             ForeverIRValue *result, ForeverIRError *error);

/*
 * Compile a bounded numeric-expression subset of Forever source into IR v1.
 * Grammar: expression := term (("+" | "-") term)*;
 * term := unary (("*" | "/") unary)*; unary := ("+" | "-")* primary;
 * primary := finite_number | "(" expression ")". Whitespace is ignored.
 * The caller owns instruction storage. On success out_program references it.
 * On failure, out_program is zeroed and error identifies the source byte offset.
 */
int forever_ir_compile_numeric_expression(const char *source,
                                               ForeverIRInstruction *storage,
                                               size_t capacity,
                                               ForeverIRProgram *out_program,
                                               ForeverIRError *error);

/* Compile an expression and emit its value through the executor's print callback. */
int forever_ir_compile_print_expression(const char *source,
                                        ForeverIRInstruction *storage,
                                        size_t capacity,
                                        ForeverIRProgram *out_program,
                                        ForeverIRError *error);

/* Compile a bounded multi-statement numeric program. Supported forms are
 * let name = expression, var name = expression, name = expression, and
 * print expression. Statements end with a semicolon, newline, or end of file;
 * blank lines and # / // line comments are accepted. Expressions remain
 * single-line. Names are visible after declaration; at most 64 are accepted.
 */
int forever_ir_compile_program(const char *source,
                               ForeverIRInstruction *storage,
                               size_t capacity,
                               ForeverIRProgram *out_program,
                               ForeverIRError *error);

/* Compile Boolean let/var, reassignment and print statements. If/else statements support nested blocks, block-local declarations and local mutable assignments, and subsequent top-level statements execute after the branch join. Mutating outer-scope variables inside a branch and using block locals after their scope are rejected until branch value merging is implemented. */
int forever_ir_compile_boolean_program(const char *source,
                                       ForeverIRInstruction *storage,
                                       size_t capacity,
                                       ForeverIRType *type_storage,
                                       size_t type_capacity,
                                       ForeverIRTypedProgram *out_program,
                                       ForeverIRError *error);

/* Compile Boolean literals and logical expressions into typed IR.
 * Grammar: or := and ("||" and)*; and := unary ("&&" unary)*;
 * unary := "!" unary | primary; primary := true | false | "(" or ")".
 * The caller owns instruction and type storage. This first Boolean source
 * expression API intentionally has no numeric truthiness or variable references.
 */
int forever_ir_compile_boolean_expression(const char *source,
                                          ForeverIRInstruction *storage,
                                          size_t capacity,
                                          ForeverIRType *type_storage,
                                          size_t type_capacity,
                                          ForeverIRTypedProgram *out_program,
                                          ForeverIRError *error);

/* Backward-compatible name; accepts the full numeric-expression grammar above. */
int forever_ir_compile_additive_expression(const char *source,
                                             ForeverIRInstruction *storage,
                                             size_t capacity,
                                             ForeverIRProgram *out_program,
                                             ForeverIRError *error);

/* Execute the original numeric IR subset; PRINT_F64 requires a host callback. */
int forever_ir_execute(const ForeverIRProgram *program, ForeverIRPrintFn print_fn,
                       void *print_context, double *result, ForeverIRError *error);

#ifdef __cplusplus
}
#endif

#endif
