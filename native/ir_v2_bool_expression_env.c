#include "ir_v2.h"

#include <stdio.h>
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
} BoolExprParser;

static int bool_fail(BoolExprParser *p, const char *message) {
    if (p->error) {
        p->error->block_index = 0;
        (void)snprintf(p->error->message, sizeof(p->error->message),
                       "source byte %zu: %s", p->position, message);
    }
    return 0;
}

static void bool_space(BoolExprParser *p) {
    while (p->source[p->position] == ' ' || p->source[p->position] == '\t' ||
           p->source[p->position] == '\r' || p->source[p->position] == '\n')
        p->position++;
}

static int bool_emit(BoolExprParser *p, ForeverIRV2Opcode op,
                     uint32_t lhs, uint32_t rhs, uint32_t *out) {
    if (p->count >= p->capacity)
        return bool_fail(p, "IR v2 Boolean expression buffer is too small");
    if (p->next_value == UINT32_MAX)
        return bool_fail(p, "IR v2 value ID limit exceeded");
    *out = p->next_value++;
    p->storage[p->count++] = (ForeverIRV2Instruction){op, *out, lhs, rhs, 0.0};
    return 1;
}

static int bool_ident_start(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
}
static int bool_ident_part(char c) {
    return bool_ident_start(c) || (c >= '0' && c <= '9');
}
static int bool_keyword_at(const char *s, size_t pos, const char *word) {
    size_t n = strlen(word);
    if (strncmp(s + pos, word, n) != 0) return 0;
    return !bool_ident_part(s[pos + n]);
}

static int bool_expression(BoolExprParser *p, uint32_t *out);

static int bool_primary(BoolExprParser *p, uint32_t *out) {
    bool_space(p);
    if (p->source[p->position] == '(') {
        if (p->depth >= 256) return bool_fail(p, "expression nesting limit exceeded");
        p->depth++;
        p->position++;
        if (!bool_expression(p, out)) return 0;
        bool_space(p);
        if (p->source[p->position] != ')') return bool_fail(p, "expected ')' in Boolean expression");
        p->position++;
        p->depth--;
        return 1;
    }
    if (bool_keyword_at(p->source, p->position, "true") ||
        bool_keyword_at(p->source, p->position, "false")) {
        int value = p->source[p->position] == 't';
        p->position += value ? 4 : 5;
        if (p->count >= p->capacity) return bool_fail(p, "IR v2 Boolean expression buffer is too small");
        if (p->next_value == UINT32_MAX) return bool_fail(p, "IR v2 value ID limit exceeded");
        *out = p->next_value++;
        p->storage[p->count++] = (ForeverIRV2Instruction){
            FOREVER_IR_V2_CONST_BOOL, *out, 0, 0, value ? 1.0 : 0.0
        };
        return 1;
    }
    if (bool_ident_start(p->source[p->position])) {
        char name[64];
        size_t start = p->position;
        while (bool_ident_part(p->source[p->position])) p->position++;
        size_t length = p->position - start;
        if (length >= sizeof(name)) return bool_fail(p, "identifier is too long");
        memcpy(name, p->source + start, length);
        name[length] = '\0';
        for (size_t i = p->binding_count; i > 0; --i) {
            const ForeverIRV2SourceBinding *binding = &p->bindings[i - 1];
            if (strcmp(binding->name, name) == 0) {
                if (binding->type != FOREVER_IR_V2_TYPE_BOOL)
                    return bool_fail(p, "Boolean expression cannot use a non-BOOL binding");
                *out = binding->value_id;
                return 1;
            }
        }
        return bool_fail(p, "unknown Boolean variable");
    }
    return bool_fail(p, "expected Boolean literal, variable, or parenthesized expression");
}

static int bool_unary(BoolExprParser *p, uint32_t *out) {
    bool_space(p);
    if (p->source[p->position] == '!') {
        p->position++;
        uint32_t operand;
        if (!bool_unary(p, &operand)) return 0;
        return bool_emit(p, FOREVER_IR_V2_NOT_BOOL, operand, 0, out);
    }
    return bool_primary(p, out);
}

static int bool_and(BoolExprParser *p, uint32_t *out) {
    if (!bool_unary(p, out)) return 0;
    for (;;) {
        bool_space(p);
        if (p->source[p->position] != '&' || p->source[p->position + 1] != '&') return 1;
        p->position += 2;
        uint32_t rhs, combined;
        if (!bool_unary(p, &rhs) ||
            !bool_emit(p, FOREVER_IR_V2_AND_BOOL, *out, rhs, &combined)) return 0;
        *out = combined;
    }
}

static int bool_expression(BoolExprParser *p, uint32_t *out) {
    if (!bool_and(p, out)) return 0;
    for (;;) {
        bool_space(p);
        if (p->source[p->position] != '|' || p->source[p->position + 1] != '|') return 1;
        p->position += 2;
        uint32_t rhs, combined;
        if (!bool_and(p, &rhs) ||
            !bool_emit(p, FOREVER_IR_V2_OR_BOOL, *out, rhs, &combined)) return 0;
        *out = combined;
    }
}

int forever_ir_v2_compile_bool_expression_with_bindings(
    const char *source, const ForeverIRV2SourceBinding *bindings,
    size_t binding_count, uint32_t first_value_id,
    ForeverIRV2Instruction *storage, size_t capacity,
    size_t *out_instruction_count, uint32_t *out_value_id,
    uint32_t *out_next_value_id, ForeverIRV2Error *error) {
    BoolExprParser p = {0};
    uint32_t result = 0;
    p.error = error;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (out_instruction_count) *out_instruction_count = 0;
    if (out_value_id) *out_value_id = 0;
    if (out_next_value_id) *out_next_value_id = first_value_id;
    if (!source || (!bindings && binding_count) || !storage || capacity == 0 ||
        !out_instruction_count || !out_value_id || !out_next_value_id)
        return bool_fail(&p, "invalid bound Boolean compiler argument");
    if (first_value_id == UINT32_MAX)
        return bool_fail(&p, "IR v2 value ID limit exceeded");
    for (size_t i = 0; i < binding_count; ++i) {
        if (!bindings[i].name || !bindings[i].name[0] ||
            bindings[i].value_id >= first_value_id ||
            (bindings[i].type != FOREVER_IR_V2_TYPE_BOOL &&
             bindings[i].type != FOREVER_IR_V2_TYPE_F64))
            return bool_fail(&p, "invalid typed source binding");
        for (size_t j = i + 1; j < binding_count; ++j)
            if (bindings[j].name && strcmp(bindings[i].name, bindings[j].name) == 0)
                return bool_fail(&p, "duplicate source binding name");
    }
    p.source = source;
    p.bindings = bindings;
    p.binding_count = binding_count;
    p.storage = storage;
    p.capacity = capacity;
    p.next_value = first_value_id;
    if (!bool_expression(&p, &result)) return 0;
    bool_space(&p);
    if (p.source[p.position] != '\0')
        return bool_fail(&p, "unexpected token after Boolean expression");
    *out_instruction_count = p.count;
    *out_value_id = result;
    *out_next_value_id = p.next_value;
    return 1;
}
