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
    unsigned char *incoming = NULL;
    unsigned char *seen = NULL;
    unsigned char *defined = NULL;
    size_t n, r;
    int has_return = 0;
    if (error) { error->instruction_index = 0; error->message[0] = '\0'; }
    if (!program) return fail(error, 0, "program is null");
    if (program->version != FOREVER_IR_VERSION)
        return fail(error, 0, "unsupported IR version");
    if (program->register_count == 0)
        return fail(error, 0, "register count must be greater than zero");
    if (!program->instructions || program->instruction_count == 0)
        return fail(error, 0, "program must contain instructions");
    n = program->instruction_count;
    r = program->register_count;
    if ((uint64_t)r > (uint64_t)n)
        return fail(error, 0, "register count exceeds instruction count");
    if (n > SIZE_MAX / r)
        return fail(error, 0, "IR verification size overflow");
    incoming = (unsigned char *)calloc(n, r);
    seen = (unsigned char *)calloc(n, sizeof(*seen));
    defined = (unsigned char *)calloc(r, sizeof(*defined));
    if (!incoming || !seen || !defined) {
        free(incoming); free(seen); free(defined);
        return fail(error, 0, "out of memory verifying IR");
    }

    /* Validate instruction shapes and globally enforce single-assignment SSA registers. */
    for (size_t i = 0; i < n; i++) {
        const ForeverIRInstruction *ins = &program->instructions[i];
        uint32_t dst = ins->dst;
        int writes = 0;
        switch (ins->op) {
            case FOREVER_IR_BRANCH_FALSE_BOOL:
                if (!valid_register(ins->lhs, program->register_count)) goto bad_branch_reg;
                if (!isfinite(ins->immediate) || ins->immediate < 0.0 ||
                    floor(ins->immediate) != ins->immediate ||
                    ins->immediate <= (double)i || ins->immediate >= (double)n) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "conditional branch target must be a forward instruction index");
                }
                break;
            case FOREVER_IR_JUMP:
                if (!isfinite(ins->immediate) || ins->immediate < 0.0 ||
                    floor(ins->immediate) != ins->immediate ||
                    ins->immediate <= (double)i || ins->immediate >= (double)n) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "jump target must be a forward instruction index");
                }
                break;
            case FOREVER_IR_CONST_BOOL:
                if (ins->immediate != 0.0 && ins->immediate != 1.0) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "Boolean constant must be zero or one");
                }
                writes = 1; break;
            case FOREVER_IR_NOT_BOOL:
                if (!valid_register(ins->lhs, program->register_count)) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "Boolean NOT reads an invalid or undefined register");
                }
                writes = 1; break;
            case FOREVER_IR_CONST_F64:
                if (!isfinite(ins->immediate)) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "constant immediate must be finite");
                }
                writes = 1; break;
            case FOREVER_IR_ADD_F64: case FOREVER_IR_SUB_F64:
            case FOREVER_IR_MUL_F64: case FOREVER_IR_DIV_F64:
            case FOREVER_IR_EQ_F64: case FOREVER_IR_NE_F64:
            case FOREVER_IR_LT_F64: case FOREVER_IR_LE_F64:
            case FOREVER_IR_GT_F64: case FOREVER_IR_GE_F64:
            case FOREVER_IR_AND_BOOL: case FOREVER_IR_OR_BOOL:
                if (!valid_register(ins->lhs, program->register_count) ||
                    !valid_register(ins->rhs, program->register_count)) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "operand register is out of range");
                }
                writes = 1; break;
            case FOREVER_IR_PRINT_F64: case FOREVER_IR_PRINT_BOOL:
            case FOREVER_IR_RETURN_F64: case FOREVER_IR_RETURN_BOOL:
                if (!valid_register(ins->lhs, program->register_count)) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "effect register is out of range");
                }
                if (ins->op == FOREVER_IR_RETURN_F64 || ins->op == FOREVER_IR_RETURN_BOOL)
                    has_return = 1;
                break;
            default:
                free(incoming); free(seen); free(defined);
                return fail(error, i, "unknown IR opcode");
        }
        if (writes) {
            if (!valid_register(dst, program->register_count)) {
                free(incoming); free(seen); free(defined);
                return fail(error, i, "destination register is out of range");
            }
            if (defined[dst]) {
                free(incoming); free(seen); free(defined);
                return fail(error, i, "register is assigned more than once");
            }
            defined[dst] = 1;
        }
        continue;
