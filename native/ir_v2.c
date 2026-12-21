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
                case FOREVER_IR_V2_EQ_F64: case FOREVER_IR_V2_NE_F64:
                case FOREVER_IR_V2_LT_F64: case FOREVER_IR_V2_LE_F64:
                case FOREVER_IR_V2_GT_F64: case FOREVER_IR_V2_GE_F64:
                case FOREVER_IR_V2_AND_BOOL: case FOREVER_IR_V2_OR_BOOL:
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
                ins->op == FOREVER_IR_V2_EQ_F64 || ins->op == FOREVER_IR_V2_NE_F64 ||
                ins->op == FOREVER_IR_V2_LT_F64 || ins->op == FOREVER_IR_V2_LE_F64 ||
                ins->op == FOREVER_IR_V2_GT_F64 || ins->op == FOREVER_IR_V2_GE_F64 ||
                ins->op == FOREVER_IR_V2_AND_BOOL || ins->op == FOREVER_IR_V2_OR_BOOL {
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
    }

    free(defined); free(reachable); free(predecessor_counts); free(queue);
    return 1;
}

static int v2_has_dominator(const uint64_t *dom, size_t words,
                            size_t block, size_t definition) {
    return (dom[block * words + definition / 64u] &
            (UINT64_C(1) << (definition % 64u))) != 0;
}

static int v2_use_available(uint32_t value, size_t block, size_t order,
                            const uint32_t *def_block, const size_t *def_order,
                            const uint64_t *dom, size_t words) {
    size_t definition = def_block[value];
    if (definition == block) return def_order[value] < order;
    return v2_has_dominator(dom, words, block, definition);
}

static int v2_expect_type(ForeverIRV2Error *error, size_t block,
                          ForeverIRV2Type actual, ForeverIRV2Type expected,
                          const char *message) {
    if (actual != expected) return v2_fail(error, block, message);
    return 1;
}

