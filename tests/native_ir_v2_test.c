#include "../native/ir_v2.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { size_t calls; double last_f64; int last_bool; } PrintState;

static int capture_print(const ForeverIRV2Value *value, void *context) {
    PrintState *state = (PrintState *)context;
    state->calls++;
    if (value->type == FOREVER_IR_V2_TYPE_F64) state->last_f64 = value->as.f64;
    else state->last_bool = value->as.boolean;
    return 1;
}

static int reject_print(const ForeverIRV2Value *value, void *context) {
    (void)value; (void)context;
    return 0;
}

static void expect_valid(const ForeverIRV2Program *p) {
    ForeverIRV2Error error;
    if (!forever_ir_v2_verify_structure(p, &error)) {
        fprintf(stderr, "unexpected IR v2 rejection at block %zu: %s\n",
                error.block_index, error.message);
        assert(0);
    }
}

static void expect_invalid(const ForeverIRV2Program *p, const char *message) {
    ForeverIRV2Error error;
    assert(!forever_ir_v2_verify_structure(p, &error));
    if (strstr(error.message, message) == NULL) {
        fprintf(stderr, "expected error containing [%s], got [%s] at block %zu\n",
                message, error.message, error.block_index);
        assert(0);
    }
}


static void run_multiple_typed_join(int condition, double expected_f64,
                                    int expected_bool) {
    const ForeverIRV2Instruction entry[] = {
        {FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, condition ? 1.0 : 0.0}
    };
    const ForeverIRV2Instruction then_code[] = {
        {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 12.0},
        {FOREVER_IR_V2_CONST_BOOL, 2, 0, 0, 1.0}
    };
    const ForeverIRV2Instruction else_code[] = {
        {FOREVER_IR_V2_CONST_F64, 3, 0, 0, 24.0},
        {FOREVER_IR_V2_CONST_BOOL, 4, 0, 0, 0.0}
    };
    const ForeverIRV2Incoming f64_inputs[] = {{10, 1}, {20, 3}};
    const ForeverIRV2Incoming bool_inputs[] = {{10, 2}, {20, 4}};
    const ForeverIRV2BlockParameter parameters[] = {
        {5, FOREVER_IR_V2_TYPE_F64, f64_inputs, 2},
        {6, FOREVER_IR_V2_TYPE_BOOL, bool_inputs, 2}
    };
    const ForeverIRV2Instruction join_code[] = {
        {FOREVER_IR_V2_PRINT_F64, 0, 5, 0, 0.0},
        {FOREVER_IR_V2_PRINT_BOOL, 0, 6, 0, 0.0}
    };
    const ForeverIRV2Block blocks[] = {
        {1, NULL, 0, entry, 1, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
        {10, NULL, 0, then_code, 2, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
        {20, NULL, 0, else_code, 2, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
        {30, parameters, 2, join_code, 2, {FOREVER_IR_V2_RETURN_F64, 5, 0, 0}}
    };
    const ForeverIRV2Program program = {FOREVER_IR_V2_VERSION, 7, blocks, 4};
    ForeverIRV2Value result;
    ForeverIRV2Error error;
    PrintState printed = {0, 0.0, 0};
    assert(forever_ir_v2_verify(&program, &error));
    assert(forever_ir_v2_execute(&program, capture_print, &printed,
                                 32, &result, &error));
    assert(printed.calls == 2);
    assert(printed.last_f64 == expected_f64);
    assert(printed.last_bool == expected_bool);
    assert(result.type == FOREVER_IR_V2_TYPE_F64);
    assert(result.as.f64 == expected_f64);
}

static void test_multiple_typed_join_rejects_bad_edge_type(void) {
    const ForeverIRV2Instruction entry[] = {
        {FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, 1.0}
    };
    const ForeverIRV2Instruction then_code[] = {
        {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 12.0}
    };
    const ForeverIRV2Instruction else_code[] = {
        {FOREVER_IR_V2_CONST_F64, 2, 0, 0, 24.0},
        {FOREVER_IR_V2_CONST_BOOL, 3, 0, 0, 0.0}
    };
    const ForeverIRV2Incoming f64_inputs[] = {{10, 1}, {20, 2}};
    const ForeverIRV2Incoming bool_inputs[] = {{10, 1}, {20, 3}};
    const ForeverIRV2BlockParameter parameters[] = {
        {4, FOREVER_IR_V2_TYPE_F64, f64_inputs, 2},
        {5, FOREVER_IR_V2_TYPE_BOOL, bool_inputs, 2}
    };
    const ForeverIRV2Block blocks[] = {
        {1, NULL, 0, entry, 1, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
        {10, NULL, 0, then_code, 1, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
        {20, NULL, 0, else_code, 2, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
        {30, parameters, 2, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 4, 0, 0}}
    };
    const ForeverIRV2Program program = {FOREVER_IR_V2_VERSION, 6, blocks, 4};
    ForeverIRV2Error error;
    assert(!forever_ir_v2_verify(&program, &error));
    assert(strstr(error.message, "block parameter input type mismatch") != NULL);
}

int main(void) {
    const ForeverIRV2Instruction entry_code[] = {
        {FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, 1.0},
        {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 10.0},
        {FOREVER_IR_V2_CONST_F64, 2, 0, 0, 20.0}
    };
    const ForeverIRV2Incoming merge_inputs[] = {{10, 1}, {20, 2}};
    const ForeverIRV2BlockParameter merge_param[] = {
        {3, FOREVER_IR_V2_TYPE_F64, merge_inputs, 2}
    };
    const ForeverIRV2Block good_blocks[] = {
        {1, NULL, 0, entry_code, 3, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
        {10, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
        {20, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
        {30, merge_param, 1, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 3, 0, 0}}
    };
    const ForeverIRV2Program good = {FOREVER_IR_V2_VERSION, 4, good_blocks, 4};
    expect_valid(&good);
    { ForeverIRV2Error error; assert(forever_ir_v2_verify(&good, &error)); }

    {
        const ForeverIRV2Block duplicate[] = {
            {1, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 1, 0}},
            {1, NULL, 0, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 0, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 1, duplicate, 2};
        expect_invalid(&p, "duplicate block id");
    }
    {
        const ForeverIRV2Block bad_target[] = {
            {1, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 99, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 1, bad_target, 1};
        expect_invalid(&p, "unknown block");
    }
    {
        const ForeverIRV2Incoming missing[] = {{10, 1}};
        const ForeverIRV2BlockParameter param[] = {
            {3, FOREVER_IR_V2_TYPE_F64, missing, 1}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, entry_code, 3, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
            {10, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {20, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {30, param, 1, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 2, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 4, blocks, 4};
        expect_invalid(&p, "one input per predecessor");
    }
    {
        const ForeverIRV2Incoming duplicate[] = {{10, 1}, {10, 2}};
        const ForeverIRV2BlockParameter param[] = {
            {3, FOREVER_IR_V2_TYPE_F64, duplicate, 2}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, entry_code, 3, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
            {10, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {20, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {30, param, 1, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 3, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 4, blocks, 4};
        expect_invalid(&p, "duplicate block parameter predecessor");
    }
    {
        const ForeverIRV2Block unreachable[] = {
            {1, NULL, 0, entry_code, 3, {FOREVER_IR_V2_RETURN_F64, 1, 0, 0}},
            {2, NULL, 0, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 2, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 3, unreachable, 2};
        expect_invalid(&p, "unreachable block");
    }
    {
        const ForeverIRV2Block invalid_term[] = {
            {1, NULL, 0, entry_code, 3, {(ForeverIRV2TerminatorKind)99, 0, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 3, invalid_term, 1};
        expect_invalid(&p, "invalid block terminator");
    }


    {
        const ForeverIRV2Incoming wrong_type[] = {{10, 0}, {20, 2}};
        const ForeverIRV2BlockParameter param[] = {
            {3, FOREVER_IR_V2_TYPE_F64, wrong_type, 2}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, entry_code, 3, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
            {10, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {20, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {30, param, 1, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 3, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 4, blocks, 4};
        ForeverIRV2Error error;
        expect_valid(&p);
        assert(!forever_ir_v2_verify(&p, &error));
        assert(strstr(error.message, "block parameter input type mismatch") != NULL);
    }
    {
        const ForeverIRV2Instruction left_code[] = {
            {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 11.0}
        };
        const ForeverIRV2Instruction right_code[] = {
            {FOREVER_IR_V2_CONST_F64, 2, 0, 0, 22.0}
        };
        const ForeverIRV2Incoming cross_edge[] = {{10, 1}, {20, 1}};
        const ForeverIRV2BlockParameter param[] = {
            {3, FOREVER_IR_V2_TYPE_F64, cross_edge, 2}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, entry_code, 1, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
            {10, NULL, 0, left_code, 1, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {20, NULL, 0, right_code, 1, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {30, param, 1, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 3, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 4, blocks, 4};
        ForeverIRV2Error error;
        expect_valid(&p);
        assert(!forever_ir_v2_verify(&p, &error));
        assert(strstr(error.message, "not available on its predecessor edge") != NULL);
    }
    {
        const ForeverIRV2Instruction ordered_bad[] = {
            {FOREVER_IR_V2_ADD_F64, 1, 2, 2, 0.0},
            {FOREVER_IR_V2_CONST_F64, 2, 0, 0, 4.0}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, ordered_bad, 2, {FOREVER_IR_V2_RETURN_F64, 1, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 3, blocks, 1};
        ForeverIRV2Error error;
        expect_valid(&p);
        assert(!forever_ir_v2_verify(&p, &error));
        assert(strstr(error.message, "not available on this path") != NULL);
    }


    {
        const ForeverIRV2Instruction false_entry[] = {
            {FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, 0.0},
            {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 10.0},
            {FOREVER_IR_V2_CONST_F64, 2, 0, 0, 20.0}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, false_entry, 3, {FOREVER_IR_V2_BRANCH_BOOL, 0, 10, 20}},
            {10, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {20, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 30, 0}},
            {30, merge_param, 1, NULL, 0, {FOREVER_IR_V2_RETURN_F64, 3, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 4, blocks, 4};
        ForeverIRV2Value result;
        ForeverIRV2Error error;
        assert(forever_ir_v2_execute(&good, NULL, NULL, 20, &result, &error));
        assert(result.type == FOREVER_IR_V2_TYPE_F64 && result.as.f64 == 10.0);
        assert(forever_ir_v2_execute(&p, NULL, NULL, 20, &result, &error));
        assert(result.type == FOREVER_IR_V2_TYPE_F64 && result.as.f64 == 20.0);
    }
    {
        const ForeverIRV2Instruction code[] = {
            {FOREVER_IR_V2_CONST_F64, 0, 0, 0, 42.5},
            {FOREVER_IR_V2_PRINT_F64, 0, 0, 0, 0.0}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, code, 2, {FOREVER_IR_V2_RETURN_F64, 0, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 1, blocks, 1};
        ForeverIRV2Value result;
        ForeverIRV2Error error;
        PrintState state = {0, 0.0, 0};
        assert(forever_ir_v2_execute(&p, capture_print, &state, 10, &result, &error));
        assert(state.calls == 1 && state.last_f64 == 42.5);
        assert(!forever_ir_v2_execute(&p, NULL, NULL, 10, &result, &error));
        assert(strstr(error.message, "host callback") != NULL);
        assert(!forever_ir_v2_execute(&p, reject_print, NULL, 10, &result, &error));
        assert(strstr(error.message, "callback failed") != NULL);
    }
    {
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 2, 0}},
            {2, NULL, 0, NULL, 0, {FOREVER_IR_V2_JUMP, 0, 2, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 1, blocks, 2};
        ForeverIRV2Value result;
        ForeverIRV2Error error;
        assert(!forever_ir_v2_execute(&p, NULL, NULL, 3, &result, &error));
        assert(strstr(error.message, "step limit") != NULL);
    }
    {
        const ForeverIRV2Instruction divide_zero[] = {
            {FOREVER_IR_V2_CONST_F64, 0, 0, 0, 9.0},
            {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 0.0},
            {FOREVER_IR_V2_DIV_F64, 2, 0, 1, 0.0}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, divide_zero, 3, {FOREVER_IR_V2_RETURN_F64, 2, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 3, blocks, 1};
        ForeverIRV2Value result;
        ForeverIRV2Error error;
        assert(!forever_ir_v2_execute(&p, NULL, NULL, 10, &result, &error));
        assert(strstr(error.message, "division by zero") != NULL);
    }

    {
        const ForeverIRV2Opcode comparisons[] = {
            FOREVER_IR_V2_EQ_F64, FOREVER_IR_V2_NE_F64,
            FOREVER_IR_V2_LT_F64, FOREVER_IR_V2_LE_F64,
            FOREVER_IR_V2_GT_F64, FOREVER_IR_V2_GE_F64
        };
        const int expected[] = {0, 1, 1, 1, 0, 0};
        for (size_t i = 0; i < sizeof(comparisons) / sizeof(comparisons[0]); ++i) {
            const ForeverIRV2Instruction code[] = {
                {FOREVER_IR_V2_CONST_F64, 0, 0, 0, 2.0},
                {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 3.0},
                {comparisons[i], 2, 0, 1, 0.0}
            };
            const ForeverIRV2Block blocks[] = {
                {1, NULL, 0, code, 3, {FOREVER_IR_V2_RETURN_BOOL, 2, 0, 0}}
            };
            const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 3, blocks, 1};
            ForeverIRV2Value result;
            ForeverIRV2Error error;
            assert(forever_ir_v2_execute(&p, NULL, NULL, 10, &result, &error));
            assert(result.type == FOREVER_IR_V2_TYPE_BOOL);
            assert(result.as.boolean == expected[i]);
        }
    }
    {
        const ForeverIRV2Instruction code[] = {
            {FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, 1.0},
            {FOREVER_IR_V2_CONST_BOOL, 1, 0, 0, 0.0},
            {FOREVER_IR_V2_AND_BOOL, 2, 0, 1, 0.0},
            {FOREVER_IR_V2_OR_BOOL, 3, 0, 1, 0.0},
            {FOREVER_IR_V2_NOT_BOOL, 4, 1, 0, 0.0}
        };
        const ForeverIRV2Block blocks[] = {
            {1, NULL, 0, code, 5, {FOREVER_IR_V2_RETURN_BOOL, 3, 0, 0}}
        };
        const ForeverIRV2Program p = {FOREVER_IR_V2_VERSION, 5, blocks, 1};
        ForeverIRV2Value result;
        ForeverIRV2Error error;
        assert(forever_ir_v2_execute(&p, NULL, NULL, 10, &result, &error));
        assert(result.type == FOREVER_IR_V2_TYPE_BOOL && result.as.boolean == 1);
    }
    {
        ForeverIRV2Instruction lowered_code[64];
        ForeverIRV2Block lowered_block;
        ForeverIRV2Program lowered_program;
        ForeverIRV2Value lowered_result;
        ForeverIRV2Error lowered_error;
        assert(forever_ir_v2_compile_expression("2 + 3 * 4", lowered_code, 64,
                    &lowered_block, &lowered_program, &lowered_error));
        assert(forever_ir_v2_verify(&lowered_program, &lowered_error));
        assert(forever_ir_v2_execute(&lowered_program, NULL, NULL, 32,
                    &lowered_result, &lowered_error));
        assert(lowered_result.type == FOREVER_IR_V2_TYPE_F64);
        assert(lowered_result.as.f64 == 14.0);

        assert(forever_ir_v2_compile_expression("3 < 4 && !(2 == 5)",
                    lowered_code, 64, &lowered_block, &lowered_program,
                    &lowered_error));
        assert(forever_ir_v2_verify(&lowered_program, &lowered_error));
        assert(forever_ir_v2_execute(&lowered_program, NULL, NULL, 32,
                    &lowered_result, &lowered_error));
        assert(lowered_result.type == FOREVER_IR_V2_TYPE_BOOL);
        assert(lowered_result.as.boolean == 1);

        assert(forever_ir_v2_compile_expression("false || (10 >= 10)",
                    lowered_code, 64, &lowered_block, &lowered_program,
                    &lowered_error));
        assert(forever_ir_v2_verify(&lowered_program, &lowered_error));
        assert(forever_ir_v2_execute(&lowered_program, NULL, NULL, 32,
                    &lowered_result, &lowered_error));
        assert(lowered_result.type == FOREVER_IR_V2_TYPE_BOOL);
        assert(lowered_result.as.boolean == 1);

        assert(!forever_ir_v2_compile_expression("2 +", lowered_code, 64,
                    &lowered_block, &lowered_program, &lowered_error));
        assert(lowered_program.blocks == NULL);
        assert(!forever_ir_v2_compile_expression("1 + 2", lowered_code, 1,
                    &lowered_block, &lowered_program, &lowered_error));
    }
    {
        const ForeverIRV2SourceBinding bindings[] = {
            {"x", 0, FOREVER_IR_V2_TYPE_F64},
            {"y", 1, FOREVER_IR_V2_TYPE_F64}
        };
        ForeverIRV2Instruction expression_code[32];
        size_t expression_count = 0;
        uint32_t expression_value = 0, next_value = 0;
        ForeverIRV2Error expression_error;
        assert(forever_ir_v2_compile_f64_expression_with_bindings(
            "x + y * 2", bindings, 2, 2, expression_code, 32,
            &expression_count, &expression_value, &next_value, &expression_error));
        assert(expression_count == 3);
        assert(expression_value == 4 && next_value == 5);
        {
            ForeverIRV2Instruction all_code[34];
            all_code[0] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 0, 0, 0, 5.0};
            all_code[1] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 1, 0, 0, 9.0};
            memcpy(all_code + 2, expression_code, expression_count * sizeof(*expression_code));
            const ForeverIRV2Block blocks[] = {
                {1, NULL, 0, all_code, expression_count + 2,
                 {FOREVER_IR_V2_RETURN_F64, expression_value, 0, 0}}
            };
            const ForeverIRV2Program program = {
                FOREVER_IR_V2_VERSION, next_value, blocks, 1
            };
            ForeverIRV2Value result;
            assert(forever_ir_v2_verify(&program, &expression_error));
            assert(forever_ir_v2_execute(&program, NULL, NULL, 20,
                                         &result, &expression_error));
            assert(result.type == FOREVER_IR_V2_TYPE_F64 && result.as.f64 == 23.0);
        }
        assert(!forever_ir_v2_compile_f64_expression_with_bindings(
            "missing + 1", bindings, 2, 2, expression_code, 32,
            &expression_count, &expression_value, &next_value, &expression_error));
        {
            const ForeverIRV2SourceBinding wrong_type[] = {
                {"flag", 0, FOREVER_IR_V2_TYPE_BOOL}
            };
            assert(!forever_ir_v2_compile_f64_expression_with_bindings(
                "flag + 1", wrong_type, 1, 1, expression_code, 32,
                &expression_count, &expression_value, &next_value, &expression_error));
        }
        assert(!forever_ir_v2_compile_f64_expression_with_bindings(
            "x + 1", bindings, 2, 2, expression_code, 1,
            &expression_count, &expression_value, &next_value, &expression_error));
        assert(expression_count == 0);
    }


    {
        const ForeverIRV2SourceBinding bindings[] = {
            {"enabled", 0, FOREVER_IR_V2_TYPE_BOOL},
            {"ready", 1, FOREVER_IR_V2_TYPE_BOOL}
        };
        ForeverIRV2Instruction expression_code[32];
        size_t expression_count = 0;
        uint32_t expression_value = 0, next_value = 0;
        ForeverIRV2Error expression_error;
        assert(forever_ir_v2_compile_bool_expression_with_bindings(
            "enabled && !(ready || false)", bindings, 2, 2,
            expression_code, 32, &expression_count, &expression_value,
            &next_value, &expression_error));
        assert(expression_count == 4 && expression_value == 5 && next_value == 6);
        {
            ForeverIRV2Instruction all_code[34];
            all_code[0] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, 1.0};
            all_code[1] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_BOOL, 1, 0, 0, 0.0};
            memcpy(all_code + 2, expression_code, expression_count * sizeof(*expression_code));
            const ForeverIRV2Block blocks[] = {
                {1, NULL, 0, all_code, expression_count + 2,
                 {FOREVER_IR_V2_RETURN_BOOL, expression_value, 0, 0}}
            };
            const ForeverIRV2Program program = {FOREVER_IR_V2_VERSION, next_value, blocks, 1};
            ForeverIRV2Value result;
            assert(forever_ir_v2_verify(&program, &expression_error));
            assert(forever_ir_v2_execute(&program, NULL, NULL, 20, &result, &expression_error));
            assert(result.type == FOREVER_IR_V2_TYPE_BOOL && result.as.boolean == 1);
        }
        assert(!forever_ir_v2_compile_bool_expression_with_bindings(
            "missing || true", bindings, 2, 2, expression_code, 32,
            &expression_count, &expression_value, &next_value, &expression_error));
        {
            const ForeverIRV2SourceBinding wrong_type[] = {
                {"count", 0, FOREVER_IR_V2_TYPE_F64}
            };
            assert(!forever_ir_v2_compile_bool_expression_with_bindings(
                "count && true", wrong_type, 1, 1, expression_code, 32,
                &expression_count, &expression_value, &next_value, &expression_error));
        }
        {
            const ForeverIRV2SourceBinding duplicate[] = {
                {"flag", 0, FOREVER_IR_V2_TYPE_BOOL},
                {"flag", 1, FOREVER_IR_V2_TYPE_BOOL}
            };
            assert(!forever_ir_v2_compile_bool_expression_with_bindings(
                "flag", duplicate, 2, 2, expression_code, 32,
                &expression_count, &expression_value, &next_value, &expression_error));
        }
        assert(!forever_ir_v2_compile_bool_expression_with_bindings(
            "enabled && true", bindings, 2, 2, expression_code, 1,
            &expression_count, &expression_value, &next_value, &expression_error));
        assert(expression_count == 0);
    }


    {
        const ForeverIRV2SourceBinding bindings[] = {
            {"x", 0, FOREVER_IR_V2_TYPE_F64},
            {"y", 1, FOREVER_IR_V2_TYPE_F64},
            {"enabled", 2, FOREVER_IR_V2_TYPE_BOOL}
        };
        ForeverIRV2Instruction expression_code[64];
        size_t expression_count = 0;
        uint32_t expression_value = 0, next_value = 0;
        ForeverIRV2Error expression_error;
        assert(forever_ir_v2_compile_bool_expression_with_bindings(
            "enabled && (x + 1.0 <= y * 2) && !(x == y)",
            bindings, 3, 3, expression_code, 64, &expression_count,
            &expression_value, &next_value, &expression_error));
        {
            ForeverIRV2Instruction all_code[68];
            all_code[0] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 0, 0, 0, 2.0};
            all_code[1] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 1, 0, 0, 3.0};
            all_code[2] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_BOOL, 2, 0, 0, 1.0};
            memcpy(all_code + 3, expression_code, expression_count * sizeof(*expression_code));
            const ForeverIRV2Block blocks[] = {
                {1, NULL, 0, all_code, expression_count + 3,
                 {FOREVER_IR_V2_RETURN_BOOL, expression_value, 0, 0}}
            };
            const ForeverIRV2Program program = {
                FOREVER_IR_V2_VERSION, next_value, blocks, 1
            };
            ForeverIRV2Value result;
            assert(forever_ir_v2_verify(&program, &expression_error));
            assert(forever_ir_v2_execute(&program, NULL, NULL, 64, &result, &expression_error));
            assert(result.type == FOREVER_IR_V2_TYPE_BOOL && result.as.boolean == 1);
        }
        assert(!forever_ir_v2_compile_bool_expression_with_bindings(
            "x && true", bindings, 3, 3, expression_code, 64,
            &expression_count, &expression_value, &next_value, &expression_error));
        assert(!forever_ir_v2_compile_bool_expression_with_bindings(
            "x < ", bindings, 3, 3, expression_code, 64,
            &expression_count, &expression_value, &next_value, &expression_error));
    }


    {
        const ForeverIRV2SourceBinding bindings[] = {
            {"x", 0, FOREVER_IR_V2_TYPE_F64},
            {"y", 1, FOREVER_IR_V2_TYPE_F64},
            {"enabled", 2, FOREVER_IR_V2_TYPE_BOOL}
        };
        ForeverIRV2Instruction fragment[64];
        size_t count = 0;
        uint32_t value = 0, next = 0;
        ForeverIRV2Type type = FOREVER_IR_V2_TYPE_BOOL;
        ForeverIRV2Error error;

        assert(forever_ir_v2_compile_typed_expression_with_bindings(
            "x + y * 2", bindings, 3, 3, fragment, 64, &count,
            &value, &next, &type, &error));
        assert(type == FOREVER_IR_V2_TYPE_F64);
        assert(value == 5 && next == 6 && count == 3);
        {
            ForeverIRV2Instruction code[67];
            code[0] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 0, 0, 0, 5.0};
            code[1] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 1, 0, 0, 9.0};
            code[2] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_BOOL, 2, 0, 0, 1.0};
            memcpy(code + 3, fragment, count * sizeof(*fragment));
            const ForeverIRV2Block blocks[] = {
                {1, NULL, 0, code, count + 3,
                 {FOREVER_IR_V2_RETURN_F64, value, 0, 0}}
            };
            const ForeverIRV2Program program = {FOREVER_IR_V2_VERSION, next, blocks, 1};
            ForeverIRV2Value result;
            assert(forever_ir_v2_verify(&program, &error));
            assert(forever_ir_v2_execute(&program, NULL, NULL, 20, &result, &error));
            assert(result.type == FOREVER_IR_V2_TYPE_F64 && result.as.f64 == 23.0);
        }

        assert(forever_ir_v2_compile_typed_expression_with_bindings(
            "enabled && (x + 1 <= y * 2)", bindings, 3, 3, fragment, 64,
            &count, &value, &next, &type, &error));
        assert(type == FOREVER_IR_V2_TYPE_BOOL);
        {
            ForeverIRV2Instruction code[67];
            code[0] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 0, 0, 0, 2.0};
            code[1] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 1, 0, 0, 3.0};
            code[2] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_BOOL, 2, 0, 0, 1.0};
            memcpy(code + 3, fragment, count * sizeof(*fragment));
            const ForeverIRV2Block blocks[] = {
                {1, NULL, 0, code, count + 3,
                 {FOREVER_IR_V2_RETURN_BOOL, value, 0, 0}}
            };
            const ForeverIRV2Program program = {FOREVER_IR_V2_VERSION, next, blocks, 1};
            ForeverIRV2Value result;
            assert(forever_ir_v2_verify(&program, &error));
            assert(forever_ir_v2_execute(&program, NULL, NULL, 20, &result, &error));
            assert(result.type == FOREVER_IR_V2_TYPE_BOOL && result.as.boolean == 1);
        }

        fragment[0] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 99, 0, 0, 99.0};
        assert(!forever_ir_v2_compile_typed_expression_with_bindings(
            "unknown + 1", bindings, 3, 3, fragment, 64, &count,
            &value, &next, &type, &error));
        assert(count == 0 && value == 0 && next == 3);
        assert(fragment[0].dst == 99); /* Failed compilation publishes no partial output. */
    }


    {
        ForeverIRV2Instruction code[64];
        ForeverIRV2Block block;
        ForeverIRV2Program program;
        ForeverIRV2Value result;
        ForeverIRV2Error error;
        PrintState printed = {0, 0.0, 0};
        const char *source =
            "var x = 2\n"
            "let enabled = true\n"
            "x = x * 3\n"
            "print x\n"
            "print enabled && (x >= 6) // typed output\n";
        if (!forever_ir_v2_compile_statements(source, code, 64,
                                                &block, &program, &error)) {
            fprintf(stderr, "IR v2 statement compile diagnostic: %s\\n", error.message);
            assert(0);
        }
        assert(forever_ir_v2_verify(&program, &error));
        assert(forever_ir_v2_execute(&program, capture_print, &printed,
                                     100, &result, &error));
        assert(printed.calls == 2);
        assert(printed.last_f64 == 6.0 && printed.last_bool == 1);
        assert(result.type == FOREVER_IR_V2_TYPE_BOOL && result.as.boolean == 1);
    }
    {
        ForeverIRV2Instruction code[32];
        ForeverIRV2Block block;
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        const char *source =
            "var ready = false; ready = !ready; print ready";
        ForeverIRV2Value result;
        PrintState printed = {0, 0.0, 0};
        assert(forever_ir_v2_compile_statements(source, code, 32,
                                                &block, &program, &error));
        assert(forever_ir_v2_verify(&program, &error));
        assert(forever_ir_v2_execute(&program, capture_print, &printed,
                                     40, &result, &error));
        assert(printed.calls == 1 && printed.last_bool == 1);
        assert(result.type == FOREVER_IR_V2_TYPE_BOOL && result.as.boolean == 1);
    }
    {
        ForeverIRV2Instruction code[16];
        ForeverIRV2Block block;
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        assert(!forever_ir_v2_compile_statements(
            "let fixed = 1\nfixed = 2", code, 16, &block, &program, &error));
        assert(strstr(error.message, "immutable") != NULL);
        assert(block.instructions == NULL && program.blocks == NULL);
        assert(!forever_ir_v2_compile_statements(
            "var changing = 1\nchanging = true", code, 16,
            &block, &program, &error));
        assert(strstr(error.message, "changes the variable's type") != NULL);
        assert(!forever_ir_v2_compile_statements(
            "print missing", code, 16, &block, &program, &error));
        assert(strstr(error.message, "unknown") != NULL);
        assert(!forever_ir_v2_compile_statements(
            "let duplicate = 1\nlet duplicate = 2", code, 16,
            &block, &program, &error));
        assert(strstr(error.message, "duplicate") != NULL);
        assert(!forever_ir_v2_compile_statements(
            "if true\nprint 1", code, 16, &block, &program, &error));
        assert(strstr(error.message, "expected let") != NULL);
    }
    {
        ForeverIRV2Instruction code[1];
        ForeverIRV2Block block;
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        code[0] = (ForeverIRV2Instruction){FOREVER_IR_V2_CONST_F64, 77, 0, 0, 77.0};
        assert(!forever_ir_v2_compile_statements(
            "let x = 1\nprint x", code, 1, &block, &program, &error));
        assert(strstr(error.message, "buffer is too small") != NULL);
        assert(code[0].dst == 77); /* Compilation failure does not publish partial IR. */
        assert(block.instructions == NULL && program.blocks == NULL);
    }

    run_multiple_typed_join(1, 12.0, 1);
    run_multiple_typed_join(0, 24.0, 0);
    test_multiple_typed_join_rejects_bad_edge_type();

    puts("native IR v2 verifier and executor tests passed");
    return 0;
}