bad_branch_reg:
        free(incoming); free(seen); free(defined);
        return fail(error, i, "conditional branch reads an invalid or undefined register");
    }
    if (!has_return) {
        free(incoming); free(seen); free(defined);
        return fail(error, n, "program has no return instruction");
    }

    /* Forward-only CFG permits one ordered data-flow pass. At joins, a register
       is definitely initialized only when every incoming path defines it. */
    seen[0] = 1;
    for (size_t i = 0; i < n; i++) {
        const ForeverIRInstruction *ins = &program->instructions[i];
        unsigned char *state = incoming + i * r;
        size_t successors[2], successor_count = 0;
        if (!seen[i]) {
            int follows_return = i > 0 &&
                (program->instructions[i - 1].op == FOREVER_IR_RETURN_F64 ||
                 program->instructions[i - 1].op == FOREVER_IR_RETURN_BOOL);
            free(incoming); free(seen); free(defined);
            return fail(error, i, follows_return ?
                        "instruction appears after return" : "unreachable instruction");
        }
        switch (ins->op) {
            case FOREVER_IR_BRANCH_FALSE_BOOL:
                if (!state[ins->lhs]) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "conditional branch reads an invalid or undefined register");
                }
                successors[successor_count++] = i + 1;
                successors[successor_count++] = (size_t)ins->immediate;
                break;
            case FOREVER_IR_JUMP:
                successors[successor_count++] = (size_t)ins->immediate;
                break;
            case FOREVER_IR_NOT_BOOL:
                if (!state[ins->lhs]) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "Boolean NOT reads an invalid or undefined register");
                }
                state[ins->dst] = 1;
                successors[successor_count++] = i + 1;
                break;
            case FOREVER_IR_CONST_BOOL: case FOREVER_IR_CONST_F64:
                state[ins->dst] = 1;
                successors[successor_count++] = i + 1;
                break;
            case FOREVER_IR_ADD_F64: case FOREVER_IR_SUB_F64:
            case FOREVER_IR_MUL_F64: case FOREVER_IR_DIV_F64:
            case FOREVER_IR_EQ_F64: case FOREVER_IR_NE_F64:
            case FOREVER_IR_LT_F64: case FOREVER_IR_LE_F64:
            case FOREVER_IR_GT_F64: case FOREVER_IR_GE_F64:
            case FOREVER_IR_AND_BOOL: case FOREVER_IR_OR_BOOL:
                if (!state[ins->lhs] || !state[ins->rhs]) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, "arithmetic reads an undefined register");
                }
                state[ins->dst] = 1;
                successors[successor_count++] = i + 1;
                break;
            case FOREVER_IR_PRINT_F64: case FOREVER_IR_PRINT_BOOL:
            case FOREVER_IR_RETURN_F64: case FOREVER_IR_RETURN_BOOL:
                if (!state[ins->lhs]) {
                    free(incoming); free(seen); free(defined);
                    return fail(error, i, ins->op == FOREVER_IR_PRINT_F64 ||
                           ins->op == FOREVER_IR_PRINT_BOOL ?
                           "print reads an undefined register" : "return reads an undefined register");
                }
                if (ins->op == FOREVER_IR_RETURN_F64 || ins->op == FOREVER_IR_RETURN_BOOL)
                    break;
                successors[successor_count++] = i + 1;
                break;
            default: break;
        }
        for (size_t s = 0; s < successor_count; s++) {
            size_t target = successors[s];
            if (target >= n) {
                free(incoming); free(seen); free(defined);
                return fail(error, i, "control flow can fall through without return");
            }
            unsigned char *next = incoming + target * r;
            if (!seen[target]) {
                memcpy(next, state, r);
                seen[target] = 1;
            } else {
                for (size_t reg = 0; reg < r; reg++) next[reg] &= state[reg];
            }
        }
    }
    free(incoming); free(seen); free(defined);
    return 1;
}
int forever_ir_verify_typed(const ForeverIRTypedProgram *typed,
                            ForeverIRError *error) {
    const ForeverIRProgram *program;
    if (error) {
        error->instruction_index = 0;
        error->message[0] = '\0';
    }
    if (!typed) return fail(error, 0, "typed program is null");
    program = &typed->program;
    if (!forever_ir_verify(program, error)) return 0;
    if (!typed->register_types)
        return fail(error, 0, "register type table is null");
    if (typed->type_count != (size_t)program->register_count)
        return fail(error, 0, "register type count does not match register count");

    for (size_t i = 0; i < typed->type_count; i++) {
        if (typed->register_types[i] != FOREVER_IR_TYPE_F64 &&
            typed->register_types[i] != FOREVER_IR_TYPE_BOOL)
            return fail(error, i, "unknown register type");
    }

    for (size_t i = 0; i < program->instruction_count; i++) {
        const ForeverIRInstruction *ins = &program->instructions[i];
        switch (ins->op) {
            case FOREVER_IR_BRANCH_FALSE_BOOL:
                if (typed->register_types[ins->lhs] != FOREVER_IR_TYPE_BOOL)
                    return fail(error, i, "conditional branch requires a BOOL condition");
                break;
            case FOREVER_IR_JUMP:
                break;
            case FOREVER_IR_NOT_BOOL:
                if (typed->register_types[ins->dst] != FOREVER_IR_TYPE_BOOL || typed->register_types[ins->lhs] != FOREVER_IR_TYPE_BOOL) return fail(error, i, "Boolean NOT requires BOOL destination and operand");
                break;
            case FOREVER_IR_AND_BOOL: case FOREVER_IR_OR_BOOL:
                if (typed->register_types[ins->dst] != FOREVER_IR_TYPE_BOOL || typed->register_types[ins->lhs] != FOREVER_IR_TYPE_BOOL || typed->register_types[ins->rhs] != FOREVER_IR_TYPE_BOOL) return fail(error, i, "Boolean logic requires BOOL destination and operands");
                break;
            case FOREVER_IR_CONST_F64:
                if (typed->register_types[ins->dst] != FOREVER_IR_TYPE_F64) return fail(error, i, "F64 constant destination must have F64 type");
                break;
            case FOREVER_IR_CONST_BOOL:
                if (typed->register_types[ins->dst] != FOREVER_IR_TYPE_BOOL) return fail(error, i, "Boolean constant destination must have BOOL type");
                break;
            case FOREVER_IR_ADD_F64: case FOREVER_IR_SUB_F64: case FOREVER_IR_MUL_F64: case FOREVER_IR_DIV_F64:
                if (typed->register_types[ins->dst] != FOREVER_IR_TYPE_F64 || typed->register_types[ins->lhs] != FOREVER_IR_TYPE_F64 || typed->register_types[ins->rhs] != FOREVER_IR_TYPE_F64)
                    return fail(error, i, "arithmetic requires F64 destination and operands");
                break;
            case FOREVER_IR_EQ_F64: case FOREVER_IR_NE_F64: case FOREVER_IR_LT_F64: case FOREVER_IR_LE_F64: case FOREVER_IR_GT_F64: case FOREVER_IR_GE_F64:
                if (typed->register_types[ins->dst] != FOREVER_IR_TYPE_BOOL || typed->register_types[ins->lhs] != FOREVER_IR_TYPE_F64 || typed->register_types[ins->rhs] != FOREVER_IR_TYPE_F64)
                    return fail(error, i, "comparison requires BOOL destination and F64 operands");
                break;
            case FOREVER_IR_PRINT_F64: case FOREVER_IR_RETURN_F64:
                if (typed->register_types[ins->lhs] != FOREVER_IR_TYPE_F64) return fail(error, i, "numeric effect requires F64 operand");
                break;
            case FOREVER_IR_PRINT_BOOL: case FOREVER_IR_RETURN_BOOL:
                if (typed->register_types[ins->lhs] != FOREVER_IR_TYPE_BOOL) return fail(error, i, "Boolean effect requires BOOL operand");
                break;
            default: return fail(error, i, "unknown opcode in typed verification");
        }
    }
    return 1;
}