int forever_ir_v2_verify(const ForeverIRV2Program *p, ForeverIRV2Error *error) {
    uint32_t *def_block = NULL;
    size_t *def_order = NULL;
    ForeverIRV2Type *types = NULL;
    uint64_t *dom = NULL;
    size_t words;
    int changed;

    if (!forever_ir_v2_verify_structure(p, error)) return 0;
    if (p->block_count > UINT32_MAX)
        return v2_fail(error, 0, "too many blocks for v2 definition metadata");
    if (p->block_count > SIZE_MAX - 63u)
        return v2_fail(error, 0, "dominator matrix size overflow");
    words = (p->block_count + 63u) / 64u;
    if (words == 0 || p->block_count > SIZE_MAX / words ||
        p->block_count * words > SIZE_MAX / sizeof(*dom))
        return v2_fail(error, 0, "dominator matrix size overflow");

    def_block = (uint32_t *)calloc(p->value_count, sizeof(*def_block));
    def_order = (size_t *)calloc(p->value_count, sizeof(*def_order));
    types = (ForeverIRV2Type *)calloc(p->value_count, sizeof(*types));
    dom = (uint64_t *)calloc(p->block_count * words, sizeof(*dom));
    if (!def_block || !def_order || !types || !dom) {
        free(def_block); free(def_order); free(types); free(dom);
        return v2_fail(error, 0, "out of memory verifying IR v2 types and dominance");
    }

    /* Record the unique definition site and static type of every SSA value. */
    for (size_t i = 0; i < p->block_count; ++i) {
        const ForeverIRV2Block *b = &p->blocks[i];
        for (size_t j = 0; j < b->parameter_count; ++j) {
            const ForeverIRV2BlockParameter *param = &b->parameters[j];
            def_block[param->value_id] = (uint32_t)i;
            def_order[param->value_id] = 0;
            types[param->value_id] = param->type;
        }
        for (size_t j = 0; j < b->instruction_count; ++j) {
            const ForeverIRV2Instruction *ins = &b->instructions[j];
            ForeverIRV2Type type = FOREVER_IR_V2_TYPE_F64;
            switch (ins->op) {
                case FOREVER_IR_V2_CONST_F64:
                case FOREVER_IR_V2_ADD_F64: case FOREVER_IR_V2_SUB_F64:
                case FOREVER_IR_V2_MUL_F64: case FOREVER_IR_V2_DIV_F64:
                    type = FOREVER_IR_V2_TYPE_F64; break;
                case FOREVER_IR_V2_CONST_BOOL:
                case FOREVER_IR_V2_EQ_F64: case FOREVER_IR_V2_NE_F64:
                case FOREVER_IR_V2_LT_F64: case FOREVER_IR_V2_LE_F64:
                case FOREVER_IR_V2_GT_F64: case FOREVER_IR_V2_GE_F64:
                case FOREVER_IR_V2_NOT_BOOL: case FOREVER_IR_V2_AND_BOOL:
                case FOREVER_IR_V2_OR_BOOL:
                    type = FOREVER_IR_V2_TYPE_BOOL; break;
                case FOREVER_IR_V2_PRINT_F64: case FOREVER_IR_V2_PRINT_BOOL:
                    continue;
                default:
                    free(def_block); free(def_order); free(types); free(dom);
                    return v2_fail(error, i, "unknown IR v2 instruction opcode");
            }
            def_block[ins->dst] = (uint32_t)i;
            def_order[ins->dst] = j + 1u;
            types[ins->dst] = type;
        }
    }

    /* Compute block dominators by fixed-point intersection over predecessor sets. */
    for (size_t i = 0; i < p->block_count; ++i) {
        uint64_t *row = dom + i * words;
        if (i == 0) row[0] = UINT64_C(1);
        else {
            for (size_t w = 0; w < words; ++w) row[w] = UINT64_MAX;
            if (p->block_count % 64u)
                row[words - 1u] = (UINT64_C(1) << (p->block_count % 64u)) - 1u;
        }
    }
    do {
        changed = 0;
        for (size_t i = 1; i < p->block_count; ++i) {
            uint64_t *row = dom + i * words;
            uint64_t *next = (uint64_t *)calloc(words, sizeof(*next));
            int first = 1;
            if (!next) {
                free(def_block); free(def_order); free(types); free(dom);
                return v2_fail(error, i, "out of memory computing dominators");
            }
            for (size_t pred = 0; pred < p->block_count; ++pred) {
                const ForeverIRV2Terminator *term = &p->blocks[pred].terminator;
                int edge = (term->kind == FOREVER_IR_V2_JUMP &&
                            term->true_target == p->blocks[i].id) ||
                           (term->kind == FOREVER_IR_V2_BRANCH_BOOL &&
                            (term->true_target == p->blocks[i].id ||
                             term->false_target == p->blocks[i].id));
                if (!edge) continue;
                const uint64_t *pred_row = dom + pred * words;
                if (first) {
                    memcpy(next, pred_row, words * sizeof(*next));
                    first = 0;
                } else {
                    for (size_t w = 0; w < words; ++w) next[w] &= pred_row[w];
                }
            }
            if (first) {
                free(next); free(def_block); free(def_order); free(types); free(dom);
                return v2_fail(error, i, "reachable block has no predecessor");
            }
            next[i / 64u] |= UINT64_C(1) << (i % 64u);
            if (memcmp(row, next, words * sizeof(*row)) != 0) {
                memcpy(row, next, words * sizeof(*row));
                changed = 1;
            }
            free(next);
        }
    } while (changed);

    /* A block parameter input must be available at the end of its exact predecessor. */
    for (size_t i = 0; i < p->block_count; ++i) {
        const ForeverIRV2Block *b = &p->blocks[i];
        for (size_t j = 0; j < b->parameter_count; ++j) {
            const ForeverIRV2BlockParameter *param = &b->parameters[j];
            for (size_t k = 0; k < param->incoming_count; ++k) {
                size_t pred = v2_find_block(p, param->incoming[k].predecessor_block_id);
                uint32_t value = param->incoming[k].value_id;
                size_t order = p->blocks[pred].instruction_count + 1u;
                if (!v2_use_available(value, pred, order, def_block, def_order, dom, words)) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return v2_fail(error, i, "block parameter input is not available on its predecessor edge");
                }
                if (!v2_expect_type(error, i, types[value], param->type,
                                    "block parameter input type mismatch")) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return 0;
                }
            }
        }
    }

    /* Validate instruction operand availability and types in execution order. */
    for (size_t i = 0; i < p->block_count; ++i) {
        const ForeverIRV2Block *b = &p->blocks[i];
        for (size_t j = 0; j < b->instruction_count; ++j) {
            const ForeverIRV2Instruction *ins = &b->instructions[j];
            size_t order = j + 1u;
            if (ins->op == FOREVER_IR_V2_ADD_F64 || ins->op == FOREVER_IR_V2_SUB_F64 ||
                ins->op == FOREVER_IR_V2_MUL_F64 || ins->op == FOREVER_IR_V2_DIV_F64 ||
                ins->op == FOREVER_IR_V2_EQ_F64 || ins->op == FOREVER_IR_V2_NE_F64 ||
                ins->op == FOREVER_IR_V2_LT_F64 || ins->op == FOREVER_IR_V2_LE_F64 ||
                ins->op == FOREVER_IR_V2_GT_F64 || ins->op == FOREVER_IR_V2_GE_F64 ||
                ins->op == FOREVER_IR_V2_AND_BOOL || ins->op == FOREVER_IR_V2_OR_BOOL {
                if (!v2_use_available(ins->lhs, i, order, def_block, def_order, dom, words) ||
                    !v2_use_available(ins->rhs, i, order, def_block, def_order, dom, words)) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return v2_fail(error, i, "instruction operand is not available on this path");
                }
                if (!v2_expect_type(error, i, types[ins->lhs], FOREVER_IR_V2_TYPE_F64,
                                    "numeric instruction requires F64 left operand") ||
                    !v2_expect_type(error, i, types[ins->rhs], FOREVER_IR_V2_TYPE_F64,
                                    "numeric instruction requires F64 right operand") ||
                    !v2_expect_type(error, i, types[ins->dst],
                                    (ins->op == FOREVER_IR_V2_EQ_F64 || ins->op == FOREVER_IR_V2_NE_F64 ||
                                     ins->op == FOREVER_IR_V2_LT_F64 || ins->op == FOREVER_IR_V2_LE_F64 ||
                                     ins->op == FOREVER_IR_V2_GT_F64 || ins->op == FOREVER_IR_V2_GE_F64) ?
                                    FOREVER_IR_V2_TYPE_BOOL : FOREVER_IR_V2_TYPE_F64,
                                    "numeric instruction destination type mismatch")) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return 0;
                }
            } else if (ins->op == FOREVER_IR_V2_AND_BOOL ||
                       ins->op == FOREVER_IR_V2_OR_BOOL) {
                if (!v2_use_available(ins->lhs, i, order, def_block, def_order, dom, words) ||
                    !v2_use_available(ins->rhs, i, order, def_block, def_order, dom, words)) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return v2_fail(error, i, "Boolean operands are not available on this path");
                }
                if (!v2_expect_type(error, i, types[ins->lhs], FOREVER_IR_V2_TYPE_BOOL,
                                    "Boolean operation requires BOOL left operand") ||
                    !v2_expect_type(error, i, types[ins->rhs], FOREVER_IR_V2_TYPE_BOOL,
                                    "Boolean operation requires BOOL right operand") ||
                    !v2_expect_type(error, i, types[ins->dst], FOREVER_IR_V2_TYPE_BOOL,
                                    "Boolean operation destination must be BOOL")) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return 0;
                }
            } else if (ins->op == FOREVER_IR_V2_NOT_BOOL) {
                if (!v2_use_available(ins->lhs, i, order, def_block, def_order, dom, words)) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return v2_fail(error, i, "Boolean operand is not available on this path");
                }
                if (!v2_expect_type(error, i, types[ins->lhs], FOREVER_IR_V2_TYPE_BOOL,
                                    "Boolean NOT requires BOOL operand") ||
                    !v2_expect_type(error, i, types[ins->dst], FOREVER_IR_V2_TYPE_BOOL,
                                    "Boolean NOT destination must be BOOL")) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return 0;
                }
            } else if (ins->op == FOREVER_IR_V2_PRINT_F64 ||
                       ins->op == FOREVER_IR_V2_PRINT_BOOL) {
                ForeverIRV2Type expected = ins->op == FOREVER_IR_V2_PRINT_F64 ?
                                           FOREVER_IR_V2_TYPE_F64 : FOREVER_IR_V2_TYPE_BOOL;
                if (!v2_use_available(ins->lhs, i, order, def_block, def_order, dom, words)) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return v2_fail(error, i, "print operand is not available on this path");
                }
                if (!v2_expect_type(error, i, types[ins->lhs], expected,
                                    "print operand type mismatch")) {
                    free(def_block); free(def_order); free(types); free(dom);
                    return 0;
                }
            }
        }
    }

    /* Conditions and returns must be available at their block terminator and match its type. */
    for (size_t i = 0; i < p->block_count; ++i) {
        const ForeverIRV2Block *b = &p->blocks[i];
        const ForeverIRV2Terminator *term = &b->terminator;
        if (term->kind == FOREVER_IR_V2_JUMP) continue;
        size_t order = b->instruction_count + 1u;
        if (!v2_use_available(term->value_id, i, order, def_block, def_order, dom, words)) {
            free(def_block); free(def_order); free(types); free(dom);
            return v2_fail(error, i, "terminator value is not available on this path");
        }
        ForeverIRV2Type expected = term->kind == FOREVER_IR_V2_BRANCH_BOOL ||
                                   term->kind == FOREVER_IR_V2_RETURN_BOOL ?
                                   FOREVER_IR_V2_TYPE_BOOL : FOREVER_IR_V2_TYPE_F64;
        if (!v2_expect_type(error, i, types[term->value_id], expected,
                            term->kind == FOREVER_IR_V2_BRANCH_BOOL ?
                            "branch condition must be BOOL" : "return value type mismatch")) {
            free(def_block); free(def_order); free(types); free(dom);
            return 0;
        }
    }

    free(def_block); free(def_order); free(types); free(dom);
    return 1;
}

