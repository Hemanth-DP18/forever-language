#include "../native/ir_v2.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { size_t calls; double last; } Capture;
static int capture(const ForeverIRV2Value *value, void *context) {
    Capture *c = (Capture *)context;
    assert(value->type == FOREVER_IR_V2_TYPE_F64);
    c->last = value->as.f64;
    ++c->calls;
    return 1;
}

static void run(const char *source, double expected) {
    ForeverIRV2Instruction instructions[64];
    ForeverIRV2Block blocks[4];
    ForeverIRV2BlockParameter parameters[1];
    ForeverIRV2Incoming incoming[2];
    ForeverIRV2Program program;
    ForeverIRV2Value result;
    ForeverIRV2Error error;
    Capture printed = {0, 0.0};
    assert(forever_ir_v2_compile_if_else_merge_f64(
        source, instructions, 64, blocks, 4, parameters, 1,
        incoming, 2, &program, &error));
    assert(forever_ir_v2_verify(&program, &error));
    assert(program.block_count == 4);
    assert(blocks[3].parameter_count == 1);
    assert(parameters[0].incoming_count == 2);
    assert(incoming[0].predecessor_block_id == 1);
    assert(incoming[1].predecessor_block_id == 2);
    assert(forever_ir_v2_execute(&program, capture, &printed, 64, &result, &error));
    assert(printed.calls == 1);
    assert(printed.last == expected);
    assert(result.type == FOREVER_IR_V2_TYPE_F64);
    assert(result.as.f64 == expected);
}


typedef struct { size_t calls; int last; } BoolCapture;
static int capture_bool(const ForeverIRV2Value *value, void *context) {
    BoolCapture *c = (BoolCapture *)context;
    assert(value->type == FOREVER_IR_V2_TYPE_BOOL);
    c->last = value->as.boolean;
    ++c->calls;
    return 1;
}

static void run_bool_join(int condition, int then_value, int else_value, int expected) {
    ForeverIRV2Instruction instructions[3] = {
        {FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, (double)condition},
        {FOREVER_IR_V2_CONST_BOOL, 1, 0, 0, (double)then_value},
        {FOREVER_IR_V2_CONST_BOOL, 2, 0, 0, (double)else_value}
    };
    ForeverIRV2Incoming incoming[2] = {{1, 1}, {2, 2}};
    ForeverIRV2BlockParameter parameter = {3, FOREVER_IR_V2_TYPE_BOOL, incoming, 2};
    ForeverIRV2Block blocks[4] = {
        {0, NULL, 0, &instructions[0], 1, {FOREVER_IR_V2_BRANCH_BOOL, 0, 1, 2}},
        {1, NULL, 0, &instructions[1], 1, {FOREVER_IR_V2_JUMP, 0, 3, 0}},
        {2, NULL, 0, &instructions[2], 1, {FOREVER_IR_V2_JUMP, 0, 3, 0}},
        {3, &parameter, 1, NULL, 0, {FOREVER_IR_V2_RETURN_BOOL, 3, 0, 0}}
    };
    ForeverIRV2Program program = {FOREVER_IR_V2_VERSION, 4, blocks, 4};
    ForeverIRV2Value result;
    ForeverIRV2Error error;
    BoolCapture printed = {0, 0};
    /* Add a print in the join block before returning the merged BOOL. */
    ForeverIRV2Instruction join_instruction = {FOREVER_IR_V2_PRINT_BOOL, 0, 3, 0, 0.0};
    blocks[3].instructions = &join_instruction;
    blocks[3].instruction_count = 1;
    assert(forever_ir_v2_verify(&program, &error));
    assert(forever_ir_v2_execute(&program, capture_bool, &printed, 32, &result, &error));
    assert(printed.calls == 1);
    assert(printed.last == expected);
    assert(result.type == FOREVER_IR_V2_TYPE_BOOL);
    assert(result.as.boolean == expected);
}