int forever_ir_execute_typed(const ForeverIRTypedProgram *typed,
                             ForeverIRPrintValueFn print_fn, void *print_context,
                             ForeverIRValue *result, ForeverIRError *error) {
    ForeverIRValue *registers;
    const ForeverIRProgram *program;
    if (error) { error->instruction_index = 0; error->message[0] = '\0'; }
    if (!result) return fail(error, 0, "typed result pointer is null");
    if (!forever_ir_verify_typed(typed, error)) return 0;
    program = &typed->program;
    for (size_t i = 0; i < program->instruction_count; i++)
        if ((program->instructions[i].op == FOREVER_IR_PRINT_F64 || program->instructions[i].op == FOREVER_IR_PRINT_BOOL) && !print_fn)
            return fail(error, i, "typed print callback is required");
    registers = (ForeverIRValue *)calloc(program->register_count, sizeof(*registers));
    if (!registers) return fail(error, 0, "out of memory executing typed IR");
    for (size_t i = 0; i < program->instruction_count;) {
        const ForeverIRInstruction *ins = &program->instructions[i];
        double left, right;
        switch (ins->op) {
            case FOREVER_IR_BRANCH_FALSE_BOOL:
                i = registers[ins->lhs].as.boolean ? i + 1 : (size_t)ins->immediate;
                break;
            case FOREVER_IR_JUMP:
                i = (size_t)ins->immediate;
                break;
            case FOREVER_IR_NOT_BOOL: registers[ins->dst].type=FOREVER_IR_TYPE_BOOL; registers[ins->dst].as.boolean=!registers[ins->lhs].as.boolean; break;
            case FOREVER_IR_AND_BOOL: case FOREVER_IR_OR_BOOL:
                registers[ins->dst].type=FOREVER_IR_TYPE_BOOL;
                registers[ins->dst].as.boolean=(ins->op==FOREVER_IR_AND_BOOL) ? (registers[ins->lhs].as.boolean && registers[ins->rhs].as.boolean) : (registers[ins->lhs].as.boolean || registers[ins->rhs].as.boolean);
                break;
            case FOREVER_IR_CONST_F64: registers[ins->dst].type=FOREVER_IR_TYPE_F64; registers[ins->dst].as.f64=ins->immediate; break;
            case FOREVER_IR_CONST_BOOL: registers[ins->dst].type=FOREVER_IR_TYPE_BOOL; registers[ins->dst].as.boolean=(ins->immediate != 0.0); break;
            case FOREVER_IR_ADD_F64: case FOREVER_IR_SUB_F64: case FOREVER_IR_MUL_F64: case FOREVER_IR_DIV_F64:
                left=registers[ins->lhs].as.f64; right=registers[ins->rhs].as.f64;
                if (ins->op==FOREVER_IR_DIV_F64 && right==0.0) { free(registers); return fail(error,i,"division by zero"); }
                if (ins->op==FOREVER_IR_ADD_F64) left+=right; else if (ins->op==FOREVER_IR_SUB_F64) left-=right; else if (ins->op==FOREVER_IR_MUL_F64) left*=right; else left/=right;
                if (!isfinite(left)) { free(registers); return fail(error,i,"arithmetic result is not finite"); }
                registers[ins->dst].type=FOREVER_IR_TYPE_F64; registers[ins->dst].as.f64=left; break;
            case FOREVER_IR_EQ_F64: case FOREVER_IR_NE_F64: case FOREVER_IR_LT_F64: case FOREVER_IR_LE_F64: case FOREVER_IR_GT_F64: case FOREVER_IR_GE_F64:
                left=registers[ins->lhs].as.f64; right=registers[ins->rhs].as.f64;
                registers[ins->dst].type=FOREVER_IR_TYPE_BOOL;
                if(ins->op==FOREVER_IR_EQ_F64) registers[ins->dst].as.boolean=left==right;
                else if(ins->op==FOREVER_IR_NE_F64) registers[ins->dst].as.boolean=left!=right;
                else if(ins->op==FOREVER_IR_LT_F64) registers[ins->dst].as.boolean=left<right;
                else if(ins->op==FOREVER_IR_LE_F64) registers[ins->dst].as.boolean=left<=right;
                else if(ins->op==FOREVER_IR_GT_F64) registers[ins->dst].as.boolean=left>right;
                else registers[ins->dst].as.boolean=left>=right;
                break;
            case FOREVER_IR_PRINT_F64: case FOREVER_IR_PRINT_BOOL:
                if(!print_fn(&registers[ins->lhs],print_context)){free(registers);return fail(error,i,"typed print callback failed");} break;
            case FOREVER_IR_RETURN_F64: case FOREVER_IR_RETURN_BOOL:
                *result=registers[ins->lhs]; free(registers); return 1;
            default: free(registers); return fail(error,i,"unsupported opcode in typed executor");
        }
        if (ins->op != FOREVER_IR_BRANCH_FALSE_BOOL && ins->op != FOREVER_IR_JUMP) i++;
    }
    free(registers); return fail(error,program->instruction_count,"verified typed IR ended without return");
}

typedef struct {
    char name[64];
    uint32_t reg;
    int mutable_binding;
} IRVariable;

typedef struct {
    const char *source;
    size_t position;
    ForeverIRInstruction *storage;
    size_t capacity;
    size_t count;
    uint32_t registers;
    size_t nesting_depth;
    int statement_mode;
    ForeverIRError *error;
    IRVariable variables[64];
    size_t variable_count;
} IRCompiler;

static void compiler_skip_space(IRCompiler *p) {
    while (p->source[p->position] == ' ' || p->source[p->position] == '\t' ||
           p->source[p->position] == '\r' ||
           (!p->statement_mode && p->source[p->position] == '\n'))
        p->position++;
}

static void compiler_skip_statement_separators(IRCompiler *p) {
    for (;;) {
        compiler_skip_space(p);
        if (p->source[p->position] == ';' || p->source[p->position] == '\n') {
            p->position++;
            continue;
        }
        if (p->source[p->position] == '#' ||
            (p->source[p->position] == '/' && p->source[p->position + 1] == '/')) {
            while (p->source[p->position] != '\0' &&
                   p->source[p->position] != '\n')
                p->position++;
            continue;
        }
        break;
    }
}

