#include "ir_v2_compiler_context.h"

#include <ctype.h>
#include <stdio.h>
#include <string.h>

static int context_fail(ForeverIRV2Error *error, size_t offset,
                        const char *message) {
    if (error) {
        error->block_index = 0;
        (void)snprintf(error->message, sizeof(error->message),
                       "source byte %zu: %s", offset, message);
    }
    return 0;
}

static int valid_type(ForeverIRV2Type type) {
    return type == FOREVER_IR_V2_TYPE_F64 || type == FOREVER_IR_V2_TYPE_BOOL;
}

static int valid_identifier(const char *name) {
    const unsigned char *p = (const unsigned char *)name;
    size_t length = 0;
    if (!p || !(isalpha(*p) || *p == '_')) return 0;
    while (*p) {
        if (!(isalnum(*p) || *p == '_')) return 0;
        ++length;
        if (length >= FOREVER_IR_V2_SOURCE_NAME_CAPACITY) return 0;
        ++p;
    }
    return length != 0;
}

static const ForeverIRV2SourceScope *find_scope(
    const ForeverIRV2CompilerContext *context, uint32_t id) {
    for (size_t i = context->scope_count; i > 0; --i) {
        const ForeverIRV2SourceScope *scope = &context->scopes[i - 1];
        if (scope->id == id) return scope;
    }
    return NULL;
}

static ForeverIRV2SourceSymbol *find_symbol_in_scope(
    ForeverIRV2CompilerContext *context, const char *name, uint32_t scope_id) {
    for (size_t i = context->symbol_count; i > 0; --i) {
        ForeverIRV2SourceSymbol *symbol = &context->symbols[i - 1];
        if (symbol->scope_id == scope_id && strcmp(symbol->name, name) == 0)
            return symbol;
    }
    return NULL;
}

int forever_ir_v2_context_init(ForeverIRV2CompilerContext *context,
                               ForeverIRV2SourceSymbol *symbols,
                               size_t symbol_capacity,
                               ForeverIRV2SourceScope *scopes,
                               size_t scope_capacity,
                               ForeverIRV2Error *error) {
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!context || !symbols || symbol_capacity == 0 || !scopes ||
        scope_capacity == 0)
        return context_fail(error, 0, "invalid compiler context storage");
    if (symbol_capacity > SIZE_MAX / sizeof(*symbols) ||
        scope_capacity > SIZE_MAX / sizeof(*scopes))
        return context_fail(error, 0, "compiler context capacity overflow");

    memset(context, 0, sizeof(*context));
    context->symbols = symbols;
    context->symbol_capacity = symbol_capacity;
    context->scopes = scopes;
    context->scope_capacity = scope_capacity;
    context->current_scope_id = 0;
    context->next_scope_id = 1;
    context->scopes[0] = (ForeverIRV2SourceScope){0, FOREVER_IR_V2_NO_SCOPE};
    context->scope_count = 1;
    return 1;
}

int forever_ir_v2_context_push_scope(ForeverIRV2CompilerContext *context,
                                     ForeverIRV2Error *error) {
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!context || !context->scopes || context->scope_count == 0)
        return context_fail(error, 0, "compiler context is not initialized");
    if (context->scope_count >= context->scope_capacity)
        return context_fail(error, 0, "source scope capacity exhausted");
    if (context->next_scope_id == FOREVER_IR_V2_NO_SCOPE)
        return context_fail(error, 0, "source scope ID overflow");

    context->scopes[context->scope_count++] =
        (ForeverIRV2SourceScope){context->next_scope_id,
                                 context->current_scope_id};
    context->current_scope_id = context->next_scope_id++;
    return 1;
}

int forever_ir_v2_context_pop_scope(ForeverIRV2CompilerContext *context,
                                    ForeverIRV2Error *error) {
    const ForeverIRV2SourceScope *scope;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!context || !context->scopes || context->scope_count == 0)
        return context_fail(error, 0, "compiler context is not initialized");
    scope = find_scope(context, context->current_scope_id);
    if (!scope || scope->parent_id == FOREVER_IR_V2_NO_SCOPE)
        return context_fail(error, 0, "cannot leave the root source scope");
    context->current_scope_id = scope->parent_id;
    return 1;
}

