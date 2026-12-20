#include "../native/ir.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

static int check(int condition, const char *name) {
    if (!condition) {
        fprintf(stderr, "FAIL: %s\n", name);
        return 0;
    }
    printf("PASS: %s\n", name);
    return 1;
}

static int rejected(const ForeverIRInstruction *instructions, size_t count,
                    uint32_t registers, size_t expected_index,
                    const char *expected_message, const char *name) {
    ForeverIRProgram program = {FOREVER_IR_VERSION, registers, instructions, count};
    ForeverIRError error;
    int valid = forever_ir_verify(&program, &error);
    return check(!valid && error.instruction_index == expected_index &&
                 strstr(error.message, expected_message) != NULL, name);
}

typedef struct {
    double value;
    int calls;
} PrintCapture;

static int capture_print(double value, void *context) {
    PrintCapture *capture = (PrintCapture *)context;
    capture->value = value;
    capture->calls++;
    return 1;
}

static int fail_print(double value, void *context) {
    (void)value;
    (void)context;
    return 0;
}

int main(void) {
    int ok = 1;
    const ForeverIRInstruction valid[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, 2.5},
        {FOREVER_IR_CONST_F64, 1, 0, 0, 4.0},
        {FOREVER_IR_ADD_F64, 2, 0, 1, 0.0},
        {FOREVER_IR_PRINT_F64, 0, 2, 0, 0.0},
        {FOREVER_IR_RETURN_F64, 0, 2, 0, 0.0}
    };
    ForeverIRProgram good = {FOREVER_IR_VERSION, 3, valid, sizeof(valid)/sizeof(valid[0])};
    ForeverIRError error;
    ok &= check(forever_ir_verify(&good, &error), "valid numeric IR");

    PrintCapture capture = {0.0, 0};
    double result = -1.0;
    ok &= check(forever_ir_execute(&good, capture_print, &capture, &result, &error),
                "execute numeric IR");
    ok &= check(result == 6.5, "executor returns arithmetic result");
    ok &= check(capture.calls == 1 && capture.value == 6.5,
                "executor emits print callback value");

    ForeverIRInstruction print_storage[32];
    ForeverIRProgram print_program;
    PrintCapture compiled_capture = {0.0, 0};
    result = -1.0;
    ok &= check(forever_ir_compile_print_expression("2 + 3 * 4",
                print_storage, 32, &print_program, &error),
                "compile print expression");
    ok &= check(forever_ir_verify(&print_program, &error),
                "verify compiled print expression");
    ok &= check(forever_ir_execute(&print_program, capture_print,
                &compiled_capture, &result, &error) &&
                result == 14.0 && compiled_capture.calls == 1 &&
                compiled_capture.value == 14.0,
                "compiled print expression emits and returns value");
    ok &= check(!forever_ir_execute(&print_program, NULL, NULL, &result, &error) &&
                strstr(error.message, "callback") != NULL,
                "compiled print expression requires host callback");
    ok &= check(!forever_ir_compile_print_expression("1 + 2",
                print_storage, 3, &print_program, &error) &&
                strstr(error.message, "buffer") != NULL,
                "print compiler checks output capacity");

    result = -1.0;
    ok &= check(!forever_ir_execute(&good, NULL, NULL, &result, &error) &&
                strstr(error.message, "callback") != NULL,
                "reject print without callback");
    ok &= check(!forever_ir_execute(&good, fail_print, NULL, &result, &error) &&
                error.instruction_index == 3 &&
                strstr(error.message, "callback failed") != NULL,
                "report print callback failure");
    ok &= check(!forever_ir_execute(&good, capture_print, &capture, NULL, &error) &&
                strstr(error.message, "result pointer") != NULL,
                "reject null result pointer");


    ForeverIRInstruction compiled_storage[32];
    ForeverIRProgram compiled;
    result = -1.0;
    ok &= check(forever_ir_compile_additive_expression("2.5 + (4.0 + -1.5)",
                compiled_storage, 32, &compiled, &error), "compile additive Forever expression");
    ok &= check(forever_ir_verify(&compiled, &error), "verify compiler output");
    ok &= check(forever_ir_execute(&compiled, NULL, NULL, &result, &error) &&
                result == 5.0, "execute compiled Forever expression");
    ok &= check(!forever_ir_compile_additive_expression("2 + unknown",
                compiled_storage, 32, &compiled, &error) &&
                strstr(error.message, "numeric literal") != NULL,
                "reject unsupported source expression token");
    ok &= check(!forever_ir_compile_additive_expression("1 + 2",
                compiled_storage, 2, &compiled, &error) &&
                strstr(error.message, "buffer") != NULL,
                "reject insufficient compiler output capacity");



    ok &= check(!forever_ir_compile_additive_expression("(2 + 3",
                compiled_storage, 32, &compiled, &error) &&
                strstr(error.message, "expected ')'") != NULL,
                "reject unclosed numeric expression");
    ok &= check(!forever_ir_compile_additive_expression("",
                compiled_storage, 32, &compiled, &error),
                "reject empty numeric expression");

    char deeply_nested[520];
    size_t deep_pos = 0;
    for (size_t i = 0; i < 257; i++) deeply_nested[deep_pos++] = '(';
    deeply_nested[deep_pos++] = '1';
    for (size_t i = 0; i < 257; i++) deeply_nested[deep_pos++] = ')';
    deeply_nested[deep_pos] = '\0';
    ok &= check(!forever_ir_compile_numeric_expression(deeply_nested,
                compiled_storage, 32, &compiled, &error) &&
                strstr(error.message, "nesting limit") != NULL,
                "reject excessive numeric expression nesting");
    ok &= check(!forever_ir_compile_additive_expression("1e9999",
                compiled_storage, 32, &compiled, &error) &&
                strstr(error.message, "out of range") != NULL,
                "reject out-of-range numeric literal");

    const ForeverIRInstruction subtraction[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, 9.0},
        {FOREVER_IR_CONST_F64, 1, 0, 0, 4.0},
        {FOREVER_IR_SUB_F64, 2, 0, 1, 0.0},
        {FOREVER_IR_RETURN_F64, 0, 2, 0, 0.0}
    };
    ForeverIRProgram subtraction_program = {FOREVER_IR_VERSION, 3, subtraction, 4};
    result = 0.0;
    ok &= check(forever_ir_execute(&subtraction_program, NULL, NULL, &result, &error) &&
                result == 5.0, "execute IR subtraction opcode");

    result = -1.0;
    ok &= check(forever_ir_compile_numeric_expression("2 + 3 * 4",
                compiled_storage, 32, &compiled, &error) &&
                forever_ir_execute(&compiled, NULL, NULL, &result, &error) &&
                result == 14.0, "multiplication has higher precedence than addition");
    result = -1.0;
    ok &= check(forever_ir_compile_numeric_expression("(2 + 3) * 4",
                compiled_storage, 32, &compiled, &error) &&
                forever_ir_execute(&compiled, NULL, NULL, &result, &error) &&
                result == 20.0, "parentheses override arithmetic precedence");
    result = -1.0;
    ok &= check(forever_ir_compile_numeric_expression("20 / 5 / 2",
                compiled_storage, 32, &compiled, &error) &&
                forever_ir_execute(&compiled, NULL, NULL, &result, &error) &&
                result == 2.0, "division is left associative");
    result = -1.0;
    ok &= check(forever_ir_compile_numeric_expression("10 - 6 / 2",
                compiled_storage, 32, &compiled, &error) &&
                forever_ir_execute(&compiled, NULL, NULL, &result, &error) &&
                result == 7.0, "subtraction respects multiplication precedence");
    ok &= check(forever_ir_compile_numeric_expression("1 / 0",
                compiled_storage, 32, &compiled, &error) &&
                !forever_ir_execute(&compiled, NULL, NULL, &result, &error) &&
                strstr(error.message, "division by zero") != NULL,
                "division by zero is a runtime error");
    ok &= check(forever_ir_compile_numeric_expression("1e308 * 1e308",
                compiled_storage, 32, &compiled, &error) &&
                !forever_ir_execute(&compiled, NULL, NULL, &result, &error) &&
                strstr(error.message, "not finite") != NULL,
                "reject non-finite arithmetic result");

    const ForeverIRInstruction use_before_def[] = {
        {FOREVER_IR_ADD_F64, 1, 0, 0, 0.0},
        {FOREVER_IR_RETURN_F64, 0, 1, 0, 0.0}
    };
    ok &= rejected(use_before_def, 2, 2, 0, "undefined", "reject use before definition");
    ok &= rejected(missing_return, 2, UINT32_MAX, 0, "register count exceeds",
                   "reject register count larger than instruction stream");

    const ForeverIRInstruction duplicate[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, 1.0},
        {FOREVER_IR_CONST_F64, 0, 0, 0, 2.0},
        {FOREVER_IR_RETURN_F64, 0, 0, 0, 0.0}
    };
    ok &= rejected(duplicate, 3, 1, 1, "more than once", "reject duplicate register assignment");

    const ForeverIRInstruction out_of_range[] = {
        {FOREVER_IR_CONST_F64, 2, 0, 0, 1.0},
        {FOREVER_IR_RETURN_F64, 0, 2, 0, 0.0}
    };
    ok &= rejected(out_of_range, 2, 2, 0, "out of range", "reject out-of-range register");

    const ForeverIRInstruction after_return[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, 1.0},
        {FOREVER_IR_RETURN_F64, 0, 0, 0, 0.0},
        {FOREVER_IR_PRINT_F64, 0, 0, 0, 0.0}
    };
    ok &= rejected(after_return, 3, 1, 2, "after return", "reject instruction after return");

    const ForeverIRInstruction missing_return[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, 1.0}
    };
    ok &= rejected(missing_return, 1, 1, 1, "no return", "reject missing return");

    const ForeverIRInstruction unknown[] = {
        {(ForeverIROp)99, 0, 0, 0, 0.0}
    };
    ok &= rejected(unknown, 1, 1, 0, "unknown", "reject unknown opcode");


    const ForeverIRInstruction infinite_constant[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, INFINITY},
        {FOREVER_IR_RETURN_F64, 0, 0, 0, 0.0}
    };
    ok &= rejected(infinite_constant, 2, 1, 0, "finite",
                   "reject infinite IR constant");
    const ForeverIRInstruction nan_constant[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, NAN},
        {FOREVER_IR_RETURN_F64, 0, 0, 0, 0.0}
    };
    ok &= rejected(nan_constant, 2, 1, 0, "finite",
                   "reject NaN IR constant");

    ForeverIRProgram wrong_version = {FOREVER_IR_VERSION + 1, 1, missing_return, 1};
    ok &= check(!forever_ir_verify(&wrong_version, &error) &&
                strstr(error.message, "version") != NULL, "reject unsupported IR version");

    return ok ? 0 : 1;
}
