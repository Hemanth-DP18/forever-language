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

static void rejects(const char *source) {
    ForeverIRV2Instruction instructions[64];
    ForeverIRV2Block blocks[4];
    ForeverIRV2BlockParameter parameters[1];
    ForeverIRV2Incoming incoming[2];
    ForeverIRV2Program program;
    ForeverIRV2Error error;
    assert(!forever_ir_v2_compile_if_else_merge_f64(
        source, instructions, 64, blocks, 4, parameters, 1,
        incoming, 2, &program, &error));
    assert(program.blocks == NULL);
    assert(error.message[0] != '\0');
}

int main(void) {
    run("var x = 10; if (true) { x = x + 2 } else { x = x + 5 } print x", 12.0);
    run("var x = 10; if (false) { x = x + 2 } else { x = x * 3 } print x", 30.0);
    run("var x = 10; if (true) { x = x + 2 } else { } print x", 12.0);
    run("var x = 10; if (false) { } else { x = x + 5 } print x", 15.0);
    run("var x = 10; if (true) { x = x + 2 } else { x = x + 5 } print x + 5", 17.0);
    run("var x = 10; if (false) { } else { x = x + 5 } print x * 2 + 1", 31.0);

    /* Conditions read the pre-branch binding, and branch expressions may use it. */
    run("var x = 10; if (x > 5) { x = x * x } else { x = x - 1 } print (x + 1) * 2", 202.0);
    run("var x = 2; if (x > 5) { x = x * x } else { x = x - 1 } print (x + 1) * 2", 4.0);

    /* Both predecessor edges may forward the unchanged incoming value. */
    run("var x = 9; if (x > 0) { } else { } print (x + 1) * 2", 20.0);

    rejects("var x = 1; if (true) { x = true } else { x = 2 } print x");
    rejects("var x = 1; if (1) { x = 2 } else { x = 3 } print x");
    rejects("var x = 1; if (true) { x = 2 } else { x = 3 } print y");
    rejects("var x = 1; if (true) { y = 2 } else { x = 3 } print x");
    puts("native IR v2 branch-value merge tests passed");
    return 0;
}
