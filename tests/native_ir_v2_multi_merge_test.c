#include "../native/ir_v2.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    size_t count;
    ForeverIRV2Value values[4];
} MultiCapture;

static int capture_multi(const ForeverIRV2Value *value, void *context) {
    MultiCapture *capture = (MultiCapture *)context;
    assert(capture->count < 4);
    capture->values[capture->count++] = *value;
    return 1;
}

static void run_multi(const char *source, double expected_f64, int expected_bool) {
    ForeverIRV2Instruction instructions[128];
    ForeverIRV2Block blocks[4];
    ForeverIRV2BlockParameter parameters[4];
    ForeverIRV2Incoming incoming[8];
    ForeverIRV2Program program;
    ForeverIRV2Value result;
    ForeverIRV2Error error;
    MultiCapture printed = {0};
    assert(forever_ir_v2_compile_if_else_merge_bindings(
        source, instructions, 128, blocks, 4, parameters, 4,
        incoming, 8, &program, &error));
    assert(forever_ir_v2_verify(&program, &error));
    assert(program.block_count == 4);
    assert(blocks[3].parameter_count == 2);
    assert(parameters[0].type == FOREVER_IR_V2_TYPE_F64);
    assert(parameters[1].type == FOREVER_IR_V2_TYPE_BOOL);
    assert(parameters[0].incoming_count == 2);
    assert(parameters[1].incoming_count == 2);
    assert(incoming[0].predecessor_block_id == 1);
    assert(incoming[1].predecessor_block_id == 2);
    assert(incoming[2].predecessor_block_id == 1);
    assert(incoming[3].predecessor_block_id == 2);
    assert(forever_ir_v2_execute(&program, capture_multi, &printed, 128, &result, &error));
    assert(printed.count == 2);
    assert(printed.values[0].type == FOREVER_IR_V2_TYPE_F64);
    assert(printed.values[0].as.f64 == expected_f64);
    assert(printed.values[1].type == FOREVER_IR_V2_TYPE_BOOL);
    assert(printed.values[1].as.boolean == expected_bool);
    assert(result.type == FOREVER_IR_V2_TYPE_BOOL);
    assert(result.as.boolean == expected_bool);
}


static void expect_atomic_capacity_failure(const char *source,
                                           size_t instruction_capacity,
                                           size_t block_capacity,
                                           size_t parameter_capacity,
                                           size_t incoming_capacity) {
    ForeverIRV2Instruction instructions[64], before_instructions[64];
    ForeverIRV2Block blocks[4];
    ForeverIRV2BlockParameter parameters[4], before_parameters[4];
    ForeverIRV2Incoming incoming[8], before_incoming[8];
    ForeverIRV2Program program;
    ForeverIRV2Error error;
    memset(instructions, 0xA5, sizeof(instructions));
    memset(parameters, 0x5A, sizeof(parameters));
    memset(incoming, 0x3C, sizeof(incoming));
    memcpy(before_instructions, instructions, sizeof(instructions));
    memcpy(before_parameters, parameters, sizeof(parameters));
    memcpy(before_incoming, incoming, sizeof(incoming));
    memset(blocks, 0x7E, sizeof(blocks));
    memset(&program, 0x6D, sizeof(program));
    assert(!forever_ir_v2_compile_if_else_merge_bindings(
        source, instructions, instruction_capacity, blocks, block_capacity,
        parameters, parameter_capacity, incoming, incoming_capacity,
        &program, &error));
    assert(memcmp(instructions, before_instructions, sizeof(instructions)) == 0);
    assert(memcmp(parameters, before_parameters, sizeof(parameters)) == 0);
    assert(memcmp(incoming, before_incoming, sizeof(incoming)) == 0);
    assert(program.blocks == NULL);
    for (size_t i = 0; i < block_capacity && i < 4; ++i) {
        assert(blocks[i].instructions == NULL);
        assert(blocks[i].parameters == NULL);
        assert(blocks[i].instruction_count == 0);
        assert(blocks[i].parameter_count == 0);
    }
}

