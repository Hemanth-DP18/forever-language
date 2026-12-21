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

static int capture_typed(const ForeverIRValue *value, void *context) {
    ForeverIRValue *capture = (ForeverIRValue *)context;
    *capture = *value;
    return 1;
}

static int fail_print(double value, void *context) {
    (void)value;
    (void)context;
    return 0;
}


static int run_boolean_source(const char *source, int expected, const char *name) {
    ForeverIRInstruction instructions[128];
    ForeverIRType types[128];
    ForeverIRTypedProgram program;
    ForeverIRValue result = {FOREVER_IR_TYPE_INVALID, {.boolean = 0}};
    ForeverIRError error;
    int compiled = forever_ir_compile_boolean_expression(source, instructions, 128,
                                                          types, 128, &program, &error);
    if (!compiled) {
        fprintf(stderr, "Boolean compile error for %s: %s\n", source, error.message);
        return check(0, name);
    }
    int executed = forever_ir_execute_typed(&program, NULL, NULL, &result, &error);
    return check(executed && result.type == FOREVER_IR_TYPE_BOOL &&
                 result.as.boolean == expected, name);
}

static int reject_boolean_source(const char *source, const char *name) {
    ForeverIRInstruction instructions[128];
    ForeverIRType types[128];
    ForeverIRTypedProgram program;
    ForeverIRError error;
    int compiled = forever_ir_compile_boolean_expression(source, instructions, 128,
                                                          types, 128, &program, &error);
    return check(!compiled && program.program.instructions == NULL, name);
}

static int run_boolean_program(const char *source, int expected, const char *name) {
    ForeverIRInstruction instructions[256];
    ForeverIRType types[256];
    ForeverIRTypedProgram program;
    ForeverIRValue result = {FOREVER_IR_TYPE_INVALID, {.boolean = 0}};
    ForeverIRValue printed = {FOREVER_IR_TYPE_INVALID, {.boolean = 0}};
    ForeverIRError error;
    if (!forever_ir_compile_boolean_program(source, instructions, 256, types, 256,
                                            &program, &error)) {
        fprintf(stderr, "compile failed for %s: %s at %zu\n", name, error.message, error.instruction_index);
        return 0;
    }
    return check(forever_ir_execute_typed(&program, capture_typed, &printed, &result, &error) &&
                 result.type == FOREVER_IR_TYPE_BOOL && result.as.boolean == expected, name);
}


static int run_boolean_if_else(const char *source, int expected_print, const char *name) {
    ForeverIRInstruction instructions[256];
    ForeverIRType types[256];
    ForeverIRTypedProgram program;
    ForeverIRValue result = {FOREVER_IR_TYPE_INVALID, {.boolean = 0}};
    ForeverIRValue printed = {FOREVER_IR_TYPE_INVALID, {.boolean = 0}};
    ForeverIRError error;
    if (!forever_ir_compile_boolean_program(source, instructions, 256, types, 256, &program, &error)) {
        fprintf(stderr, "compile failed for %s: %s at %zu\n", name, error.message, error.instruction_index);
        return 0;
    }
    return check(forever_ir_execute_typed(&program, capture_typed, &printed, &result, &error) &&
                 printed.type == FOREVER_IR_TYPE_BOOL &&
                 printed.as.boolean == expected_print, name);
}

static int reject_boolean_program(const char *source, const char *message, const char *name) {
    ForeverIRInstruction instructions[128];
    ForeverIRType types[128];
    ForeverIRTypedProgram program;
    ForeverIRError error;
    int compiled = forever_ir_compile_boolean_program(source, instructions, 128, types, 128,
                                                       &program, &error);
    return check(!compiled && strstr(error.message, message) != NULL, name);
}

static int count_print(const ForeverIRValue *value, void *context) {
    int *count = (int *)context;
    (void)value;
    (*count)++;
    return 1;
}