int forever_ir_v2_context_declare(ForeverIRV2CompilerContext *context,
                                  const char *name,
                                  ForeverIRV2Type type,
                                  int is_mutable,
                                  int initialized,
                                  uint32_t initial_value_id,
                                  ForeverIRV2SourceSpan declaration_span,
                                  uint32_t *out_symbol_id,
                                  ForeverIRV2Error *error) {
    ForeverIRV2SourceSymbol *symbol;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (out_symbol_id) *out_symbol_id = 0;
    if (!context || !context->symbols || !context->scopes ||
        context->scope_count == 0)
        return context_fail(error, declaration_span.start,
                            "compiler context is not initialized");
    if (!valid_identifier(name))
        return context_fail(error, declaration_span.start,
                            "invalid or overlong source identifier");
    if (!valid_type(type))
        return context_fail(error, declaration_span.start,
                            "unsupported source binding type");
    if (declaration_span.end < declaration_span.start)
        return context_fail(error, declaration_span.start,
                            "invalid source span");
    if (find_symbol_in_scope(context, name, context->current_scope_id))
        return context_fail(error, declaration_span.start,
                            "duplicate declaration in the same source scope");
    if (context->symbol_count >= context->symbol_capacity)
        return context_fail(error, declaration_span.start,
                            "source symbol capacity exhausted");
    if (context->next_symbol_id == FOREVER_IR_V2_NO_SCOPE)
        return context_fail(error, declaration_span.start,
                            "source symbol ID overflow");

    symbol = &context->symbols[context->symbol_count++];
    memset(symbol, 0, sizeof(*symbol));
    symbol->id = context->next_symbol_id++;
    symbol->scope_id = context->current_scope_id;
    (void)snprintf(symbol->name, sizeof(symbol->name), "%s", name);
    symbol->type = type;
    symbol->is_mutable = is_mutable != 0;
    symbol->initialized = initialized != 0;
    symbol->current_value_id = initialized ? initial_value_id : 0;
    symbol->declaration_span = declaration_span;
    if (out_symbol_id) *out_symbol_id = symbol->id;
    return 1;
}

const ForeverIRV2SourceSymbol *forever_ir_v2_context_lookup(
    const ForeverIRV2CompilerContext *context, const char *name) {
    uint32_t scope_id;
    if (!context || !context->symbols || !context->scopes || !name ||
        context->scope_count == 0)
        return NULL;
    scope_id = context->current_scope_id;
    for (;;) {
        for (size_t i = context->symbol_count; i > 0; --i) {
            const ForeverIRV2SourceSymbol *symbol = &context->symbols[i - 1];
            if (symbol->scope_id == scope_id && strcmp(symbol->name, name) == 0)
                return symbol;
        }
        const ForeverIRV2SourceScope *scope = find_scope(context, scope_id);
        if (!scope || scope->parent_id == FOREVER_IR_V2_NO_SCOPE) return NULL;
        scope_id = scope->parent_id;
    }
}

int forever_ir_v2_context_read(const ForeverIRV2CompilerContext *context,
                               const char *name,
                               ForeverIRV2SourceSpan read_span,
                               uint32_t *out_value_id,
                               ForeverIRV2Type *out_type,
                               ForeverIRV2Error *error) {
    const ForeverIRV2SourceSymbol *symbol;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (out_value_id) *out_value_id = 0;
    if (!context || !name || !out_value_id || !out_type)
        return context_fail(error, read_span.start,
                            "invalid source binding read");
    if (read_span.end < read_span.start)
        return context_fail(error, read_span.start, "invalid source span");
    symbol = forever_ir_v2_context_lookup(context, name);
    if (!symbol)
        return context_fail(error, read_span.start,
                            "read of an unknown source binding");
    if (!symbol->initialized)
        return context_fail(error, read_span.start,
                            "source binding may be used before initialization");
    *out_value_id = symbol->current_value_id;
    *out_type = symbol->type;
    return 1;
}