int forever_ir_v2_execute(const ForeverIRV2Program *p,
                          ForeverIRV2PrintFn print_fn, void *print_context,
                          size_t max_steps, ForeverIRV2Value *result,
                          ForeverIRV2Error *error) {
    ForeverIRV2Value *values;
    size_t block_index = 0, steps = 0;
    uint32_t predecessor_id = 0;
    int has_predecessor = 0;

    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!result) return v2_fail(error, 0, "result pointer is null");
    if (max_steps == 0) return v2_fail(error, 0, "execution step limit must be greater than zero");
    if (!forever_ir_v2_verify(p, error)) return 0;

    values = (ForeverIRV2Value *)calloc(p->value_count, sizeof(*values));
    if (!values) return v2_fail(error, 0, "out of memory executing IR v2");

    for (;;) {
        const ForeverIRV2Block *block = &p->blocks[block_index];

        /* Materialize each phi-like block parameter from the edge just taken. */
        if (has_predecessor) {
            for (size_t i = 0; i < block->parameter_count; ++i) {
                const ForeverIRV2BlockParameter *param = &block->parameters[i];
                size_t k;
                for (k = 0; k < param->incoming_count; ++k)
                    if (param->incoming[k].predecessor_block_id == predecessor_id) break;
                if (k == param->incoming_count) {
                    free(values);
                    return v2_fail(error, block_index, "missing runtime block parameter input");
                }
                values[param->value_id] = values[param->incoming[k].value_id];
            }
        }

        for (size_t i = 0; i < block->instruction_count; ++i) {
            const ForeverIRV2Instruction *ins = &block->instructions[i];
            if (steps >= max_steps) {
                free(values);
                return v2_fail(error, block_index, "execution step limit exceeded");
            }
            steps++;
            switch (ins->op) {
                case FOREVER_IR_V2_CONST_F64:
                    values[ins->dst].type = FOREVER_IR_V2_TYPE_F64;
                    values[ins->dst].as.f64 = ins->immediate;
                    break;
                case FOREVER_IR_V2_CONST_BOOL:
                    values[ins->dst].type = FOREVER_IR_V2_TYPE_BOOL;
                    values[ins->dst].as.boolean = ins->immediate != 0.0;
                    break;
                case FOREVER_IR_V2_ADD_F64:
                case FOREVER_IR_V2_SUB_F64:
                case FOREVER_IR_V2_MUL_F64:
                case FOREVER_IR_V2_DIV_F64: {
                    double lhs = values[ins->lhs].as.f64;
                    double rhs = values[ins->rhs].as.f64;
                    double value;
                    if (ins->op == FOREVER_IR_V2_DIV_F64 && rhs == 0.0) {
                        free(values);
                        return v2_fail(error, block_index, "division by zero");
                    }
                    if (ins->op == FOREVER_IR_V2_ADD_F64) value = lhs + rhs;
                    else if (ins->op == FOREVER_IR_V2_SUB_F64) value = lhs - rhs;
                    else if (ins->op == FOREVER_IR_V2_MUL_F64) value = lhs * rhs;
                    else value = lhs / rhs;
                    if (!isfinite(value)) {
                        free(values);
                        return v2_fail(error, block_index, "non-finite arithmetic result");
                    }
                    values[ins->dst].type = FOREVER_IR_V2_TYPE_F64;
                    values[ins->dst].as.f64 = value;
                    break;
                }
                case FOREVER_IR_V2_EQ_F64: case FOREVER_IR_V2_NE_F64:
                case FOREVER_IR_V2_LT_F64: case FOREVER_IR_V2_LE_F64:
                case FOREVER_IR_V2_GT_F64: case FOREVER_IR_V2_GE_F64:
                    values[ins->dst].type = FOREVER_IR_V2_TYPE_BOOL;
                    if (ins->op == FOREVER_IR_V2_EQ_F64) values[ins->dst].as.boolean = values[ins->lhs].as.f64 == values[ins->rhs].as.f64;
                    else if (ins->op == FOREVER_IR_V2_NE_F64) values[ins->dst].as.boolean = values[ins->lhs].as.f64 != values[ins->rhs].as.f64;
                    else if (ins->op == FOREVER_IR_V2_LT_F64) values[ins->dst].as.boolean = values[ins->lhs].as.f64 < values[ins->rhs].as.f64;
                    else if (ins->op == FOREVER_IR_V2_LE_F64) values[ins->dst].as.boolean = values[ins->lhs].as.f64 <= values[ins->rhs].as.f64;
                    else if (ins->op == FOREVER_IR_V2_GT_F64) values[ins->dst].as.boolean = values[ins->lhs].as.f64 > values[ins->rhs].as.f64;
                    else values[ins->dst].as.boolean = values[ins->lhs].as.f64 >= values[ins->rhs].as.f64;
                    break;
                case FOREVER_IR_V2_AND_BOOL: case FOREVER_IR_V2_OR_BOOL:
                    values[ins->dst].type = FOREVER_IR_V2_TYPE_BOOL;
                    values[ins->dst].as.boolean = ins->op == FOREVER_IR_V2_AND_BOOL ?
                        (values[ins->lhs].as.boolean && values[ins->rhs].as.boolean) :
                        (values[ins->lhs].as.boolean || values[ins->rhs].as.boolean);
                    break;
                case FOREVER_IR_V2_NOT_BOOL:
                    values[ins->dst].type = FOREVER_IR_V2_TYPE_BOOL;
                    values[ins->dst].as.boolean = !values[ins->lhs].as.boolean;
                    break;
                case FOREVER_IR_V2_PRINT_F64:
                case FOREVER_IR_V2_PRINT_BOOL:
                    if (!print_fn) {
                        free(values);
                        return v2_fail(error, block_index, "print requires a host callback");
                    }
                    if (!print_fn(&values[ins->lhs], print_context)) {
                        free(values);
                        return v2_fail(error, block_index, "print callback failed");
                    }
                    break;
                default:
                    free(values);
                    return v2_fail(error, block_index, "unknown IR v2 instruction during execution");
            }
        }

        if (steps >= max_steps) {
            free(values);
            return v2_fail(error, block_index, "execution step limit exceeded");
        }
        steps++;
        const ForeverIRV2Terminator *term = &block->terminator;
        if (term->kind == FOREVER_IR_V2_RETURN_F64 ||
            term->kind == FOREVER_IR_V2_RETURN_BOOL) {
            *result = values[term->value_id];
            free(values);
            return 1;
        }
        predecessor_id = block->id;
        has_predecessor = 1;
        if (term->kind == FOREVER_IR_V2_JUMP)
            block_index = v2_find_block(p, term->true_target);
        else
            block_index = v2_find_block(p, values[term->value_id].as.boolean ?
                                        term->true_target : term->false_target);
    }
}
