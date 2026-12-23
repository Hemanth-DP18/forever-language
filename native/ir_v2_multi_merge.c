#include "ir_v2.h"
#include "ir_v2_compiler_context.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MULTI_NAME_CAP 64u

static int mm_fail(ForeverIRV2Error *e, const char *message) {
    if (e) {
        e->block_index = 0;
        (void)snprintf(e->message, sizeof(e->message), "%s", message);
    }
    return 0;
}

static const char *mm_space(const char *p) {
    while (*p && isspace((unsigned char)*p)) ++p;
    return p;
}

static void mm_trim(const char **begin, const char **end) {
    while (*begin < *end && isspace((unsigned char)**begin)) ++*begin;
    while (*end > *begin && isspace((unsigned char)(*end)[-1])) --*end;
}

static int mm_word(const char **cursor, const char *word) {
    const char *p = mm_space(*cursor);
    size_t n = strlen(word);
    if (strlen(p) < n || strncmp(p, word, n) != 0 ||
        (isalnum((unsigned char)p[n]) || p[n] == '_')) return 0;
    *cursor = p + n;
    return 1;
}

static int mm_identifier(const char **cursor, char out[MULTI_NAME_CAP]) {
    const char *p = mm_space(*cursor), *start = p;
    size_t n;
    if (!(isalpha((unsigned char)*p) || *p == '_')) return 0;
    while (isalnum((unsigned char)*p) || *p == '_') ++p;
    n = (size_t)(p - start);
    if (n == 0 || n >= MULTI_NAME_CAP) return 0;
    memcpy(out, start, n);
    out[n] = '\0';
    *cursor = p;
    return 1;
}

static int mm_expression(const char *begin, const char *end,
                         const ForeverIRV2SourceBinding *bindings,
                         size_t binding_count, uint32_t first,
                         ForeverIRV2Instruction *storage, size_t capacity,
                         size_t *count, uint32_t *value, uint32_t *next,
                         ForeverIRV2Type *type, ForeverIRV2Error *error) {
    char *text;
    int ok;
    mm_trim(&begin, &end);
    if (begin == end || (size_t)(end - begin) == SIZE_MAX)
        return mm_fail(error, "empty expression in multi-binding conditional");
    text = (char *)malloc((size_t)(end - begin) + 1);
    if (!text) return mm_fail(error, "out of memory parsing multi-binding expression");
    memcpy(text, begin, (size_t)(end - begin));
    text[end - begin] = '\0';
    ok = forever_ir_v2_compile_typed_expression_with_bindings(
        text, bindings, binding_count, first, storage, capacity,
        count, value, next, type, error);
    free(text);
    return ok;
}

static size_t mm_find_binding(const ForeverIRV2SourceBinding *bindings,
                              size_t count, const char *name) {
    for (size_t i = 0; i < count; ++i)
        if (strcmp(bindings[i].name, name) == 0) return i;
    return count;
}

