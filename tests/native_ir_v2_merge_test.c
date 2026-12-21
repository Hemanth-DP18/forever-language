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

int main(void) {
    run("var x = 10; if (true) { x = x + 2 } else { x = x + 5 } print x", 12.0);
    run("var x = 10; if (false) { x = x + 2 } else { x = x * 3 } print x", 30.0);
    run("var x = 10; if (true) { x = x + 2 } else { } print x", 12.0);
    run("var x = 10; if (false) { } else { x = x + 5 } print x", 15.0);
    run("var x = 10; if (true) { x = x + 2 } else { x = x + 5 } print x + 5", 17.0);
    run("var x = 10; if (false) { } else { x = x + 5 } print x * 2 + 1", 31.0);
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
    }

    {
        /* The post-merge expression needs four instructions and the final
         * print needs one more. Capacity 10 leaves room for the expression
         * but not its print; capacity 11 is the exact successful boundary. */
        ForeverIRV2Instruction instructions[11];
        ForeverIRV2Block blocks[4];
        ForeverIRV2BlockParameter parameters[1];
        ForeverIRV2Incoming incoming[2];
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        const char *source =
            "var x = 10; if (true) { x = x + 2 } else { x = x + 5 } print x * 2 + 1";
        assert(!forever_ir_v2_compile_if_else_merge_f64(
            source, instructions, 10, blocks, 4, parameters, 1,
            incoming, 2, &program, &error));
        assert(program.blocks == NULL);
        assert(program.block_count == 0);
        assert(forever_ir_v2_compile_if_else_merge_f64(
            source, instructions, 11, blocks, 4, parameters, 1,
            incoming, 2, &program, &error));
        assert(program.blocks == blocks);
        assert(program.block_count == 4);
    }
    puts("native IR v2 branch-value merge tests passed");
    return 0;
}
