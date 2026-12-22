#include "ir_v2.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int merge_fail(ForeverIRV2Error *e, const char *message) {
    if (e) { e->block_index = 0; (void)snprintf(e->message, sizeof(e->message), "%s", message); }
    return 0;
}

static const char *merge_ws(const char *p) {
    while (*p && isspace((unsigned char)*p)) ++p;
    return p;
}

static int merge_word(const char **cursor, const char *word) {
    size_t n = strlen(word);
    const char *p = merge_ws(*cursor);
    if (strlen(p) < n || strncmp(p, word, n) != 0 || (isalnum((unsigned char)p[n]) || p[n] == '_')) return 0;
    *cursor = p + n;
    return 1;
}

static int merge_expression(const char *begin, size_t length,
                            const ForeverIRV2SourceBinding *bindings, size_t binding_count,
                            uint32_t first, ForeverIRV2Instruction *storage, size_t capacity,
                            size_t *count, uint32_t *value, uint32_t *next,
                            ForeverIRV2Type *type, ForeverIRV2Error *error) {
    char *text;
    int ok;
    while (length && isspace((unsigned char)*begin)) { ++begin; --length; }
    while (length && isspace((unsigned char)begin[length - 1])) --length;
    if (!length || length == SIZE_MAX) return merge_fail(error, "empty expression");
    text = (char *)malloc(length + 1);
    if (!text) return merge_fail(error, "out of memory parsing expression");
    memcpy(text, begin, length); text[length] = '\0';
    ok = forever_ir_v2_compile_typed_expression_with_bindings(
        text, bindings, binding_count, first, storage, capacity,
        count, value, next, type, error);
    free(text);
    return ok;
}

static int merge_assignment(const char *begin, const char *end, const char *name,
                            uint32_t binding_id, uint32_t first, ForeverIRV2Instruction *storage, size_t capacity,
                            size_t *count, uint32_t *value, uint32_t *next,
                            ForeverIRV2Error *error) {
    const char *p = merge_ws(begin);
    size_t name_len = strlen(name);
    if (p == end) {
        *value = binding_id;
        *next = first;
        return 1;
    }
    ForeverIRV2SourceBinding binding;
    ForeverIRV2Type type = FOREVER_IR_V2_TYPE_F64;
    if (strlen(p) < name_len || strncmp(p, name, name_len) != 0 ||
        !(isspace((unsigned char)p[name_len]) || p[name_len] == '=')) 
        return merge_fail(error, "branch must assign the declared variable");
    p = merge_ws(p + name_len);
    if (*p++ != '=') return merge_fail(error, "expected '=' in branch assignment");
    binding = (ForeverIRV2SourceBinding){name, binding_id, FOREVER_IR_V2_TYPE_F64};
    if (!merge_expression(p, (size_t)(end - p), &binding, 1, first,
                         storage, capacity, count, value, next, &type, error)) return 0;
    if (type != FOREVER_IR_V2_TYPE_F64) return merge_fail(error, "branch assignment must remain F64");
    return 1;
}

/*
 * Bounded merge-capable source subset:
 * var name = F64-expression;
 * if (BOOL-expression) { name = F64-expression } else { name = F64-expression }
 * print name
 *
 * Exactly one outer mutable F64 binding is supported. Either branch may be
 * empty; an unchanged branch passes the pre-branch SSA value to the join.
 * The join uses one typed block parameter with predecessor-specific inputs.
 */