static int mm_branch(const char *begin, const char *end,
                     ForeverIRV2SourceBinding *bindings, size_t binding_count,
                     ForeverIRV2CompilerContext *context,
                     ForeverIRV2Instruction *storage, size_t capacity,
                     size_t *instruction_count, uint32_t *values,
                     uint32_t *next, unsigned char *assigned,
                     ForeverIRV2Error *error) {
    const char *p = begin;
    memset(assigned, 0, binding_count);
    *instruction_count = 0;
    while (p < end) {
        const char *start, *finish, *eq;
        char name[MULTI_NAME_CAP];
        size_t index;
        ForeverIRV2Type type;
        size_t emitted = 0;
        uint32_t value = 0, after = *next;
        while (p < end && (isspace((unsigned char)*p) || *p == ';')) ++p;
        if (p == end) break;
        start = p;
        while (p < end && *p != ';' && *p != '\n' && *p != '\r') {
            if (*p == '{' || *p == '}')
                return mm_fail(error, "nested blocks are outside this conditional subset");
            ++p;
        }
        finish = p;
        mm_trim(&start, &finish);
        if (start == finish) continue;
        eq = start;
        while (eq < finish && *eq != '=') ++eq;
        if (eq == finish) return mm_fail(error, "branch statement must be a variable assignment");
        {
            const char *name_end = eq;
            const char *name_begin = start;
            mm_trim(&name_begin, &name_end);
            if ((size_t)(name_end - name_begin) >= sizeof(name) ||
                name_end == name_begin) return mm_fail(error, "invalid branch assignment name");
            memcpy(name, name_begin, (size_t)(name_end - name_begin));
            name[name_end - name_begin] = '\0';
            for (size_t k = 0; k < strlen(name); ++k)
                if (!(isalnum((unsigned char)name[k]) || name[k] == '_') ||
                    (k == 0 && isdigit((unsigned char)name[k])))
                    return mm_fail(error, "invalid branch assignment name");
        }
        index = mm_find_binding(bindings, binding_count, name);
        if (index == binding_count)
            return mm_fail(error, "branch assigns an unknown outer variable");
        if (!mm_expression(eq + 1, finish, bindings, binding_count, *next,
                           storage + *instruction_count,
                           capacity - *instruction_count, &emitted, &value,
                           &after, &type, error)) return 0;
        if (type != bindings[index].type)
            return mm_fail(error, "branch assignment changes the declared variable type");
        if (!forever_ir_v2_context_assign(
                context, name, type, value,
                (ForeverIRV2SourceSpan){0, 0}, error))
            return 0;
        assigned[index] = 1;
        values[index] = value;
        /* Later statements in this branch read the latest SSA value. */
        bindings[index].value_id = value;
        *next = after;
        *instruction_count += emitted;
        if (p < end && *p == ';') ++p;
    }
    return 1;
}

