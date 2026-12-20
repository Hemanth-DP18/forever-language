#include "ir.h"

#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int fail(ForeverIRError *error, size_t index, const char *message) {
    if (error) {
        error->instruction_index = index;
        (void)snprintf(error->message, sizeof(error->message), "%s", message);
    }
    return 0;
}

static int valid_register(uint32_t reg, uint32_t count) {
    return reg < count;
}

int forever_ir_verify(const ForeverIRProgram *program, ForeverIRError *error) {
    unsigned char *defined;
    int returned = 0;

    if (error) {
        error->instruction_index = 0;
        error->message[0] = '\0';
    }
    if (!program) return fail(error, 0, "program is null");
    if (program->version != FOREVER_IR_VERSION)
        return fail(error, 0, "unsupported IR version");
    if (program->register_count == 0)
        return fail(error, 0, "register count must be greater than zero");
    if (!program->instructions || program->instruction_count == 0)
        return fail(error, 0, "program must contain instructions");

    defined = (unsigned char *)calloc(program->register_count, sizeof(*defined));
    if (!defined) return fail(error, 0, "out of memory verifying IR");

    for (size_t i = 0; i < program->instruction_count; i++) {
        const ForeverIRInstruction *ins = &program->instructions[i];
        if (returned) {
            free(defined);
            return fail(error, i, "instruction appears after return");
        }
        switch (ins->op) {
            case FOREVER_IR_CONST_F64:
                if (!valid_register(ins->dst, program->register_count)) {
                    free(defined);
                    return fail(error, i, "constant destination register is out of range");
                }
                if (defined[ins->dst]) {
                    free(defined);
                    return fail(error, i, "register is assigned more than once");
                }
                defined[ins->dst] = 1;
                break;
            case FOREVER_IR_ADD_F64:
            case FOREVER_IR_SUB_F64:
                if (!valid_register(ins->lhs, program->register_count) ||
                    !valid_register(ins->rhs, program->register_count)) {
                    free(defined);
                    return fail(error, i, "addition operand register is out of range");
                }
                if (!defined[ins->lhs] || !defined[ins->rhs]) {
                    free(defined);
                    return fail(error, i, "addition reads an undefined register");
                }
                if (!valid_register(ins->dst, program->register_count)) {
                    free(defined);
                    return fail(error, i, "addition destination register is out of range");
                }
                if (defined[ins->dst]) {
                    free(defined);
                    return fail(error, i, "register is assigned more than once");
                }
                defined[ins->dst] = 1;
                break;
            case FOREVER_IR_PRINT_F64:
                if (!valid_register(ins->lhs, program->register_count)) {
                    free(defined);
                    return fail(error, i, "print register is out of range");
                }
                if (!defined[ins->lhs]) {
                    free(defined);
                    return fail(error, i, "print reads an undefined register");
                }
                break;
            case FOREVER_IR_RETURN_F64:
                if (!valid_register(ins->lhs, program->register_count)) {
                    free(defined);
                    return fail(error, i, "return register is out of range");
                }
                if (!defined[ins->lhs]) {
                    free(defined);
                    return fail(error, i, "return reads an undefined register");
                }
                returned = 1;
                break;
            default:
                free(defined);
                return fail(error, i, "unknown IR opcode");
        }
    }
    free(defined);
    if (!returned)
        return fail(error, program->instruction_count, "program has no return instruction");
    return 1;
}

int forever_ir_execute(const ForeverIRProgram *program, ForeverIRPrintFn print_fn,
                       void *print_context, double *result, ForeverIRError *error) {
    double *registers;
    if (error) {
        error->instruction_index = 0;
        error->message[0] = '\0';
    }
    if (!result) return fail(error, 0, "result pointer is null");
    if (!forever_ir_verify(program, error)) return 0;

    for (size_t i = 0; i < program->instruction_count; i++) {
        if (program->instructions[i].op == FOREVER_IR_PRINT_F64 && !print_fn)
            return fail(error, i, "print callback is required");
    }

    registers = (double *)calloc(program->register_count, sizeof(*registers));
    if (!registers) return fail(error, 0, "out of memory executing IR");

    for (size_t i = 0; i < program->instruction_count; i++) {
        const ForeverIRInstruction *ins = &program->instructions[i];
        switch (ins->op) {
            case FOREVER_IR_CONST_F64:
                registers[ins->dst] = ins->immediate;
                break;
            case FOREVER_IR_ADD_F64:
            case FOREVER_IR_SUB_F64:
                registers[ins->dst] = ins->op == FOREVER_IR_ADD_F64 ?
                    registers[ins->lhs] + registers[ins->rhs] :
                    registers[ins->lhs] - registers[ins->rhs];
                break;
            case FOREVER_IR_PRINT_F64:
                if (!print_fn(registers[ins->lhs], print_context)) {
                    free(registers);
                    return fail(error, i, "print callback failed");
                }
                break;
            case FOREVER_IR_RETURN_F64:
                *result = registers[ins->lhs];
                free(registers);
                return 1;
            default:
                free(registers);
                return fail(error, i, "unknown IR opcode during execution");
        }
    }
    free(registers);
    return fail(error, program->instruction_count, "verified IR ended without return");
}