int forever_ir_v2_context_assign(ForeverIRV2CompilerContext *context,
                                 const char *name,
                                 ForeverIRV2Type type,
                                 uint32_t value_id,
                                 ForeverIRV2SourceSpan assignment_span,
                                 ForeverIRV2Error *error) {
    const ForeverIRV2SourceSymbol *visible;
    ForeverIRV2SourceSymbol *symbol;
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!context || !name)
        return context_fail(error, assignment_span.start,
                            "invalid source assignment");
    visible = forever_ir_v2_context_lookup(context, name);
    if (!visible)
        return context_fail(error, assignment_span.start,
                            "assignment to an unknown source binding");
    if (!visible->is_mutable)
        return context_fail(error, assignment_span.start,
                            "cannot assign to an immutable source binding");
    if (visible->type != type)
        return context_fail(error, assignment_span.start,
                            "assignment changes the source binding type");
    if (assignment_span.end < assignment_span.start)
        return context_fail(error, assignment_span.start,
                            "invalid source span");

    /* Lookup returns an element in the caller-owned symbol array. */
    symbol = &context->symbols[(size_t)(visible - context->symbols)];
    symbol->current_value_id = value_id;
    symbol->initialized = 1;
    return 1;
}


int forever_ir_v2_context_clone(ForeverIRV2CompilerContext *destination,
                                ForeverIRV2SourceSymbol *destination_symbols,
                                size_t symbol_capacity,
                                ForeverIRV2SourceScope *destination_scopes,
                                size_t scope_capacity,
                                const ForeverIRV2CompilerContext *source,
                                ForeverIRV2Error *error) {
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!destination || !destination_symbols || !destination_scopes ||
        !source || !source->symbols || !source->scopes ||
        source->scope_count == 0)
        return context_fail(error, 0, "invalid compiler context clone argument");
    if (symbol_capacity < source->symbol_count ||
        scope_capacity < source->scope_count)
        return context_fail(error, 0, "destination compiler context capacity is too small");
    if (symbol_capacity > SIZE_MAX / sizeof(*destination_symbols) ||
        scope_capacity > SIZE_MAX / sizeof(*destination_scopes))
        return context_fail(error, 0, "destination compiler context capacity overflow");

    memcpy(destination_symbols, source->symbols,
           source->symbol_count * sizeof(*destination_symbols));
    memcpy(destination_scopes, source->scopes,
           source->scope_count * sizeof(*destination_scopes));
    *destination = *source;
    destination->symbols = destination_symbols;
    destination->symbol_capacity = symbol_capacity;
    destination->scopes = destination_scopes;
    destination->scope_capacity = scope_capacity;
    return 1;
}


static const ForeverIRV2SourceSymbol *context_symbol_by_id(
    const ForeverIRV2CompilerContext *context, uint32_t id) {
    if (!context || !context->symbols) return NULL;
    for (size_t i = 0; i < context->symbol_count; ++i)
        if (context->symbols[i].id == id) return &context->symbols[i];
    return NULL;
}

/* Return 1 for an active scope, 0 for an exited scope, and -1 if malformed. */
static int context_scope_is_active(const ForeverIRV2CompilerContext *context,
                                   uint32_t scope_id) {
    uint32_t current;
    if (!context || !context->scopes || context->scope_count == 0) return -1;
    current = context->current_scope_id;
    for (size_t depth = 0; depth < context->scope_count; ++depth) {
        const ForeverIRV2SourceScope *scope;
        if (current == scope_id) return 1;
        scope = find_scope(context, current);
        if (!scope) return -1;
        if (scope->parent_id == FOREVER_IR_V2_NO_SCOPE) return 0;
        current = scope->parent_id;
    }
    return -1;
}