static int compiler_finish_statement(IRCompiler *p, const char *message) {
    compiler_skip_space(p);
    if (p->source[p->position] == ';' || p->source[p->position] == '\n') {
        p->position++;
        return 1;
    }
    if (p->source[p->position] == '#' ||
        (p->source[p->position] == '/' && p->source[p->position + 1] == '/')) {
        while (p->source[p->position] != '\0' &&
               p->source[p->position] != '\n')
            p->position++;
        if (p->source[p->position] == '\n') p->position++;
        return 1;
    }
    if (p->source[p->position] == '\0') return 1;
    return fail(p->error, p->position, message);
}
static int compiler_fail(IRCompiler *p, const char *message) { return fail(p->error, p->position, message); }
static int compiler_emit(IRCompiler *p, ForeverIROp op, uint32_t lhs, uint32_t rhs, double immediate, uint32_t *dst) {
    if (p->count >= p->capacity) return compiler_fail(p, "IR instruction buffer is too small");
    if (p->registers == UINT32_MAX) return compiler_fail(p, "IR register limit exceeded");
    *dst = p->registers++;
    p->storage[p->count++] = (ForeverIRInstruction){op, *dst, lhs, rhs, immediate};
    return 1;
}
static int compiler_expression(IRCompiler *p, uint32_t *result);
static int compiler_identifier_start(char ch) {
    return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || ch == '_';
}
static int compiler_identifier_part(char ch) {
    return compiler_identifier_start(ch) || (ch >= '0' && ch <= '9');
}
static int compiler_read_identifier(IRCompiler *p, char *name, size_t capacity) {
    size_t start = p->position, length;
    if (!compiler_identifier_start(p->source[p->position])) return 0;
    while (compiler_identifier_part(p->source[p->position])) p->position++;
    length = p->position - start;
    if (length >= capacity) return compiler_fail(p, "identifier is too long");
    memcpy(name, p->source + start, length);
    name[length] = '\0';
    return 1;
}
static int compiler_find_variable_index(IRCompiler *p, const char *name) {
    for (size_t i = 0; i < p->variable_count; i++)
        if (strcmp(p->variables[i].name, name) == 0) return (int)i;
    return -1;
}
static int compiler_find_variable(IRCompiler *p, const char *name, uint32_t *reg) {
    int index = compiler_find_variable_index(p, name);
    if (index < 0) return 0;
    *reg = p->variables[index].reg;
    return 1;
}
static int compiler_term(IRCompiler *p, uint32_t *result);
static int compiler_primary(IRCompiler *p, uint32_t *result) {
    compiler_skip_space(p);
    if (p->source[p->position] == '(') {
        if (p->nesting_depth >= 256)
            return compiler_fail(p, "numeric expression nesting limit exceeded");
        p->nesting_depth++;
        p->position++;
        if (!compiler_expression(p, result)) return 0;
        compiler_skip_space(p);
        if (p->source[p->position] != ')')
            return compiler_fail(p, "expected ')' in numeric expression");
        p->position++;
        p->nesting_depth--;
        return 1;
    }
    if (compiler_identifier_start(p->source[p->position])) {
        char name[64];
        if (!compiler_read_identifier(p, name, sizeof(name))) return 0;
        if (!compiler_find_variable(p, name, result))
            return compiler_fail(p, "unknown or not-yet-declared variable");
        return 1;
    }
    errno = 0;
    char *end = NULL;
    double value = strtod(p->source + p->position, &end);
    if (end == p->source + p->position) return compiler_fail(p, "expected a numeric literal");
    if (errno == ERANGE || !isfinite(value)) return compiler_fail(p, "numeric literal is out of range");
    p->position = (size_t)(end - p->source);
    return compiler_emit(p, FOREVER_IR_CONST_F64, 0, 0, value, result);
}
static int compiler_unary(IRCompiler *p, uint32_t *result) {
    int negative = 0;
    compiler_skip_space(p);
    while (p->source[p->position] == '+' || p->source[p->position] == '-') {
        if (p->source[p->position] == '-') negative = !negative;
        p->position++;
        compiler_skip_space(p);
    }
    if (!compiler_primary(p, result)) return 0;
    if (negative) {
        uint32_t zero = 0, negated = 0;
        if (!compiler_emit(p, FOREVER_IR_CONST_F64, 0, 0, 0.0, &zero)) return 0;
        if (!compiler_emit(p, FOREVER_IR_SUB_F64, zero, *result, 0.0, &negated)) return 0;
        *result = negated;
    }
    return 1;
}
static int compiler_term(IRCompiler *p, uint32_t *result) {
    if (!compiler_unary(p, result)) return 0;
    for (;;) {
        compiler_skip_space(p);
        char op = p->source[p->position];
        if (op != '*' && op != '/') return 1;
        p->position++;
        uint32_t rhs = 0, combined = 0;
        if (!compiler_unary(p, &rhs)) return 0;
        ForeverIROp ir_op = op == '*' ? FOREVER_IR_MUL_F64 : FOREVER_IR_DIV_F64;
        if (!compiler_emit(p, ir_op, *result, rhs, 0.0, &combined)) return 0;
        *result = combined;
    }
}
static int compiler_expression(IRCompiler *p, uint32_t *result) {
    if (!compiler_term(p, result)) return 0;
    for (;;) {
        compiler_skip_space(p);
        char op = p->source[p->position];
        if (op != '+' && op != '-') return 1;
        p->position++;
        uint32_t rhs = 0, combined = 0;
        if (!compiler_term(p, &rhs)) return 0;
        ForeverIROp ir_op = op == '+' ? FOREVER_IR_ADD_F64 : FOREVER_IR_SUB_F64;
        if (!compiler_emit(p, ir_op, *result, rhs, 0.0, &combined)) return 0;
        *result = combined;
    }
}
static int compile_numeric_expression_mode(const char *source,
                                             ForeverIRInstruction *storage,
                                             size_t capacity,
                                             ForeverIRProgram *out_program,
                                             ForeverIRError *error,
                                             int print_result) {
    if (error) { error->instruction_index = 0; error->message[0] = '\0'; }
    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (!source || !storage || capacity == 0 || !out_program)
        return fail(error, 0, "invalid compiler argument");
    IRCompiler compiler = {0};
    compiler.source = source;
    compiler.storage = storage;
    compiler.capacity = capacity;
    compiler.error = error;
    uint32_t result = 0;
    if (!compiler_expression(&compiler, &result)) return 0;
    compiler_skip_space(&compiler);
    if (source[compiler.position] != '\0')
        return compiler_fail(&compiler, "unexpected token in numeric expression");
    if (print_result) {
        if (compiler.count >= compiler.capacity)
            return compiler_fail(&compiler, "IR instruction buffer is too small");
        storage[compiler.count++] =
            (ForeverIRInstruction){FOREVER_IR_PRINT_F64, 0, result, 0, 0.0};
    }
    if (compiler.count >= compiler.capacity)
        return compiler_fail(&compiler, "IR instruction buffer is too small");
    storage[compiler.count++] =
        (ForeverIRInstruction){FOREVER_IR_RETURN_F64, 0, result, 0, 0.0};
    out_program->version = FOREVER_IR_VERSION;
    out_program->register_count = compiler.registers;
    out_program->instructions = storage;
    out_program->instruction_count = compiler.count;
    return 1;
}


static int compiler_match_keyword(IRCompiler *p, const char *keyword) {
    size_t length = strlen(keyword);
    if (strncmp(p->source + p->position, keyword, length) != 0) return 0;
    if (compiler_identifier_part(p->source[p->position + length])) return 0;
    p->position += length;
    return 1;
}

int forever_ir_compile_program(const char *source,
                               ForeverIRInstruction *storage,
                               size_t capacity,
                               ForeverIRProgram *out_program,
                               ForeverIRError *error) {
    IRCompiler p = {0};
    uint32_t last_value = 0;
    int have_value = 0;
    if (error) { error->instruction_index = 0; error->message[0] = '\0'; }
    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (!source || !storage || capacity == 0 || !out_program)
        return fail(error, 0, "invalid compiler argument");
    p.source = source;
    p.storage = storage;
    p.capacity = capacity;
    p.error = error;
    p.statement_mode = 1;
    for (;;) {
        char name[64];
        uint32_t value = 0;
        compiler_skip_statement_separators(&p);
        if (p.source[p.position] == '\0') break;
        int mutable_binding = 0;
        if (compiler_match_keyword(&p, "let") ||
            (mutable_binding = compiler_match_keyword(&p, "var"))) {
            if (p.variable_count >= 64)
                return compiler_fail(&p, "program variable limit exceeded");
            compiler_skip_space(&p);
            if (!compiler_read_identifier(&p, name, sizeof(name)))
                return compiler_fail(&p, "expected variable name after declaration");
            if (compiler_find_variable_index(&p, name) >= 0)
                return compiler_fail(&p, "duplicate variable declaration");
            compiler_skip_space(&p);
            if (p.source[p.position] != '=')
                return compiler_fail(&p, "expected '=' after variable name");
            p.position++;
            if (!compiler_expression(&p, &value)) return 0;
            if (!compiler_finish_statement(&p,
                    "expected statement separator after variable declaration"))
                return 0;
            (void)snprintf(p.variables[p.variable_count].name,
                           sizeof(p.variables[p.variable_count].name), "%s", name);
            p.variables[p.variable_count].reg = value;
            p.variables[p.variable_count].mutable_binding = mutable_binding;
            p.variable_count++;
            last_value = value;
            have_value = 1;
        } else if (compiler_match_keyword(&p, "print")) {
            if (!compiler_expression(&p, &value)) return 0;
            if (!compiler_finish_statement(&p,
                    "expected statement separator after print statement"))
                return 0;
            if (p.count >= p.capacity)
                return compiler_fail(&p, "IR instruction buffer is too small");
            p.storage[p.count++] = (ForeverIRInstruction){FOREVER_IR_PRINT_F64, 0, value, 0, 0.0};
            last_value = value;
            have_value = 1;
        } else if (compiler_identifier_start(p.source[p.position])) {
            int variable_index;
            if (!compiler_read_identifier(&p, name, sizeof(name))) return 0;
            variable_index = compiler_find_variable_index(&p, name);
            if (variable_index < 0)
                return compiler_fail(&p, "assignment to unknown variable");
            if (!p.variables[variable_index].mutable_binding)
                return compiler_fail(&p, "cannot assign to immutable let variable");
            compiler_skip_space(&p);
            if (p.source[p.position] != '=')
                return compiler_fail(&p, "expected '=' in assignment statement");
            p.position++;
            if (!compiler_expression(&p, &value)) return 0;
            if (!compiler_finish_statement(&p,
                    "expected statement separator after assignment"))
                return 0;
            p.variables[variable_index].reg = value;
            last_value = value;
            have_value = 1;
        } else {
            return compiler_fail(&p, "expected let, var, assignment or print statement");
        }
    }
    if (!have_value) return compiler_fail(&p, "program must contain at least one statement");
    if (p.count >= p.capacity)
        return compiler_fail(&p, "IR instruction buffer is too small");
    p.storage[p.count++] = (ForeverIRInstruction){FOREVER_IR_RETURN_F64, 0, last_value, 0, 0.0};
    out_program->version = FOREVER_IR_VERSION;
    out_program->register_count = p.registers;
    out_program->instructions = storage;
    out_program->instruction_count = p.count;
    return 1;
}


