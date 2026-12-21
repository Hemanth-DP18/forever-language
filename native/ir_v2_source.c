#include "ir_v2.h"
#include "ir.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int source_fail(ForeverIRV2Error *error, const char *message) {
    if (error) {
        error->block_index = 0;
        (void)snprintf(error->message, sizeof(error->message), "%s", message);
    }
    return 0;
}

static int map_opcode(ForeverIROp op, ForeverIRV2Opcode *mapped) {
    switch (op) {
        case FOREVER_IR_CONST_F64: *mapped = FOREVER_IR_V2_CONST_F64; return 1;
        case FOREVER_IR_CONST_BOOL: *mapped = FOREVER_IR_V2_CONST_BOOL; return 1;
        case FOREVER_IR_ADD_F64: *mapped = FOREVER_IR_V2_ADD_F64; return 1;
        case FOREVER_IR_SUB_F64: *mapped = FOREVER_IR_V2_SUB_F64; return 1;
        case FOREVER_IR_MUL_F64: *mapped = FOREVER_IR_V2_MUL_F64; return 1;
        case FOREVER_IR_DIV_F64: *mapped = FOREVER_IR_V2_DIV_F64; return 1;
        case FOREVER_IR_EQ_F64: *mapped = FOREVER_IR_V2_EQ_F64; return 1;
        case FOREVER_IR_NE_F64: *mapped = FOREVER_IR_V2_NE_F64; return 1;
        case FOREVER_IR_LT_F64: *mapped = FOREVER_IR_V2_LT_F64; return 1;
        case FOREVER_IR_LE_F64: *mapped = FOREVER_IR_V2_LE_F64; return 1;
        case FOREVER_IR_GT_F64: *mapped = FOREVER_IR_V2_GT_F64; return 1;
        case FOREVER_IR_GE_F64: *mapped = FOREVER_IR_V2_GE_F64; return 1;
        case FOREVER_IR_NOT_BOOL: *mapped = FOREVER_IR_V2_NOT_BOOL; return 1;
        case FOREVER_IR_AND_BOOL: *mapped = FOREVER_IR_V2_AND_BOOL; return 1;
        case FOREVER_IR_OR_BOOL: *mapped = FOREVER_IR_V2_OR_BOOL; return 1;
        default: return 0;
    }
}

int forever_ir_v2_compile_expression(const char *source,
                                     ForeverIRV2Instruction *storage,
                                     size_t capacity,
                                     ForeverIRV2Block *block,
                                     ForeverIRV2Program *out_program,
                                     ForeverIRV2Error *error) {
    ForeverIRInstruction *legacy = NULL;
    ForeverIRType *types = NULL;
    ForeverIRProgram numeric = {0};
    ForeverIRTypedProgram boolean = {0};
    ForeverIRError legacy_error = {0, ""};
    size_t instruction_count = 0;
    uint32_t value_count = 0;
    ForeverIRV2Terminator terminator;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (block) memset(block, 0, sizeof(*block));
    if (!source || !storage || capacity == 0 || !block || !out_program)
        return source_fail(error, "invalid IR v2 source compiler argument");
    if (capacity > SIZE_MAX / sizeof(*legacy) ||
        capacity > SIZE_MAX / sizeof(*types))
        return source_fail(error, "IR v2 source compiler capacity overflow");
    legacy = (ForeverIRInstruction *)calloc(capacity, sizeof(*legacy));
    types = (ForeverIRType *)calloc(capacity, sizeof(*types));
    if (!legacy || !types) {
        free(legacy); free(types);
        return source_fail(error, "out of memory compiling IR v2 expression");
    }

    if (forever_ir_compile_boolean_expression(source, legacy, capacity,
                                               types, capacity, &boolean,
                                               &legacy_error)) {
        instruction_count = boolean.program.instruction_count;
        value_count = boolean.program.register_count;
    } else if (forever_ir_compile_numeric_expression(source, legacy, capacity,
                                                      &numeric, &legacy_error)) {
        instruction_count = numeric.instruction_count;
        value_count = numeric.register_count;
    } else {
        if (error) {
            error->block_index = 0;
            (void)snprintf(error->message, sizeof(error->message),
                           "source byte %zu: %s",
                           legacy_error.instruction_index, legacy_error.message);
        }
        free(legacy); free(types);
        return 0;
    }

    if (instruction_count == 0) {
        free(legacy); free(types);
        return source_fail(error, "source expression produced no IR instructions");
    }
    ForeverIRInstruction final = legacy[instruction_count - 1];
    if (final.op == FOREVER_IR_RETURN_BOOL) {
        terminator = (ForeverIRV2Terminator){FOREVER_IR_V2_RETURN_BOOL,
                                             final.lhs, 0, 0};
    } else if (final.op == FOREVER_IR_RETURN_F64) {
        terminator = (ForeverIRV2Terminator){FOREVER_IR_V2_RETURN_F64,
                                             final.lhs, 0, 0};
    } else {
        free(legacy); free(types);
        return source_fail(error, "source expression compiler did not produce a return value");
    }

    for (size_t i = 0; i + 1 < instruction_count; ++i) {
        ForeverIRV2Opcode mapped;
        if (!map_opcode(legacy[i].op, &mapped)) {
            free(legacy); free(types);
            return source_fail(error, "source expression uses an opcode not supported by IR v2 lowering");
        }
        storage[i] = (ForeverIRV2Instruction){
            mapped, legacy[i].dst, legacy[i].lhs, legacy[i].rhs,
            legacy[i].immediate
        };
    }
    *block = (ForeverIRV2Block){
        0, NULL, 0, storage, instruction_count - 1, terminator
    };
    *out_program = (ForeverIRV2Program){
        FOREVER_IR_V2_VERSION, value_count, block, 1
    };
    free(legacy); free(types);
    return 1;
}
