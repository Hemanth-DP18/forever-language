#include "ir_v2.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    char (*names)[64];
    ForeverIRV2SourceBinding *bindings;
    unsigned char *mutable_bindings;
    size_t count;
    size_t capacity;
} V2SourceEnvironment;

static int statement_fail(ForeverIRV2Error *error, size_t offset,
                          const char *message) {
    if (error) {
        error->block_index = 0;
        (void)snprintf(error->message, sizeof(error->message),
                       "source byte %zu: %s", offset, message);
    }
    return 0;
}

static int identifier_start(char c) {
    unsigned char u = (unsigned char)c;
    return isalpha(u) || c == '_';
}

static int identifier_part(char c) {
    unsigned char u = (unsigned char)c;
    return isalnum(u) || c == '_';
}

static const char *skip_horizontal(const char *p) {
    while (*p == ' ' || *p == '\t' || *p == '\r') ++p;
    return p;
}

static const char *trim_end(const char *begin, const char *end) {
    while (end > begin && (end[-1] == ' ' || end[-1] == '\t' ||
                           end[-1] == '\r')) --end;
    return end;
}

static int keyword(const char *text, size_t length, const char *word) {
    size_t n = strlen(word);
    return length >= n && memcmp(text, word, n) == 0 &&
           (length == n || !identifier_part(text[n]));
}

static size_t find_binding(const V2SourceEnvironment *env, const char *name) {
    for (size_t i = env->count; i > 0; --i)
        if (strcmp(env->names[i - 1], name) == 0) return i - 1;
    return env->count;
}

/*
 * Compile a bounded straight-line sequence of let/var declarations,
 * reassignment and print statements. Conditional statements are deliberately
 * excluded; branch-aware source lowering is a separate CFG stage.
 */
