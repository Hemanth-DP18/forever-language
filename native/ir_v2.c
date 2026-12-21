#include "ir_v2.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int v2_fail(ForeverIRV2Error *error, size_t block, const char *message) {
    if (error) {
        error->block_index = block;
        (void)snprintf(error->message, sizeof(error->message), "%s", message);
    }
    return 0;
}

static size_t v2_find_block(const ForeverIRV2Program *p, uint32_t id) {
    for (size_t i = 0; i < p->block_count; ++i)
        if (p->blocks[i].id == id) return i;
    return p->block_count;
}

static int v2_define(unsigned char *defined, uint32_t count, uint32_t id) {
    if (id >= count || defined[id]) return 0;
    defined[id] = 1;
    return 1;
}

int forever_ir_v2_verify_structure(const ForeverIRV2Program *p,
                                   ForeverIRV2Error *error) {
    unsigned char *defined = NULL, *reachable = NULL;
    size_t *predecessor_counts = NULL;
    size_t *queue = NULL;
    size_t head = 0, tail = 0;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!p) return v2_fail(error, 0, "program is null");
    if (p->version != FOREVER_IR_V2_VERSION)
        return v2_fail(error, 0, "unsupported IR v2 version");
    if (!p->blocks || p->block_count == 0)
        return v2_fail(error, 0, "program must contain at least one block");
    if (p->value_count == 0)
        return v2_fail(error, 0, "value count must be greater than zero");
    if (p->block_count > SIZE_MAX / sizeof(*predecessor_counts))
        return v2_fail(error, 0, "block count overflow");

    defined = (unsigned char *)calloc(p->value_count, 1);
    reachable = (unsigned char *)calloc(p->block_count, 1);
    predecessor_counts = (size_t *)calloc(p->block_count, sizeof(*predecessor_counts));
    queue = (size_t *)calloc(p->block_count, sizeof(*queue));
    if (!defined || !reachable || !predecessor_counts || !queue) {
        free(defined); free(reachable); free(predecessor_counts); free(queue);
        return v2_fail(error, 0, "out of memory verifying IR v2");
    }

    /* Block identities must be unique. Entry is the first block and has no predecessors. */
    for (size_t i = 0; i < p->block_count; ++i) {
        for (size_t j = i + 1; j < p->block_count; ++j) {
            if (p->blocks[i].id == p->blocks[j].id) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "duplicate block id");
            }
        }
    }

    /* Collect predecessor counts and validate every terminator target. */
    for (size_t i = 0; i < p->block_count; ++i) {
        const ForeverIRV2Block *b = &p->blocks[i];
        size_t targets[2], target_count = 0;
        switch (b->terminator.kind) {
            case FOREVER_IR_V2_JUMP:
                targets[target_count++] = v2_find_block(p, b->terminator.true_target);
                break;
            case FOREVER_IR_V2_BRANCH_BOOL:
                if (b->terminator.value_id >= p->value_count) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "branch condition value is out of range");
                }
                if (b->terminator.true_target == b->terminator.false_target) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "conditional branch targets must be distinct");
                }
                targets[target_count++] = v2_find_block(p, b->terminator.true_target);
                targets[target_count++] = v2_find_block(p, b->terminator.false_target);
                break;
            case FOREVER_IR_V2_RETURN_F64:
            case FOREVER_IR_V2_RETURN_BOOL:
                if (b->terminator.value_id >= p->value_count) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "return value is out of range");
                }
                break;
            default:
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "invalid block terminator");
        }
        for (size_t t = 0; t < target_count; ++t) {
            if (targets[t] == p->block_count) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "terminator targets an unknown block");
            }
            predecessor_counts[targets[t]]++;
        }
    }

    if (predecessor_counts[0] != 0) {
        free(defined); free(reachable); free(predecessor_counts); free(queue);
        return v2_fail(error, 0, "entry block must not have predecessors");
    }

    /* Each block parameter defines one SSA value; each instruction defines one value. */
    for (size_t i = 0; i < p->block_count; ++i) {
        const ForeverIRV2Block *b = &p->blocks[i];
        if ((b->parameter_count && !b->parameters) ||
            (b->instruction_count && !b->instructions)) {
            free(defined); free(reachable); free(predecessor_counts); free(queue);
            return v2_fail(error, i, "block storage is null");
        }
        if (i == 0 && b->parameter_count != 0) {
            free(defined); free(reachable); free(predecessor_counts); free(queue);
            return v2_fail(error, i, "entry block cannot have block parameters");
        }
        for (size_t j = 0; j < b->parameter_count; ++j) {
            const ForeverIRV2BlockParameter *param = &b->parameters[j];
            if (param->type != FOREVER_IR_V2_TYPE_F64 &&
                param->type != FOREVER_IR_V2_TYPE_BOOL) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "block parameter has invalid type");
            }
            if (!v2_define(defined, p->value_count, param->value_id)) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "block parameter value is invalid or defined more than once");
            }
            if (param->incoming_count != predecessor_counts[i] ||
                (param->incoming_count && !param->incoming)) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "block parameter must have one input per predecessor");
            }
            for (size_t k = 0; k < param->incoming_count; ++k) {
                size_t pred = v2_find_block(p, param->incoming[k].predecessor_block_id);
                if (pred == p->block_count) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "block parameter names an unknown predecessor");
                }
                int is_pred = 0;
                const ForeverIRV2Terminator *term = &p->blocks[pred].terminator;
                if (term->kind == FOREVER_IR_V2_JUMP)
                    is_pred = term->true_target == b->id;
                else if (term->kind == FOREVER_IR_V2_BRANCH_BOOL)
                    is_pred = term->true_target == b->id || term->false_target == b->id;
                if (!is_pred) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "block parameter input is not from a predecessor");
                }
                for (size_t q = k + 1; q < param->incoming_count; ++q) {
                    if (param->incoming[k].predecessor_block_id ==
                        param->incoming[q].predecessor_block_id) {
                        free(defined); free(reachable); free(predecessor_counts); free(queue);
                        return v2_fail(error, i, "duplicate block parameter predecessor");
                    }
                }
                if (param->incoming[k].value_id >= p->value_count) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "block parameter input value is out of range");
                }
            }
        }
        for (size_t j = 0; j < b->instruction_count; ++j) {
            const ForeverIRV2Instruction *ins = &b->instructions[j];
            int writes = 1;
            switch (ins->op) {
                case FOREVER_IR_V2_CONST_F64:
                    if (!isfinite(ins->immediate)) {
                        free(defined); free(reachable); free(predecessor_counts); free(queue);
                        return v2_fail(error, i, "F64 constant must be finite");
                    }
                    break;
                case FOREVER_IR_V2_CONST_BOOL:
                    if (ins->immediate != 0.0 && ins->immediate != 1.0) {
                        free(defined); free(reachable); free(predecessor_counts); free(queue);
                        return v2_fail(error, i, "Boolean constant must be zero or one");
                    }
                    break;
                case FOREVER_IR_V2_ADD_F64: case FOREVER_IR_V2_SUB_F64:
                case FOREVER_IR_V2_MUL_F64: case FOREVER_IR_V2_DIV_F64:
                case FOREVER_IR_V2_EQ_F64:
                    if (ins->lhs >= p->value_count || ins->rhs >= p->value_count) {
                        free(defined); free(reachable); free(predecessor_counts); free(queue);
                        return v2_fail(error, i, "instruction operand is out of range");
                    }
                    break;
                case FOREVER_IR_V2_NOT_BOOL:
                case FOREVER_IR_V2_PRINT_F64:
                case FOREVER_IR_V2_PRINT_BOOL:
                    if (ins->lhs >= p->value_count) {
                        free(defined); free(reachable); free(predecessor_counts); free(queue);
                        return v2_fail(error, i, "instruction operand is out of range");
                    }
                    if (ins->op == FOREVER_IR_V2_PRINT_F64 ||
                        ins->op == FOREVER_IR_V2_PRINT_BOOL) writes = 0;
                    break;
                default:
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "unknown IR v2 instruction opcode");
            }
            if (writes && !v2_define(defined, p->value_count, ins->dst)) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "instruction destination is invalid or defined more than once");
            }
        }
    }

    /* All referenced values must at least have one global definition.
       Edge-sensitive availability and type compatibility are checked in a later pass. */
    for (size_t i = 0; i < p->block_count; ++i) {
        const ForeverIRV2Block *b = &p->blocks[i];
        for (size_t j = 0; j < b->parameter_count; ++j)
            for (size_t k = 0; k < b->parameters[j].incoming_count; ++k)
                if (!defined[b->parameters[j].incoming[k].value_id]) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "block parameter references an undefined value");
                }
        for (size_t j = 0; j < b->instruction_count; ++j) {
            const ForeverIRV2Instruction *ins = &b->instructions[j];
            if (ins->op == FOREVER_IR_V2_ADD_F64 || ins->op == FOREVER_IR_V2_SUB_F64 ||
                ins->op == FOREVER_IR_V2_MUL_F64 || ins->op == FOREVER_IR_V2_DIV_F64 ||
                ins->op == FOREVER_IR_V2_EQ_F64) {
                if (!defined[ins->lhs] || !defined[ins->rhs]) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "instruction references an undefined value");
                }
            } else if (ins->op == FOREVER_IR_V2_NOT_BOOL ||
                       ins->op == FOREVER_IR_V2_PRINT_F64 ||
                       ins->op == FOREVER_IR_V2_PRINT_BOOL) {
                if (!defined[ins->lhs]) {
                    free(defined); free(reachable); free(predecessor_counts); free(queue);
                    return v2_fail(error, i, "instruction references an undefined value");
                }
            }
        }
        if (b->terminator.kind == FOREVER_IR_V2_BRANCH_BOOL ||
            b->terminator.kind == FOREVER_IR_V2_RETURN_F64 ||
            b->terminator.kind == FOREVER_IR_V2_RETURN_BOOL) {
            if (!defined[b->terminator.value_id]) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "terminator references an undefined value");
            }
        }
    }

    /* Every block must be reachable from entry. */
    reachable[0] = 1;
    queue[tail++] = 0;
    while (head < tail) {
        size_t i = queue[head++];
        const ForeverIRV2Terminator *term = &p->blocks[i].terminator;
        size_t targets[2], count = 0;
        if (term->kind == FOREVER_IR_V2_JUMP)
            targets[count++] = v2_find_block(p, term->true_target);
        else if (term->kind == FOREVER_IR_V2_BRANCH_BOOL) {
            targets[count++] = v2_find_block(p, term->true_target);
            targets[count++] = v2_find_block(p, term->false_target);
        }
        for (size_t j = 0; j < count; ++j) {
            if (!reachable[targets[j]]) {
                reachable[targets[j]] = 1;
                queue[tail++] = targets[j];
            }
        }
    }
    for (size_t i = 0; i < p->block_count; ++i) {
        if (!reachable[i]) {
            free(defined); free(reachable); free(predecessor_counts); free(queue);
            return v2_fail(error, i, "unreachable block");
        }
        if (p->blocks[i].parameter_count != predecessor_counts[i]) {
            /* Every parameter is a phi-like value, so its inputs were checked above. */
            if (p->blocks[i].parameter_count != 0) {
                free(defined); free(reachable); free(predecessor_counts); free(queue);
                return v2_fail(error, i, "block parameter predecessor count mismatch");
            }
        }
    }

    free(defined); free(reachable); free(predecessor_counts); free(queue);
    return 1;
}
