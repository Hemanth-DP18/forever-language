#include "../native/ir_v2.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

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
    if (strstr(error.message, message) == NULL) {\n        fprintf(stderr, "expected error containing [%s], got [%s] at block %zu\\n",\n                message, error.message, error.block_index);\n        assert(0);\n    }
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
            {2, FOREVER_IR_V2_TYPE_F64, missing, 1}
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

    puts("native IR v2 structural verifier tests passed");
    return 0;
}