typedef struct {
    char name[64];
    uint32_t reg;
    int mutable_binding;
    size_t scope_depth;
} IRBooleanVariable;

typedef struct {
    const char *source;
    size_t position;
    size_t depth;
    size_t block_depth;
    ForeverIRInstruction *storage;
    size_t capacity;
    size_t count;
    uint32_t registers;
    ForeverIRError *error;
    ForeverIRType *types;
    size_t type_capacity;
    IRBooleanVariable variables[64];
    size_t variable_count;
    int statement_mode;
} IRBooleanCompiler;

static void boolean_skip_space(IRBooleanCompiler *p) {
    while (p->source[p->position] == ' ' || p->source[p->position] == '\t' ||
           p->source[p->position] == '\r' ||
           (!p->statement_mode && p->source[p->position] == '\n'))
        p->position++;
}
static int boolean_emit(IRBooleanCompiler *p, ForeverIROp op, uint32_t lhs,
                        uint32_t rhs, double immediate, uint32_t *dst) {
    if (p->count >= p->capacity)
        return fail(p->error, p->position, "IR instruction buffer is too small");
    if (p->registers == UINT32_MAX)
        return fail(p->error, p->position, "IR register limit exceeded");
    if ((size_t)p->registers >= p->type_capacity)
        return fail(p->error, p->position, "Boolean register type buffer is too small");
    *dst = p->registers++;
    p->storage[p->count++] = (ForeverIRInstruction){op, *dst, lhs, rhs, immediate};
    p->types[*dst] = FOREVER_IR_TYPE_BOOL;
    return 1;
}
static int boolean_match(IRBooleanCompiler *p, const char *token) {
    size_t n = strlen(token);
    boolean_skip_space(p);
    if (strncmp(p->source + p->position, token, n) != 0) return 0;
    p->position += n;
    return 1;
}
static int boolean_keyword(IRBooleanCompiler *p, const char *word) {
    size_t n = strlen(word);
    boolean_skip_space(p);
    if (strncmp(p->source + p->position, word, n) != 0) return 0;
    char next = p->source[p->position + n];
    if ((next >= 'a' && next <= 'z') || (next >= 'A' && next <= 'Z') ||
        (next >= '0' && next <= '9') || next == '_') return 0;
    p->position += n;
    return 1;
}
static int boolean_or(IRBooleanCompiler *p, uint32_t *result);

static int boolean_numeric_comparison(IRBooleanCompiler *p, uint32_t *result) {
    IRCompiler numeric = {0};
    uint32_t left = 0, right = 0, compared = 0;
    ForeverIROp op;
    size_t start = p->position;
    numeric.source = p->source;
    numeric.position = start;
    numeric.storage = p->storage + p->count;
    numeric.capacity = p->capacity - p->count;
    numeric.registers = p->registers;
    numeric.error = p->error;
    numeric.statement_mode = 1;
    if (!compiler_expression(&numeric, &left)) {
        if (p->error) p->error->instruction_index = start;
        return 0;
    }
    for (uint32_t i = p->registers; i < numeric.registers; i++) {
        if ((size_t)i >= p->type_capacity)
            return fail(p->error, p->position, "Boolean register type buffer is too small");
        p->types[i] = FOREVER_IR_TYPE_F64;
    }
    p->position = numeric.position;
    p->count += numeric.count;
    p->registers = numeric.registers;
    boolean_skip_space(p);
    if (strncmp(p->source + p->position, "==", 2) == 0) op = FOREVER_IR_EQ_F64;
    else if (strncmp(p->source + p->position, "!=", 2) == 0) op = FOREVER_IR_NE_F64;
    else if (strncmp(p->source + p->position, "<=", 2) == 0) op = FOREVER_IR_LE_F64;
    else if (strncmp(p->source + p->position, ">=", 2) == 0) op = FOREVER_IR_GE_F64;
    else if (p->source[p->position] == '<') op = FOREVER_IR_LT_F64;
    else if (p->source[p->position] == '>') op = FOREVER_IR_GT_F64;
    else return fail(p->error, p->position, "numeric expression in Boolean source requires a comparison operator");
    p->position += (op == FOREVER_IR_LT_F64 || op == FOREVER_IR_GT_F64) ? 1 : 2;
    numeric.position = p->position;
    numeric.storage = p->storage + p->count;
    numeric.capacity = p->capacity - p->count;
    numeric.count = 0;
    numeric.registers = p->registers;
    uint32_t rhs_first_register = p->registers;
    if (!compiler_expression(&numeric, &right)) return 0;
    for (uint32_t i = rhs_first_register; i < numeric.registers; i++) {
        if ((size_t)i >= p->type_capacity)
            return fail(p->error, p->position, "Boolean register type buffer is too small");
        p->types[i] = FOREVER_IR_TYPE_F64;
    }
    p->position = numeric.position;
    p->count += numeric.count;
    p->registers = numeric.registers;
    return boolean_emit(p, op, left, right, 0.0, &compared) ? (*result = compared, 1) : 0;
}

static int boolean_parenthesized_numeric_comparison(const IRBooleanCompiler *p) {
    size_t i = p->position;
    size_t depth = 0;
    if (p->source[i] != '(') return 0;
    do {
        if (p->source[i] == '(') depth++;
        else if (p->source[i] == ')') {
            if (depth == 0) return 0;
            depth--;
        }
        if (p->source[i] == '\0') return 0;
        i++;
    } while (depth != 0);
    while (p->source[i] == ' ' || p->source[i] == '\t' ||
           p->source[i] == '\r' || p->source[i] == '\n') i++;
    return strncmp(p->source + i, "==", 2) == 0 ||
           strncmp(p->source + i, "!=", 2) == 0 ||
           strncmp(p->source + i, "<=", 2) == 0 ||
           strncmp(p->source + i, ">=", 2) == 0 ||
           p->source[i] == '<' || p->source[i] == '>';
}

