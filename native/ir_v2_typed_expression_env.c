#include "ir_v2.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/*
 * Dispatch a typed expression fragment without exposing partial output.
 * Boolean parsing is attempted first because comparisons produce BOOL values;
 * a failed attempt is isolated in scratch storage before numeric parsing.
 */
int forever_ir_v2_compile_typed_expression_with_bindings(
    const char *source,
    const ForeverIRV2SourceBinding *bindings,
    size_t binding_count,
    uint32_t first_value_id,
    ForeverIRV2Instruction *storage,
    size_t capacity,
    size_t *out_instruction_count,
    uint32_t *out_value_id,
    uint32_t *out_next_value_id,
    ForeverIRV2Type *out_type,
    ForeverIRV2Error *error) {
    ForeverIRV2Instruction *scratch = NULL;
    size_t count = 0;
    uint32_t value = 0, next = first_value_id;
    ForeverIRV2Error attempt = {0, ""};
    int ok = 0;

    if (error) {
        error->block_index = 0;
        error->message[0] = '\0';
    }
    if (out_instruction_count) *out_instruction_count = 0;
    if (out_value_id) *out_value_id = 0;
    if (out_next_value_id) *out_next_value_id = first_value_id;
    if (out_type) *out_type = FOREVER_IR_V2_TYPE_F64;

    if (!source || (!bindings && binding_count) || !storage || capacity == 0 ||
        !out_instruction_count || !out_value_id || !out_next_value_id ||
        !out_type || capacity > SIZE_MAX / sizeof(*scratch)) {
        if (error) {
            (void)snprintf(error->message, sizeof(error->message),
                           "invalid typed IR v2 expression compiler argument");
        }
        return 0;
    }

    scratch = (ForeverIRV2Instruction *)calloc(capacity, sizeof(*scratch));
    if (!scratch) {
        if (error) (void)snprintf(error->message, sizeof(error->message),
                                  "out of memory compiling typed IR v2 expression");
        return 0;
    }

    ok = forever_ir_v2_compile_bool_expression_with_bindings(
        source, bindings, binding_count, first_value_id, scratch, capacity,
        &count, &value, &next, &attempt);
    if (ok) {
        *out_type = FOREVER_IR_V2_TYPE_BOOL;
    } else {
        memset(scratch, 0, capacity * sizeof(*scratch));
        count = 0;
        value = 0;
        next = first_value_id;
        ok = forever_ir_v2_compile_f64_expression_with_bindings(
            source, bindings, binding_count, first_value_id, scratch, capacity,
            &count, &value, &next, &attempt);
        if (ok) *out_type = FOREVER_IR_V2_TYPE_F64;
    }

    if (!ok) {
        if (error) *error = attempt;
        free(scratch);
        return 0;
    }

    memcpy(storage, scratch, count * sizeof(*storage));
    *out_instruction_count = count;
    *out_value_id = value;
    *out_next_value_id = next;
    if (error) {
        error->block_index = 0;
        error->message[0] = '\0';
    }
    free(scratch);
    return 1;
}
