#include "ir_v2.h"

#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    const char *source;
    size_t position;
    const ForeverIRV2SourceBinding *bindings;
    size_t binding_count;
    ForeverIRV2Instruction *storage;
    size_t capacity;
    size_t count;
    uint32_t next_value;
    ForeverIRV2Error *error;
    size_t depth;
} V2ExprParser;

static int expr_fail(V2ExprParser *p, const char *message) {
    if (p->error) {
        p->error->block_index = 0;
        (void)snprintf(p->error->message, sizeof(p->error->message),
                       "source byte %zu: %s", p->position, message);
    }
    return 0;
}

static void expr_space(V2ExprParser *p) {
    while (p->source[p->position] == ' ' || p->source[p->position] == '\t' ||
           p->source[p->position] == '\r' || p->source[p->position] == '\n')
        p->position++;
}

static int expr_emit(V2ExprParser *p, ForeverIRV2Opcode op,
                     uint32_t lhs, uint32_t rhs, double immediate,
                     uint32_t *out) {
    if (p->count >= p->capacity) return expr_fail(p, "IR v2 expression buffer is too small");
    if (p->next_value == UINT32_MAX) return expr_fail(p, "IR v2 value ID limit exceeded");
    *out = p->next_value++;
    p->storage[p->count++] = (ForeverIRV2Instruction){op, *out, lhs, rhs, immediate};
    return 1;
}

static int expr_identifier_start(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
}
static int expr_identifier_part(char c) {
    return expr_identifier_start(c) || (c >= '0' && c <= '9');
}

static int expr_find_binding(V2ExprParser *p, const char *name, uint32_t *value) {
    for (size_t i = p->binding_count; i > 0; --i) {
        if (strcmp(p->bindings[i - 1].name, name) == 0) {
            if (p->bindings[i - 1].type != FOREVER_IR_V2_TYPE_F64)
                return expr_fail(p, "numeric expression cannot use a non-F64 binding");
            *value = p->bindings[i - 1].value_id;
            return 1;
        }
    }
    return expr_fail(p, "unknown numeric variable");
}

static int expr_expression(V2ExprParser *p, uint32_t *out);
static int expr_primary(V2ExprParser *p, uint32_t *out) {
    expr_space(p);
    if (p->source[p->position] == '(') {
        if (p->depth >= 256) return expr_fail(p, "expression nesting limit exceeded");
        p->depth++;
        p->position++;
        if (!expr_expression(p, out)) return 0;
        expr_space(p);
        if (p->source[p->position] != ')') return expr_fail(p, "expected ')' in expression");
        p->position++;
        p->depth--;
        return 1;
    }
    if (expr_identifier_start(p->source[p->position])) {
        char name[64];
        size_t start = p->position;
        while (expr_identifier_part(p->source[p->position])) p->position++;
        size_t length = p->position - start;
        if (length >= sizeof(name)) return expr_fail(p, "identifier is too long");
        memcpy(name, p->source + start, length);
        name[length] = '\0';
        return expr_find_binding(p, name, out);
    }
    errno = 0;
    char *end = NULL;
    double number = strtod(p->source + p->position, &end);
    if (end == p->source + p->position) return expr_fail(p, "expected numeric literal or variable");
    if (errno == ERANGE || !isfinite(number)) return expr_fail(p, "numeric literal is out of range");
    p->position = (size_t)(end - p->source);
    return expr_emit(p, FOREVER_IR_V2_CONST_F64, 0, 0, number, out);
}

static int expr_unary(V2ExprParser *p, uint32_t *out) {
    int negative = 0;
    expr_space(p);
    while (p->source[p->position] == '+' || p->source[p->position] == '-') {
        if (p->source[p->position] == '-') negative = !negative;
        p->position++;
        expr_space(p);
    }
    if (!expr_primary(p, out)) return 0;
    if (negative) {
        uint32_t zero, negated;
        if (!expr_emit(p, FOREVER_IR_V2_CONST_F64, 0, 0, 0.0, &zero) ||
            !expr_emit(p, FOREVER_IR_V2_SUB_F64, zero, *out, 0.0, &negated)) return 0;
        *out = negated;
    }
    return 1;
}

static int expr_term(V2ExprParser *p, uint32_t *out) {
    if (!expr_unary(p, out)) return 0;
    for (;;) {
        expr_space(p);
        char op = p->source[p->position];
        if (op != '*' && op != '/') return 1;
        p->position++;
        uint32_t rhs, combined;
        if (!expr_unary(p, &rhs) ||
            !expr_emit(p, op == '*' ? FOREVER_IR_V2_MUL_F64 : FOREVER_IR_V2_DIV_F64,
                       *out, rhs, 0.0, &combined)) return 0;
        *out = combined;
    }
}

static int expr_expression(V2ExprParser *p, uint32_t *out) {
    if (!expr_term(p, out)) return 0;
    for (;;) {
        expr_space(p);
        char op = p->source[p->position];
        if (op != '+' && op != '-') return 1;
        p->position++;
        uint32_t rhs, combined;
        if (!expr_term(p, &rhs) ||
            !expr_emit(p, op == '+' ? FOREVER_IR_V2_ADD_F64 : FOREVER_IR_V2_SUB_F64,
                       *out, rhs, 0.0, &combined)) return 0;
        *out = combined;
    }
}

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
    ForeverIRV2Error *error) {
    V2ExprParser p = {0};
    uint32_t result = 0;
    p.error = error;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (out_instruction_count) *out_instruction_count = 0;
    if (out_value_id) *out_value_id = 0;
    if (out_next_value_id) *out_next_value_id = first_value_id;
    if (!source || (!bindings && binding_count) || !storage || capacity == 0 ||
        !out_instruction_count || !out_value_id || !out_next_value_id)
        return expr_fail(&p, "invalid bound-expression compiler argument");
    if (first_value_id == UINT32_MAX)
        return expr_fail(&p, "IR v2 value ID limit exceeded");
    for (size_t i = 0; i < binding_count; ++i) {
        if (!bindings[i].name || !bindings[i].name[0] ||
            (bindings[i].type != FOREVER_IR_V2_TYPE_F64 &&
             bindings[i].type != FOREVER_IR_V2_TYPE_BOOL) ||
            bindings[i].value_id >= first_value_id)
            return expr_fail(&p, "invalid F64 source binding");
        for (size_t j = i + 1; j < binding_count; ++j)
            if (bindings[j].name && strcmp(bindings[i].name, bindings[j].name) == 0)
                return expr_fail(&p, "duplicate source binding name");
    }
    p.source = source;
    p.bindings = bindings;
    p.binding_count = binding_count;
    p.storage = storage;
    p.capacity = capacity;
    p.next_value = first_value_id;
    p.error = error;
    if (!expr_expression(&p, &result)) return 0;
    expr_space(&p);
    if (p.source[p.position] != '\0') return expr_fail(&p, "unexpected token after expression");
    *out_instruction_count = p.count;
    *out_value_id = result;
    *out_next_value_id = p.next_value;
    return 1;
}
