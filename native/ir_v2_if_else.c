#include "ir_v2.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int cfg_fail(ForeverIRV2Error *error, size_t offset, const char *message) {
    if (error) {
        error->block_index = 0;
        (void)snprintf(error->message, sizeof(error->message),
                       "source byte %zu: %s", offset, message);
    }
    return 0;
}

static const char *cfg_space(const char *p) {
    while (*p && isspace((unsigned char)*p)) ++p;
    return p;
}

static int cfg_expr(const char *source, ForeverIRV2Instruction *scratch,
                    size_t capacity, size_t *count, uint32_t *value,
                    uint32_t *next, ForeverIRV2Type *type,
                    ForeverIRV2Error *error) {
    return forever_ir_v2_compile_typed_expression_with_bindings(
        source, NULL, 0, *next, scratch, capacity, count, value, next, type, error);
}

static int cfg_print_body(const char *begin, const char *end,
                          ForeverIRV2Instruction *scratch, size_t capacity,
                          size_t *used, uint32_t *next,
                          ForeverIRV2Error *error) {
    const char *p = begin;
    size_t statements = 0;
    while (p < end) {
        const char *start, *finish;
        size_t count = 0;
        uint32_t value = 0;
        ForeverIRV2Type type = FOREVER_IR_V2_TYPE_F64;
        ForeverIRV2Error expression_error = {0, ""};
        p = cfg_space(p);
        while (p < end && (*p == ';' || *p == ',')) p = cfg_space(p + 1);
        if (p >= end) break;
        start = p;
        while (p < end && *p != ';' && *p != '\n' && *p != '\r') ++p;
        finish = p;
        while (finish > start && isspace((unsigned char)finish[-1])) --finish;
        if ((size_t)(finish - start) < 5 || memcmp(start, "print", 5) != 0 ||
            (finish - start > 5 && (isalnum((unsigned char)start[5]) || start[5] == '_')))
            return cfg_fail(error, (size_t)(start - begin), "conditional branches currently support print statements only");
        start = cfg_space(start + 5);
        if (start >= finish)
            return cfg_fail(error, (size_t)(start - begin), "print requires an expression");
        if (*used >= capacity)
            return cfg_fail(error, (size_t)(start - begin), "conditional instruction buffer is too small");
        {
            size_t n = (size_t)(finish - start);
            char *expr = (char *)malloc(n + 1);
            if (!expr) return cfg_fail(error, 0, "out of memory parsing conditional print");
            memcpy(expr, start, n);
            expr[n] = '\0';
            if (!cfg_expr(expr, scratch + *used, capacity - *used, &count,
                          &value, next, &type, &expression_error)) {
                free(expr);
                if (error) *error = expression_error;
                return 0;
            }
            free(expr);
        }
        *used += count;
        if (*used >= capacity)
            return cfg_fail(error, (size_t)(start - begin), "conditional instruction buffer is too small");
        scratch[(*used)++] = (ForeverIRV2Instruction){
            type == FOREVER_IR_V2_TYPE_F64 ? FOREVER_IR_V2_PRINT_F64 : FOREVER_IR_V2_PRINT_BOOL,
            0, value, 0, 0.0
        };
        ++statements;
        if (p < end) ++p;
    }
    if (!statements) return cfg_fail(error, 0, "conditional branch must contain at least one print statement");
    return 1;
}

/*
 * First bounded CFG source-lowering slice: one if/else whose branch bodies
 * contain print statements. It intentionally does not merge mutable bindings.
 */
