#include "../native/ir_v2_compiler_context.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    ForeverIRV2CompilerContext context;
    ForeverIRV2SourceSymbol symbols[8];
    ForeverIRV2SourceScope scopes[4];
    ForeverIRV2Error error;
    uint32_t outer_id = UINT32_MAX, inner_id = UINT32_MAX;
    uint32_t read_value = UINT32_MAX;
    ForeverIRV2Type read_type = FOREVER_IR_V2_TYPE_BOOL;
    const ForeverIRV2SourceSymbol *found;

    assert(forever_ir_v2_context_init(&context, symbols, 8, scopes, 4, &error));
    assert(!forever_ir_v2_context_pop_scope(&context, &error));
    assert(strstr(error.message, "root") != NULL);

    assert(forever_ir_v2_context_declare(
        &context, "score", FOREVER_IR_V2_TYPE_F64, 1, 1, 7,
        (ForeverIRV2SourceSpan){0, 12}, &outer_id, &error));
    assert(outer_id == 0);
    found = forever_ir_v2_context_lookup(&context, "score");
    assert(found && found->id == outer_id && found->current_value_id == 7);
    assert(forever_ir_v2_context_read(
        &context, "score", (ForeverIRV2SourceSpan){12, 17},
        &read_value, &read_type, &error));
    assert(read_value == 7 && read_type == FOREVER_IR_V2_TYPE_F64);

    assert(!forever_ir_v2_context_declare(
        &context, "score", FOREVER_IR_V2_TYPE_BOOL, 1, 1, 8,
        (ForeverIRV2SourceSpan){13, 30}, NULL, &error));
    assert(strstr(error.message, "duplicate") != NULL);

    assert(forever_ir_v2_context_push_scope(&context, &error));
    assert(forever_ir_v2_context_declare(
        &context, "score", FOREVER_IR_V2_TYPE_BOOL, 1, 1, 9,
        (ForeverIRV2SourceSpan){31, 48}, &inner_id, &error));
    assert(inner_id == 1);
    found = forever_ir_v2_context_lookup(&context, "score");
    assert(found && found->id == inner_id &&
           found->type == FOREVER_IR_V2_TYPE_BOOL);

    assert(forever_ir_v2_context_assign(
        &context, "score", FOREVER_IR_V2_TYPE_BOOL, 10,
        (ForeverIRV2SourceSpan){49, 60}, &error));
    assert(forever_ir_v2_context_read(
        &context, "score", (ForeverIRV2SourceSpan){60, 65},
        &read_value, &read_type, &error));
    assert(read_value == 10 && read_type == FOREVER_IR_V2_TYPE_BOOL);

    assert(forever_ir_v2_context_pop_scope(&context, &error));
    found = forever_ir_v2_context_lookup(&context, "score");
    assert(found && found->id == outer_id &&
           found->type == FOREVER_IR_V2_TYPE_F64 &&
           found->current_value_id == 7);

    assert(!forever_ir_v2_context_assign(
        &context, "score", FOREVER_IR_V2_TYPE_BOOL, 11,
        (ForeverIRV2SourceSpan){61, 70}, &error));
    assert(strstr(error.message, "type") != NULL);

    assert(forever_ir_v2_context_declare(
        &context, "constant", FOREVER_IR_V2_TYPE_F64, 0, 1, 12,
        (ForeverIRV2SourceSpan){71, 90}, NULL, &error));
    assert(!forever_ir_v2_context_assign(
        &context, "constant", FOREVER_IR_V2_TYPE_F64, 13,
        (ForeverIRV2SourceSpan){91, 100}, &error));
    assert(strstr(error.message, "immutable") != NULL);

    assert(forever_ir_v2_context_declare(
        &context, "pending", FOREVER_IR_V2_TYPE_F64, 1, 0, 0,
        (ForeverIRV2SourceSpan){101, 118}, NULL, &error));
    assert(!forever_ir_v2_context_read(
        &context, "pending", (ForeverIRV2SourceSpan){119, 126},
        &read_value, &read_type, &error));
    assert(strstr(error.message, "before initialization") != NULL);
    assert(forever_ir_v2_context_assign(
        &context, "pending", FOREVER_IR_V2_TYPE_F64, 21,
        (ForeverIRV2SourceSpan){127, 138}, &error));
    assert(forever_ir_v2_context_read(
        &context, "pending", (ForeverIRV2SourceSpan){139, 146},
        &read_value, &read_type, &error));
    assert(read_value == 21 && read_type == FOREVER_IR_V2_TYPE_F64);

    /* An uninitialized inner declaration must shadow an initialized outer one. */
    assert(forever_ir_v2_context_push_scope(&context, &error));
    assert(forever_ir_v2_context_declare(
        &context, "score", FOREVER_IR_V2_TYPE_F64, 1, 0, 0,
        (ForeverIRV2SourceSpan){147, 164}, NULL, &error));
    assert(!forever_ir_v2_context_read(
        &context, "score", (ForeverIRV2SourceSpan){165, 170},
        &read_value, &read_type, &error));
    assert(strstr(error.message, "before initialization") != NULL);
    assert(forever_ir_v2_context_pop_scope(&context, &error));

    /* A live binding uninitialized on both paths remains uninitialized. */
    assert(forever_ir_v2_context_declare(
        &context, "later", FOREVER_IR_V2_TYPE_F64, 1, 0, 0,
        (ForeverIRV2SourceSpan){171, 180}, NULL, &error));

    assert(!forever_ir_v2_context_declare(
        &context, "not-valid!", FOREVER_IR_V2_TYPE_F64, 1, 1, 0,
        (ForeverIRV2SourceSpan){147, 158}, NULL, &error));
    assert(strstr(error.message, "identifier") != NULL);
    assert(forever_ir_v2_context_lookup(&context, "missing") == NULL);

    {
        ForeverIRV2CompilerContext small;
        ForeverIRV2SourceSymbol one_symbol[1];
        ForeverIRV2SourceScope one_scope[1];
        assert(forever_ir_v2_context_init(&small, one_symbol, 1,
                                         one_scope, 1, &error));
        assert(forever_ir_v2_context_push_scope(&small, &error) == 0);
        assert(strstr(error.message, "scope capacity") != NULL);
        assert(forever_ir_v2_context_declare(
            &small, "x", FOREVER_IR_V2_TYPE_F64, 1, 1, 1,
            (ForeverIRV2SourceSpan){0, 1}, NULL, &error));
        assert(!forever_ir_v2_context_declare(
            &small, "y", FOREVER_IR_V2_TYPE_F64, 1, 1, 2,
            (ForeverIRV2SourceSpan){2, 3}, NULL, &error));
        assert(strstr(error.message, "symbol capacity") != NULL);
    }


    /*
     * Sibling branches start from independent copies of one baseline. Mutating
     * the then context must not change the else context or the parent.
     */
    {
        ForeverIRV2CompilerContext then_context, else_context;
        ForeverIRV2SourceSymbol then_symbols[8], else_symbols[8];
        ForeverIRV2SourceScope then_scopes[4], else_scopes[4];
        uint32_t then_value = 0, else_value = 0;
        ForeverIRV2Type then_type, else_type;
        assert(forever_ir_v2_context_clone(
            &then_context, then_symbols, 8, then_scopes, 4,
            &context, &error));
        assert(forever_ir_v2_context_clone(
            &else_context, else_symbols, 8, else_scopes, 4,
            &context, &error));
        assert(forever_ir_v2_context_assign(
            &then_context, "score", FOREVER_IR_V2_TYPE_F64, 31,
            (ForeverIRV2SourceSpan){171, 180}, &error));
        assert(forever_ir_v2_context_assign(
            &else_context, "score", FOREVER_IR_V2_TYPE_F64, 42,
            (ForeverIRV2SourceSpan){181, 190}, &error));
        assert(forever_ir_v2_context_read(
            &then_context, "score", (ForeverIRV2SourceSpan){191, 196},
            &then_value, &then_type, &error));
        assert(forever_ir_v2_context_read(
            &else_context, "score", (ForeverIRV2SourceSpan){197, 202},
            &else_value, &else_type, &error));
        assert(then_value == 31 && else_value == 42);
        assert(then_type == FOREVER_IR_V2_TYPE_F64 &&
               else_type == FOREVER_IR_V2_TYPE_F64);
        assert(forever_ir_v2_context_read(
            &context, "score", (ForeverIRV2SourceSpan){203, 208},
            &read_value, &read_type, &error));
        assert(read_value == 7);
        assert(forever_ir_v2_context_push_scope(&then_context, &error));
        assert(forever_ir_v2_context_declare(
            &then_context, "branch_only", FOREVER_IR_V2_TYPE_BOOL, 1, 1, 99,
            (ForeverIRV2SourceSpan){209, 228}, NULL, &error));
        assert(forever_ir_v2_context_lookup(&then_context, "branch_only"));
        assert(!forever_ir_v2_context_lookup(&else_context, "branch_only"));
        assert(!forever_ir_v2_context_clone(
            &then_context, then_symbols, 1, then_scopes, 1,
            &context, &error));
        assert(strstr(error.message, "capacity") != NULL);

        uint32_t joins[8] = {501, 502, 503, 504, 505, 506, 507, 508};
        uint32_t merged = 0;
        ForeverIRV2Type merged_type;
        {
            assert(forever_ir_v2_context_merge(
                &context, &then_context, &else_context, joins, 8, &error));
            assert(forever_ir_v2_context_read(
                &context, "score", (ForeverIRV2SourceSpan){229, 234},
                &merged, &merged_type, &error));
            assert(merged == 501 && merged_type == FOREVER_IR_V2_TYPE_F64);
            assert(!context.symbols[5].initialized);
            assert(forever_ir_v2_context_read(
                &context, "pending", (ForeverIRV2SourceSpan){235, 242},
                &merged, &merged_type, &error));
            assert(merged == 504);
            /* Exited-scope symbols retain their historical state. */
            assert(context.symbols[1].current_value_id == 10);
            assert(context.symbols[4].initialized == 0);
        }
        {
            uint32_t duplicate_joins[8] = {900, 901, 900, 903, 904, 905, 906, 907};
            uint32_t unchanged = 0;
            assert(!forever_ir_v2_context_merge(
                &context, &then_context, &else_context,
                duplicate_joins, 8, &error));
            assert(strstr(error.message, "unique") != NULL);
            assert(forever_ir_v2_context_read(
                &context, "score", (ForeverIRV2SourceSpan){249, 254},
                &unchanged, &merged_type, &error));
            assert(unchanged == 501);
        }
        {
            uint32_t stale_join[8] = {31, 911, 912, 913, 914, 915, 916, 917};
            uint32_t unchanged = 0;
            assert(!forever_ir_v2_context_merge(
                &context, &then_context, &else_context,
                stale_join, 8, &error));
            assert(strstr(error.message, "fresh") != NULL);
            assert(forever_ir_v2_context_read(
                &context, "score", (ForeverIRV2SourceSpan){255, 260},
                &unchanged, &merged_type, &error));
            assert(unchanged == 501);
        }
        {
            ForeverIRV2CompilerContext bad_else;
            ForeverIRV2SourceSymbol bad_else_symbols[8];
            ForeverIRV2SourceScope bad_else_scopes[4];
            uint32_t before_failure = 0;
            assert(forever_ir_v2_context_clone(
                &bad_else, bad_else_symbols, 8, bad_else_scopes, 4,
                &context, &error));
            bad_else_symbols[2].initialized = 0;
            assert(!forever_ir_v2_context_merge(
                &context, &then_context, &bad_else, joins, 8, &error));
            assert(strstr(error.message, "only one branch") != NULL);
            assert(forever_ir_v2_context_read(
                &context, "score", (ForeverIRV2SourceSpan){243, 248},
                &before_failure, &merged_type, &error));
            assert(before_failure == 501);
        }
    }

    /*
     * A non-root parent environment merges both its own bindings and bindings
     * in active ancestor scopes. A declaration local to only one branch does
     * not become visible in the parent.
     */
    {
        ForeverIRV2CompilerContext parent, then_context, else_context;
        ForeverIRV2SourceSymbol parent_symbols[8], then_symbols[8], else_symbols[8];
        ForeverIRV2SourceScope parent_scopes[4], then_scopes[4], else_scopes[4];
        uint32_t joins[8] = {70, 71, 72, 73, 74, 75, 76, 77};
        uint32_t value = 0;
        ForeverIRV2Type type;
        assert(forever_ir_v2_context_init(
            &parent, parent_symbols, 8, parent_scopes, 4, &error));
        assert(forever_ir_v2_context_declare(
            &parent, "outer", FOREVER_IR_V2_TYPE_F64, 1, 1, 10,
            (ForeverIRV2SourceSpan){0, 5}, NULL, &error));
        assert(forever_ir_v2_context_push_scope(&parent, &error));
        assert(forever_ir_v2_context_declare(
            &parent, "inner", FOREVER_IR_V2_TYPE_BOOL, 1, 1, 11,
            (ForeverIRV2SourceSpan){6, 11}, NULL, &error));
        assert(forever_ir_v2_context_clone(
            &then_context, then_symbols, 8, then_scopes, 4, &parent, &error));
        assert(forever_ir_v2_context_clone(
            &else_context, else_symbols, 8, else_scopes, 4, &parent, &error));
        assert(forever_ir_v2_context_assign(
            &then_context, "outer", FOREVER_IR_V2_TYPE_F64, 20,
            (ForeverIRV2SourceSpan){12, 17}, &error));
        assert(forever_ir_v2_context_assign(
            &else_context, "outer", FOREVER_IR_V2_TYPE_F64, 30,
            (ForeverIRV2SourceSpan){18, 23}, &error));
        assert(forever_ir_v2_context_assign(
            &then_context, "inner", FOREVER_IR_V2_TYPE_BOOL, 21,
            (ForeverIRV2SourceSpan){24, 29}, &error));
        assert(forever_ir_v2_context_assign(
            &else_context, "inner", FOREVER_IR_V2_TYPE_BOOL, 31,
            (ForeverIRV2SourceSpan){30, 35}, &error));
        assert(forever_ir_v2_context_push_scope(&then_context, &error));
        assert(forever_ir_v2_context_declare(
            &then_context, "branch_local", FOREVER_IR_V2_TYPE_BOOL, 1, 1, 99,
            (ForeverIRV2SourceSpan){36, 48}, NULL, &error));
        assert(forever_ir_v2_context_merge(
            &parent, &then_context, &else_context, joins, 8, &error));
        assert(forever_ir_v2_context_read(
            &parent, "outer", (ForeverIRV2SourceSpan){49, 54},
            &value, &type, &error));
        assert(value == 70 && type == FOREVER_IR_V2_TYPE_F64);
        assert(forever_ir_v2_context_read(
            &parent, "inner", (ForeverIRV2SourceSpan){55, 60},
            &value, &type, &error));
        assert(value == 71 && type == FOREVER_IR_V2_TYPE_BOOL);
        assert(forever_ir_v2_context_lookup(&parent, "branch_local") == NULL);
        assert(forever_ir_v2_context_pop_scope(&parent, &error));
        assert(forever_ir_v2_context_read(
            &parent, "outer", (ForeverIRV2SourceSpan){61, 66},
            &value, &type, &error));
        assert(value == 70);
    }

    puts("native IR v2 compiler context tests passed");
    return 0;
}