static int mm_compile_impl(
    const char *source, ForeverIRV2Instruction *instructions, size_t instruction_capacity,
    ForeverIRV2Block *blocks, size_t block_capacity,
    ForeverIRV2BlockParameter *parameters, size_t parameter_capacity,
    ForeverIRV2Incoming *incoming, size_t incoming_capacity,
    ForeverIRV2Program *out, ForeverIRV2Error *error) {
    const char *p = source, *condition_start, *condition_end;
    const char *then_start, *then_end, *else_start, *else_end;
    size_t binding_count = 0, used = 0, init_count = 0, condition_count = 0;
    size_t then_count = 0, else_count = 0, print_count = 0;
    size_t then_offset, else_offset, join_offset;
    char (*names)[MULTI_NAME_CAP] = NULL;
    ForeverIRV2SourceBinding *bindings = NULL;
    ForeverIRV2SourceBinding *then_bindings = NULL, *else_bindings = NULL;
    uint32_t *initial_ids = NULL, *then_values = NULL, *else_values = NULL;
    uint32_t *join_ids = NULL;
    size_t *print_order = NULL;
    unsigned char *then_assigned = NULL, *else_assigned = NULL, *printed = NULL;
    ForeverIRV2CompilerContext parent_context, then_context, else_context;
    ForeverIRV2SourceSymbol *parent_symbols = NULL, *then_symbols = NULL, *else_symbols = NULL;
    ForeverIRV2SourceScope *parent_scopes = NULL, *then_scopes = NULL, *else_scopes = NULL;
    uint32_t next = 0, condition_id = 0, return_id = 0;
    ForeverIRV2Type condition_type = FOREVER_IR_V2_TYPE_F64;
    ForeverIRV2Error local = {0, ""};
    int ok = 0;

    if (!source || !instructions || !instruction_capacity || !blocks ||
        block_capacity < 4 || !parameters || !parameter_capacity ||
        !incoming || incoming_capacity < 2 || !out)
        return mm_fail(error, "invalid multi-binding compiler argument");
    if (parameter_capacity > SIZE_MAX / sizeof(*bindings) ||
        parameter_capacity > SIZE_MAX / sizeof(*initial_ids) ||
        parameter_capacity > SIZE_MAX / sizeof(*names) ||
        parameter_capacity > SIZE_MAX / sizeof(*parent_symbols))
        return mm_fail(error, "multi-binding capacity overflow");

    names = (char (*)[MULTI_NAME_CAP])calloc(parameter_capacity, sizeof(*names));
    bindings = (ForeverIRV2SourceBinding *)calloc(parameter_capacity, sizeof(*bindings));
    then_bindings = (ForeverIRV2SourceBinding *)calloc(parameter_capacity, sizeof(*then_bindings));
    else_bindings = (ForeverIRV2SourceBinding *)calloc(parameter_capacity, sizeof(*else_bindings));
    initial_ids = (uint32_t *)calloc(parameter_capacity, sizeof(*initial_ids));
    then_values = (uint32_t *)calloc(parameter_capacity, sizeof(*then_values));
    else_values = (uint32_t *)calloc(parameter_capacity, sizeof(*else_values));
    join_ids = (uint32_t *)calloc(parameter_capacity, sizeof(*join_ids));
    print_order = (size_t *)calloc(parameter_capacity, sizeof(*print_order));
    then_assigned = (unsigned char *)calloc(parameter_capacity, 1);
    else_assigned = (unsigned char *)calloc(parameter_capacity, 1);
    printed = (unsigned char *)calloc(parameter_capacity, 1);
    parent_symbols = (ForeverIRV2SourceSymbol *)calloc(parameter_capacity, sizeof(*parent_symbols));
    then_symbols = (ForeverIRV2SourceSymbol *)calloc(parameter_capacity, sizeof(*then_symbols));
    else_symbols = (ForeverIRV2SourceSymbol *)calloc(parameter_capacity, sizeof(*else_symbols));
    parent_scopes = (ForeverIRV2SourceScope *)calloc(1, sizeof(*parent_scopes));
    then_scopes = (ForeverIRV2SourceScope *)calloc(2, sizeof(*then_scopes));
    else_scopes = (ForeverIRV2SourceScope *)calloc(2, sizeof(*else_scopes));
    if (!names || !bindings || !then_bindings || !else_bindings || !initial_ids || !then_values || !else_values ||
        !join_ids || !print_order || !then_assigned || !else_assigned || !printed ||
        !parent_symbols || !then_symbols || !else_symbols ||
        !parent_scopes || !then_scopes || !else_scopes) {
        mm_fail(error, "out of memory allocating multi-binding compiler state");
        goto cleanup;
    }
    if (!forever_ir_v2_context_init(
            &parent_context, parent_symbols, parameter_capacity,
            parent_scopes, 1, &local)) {
        if (error) *error = local;
        goto cleanup;
    }

    /* Read one or more initialized mutable declarations before the if. */
    for (;;) {
        const char *expr_start, *expr_end;
        size_t emitted = 0;
        uint32_t value = 0, after = next;
        ForeverIRV2Type type;
        p = mm_space(p);
        if (strlen(p) < 3 || strncmp(p, "var", 3) != 0 ||
            (isalnum((unsigned char)p[3]) || p[3] == '_')) break;
        if (binding_count >= parameter_capacity)
            { mm_fail(error, "join-parameter capacity is smaller than declared binding count"); goto cleanup; }
        p += 3;
        if (!mm_identifier(&p, names[binding_count]))
            { mm_fail(error, "expected a valid variable name after var"); goto cleanup; }
        for (size_t i = 0; i < binding_count; ++i)
            if (strcmp(names[i], names[binding_count]) == 0)
                { mm_fail(error, "duplicate outer variable declaration"); goto cleanup; }
        p = mm_space(p);
        if (*p++ != '=') { mm_fail(error, "expected '=' in mutable declaration"); goto cleanup; }
        expr_start = p;
        while (*p && *p != ';' && *p != '\n' && *p != '\r') ++p;
        expr_end = p;
        if (!mm_expression(expr_start, expr_end, bindings, binding_count, next,
                           instructions + used, instruction_capacity - used,
                           &emitted, &value, &after, &type, &local)) {
            if (error) *error = local;
            goto cleanup;
        }
        if (*p == ';') ++p;
        else if (*p == '\n' || *p == '\r') { while (*p == '\n' || *p == '\r') ++p; }
        if (!forever_ir_v2_context_declare(
                &parent_context, names[binding_count], type, 1, 1, value,
                (ForeverIRV2SourceSpan){0, 0}, NULL, &local)) {
            if (error) *error = local;
            goto cleanup;
        }
        initial_ids[binding_count] = value;
        then_values[binding_count] = value;
        else_values[binding_count] = value;
        bindings[binding_count] = (ForeverIRV2SourceBinding){names[binding_count], value, type};
        ++binding_count;
        used += emitted;
        init_count += emitted;
        next = after;
    }
    if (binding_count == 0) { mm_fail(error, "expected at least one initialized var declaration"); goto cleanup; }
    if (!forever_ir_v2_context_clone(
            &then_context, then_symbols, parameter_capacity, then_scopes, 2,
            &parent_context, &local) ||
        !forever_ir_v2_context_clone(
            &else_context, else_symbols, parameter_capacity, else_scopes, 2,
            &parent_context, &local) ||
        !forever_ir_v2_context_push_scope(&then_context, &local) ||
        !forever_ir_v2_context_push_scope(&else_context, &local)) {
        if (error) *error = local;
        goto cleanup;
    }
    if (binding_count > SIZE_MAX / 2 || incoming_capacity < binding_count * 2) {
        mm_fail(error, "incoming-edge capacity must hold two inputs per merged variable");
        goto cleanup;
    }

    if (!mm_word(&p, "if")) { mm_fail(error, "expected if after declarations"); goto cleanup; }
    p = mm_space(p);
    if (*p++ != '(') { mm_fail(error, "expected '(' after if"); goto cleanup; }
    condition_start = p;
    {
        unsigned depth = 1;
        while (*p && depth) {
            if (*p == '(') ++depth;
            else if (*p == ')') --depth;
            if (depth) ++p;
        }
        if (depth) { mm_fail(error, "unterminated if condition"); goto cleanup; }
    }
    condition_end = p++;
    if (!mm_expression(condition_start, condition_end, bindings, binding_count, next,
                       instructions + used, instruction_capacity - used,
                       &condition_count, &condition_id, &next, &condition_type, &local)) {
        if (error) *error = local;
        goto cleanup;
    }
    if (condition_type != FOREVER_IR_V2_TYPE_BOOL) {
        mm_fail(error, "if condition must have BOOL type"); goto cleanup;
    }
    used += condition_count;
    p = mm_space(p);
    if (*p++ != '{') { mm_fail(error, "expected then branch body"); goto cleanup; }
    then_start = p;
    while (*p && *p != '}') {
        if (*p == '{') { mm_fail(error, "nested conditionals are not supported by this API"); goto cleanup; }
        ++p;
    }
    if (!*p) { mm_fail(error, "unterminated then branch"); goto cleanup; }
    then_end = p++;
    /*
     * An omitted else is represented by an empty false block. Its incoming
     * join values are the pre-conditional values, exactly like an empty else.
     */
    else_start = else_end = p;
    if (mm_word(&p, "else")) {
        p = mm_space(p);
        if (*p++ != '{') { mm_fail(error, "expected else branch body"); goto cleanup; }
        else_start = p;
        while (*p && *p != '}') {
            if (*p == '{') { mm_fail(error, "nested conditionals are not supported by this API"); goto cleanup; }
            ++p;
        }
        if (!*p) { mm_fail(error, "unterminated else branch"); goto cleanup; }
        else_end = p++;
    }

    then_offset = used;
    memcpy(then_bindings, bindings, binding_count * sizeof(*bindings));
    if (!mm_branch(then_start, then_end, then_bindings, binding_count,
                   &then_context, instructions + used, instruction_capacity - used, &then_count,
                   then_values, &next, then_assigned, &local)) {
        if (error) *error = local;
        goto cleanup;
    }
    used += then_count;
    else_offset = used;
    memcpy(else_bindings, bindings, binding_count * sizeof(*bindings));
    if (!mm_branch(else_start, else_end, else_bindings, binding_count,
                   &else_context, instructions + used, instruction_capacity - used, &else_count,
                   else_values, &next, else_assigned, &local)) {
        if (error) *error = local;
        goto cleanup;
    }
    used += else_count;

    /* Require one final typed print for every merged outer binding. */
    while (*(p = mm_space(p))) {
        char name[MULTI_NAME_CAP];
        size_t index;
        if (!mm_word(&p, "print")) { mm_fail(error, "only final print statements are supported after the join"); goto cleanup; }
        if (!mm_identifier(&p, name)) { mm_fail(error, "expected variable name after print"); goto cleanup; }
        index = mm_find_binding(bindings, binding_count, name);
        if (index == binding_count) { mm_fail(error, "print references an unknown merged variable"); goto cleanup; }
        if (printed[index]) { mm_fail(error, "each merged variable may be printed only once"); goto cleanup; }
        printed[index] = 1;
        print_order[print_count++] = index;
        p = mm_space(p);
        if (*p == ';') ++p;
        else if (*p && *p != '\n' && *p != '\r') { mm_fail(error, "unexpected text after print statement"); goto cleanup; }
        while (*p == '\n' || *p == '\r') ++p;
    }
    if (print_count != binding_count) {
        mm_fail(error, "print every merged variable exactly once after the conditional"); goto cleanup;
    }

    if (binding_count > UINT32_MAX - next) {
        mm_fail(error, "SSA value capacity overflow for join parameters"); goto cleanup;
    }
    for (size_t i = 0; i < binding_count; ++i) join_ids[i] = next++;
    if (!forever_ir_v2_context_merge(
            &parent_context, &then_context, &else_context,
            join_ids, binding_count, &local)) {
        if (error) *error = local;
        goto cleanup;
    }
    if (used > instruction_capacity || print_count > instruction_capacity - used) {
        mm_fail(error, "multi-binding instruction capacity exhausted"); goto cleanup;
    }
    join_offset = used;
    for (size_t i = 0; i < binding_count; ++i) {
        uint32_t incoming_then = then_assigned[i] ? then_values[i] : initial_ids[i];
        uint32_t incoming_else = else_assigned[i] ? else_values[i] : initial_ids[i];
        incoming[2 * i] = (ForeverIRV2Incoming){1, incoming_then};
        incoming[2 * i + 1] = (ForeverIRV2Incoming){2, incoming_else};
        parameters[i] = (ForeverIRV2BlockParameter){
            join_ids[i], bindings[i].type, incoming + 2 * i, 2
        };
    }
    /* Preserve the source order of final print statements. */
    for (size_t i = 0; i < print_count; ++i) {
        size_t binding_index = print_order[i];
        instructions[used++] = (ForeverIRV2Instruction){
            bindings[binding_index].type == FOREVER_IR_V2_TYPE_F64 ?
                FOREVER_IR_V2_PRINT_F64 : FOREVER_IR_V2_PRINT_BOOL,
            0, join_ids[binding_index], 0, 0.0
        };
        return_id = join_ids[binding_index];
    }
    if (next == UINT32_MAX) { mm_fail(error, "SSA value capacity overflow"); goto cleanup; }

    blocks[0] = (ForeverIRV2Block){0, NULL, 0, instructions, init_count + condition_count,
        {FOREVER_IR_V2_BRANCH_BOOL, condition_id, 1, 2}};
    blocks[1] = (ForeverIRV2Block){1, NULL, 0, instructions + then_offset, then_count,
        {FOREVER_IR_V2_JUMP, 0, 3, 0}};
    blocks[2] = (ForeverIRV2Block){2, NULL, 0, instructions + else_offset, else_count,
        {FOREVER_IR_V2_JUMP, 0, 3, 0}};
    /* The program result is the last value printed by the source program. */
    blocks[3] = (ForeverIRV2Block){3, parameters, binding_count, instructions + join_offset,
        print_count, {bindings[print_order[print_count - 1]].type == FOREVER_IR_V2_TYPE_F64 ?
                      FOREVER_IR_V2_RETURN_F64 : FOREVER_IR_V2_RETURN_BOOL,
                      return_id, 0, 0}};
    *out = (ForeverIRV2Program){FOREVER_IR_V2_VERSION, next, blocks, 4};
    if (!forever_ir_v2_verify(out, error)) {
        memset(blocks, 0, block_capacity * sizeof(*blocks));
        memset(out, 0, sizeof(*out));
        goto cleanup;
    }
    ok = 1;

cleanup:
    free(names); free(bindings); free(then_bindings); free(else_bindings);
    free(initial_ids); free(then_values); free(else_values);
    free(join_ids); free(print_order); free(then_assigned); free(else_assigned); free(printed);
    free(parent_symbols); free(then_symbols); free(else_symbols);
    free(parent_scopes); free(then_scopes); free(else_scopes);
    return ok;
}