int main(void) {

    int ok = 1;
    ok &= run_boolean_source("1 < 2", 1, "compile numeric less-than comparison");
    ok &= run_boolean_source("2 <= 2 && 3 > 2", 1, "compile comparison operators with logical AND");
    ok &= run_boolean_source("4 >= 5 || 7 != 7", 0, "compile greater-equal and not-equal comparisons");
    ok &= run_boolean_source("1 + 2 * 3 == 7", 1, "numeric comparison uses arithmetic precedence");
    ok &= run_boolean_source("((1 + 2) * 3) == 9", 1, "parenthesized numeric left operand");
    ok &= run_boolean_source("((2 + 3) * 2) >= 10 && (8 - 3) == 5", 1,
                             "nested numeric parentheses compose with Boolean logic");
    ok &= run_boolean_source("(1 + 2) > 4", 0, "parenthesized numeric comparison false case");
    ok &= run_boolean_source("((true || false)) && (2 + 2 == 4)", 1,
                             "Boolean grouping remains distinct from numeric grouping");
    ok &= run_boolean_source("!(5 - 2 >= 3)", 0, "negate numeric comparison");
    ok &= reject_boolean_source("1 + 2", "reject numeric expression without comparison");
    ok &= reject_boolean_source("true < false", "reject Boolean comparison against numeric operators");
    ok &= run_boolean_source("true", 1, "compile and execute true literal");
    ok &= run_boolean_source("false", 0, "compile and execute false literal");
    ok &= run_boolean_source("!false", 1, "compile unary Boolean NOT");
    ok &= run_boolean_source("true || false && false", 1,
                             "Boolean AND has higher precedence than OR");
    ok &= run_boolean_source("(true || false) && !false", 1,
                             "Boolean parentheses and unary precedence");
    ok &= run_boolean_source("false || false || true", 1,
                             "Boolean OR is left associative");
    ok &= reject_boolean_source("1", "reject numeric truthiness in Boolean source");
    ok &= reject_boolean_source("true &&", "reject incomplete logical expression");
    ok &= reject_boolean_source("true false", "reject trailing Boolean token");
    const ForeverIRType bool_types[] = {FOREVER_IR_TYPE_BOOL};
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

    const ForeverIRType valid_types[] = {
        FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64
    };
    ForeverIRTypedProgram typed_good = {good, valid_types, 3};
    ok &= check(forever_ir_verify_typed(&typed_good, &error),
                "verify typed numeric IR metadata");
    const ForeverIRType wrong_numeric_type[] = {
        FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_BOOL
    };
    ForeverIRTypedProgram typed_bad = {good, wrong_numeric_type, 3};
    ok &= check(!forever_ir_verify_typed(&typed_bad, &error) &&
                strstr(error.message, "arithmetic requires F64 destination") != NULL,
                "reject Boolean annotation on numeric result register");
    typed_bad.register_types = valid_types;
    typed_bad.type_count = 2;
    ok &= check(!forever_ir_verify_typed(&typed_bad, &error) &&
                strstr(error.message, "count does not match") != NULL,
                "reject incomplete register type table");
    typed_bad.type_count = 3;
    typed_bad.register_types = NULL;
    ok &= check(!forever_ir_verify_typed(&typed_bad, &error) &&
                strstr(error.message, "table is null") != NULL,
                "reject missing register type table");
    const ForeverIRType unknown_types[] = {
        FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64, (ForeverIRType)99
    };
    typed_bad.register_types = unknown_types;
    ok &= check(!forever_ir_verify_typed(&typed_bad, &error) &&
                strstr(error.message, "unknown register type") != NULL,
                "reject unknown register type");
    ok &= check(forever_ir_verify(&good, &error),
                "legacy untyped IR v1 verification remains unchanged");
    const ForeverIRInstruction comparison_ir[] = {
        {FOREVER_IR_CONST_F64, 0, 0, 0, 7.0},
        {FOREVER_IR_CONST_F64, 1, 0, 0, 3.0},
        {FOREVER_IR_GT_F64, 2, 0, 1, 0.0},
        {FOREVER_IR_RETURN_BOOL, 0, 2, 0, 0.0}
    };
    const ForeverIRType comparison_types[] = {
        FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_BOOL
    };
    ForeverIRTypedProgram comparison_program = {
        {FOREVER_IR_VERSION, 3, comparison_ir, 4}, comparison_types, 3
    };
    ForeverIRValue typed_result = {FOREVER_IR_TYPE_INVALID, {.f64 = 0.0}};
    ok &= check(forever_ir_verify_typed(&comparison_program, &error),
                "verify F64 comparison producing BOOL");
    ok &= check(forever_ir_execute_typed(&comparison_program, NULL, NULL,
                &typed_result, &error) &&
                typed_result.type == FOREVER_IR_TYPE_BOOL &&
                typed_result.as.boolean == 1,
                "execute typed comparison as a real Boolean value");
    const ForeverIROp comparison_ops[] = {
        FOREVER_IR_EQ_F64, FOREVER_IR_NE_F64, FOREVER_IR_LT_F64,
        FOREVER_IR_LE_F64, FOREVER_IR_GT_F64, FOREVER_IR_GE_F64
    };
    const int comparison_expected[] = {0, 1, 0, 0, 1, 1};
    int comparisons_ok = 1;
    for (size_t ci = 0; ci < sizeof(comparison_ops) / sizeof(comparison_ops[0]); ci++) {
        ForeverIRInstruction one_comparison[] = {
            {FOREVER_IR_CONST_F64, 0, 0, 0, 7.0},
            {FOREVER_IR_CONST_F64, 1, 0, 0, 3.0},
            {comparison_ops[ci], 2, 0, 1, 0.0},
            {FOREVER_IR_RETURN_BOOL, 0, 2, 0, 0.0}
        };
        ForeverIRTypedProgram one_program = {
            {FOREVER_IR_VERSION, 3, one_comparison, 4}, comparison_types, 3
        };
        if (!forever_ir_execute_typed(&one_program, NULL, NULL, &typed_result, &error) ||
            typed_result.type != FOREVER_IR_TYPE_BOOL ||
            typed_result.as.boolean != comparison_expected[ci]) comparisons_ok = 0;
    }
    ok &= check(comparisons_ok, "execute all six numeric comparison operations");
    const ForeverIRInstruction bool_print_ir[] = {
        {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
        {FOREVER_IR_PRINT_BOOL, 0, 0, 0, 0.0},
        {FOREVER_IR_RETURN_BOOL, 0, 0, 0, 0.0}
    };
    ForeverIRTypedProgram bool_print_program = {
        {FOREVER_IR_VERSION, 1, bool_print_ir, 3}, bool_types, 1
    };
    ForeverIRValue printed_bool = {FOREVER_IR_TYPE_INVALID, {.f64 = 0.0}};
    ok &= check(forever_ir_execute_typed(&bool_print_program, capture_typed,
                &printed_bool, &typed_result, &error) &&
                printed_bool.type == FOREVER_IR_TYPE_BOOL &&
                printed_bool.as.boolean == 1,
                "typed print callback receives Boolean value");

    int logic_ok = 1;
    for (int left = 0; left <= 1; left++) {
        for (int right = 0; right <= 1; right++) {
            ForeverIRInstruction logic_ir[] = {
                {FOREVER_IR_CONST_BOOL, 0, 0, 0, (double)left},
                {FOREVER_IR_CONST_BOOL, 1, 0, 0, (double)right},
                {FOREVER_IR_AND_BOOL, 2, 0, 1, 0.0},
                {FOREVER_IR_OR_BOOL, 3, 0, 1, 0.0},
                {FOREVER_IR_NOT_BOOL, 4, 0, 0, 0.0},
                {FOREVER_IR_RETURN_BOOL, 0, 2, 0, 0.0}
            };
            const ForeverIRType logic_types[] = {
                FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_BOOL,
                FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_BOOL,
                FOREVER_IR_TYPE_BOOL
            };
            ForeverIRTypedProgram logic_program = {
                {FOREVER_IR_VERSION, 5, logic_ir, 6}, logic_types, 5
            };
            if (!forever_ir_execute_typed(&logic_program, NULL, NULL, &typed_result, &error) ||
                typed_result.type != FOREVER_IR_TYPE_BOOL ||
                typed_result.as.boolean != (left && right)) logic_ok = 0;
            logic_ir[5].lhs = 3;
            if (!forever_ir_execute_typed(&logic_program, NULL, NULL, &typed_result, &error) ||
                typed_result.as.boolean != (left || right)) logic_ok = 0;
            logic_ir[5].lhs = 4;
            if (!forever_ir_execute_typed(&logic_program, NULL, NULL, &typed_result, &error) ||
                typed_result.as.boolean != !left) logic_ok = 0;
        }
    }
    ok &= check(logic_ok, "execute Boolean NOT, AND and OR truth tables");
    const ForeverIRType wrong_logic_types[] = {
        FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_BOOL
    };
    const ForeverIRInstruction wrong_logic_ir[] = {
        {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
        {FOREVER_IR_CONST_F64, 1, 0, 0, 2.0},
        {FOREVER_IR_NOT_BOOL, 2, 1, 0, 0.0},
        {FOREVER_IR_RETURN_BOOL, 0, 2, 0, 0.0}
    };
    ForeverIRTypedProgram wrong_logic_program = {
        {FOREVER_IR_VERSION, 3, wrong_logic_ir, 4}, wrong_logic_types, 3
    };
    ok &= check(!forever_ir_verify_typed(&wrong_logic_program, &error) &&
                strstr(error.message, "Boolean NOT requires BOOL") != NULL,
                "reject numeric operand to Boolean NOT");
    const ForeverIRType wrong_comparison_types[] = {
        FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64
    };
    ForeverIRTypedProgram wrong_comparison = {
        {FOREVER_IR_VERSION, 3, comparison_ir, 4},
        wrong_comparison_types, 3
    };
    ok &= check(!forever_ir_verify_typed(&wrong_comparison, &error) &&
                strstr(error.message, "comparison requires BOOL") != NULL,
                "reject comparison with numeric destination");
    const ForeverIRInstruction bool_ir[] = {
        {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
        {FOREVER_IR_RETURN_BOOL, 0, 0, 0, 0.0}
    };
    ForeverIRTypedProgram bool_program = {
        {FOREVER_IR_VERSION, 1, bool_ir, 2}, bool_types, 1
    };
    ok &= check(forever_ir_execute_typed(&bool_program, NULL, NULL,
                &typed_result, &error) &&
                typed_result.type == FOREVER_IR_TYPE_BOOL &&
                typed_result.as.boolean == 1,
                "execute Boolean constant and return");
    const ForeverIRInstruction mixed_ir[] = {
        {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
        {FOREVER_IR_CONST_F64, 1, 0, 0, 2.0},
        {FOREVER_IR_ADD_F64, 2, 0, 1, 0.0},
        {FOREVER_IR_RETURN_F64, 0, 2, 0, 0.0}
    };
    const ForeverIRType mixed_types[] = {
        FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64
    };
    ForeverIRTypedProgram mixed_program = {
        {FOREVER_IR_VERSION, 3, mixed_ir, 4}, mixed_types, 3
    };
    ok &= check(!forever_ir_verify_typed(&mixed_program, &error) &&
                strstr(error.message, "arithmetic requires F64") != NULL,
                "reject Boolean used in numeric arithmetic");
    const ForeverIRInstruction bad_bool_ir[] = {
        {FOREVER_IR_CONST_BOOL, 0, 0, 0, 2.0},
        {FOREVER_IR_RETURN_BOOL, 0, 0, 0, 0.0}
    };
    ForeverIRProgram bad_bool_program = {
        FOREVER_IR_VERSION, 1, bad_bool_ir, 2
    };
    ok &= check(!forever_ir_verify(&bad_bool_program, &error) &&
                strstr(error.message, "zero or one") != NULL,
                "reject malformed Boolean constant");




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
    ForeverIRInstruction program_storage[64];
    ForeverIRProgram source_program;
    PrintCapture program_capture = {0.0, 0};
    result = -1.0;
    ok &= check(forever_ir_compile_program(
                "let base = 2 + 3; let scaled = base * 4; print scaled - base;",
                program_storage, 64, &source_program, &error),
                "compile multi-statement program with immutable variables");
    ok &= check(forever_ir_verify(&source_program, &error),
                "verify multi-statement program");
    ok &= check(forever_ir_execute(&source_program, capture_print,
                &program_capture, &result, &error) &&
                result == 15.0 && program_capture.calls == 1 &&
                program_capture.value == 15.0,
                "execute variable references and print statement");
    program_capture = (PrintCapture){0.0, 0};
    result = -1.0;
    ok &= check(forever_ir_compile_program(
                "var total = 2; total = total + 3; print total;",
                program_storage, 64, &source_program, &error),
                "compile mutable variable reassignment");
    ok &= check(forever_ir_execute(&source_program, capture_print,
                &program_capture, &result, &error) &&
                result == 5.0 && program_capture.calls == 1 &&
                program_capture.value == 5.0,
                "execute reassignment through new SSA register version");
    ok &= check(!forever_ir_compile_program("let fixed = 1; fixed = 2;",
                program_storage, 64, &source_program, &error) &&
                strstr(error.message, "immutable") != NULL,
                "reject assignment to immutable let binding");
    ok &= check(!forever_ir_compile_program("unknown = 2;",
                program_storage, 64, &source_program, &error) &&
                strstr(error.message, "unknown variable") != NULL,
                "reject assignment to undeclared variable");
    ok &= check(!forever_ir_compile_program("let value = missing + 1;",
                program_storage, 64, &source_program, &error) &&
                strstr(error.message, "unknown") != NULL,
                "reject use before variable declaration");
    ok &= check(!forever_ir_compile_program("let value = 1; let value = 2;",
                program_storage, 64, &source_program, &error) &&
                strstr(error.message, "duplicate") != NULL,
                "reject duplicate variable declaration");
    ok &= check(!forever_ir_compile_program("let value = 1 let other = 2;",
                program_storage, 64, &source_program, &error) &&
                strstr(error.message, "separator") != NULL,
                "reject missing statement separator");
    program_capture = (PrintCapture){0.0, 0};
    result = -1.0;
    ok &= check(forever_ir_compile_program(
                "let base = 2 + 3\nvar total = base * 2\ntotal = total + 1\nprint total",
                program_storage, 64, &source_program, &error),
                "compile newline-separated program without final semicolon");
    ok &= check(forever_ir_execute(&source_program, capture_print,
                &program_capture, &result, &error) &&
                result == 11.0 && program_capture.calls == 1 &&
                program_capture.value == 11.0,
                "execute newline-separated program");
    program_capture = (PrintCapture){0.0, 0};
    result = -1.0;
    ok &= check(forever_ir_compile_program(
                "# leading comment\nlet value = 4; // inline comment\n\nprint value;\n",
                program_storage, 64, &source_program, &error) &&
                forever_ir_execute(&source_program, capture_print,
                &program_capture, &result, &error) &&
                result == 4.0 && program_capture.calls == 1,
                "accept comments and blank lines between statements");
    ok &= check(!forever_ir_compile_program("print 1;",
                program_storage, 1, &source_program, &error) &&
                strstr(error.message, "buffer") != NULL,
                "multi-statement compiler checks output capacity");
    ok &= check(!forever_ir_compile_program("",
                program_storage, 64, &source_program, &error),
                "reject empty source program");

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
                strstr(error.message, "unknown") != NULL,
                "reject unknown identifier in numeric expression");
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
    ok &= rejected(valid, 2, UINT32_MAX, 0, "register count exceeds",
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


    ok &= run_boolean_if_else("let eligible = 20 >= 18\nif (eligible) { print eligible } else { print false }", 1, "source if/else executes true print branch");
    ok &= run_boolean_if_else("let eligible = 16 >= 18\nif (eligible) { print true } else { print eligible }", 0, "source if/else executes false print branch");
    ok &= run_boolean_if_else("if (true) { if (false) { print false } else { print true } } else { print false }", 1, "source nested conditional takes inner else branch");
    ok &= run_boolean_if_else("if (true) { if (false) { print true } else { print false } } else { print true }", 0, "source nested conditional takes inner false result");
    ok &= run_boolean_if_else("if (false) { if (true) { print true } else { print false } } else { print true }", 1, "source nested conditional skips outer true block");
    ok &= reject_boolean_program("if (true) { print true }", "requires an else", "reject source if without else");
    ok &= run_boolean_if_else("if (true) { let local = true; print local } else { print false }", 1, "conditional block local Boolean declaration");
    ok &= run_boolean_if_else("if (true) { var local = false; local = !local; print local } else { print false }", 1, "conditional block mutable local reassignment");
    ok &= run_boolean_if_else("let outer = true; if (true) { let outer = false; print outer } else { print outer }", 0, "conditional block local shadows outer binding");
    ok &= reject_boolean_program("var outer = true; if (true) { outer = false; print outer } else { print outer }", "outer-scope variable", "reject outer variable mutation without value merging");
    ok &= reject_boolean_program("if (true) { let local = true; print local } else { print local }", "unknown or not-yet-declared", "reject local variable leaking across branches");
    ok &= run_boolean_if_else("if (true) { print false } else { print false }; print true", 1, "execute print after conditional join");
    ok &= run_boolean_if_else("if (false) { print true } else { print false }\nvar after = true\nafter = !after\nprint after", 0, "execute declarations and assignment after conditional");
    ok &= run_boolean_if_else("if (true) { print false } else { print true }\nif (false) { print true } else { print false }", 0, "execute sequential top-level conditionals");
    ok &= reject_boolean_program("if (true) { let local = true; print local } else { print false }\nprint local", "unknown or not-yet-declared", "reject block local after conditional join");
    ok &= reject_boolean_program("if (true) { } else { print false }", "must not be empty", "reject empty conditional block");

    ok &= run_boolean_program("let enabled = true\nlet allowed = enabled && (3 < 4)\nprint allowed", 1, "Boolean let variables");
    ok &= run_boolean_program("var ready = false\nready = !ready\nprint ready", 1, "mutable Boolean reassignment");
    ok &= run_boolean_program("let first = true; let second = false; print first || second", 1, "multiple Boolean declarations");
    ok &= reject_boolean_program("let flag = true\nflag = false\nflag", "immutable let", "reject immutable Boolean reassignment");
    ok &= reject_boolean_program("let flag = 1", "requires a comparison", "reject numeric truthiness in Boolean declarations");
    ok &= reject_boolean_program("let flag = missing", "unknown or not-yet-declared", "reject unknown Boolean variable");
    {
        ForeverIRInstruction code[] = {
            {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
            {FOREVER_IR_CONST_BOOL, 1, 0, 0, 1.0},
            {FOREVER_IR_BRANCH_FALSE_BOOL, 0, 1, 0, 5.0},
            {FOREVER_IR_PRINT_BOOL, 0, 0, 0, 0.0},
            {FOREVER_IR_JUMP, 0, 0, 0, 6.0},
            {FOREVER_IR_PRINT_BOOL, 0, 0, 0, 0.0},
            {FOREVER_IR_RETURN_BOOL, 0, 0, 0, 0.0}
        };
        ForeverIRType types[] = {FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_BOOL};
        ForeverIRTypedProgram program = {{FOREVER_IR_VERSION, 2, code, 7}, types, 2};
        ForeverIRValue result = {FOREVER_IR_TYPE_INVALID, {.boolean = 0}};
        ForeverIRError error;
        int count = 0;
        ok &= check(forever_ir_execute_typed(&program, count_print, &count, &result, &error) &&
                    count == 1 && result.type == FOREVER_IR_TYPE_BOOL,
                    "execute conditional branch and forward jump");
        code[1].immediate = 0.0;
        count = 0;
        ok &= check(forever_ir_execute_typed(&program, count_print, &count, &result, &error) &&
                    count == 1, "execute false branch path");
        code[2].immediate = 99.0;
        ok &= check(!forever_ir_verify_typed(&program, &error) &&
                    strstr(error.message, "forward instruction index") != NULL,
                    "reject out-of-range branch target");
        code[2].immediate = 5.0;
        code[2].lhs = 9;
        ok &= check(!forever_ir_verify_typed(&program, &error) &&
                    strstr(error.message, "undefined register") != NULL,
                    "reject undefined branch condition");
        {
            const ForeverIRInstruction wrong_condition_code[] = {
                {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
                {FOREVER_IR_CONST_F64, 1, 0, 0, 2.0},
                {FOREVER_IR_BRANCH_FALSE_BOOL, 0, 1, 0, 3.0},
                {FOREVER_IR_RETURN_BOOL, 0, 0, 0, 0.0}
            };
            const ForeverIRType wrong_condition_types[] = {
                FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_F64
            };
            ForeverIRTypedProgram wrong_condition_program = {
                {FOREVER_IR_VERSION, 2, wrong_condition_code, 4},
                wrong_condition_types, 2
            };
            ok &= check(!forever_ir_verify_typed(&wrong_condition_program, &error) &&
                        strstr(error.message, "requires a BOOL condition") != NULL,
                        "reject non-Boolean branch condition");
        }
        ForeverIRInstruction unsafe_code[] = {
            {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
            {FOREVER_IR_BRANCH_FALSE_BOOL, 0, 0, 0, 4.0},
            {FOREVER_IR_CONST_BOOL, 1, 0, 0, 0.0},
            {FOREVER_IR_JUMP, 0, 0, 0, 4.0},
            {FOREVER_IR_RETURN_BOOL, 0, 1, 0, 0.0}
        };
        ForeverIRType unsafe_types[] = {FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_BOOL};
        ForeverIRTypedProgram unsafe_program = {
            {FOREVER_IR_VERSION, 2, unsafe_code, 5}, unsafe_types, 2
        };
        ok &= check(!forever_ir_verify_typed(&unsafe_program, &error) &&
                    strstr(error.message, "undefined") != NULL,
                    "reject register undefined on one incoming branch");
    }
    {
        ForeverIRInstruction nested_code[] = {
            {FOREVER_IR_CONST_BOOL, 0, 0, 0, 1.0},
            {FOREVER_IR_CONST_BOOL, 1, 0, 0, 1.0},
            {FOREVER_IR_CONST_BOOL, 2, 0, 0, 1.0},
            {FOREVER_IR_CONST_BOOL, 3, 0, 0, 0.0},
            {FOREVER_IR_BRANCH_FALSE_BOOL, 0, 0, 0, 10.0},
            {FOREVER_IR_BRANCH_FALSE_BOOL, 1, 0, 0, 8.0},
            {FOREVER_IR_PRINT_BOOL, 0, 2, 0, 0.0},
            {FOREVER_IR_JUMP, 0, 0, 0, 11.0},
            {FOREVER_IR_PRINT_BOOL, 0, 3, 0, 0.0},
            {FOREVER_IR_JUMP, 0, 0, 0, 11.0},
            {FOREVER_IR_PRINT_BOOL, 0, 3, 0, 0.0},
            {FOREVER_IR_RETURN_BOOL, 0, 0, 0, 0.0}
        };
        ForeverIRType nested_types[] = {
            FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_BOOL,
            FOREVER_IR_TYPE_BOOL, FOREVER_IR_TYPE_BOOL
        };
        ForeverIRTypedProgram nested_program = {
            {FOREVER_IR_VERSION, 4, nested_code, 12}, nested_types, 4
        };
        ForeverIRValue nested_result = {FOREVER_IR_TYPE_INVALID, {.boolean = 0}};
        ForeverIRError nested_error;
        int nested_prints = 0;
        ok &= check(forever_ir_verify_typed(&nested_program, &nested_error),
                    "verify nested forward conditional branches");
        ok &= check(forever_ir_execute_typed(&nested_program, count_print,
                    &nested_prints, &nested_result, &nested_error) &&
                    nested_prints == 1 && nested_result.as.boolean == 1,
                    "execute nested true/true branch path");
        nested_code[1].immediate = 0.0;
        nested_prints = 0;
        ok &= check(forever_ir_execute_typed(&nested_program, count_print,
                    &nested_prints, &nested_result, &nested_error) &&
                    nested_prints == 1 && nested_result.as.boolean == 1,
                    "execute nested true/false branch path");
        nested_code[0].immediate = 0.0;
        nested_code[1].immediate = 1.0;
        nested_prints = 0;
        ok &= check(forever_ir_execute_typed(&nested_program, count_print,
                    &nested_prints, &nested_result, &nested_error) &&
                    nested_prints == 1 && nested_result.as.boolean == 0,
                    "execute nested false outer branch path");
    }
    return ok ? 0 : 1;
}
