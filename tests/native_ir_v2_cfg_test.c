#include "../native/ir_v2.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { size_t calls; double values[4]; } Capture;
static int capture(const ForeverIRV2Value *value, void *context) {
    Capture *c = (Capture *)context;
    assert(c->calls < 4);
    if (value->type == FOREVER_IR_V2_TYPE_F64) c->values[c->calls] = value->as.f64;
    else c->values[c->calls] = value->as.boolean ? 1.0 : 0.0;
    c->calls++;
    return 1;
}

static void run_case(const char *source, double expected, size_t calls, int condition) {
    ForeverIRV2Instruction instructions[64];
    ForeverIRV2Block blocks[4];
    ForeverIRV2Program program;
    ForeverIRV2Value result;
    ForeverIRV2Error error;
    Capture printed = {0, {0}};
    assert(forever_ir_v2_compile_if_else_print(source, instructions, 64,
                                                blocks, 4, &program, &error));
    assert(program.block_count == 4);
    assert(forever_ir_v2_verify(&program, &error));
    assert(forever_ir_v2_execute(&program, capture, &printed, 64, &result, &error));
    assert(printed.calls == calls);
    assert(printed.values[0] == expected);
    assert(result.type == FOREVER_IR_V2_TYPE_BOOL);
    assert(result.as.boolean == condition);
}

int main(void) {
    run_case("if (2 < 3) { print 10 } else { print 20 }", 10.0, 1, 1);
    run_case("if (2 > 3) { print 10 } else { print 20 }", 20.0, 1, 0);
    run_case("if (true) { print 1; print 2 } else { print 3 }", 1.0, 2, 1);

    {
        ForeverIRV2Instruction instructions[8];
        ForeverIRV2Block blocks[4];
        ForeverIRV2Program program;
        ForeverIRV2Error error;
        assert(!forever_ir_v2_compile_if_else_print(
            "if (true) { print 1 }", instructions, 8, blocks, 4, &program, &error));
        assert(program.blocks == NULL);
        assert(strstr(error.message, "expected else") != NULL);
        assert(!forever_ir_v2_compile_if_else_print(
            "if (1) { print 1 } else { print 2 }",
            instructions, 8, blocks, 4, &program, &error));
        assert(program.blocks == NULL);
        assert(strstr(error.message, "condition must be BOOL") != NULL);
        assert(!forever_ir_v2_compile_if_else_print(
            "if (true) { var x = 1 } else { print 2 }",
            instructions, 8, blocks, 4, &program, &error));
        assert(program.blocks == NULL);
        assert(strstr(error.message, "print statements only") != NULL);
        assert(!forever_ir_v2_compile_if_else_print(
            "if (true) { print 1 } else { print 2 }",
            instructions, 8, blocks, 3, &program, &error));
        assert(program.blocks == NULL);
    }

    puts("native IR v2 conditional CFG tests passed");
    return 0;
}
