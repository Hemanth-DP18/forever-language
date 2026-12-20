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
 * The initial portable subset is deliberately numeric and side-effect-light;
 * later versions can add typed values, basic blocks and explicit effects
 * without changing the meaning of these opcodes.
 */
#define FOREVER_IR_VERSION 1u

typedef enum {
    FOREVER_IR_CONST_F64 = 1,
    FOREVER_IR_ADD_F64 = 2,
    FOREVER_IR_PRINT_F64 = 3,
    FOREVER_IR_RETURN_F64 = 4,
    FOREVER_IR_SUB_F64 = 5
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

/* A print callback returns nonzero on success and zero on failure. */
typedef int (*ForeverIRPrintFn)(double value, void *context);

/*
 * Verify structural and register invariants.
 * Returns 1 for a valid program and 0 on failure. On failure, error (when
 * non-NULL) identifies the first invalid instruction. No program memory is
 * modified. A valid program has exactly one final RETURN_F64 instruction.
 */
int forever_ir_verify(const ForeverIRProgram *program, ForeverIRError *error);

/*
 * Execute verified IR v1.
 * Returns 1 on success and stores the returned number in result. Returns 0
 * on invalid input, verification/allocation failure, or print callback
 * failure. PRINT_F64 requires a non-NULL callback. The executor owns only
 * its temporary register array; it never modifies the program.
 */
/*
 * Compile the additive numeric-expression subset of Forever source into IR v1.
 * Grammar: expression := unary ("+" unary)*; unary := ("+" | "-")* primary;
 * primary := finite_number | "(" expression ")". Whitespace is ignored.
 * The caller owns instruction storage. On success out_program references it.
 */
int forever_ir_compile_additive_expression(const char *source,
                                             ForeverIRInstruction *storage,
                                             size_t capacity,
                                             ForeverIRProgram *out_program,
                                             ForeverIRError *error);

int forever_ir_execute(const ForeverIRProgram *program, ForeverIRPrintFn print_fn,
                       void *print_context, double *result, ForeverIRError *error);

#ifdef __cplusplus
}
#endif

#endif