int forever_ir_v2_context_merge(ForeverIRV2CompilerContext *parent,
                                const ForeverIRV2CompilerContext *then_context,
                                const ForeverIRV2CompilerContext *else_context,
                                const uint32_t *join_value_ids,
                                size_t join_value_capacity,
                                ForeverIRV2Error *error) {
    if (error) { error->block_index = 0; error->message[0] = '\0'; }
    if (!parent || !parent->symbols || !then_context || !else_context ||
        !join_value_ids || !then_context->symbols || !else_context->symbols)
        return context_fail(error, 0, "invalid compiler context merge argument");
    if (join_value_capacity < parent->symbol_count)
        return context_fail(error, 0, "compiler context merge value capacity is too small");

    /* Ignore append-only symbol records belonging to scopes already exited. */
    for (size_t i = 0; i < parent->symbol_count; ++i) {
        const ForeverIRV2SourceSymbol *base = &parent->symbols[i];
        const ForeverIRV2SourceSymbol *then_symbol;
        const ForeverIRV2SourceSymbol *else_symbol;
        int active = context_scope_is_active(parent, base->scope_id);
        if (active < 0)
            return context_fail(error, base->declaration_span.start,
                                "parent compiler context has an invalid scope chain");
        if (!active) continue;
        then_symbol = context_symbol_by_id(then_context, base->id);
        else_symbol = context_symbol_by_id(else_context, base->id);
        if (!then_symbol || !else_symbol ||
            then_symbol->scope_id != base->scope_id ||
            else_symbol->scope_id != base->scope_id ||
            then_symbol->type != base->type || else_symbol->type != base->type ||
            then_symbol->is_mutable != base->is_mutable ||
            else_symbol->is_mutable != base->is_mutable)
            return context_fail(error, base->declaration_span.start,
                                "branch compiler contexts changed an outer binding");
        if (then_symbol->initialized != else_symbol->initialized)
            return context_fail(error, base->declaration_span.start,
                                "source binding is initialized on only one branch");
    }

    /* A join must be a fresh SSA definition and distinct from every other
       active join. Check all known branch binding values before any writes. */
    for (size_t i = 0; i < parent->symbol_count; ++i) {
        const ForeverIRV2SourceSymbol *base = &parent->symbols[i];
        const ForeverIRV2SourceSymbol *then_symbol;
        int active = context_scope_is_active(parent, base->scope_id);
        if (active <= 0) continue;
        then_symbol = context_symbol_by_id(then_context, base->id);
        if (!then_symbol->initialized) continue;
        for (size_t j = 0; j < parent->symbol_count; ++j) {
            const ForeverIRV2SourceSymbol *other_base = &parent->symbols[j];
            const ForeverIRV2SourceSymbol *other_then;
            const ForeverIRV2SourceSymbol *other_else;
            int other_active = context_scope_is_active(parent, other_base->scope_id);
            if (other_active <= 0) continue;
            other_then = context_symbol_by_id(then_context, other_base->id);
            other_else = context_symbol_by_id(else_context, other_base->id);
            if (!other_then->initialized) continue;
            if (join_value_ids[i] == other_then->current_value_id ||
                join_value_ids[i] == other_else->current_value_id)
                return context_fail(error, base->declaration_span.start,
                                    "SSA join value ID is not fresh");
            if (j < i && join_value_ids[i] == join_value_ids[j])
                return context_fail(error, base->declaration_span.start,
                                    "SSA join value IDs must be unique");
        }
    }

    /* Publish joins only for bindings initialized on both paths. Bindings
       uninitialized on both paths remain uninitialized in the parent. */
    for (size_t i = 0; i < parent->symbol_count; ++i) {
        ForeverIRV2SourceSymbol *base = &parent->symbols[i];
        const ForeverIRV2SourceSymbol *then_symbol;
        int active = context_scope_is_active(parent, base->scope_id);
        if (active <= 0) continue;
        then_symbol = context_symbol_by_id(then_context, base->id);
        if (then_symbol->initialized) {
            base->current_value_id = join_value_ids[i];
            base->initialized = 1;
        } else {
            base->current_value_id = 0;
            base->initialized = 0;
        }
    }
    return 1;
}