static int boolean_primary(IRBooleanCompiler *p, uint32_t *result) {
    boolean_skip_space(p);
    if (p->source[p->position] == '(' &&
        boolean_parenthesized_numeric_comparison(p))
        return boolean_numeric_comparison(p, result);
    if (p->source[p->position] == '(') {
        if (p->depth >= 256)
            return fail(p->error, p->position, "Boolean expression nesting limit exceeded");
        p->depth++;
        p->position++;
        if (!boolean_or(p, result)) return 0;
        boolean_skip_space(p);
        if (p->source[p->position] != ')')
            return fail(p->error, p->position, "expected ')' in Boolean expression");
        p->position++;
        p->depth--;
        return 1;
    }
    if (boolean_keyword(p, "true"))
        return boolean_emit(p, FOREVER_IR_CONST_BOOL, 0, 0, 1.0, result);
    if (boolean_keyword(p, "false"))
        return boolean_emit(p, FOREVER_IR_CONST_BOOL, 0, 0, 0.0, result);
    if (compiler_identifier_start(p->source[p->position])) {
        char name[64];
        size_t start = p->position, length;
        while (compiler_identifier_part(p->source[p->position])) p->position++;
        length = p->position - start;
        if (length >= sizeof(name))
            return fail(p->error, start, "identifier is too long");
        memcpy(name, p->source + start, length);
        name[length] = '\0';
        for (size_t i = p->variable_count; i > 0; i--) {
            if (strcmp(p->variables[i - 1].name, name) == 0) {
                *result = p->variables[i - 1].reg;
                return 1;
            }
        }
        return fail(p->error, p->position, "unknown or not-yet-declared Boolean variable");
    }
    if ((p->source[p->position] >= '0' && p->source[p->position] <= '9') ||
        p->source[p->position] == '.' || p->source[p->position] == '+' ||
        p->source[p->position] == '-')
        return boolean_numeric_comparison(p, result);
    return fail(p->error, p->position, "expected Boolean literal, numeric comparison or '(' in Boolean expression");
}
static int boolean_unary(IRBooleanCompiler *p, uint32_t *result) {
    boolean_skip_space(p);
    if (boolean_match(p, "!")) {
        uint32_t operand = 0;
        if (!boolean_unary(p, &operand)) return 0;
        return boolean_emit(p, FOREVER_IR_NOT_BOOL, operand, 0, 0.0, result);
    }
    return boolean_primary(p, result);
}
static int boolean_and(IRBooleanCompiler *p, uint32_t *result) {
    if (!boolean_unary(p, result)) return 0;
    for (;;) {
        uint32_t rhs = 0, combined = 0;
        boolean_skip_space(p);
        if (p->source[p->position] != '&' || p->source[p->position + 1] != '&') return 1;
        p->position += 2;
        if (!boolean_unary(p, &rhs) ||
            !boolean_emit(p, FOREVER_IR_AND_BOOL, *result, rhs, 0.0, &combined)) return 0;
        *result = combined;
    }
}
static int boolean_or(IRBooleanCompiler *p, uint32_t *result) {
    if (!boolean_and(p, result)) return 0;
    for (;;) {
        uint32_t rhs = 0, combined = 0;
        boolean_skip_space(p);
        if (p->source[p->position] != '|' || p->source[p->position + 1] != '|') return 1;
        p->position += 2;
        if (!boolean_and(p, &rhs) ||
            !boolean_emit(p, FOREVER_IR_OR_BOOL, *result, rhs, 0.0, &combined)) return 0;
        *result = combined;
    }
}

static void boolean_skip_statement_separators(IRBooleanCompiler *p) {
    for (;;) {
        boolean_skip_space(p);
        if (p->source[p->position] == ';' || p->source[p->position] == '\n') {
            p->position++;
            continue;
        }
        if (p->source[p->position] == '#' ||
            (p->source[p->position] == '/' && p->source[p->position + 1] == '/')) {
            while (p->source[p->position] && p->source[p->position] != '\n') p->position++;
            continue;
        }
        break;
    }
}

static int boolean_finish_statement(IRBooleanCompiler *p) {
    boolean_skip_space(p);
    if (p->source[p->position] == ';' || p->source[p->position] == '\n') {
        p->position++;
        return 1;
    }
    if (p->source[p->position] == '\0') return 1;
    if (p->source[p->position] == '#' ||
        (p->source[p->position] == '/' && p->source[p->position + 1] == '/')) {
        while (p->source[p->position] && p->source[p->position] != '\n') p->position++;
        if (p->source[p->position] == '\n') p->position++;
        return 1;
    }
    return fail(p->error, p->position, "expected statement separator");
}