static int compile_if_else_merge_f64_impl(
    const char *source, ForeverIRV2Instruction *instructions, size_t instruction_capacity,
    ForeverIRV2Block *blocks, size_t block_capacity,
    ForeverIRV2BlockParameter *parameters, size_t parameter_capacity,
    ForeverIRV2Incoming *incoming, size_t incoming_capacity,
    ForeverIRV2Program *out, ForeverIRV2Error *error) {
    const char *p, *name_start, *name_end, *init_start, *init_end;
    const char *condition_start, *condition_end, *then_start, *then_end, *else_start, *else_end;
    const char *print_start;
    char name[64];
    size_t used = 0, init_count = 0, cond_count = 0, then_count = 0, else_count = 0;
    size_t then_offset, else_offset, join_offset;
    uint32_t initial_id = 0, condition_id = 0, then_id = 0, else_id = 0, next = 0, merged_id;
    ForeverIRV2Type type = FOREVER_IR_V2_TYPE_F64, condition_type = FOREVER_IR_V2_TYPE_F64;
    ForeverIRV2SourceBinding binding;
    ForeverIRV2Error local = {0, ""};

    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (out) memset(out, 0, sizeof(*out));
    if (blocks && block_capacity) memset(blocks, 0, block_capacity * sizeof(*blocks));
    if (!source || !instructions || !instruction_capacity || !blocks || block_capacity < 4 ||
        !parameters || parameter_capacity < 1 || !incoming || incoming_capacity < 2 || !out)
        return merge_fail(error, "invalid branch-merge compiler argument");
    if (instruction_capacity > SIZE_MAX / sizeof(*instructions) ||
        block_capacity > SIZE_MAX / sizeof(*blocks))
        return merge_fail(error, "branch-merge capacity overflow");

    p = source;
    if (!merge_word(&p, "var")) return merge_fail(error, "expected mutable var declaration");
    p = merge_ws(p); name_start = p;
    if (!(isalpha((unsigned char)*p) || *p == '_')) return merge_fail(error, "expected variable name");
    while (isalnum((unsigned char)*p) || *p == '_') ++p;
    name_end = p;
    if ((size_t)(name_end - name_start) >= sizeof(name)) return merge_fail(error, "variable name is too long");
    memcpy(name, name_start, (size_t)(name_end - name_start)); name[name_end - name_start] = '\0';
    p = merge_ws(p);
    if (*p++ != '=') return merge_fail(error, "expected '=' in declaration");
    init_start = p;
    while (*p && *p != ';' && *p != '\n') ++p;
    init_end = p;
    if (*p == ';') ++p;
    if (!merge_expression(init_start, (size_t)(init_end - init_start), NULL, 0, next,
                          instructions + used, instruction_capacity - used,
                          &init_count, &initial_id, &next, &type, &local)) {
        if (error) *error = local;
        return 0;
    }
    if (type != FOREVER_IR_V2_TYPE_F64) return merge_fail(error, "declared merge variable must be F64");
    used += init_count;
    binding = (ForeverIRV2SourceBinding){name, initial_id, FOREVER_IR_V2_TYPE_F64};

    if (!merge_word(&p, "if")) return merge_fail(error, "expected if after declaration");
    p = merge_ws(p);
    if (*p++ != '(') return merge_fail(error, "expected '(' after if");
    condition_start = p;
    { unsigned depth = 1; while (*p && depth) { if (*p == '(') ++depth; else if (*p == ')') --depth; if (depth) ++p; } if (depth) return merge_fail(error, "unterminated condition"); }
    condition_end = p++;
    if (!merge_expression(condition_start, (size_t)(condition_end - condition_start), &binding, 1, next,
                          instructions + used, instruction_capacity - used,
                          &cond_count, &condition_id, &next, &condition_type, &local)) {
        if (error) *error = local;
        return 0;
    }
    if (condition_type != FOREVER_IR_V2_TYPE_BOOL) return merge_fail(error, "if condition must be BOOL");
    used += cond_count;
    p = merge_ws(p);
    if (*p++ != '{') return merge_fail(error, "expected then block");
    then_start = p;
    { unsigned depth = 1; while (*p && depth) { if (*p == '{') ++depth; else if (*p == '}') --depth; if (depth) ++p; } if (depth) return merge_fail(error, "unterminated then block"); }
    then_end = p++;
    if (!merge_word(&p, "else")) return merge_fail(error, "expected else block");
    p = merge_ws(p);
    if (*p++ != '{') return merge_fail(error, "expected else block body");
    else_start = p;
    { unsigned depth = 1; while (*p && depth) { if (*p == '{') ++depth; else if (*p == '}') --depth; if (depth) ++p; } if (depth) return merge_fail(error, "unterminated else block"); }
    else_end = p++;
    if (!merge_word(&p, "print")) return merge_fail(error, "expected print after conditional");
    print_start = merge_ws(p);
    if (strlen(print_start) != strlen(name) || strncmp(print_start, name, strlen(name)) != 0 ||
        *merge_ws(print_start + strlen(name)) != '\0')
        return merge_fail(error, "final statement must print the merged variable");

    then_offset = used;
    if (!merge_assignment(then_start, then_end, name, initial_id, next, instructions + used,
                          instruction_capacity - used, &then_count, &then_id, &next, &local)) {
        if (error) *error = local;
        return 0;
    }
    used += then_count;
    else_offset = used;
    if (!merge_assignment(else_start, else_end, name, initial_id, next, instructions + used,
                          instruction_capacity - used, &else_count, &else_id, &next, &local)) {
        if (error) *error = local;
        return 0;
    }
    used += else_count;
    if (next == UINT32_MAX || used >= instruction_capacity)
        return merge_fail(error, "branch-merge output capacity exhausted");
    merged_id = next++;
    join_offset = used;
    instructions[join_offset] = (ForeverIRV2Instruction){
        FOREVER_IR_V2_PRINT_F64, 0, merged_id, 0, 0.0
    };
    ++used;
    if (next == UINT32_MAX) return merge_fail(error, "SSA value capacity overflow");

    incoming[0] = (ForeverIRV2Incoming){1, then_id};
    incoming[1] = (ForeverIRV2Incoming){2, else_id};
    parameters[0] = (ForeverIRV2BlockParameter){merged_id, FOREVER_IR_V2_TYPE_F64, incoming, 2};
    blocks[0] = (ForeverIRV2Block){0, NULL, 0, instructions, init_count + cond_count,
        {FOREVER_IR_V2_BRANCH_BOOL, condition_id, 1, 2}};
    blocks[1] = (ForeverIRV2Block){1, NULL, 0, instructions + then_offset, then_count,
        {FOREVER_IR_V2_JUMP, 0, 3, 0}};
    blocks[2] = (ForeverIRV2Block){2, NULL, 0, instructions + else_offset, else_count,
        {FOREVER_IR_V2_JUMP, 0, 3, 0}};
    blocks[3] = (ForeverIRV2Block){3, parameters, 1, instructions + join_offset, 1,
        {FOREVER_IR_V2_RETURN_F64, merged_id, 0, 0}};
    *out = (ForeverIRV2Program){FOREVER_IR_V2_VERSION, next, blocks, 4};
    if (!forever_ir_v2_verify(out, error)) {
        memset(blocks, 0, block_capacity * sizeof(*blocks));
        memset(out, 0, sizeof(*out));
        return 0;
    }
    return 1;
}