int forever_ir_v2_compile_if_else_print(
    const char *source, ForeverIRV2Instruction *instruction_storage,
    size_t instruction_capacity, ForeverIRV2Block *block_storage,
    size_t block_capacity, ForeverIRV2Program *out_program,
    ForeverIRV2Error *error) {
    ForeverIRV2Instruction *scratch = NULL;
    const char *p, *condition_start, *condition_end, *then_start, *then_end;
    const char *else_start, *else_end;
    size_t used = 0, condition_count = 0, then_offset, then_count, else_offset, else_count;
    uint32_t condition_value = 0, next_value = 0;
    ForeverIRV2Type condition_type = FOREVER_IR_V2_TYPE_F64;
    ForeverIRV2Error expression_error = {0, ""};

    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (block_storage && block_capacity) memset(block_storage, 0, block_capacity * sizeof(*block_storage));
    if (!source || !instruction_storage || !instruction_capacity ||
        !block_storage || block_capacity < 4 || !out_program)
        return cfg_fail(error, 0, "invalid conditional CFG compiler argument");
    if (instruction_capacity > SIZE_MAX / sizeof(*scratch) ||
        block_capacity > SIZE_MAX / sizeof(*block_storage))
        return cfg_fail(error, 0, "conditional CFG capacity overflow");
    scratch = (ForeverIRV2Instruction *)calloc(instruction_capacity, sizeof(*scratch));
    if (!scratch) return cfg_fail(error, 0, "out of memory compiling conditional CFG");

    p = cfg_space(source);
    if (strncmp(p, "if", 2) != 0 || (isalnum((unsigned char)p[2]) || p[2] == '_'))
        { free(scratch); return cfg_fail(error, (size_t)(p - source), "expected if statement"); }
    p = cfg_space(p + 2);
    if (*p != '(') { free(scratch); return cfg_fail(error, (size_t)(p - source), "expected '(' after if"); }
    condition_start = ++p;
    {
        unsigned depth = 1;
        while (*p && depth) {
            if (*p == '(') ++depth;
            else if (*p == ')') --depth;
            if (depth) ++p;
        }
        if (depth) { free(scratch); return cfg_fail(error, (size_t)(p - source), "unterminated condition"); }
    }
    condition_end = p++;
    if (condition_start == condition_end) { free(scratch); return cfg_fail(error, (size_t)(p - source), "empty condition"); }
    {
        size_t n = (size_t)(condition_end - condition_start);
        char *expr = (char *)malloc(n + 1);
        if (!expr) { free(scratch); return cfg_fail(error, 0, "out of memory parsing condition"); }
        memcpy(expr, condition_start, n); expr[n] = '\0';
        if (!cfg_expr(expr, scratch, instruction_capacity, &condition_count,
                      &condition_value, &next_value, &condition_type, &expression_error)) {
            free(expr); free(scratch); if (error) *error = expression_error; return 0;
        }
        free(expr);
    }
    if (condition_type != FOREVER_IR_V2_TYPE_BOOL) {
        free(scratch); return cfg_fail(error, (size_t)(condition_start - source), "if condition must be BOOL");
    }
    used = condition_count;
    p = cfg_space(p);
    if (*p != '{') { free(scratch); return cfg_fail(error, (size_t)(p - source), "expected '{' after condition"); }
    then_start = ++p;
    {
        unsigned depth = 1;
        while (*p && depth) {
            if (*p == '{') ++depth;
            else if (*p == '}') --depth;
            if (depth) ++p;
        }
        if (depth) { free(scratch); return cfg_fail(error, (size_t)(p - source), "unterminated then block"); }
    }
    then_end = p++;
    p = cfg_space(p);
    if (strncmp(p, "else", 4) != 0 || (isalnum((unsigned char)p[4]) || p[4] == '_')) {
        free(scratch); return cfg_fail(error, (size_t)(p - source), "expected else block");
    }
    p = cfg_space(p + 4);
    if (*p != '{') { free(scratch); return cfg_fail(error, (size_t)(p - source), "expected '{' after else"); }
    else_start = ++p;
    {
        unsigned depth = 1;
        while (*p && depth) {
            if (*p == '{') ++depth;
            else if (*p == '}') --depth;
            if (depth) ++p;
        }
        if (depth) { free(scratch); return cfg_fail(error, (size_t)(p - source), "unterminated else block"); }
    }
    else_end = p++;
    if (*cfg_space(p) != '\0') { free(scratch); return cfg_fail(error, (size_t)(p - source), "unexpected text after conditional"); }

    then_offset = used;
    if (!cfg_print_body(then_start, then_end, scratch, instruction_capacity,
                        &used, &next_value, error)) { free(scratch); return 0; }
    then_count = used - then_offset;
    else_offset = used;
    if (!cfg_print_body(else_start, else_end, scratch, instruction_capacity,
                        &used, &next_value, error)) { free(scratch); return 0; }
    else_count = used - else_offset;
    if (next_value == UINT32_MAX) { free(scratch); return cfg_fail(error, 0, "SSA value capacity overflow"); }

    memcpy(instruction_storage, scratch, used * sizeof(*scratch));
    block_storage[0] = (ForeverIRV2Block){
        0, NULL, 0, instruction_storage, condition_count,
        {FOREVER_IR_V2_BRANCH_BOOL, condition_value, 1, 2}
    };
    block_storage[1] = (ForeverIRV2Block){
        1, NULL, 0, instruction_storage + then_offset, then_count,
        {FOREVER_IR_V2_JUMP, 0, 3, 0}
    };
    block_storage[2] = (ForeverIRV2Block){
        2, NULL, 0, instruction_storage + else_offset, else_count,
        {FOREVER_IR_V2_JUMP, 0, 3, 0}
    };
    block_storage[3] = (ForeverIRV2Block){
        3, NULL, 0, NULL, 0,
        {FOREVER_IR_V2_RETURN_BOOL, condition_value, 0, 0}
    };
    *out_program = (ForeverIRV2Program){
        FOREVER_IR_V2_VERSION, next_value, block_storage, 4
    };
    free(scratch);
    if (!forever_ir_v2_verify(out_program, error)) {
        memset(block_storage, 0, block_capacity * sizeof(*block_storage));
        memset(out_program, 0, sizeof(*out_program));
        return 0;
    }
    return 1;
}