static void boolean_skip_all_space(IRBooleanCompiler *p) {
    while (p->source[p->position] == ' ' || p->source[p->position] == '\t' ||
           p->source[p->position] == '\r' || p->source[p->position] == '\n')
        p->position++;
}
static int boolean_parse_block(IRBooleanCompiler *p) {
    size_t statements = 0;
    size_t scope_start = p->variable_count;
    if (p->block_depth >= 128)
        return fail(p->error, p->position, "conditional block nesting limit exceeded");
    p->block_depth++;
    boolean_skip_all_space(p);
    if (p->source[p->position++] != '{') {
        p->block_depth--;
        return fail(p->error, p->position - 1, "expected '{' after if/else");
    }
    for (;;) {
        uint32_t value = 0;
        boolean_skip_statement_separators(p);
        boolean_skip_all_space(p);
        if (p->source[p->position] == '}') {
            if (statements == 0) {
                p->block_depth--;
                return fail(p->error, p->position, "conditional blocks must not be empty");
            }
            p->position++;
            p->variable_count = scope_start;
            p->block_depth--;
            return 1;
        }
        if (p->source[p->position] == '\0') {
            p->block_depth--;
            return fail(p->error, p->position, "expected '}' to close conditional block");
        }
        if (boolean_keyword(p, "print")) {
            if (!boolean_or(p, &value)) {
                p->block_depth--;
                return 0;
            }
            if (p->count >= p->capacity) {
                p->block_depth--;
                return fail(p->error, p->position, "IR instruction buffer is too small");
            }
            p->storage[p->count++] =
                (ForeverIRInstruction){FOREVER_IR_PRINT_BOOL, 0, value, 0, 0.0};
            statements++;
        } else if (boolean_keyword(p, "if")) {
            uint32_t condition = 0;
            size_t branch_index, jump_index, else_index, end_index;
            boolean_skip_all_space(p);
            if (p->source[p->position++] != '(') {
                p->block_depth--;
                return fail(p->error, p->position - 1, "expected '(' after if");
            }
            if (!boolean_or(p, &condition)) {
                p->block_depth--;
                return 0;
            }
            boolean_skip_all_space(p);
            if (p->source[p->position++] != ')') {
                p->block_depth--;
                return fail(p->error, p->position - 1, "expected ')' after if condition");
            }
            if (p->count >= p->capacity) {
                p->block_depth--;
                return fail(p->error, p->position, "IR instruction buffer is too small");
            }
            branch_index = p->count++;
            p->storage[branch_index] =
                (ForeverIRInstruction){FOREVER_IR_BRANCH_FALSE_BOOL, 0, condition, 0, 0.0};
            if (!boolean_parse_block(p)) {
                p->block_depth--;
                return 0;
            }
            boolean_skip_all_space(p);
            if (!boolean_keyword(p, "else")) {
                p->block_depth--;
                return fail(p->error, p->position, "if statement requires an else block");
            }
            if (p->count >= p->capacity) {
                p->block_depth--;
                return fail(p->error, p->position, "IR instruction buffer is too small");
            }
            jump_index = p->count++;
            p->storage[jump_index] = (ForeverIRInstruction){FOREVER_IR_JUMP, 0, 0, 0, 0.0};
            else_index = p->count;
            p->storage[branch_index].immediate = (double)else_index;
            if (!boolean_parse_block(p)) {
                p->block_depth--;
                return 0;
            }
            end_index = p->count;
            p->storage[jump_index].immediate = (double)end_index;
            statements++;
        } else if (boolean_keyword(p, "let") || boolean_keyword(p, "var")) {
            char name[64];
            size_t start;
            int mutable_binding = p->source[p->position - 1] == 'r';
            boolean_skip_space(p);
            start = p->position;
            if (!compiler_identifier_start(p->source[p->position])) {
                p->block_depth--;
                return fail(p->error, start, "expected Boolean variable name");
            }
            while (compiler_identifier_part(p->source[p->position])) p->position++;
            if (p->position - start >= sizeof(name)) {
                p->block_depth--;
                return fail(p->error, start, "identifier is too long");
            }
            memcpy(name, p->source + start, p->position - start);
            name[p->position - start] = '\0';
            for (size_t i = scope_start; i < p->variable_count; i++) {
                if (strcmp(p->variables[i].name, name) == 0) {
                    p->block_depth--;
                    return fail(p->error, start, "duplicate variable declaration in block");
                }
            }
            if (p->variable_count >= 64) {
                p->block_depth--;
                return fail(p->error, start, "Boolean variable limit exceeded");
            }
            boolean_skip_space(p);
            if (p->source[p->position++] != '=') {
                p->block_depth--;
                return fail(p->error, p->position - 1, "expected '=' after Boolean variable name");
            }
            if (!boolean_or(p, &value) || !boolean_finish_statement(p)) {
                p->block_depth--;
                return 0;
            }
            (void)snprintf(p->variables[p->variable_count].name,
                           sizeof(p->variables[p->variable_count].name), "%s", name);
            p->variables[p->variable_count].reg = value;
            p->variables[p->variable_count].mutable_binding = mutable_binding;
            p->variables[p->variable_count].scope_depth = p->block_depth;
            p->variable_count++;
            statements++;
        } else if (compiler_identifier_start(p->source[p->position])) {
            char name[64];
            size_t start = p->position, index;
            while (compiler_identifier_part(p->source[p->position])) p->position++;
            if (p->position - start >= sizeof(name)) {
                p->block_depth--;
                return fail(p->error, start, "identifier is too long");
            }
            memcpy(name, p->source + start, p->position - start);
            name[p->position - start] = '\0';
            for (index = p->variable_count; index > 0; index--)
                if (strcmp(p->variables[index - 1].name, name) == 0) break;
            if (index == 0) {
                p->block_depth--;
                return fail(p->error, start, "assignment to unknown Boolean variable");
            }
            index--;
            if (p->variables[index].scope_depth != p->block_depth) {
                p->block_depth--;
                return fail(p->error, start,
                            "assignment to an outer-scope variable inside a conditional is not supported");
            }
            if (!p->variables[index].mutable_binding) {
                p->block_depth--;
                return fail(p->error, start, "cannot assign to immutable let variable");
            }
            boolean_skip_space(p);
            if (p->source[p->position++] != '=') {
                p->block_depth--;
                return fail(p->error, p->position - 1, "expected '=' in Boolean assignment");
            }
            if (!boolean_or(p, &value) || !boolean_finish_statement(p)) {
                p->block_depth--;
                return 0;
            }
            p->variables[index].reg = value;
            statements++;
        } else {
            p->block_depth--;
            return fail(p->error, p->position,
                        "conditional blocks support Boolean declarations, local assignments, print and nested if/else");
        }
    }
}