/*
 * Public atomic-publication wrapper. The implementation builds and verifies
 * against private buffers; caller-owned output is populated only on success.
 * On failure, preserve the historical API contract of clearing out/blocks.
 */
int forever_ir_v2_compile_if_else_merge_f64(
    const char *source, ForeverIRV2Instruction *instructions, size_t instruction_capacity,
    ForeverIRV2Block *blocks, size_t block_capacity,
    ForeverIRV2BlockParameter *parameters, size_t parameter_capacity,
    ForeverIRV2Incoming *incoming, size_t incoming_capacity,
    ForeverIRV2Program *out, ForeverIRV2Error *error) {
    ForeverIRV2Instruction *scratch_instructions = NULL;
    ForeverIRV2Block *scratch_blocks = NULL;
    ForeverIRV2BlockParameter *scratch_parameters = NULL;
    ForeverIRV2Incoming *scratch_incoming = NULL;
    ForeverIRV2Program scratch_program = {0};
    size_t used = 0;
    int ok = 0;

    if (out) memset(out, 0, sizeof(*out));
    if (blocks && block_capacity <= SIZE_MAX / sizeof(*scratch_blocks))
        memset(blocks, 0, block_capacity * sizeof(*blocks));
    if (!source || !instructions || !instruction_capacity || !blocks ||
        block_capacity < 4 || !parameters || parameter_capacity < 1 ||
        !incoming || incoming_capacity < 2 || !out ||
        instruction_capacity > SIZE_MAX / sizeof(*scratch_instructions) ||
        block_capacity > SIZE_MAX / sizeof(*scratch_blocks) ||
        parameter_capacity > SIZE_MAX / sizeof(*scratch_parameters) ||
        incoming_capacity > SIZE_MAX / sizeof(*scratch_incoming)) {
        return merge_fail(error, "invalid branch-merge compiler argument or capacity");
    }

    scratch_instructions = (ForeverIRV2Instruction *)calloc(instruction_capacity, sizeof(*scratch_instructions));
    scratch_blocks = (ForeverIRV2Block *)calloc(block_capacity, sizeof(*scratch_blocks));
    scratch_parameters = (ForeverIRV2BlockParameter *)calloc(parameter_capacity, sizeof(*scratch_parameters));
    scratch_incoming = (ForeverIRV2Incoming *)calloc(incoming_capacity, sizeof(*scratch_incoming));
    if (!scratch_instructions || !scratch_blocks || !scratch_parameters || !scratch_incoming) {
        merge_fail(error, "out of memory allocating branch-merge scratch storage");
        goto cleanup;
    }

    ok = compile_if_else_merge_f64_impl(
        source, scratch_instructions, instruction_capacity,
        scratch_blocks, block_capacity, scratch_parameters, parameter_capacity,
        scratch_incoming, incoming_capacity, &scratch_program, error);
    if (!ok) goto cleanup;

    for (size_t i = 0; i < scratch_program.block_count; ++i) {
        size_t offset = (size_t)(scratch_blocks[i].instructions - scratch_instructions);
        size_t end = offset + scratch_blocks[i].instruction_count;
        if (end > used) used = end;
    }
    memcpy(instructions, scratch_instructions, used * sizeof(*instructions));
    memcpy(blocks, scratch_blocks, block_capacity * sizeof(*blocks));
    memcpy(parameters, scratch_parameters, parameter_capacity * sizeof(*parameters));
    memcpy(incoming, scratch_incoming, incoming_capacity * sizeof(*incoming));

    for (size_t i = 0; i < scratch_program.block_count; ++i) {
        size_t offset = (size_t)(scratch_blocks[i].instructions - scratch_instructions);
        blocks[i].instructions = instructions + offset;
    }
    blocks[3].parameters = parameters;
    parameters[0].incoming = incoming;
    *out = (ForeverIRV2Program){scratch_program.version, scratch_program.value_count,
                                blocks, scratch_program.block_count};
    if (error) { error->block_index = 0; error->message[0] = '\0'; }

cleanup:
    free(scratch_instructions);
    free(scratch_blocks);
    free(scratch_parameters);
    free(scratch_incoming);
    return ok;
}