int forever_ir_v2_compile_if_else_merge_bindings(
    const char *source, ForeverIRV2Instruction *instruction_storage,
    size_t instruction_capacity, ForeverIRV2Block *block_storage,
    size_t block_capacity, ForeverIRV2BlockParameter *parameter_storage,
    size_t parameter_capacity, ForeverIRV2Incoming *incoming_storage,
    size_t incoming_capacity, ForeverIRV2Program *out_program,
    ForeverIRV2Error *error) {
    ForeverIRV2Instruction *scratch_instructions = NULL;
    ForeverIRV2Block *scratch_blocks = NULL;
    ForeverIRV2BlockParameter *scratch_parameters = NULL;
    ForeverIRV2Incoming *scratch_incoming = NULL;
    ForeverIRV2Program scratch_program = {0};
    size_t used = 0, parameter_count = 0, incoming_count = 0;
    int ok = 0;

    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (block_storage && block_capacity <= SIZE_MAX / sizeof(*block_storage))
        memset(block_storage, 0, block_capacity * sizeof(*block_storage));
    if (!source || !instruction_storage || !instruction_capacity ||
        !block_storage || block_capacity < 4 || !parameter_storage ||
        !parameter_capacity || !incoming_storage || incoming_capacity < 2 ||
        !out_program ||
        instruction_capacity > SIZE_MAX / sizeof(*scratch_instructions) ||
        block_capacity > SIZE_MAX / sizeof(*scratch_blocks) ||
        parameter_capacity > SIZE_MAX / sizeof(*scratch_parameters) ||
        incoming_capacity > SIZE_MAX / sizeof(*scratch_incoming))
        return mm_fail(error, "invalid multi-binding compiler argument or capacity");

    scratch_instructions = (ForeverIRV2Instruction *)calloc(instruction_capacity, sizeof(*scratch_instructions));
    scratch_blocks = (ForeverIRV2Block *)calloc(block_capacity, sizeof(*scratch_blocks));
    scratch_parameters = (ForeverIRV2BlockParameter *)calloc(parameter_capacity, sizeof(*scratch_parameters));
    scratch_incoming = (ForeverIRV2Incoming *)calloc(incoming_capacity, sizeof(*scratch_incoming));
    if (!scratch_instructions || !scratch_blocks || !scratch_parameters || !scratch_incoming) {
        mm_fail(error, "out of memory allocating multi-binding scratch storage");
        goto cleanup;
    }
    ok = mm_compile_impl(source, scratch_instructions, instruction_capacity,
                         scratch_blocks, block_capacity, scratch_parameters,
                         parameter_capacity, scratch_incoming, incoming_capacity,
                         &scratch_program, error);
    if (!ok) goto cleanup;

    for (size_t i = 0; i < scratch_program.block_count; ++i) {
        size_t offset = (size_t)(scratch_blocks[i].instructions - scratch_instructions);
        size_t end = offset + scratch_blocks[i].instruction_count;
        if (end > used) used = end;
        if (scratch_blocks[i].parameter_count > parameter_count)
            parameter_count = scratch_blocks[i].parameter_count;
    }
    parameter_count = scratch_blocks[3].parameter_count;
    incoming_count = parameter_count * 2;
    memcpy(instruction_storage, scratch_instructions, used * sizeof(*instruction_storage));
    memcpy(block_storage, scratch_blocks, 4 * sizeof(*block_storage));
    memcpy(parameter_storage, scratch_parameters, parameter_count * sizeof(*parameter_storage));
    memcpy(incoming_storage, scratch_incoming, incoming_count * sizeof(*incoming_storage));
    for (size_t i = 0; i < 4; ++i) {
        size_t offset = (size_t)(scratch_blocks[i].instructions - scratch_instructions);
        block_storage[i].instructions = instruction_storage + offset;
    }
    for (size_t i = 0; i < parameter_count; ++i)
        parameter_storage[i].incoming = incoming_storage + 2 * i;
    block_storage[3].parameters = parameter_storage;
    *out_program = (ForeverIRV2Program){scratch_program.version, scratch_program.value_count,
                                        block_storage, scratch_program.block_count};
    if (error) { error->block_index = 0; error->message[0] = '\0'; }

cleanup:
    free(scratch_instructions); free(scratch_blocks); free(scratch_parameters); free(scratch_incoming);
    return ok;
}