int forever_ir_compile_boolean_program(const char *source,
                                       ForeverIRInstruction *storage,
                                       size_t capacity,
                                       ForeverIRType *type_storage,
                                       size_t type_capacity,
                                       ForeverIRTypedProgram *out_program,
                                       ForeverIRError *error) {
    IRBooleanCompiler p = {0};
    uint32_t last = 0;
    int have_value = 0;
    int conditional_seen = 0;
    if (error) { error->instruction_index = 0; error->message[0] = '\0'; }
    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (!source || !storage || !capacity || !type_storage || !out_program)
        return fail(error, 0, "invalid Boolean program compiler argument");
    p.source = source; p.storage = storage; p.capacity = capacity;
    p.error = error; p.types = type_storage; p.type_capacity = type_capacity;
    p.statement_mode = 1;
    for (;;) {
        char name[64];
        size_t start;
        uint32_t value = 0;
        boolean_skip_statement_separators(&p);
        if (!p.source[p.position]) break;
        if (conditional_seen) return fail(error, p.position, "if/else must be the final statement in this compiler subset");
        if (boolean_keyword(&p, "if")) {
            uint32_t condition = 0;
            size_t branch_index, jump_index, else_index, end_index;
            boolean_skip_all_space(&p);
            if (p.source[p.position++] != '(') return fail(error, p.position - 1, "expected '(' after if");
            if (!boolean_or(&p, &condition)) return 0;
            boolean_skip_all_space(&p);
            if (p.source[p.position++] != ')') return fail(error, p.position - 1, "expected ')' after if condition");
            if (p.count >= p.capacity) return fail(error, p.position, "IR instruction buffer is too small");
            branch_index = p.count++;
            p.storage[branch_index] = (ForeverIRInstruction){FOREVER_IR_BRANCH_FALSE_BOOL, 0, condition, 0, 0.0};
            if (!boolean_parse_block(&p)) return 0;
            boolean_skip_all_space(&p);
            if (!boolean_keyword(&p, "else")) return fail(error, p.position, "if statement requires an else block");
            if (p.count >= p.capacity) return fail(error, p.position, "IR instruction buffer is too small");
            jump_index = p.count++;
            p.storage[jump_index] = (ForeverIRInstruction){FOREVER_IR_JUMP, 0, 0, 0, 0.0};
            else_index = p.count;
            p.storage[branch_index].immediate = (double)else_index;
            if (!boolean_parse_block(&p)) return 0;
            end_index = p.count;
            p.storage[jump_index].immediate = (double)end_index;
            last = condition; have_value = 1; conditional_seen = 1;
            if (!boolean_finish_statement(&p)) return 0;
        } else if (boolean_keyword(&p, "let") || boolean_keyword(&p, "var")) {
            int mutable_binding = p.source[p.position - 1] == 'r';
            boolean_skip_space(&p);
            start = p.position;
            if (!compiler_identifier_start(p.source[p.position]))
                return fail(error, start, "expected Boolean variable name");
            while (compiler_identifier_part(p.source[p.position])) p.position++;
            if (p.position - start >= sizeof(name))
                return fail(error, start, "identifier is too long");
            memcpy(name, p.source + start, p.position - start);
            name[p.position - start] = '\0';
            for (size_t i = 0; i < p.variable_count; i++)
                if (p.variables[i].scope_depth == p.block_depth &&
                    strcmp(p.variables[i].name, name) == 0)
                    return fail(error, start, "duplicate variable declaration");
            if (p.variable_count >= 64)
                return fail(error, start, "Boolean variable limit exceeded");
            boolean_skip_space(&p);
            if (p.source[p.position++] != '=')
                return fail(error, p.position - 1, "expected '=' after Boolean variable name");
            if (!boolean_or(&p, &value) || !boolean_finish_statement(&p)) return 0;
            (void)snprintf(p.variables[p.variable_count].name,
                           sizeof(p.variables[p.variable_count].name), "%s", name);
            p.variables[p.variable_count].reg = value;
            p.variables[p.variable_count].mutable_binding = mutable_binding;
            p.variables[p.variable_count].scope_depth = p.block_depth;
            p.variable_count++;
            last = value; have_value = 1;
        } else if (boolean_keyword(&p, "print")) {
            if (!boolean_or(&p, &value) || !boolean_finish_statement(&p)) return 0;
            if (p.count >= p.capacity) return fail(error, p.position, "IR instruction buffer is too small");
            p.storage[p.count++] = (ForeverIRInstruction){FOREVER_IR_PRINT_BOOL, 0, value, 0, 0.0};
            last = value; have_value = 1;
        } else if (compiler_identifier_start(p.source[p.position])) {
            start = p.position;
            while (compiler_identifier_part(p.source[p.position])) p.position++;
            if (p.position - start >= sizeof(name)) return fail(error, start, "identifier is too long");
            memcpy(name, p.source + start, p.position - start);
            name[p.position - start] = '\0';
            size_t index = p.variable_count;
            while (index > 0 && strcmp(p.variables[index - 1].name, name) != 0) index--;
            if (index == 0) return fail(error, start, "assignment to unknown Boolean variable");
            index--;
            if (!p.variables[index].mutable_binding) return fail(error, start, "cannot assign to immutable let variable");
            boolean_skip_space(&p);
            if (p.source[p.position++] != '=') return fail(error, p.position - 1, "expected '=' in Boolean assignment");
            if (!boolean_or(&p, &value) || !boolean_finish_statement(&p)) return 0;
            p.variables[index].reg = value;
            last = value; have_value = 1;
        } else return fail(error, p.position, "expected let, var, assignment or print Boolean statement");
    }
    if (!have_value) return fail(error, p.position, "Boolean program must contain at least one statement");
    if (p.count >= p.capacity) return fail(error, p.position, "IR instruction buffer is too small");
    p.storage[p.count++] = (ForeverIRInstruction){FOREVER_IR_RETURN_BOOL, 0, last, 0, 0.0};
    out_program->program.version = FOREVER_IR_VERSION;
    out_program->program.register_count = p.registers;
    out_program->program.instructions = storage;
    out_program->program.instruction_count = p.count;
    out_program->register_types = type_storage;
    out_program->type_count = p.registers;
    return 1;
}

int forever_ir_compile_boolean_expression(const char *source,
                                          ForeverIRInstruction *storage,
                                          size_t capacity,
                                          ForeverIRType *type_storage,
                                          size_t type_capacity,
                                          ForeverIRTypedProgram *out_program,
                                          ForeverIRError *error) {
    IRBooleanCompiler p = {0};
    uint32_t result = 0;
    if (error) { error->instruction_index = 0; error->message[0] = '\0'; }
    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (!source || !storage || capacity == 0 || !type_storage || !out_program)
        return fail(error, 0, "invalid Boolean compiler argument");
    p.source = source;
    p.storage = storage;
    p.capacity = capacity;
    p.error = error;
    p.types = type_storage;
    p.type_capacity = type_capacity;
    if (!boolean_or(&p, &result)) return 0;
    boolean_skip_space(&p);
    if (source[p.position] != '\0')
        return fail(error, p.position, "unexpected token in Boolean expression");
    if (p.count >= p.capacity)
        return fail(error, p.position, "IR instruction buffer is too small");
    p.storage[p.count++] = (ForeverIRInstruction){FOREVER_IR_RETURN_BOOL, 0, result, 0, 0.0};
    if (type_capacity < (size_t)p.registers)
        return fail(error, p.position, "Boolean register type buffer is too small");
    out_program->program.version = FOREVER_IR_VERSION;
    out_program->program.register_count = p.registers;
    out_program->program.instructions = storage;
    out_program->program.instruction_count = p.count;
    out_program->register_types = type_storage;
    out_program->type_count = p.registers;
    return 1;
}

int forever_ir_compile_numeric_expression(const char *source,
                                          ForeverIRInstruction *storage,
                                          size_t capacity,
                                          ForeverIRProgram *out_program,
                                          ForeverIRError *error) {
    return compile_numeric_expression_mode(source, storage, capacity,
                                           out_program, error, 0);
}

int forever_ir_compile_print_expression(const char *source,
                                        ForeverIRInstruction *storage,
                                        size_t capacity,
                                        ForeverIRProgram *out_program,
                                        ForeverIRError *error) {
    return compile_numeric_expression_mode(source, storage, capacity,
                                           out_program, error, 1);
}

int forever_ir_compile_additive_expression(const char *source, ForeverIRInstruction *storage,
                                             size_t capacity, ForeverIRProgram *out_program,
                                             ForeverIRError *error) {
    return forever_ir_compile_numeric_expression(source, storage, capacity, out_program, error);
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
            case FOREVER_IR_MUL_F64:
            case FOREVER_IR_DIV_F64:
                if (ins->op == FOREVER_IR_DIV_F64 && registers[ins->rhs] == 0.0) {
                    free(registers);
                    return fail(error, i, "division by zero");
                }
                if (ins->op == FOREVER_IR_ADD_F64)
                    registers[ins->dst] = registers[ins->lhs] + registers[ins->rhs];
                else if (ins->op == FOREVER_IR_SUB_F64)
                    registers[ins->dst] = registers[ins->lhs] - registers[ins->rhs];
                else if (ins->op == FOREVER_IR_MUL_F64)
                    registers[ins->dst] = registers[ins->lhs] * registers[ins->rhs];
                else
                    registers[ins->dst] = registers[ins->lhs] / registers[ins->rhs];
                if (!isfinite(registers[ins->dst])) {
                    free(registers);
                    return fail(error, i, "arithmetic result is not finite");
                }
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