int forever_ir_v2_compile_statements(
    const char *source,
    ForeverIRV2Instruction *storage,
    size_t capacity,
    ForeverIRV2Block *block,
    ForeverIRV2Program *out_program,
    ForeverIRV2Error *error) {
    ForeverIRV2Instruction *scratch = NULL;
    V2SourceEnvironment env = {0};
    size_t instruction_count = 0;
    uint32_t next_value = 0, last_value = 0;
    ForeverIRV2Type last_type = FOREVER_IR_V2_TYPE_F64;
    int have_value = 0;
    size_t position = 0;

    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (block) memset(block, 0, sizeof(*block));
    if (out_program) memset(out_program, 0, sizeof(*out_program));
    if (!source || !storage || capacity == 0 || !block || !out_program)
        return statement_fail(error, 0, "invalid IR v2 statement compiler argument");
    if (capacity > SIZE_MAX / sizeof(*scratch) ||
        capacity > SIZE_MAX / sizeof(*env.bindings) ||
        capacity > SIZE_MAX / sizeof(*env.names))
        return statement_fail(error, 0, "IR v2 statement compiler capacity overflow");

    scratch = (ForeverIRV2Instruction *)calloc(capacity, sizeof(*scratch));
    env.names = (char (*)[64])calloc(capacity, sizeof(*env.names));
    env.bindings = (ForeverIRV2SourceBinding *)calloc(capacity, sizeof(*env.bindings));
    env.mutable_bindings = (unsigned char *)calloc(capacity, 1);
    if (!scratch || !env.names || !env.bindings || !env.mutable_bindings) {
        free(scratch); free(env.names); free(env.bindings); free(env.mutable_bindings);
        return statement_fail(error, 0, "out of memory compiling IR v2 statements");
    }
    env.capacity = capacity;

    while (source[position]) {
        size_t start, end, length;
        const char *statement, *cursor, *expression_begin, *expression_end;
        char name[64];
        int declaration = 0, is_mutable = 0, is_print = 0, is_assignment = 0;
        size_t binding_index = env.count;
        ForeverIRV2Instruction *target;
        size_t emitted = 0;
        uint32_t result_value = 0, after_value = next_value;
        ForeverIRV2Type result_type = FOREVER_IR_V2_TYPE_F64;
        ForeverIRV2Error expression_error = {0, ""};

        while (source[position] == ' ' || source[position] == '\t' ||
               source[position] == '\r' || source[position] == '\n' ||
               source[position] == ';') ++position;
        if (!source[position]) break;
        if (source[position] == '/' && source[position + 1] == '/') {
            while (source[position] && source[position] != '\n') ++position;
            continue;
        }

        start = position;
        while (source[position] && source[position] != '\n' &&
               source[position] != ';') {
            if (source[position] == '/' && source[position + 1] == '/') break;
            ++position;
        }
        end = position;
        if (source[position] == '/' && source[position + 1] == '/') {
            while (source[position] && source[position] != '\n') ++position;
        }
        statement = source + start;
        while (start < end && (source[start] == ' ' || source[start] == '\t' ||
                               source[start] == '\r')) ++start;
        end = (size_t)(trim_end(source + start, source + end) - source);
        if (start == end) continue;
        statement = source + start;
        length = end - start;
        cursor = skip_horizontal(statement);

        if (keyword(cursor, length - (size_t)(cursor - statement), "let") ||
            keyword(cursor, length - (size_t)(cursor - statement), "var")) {
            declaration = 1;
            is_mutable = cursor[0] == 'v';
            cursor += 3;
            cursor = skip_horizontal(cursor);
        } else if (keyword(cursor, length - (size_t)(cursor - statement), "print")) {
            is_print = 1;
            cursor += 5;
            cursor = skip_horizontal(cursor);
        } else if (identifier_start(*cursor)) {
            const char *name_start = cursor;
            while ((size_t)(cursor - statement) < length && identifier_part(*cursor)) ++cursor;
            const char *name_end = cursor;
            const char *after_name = skip_horizontal(cursor);
            if (*after_name == '=' && after_name[1] != '=') {
                is_assignment = 1;
                cursor = after_name + 1;
                cursor = skip_horizontal(cursor);
                size_t name_length = (size_t)(name_end - name_start);
                if (name_length >= sizeof(name))
                    { statement_fail(error, start, "identifier is too long"); goto fail; }
                memcpy(name, name_start, name_length);
                name[name_length] = '\0';
                binding_index = find_binding(&env, name);
                if (binding_index == env.count)
                    { statement_fail(error, start, "assignment to an unknown variable"); goto fail; }
                if (!env.mutable_bindings[binding_index])
                    { statement_fail(error, start, "cannot reassign an immutable let binding"); goto fail; }
            } else {
                statement_fail(error, start, "expected let, var, assignment or print statement");
                goto fail;
            }
        } else {
            statement_fail(error, start, "expected let, var, assignment or print statement");
            goto fail;
        }

        if (declaration) {
            const char *name_start = cursor;
            if (!identifier_start(*cursor))
                { statement_fail(error, start, "expected identifier after declaration keyword"); goto fail; }
            while ((size_t)(cursor - statement) < length && identifier_part(*cursor)) ++cursor;
            size_t name_length = (size_t)(cursor - name_start);
            if (name_length >= sizeof(name))
                { statement_fail(error, start, "identifier is too long"); goto fail; }
            memcpy(name, name_start, name_length);
            name[name_length] = '\0';
            if (find_binding(&env, name) != env.count)
                { statement_fail(error, start, "duplicate variable declaration"); goto fail; }
            cursor = skip_horizontal(cursor);
            if (*cursor != '=')
                { statement_fail(error, start, "expected '=' after declared variable"); goto fail; }
            cursor = skip_horizontal(cursor + 1);
        }

        expression_begin = cursor;
        expression_end = statement + length;
        while (expression_end > expression_begin &&
               (expression_end[-1] == ' ' || expression_end[-1] == '\t' ||
                expression_end[-1] == '\r')) --expression_end;
        if (expression_begin >= expression_end)
            { statement_fail(error, start, "statement requires an expression"); goto fail; }

        if (instruction_count >= capacity) {
            statement_fail(error, start, "IR v2 statement instruction buffer is too small");
            goto fail;
        }

        {
            size_t expression_length = (size_t)(expression_end - expression_begin);
            char *expression = (char *)malloc(expression_length + 1);
            if (!expression)
                { statement_fail(error, start, "out of memory copying expression"); goto fail; }
            memcpy(expression, expression_begin, expression_length);
            expression[expression_length] = '\0';
            target = scratch + instruction_count;
            if (!forever_ir_v2_compile_typed_expression_with_bindings(
                    expression, env.bindings, env.count, next_value,
                    target, capacity - instruction_count, &emitted,
                    &result_value, &after_value, &result_type,
                    &expression_error)) {
                if (error) {
                    error->block_index = 0;
                    (void)snprintf(error->message, sizeof(error->message),
                                   "source byte %zu: %.120s", start,
                                   expression_error.message);
                }
                free(expression);
                goto fail;
            }
            free(expression);
        }

        if (declaration || is_assignment) {
            if (declaration && env.count >= env.capacity) {
                statement_fail(error, start, "too many source bindings");
                goto fail;
            }
            if (is_assignment && env.bindings[binding_index].type != result_type) {
                statement_fail(error, start, "assignment changes the variable's type");
                goto fail;
            }
            instruction_count += emitted;
            next_value = after_value;
            if (declaration) {
                binding_index = env.count++;
                (void)snprintf(env.names[binding_index], sizeof(env.names[binding_index]),
                               "%s", name);
                env.bindings[binding_index].name = env.names[binding_index];
                env.mutable_bindings[binding_index] = (unsigned char)is_mutable;
            }
            env.bindings[binding_index].value_id = result_value;
            env.bindings[binding_index].type = result_type;
        } else if (is_print) {
            if (capacity - instruction_count < emitted + 1) {
                statement_fail(error, start, "IR v2 statement instruction buffer is too small");
                goto fail;
            }
            instruction_count += emitted;
            next_value = after_value;
            scratch[instruction_count++] = (ForeverIRV2Instruction){
                result_type == FOREVER_IR_V2_TYPE_F64
                    ? FOREVER_IR_V2_PRINT_F64 : FOREVER_IR_V2_PRINT_BOOL,
                0, result_value, 0, 0.0
            };
        } else {
            statement_fail(error, start, "unsupported statement");
            goto fail;
        }
        last_value = result_value;
        last_type = result_type;
        have_value = 1;
    }

    if (!have_value) {
        statement_fail(error, position, "program contains no statements");
        goto fail;
    }
    if (next_value == 0) {
        statement_fail(error, position, "program produced no SSA values");
        goto fail;
    }

    memcpy(storage, scratch, instruction_count * sizeof(*storage));
    *block = (ForeverIRV2Block){
        0, NULL, 0, storage, instruction_count,
        {last_type == FOREVER_IR_V2_TYPE_F64
            ? FOREVER_IR_V2_RETURN_F64 : FOREVER_IR_V2_RETURN_BOOL,
         last_value, 0, 0}
    };
    *out_program = (ForeverIRV2Program){
        FOREVER_IR_V2_VERSION, next_value, block, 1
    };
    free(scratch); free(env.names); free(env.bindings); free(env.mutable_bindings);
    return 1;

fail:
    free(scratch); free(env.names); free(env.bindings); free(env.mutable_bindings);
    return 0;
}