static void test_bool_block_parameter_rejects_wrong_input_type(void) {
    ForeverIRV2Instruction instructions[3] = {
        {FOREVER_IR_V2_CONST_BOOL, 0, 0, 0, 1.0},
        {FOREVER_IR_V2_CONST_F64, 1, 0, 0, 2.0},
        {FOREVER_IR_V2_CONST_BOOL, 2, 0, 0, 0.0}
    };
    ForeverIRV2Incoming incoming[2] = {{1, 1}, {2, 2}};
    ForeverIRV2BlockParameter parameter = {3, FOREVER_IR_V2_TYPE_BOOL, incoming, 2};
    ForeverIRV2Block blocks[4] = {
        {0, NULL, 0, &instructions[0], 1, {FOREVER_IR_V2_BRANCH_BOOL, 0, 1, 2}},
        {1, NULL, 0, &instructions[1], 1, {FOREVER_IR_V2_JUMP, 0, 3, 0}},
        {2, NULL, 0, &instructions[2], 1, {FOREVER_IR_V2_JUMP, 0, 3, 0}},
        {3, &parameter, 1, NULL, 0, {FOREVER_IR_V2_RETURN_BOOL, 3, 0, 0}}
    };
    ForeverIRV2Program program = {FOREVER_IR_V2_VERSION, 4, blocks, 4};
    ForeverIRV2Error error;
    assert(!forever_ir_v2_verify(&program, &error));
}

int main(void) {
    run("var x = 10; if (true) { x = x + 2 } else { x = x + 5 } print x", 12.0);
    run("var x = 10; if (false) { x = x + 2 } else { x = x * 3 } print x", 30.0);
    run("var x = 10; if (true) { x = x + 2 } else { } print x", 12.0);
    run("var x = 10; if (false) { } else { x = x + 5 } print x", 15.0);
    run("var x = 10; if (true) { } else { } print x", 10.0);
    run("var x = 10; if (false) { } else { } print x", 10.0);\n    run_bool_join(1, 0, 1, 0);\n    run_bool_join(0, 0, 1, 1);\n    test_bool_block_parameter_rejects_wrong_input_type();
    {
        ForeverIRV2Instruction instructions[32];
        ForeverIRV2Block blocks[4];
        ForeverIRV2BlockParameter parameters[1];
        ForeverIRV2Incoming incoming[2];
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        assert(!forever_ir_v2_compile_if_else_merge_f64(
            "var x = 1; if (true) { x = true } else { x = 2 } print x",
            instructions, 32, blocks, 4, parameters, 1, incoming, 2, &program, &error));
        assert(program.blocks == NULL);
        assert(!forever_ir_v2_compile_if_else_merge_f64(
            "var x = 1; if (1) { x = 2 } else { x = 3 } print x",
            instructions, 32, blocks, 4, parameters, 1, incoming, 2, &program, &error));
        assert(program.blocks == NULL);
        assert(!forever_ir_v2_compile_if_else_merge_f64(
            "var x = 1; if (true) { x = 2 } else { x = 3 } print y",
            instructions, 32, blocks, 4, parameters, 1, incoming, 2, &program, &error));
        assert(program.blocks == NULL);

        /* A too-small caller buffer must fail without publishing a program. */
        assert(!forever_ir_v2_compile_if_else_merge_f64(
            "var x = 1; if (true) { x = 2 } else { x = 3 } print x",
            instructions, 2, blocks, 4, parameters, 1, incoming, 2, &program, &error));
        assert(program.blocks == NULL);
        assert(error.message[0] != '\0');

        /* The public API rejects missing caller-owned output storage. */
        assert(!forever_ir_v2_compile_if_else_merge_f64(
            "var x = 1; if (true) { } else { } print x",
            NULL, 32, blocks, 4, parameters, 1, incoming, 2, &program, &error));
        assert(program.blocks == NULL);
    }
    puts("native IR v2 branch-value merge tests passed");
    return 0;
}