int main(void) {
    run_multi(
        "var x = 10; var flag = true; "
        "if (flag && x > 5) { x = x + 2; flag = false; } "
        "else { x = x + 5; } print x; print flag",
        12.0, 0);
    run_multi(
        "var x = 10; var flag = false; "
        "if (flag && x > 5) { x = x + 2; } "
        "else { x = x + 5; flag = true; } print x; print flag",
        15.0, 1);
    run_multi(
        "var x = 10; var flag = true; "
        "if (flag) { } else { x = x + 1; } print x; print flag",
        10.0, 1);
    run_multi(
        "var x = 10; var flag = true; "
        "if (flag) { x = x + 1; x = x + 2; flag = x > 12; } "
        "else { x = x + 5; } print x; print flag",
        13.0, 1);
    run_multi(
        "var x = 10; var flag = true; "
        "if (flag) { x = x + 2; } print x; print flag",
        12.0, 1);
    run_multi(
        "var x = 10; var flag = false; "
        "if (flag) { x = x + 2; } print x; print flag",
        10.0, 0);

    {
        ForeverIRV2Instruction instructions[64], before_instructions[64];
        ForeverIRV2Block blocks[4];
        ForeverIRV2BlockParameter parameters[2], before_parameters[2];
        ForeverIRV2Incoming incoming[4], before_incoming[4];
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        const char *bad =
            "var x = 1; var flag = true; "
            "if (flag) { x = true; } else { x = 2; } "
            "print x; print flag";
        memset(instructions, 0xA5, sizeof(instructions));
        memset(parameters, 0x5A, sizeof(parameters));
        memset(incoming, 0x3C, sizeof(incoming));
        memcpy(before_instructions, instructions, sizeof(instructions));
        memcpy(before_parameters, parameters, sizeof(parameters));
        memcpy(before_incoming, incoming, sizeof(incoming));
        memset(blocks, 0x7E, sizeof(blocks));
        memset(&program, 0x6D, sizeof(program));
        assert(!forever_ir_v2_compile_if_else_merge_bindings(
            bad, instructions, 64, blocks, 4, parameters, 2,
            incoming, 4, &program, &error));
        assert(memcmp(instructions, before_instructions, sizeof(instructions)) == 0);
        assert(memcmp(parameters, before_parameters, sizeof(parameters)) == 0);
        assert(memcmp(incoming, before_incoming, sizeof(incoming)) == 0);
        assert(program.blocks == NULL);
        for (size_t i = 0; i < 4; ++i) {
            assert(blocks[i].instructions == NULL);
            assert(blocks[i].parameters == NULL);
            assert(blocks[i].instruction_count == 0);
            assert(blocks[i].parameter_count == 0);
        }
    }

    {
        ForeverIRV2Instruction instructions[64], before_instructions[64];
        ForeverIRV2Block blocks[4];
        ForeverIRV2BlockParameter parameters[2], before_parameters[2];
        ForeverIRV2Incoming incoming[4], before_incoming[4];
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        const char *source =
            "var x = 1; var flag = true; "
            "if (flag) { x = 2; } else { x = 3; } "
            "print x; print flag";
        memset(instructions, 0xA5, sizeof(instructions));
        memset(parameters, 0x5A, sizeof(parameters));
        memset(incoming, 0x3C, sizeof(incoming));
        memcpy(before_instructions, instructions, sizeof(instructions));
        memcpy(before_parameters, parameters, sizeof(parameters));
        memcpy(before_incoming, incoming, sizeof(incoming));
        memset(blocks, 0x7E, sizeof(blocks));
        memset(&program, 0x6D, sizeof(program));
        assert(!forever_ir_v2_compile_if_else_merge_bindings(
            source, instructions, 64, blocks, 4, parameters, 2,
            incoming, 3, &program, &error));
        assert(memcmp(instructions, before_instructions, sizeof(instructions)) == 0);
        assert(memcmp(parameters, before_parameters, sizeof(parameters)) == 0);
        assert(memcmp(incoming, before_incoming, sizeof(incoming)) == 0);
        assert(program.blocks == NULL);
    }


    {
        ForeverIRV2Instruction instructions[128];
        ForeverIRV2Block blocks[4];
        ForeverIRV2BlockParameter parameters[4];
        ForeverIRV2Incoming incoming[8];
        ForeverIRV2Program program;
        ForeverIRV2Value result;
        ForeverIRV2Error error;
        MultiCapture printed = {0};
        assert(forever_ir_v2_compile_if_else_merge_bindings(
            "var x = 10; var flag = true; if (flag) { x = 12; } else { x = 15; } print flag; print x",
            instructions, 128, blocks, 4, parameters, 4, incoming, 8, &program, &error));
        assert(forever_ir_v2_execute(&program, capture_multi, &printed, 128, &result, &error));
        assert(printed.count == 2);
        assert(printed.values[0].type == FOREVER_IR_V2_TYPE_BOOL);
        assert(printed.values[0].as.boolean == 1);
        assert(printed.values[1].type == FOREVER_IR_V2_TYPE_F64);
        assert(printed.values[1].as.f64 == 12.0);
        assert(result.type == FOREVER_IR_V2_TYPE_F64);
        assert(result.as.f64 == 12.0);
    }


    {
        const char *source =
            "var x = 1; var flag = true; "
            "if (flag) { x = 2; } else { x = 3; } "
            "print x; print flag";
        expect_atomic_capacity_failure(source, 1, 4, 2, 4);
        expect_atomic_capacity_failure(source, 64, 3, 2, 4);
        expect_atomic_capacity_failure(source, 64, 4, 1, 4);
        expect_atomic_capacity_failure(source, 64, 4, 2, 3);
    }

    puts("native IR v2 multi-binding merge tests passed");
    return 0;
}
