#define _XOPEN_SOURCE 700
#include <ctype.h>
#include <errno.h>
#include <math.h>
#include <limits.h>
#include <stdint.h>
#include <sys/stat.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Tracked process-lifetime arena: Values are shallow-copied, so individual
 * nested-value frees are unsafe until ownership semantics are redesigned. */
typedef struct AllocationNode { void *pointer; struct AllocationNode *next; } AllocationNode;
static AllocationNode *allocation_head = NULL;

static void *runtime_malloc(size_t size) {
    void *pointer = malloc(size ? size : 1);
    if (!pointer) return NULL;
    AllocationNode *node = (AllocationNode *)malloc(sizeof(*node));
    if (!node) { free(pointer); return NULL; }
    node->pointer = pointer; node->next = allocation_head; allocation_head = node;
    return pointer;
}
static void *runtime_calloc(size_t count, size_t size) {
    if (size && count > SIZE_MAX / size) return NULL;
    size_t total = count * size;
    void *pointer = runtime_malloc(total);
    if (pointer) memset(pointer, 0, total);
    return pointer;
}
static void *runtime_realloc(void *pointer, size_t size) {
    if (!pointer) return runtime_malloc(size);
    AllocationNode *node = allocation_head;
    while (node && node->pointer != pointer) node = node->next;
    if (!node) return NULL;
    void *grown = realloc(pointer, size ? size : 1);
    if (grown) node->pointer = grown;
    return grown;
}
static void runtime_free(void *pointer) {
    if (!pointer) return;
    AllocationNode **link = &allocation_head;
    while (*link && (*link)->pointer != pointer) link = &(*link)->next;
    if (*link) {
        AllocationNode *node = *link; *link = node->next; free(node);
    }
    free(pointer);
}
static void runtime_memory_cleanup(void) {
    while (allocation_head) {
        AllocationNode *node = allocation_head; allocation_head = node->next;
        free(node->pointer); free(node);
    }
}
#define malloc runtime_malloc
#define calloc runtime_calloc
#define realloc runtime_realloc
#define free runtime_free

typedef enum { T_NUM, T_STR, T_IDENT, T_NEWLINE, T_SYM, T_END } TokenKind;
typedef struct { TokenKind kind; char *text; double number; int line; } Token;
typedef struct { Token *items; size_t count, capacity; } TokenList;
typedef enum { V_NUM, V_STR, V_BOOL, V_NIL, V_LIST, V_DICT, V_OBJECT } ValueKind;
typedef enum { H_STRING, H_LIST, H_DICT, H_OBJECT } HeapKind;
typedef struct HeapObject { HeapKind kind; unsigned char marked; struct HeapObject *next; } HeapObject;
typedef struct List List;
typedef struct Dict Dict;
typedef struct NativeObject NativeObject;
typedef struct { ValueKind kind; double number; char *string; int boolean; List *list; Dict *dict; NativeObject *object; } Value;
struct List { HeapObject heap; Value *items; size_t length, capacity; };
typedef struct { char *key; Value value; } DictEntry;
struct Dict { HeapObject heap; DictEntry *items; size_t length, capacity; };
/* Native instances own a managed class-name string and a managed field dictionary. */
struct NativeObject { HeapObject heap; char *class_name; Dict *fields; };
typedef struct { char *name; Value value; char *type_name; } Variable;
typedef struct { char *name; char *params[32]; size_t param_count; size_t body_start, body_end; Token *tokens; size_t token_count; } Function;
typedef struct {
    char *name;
    char *params[32];
    size_t param_count, body_start, body_end;
} ClassMethod;
typedef struct {
    char *name;
    char *parent_name;
    Token *tokens;
    size_t token_count;
    ClassMethod methods[64];
    size_t method_count;
} ClassDescriptor;
typedef struct {
    Token *tokens; size_t count, pos;
    Variable vars[1024]; size_t var_count;
    Function functions[256]; size_t function_count;
    ClassDescriptor classes[128]; size_t class_count;
    int failed; int call_depth; int execution_depth; int returning; Value return_value;
    int loop_depth; int loop_control;
    Value temporary_roots[256]; size_t temporary_root_count; int gc_defer_depth;
    char error_message[256]; int error_line;
    char root_dir[PATH_MAX];
    char current_file[PATH_MAX];
    char *imported[256]; size_t imported_count;
    TokenList imported_token_lists[256];
    char *imported_sources[256];
    char *importing[128]; size_t importing_count;
} Parser;

static HeapObject *heap_objects = NULL;
static size_t heap_object_count = 0;
static int heap_mark_overflow = 0;
#define HEAP_COLLECTION_THRESHOLD 128

static void *heap_allocate(size_t size, HeapKind kind) {
    if (size > SIZE_MAX - sizeof(HeapObject)) return NULL;
    HeapObject *object = (HeapObject *)calloc(1, size);
    if (!object) return NULL;
    object->kind = kind;
    object->next = heap_objects;
    heap_objects = object;
    heap_object_count++;
    return object;
}
static char *heap_string(const char *text, size_t length) {
    if (length > SIZE_MAX - sizeof(HeapObject) - 1) return NULL;
    HeapObject *object = (HeapObject *)heap_allocate(sizeof(HeapObject) + length + 1, H_STRING);
    if (!object) return NULL;
    char *data = (char *)(object + 1);
    if (length) memcpy(data, text, length);
    data[length] = '\0';
    return data;
}
static List *heap_list_new(void) {
    return (List *)heap_allocate(sizeof(List), H_LIST);
}
static Dict *heap_dict_new(void) {
    return (Dict *)heap_allocate(sizeof(Dict), H_DICT);
}
static void heap_discard_list(List *list) {
    if (!list) return;
    HeapObject **link = &heap_objects;
    while (*link && *link != &list->heap) link = &(*link)->next;
    if (*link) {
        *link = list->heap.next;
        free(list->items);
        free(list);
        if (heap_object_count) heap_object_count--;
    }
}
static HeapObject *heap_object_from_string(const char *text) {
    return text ? ((HeapObject *)text) - 1 : NULL;
}
static void heap_mark_value(Value value, unsigned depth);
static void heap_mark_object(HeapObject *object, unsigned depth) {
    if (!object || object->marked) return;
    if (depth > 4096) { heap_mark_overflow = 1; return; }
    object->marked = 1;
    if (object->kind == H_LIST) {
        List *list = (List *)object;
        for (size_t i = 0; i < list->length; i++) heap_mark_value(list->items[i], depth + 1);
    } else if (object->kind == H_DICT) {
        Dict *dict = (Dict *)object;
        for (size_t i = 0; i < dict->length; i++) heap_mark_value(dict->items[i].value, depth + 1);
    } else if (object->kind == H_OBJECT) {
        NativeObject *instance = (NativeObject *)object;
        heap_mark_object(heap_object_from_string(instance->class_name), depth + 1);
        heap_mark_object(instance->fields ? &instance->fields->heap : NULL, depth + 1);
    }
}
static void heap_mark_value(Value value, unsigned depth) {
    if (depth > 4096) { heap_mark_overflow = 1; return; }
    if (value.kind == V_STR) heap_mark_object(heap_object_from_string(value.string), depth + 1);
    else if (value.kind == V_LIST) heap_mark_object(value.list ? &value.list->heap : NULL, depth + 1);
    else if (value.kind == V_DICT) heap_mark_object(value.dict ? &value.dict->heap : NULL, depth + 1);
    else if (value.kind == V_OBJECT) heap_mark_object(value.object ? &value.object->heap : NULL, depth + 1);
}
static void heap_collect(Parser *parser) {
    if (!parser) return;
    for (size_t i = 0; i < parser->var_count; i++) heap_mark_value(parser->vars[i].value, 0);
    heap_mark_value(parser->return_value, 0);
    for (size_t i = 0; i < parser->temporary_root_count; i++)
        heap_mark_value(parser->temporary_roots[i], 0);
    /* If marking exceeded the recursion guard, retain the entire heap for this
     * cycle. A conservative missed collection is safe; a partial sweep is not. */
    if (heap_mark_overflow) {
        for (HeapObject *object = heap_objects; object; object = object->next)
            object->marked = 0;
        heap_mark_overflow = 0;
        return;
    }
    HeapObject **link = &heap_objects;
    while (*link) {
        HeapObject *object = *link;
        if (!object->marked) {
            *link = object->next;
            if (object->kind == H_LIST) {
                List *list = (List *)object;
                free(list->items);
            } else if (object->kind == H_DICT) {
                Dict *dict = (Dict *)object;
                for (size_t i = 0; i < dict->length; i++) free(dict->items[i].key);
                free(dict->items);
            }
            free(object);
            if (heap_object_count) heap_object_count--;
        } else {
            object->marked = 0;
            link = &object->next;
        }
    }
}
static int heap_root_push(Parser *parser, Value value) {
    if (!parser || parser->temporary_root_count >= 256) return 0;
    parser->temporary_roots[parser->temporary_root_count++] = value;
    return 1;
}
static void heap_root_update(Parser *parser, Value value) {
    if (parser && parser->temporary_root_count)
        parser->temporary_roots[parser->temporary_root_count - 1] = value;
}
static void heap_root_pop(Parser *parser) {
    if (parser && parser->temporary_root_count)
        parser->temporary_root_count--;
}
static void heap_destroy_all(void) {
    HeapObject *object = heap_objects;
    while (object) {
        HeapObject *next = object->next;
        if (object->kind == H_LIST) free(((List *)object)->items);
        else if (object->kind == H_DICT) {
            Dict *dict = (Dict *)object;
            for (size_t i = 0; i < dict->length; i++) free(dict->items[i].key);
            free(dict->items);
        }
        free(object);
        object = next;
    }
    heap_objects = NULL;
    heap_object_count = 0;
}

static void error_at(Parser *p, const char *message) {
    if (!p->failed) {
        Token *t = p->pos < p->count ? &p->tokens[p->pos] : NULL;
        p->error_line = t ? t->line : 0;
        snprintf(p->error_message, sizeof(p->error_message), "%s", message);
        p->failed = 1;
    }
}
static int checked_buffer_capacity(size_t current, size_t required, size_t element_size, size_t *result) {
    if (!result || element_size == 0 || required > SIZE_MAX / element_size) return 0;
    size_t capacity = current ? current : 8;
    while (capacity < required) {
        if (capacity > SIZE_MAX / 2) { capacity = required; break; }
        capacity *= 2;
    }
    if (capacity > SIZE_MAX / element_size) capacity = required;
    if (capacity > SIZE_MAX / element_size) return 0;
    *result = capacity;
    return 1;
}
static char *copy_text(const char *s, size_t n) {
    if (n == SIZE_MAX) return NULL;
    char *out = (char *)malloc(n + 1);
    if (!out) return NULL;
    memcpy(out, s, n); out[n] = '\0'; return out;
}
static int add_token(TokenList *list, Token token) {
    if (list->count == list->capacity) {
        size_t next;
        if (!checked_buffer_capacity(list->capacity, list->count + 1, sizeof(Token), &next)) return 0;
        Token *items = (Token *)realloc(list->items, next * sizeof(Token));
        if (!items) return 0;
        list->items = items; list->capacity = next;
    }
    list->items[list->count++] = token;
    return 1;
}
static int tokenize(const char *source, TokenList *out) {
    size_t i = 0; int line = 1;
    while (source[i]) {
        unsigned char ch = (unsigned char)source[i];
        if (ch == ' ' || ch == '\t' || ch == '\r') { i++; continue; }
        if (ch == '#') { while (source[i] && source[i] != '\n') i++; continue; }
        if (ch == '\n' || ch == ';') {
            Token t = {T_NEWLINE, copy_text("\n", 1), 0, line};
            if (!add_token(out, t)) return 0;
            if (ch == '\n') line++;
            i++; continue;
        }
        if (isdigit(ch) || (ch == '.' && isdigit((unsigned char)source[i + 1]))) {
            char *end = NULL; errno = 0;
            double n = strtod(source + i, &end);
            if (end == source + i || errno == ERANGE) return 0;
            Token t = {T_NUM, copy_text(source + i, (size_t)(end - (source + i))), n, line};
            if (!add_token(out, t)) return 0;
            i = (size_t)(end - source); continue;
        }
        if (isalpha(ch) || ch == '_') {
            size_t start = i++;
            while (isalnum((unsigned char)source[i]) || source[i] == '_') i++;
            Token t = {T_IDENT, copy_text(source + start, i - start), 0, line};
            if (!add_token(out, t)) return 0;
            continue;
        }
        if (ch == '"' || ch == '\'') {
            char quote = (char)ch; size_t start_line = (size_t)line; i++;
            size_t cap = 32, len = 0; char *buf = (char *)malloc(cap);
            if (!buf) return 0;
            int closed = 0;
            while (source[i] && source[i] != '\n') {
                char c = source[i++];
                if (c == quote) { closed = 1; break; }
                if (c == '\\') {
                    char e = source[i++];
                    if (!e) break;
                    if (e == 'n') c = '\n';
                    else if (e == 't') c = '\t';
                    else if (e == 'r') c = '\r';
                    else if (e == '\\' || e == quote) c = e;
                    else { free(buf); return 0; }
                }
                if (len > SIZE_MAX - 2) { free(buf); return 0; }
                if (len + 2 > cap) {
                    size_t next;
                    if (!checked_buffer_capacity(cap, len + 2, 1, &next)) { free(buf); return 0; }
                    char *b = (char *)realloc(buf, next);
                    if (!b) { free(buf); return 0; }
                    buf = b; cap = next;
                }
                buf[len++] = c;
            }
            if (!closed) { free(buf); return 0; }
            buf[len] = '\0';
            Token t = {T_STR, buf, 0, (int)start_line};
            if (!add_token(out, t)) return 0;
            continue;
        }
        size_t start = i; char two[3] = {source[i], source[i + 1], 0};
        if (!strcmp(two, "==") || !strcmp(two, "!=") || !strcmp(two, "<=") || !strcmp(two, ">=")) i += 2;
        else if (strchr("+-*/%<>=(){}[],:", ch)) i++;
        else return 0;
        Token t = {T_SYM, copy_text(source + start, i - start), 0, line};
        if (!add_token(out, t)) return 0;
    }
    Token end = {T_END, copy_text("", 0), 0, line};
    return add_token(out, end);
}
static Token *current(Parser *p) { return &p->tokens[p->pos < p->count ? p->pos : p->count - 1]; }
static int is_sym(Parser *p, const char *s) { return current(p)->kind == T_SYM && !strcmp(current(p)->text, s); }
static int is_word(Parser *p, const char *s) { return current(p)->kind == T_IDENT && !strcmp(current(p)->text, s); }
static int accept_sym(Parser *p, const char *s) { if (is_sym(p, s)) { p->pos++; return 1; } return 0; }
static void skip_lines(Parser *p) { while (current(p)->kind == T_NEWLINE) p->pos++; }
static Value number_value(double n) { Value v = {.kind=V_NUM, .number=n}; return v; }
static Value bool_value(int b) { Value v = {.kind=V_BOOL, .boolean=!!b}; return v; }
static Value nil_value(void) { Value v = {.kind=V_NIL}; return v; }
static Value dict_value(void) {
    Value v = {.kind=V_DICT, .dict=heap_dict_new()};
    return v;
}
static int dict_set(Dict *dict, const char *key, Value value) {
    if (!dict || !key) return 0;
    for (size_t i = 0; i < dict->length; i++) {
        if (!strcmp(dict->items[i].key, key)) { dict->items[i].value = value; return 1; }
    }
    if (dict->length == dict->capacity) {
        size_t next;
        if (!checked_buffer_capacity(dict->capacity, dict->length + 1, sizeof(DictEntry), &next)) return 0;
        DictEntry *items = (DictEntry *)realloc(dict->items, next * sizeof(DictEntry));
        if (!items) return 0;
        dict->items = items; dict->capacity = next;
    }
    char *copy = copy_text(key, strlen(key));
    if (!copy) return 0;
    dict->items[dict->length++] = (DictEntry){copy, value};
    return 1;
}

/* Foundation API for the native object heap. Class descriptors and language-level
 * member syntax are intentionally added in later, separately tested phases. */
Value native_object_new(const char *class_name) {
    if (!class_name || !*class_name) return (Value){.kind=V_NIL};
    NativeObject *instance = (NativeObject *)heap_allocate(sizeof(NativeObject), H_OBJECT);
    if (!instance) return (Value){.kind=V_NIL};
    instance->class_name = heap_string(class_name, strlen(class_name));
    instance->fields = heap_dict_new();
    if (!instance->class_name || !instance->fields) return (Value){.kind=V_NIL};
    return (Value){.kind=V_OBJECT, .object=instance};
}

int native_object_set_field(Value value, const char *name, Value field_value) {
    if (value.kind != V_OBJECT || !value.object || !name || !*name) return 0;
    return dict_set(value.object->fields, name, field_value);
}

int native_object_get_field(Value value, const char *name, Value *out) {
    if (value.kind != V_OBJECT || !value.object || !name || !out) return 0;
    Dict *fields = value.object->fields;
    for (size_t i = 0; fields && i < fields->length; i++) {
        if (!strcmp(fields->items[i].key, name)) {
            *out = fields->items[i].value;
            return 1;
        }
    }
    return 0;
}

static Value heap_stats_builtin(Parser *p, size_t argc) {
    if (argc != 0) {
        error_at(p, "heap_stats expects no arguments");
        return nil_value();
    }
    size_t objects = heap_object_count;
    size_t strings = 0, lists = 0, dictionaries = 0;
    for (HeapObject *object = heap_objects; object; object = object->next) {
        if (object->kind == H_STRING) strings++;
        else if (object->kind == H_LIST) lists++;
        else if (object->kind == H_DICT) dictionaries++;
    }
    Value stats = dict_value();
    if (!stats.dict ||
        !dict_set(stats.dict, "objects", number_value((double)objects)) ||
        !dict_set(stats.dict, "strings", number_value((double)strings)) ||
        !dict_set(stats.dict, "lists", number_value((double)lists)) ||
        !dict_set(stats.dict, "dictionaries", number_value((double)dictionaries)) ||
        !dict_set(stats.dict, "collection_threshold", number_value((double)HEAP_COLLECTION_THRESHOLD))) {
        error_at(p, "could not create heap statistics");
        return nil_value();
    }
    return stats;
}
static int dict_find(Dict *dict, const char *key) {
    if (!dict || !key) return -1;
    for (size_t i = 0; i < dict->length; i++)
        if (!strcmp(dict->items[i].key, key)) return (int)i;
    return -1;
}
static Value string_value(const char *s) { Value v = {.kind=V_STR, .string=heap_string(s, strlen(s))}; return v; }
static int match_values_equal(Value left, Value right) {
    if (left.kind != right.kind) return 0;
    if (left.kind == V_NUM) return left.number == right.number;
    if (left.kind == V_STR) return left.string && right.string && !strcmp(left.string, right.string);
    if (left.kind == V_BOOL) return left.boolean == right.boolean;
    if (left.kind == V_NIL) return 1;
    return 0;
}
static int truthy(Value v) {
    if (v.kind == V_BOOL) return v.boolean;
    if (v.kind == V_NUM) return v.number != 0;
    if (v.kind == V_STR) return v.string && v.string[0];
    if (v.kind == V_LIST) return v.list && v.list->length > 0;
    if (v.kind == V_DICT) return v.dict && v.dict->length > 0;
    return 0;
}
static int utf8_decode_width(const unsigned char *text, size_t remaining, size_t *width_out) {
    if (!text || !width_out || remaining == 0) return 0;
    unsigned char lead = text[0];
    if (lead < 0x80) { *width_out = 1; return 1; }

    size_t width;
    unsigned codepoint, minimum;
    if (lead >= 0xc2 && lead <= 0xdf) {
        width = 2; codepoint = lead & 0x1f; minimum = 0x80;
    } else if (lead >= 0xe0 && lead <= 0xef) {
        width = 3; codepoint = lead & 0x0f; minimum = 0x800;
    } else if (lead >= 0xf0 && lead <= 0xf4) {
        width = 4; codepoint = lead & 0x07; minimum = 0x10000;
    } else return 0;
    if (remaining < width) return 0;

    for (size_t i = 1; i < width; i++) {
        unsigned char continuation = text[i];
        if ((continuation & 0xc0) != 0x80) return 0;
        codepoint = (codepoint << 6) | (continuation & 0x3f);
    }
    if (codepoint < minimum || codepoint > 0x10ffff ||
        (codepoint >= 0xd800 && codepoint <= 0xdfff)) return 0;
    *width_out = width;
    return 1;
}
static int string_character_at(const char *text, long long requested, Value *result) {
    if (!text || !result) return 0;
    size_t bytes = strlen(text), characters = 0;
    for (size_t offset = 0; offset < bytes;) {
        size_t width = 0;
        if (!utf8_decode_width((const unsigned char *)text + offset, bytes - offset, &width)) return 0;
        offset += width;
        characters++;
    }
    long long index = requested;
    if (index < 0) {
        if (characters > (size_t)LLONG_MAX) return 0;
        index += (long long)characters;
    }
    if (index < 0 || (unsigned long long)index >= (unsigned long long)characters) return 0;
    size_t offset = 0, width = 0;
    for (long long current_index = 0; current_index < index; current_index++) {
        if (!utf8_decode_width((const unsigned char *)text + offset, bytes - offset, &width)) return 0;
        offset += width;
    }
    if (!utf8_decode_width((const unsigned char *)text + offset, bytes - offset, &width)) return 0;
    char *character = copy_text(text + offset, width);
    if (!character) return 0;
    *result = (Value){.kind=V_STR,.string=heap_string(character, width)};
    free(character);
    if (!result->string) return 0;
    return 1;
}
static size_t string_character_count(const char *text) {
    if (!text) return SIZE_MAX;
    size_t bytes = strlen(text), characters = 0;
    for (size_t offset = 0; offset < bytes;) {
        size_t width = 0;
        if (!utf8_decode_width((const unsigned char *)text + offset, bytes - offset, &width)) return SIZE_MAX;
        offset += width;
        if (characters == SIZE_MAX) return SIZE_MAX;
        characters++;
    }
    return characters;
}
static int list_append(List *list, Value value) {
    if (list->length == list->capacity) {
        size_t next;
        if (!checked_buffer_capacity(list->capacity, list->length + 1, sizeof(Value), &next)) return 0;
        Value *items = (Value *)realloc(list->items, next * sizeof(Value));
        if (!items) return 0;
        list->items = items; list->capacity = next;
    }
    list->items[list->length++] = value; return 1;
}
static void print_value(Value value) {
    if (value.kind == V_STR) fputs(value.string ? value.string : "", stdout);
    else if (value.kind == V_BOOL) fputs(value.boolean ? "true" : "false", stdout);
    else if (value.kind == V_NIL) fputs("null", stdout);
    else if (value.kind == V_LIST) {
        putchar('[');
        if (value.list) for (size_t i = 0; i < value.list->length; i++) {
            if (i) fputs(", ", stdout);
            print_value(value.list->items[i]);
        }
        putchar(']');
    } else if (value.kind == V_DICT) {
        putchar('{');
        if (value.dict) for (size_t i = 0; i < value.dict->length; i++) {
            if (i) fputs(", ", stdout);
            printf("\"%s\": ", value.dict->items[i].key);
            print_value(value.dict->items[i].value);
        }
        putchar('}');
    } else if (fabs(value.number - round(value.number)) < 1e-10) printf("%.0f", value.number);
    else printf("%.15g", value.number);
}
typedef struct { char *data; size_t length, capacity; } JsonBuffer;
static int json_append(JsonBuffer *buffer, const char *data, size_t length) {
    if (length > SIZE_MAX - buffer->length - 1) return 0;
    size_t required = buffer->length + length + 1;
    if (required > buffer->capacity) {
        size_t next;
        if (!checked_buffer_capacity(buffer->capacity, required, 1, &next)) return 0;
        char *grown = (char *)realloc(buffer->data, next);
        if (!grown) return 0;
        buffer->data = grown;
        buffer->capacity = next;
    }
    memcpy(buffer->data + buffer->length, data, length);
    buffer->length += length;
    buffer->data[buffer->length] = '\0';
    return 1;
}
static int json_append_string(JsonBuffer *buffer, const char *value) {
    static const char hex[] = "0123456789abcdef";
    if (!json_append(buffer, "\"", 1)) return 0;
    for (const unsigned char *p = (const unsigned char *)(value ? value : ""); *p; p++) {
        char escaped[6];
        if (*p == '"' || *p == '\\') {
            escaped[0] = '\\'; escaped[1] = (char)*p;
            if (!json_append(buffer, escaped, 2)) return 0;
        } else if (*p == '\b' || *p == '\f' || *p == '\n' || *p == '\r' || *p == '\t') {
            escaped[0] = '\\';
            escaped[1] = *p == '\b' ? 'b' : *p == '\f' ? 'f' : *p == '\n' ? 'n' : *p == '\r' ? 'r' : 't';
            if (!json_append(buffer, escaped, 2)) return 0;
        } else if (*p < 0x20) {
            escaped[0] = '\\'; escaped[1] = 'u'; escaped[2] = '0'; escaped[3] = '0';
            escaped[4] = hex[*p >> 4]; escaped[5] = hex[*p & 15];
            if (!json_append(buffer, escaped, 6)) return 0;
        } else if (!json_append(buffer, (const char *)p, 1)) return 0;
    }
    return json_append(buffer, "\"", 1);
}
static int json_append_value(JsonBuffer *buffer, Value value, int depth) {
    if (depth > 64) return 0;
    char number[64];
    switch (value.kind) {
        case V_NIL: return json_append(buffer, "null", 4);
        case V_BOOL: return json_append(buffer, value.boolean ? "true" : "false", value.boolean ? 4 : 5);
        case V_NUM:
            if (!isfinite(value.number)) return 0;
            snprintf(number, sizeof(number), "%.17g", value.number);
            return json_append(buffer, number, strlen(number));
        case V_STR: return json_append_string(buffer, value.string);
        case V_LIST:
            if (!json_append(buffer, "[", 1)) return 0;
            if (value.list) for (size_t i = 0; i < value.list->length; i++) {
                if (i && !json_append(buffer, ",", 1)) return 0;
                if (!json_append_value(buffer, value.list->items[i], depth + 1)) return 0;
            }
            return json_append(buffer, "]", 1);
        case V_DICT:
            if (!json_append(buffer, "{", 1)) return 0;
            if (value.dict) for (size_t i = 0; i < value.dict->length; i++) {
                if (i && !json_append(buffer, ",", 1)) return 0;
                if (!json_append_string(buffer, value.dict->items[i].key) ||
                    !json_append(buffer, ":", 1) ||
                    !json_append_value(buffer, value.dict->items[i].value, depth + 1)) return 0;
            }
            return json_append(buffer, "}", 1);
        case V_OBJECT:
            /* Object serialization is intentionally undefined until FLS specifies it. */
            return 0;
    }
    return 0;
}
typedef struct { const char *source; size_t position; int failed; } JsonReader;
static void json_skip_space(JsonReader *reader) {
    while (reader->source[reader->position] == ' ' ||
           reader->source[reader->position] == '\t' ||
           reader->source[reader->position] == '\r' ||
           reader->source[reader->position] == '\n') reader->position++;
}
static int json_hex4(JsonReader *reader, unsigned *value) {
    unsigned result = 0;
    for (int i = 0; i < 4; i++) {
        unsigned char ch = (unsigned char)reader->source[reader->position++];
        unsigned digit;
        if (ch >= '0' && ch <= '9') digit = (unsigned)(ch - '0');
        else if (ch >= 'a' && ch <= 'f') digit = (unsigned)(ch - 'a' + 10);
        else if (ch >= 'A' && ch <= 'F') digit = (unsigned)(ch - 'A' + 10);
        else return 0;
        result = (result << 4) | digit;
    }
    *value = result;
    return 1;
}
static int json_append_codepoint(JsonBuffer *buffer, unsigned codepoint) {
    char bytes[4]; size_t count;
    if (codepoint <= 0x7f) { bytes[0] = (char)codepoint; count = 1; }
    else if (codepoint <= 0x7ff) {
        bytes[0] = (char)(0xc0 | (codepoint >> 6));
        bytes[1] = (char)(0x80 | (codepoint & 0x3f)); count = 2;
    } else if (codepoint <= 0xffff) {
        bytes[0] = (char)(0xe0 | (codepoint >> 12));
        bytes[1] = (char)(0x80 | ((codepoint >> 6) & 0x3f));
        bytes[2] = (char)(0x80 | (codepoint & 0x3f)); count = 3;
    } else if (codepoint <= 0x10ffff) {
        bytes[0] = (char)(0xf0 | (codepoint >> 18));
        bytes[1] = (char)(0x80 | ((codepoint >> 12) & 0x3f));
        bytes[2] = (char)(0x80 | ((codepoint >> 6) & 0x3f));
        bytes[3] = (char)(0x80 | (codepoint & 0x3f)); count = 4;
    } else return 0;
    return json_append(buffer, bytes, count);
}
static char *json_read_string(JsonReader *reader) {
    if (reader->source[reader->position] != '"') { reader->failed = 1; return NULL; }
    reader->position++;
    JsonBuffer buffer = {0};
    while (reader->source[reader->position] && reader->source[reader->position] != '"') {
        unsigned char ch = (unsigned char)reader->source[reader->position++];
        if (ch < 0x20) { reader->failed = 1; break; }
        if (ch >= 0x80) {
            size_t start = reader->position - 1;
            unsigned codepoint, minimum;
            size_t width;
            if (ch >= 0xc2 && ch <= 0xdf) { codepoint = ch & 0x1f; minimum = 0x80; width = 2; }
            else if (ch >= 0xe0 && ch <= 0xef) { codepoint = ch & 0x0f; minimum = 0x800; width = 3; }
            else if (ch >= 0xf0 && ch <= 0xf4) { codepoint = ch & 0x07; minimum = 0x10000; width = 4; }
            else { reader->failed = 1; break; }
            for (size_t i = 1; i < width; i++) {
                if (!reader->source[reader->position]) { reader->failed = 1; break; }
                unsigned char continuation = (unsigned char)reader->source[reader->position++];
                if ((continuation & 0xc0) != 0x80) { reader->failed = 1; break; }
                codepoint = (codepoint << 6) | (continuation & 0x3f);
            }
            if (reader->failed || codepoint < minimum || codepoint > 0x10ffff ||
                (codepoint >= 0xd800 && codepoint <= 0xdfff) ||
                !json_append(&buffer, reader->source + start, width)) {
                reader->failed = 1; break;
            }
            continue;
        }
        if (ch == '\\') {
            char escaped = reader->source[reader->position++];
            if (!escaped) { reader->failed = 1; break; }
            if (escaped == '"' || escaped == '\\' || escaped == '/') ch = (unsigned char)escaped;
            else if (escaped == 'b') ch = '\b';
            else if (escaped == 'f') ch = '\f';
            else if (escaped == 'n') ch = '\n';
            else if (escaped == 'r') ch = '\r';
            else if (escaped == 't') ch = '\t';
            else if (escaped == 'u') {
                unsigned codepoint = 0;
                if (!json_hex4(reader, &codepoint)) { reader->failed = 1; break; }
                if (codepoint >= 0xd800 && codepoint <= 0xdbff) {
                    if (reader->source[reader->position] != '\\' || reader->source[reader->position + 1] != 'u') {
                        reader->failed = 1; break;
                    }
                    reader->position += 2;
                    unsigned low = 0;
                    if (!json_hex4(reader, &low) || low < 0xdc00 || low > 0xdfff) {
                        reader->failed = 1; break;
                    }
                    codepoint = 0x10000 + ((codepoint - 0xd800) << 10) + (low - 0xdc00);
                } else if (codepoint >= 0xdc00 && codepoint <= 0xdfff) {
                    reader->failed = 1; break;
                }
                if (!json_append_codepoint(&buffer, codepoint)) { reader->failed = 1; break; }
                continue;
            } else { reader->failed = 1; break; }
        }
        if (!json_append(&buffer, (const char *)&ch, 1)) { reader->failed = 1; break; }
    }
    if (reader->source[reader->position] != '"') reader->failed = 1;
    else reader->position++;
    if (reader->failed) { free(buffer.data); return NULL; }
    if (!buffer.data) return copy_text("", 0);
    return buffer.data;
}
static Value json_read_value(JsonReader *reader, int depth) {
    json_skip_space(reader);
    if (depth > 64) { reader->failed = 1; return nil_value(); }
    char ch = reader->source[reader->position];
    if (ch == '"') {
        char *value = json_read_string(reader);
        if (!value) return nil_value();
        Value result = string_value(value); free(value);
        return result;
    }
    if (ch == '[') {
        reader->position++;
        List *list = heap_list_new();
        if (!list) { reader->failed = 1; return nil_value(); }
        json_skip_space(reader);
        if (reader->source[reader->position] == ']') { reader->position++; return (Value){.kind=V_LIST,.list=list}; }
        while (!reader->failed) {
            Value item = json_read_value(reader, depth + 1);
            if (reader->failed || !list_append(list, item)) { reader->failed = 1; break; }
            json_skip_space(reader);
            if (reader->source[reader->position] == ']') { reader->position++; break; }
            if (reader->source[reader->position] != ',') { reader->failed = 1; break; }
            reader->position++;
        }
        return (Value){.kind=V_LIST,.list=list};
    }
    if (ch == '{') {
        reader->position++;
        Value object = dict_value();
        if (!object.dict) { reader->failed = 1; return nil_value(); }
        json_skip_space(reader);
        if (reader->source[reader->position] == '}') { reader->position++; return object; }
        while (!reader->failed) {
            json_skip_space(reader);
            char *key = json_read_string(reader);
            if (!key) { reader->failed = 1; break; }
            if (dict_find(object.dict, key) >= 0) { free(key); reader->failed = 1; break; }
            json_skip_space(reader);
            if (reader->source[reader->position] != ':') { free(key); reader->failed = 1; break; }
            reader->position++;
            Value item = json_read_value(reader, depth + 1);
            if (reader->failed || !dict_set(object.dict, key, item)) {
                free(key); reader->failed = 1; break;
            }
            free(key);
            json_skip_space(reader);
            if (reader->source[reader->position] == '}') { reader->position++; break; }
            if (reader->source[reader->position] != ',') { reader->failed = 1; break; }
            reader->position++;
        }
        return object;
    }
    if (!strncmp(reader->source + reader->position, "true", 4)) {
        reader->position += 4; return bool_value(1);
    }
    if (!strncmp(reader->source + reader->position, "false", 5)) {
        reader->position += 5; return bool_value(0);
    }
    if (!strncmp(reader->source + reader->position, "null", 4)) {
        reader->position += 4; return nil_value();
    }
    size_t start = reader->position;
    if (ch == '-') reader->position++;
    if (reader->source[reader->position] == '0') reader->position++;
    else if (reader->source[reader->position] >= '1' && reader->source[reader->position] <= '9') {
        while (isdigit((unsigned char)reader->source[reader->position])) reader->position++;
    } else { reader->failed = 1; return nil_value(); }
    if (reader->source[reader->position] == '.') {
        reader->position++;
        if (!isdigit((unsigned char)reader->source[reader->position])) { reader->failed = 1; return nil_value(); }
        while (isdigit((unsigned char)reader->source[reader->position])) reader->position++;
    }
    if (reader->source[reader->position] == 'e' || reader->source[reader->position] == 'E') {
        reader->position++;
        if (reader->source[reader->position] == '+' || reader->source[reader->position] == '-') reader->position++;
        if (!isdigit((unsigned char)reader->source[reader->position])) { reader->failed = 1; return nil_value(); }
        while (isdigit((unsigned char)reader->source[reader->position])) reader->position++;
    }
    char *number_text = copy_text(reader->source + start, reader->position - start);
    if (!number_text) { reader->failed = 1; return nil_value(); }
    errno = 0;
    char *end = NULL;
    double number = strtod(number_text, &end);
    if (errno == ERANGE || !end || *end || !isfinite(number)) reader->failed = 1;
    free(number_text);
    return reader->failed ? nil_value() : number_value(number);
}
static Value json_parse_builtin(Parser *p, Value argument) {
    if (argument.kind != V_STR || !argument.string) {
        error_at(p, "json_parse expects one string argument");
        return nil_value();
    }
    JsonReader reader = {argument.string, 0, 0};
    Value result = json_read_value(&reader, 0);
    json_skip_space(&reader);
    if (reader.failed || reader.source[reader.position]) {
        error_at(p, "invalid JSON text");
        return nil_value();
    }
    return result;
}

static Value json_stringify_builtin(Parser *p, Value value) {
    JsonBuffer buffer = {0};
    if (!json_append_value(&buffer, value, 0)) {
        free(buffer.data);
        error_at(p, "json_stringify cannot encode this value (non-finite number, excessive nesting, or memory limit)");
        return nil_value();
    }
    Value result = string_value(buffer.data ? buffer.data : "");
    free(buffer.data);
    if (!result.string) error_at(p, "out of memory creating JSON string");
    return result;
}

static void statements(Parser *p, size_t stop);
static int find_var(Parser *p, const char *name) {
    for (size_t i = p->var_count; i > 0; i--)
        if (p->vars[i - 1].name && !strcmp(p->vars[i - 1].name, name)) return (int)(i - 1);
    return -1;
}
static int primitive_type_matches(const char *type, Value value) {
    if (!strcmp(type, "int")) return value.kind == V_NUM && isfinite(value.number) && floor(value.number) == value.number;
    if (!strcmp(type, "float")) return value.kind == V_NUM;
    if (!strcmp(type, "string")) return value.kind == V_STR;
    if (!strcmp(type, "bool")) return value.kind == V_BOOL;
    return 0;
}
static int match_type_range(const char *start, const char *end, Value value, int depth) {
    if (depth > 32 || start >= end) return 0;
    if ((size_t)(end - start) >= 6 && !strncmp(start, "list<", 5) && end[-1] == '>') {
        if (value.kind != V_LIST || !value.list) return 0;
        for (size_t i = 0; i < value.list->length; i++)
            if (!match_type_range(start + 5, end - 1, value.list->items[i], depth + 1)) return 0;
        return 1;
    }
    if ((size_t)(end - start) >= 13 && !strncmp(start, "dict<string,", 12) && end[-1] == '>') {
        if (value.kind != V_DICT || !value.dict) return 0;
        for (size_t i = 0; i < value.dict->length; i++)
            if (!match_type_range(start + 12, end - 1, value.dict->items[i].value, depth + 1)) return 0;
        return 1;
    }
    char primitive[16]; size_t length = (size_t)(end - start);
    if (length >= sizeof(primitive)) return 0;
    memcpy(primitive, start, length); primitive[length] = '\0';
    return primitive_type_matches(primitive, value);
}
static int typed_value_matches(const char *type, Value value) {
    return !type || !type[0] || match_type_range(type, type + strlen(type), value, 0);
}
static int set_var(Parser *p, const char *name, Value v, int declare) {
    int i = declare ? -1 : find_var(p, name);
    if (i < 0 && !declare) { error_at(p, "assignment to undefined variable"); return 0; }
    if (i < 0) {
        if (p->var_count >= 1024) { error_at(p, "too many variables"); return 0; }
        i = (int)p->var_count++;
        p->vars[i].name = copy_text(name, strlen(name));
        p->vars[i].type_name = NULL;
    }
    if (p->vars[i].type_name && !typed_value_matches(p->vars[i].type_name, v)) {
        error_at(p, "value does not match declared variable type"); return 0;
    }
    p->vars[i].value = v; return 1;
}
static int set_typed_var(Parser *p, const char *name, const char *type, Value value) {
    if (!typed_value_matches(type, value)) {
        error_at(p, "value does not match declared variable type"); return 0;
    }
    if (!set_var(p, name, value, 1)) return 0;
    int index = find_var(p, name);
    if (index < 0) return 0;
    p->vars[index].type_name = copy_text(type, strlen(type));
    if (!p->vars[index].type_name) { error_at(p, "out of memory storing variable type"); return 0; }
    return 1;
}
static ClassDescriptor *find_class(Parser *p, const char *name) {
    for (size_t i = 0; i < p->class_count; i++)
        if (!strcmp(p->classes[i].name, name)) return &p->classes[i];
    return NULL;
}
static Function *find_function(Parser *p, const char *name) {
    for (size_t i = 0; i < p->function_count; i++)
        if (!strcmp(p->functions[i].name, name)) return &p->functions[i];
    return NULL;
}
static Value call_function(Parser *p, Function *fn, Value *args, size_t argc) {
    if (argc != fn->param_count) { error_at(p, "function argument count mismatch"); return number_value(0); }
    if (p->call_depth >= 128) { error_at(p, "maximum function call depth exceeded"); return number_value(0); }
    Token *saved_tokens = p->tokens;
    size_t saved_count = p->count, saved_pos = p->pos, saved_vars = p->var_count;
    int saved_returning = p->returning;
    Value saved_return_value = p->return_value;
    p->tokens = fn->tokens; p->count = fn->token_count;
    p->returning = 0; p->call_depth++;
    for (size_t i = 0; i < argc; i++) set_var(p, fn->params[i], args[i], 1);
    if (!p->failed) { p->pos = fn->body_start; statements(p, fn->body_end); }
    Value result = p->returning ? p->return_value : nil_value();
    p->var_count = saved_vars; p->tokens = saved_tokens; p->count = saved_count; p->pos = saved_pos;
    p->call_depth--; p->returning = saved_returning; p->return_value = saved_return_value;
    return result;
}
static Value expression(Parser *p, int min_prec);
static char *read_file(const char *path);
static int path_is_inside_root(const char *root, const char *path);
static int safe_project_file_path(Parser *p, const char *relative, char out[PATH_MAX], int allow_missing) {
    if (!relative || !relative[0]) { error_at(p, "file path must be a non-empty string"); return -1; }
    if (relative[0] == '/') { error_at(p, "file access must stay inside the project directory"); return -1; }
    char candidate[PATH_MAX], resolved[PATH_MAX];
    if (snprintf(candidate, sizeof(candidate), "%s/%s", p->root_dir, relative) >= (int)sizeof(candidate)) {
        error_at(p, "file path is too long"); return -1;
    }
    if (realpath(candidate, resolved)) {
        if (!path_is_inside_root(p->root_dir, resolved)) { error_at(p, "file access must stay inside the project directory"); return -1; }
        snprintf(out, PATH_MAX, "%s", resolved); return 1;
    }
    if (!allow_missing) { error_at(p, "file does not exist or cannot be resolved"); return -1; }
    char parent[PATH_MAX], *base;
    snprintf(parent, sizeof(parent), "%s", candidate);
    char *slash = strrchr(parent, '/');
    if (!slash || !slash[1]) { error_at(p, "invalid file path"); return -1; }
    base = slash + 1; *slash = '\0';
    if (!realpath(parent, resolved) || !path_is_inside_root(p->root_dir, resolved)) {
        error_at(p, "file access must stay inside the project directory"); return -1;
    }
    if (!strcmp(base, ".") || !strcmp(base, "..")) { error_at(p, "invalid file path"); return -1; }
    if (snprintf(out, PATH_MAX, "%s/%s", resolved, base) >= PATH_MAX) {
        error_at(p, "file path is too long"); return -1;
    }
    return 0;
}
static Value file_builtin(Parser *p, const char *name, Value *args, size_t argc) {
    if (!strcmp(name, "read_text")) {
        if (argc != 1 || args[0].kind != V_STR) { error_at(p, "read_text expects one string path"); return nil_value(); }
        char path[PATH_MAX]; int found = safe_project_file_path(p, args[0].string, path, 0);
        if (found < 0) return nil_value();
        char *data = read_file(path);
        if (!data) { error_at(p, "cannot read text file"); return nil_value(); }
        Value result = string_value(data); free(data); return result;
    }
    if (!strcmp(name, "write_text")) {
        if (argc != 2 || args[0].kind != V_STR || args[1].kind != V_STR) {
            error_at(p, "write_text expects a string path and string content"); return nil_value();
        }
        char path[PATH_MAX]; if (safe_project_file_path(p, args[0].string, path, 1) < 0) return nil_value();
        FILE *file = fopen(path, "wb");
        if (!file) { error_at(p, "cannot write text file"); return nil_value(); }
        size_t length = strlen(args[1].string);
        int write_ok = fwrite(args[1].string, 1, length, file) == length;
        int close_ok = fclose(file) == 0;
        if (!write_ok || !close_ok) error_at(p, "cannot finish writing text file");
        return nil_value();
    }
    if (!strcmp(name, "file_exists")) {
        if (argc != 1 || args[0].kind != V_STR) { error_at(p, "file_exists expects one string path"); return nil_value(); }
        char path[PATH_MAX]; int found = safe_project_file_path(p, args[0].string, path, 1);
        if (found < 0) return nil_value();
        struct stat info;
        return bool_value(found == 1 && stat(path, &info) == 0 && S_ISREG(info.st_mode));
    }
    return nil_value();
}

static int csv_append_field(List *row, const char *data, size_t length) {
    char *field = copy_text(data, length);
    if (!field) return 0;
    Value value = string_value(field);
    free(field);
    return list_append(row, value);
}
static Value csv_builtin(Parser *p, Value *args, size_t argc) {
    if ((argc != 1 && argc != 2) || args[0].kind != V_STR ||
        (argc == 2 && args[1].kind != V_BOOL)) {
        error_at(p, "load_csv expects a string path and optional Boolean has_header");
        return nil_value();
    }
    int has_header = argc == 1 ? 1 : args[1].boolean;
    char path[PATH_MAX];
    if (safe_project_file_path(p, args[0].string, path, 0) < 0) return nil_value();
    char *source = read_file(path);
    if (!source) { error_at(p, "cannot read CSV file"); return nil_value(); }
    List *rows = heap_list_new();
    if (!rows) { free(source); error_at(p, "out of memory loading CSV"); return nil_value(); }
    size_t length = strlen(source), pos = 0;
    while (pos < length && !p->failed) {
        if (source[pos] == '\n' || source[pos] == '\r') {
            if (source[pos] == '\r' && pos + 1 < length && source[pos + 1] == '\n') pos += 2;
            else pos++;
            continue;
        }
        List *row = heap_list_new();
        if (!row) { error_at(p, "out of memory loading CSV row"); break; }
        int record_done = 0;
        while (!record_done && !p->failed) {
            size_t capacity = 64, used = 0;
            char *field = (char *)malloc(capacity);
            if (!field) { error_at(p, "out of memory loading CSV field"); break; }
            int quoted = pos < length && source[pos] == '"';
            int closed_quote = 0;
            if (quoted) pos++;
            while (pos < length) {
                char ch = source[pos];
                if (quoted) {
                    if (ch == '"') {
                        if (pos + 1 < length && source[pos + 1] == '"') {
                            ch = '"'; pos += 2;
                        } else {
                            pos++; closed_quote = 1; break;
                        }
                    } else pos++;
                } else {
                    if (ch == ',' || ch == '\n' || ch == '\r') break;
                    pos++;
                }
                if (used > SIZE_MAX - 2) { free(field); error_at(p, "CSV field is too large"); field = NULL; break; }
                if (used + 2 > capacity) {
                    size_t next;
                    if (!checked_buffer_capacity(capacity, used + 2, 1, &next)) { free(field); error_at(p, "CSV field is too large"); field = NULL; break; }
                    char *grown = (char *)realloc(field, next);
                    if (!grown) { free(field); error_at(p, "out of memory loading CSV field"); field = NULL; break; }
                    field = grown;
                    capacity = next;
                }
                field[used++] = ch;
            }
            if (!field) break;
            if (quoted && !closed_quote) {
                free(field); error_at(p, "unterminated quoted CSV field"); break;
            }
            field[used] = '\0';
            if (quoted && pos < length && source[pos] != ',' && source[pos] != '\n' && source[pos] != '\r') {
                free(field); error_at(p, "unexpected character after quoted CSV field"); break;
            }
            if (!csv_append_field(row, field, used)) error_at(p, "out of memory storing CSV field");
            free(field);
            if (p->failed) break;
            if (pos >= length) record_done = 1;
            else if (source[pos] == ',') pos++;
            else {
                if (source[pos] == '\r' && pos + 1 < length && source[pos + 1] == '\n') pos += 2;
                else pos++;
                record_done = 1;
            }
        }
        if (p->failed) break;
        if (row->length && !list_append(rows, (Value){.kind=V_LIST, .list=row}))
            error_at(p, "out of memory storing CSV row");
        if (!row->length) heap_discard_list(row);
    }
    free(source);
    if (p->failed) return nil_value();
    if (!has_header || rows->length == 0) return (Value){.kind=V_LIST, .list=rows};
    Value header = rows->items[0];
    if (header.kind != V_LIST || !header.list || header.list->length == 0) {
        error_at(p, "CSV headers must be non-empty"); return nil_value();
    }
    for (size_t i = 0; i < header.list->length; i++) {
        Value key = header.list->items[i];
        if (key.kind != V_STR || !key.string || !key.string[0]) {
            error_at(p, "CSV headers must be non-empty"); return nil_value();
        }
        for (size_t j = 0; j < i; j++)
            if (!strcmp(key.string, header.list->items[j].string)) {
                error_at(p, "CSV headers must be unique"); return nil_value();
            }
    }
    List *objects = heap_list_new();
    if (!objects) { error_at(p, "out of memory converting CSV rows"); return nil_value(); }
    for (size_t i = 1; i < rows->length && !p->failed; i++) {
        Value data_row = rows->items[i];
        if (data_row.kind != V_LIST || !data_row.list || data_row.list->length != header.list->length) {
            error_at(p, "CSV rows must match the header width"); break;
        }
        Value object = dict_value();
        if (!object.dict) { error_at(p, "out of memory converting CSV row"); break; }
        for (size_t j = 0; j < header.list->length; j++)
            if (!dict_set(object.dict, header.list->items[j].string, data_row.list->items[j])) {
                error_at(p, "out of memory converting CSV row"); break;
            }
        if (!p->failed && !list_append(objects, object))
            error_at(p, "out of memory storing converted CSV rows");
    }
    if (p->failed) return nil_value();
    return (Value){.kind=V_LIST, .list=objects};
}


static int scalar_equal(Value left, Value right) {
    if (left.kind != right.kind) return 0;
    if (left.kind == V_NUM) return left.number == right.number;
    if (left.kind == V_STR) return left.string && right.string && !strcmp(left.string, right.string);
    if (left.kind == V_BOOL) return left.boolean == right.boolean;
    return left.kind == V_NIL;
}
static Value metric_builtin(Parser *p, const char *name, Value *args, size_t argc) {
    int classification = strcmp(name, "mse") != 0 && strcmp(name, "accuracy") != 0;
    if ((classification && (argc != 2 && argc != 3)) ||
        (!classification && argc != 2)) {
        error_at(p, "metric received an invalid number of arguments"); return nil_value();
    }
    if (args[0].kind != V_LIST || args[1].kind != V_LIST ||
        !args[0].list || !args[1].list || !args[0].list->length ||
        args[0].list->length != args[1].list->length) {
        error_at(p, "metric inputs must be non-empty lists of equal length"); return nil_value();
    }
    size_t count = args[0].list->length;
    if (!strcmp(name, "mse")) {
        double total = 0;
        for (size_t i = 0; i < count; i++) {
            Value actual = args[0].list->items[i], predicted = args[1].list->items[i];
            if (actual.kind != V_NUM || predicted.kind != V_NUM) {
                error_at(p, "mse requires numeric list items"); return nil_value();
            }
            double delta = actual.number - predicted.number;
            total += delta * delta;
        }
        return number_value(total / (double)count);
    }
    if (!strcmp(name, "accuracy")) {
        size_t correct = 0;
        for (size_t i = 0; i < count; i++)
            if (scalar_equal(args[0].list->items[i], args[1].list->items[i])) correct++;
        return number_value((double)correct / (double)count);
    }
    Value positive = argc == 3 ? args[2] : number_value(1);
    size_t tp = 0, fp = 0, fn = 0;
    for (size_t i = 0; i < count; i++) {
        int actual_positive = scalar_equal(args[0].list->items[i], positive);
        int predicted_positive = scalar_equal(args[1].list->items[i], positive);
        if (actual_positive && predicted_positive) tp++;
        else if (!actual_positive && predicted_positive) fp++;
        else if (actual_positive && !predicted_positive) fn++;
    }
    double precision = tp + fp ? (double)tp / (double)(tp + fp) : 0.0;
    double recall = tp + fn ? (double)tp / (double)(tp + fn) : 0.0;
    if (!strcmp(name, "precision")) return number_value(precision);
    if (!strcmp(name, "recall")) return number_value(recall);
    return number_value(precision + recall == 0 ? 0 : 2 * precision * recall / (precision + recall));
}

static Value nn_predict_builtin(Parser *p, Value model, Value input) {
    if (model.kind != V_DICT || !model.dict || input.kind != V_LIST || !input.list) {
        error_at(p, "nn_predict expects a dense neural model and numeric input list");
        return nil_value();
    }
    int kind_index = dict_find(model.dict, "kind");
    if (kind_index < 0 || model.dict->items[kind_index].value.kind != V_STR ||
        strcmp(model.dict->items[kind_index].value.string, "dense_nn")) {
        error_at(p, "nn_predict expects a dense_nn model");
        return nil_value();
    }
    int version_index = dict_find(model.dict, "model_format_version");
    if (version_index >= 0) {
        Value version = model.dict->items[version_index].value;
        if (version.kind != V_NUM || version.number < 0 ||
            floor(version.number) != version.number || version.number > 1) {
            error_at(p, "unsupported neural network model format version");
            return nil_value();
        }
    }
    int architecture_index = dict_find(model.dict, "architecture");
    int weights_index = dict_find(model.dict, "weights");
    int biases_index = dict_find(model.dict, "biases");
    if (architecture_index < 0 || weights_index < 0 || biases_index < 0) {
        error_at(p, "dense neural model is missing architecture or parameters");
        return nil_value();
    }
    Value architecture = model.dict->items[architecture_index].value;
    Value weights = model.dict->items[weights_index].value;
    Value biases = model.dict->items[biases_index].value;
    if (architecture.kind != V_LIST || !architecture.list ||
        architecture.list->length < 3 || architecture.list->length > 10 ||
        weights.kind != V_LIST || !weights.list ||
        biases.kind != V_LIST || !biases.list ||
        weights.list->length != architecture.list->length - 1 ||
        biases.list->length != weights.list->length) {
        error_at(p, "dense neural model has invalid layer structure");
        return nil_value();
    }
    size_t sizes[10], total_weights = 0;
    for (size_t i = 0; i < architecture.list->length; i++) {
        Value size = architecture.list->items[i];
        if (size.kind != V_NUM || size.number < 1 || size.number > 512 ||
            floor(size.number) != size.number) {
            error_at(p, "dense neural layer sizes must be integers from 1 to 512");
            return nil_value();
        }
        sizes[i] = (size_t)size.number;
        if (i && sizes[i - 1] > 1000000 / sizes[i]) {
            error_at(p, "dense neural model has too many weights");
            return nil_value();
        }
        if (i) total_weights += sizes[i - 1] * sizes[i];
        if (total_weights > 1000000) {
            error_at(p, "dense neural model has too many weights");
            return nil_value();
        }
    }
    if (input.list->length != sizes[0]) {
        error_at(p, "neural network input has the wrong size");
        return nil_value();
    }
    int hidden_index = dict_find(model.dict, "hidden_activation");
    const char *hidden = hidden_index >= 0 && model.dict->items[hidden_index].value.kind == V_STR
        ? model.dict->items[hidden_index].value.string : "tanh";
    if (strcmp(hidden, "tanh") && strcmp(hidden, "relu") && strcmp(hidden, "sigmoid")) {
        error_at(p, "neural network model has an unsupported hidden activation");
        return nil_value();
    }
    int output_index = dict_find(model.dict, "output_activation");
    const char *output = output_index >= 0 && model.dict->items[output_index].value.kind == V_STR
        ? model.dict->items[output_index].value.string : "linear";
    if (strcmp(output, "linear") && strcmp(output, "softmax")) {
        error_at(p, "neural network model has an unsupported output activation");
        return nil_value();
    }
    double *current_values = (double *)calloc(sizes[0], sizeof(double));
    if (!current_values) {
        error_at(p, "out of memory evaluating neural network");
        return nil_value();
    }
    for (size_t i = 0; i < sizes[0]; i++) {
        Value value = input.list->items[i];
        if (value.kind != V_NUM || !isfinite(value.number)) {
            free(current_values);
            error_at(p, "neural network input must contain finite numbers");
            return nil_value();
        }
        current_values[i] = value.number;
    }
    for (size_t layer = 0; layer + 1 < architecture.list->length; layer++) {
        Value matrix = weights.list->items[layer];
        Value bias = biases.list->items[layer];
        if (matrix.kind != V_LIST || !matrix.list || matrix.list->length != sizes[layer + 1] ||
            bias.kind != V_LIST || !bias.list || bias.list->length != sizes[layer + 1]) {
            free(current_values);
            error_at(p, "dense neural parameter layer shape is invalid");
            return nil_value();
        }
        double *next_values = (double *)calloc(sizes[layer + 1], sizeof(double));
        if (!next_values) {
            free(current_values);
            error_at(p, "out of memory evaluating neural network");
            return nil_value();
        }
        for (size_t unit = 0; unit < sizes[layer + 1]; unit++) {
            Value row = matrix.list->items[unit];
            Value b = bias.list->items[unit];
            if (row.kind != V_LIST || !row.list || row.list->length != sizes[layer] ||
                b.kind != V_NUM || !isfinite(b.number)) {
                free(current_values); free(next_values);
                error_at(p, "dense neural parameter matrix or bias shape is invalid");
                return nil_value();
            }
            double total = b.number;
            for (size_t prev = 0; prev < sizes[layer]; prev++) {
                Value weight = row.list->items[prev];
                if (weight.kind != V_NUM || !isfinite(weight.number)) {
                    free(current_values); free(next_values);
                    error_at(p, "dense neural weights must be finite numbers");
                    return nil_value();
                }
                total += weight.number * current_values[prev];
            }
            if (!isfinite(total)) {
                free(current_values); free(next_values);
                error_at(p, "neural network produced a non-finite value");
                return nil_value();
            }
            if (layer + 2 == architecture.list->length) {
                next_values[unit] = total;
            } else if (!strcmp(hidden, "relu")) {
                next_values[unit] = total > 0 ? total : 0;
            } else if (!strcmp(hidden, "sigmoid")) {
                next_values[unit] = total >= 0
                    ? 1.0 / (1.0 + exp(-total))
                    : exp(total) / (1.0 + exp(total));
            } else {
                next_values[unit] = tanh(total);
            }
        }
        free(current_values);
        current_values = next_values;
    }
    size_t output_size = sizes[architecture.list->length - 1];
    if (!strcmp(output, "softmax")) {
        double peak = current_values[0], total = 0;
        for (size_t i = 1; i < output_size; i++)
            if (current_values[i] > peak) peak = current_values[i];
        for (size_t i = 0; i < output_size; i++) {
            current_values[i] = exp(current_values[i] - peak);
            total += current_values[i];
        }
        if (!isfinite(total) || total <= 0) {
            free(current_values);
            error_at(p, "softmax normalization failed");
            return nil_value();
        }
        for (size_t i = 0; i < output_size; i++) current_values[i] /= total;
    }
    List *result = heap_list_new();
    if (!result) {
        free(current_values);
        error_at(p, "out of memory creating neural network output");
        return nil_value();
    }
    for (size_t i = 0; i < output_size; i++)
        if (!list_append(result, number_value(current_values[i]))) {
            free(current_values); heap_discard_list(result);
            error_at(p, "out of memory creating neural network output");
            return nil_value();
        }
    free(current_values);
    return (Value){.kind=V_LIST, .list=result};
}

static Value nn_predict_many_builtin(Parser *p, Value model, Value rows);

static Value nn_evaluate_builtin(Parser *p, Value model, Value features, Value targets) {
    if (features.kind != V_LIST || !features.list || !features.list->length ||
        targets.kind != V_LIST || !targets.list ||
        targets.list->length != features.list->length) {
        error_at(p, "nn_evaluate needs non-empty features and matching target rows");
        return nil_value();
    }
    Value predictions = nn_predict_many_builtin(p, model, features);
    if (p->failed || predictions.kind != V_LIST || !predictions.list) return nil_value();
    size_t output_width = 0;
    double squared_error = 0.0, absolute_error = 0.0;
    size_t value_count = 0;
    for (size_t row = 0; row < targets.list->length; row++) {
        Value actual = targets.list->items[row];
        Value predicted = predictions.list->items[row];
        if (actual.kind != V_LIST || !actual.list || !actual.list->length ||
            predicted.kind != V_LIST || !predicted.list) {
            error_at(p, "nn_evaluate targets and predictions must be non-empty numeric rows");
            return nil_value();
        }
        if (row == 0) output_width = actual.list->length;
        if (actual.list->length != output_width || predicted.list->length != output_width) {
            error_at(p, "nn_evaluate target dimensions do not match the neural network");
            return nil_value();
        }
        for (size_t col = 0; col < output_width; col++) {
            Value a = actual.list->items[col], b = predicted.list->items[col];
            if (a.kind != V_NUM || b.kind != V_NUM || !isfinite(a.number) || !isfinite(b.number)) {
                error_at(p, "nn_evaluate requires finite numeric targets and predictions");
                return nil_value();
            }
            double delta = b.number - a.number;
            squared_error += delta * delta;
            absolute_error += fabs(delta);
            value_count++;
        }
    }
    double mse = squared_error / (double)value_count;
    Value result = dict_value();
    if (!result.dict ||
        !dict_set(result.dict, "samples", number_value((double)targets.list->length)) ||
        !dict_set(result.dict, "outputs", number_value((double)output_width)) ||
        !dict_set(result.dict, "mse", number_value(mse)) ||
        !dict_set(result.dict, "mae", number_value(absolute_error / (double)value_count)) ||
        !dict_set(result.dict, "rmse", number_value(sqrt(mse)))) {
        error_at(p, "out of memory creating neural evaluation result");
        return nil_value();
    }
    return result;
}

static int nn_is_classifier(Value model) {
    if (model.kind != V_DICT || !model.dict) return 0;
    int index = dict_find(model.dict, "output_activation");
    return index >= 0 && model.dict->items[index].value.kind == V_STR &&
        !strcmp(model.dict->items[index].value.string, "softmax");
}
static Value nn_predict_many_builtin(Parser *p, Value model, Value rows) {
    if (rows.kind != V_LIST || !rows.list) {
        error_at(p, "nn_predict_many expects a list of input rows");
        return nil_value();
    }
    List *predictions = heap_list_new();
    if (!predictions) {
        error_at(p, "out of memory creating neural predictions");
        return nil_value();
    }
    for (size_t i = 0; i < rows.list->length && !p->failed; i++) {
        Value prediction = nn_predict_builtin(p, model, rows.list->items[i]);
        if (!p->failed && !list_append(predictions, prediction))
            error_at(p, "out of memory storing neural predictions");
    }
    if (p->failed) return nil_value();
    return (Value){.kind=V_LIST, .list=predictions};
}
static Value nn_classify_builtin(Parser *p, Value model, Value input) {
    if (!nn_is_classifier(model)) {
        error_at(p, "nn_classify expects a softmax classifier model");
        return nil_value();
    }
    Value probabilities = nn_predict_builtin(p, model, input);
    if (p->failed || probabilities.kind != V_LIST || !probabilities.list ||
        probabilities.list->length == 0) {
        if (!p->failed) error_at(p, "classifier produced no probabilities");
        return nil_value();
    }
    size_t best = 0;
    for (size_t i = 1; i < probabilities.list->length; i++)
        if (probabilities.list->items[i].number > probabilities.list->items[best].number) best = i;
    return number_value((double)best);
}
static Value nn_classify_many_builtin(Parser *p, Value model, Value rows) {
    if (!nn_is_classifier(model)) {
        error_at(p, "nn_classify_many expects a softmax classifier model");
        return nil_value();
    }
    Value predictions = nn_predict_many_builtin(p, model, rows);
    if (p->failed || predictions.kind != V_LIST || !predictions.list) return nil_value();
    List *classes = heap_list_new();
    if (!classes) {
        error_at(p, "out of memory creating class predictions");
        return nil_value();
    }
    for (size_t i = 0; i < predictions.list->length; i++) {
        Value row = predictions.list->items[i];
        if (row.kind != V_LIST || !row.list || !row.list->length) {
            error_at(p, "classifier produced no probabilities");
            return nil_value();
        }
        size_t best = 0;
        for (size_t j = 1; j < row.list->length; j++)
            if (row.list->items[j].number > row.list->items[best].number) best = j;
        if (!list_append(classes, number_value((double)best))) {
            error_at(p, "out of memory storing class predictions");
            return nil_value();
        }
    }
    return (Value){.kind=V_LIST, .list=classes};
}


static Value nn_classification_evaluate_builtin(Parser *p, Value model, Value features, Value targets) {
    if (!nn_is_classifier(model)) {
        error_at(p, "nn_classification_evaluate expects a softmax classifier");
        return nil_value();
    }
    if (features.kind != V_LIST || !features.list || !features.list->length ||
        targets.kind != V_LIST || !targets.list || targets.list->length != features.list->length) {
        error_at(p, "nn_classification_evaluate needs non-empty features and matching target rows");
        return nil_value();
    }
    Value predictions = nn_predict_many_builtin(p, model, features);
    if (p->failed || predictions.kind != V_LIST || !predictions.list) return nil_value();
    int architecture_index = dict_find(model.dict, "architecture");
    Value architecture = architecture_index >= 0 ? model.dict->items[architecture_index].value : nil_value();
    if (architecture.kind != V_LIST || !architecture.list || !architecture.list->length) {
        error_at(p, "classifier has invalid architecture");
        return nil_value();
    }
    size_t classes = (size_t)architecture.list->items[architecture.list->length - 1].number;
    if (classes < 2 || classes > 512) {
        error_at(p, "classifier has invalid output dimensions");
        return nil_value();
    }
    size_t *confusion = (size_t *)calloc(classes * classes, sizeof(size_t));
    if (!confusion) { error_at(p, "out of memory creating confusion matrix"); return nil_value(); }
    double cross_entropy = 0.0;
    size_t correct = 0;
    for (size_t row = 0; row < targets.list->length; row++) {
        Value actual = targets.list->items[row], predicted = predictions.list->items[row];
        if (actual.kind != V_LIST || !actual.list || actual.list->length != classes ||
            predicted.kind != V_LIST || !predicted.list || predicted.list->length != classes) {
            free(confusion); error_at(p, "classification target dimensions do not match the classifier"); return nil_value();
        }
        double total = 0.0;
        size_t actual_class = 0, predicted_class = 0;
        for (size_t col = 0; col < classes; col++) {
            Value a = actual.list->items[col], probability = predicted.list->items[col];
            if (a.kind != V_NUM || probability.kind != V_NUM || !isfinite(a.number) ||
                !isfinite(probability.number) || a.number < 0 || a.number > 1) {
                free(confusion); error_at(p, "classification targets and probabilities must be finite numeric values"); return nil_value();
            }
            total += a.number;
            if (a.number > actual.list->items[actual_class].number) actual_class = col;
            if (probability.number > predicted.list->items[predicted_class].number) predicted_class = col;
            cross_entropy -= a.number * log(fmax(probability.number, 1e-15));
        }
        if (fabs(total - 1.0) > 1e-6) {
            free(confusion); error_at(p, "classification target rows must sum to 1"); return nil_value();
        }
        confusion[actual_class * classes + predicted_class]++;
        if (actual_class == predicted_class) correct++;
    }
    Value result = dict_value();
    List *matrix = heap_list_new();
    List *precisions = heap_list_new();
    List *recalls = heap_list_new();
    List *f1s = heap_list_new();
    if (!result.dict || !matrix || !precisions || !recalls || !f1s) {
        free(confusion); error_at(p, "out of memory creating classification metrics"); return nil_value();
    }
    double macro_p = 0.0, macro_r = 0.0, macro_f = 0.0;
    for (size_t i = 0; i < classes; i++) {
        List *line = heap_list_new();
        if (!line) { free(confusion); error_at(p, "out of memory creating confusion matrix"); return nil_value(); }
        size_t tp = confusion[i * classes + i], fp = 0, fn = 0;
        for (size_t j = 0; j < classes; j++) {
            if (!list_append(line, number_value((double)confusion[i * classes + j]))) {
                free(confusion); error_at(p, "out of memory creating confusion matrix"); return nil_value();
            }
            if (j != i) { fn += confusion[i * classes + j]; fp += confusion[j * classes + i]; }
        }
        if (!list_append(matrix, (Value){.kind=V_LIST, .list=line})) {
            free(confusion); error_at(p, "out of memory storing confusion matrix"); return nil_value();
        }
        double precision = tp + fp ? (double)tp / (double)(tp + fp) : 0.0;
        double recall = tp + fn ? (double)tp / (double)(tp + fn) : 0.0;
        double f1 = precision + recall ? 2 * precision * recall / (precision + recall) : 0.0;
        macro_p += precision; macro_r += recall; macro_f += f1;
        list_append(precisions, number_value(precision));
        list_append(recalls, number_value(recall));
        list_append(f1s, number_value(f1));
    }
    free(confusion);
    if (!dict_set(result.dict, "samples", number_value((double)targets.list->length)) ||
        !dict_set(result.dict, "classes", number_value((double)classes)) ||
        !dict_set(result.dict, "accuracy", number_value((double)correct / (double)targets.list->length)) ||
        !dict_set(result.dict, "cross_entropy", number_value(cross_entropy / (double)targets.list->length)) ||
        !dict_set(result.dict, "confusion_matrix", (Value){.kind=V_LIST, .list=matrix}) ||
        !dict_set(result.dict, "precision_per_class", (Value){.kind=V_LIST, .list=precisions}) ||
        !dict_set(result.dict, "recall_per_class", (Value){.kind=V_LIST, .list=recalls}) ||
        !dict_set(result.dict, "f1_per_class", (Value){.kind=V_LIST, .list=f1s}) ||
        !dict_set(result.dict, "macro_precision", number_value(macro_p / (double)classes)) ||
        !dict_set(result.dict, "macro_recall", number_value(macro_r / (double)classes)) ||
        !dict_set(result.dict, "macro_f1", number_value(macro_f / (double)classes))) {
        error_at(p, "could not store classification metrics"); return nil_value();
    }
    return result;
}



static int nn_clone_list_depth(Value source, int depth, Value *copy) {
    if (source.kind != V_LIST || !source.list || depth < 1) return 0;
    List *items = heap_list_new();
    if (!items) return 0;
    for (size_t i = 0; i < source.list->length; i++) {
        Value item = source.list->items[i];
        if (depth > 1) {
            Value nested = nil_value();
            if (!nn_clone_list_depth(item, depth - 1, &nested) || !list_append(items, nested)) return 0;
            item = nested;
        } else if (!list_append(items, item)) return 0;
    }
    *copy = (Value){.kind=V_LIST, .list=items};
    return 1;
}

static Value nn_train_builtin(Parser *p, Value model, Value features, Value targets,
                              Value epochs_arg, Value rate_arg) {
    if (model.kind != V_DICT || !model.dict || features.kind != V_LIST || !features.list ||
        !features.list->length || targets.kind != V_LIST || !targets.list ||
        targets.list->length != features.list->length) {
        error_at(p, "nn_train needs a dense model and non-empty matching feature and target rows");
        return nil_value();
    }
    if (epochs_arg.kind != V_NUM || epochs_arg.number < 1 || epochs_arg.number > 100000 ||
        floor(epochs_arg.number) != epochs_arg.number) {
        error_at(p, "nn_train epochs must be an integer from 1 to 100000");
        return nil_value();
    }
    if (rate_arg.kind != V_NUM || !isfinite(rate_arg.number) ||
        rate_arg.number <= 0 || rate_arg.number > 1) {
        error_at(p, "nn_train learning rate must be greater than 0 and at most 1");
        return nil_value();
    }
    int kind_i = dict_find(model.dict, "kind");
    if (kind_i < 0 || model.dict->items[kind_i].value.kind != V_STR ||
        strcmp(model.dict->items[kind_i].value.string, "dense_nn")) {
        error_at(p, "nn_train expects a dense_nn model"); return nil_value();
    }
    int version_i = dict_find(model.dict, "model_format_version");
    if (version_i >= 0) {
        Value version = model.dict->items[version_i].value;
        if (version.kind != V_NUM || version.number < 0 ||
            floor(version.number) != version.number || version.number > 1) {
            error_at(p, "nn_train does not support this model format version"); return nil_value();
        }
    }
    int arch_i = dict_find(model.dict, "architecture");
    int weights_i = dict_find(model.dict, "weights");
    int biases_i = dict_find(model.dict, "biases");
    int hidden_i = dict_find(model.dict, "hidden_activation");
    int output_i = dict_find(model.dict, "output_activation");
    Value arch = arch_i >= 0 ? model.dict->items[arch_i].value : nil_value();
    Value weights = weights_i >= 0 ? model.dict->items[weights_i].value : nil_value();
    Value biases = biases_i >= 0 ? model.dict->items[biases_i].value : nil_value();
    const char *hidden_name = hidden_i >= 0 && model.dict->items[hidden_i].value.kind == V_STR
        ? model.dict->items[hidden_i].value.string : "tanh";
    const char *output_name = output_i >= 0 && model.dict->items[output_i].value.kind == V_STR
        ? model.dict->items[output_i].value.string : "linear";
    if (arch.kind != V_LIST || !arch.list || arch.list->length != 3 ||
        weights.kind != V_LIST || !weights.list || biases.kind != V_LIST || !biases.list ||
        weights.list->length != 2 || biases.list->length != 2 ||
        (strcmp(hidden_name, "tanh") && strcmp(hidden_name, "relu") && strcmp(hidden_name, "sigmoid")) ||
        strcmp(output_name, "linear")) {
        error_at(p, "native nn_train currently supports one hidden layer and linear outputs");
        return nil_value();
    }
    size_t layer_sizes[3];
    for (size_t i = 0; i < 3; i++) {
        Value layer_size = arch.list->items[i];
        if (layer_size.kind != V_NUM || !isfinite(layer_size.number) ||
            layer_size.number < 1 || layer_size.number > 512 ||
            floor(layer_size.number) != layer_size.number) {
            error_at(p, "nn_train layer sizes must be integers from 1 to 512"); return nil_value();
        }
        layer_sizes[i] = (size_t)layer_size.number;
    }
    size_t in = layer_sizes[0], mid = layer_sizes[1], out = layer_sizes[2];
    if (!in || !mid || !out || in > 512 || mid > 512 || out > 512 ||
        in * mid > 1000000 || mid * out > 1000000) {
        error_at(p, "nn_train model dimensions are invalid");
        return nil_value();
    }
    Value first_matrix = weights.list->items[0], second_matrix = weights.list->items[1];
    Value first_bias = biases.list->items[0], second_bias = biases.list->items[1];
    if (first_matrix.kind != V_LIST || !first_matrix.list || first_matrix.list->length != mid ||
        second_matrix.kind != V_LIST || !second_matrix.list || second_matrix.list->length != out ||
        first_bias.kind != V_LIST || !first_bias.list || first_bias.list->length != mid ||
        second_bias.kind != V_LIST || !second_bias.list || second_bias.list->length != out) {
        error_at(p, "nn_train model parameter shapes are invalid"); return nil_value();
    }
    size_t count = features.list->length;
    for (size_t r = 0; r < count; r++) {
        Value x = features.list->items[r], y = targets.list->items[r];
        if (x.kind != V_LIST || !x.list || x.list->length != in ||
            y.kind != V_LIST || !y.list || y.list->length != out) {
            error_at(p, "nn_train feature or target row has the wrong width"); return nil_value();
        }
        for (size_t j = 0; j < in; j++)
            if (x.list->items[j].kind != V_NUM || !isfinite(x.list->items[j].number)) {
                error_at(p, "nn_train features must contain finite numbers"); return nil_value();
            }
        for (size_t j = 0; j < out; j++)
            if (y.list->items[j].kind != V_NUM || !isfinite(y.list->items[j].number)) {
                error_at(p, "nn_train targets must contain finite numbers"); return nil_value();
            }
    }
    for (size_t l = 0; l < 2; l++) {
        Value matrix = weights.list->items[l], bias = biases.list->items[l];
        size_t rows = l ? out : mid, cols = l ? mid : in;
        if (matrix.kind != V_LIST || !matrix.list || matrix.list->length != rows ||
            bias.kind != V_LIST || !bias.list || bias.list->length != rows) {
            error_at(p, "nn_train model parameter shapes are invalid"); return nil_value();
        }
        for (size_t j = 0; j < rows; j++) {
            Value row = matrix.list->items[j], b = bias.list->items[j];
            if (row.kind != V_LIST || !row.list || row.list->length != cols ||
                b.kind != V_NUM || !isfinite(b.number)) {
                error_at(p, "nn_train model parameters must be finite numeric matrices"); return nil_value();
            }
            for (size_t k = 0; k < cols; k++)
                if (row.list->items[k].kind != V_NUM || !isfinite(row.list->items[k].number)) {
                    error_at(p, "nn_train model weights must be finite numbers"); return nil_value();
                }
        }
    }
    Value trained = dict_value();
    if (!trained.dict) { error_at(p, "out of memory copying neural model"); return nil_value(); }
    for (size_t i = 0; i < model.dict->length; i++) {
        Value value = model.dict->items[i].value;
        if (!strcmp(model.dict->items[i].key, "weights") ||
            !strcmp(model.dict->items[i].key, "biases") ||
            !strcmp(model.dict->items[i].key, "loss_history")) {
            int depth = !strcmp(model.dict->items[i].key, "weights") ? 3 :
                !strcmp(model.dict->items[i].key, "biases") ? 2 : 1;
            Value copied = nil_value();
            if (!nn_clone_list_depth(value, depth, &copied)) {
                error_at(p, "could not deep-copy neural model data"); return nil_value();
            }
            value = copied;
        }
        if (!dict_set(trained.dict, model.dict->items[i].key, value)) {
            error_at(p, "out of memory copying neural model"); return nil_value();
        }
    }
    Value tw = trained.dict->items[dict_find(trained.dict, "weights")].value;
    Value tb = trained.dict->items[dict_find(trained.dict, "biases")].value;
    List *history = heap_list_new();
    if (!history) { error_at(p, "out of memory creating training history"); return nil_value(); }
    int old_history_i = dict_find(model.dict, "loss_history");
    if (old_history_i >= 0 && model.dict->items[old_history_i].value.kind == V_LIST &&
        model.dict->items[old_history_i].value.list)
        for (size_t i = 0; i < model.dict->items[old_history_i].value.list->length; i++)
            if (!list_append(history, model.dict->items[old_history_i].value.list->items[i])) {
                error_at(p, "out of memory copying training history"); return nil_value();
            }
    for (size_t epoch = 0; epoch < (size_t)epochs_arg.number; epoch++) {
        double *gw0 = (double *)calloc(mid * in, sizeof(double));
        double *gb0 = (double *)calloc(mid, sizeof(double));
        double *gw1 = (double *)calloc(out * mid, sizeof(double));
        double *gb1 = (double *)calloc(out, sizeof(double));
        double *h = (double *)calloc(mid, sizeof(double));
        double *delta_h = (double *)calloc(mid, sizeof(double));
        double *delta_o = (double *)calloc(out, sizeof(double));
        if (!gw0 || !gb0 || !gw1 || !gb1 || !h || !delta_h || !delta_o) {
            free(gw0); free(gb0); free(gw1); free(gb1); free(h); free(delta_h); free(delta_o);
            error_at(p, "out of memory training neural network"); return nil_value();
        }
        double loss = 0.0;
        Value w0 = tw.list->items[0], w1 = tw.list->items[1];
        Value b0 = tb.list->items[0], b1 = tb.list->items[1];
        for (size_t r = 0; r < count; r++) {
            Value x = features.list->items[r], y = targets.list->items[r];
            for (size_t j = 0; j < mid; j++) {
                Value row = w0.list->items[j]; double z = b0.list->items[j].number;
                for (size_t k = 0; k < in; k++) z += row.list->items[k].number * x.list->items[k].number;
                h[j] = !strcmp(hidden_name, "relu") ? (z > 0 ? z : 0) :
                    !strcmp(hidden_name, "sigmoid") ? (z >= 0 ? 1.0/(1.0+exp(-z)) : exp(z)/(1.0+exp(z))) : tanh(z);
            }
            for (size_t j = 0; j < out; j++) {
                Value row = w1.list->items[j]; double pred = b1.list->items[j].number;
                for (size_t k = 0; k < mid; k++) pred += row.list->items[k].number * h[k];
                double d = pred - y.list->items[j].number;
                loss += d * d / (double)(count * out);
                delta_o[j] = 2.0 * d / (double)(count * out);
            }
            for (size_t j = 0; j < mid; j++) {
                double back = 0.0;
                for (size_t k = 0; k < out; k++) back += w1.list->items[k].list->items[j].number * delta_o[k];
                double derivative = !strcmp(hidden_name, "relu") ? (h[j] > 0 ? 1.0 : 0.0) :
                    !strcmp(hidden_name, "sigmoid") ? h[j] * (1.0-h[j]) : 1.0-h[j]*h[j];
                delta_h[j] = back * derivative;
                gb0[j] += delta_h[j];
                for (size_t k = 0; k < in; k++) gw0[j*in+k] += delta_h[j] * x.list->items[k].number;
            }
            for (size_t j = 0; j < out; j++) {
                gb1[j] += delta_o[j];
                for (size_t k = 0; k < mid; k++) gw1[j*mid+k] += delta_o[j] * h[k];
            }
        }
        if (!isfinite(loss)) {
            free(gw0); free(gb0); free(gw1); free(gb1); free(h); free(delta_h); free(delta_o);
            error_at(p, "nn_train encountered non-finite loss"); return nil_value();
        }
        if (!list_append(history, number_value(loss))) {
            free(gw0); free(gb0); free(gw1); free(gb1); free(h); free(delta_h); free(delta_o);
            error_at(p, "out of memory storing training history"); return nil_value();
        }
        for (size_t j = 0; j < mid; j++) {
            b0.list->items[j] = number_value(b0.list->items[j].number - rate_arg.number * gb0[j]);
            Value row = w0.list->items[j];
            for (size_t k = 0; k < in; k++)
                row.list->items[k] = number_value(row.list->items[k].number - rate_arg.number * gw0[j*in+k]);
        }
        for (size_t j = 0; j < out; j++) {
            b1.list->items[j] = number_value(b1.list->items[j].number - rate_arg.number * gb1[j]);
            Value row = w1.list->items[j];
            for (size_t k = 0; k < mid; k++)
                row.list->items[k] = number_value(row.list->items[k].number - rate_arg.number * gw1[j*mid+k]);
        }
        free(gw0); free(gb0); free(gw1); free(gb1); free(h); free(delta_h); free(delta_o);
    }
    if (!dict_set(trained.dict, "loss_history", (Value){.kind=V_LIST,.list=history})) {
        error_at(p, "could not store neural training history"); return nil_value();
    }
    return trained;
}

static Value primary(Parser *p) {
    Token *t = current(p);
    if (accept_sym(p, "{")) {
        Value dictionary = dict_value();
        if (!dictionary.dict) { error_at(p, "out of memory creating dictionary"); return nil_value(); }
        if (!accept_sym(p, "}")) {
            do {
                Token *key = current(p);
                if (key->kind != T_STR && key->kind != T_IDENT) { error_at(p, "dictionary keys must be strings or identifiers"); return nil_value(); }
                char *key_text = copy_text(key->text, strlen(key->text)); p->pos++;
                if (!accept_sym(p, ":")) { free(key_text); error_at(p, "expected ':' after dictionary key"); return nil_value(); }
                Value item = expression(p, 0);
                if (!dict_set(dictionary.dict, key_text, item)) error_at(p, "could not store dictionary entry");
                free(key_text);
                if (!accept_sym(p, ",")) break;
                if (is_sym(p, "}")) break;
            } while (1);
            if (!accept_sym(p, "}")) error_at(p, "expected '}' after dictionary entries");
        }
        return dictionary;
    }
    if (accept_sym(p, "[")) {
        List *list = heap_list_new();
        if (!list) { error_at(p, "out of memory creating list"); return nil_value(); }
        if (!accept_sym(p, "]")) {
            do {
                if (!list_append(list, expression(p, 0))) { error_at(p, "out of memory growing list"); return nil_value(); }
                if (!is_sym(p, ",")) break;
                p->pos++;
                if (is_sym(p, "]")) break;
            } while (1);
            if (!accept_sym(p, "]")) { error_at(p, "expected ']' after list items"); return nil_value(); }
        }
        Value value = {.kind=V_LIST, .list=list}; return value;
    }
    if (t->kind == T_NUM) { p->pos++; return number_value(t->number); }
    if (t->kind == T_STR) { p->pos++; return string_value(t->text); }
    if (t->kind == T_IDENT) {
        char *name = copy_text(t->text, strlen(t->text)); p->pos++;
        if (!strcmp(name, "true")) { free(name); return bool_value(1); }
        if (!strcmp(name, "false")) { free(name); return bool_value(0); }
        if (!strcmp(name, "null")) { free(name); return nil_value(); }
        if (accept_sym(p, "(")) {
            Value args[32]; size_t argc = 0;
            if (!accept_sym(p, ")")) {
                do {
                    if (argc >= 32) { error_at(p, "too many function arguments"); break; }
                    args[argc++] = expression(p, 0);
                } while (accept_sym(p, ","));
                if (!accept_sym(p, ")")) error_at(p, "expected ')' after function arguments");
            }
            Value builtin_result = nil_value();
            int is_builtin = 1;
            if (!strcmp(name, "heap_stats")) {
                builtin_result = heap_stats_builtin(p, argc);
            } else if (!strcmp(name, "read_text") || !strcmp(name, "write_text") || !strcmp(name, "file_exists")) {
                Value result = file_builtin(p, name, args, argc);
                free(name); return result;
            } else if (!strcmp(name, "load_csv")) {
                builtin_result = csv_builtin(p, args, argc);
            } else if (!strcmp(name, "mse") || !strcmp(name, "accuracy") ||
                       !strcmp(name, "precision") || !strcmp(name, "recall") || !strcmp(name, "f1_score")) {
                builtin_result = metric_builtin(p, name, args, argc);
            } else if (!strcmp(name, "save_model")) {
                if (argc != 2 || args[0].kind != V_STR) {
                    error_at(p, "save_model expects a string path and a JSON-compatible value");
                } else {
                    Value model = args[1];
                    if (model.kind == V_DICT && model.dict) {
                        int kind_index = dict_find(model.dict, "kind");
                        if (kind_index >= 0 && model.dict->items[kind_index].value.kind == V_STR &&
                            !strcmp(model.dict->items[kind_index].value.string, "dense_nn")) {
                            int version_index = dict_find(model.dict, "model_format_version");
                            if (version_index >= 0) {
                                Value version = model.dict->items[version_index].value;
                                if (version.kind != V_NUM || version.number < 0 || version.number > 1 ||
                                    floor(version.number) != version.number) {
                                    error_at(p, "unsupported neural network model format version");
                                }
                            }
                            if (!p->failed) {
                                Value normalized = dict_value();
                                if (!normalized.dict) error_at(p, "could not normalize neural network model");
                                for (size_t i = 0; !p->failed && i < model.dict->length; i++)
                                    if (!dict_set(normalized.dict, model.dict->items[i].key, model.dict->items[i].value))
                                        error_at(p, "could not normalize neural network model");
                                if (!p->failed && !dict_set(normalized.dict, "model_format_version", number_value(1)))
                                    error_at(p, "could not normalize neural network model");
                                if (!p->failed) model = normalized;
                            }
                        }
                    }
                    Value encoded = p->failed ? nil_value() : json_stringify_builtin(p, model);
                    if (!p->failed) {
                        Value write_args[2] = {args[0], encoded};
                        builtin_result = file_builtin(p, "write_text", write_args, 2);
                    }
                }
            } else if (!strcmp(name, "load_model")) {
                if (argc != 1 || args[0].kind != V_STR) {
                    error_at(p, "load_model expects one string path");
                } else {
                    Value content = file_builtin(p, "read_text", args, 1);
                    if (!p->failed) {
                        Value model = json_parse_builtin(p, content);
                        if (!p->failed && model.kind == V_DICT && model.dict) {
                            int kind_index = dict_find(model.dict, "kind");
                            if (kind_index >= 0 && model.dict->items[kind_index].value.kind == V_STR &&
                                !strcmp(model.dict->items[kind_index].value.string, "dense_nn")) {
                                int version_index = dict_find(model.dict, "model_format_version");
                                if (version_index < 0) {
                                    if (!dict_set(model.dict, "model_format_version", number_value(0)))
                                        error_at(p, "could not normalize legacy neural network model");
                                } else {
                                    Value version = model.dict->items[version_index].value;
                                    if (version.kind != V_NUM || version.number < 0 ||
                                        floor(version.number) != version.number) {
                                        error_at(p, "invalid neural network model format version");
                                    } else if (version.number > 1) {
                                        error_at(p, "neural network model format version is newer than supported");
                                    }
                                }
                            }
                        }
                        if (!p->failed) builtin_result = model;
                    }
                }
            } else if (!strcmp(name, "nn_train")) {
                if (argc != 5) error_at(p, "nn_train expects model, features, targets, epochs, and learning rate");
                else builtin_result = nn_train_builtin(p, args[0], args[1], args[2], args[3], args[4]);            } else if (!strcmp(name, "nn_predict")) {
                if (argc != 2) error_at(p, "nn_predict expects a model and input list");
                else builtin_result = nn_predict_builtin(p, args[0], args[1]);
            } else if (!strcmp(name, "nn_evaluate")) {
                if (argc != 3) error_at(p, "nn_evaluate expects a model, features, and targets");
                else builtin_result = nn_evaluate_builtin(p, args[0], args[1], args[2]);
            } else if (!strcmp(name, "nn_predict_many")) {
                if (argc != 2) error_at(p, "nn_predict_many expects a model and list of input rows");
                else builtin_result = nn_predict_many_builtin(p, args[0], args[1]);
            } else if (!strcmp(name, "nn_classify")) {
                if (argc != 2) error_at(p, "nn_classify expects a model and input list");
                else builtin_result = nn_classify_builtin(p, args[0], args[1]);
            } else if (!strcmp(name, "nn_classify_many")) {
                if (argc != 2) error_at(p, "nn_classify_many expects a model and list of input rows");
                else builtin_result = nn_classify_many_builtin(p, args[0], args[1]);
            } else if (!strcmp(name, "nn_classification_evaluate")) {
                if (argc != 3) error_at(p, "nn_classification_evaluate expects a model, features, and targets");
                else builtin_result = nn_classification_evaluate_builtin(p, args[0], args[1], args[2]);
            } else if (!strcmp(name, "json_parse")) {
                if (argc != 1) error_at(p, "json_parse expects one string argument");
                else builtin_result = json_parse_builtin(p, args[0]);
            } else if (!strcmp(name, "json_stringify")) {
                if (argc != 1) error_at(p, "json_stringify expects one argument");
                else builtin_result = json_stringify_builtin(p, args[0]);
            } else if (!strcmp(name, "length")) {
                if (argc != 1 || (args[0].kind != V_LIST && args[0].kind != V_STR && args[0].kind != V_DICT)) {
                    error_at(p, "length expects one list, string, or dictionary");
                } else if (args[0].kind == V_LIST) {
                    builtin_result = number_value(args[0].list ? (double)args[0].list->length : 0.0);
                } else if (args[0].kind == V_DICT) {
                    builtin_result = number_value(args[0].dict ? (double)args[0].dict->length : 0.0);
                } else {
                    size_t count = string_character_count(args[0].string);
                    if (count == SIZE_MAX) error_at(p, "length cannot count invalid UTF-8 string");
                    else builtin_result = number_value((double)count);
                }
            } else if (!strcmp(name, "append")) {
                if (argc != 2 || args[0].kind != V_LIST || !args[0].list) {
                    error_at(p, "append expects a list and one value");
                } else {
                    int valid = 1;
                    for (size_t i = 0; i < p->var_count; i++) {
                        const char *type = p->vars[i].type_name;
                        if (p->vars[i].value.kind == V_LIST && p->vars[i].value.list == args[0].list &&
                            type && !strncmp(type, "list<", 5)) {
                            size_t type_length = strlen(type);
                            if (type_length < 7 || type[type_length - 1] != '>' ||
                                !match_type_range(type + 5, type + type_length - 1, args[1], 0)) {
                                valid = 0;
                                break;
                            }
                        }
                    }
                    if (!valid) error_at(p, "value does not match declared variable type");
                    else if (!list_append(args[0].list, args[1])) error_at(p, "out of memory appending list item");
                    else builtin_result = args[0];
                }
            } else if (!strcmp(name, "pop")) {
                if (argc != 1 || args[0].kind != V_LIST || !args[0].list) {
                    error_at(p, "pop expects one list");
                } else if (!args[0].list->length) {
                    error_at(p, "pop cannot remove an item from an empty list");
                } else {
                    builtin_result = args[0].list->items[args[0].list->length - 1];
                    args[0].list->length--;
                }
            } else if (!strcmp(name, "type_of")) {
                if (argc != 1) error_at(p, "type_of expects one argument");
                else {
                    const char *type = args[0].kind == V_NUM ? "number" : args[0].kind == V_STR ? "string" :
                        args[0].kind == V_BOOL ? "boolean" : args[0].kind == V_LIST ? "list" :
                        args[0].kind == V_DICT ? "dictionary" : "null";
                    builtin_result = string_value(type);
                }
            } else if (!strcmp(name, "sum") || !strcmp(name, "mean")) {
                if (argc != 1 || args[0].kind != V_LIST || !args[0].list || args[0].list->length == 0)
                    error_at(p, "sum and mean expect one non-empty numeric list");
                else {
                    double total = 0;
                    for (size_t i = 0; i < args[0].list->length; i++) {
                        Value item = args[0].list->items[i];
                        if (item.kind != V_NUM) { error_at(p, "sum and mean require numeric list items"); break; }
                        total += item.number;
                    }
                    if (!p->failed) builtin_result = number_value(!strcmp(name, "mean") ? total / (double)args[0].list->length : total);
                }
            } else if (!strcmp(name, "dot")) {
                if (argc != 2 || args[0].kind != V_LIST || args[1].kind != V_LIST ||
                    !args[0].list || !args[1].list || args[0].list->length != args[1].list->length)
                    error_at(p, "dot expects two numeric lists of equal length");
                else {
                    double total = 0;
                    for (size_t i = 0; i < args[0].list->length; i++) {
                        Value a = args[0].list->items[i], b = args[1].list->items[i];
                        if (a.kind != V_NUM || b.kind != V_NUM) { error_at(p, "dot requires numeric list items"); break; }
                        total += a.number * b.number;
                    }
                    if (!p->failed) builtin_result = number_value(total);
                }
            } else if (!strcmp(name, "zeros")) {
                if (argc != 1 || args[0].kind != V_NUM || args[0].number < 0 ||
                    floor(args[0].number) != args[0].number || args[0].number > 100000)
                    error_at(p, "zeros expects an integer size from 0 to 100000");
                else {
                    List *list = heap_list_new();
                    if (!list) error_at(p, "out of memory creating zero list");
                    else {
                        for (size_t i = 0; i < (size_t)args[0].number; i++)
                            if (!list_append(list, number_value(0))) { error_at(p, "out of memory creating zero list"); break; }
                        if (!p->failed) builtin_result = (Value){.kind=V_LIST, .list=list};
                    }
                }
            } else if (!strcmp(name, "shape")) {
                if (argc != 1 || args[0].kind != V_LIST || !args[0].list) error_at(p, "shape expects one list");
                else {
                    List *dims = heap_list_new();
                    if (!dims) error_at(p, "out of memory creating shape");
                    else if (!list_append(dims, number_value((double)args[0].list->length))) error_at(p, "out of memory creating shape");
                    else if (args[0].list->length && args[0].list->items[0].kind == V_LIST) {
                        size_t cols = args[0].list->items[0].list ? args[0].list->items[0].list->length : 0;
                        for (size_t i = 0; i < args[0].list->length; i++) {
                            Value row = args[0].list->items[i];
                            if (row.kind != V_LIST || !row.list || row.list->length != cols) { error_at(p, "shape requires a rectangular matrix"); break; }
                        }
                        if (!p->failed) list_append(dims, number_value((double)cols));
                        builtin_result = (Value){.kind=V_LIST, .list=dims};
                    } else builtin_result = (Value){.kind=V_LIST, .list=dims};
                }
            } else if (!strcmp(name, "transpose")) {
                if (argc != 1 || args[0].kind != V_LIST || !args[0].list) error_at(p, "transpose expects one matrix");
                else {
                    size_t rows = args[0].list->length;
                    size_t cols = rows && args[0].list->items[0].kind == V_LIST && args[0].list->items[0].list ? args[0].list->items[0].list->length : 0;
                    if (!rows || !cols) error_at(p, "transpose expects a non-empty rectangular matrix");
                    else {
                        List *out = heap_list_new();
                        if (!out) error_at(p, "out of memory transposing matrix");
                        else {
                            for (size_t i = 0; i < rows; i++) {
                                Value row = args[0].list->items[i];
                                if (row.kind != V_LIST || !row.list || row.list->length != cols) { error_at(p, "transpose requires a rectangular matrix"); break; }
                            }
                            for (size_t col = 0; !p->failed && col < cols; col++) {
                                List *new_row = heap_list_new();
                                if (!new_row) { error_at(p, "out of memory transposing matrix"); break; }
                                for (size_t row = 0; row < rows; row++)
                                    if (!list_append(new_row, args[0].list->items[row].list->items[col])) error_at(p, "out of memory transposing matrix");
                                if (!p->failed) list_append(out, (Value){.kind=V_LIST, .list=new_row});
                            }
                            if (!p->failed) builtin_result = (Value){.kind=V_LIST, .list=out};
                        }
                    }
                }
            } else if (!strcmp(name, "matmul")) {
                if (argc != 2 || args[0].kind != V_LIST || args[1].kind != V_LIST || !args[0].list || !args[1].list)
                    error_at(p, "matmul expects two matrices");
                else {
                    size_t rows = args[0].list->length, inner = 0, right_rows = args[1].list->length, cols = 0;
                    if (!rows || !right_rows || args[0].list->items[0].kind != V_LIST || args[1].list->items[0].kind != V_LIST ||
                        !args[0].list->items[0].list || !args[1].list->items[0].list) error_at(p, "matmul expects non-empty matrices");
                    else {
                        inner = args[0].list->items[0].list->length; cols = args[1].list->items[0].list->length;
                        if (!inner || !cols || inner != right_rows) error_at(p, "matmul dimensions are incompatible");
                        for (size_t i = 0; !p->failed && i < rows; i++)
                            if (args[0].list->items[i].kind != V_LIST || !args[0].list->items[i].list || args[0].list->items[i].list->length != inner)
                                error_at(p, "matmul requires rectangular numeric matrices");
                        for (size_t i = 0; !p->failed && i < right_rows; i++)
                            if (args[1].list->items[i].kind != V_LIST || !args[1].list->items[i].list || args[1].list->items[i].list->length != cols)
                                error_at(p, "matmul requires rectangular numeric matrices");
                        List *out = heap_list_new();
                        if (!out) error_at(p, "out of memory multiplying matrices");
                        for (size_t i = 0; !p->failed && i < rows; i++) {
                            List *row = heap_list_new();
                            if (!row) { error_at(p, "out of memory multiplying matrices"); break; }
                            for (size_t j = 0; j < cols; j++) {
                                double total = 0;
                                for (size_t k = 0; k < inner; k++) {
                                    Value a = args[0].list->items[i].list->items[k];
                                    Value b = args[1].list->items[k].list->items[j];
                                    if (a.kind != V_NUM || b.kind != V_NUM) { error_at(p, "matmul requires numeric matrix values"); break; }
                                    total += a.number * b.number;
                                }
                                if (p->failed || !list_append(row, number_value(total))) break;
                            }
                            if (!p->failed) list_append(out, (Value){.kind=V_LIST, .list=row});
                        }
                        if (!p->failed) builtin_result = (Value){.kind=V_LIST, .list=out};
                    }
                }
            } else if (!strcmp(name, "linear_fit")) {
                if (argc != 2 || args[0].kind != V_LIST || args[1].kind != V_LIST ||
                    !args[0].list || !args[1].list || !args[0].list->length ||
                    args[0].list->length != args[1].list->length)
                    error_at(p, "linear_fit needs equally sized, non-empty x and y lists");
                else {
                    size_t count = args[0].list->length;
                    double x_sum = 0, y_sum = 0;
                    for (size_t i = 0; i < count; i++) {
                        Value x = args[0].list->items[i], y = args[1].list->items[i];
                        if (x.kind != V_NUM || y.kind != V_NUM) { error_at(p, "linear_fit requires numeric lists"); break; }
                        x_sum += x.number; y_sum += y.number;
                    }
                    double x_mean = x_sum / (double)count, y_mean = y_sum / (double)count;
                    double numerator = 0, denominator = 0;
                    for (size_t i = 0; !p->failed && i < count; i++) {
                        double x = args[0].list->items[i].number, y = args[1].list->items[i].number;
                        numerator += (x - x_mean) * (y - y_mean);
                        denominator += (x - x_mean) * (x - x_mean);
                    }
                    if (!p->failed && denominator == 0) error_at(p, "linear_fit needs at least two distinct x values");
                    if (!p->failed) {
                        double slope = numerator / denominator;
                        Value model = dict_value();
                        if (!model.dict || !dict_set(model.dict, "slope", number_value(slope)) ||
                            !dict_set(model.dict, "intercept", number_value(y_mean - slope * x_mean)))
                            error_at(p, "could not create linear model");
                        else builtin_result = model;
                    }
                }
            } else if (!strcmp(name, "predict")) {
                if (argc != 2 || args[0].kind != V_DICT || !args[0].dict || args[1].kind != V_NUM)
                    error_at(p, "predict expects a linear_fit model and numeric input");
                else {
                    int slope_index = dict_find(args[0].dict, "slope");
                    int intercept_index = dict_find(args[0].dict, "intercept");
                    if (slope_index < 0 || intercept_index < 0 ||
                        args[0].dict->items[slope_index].value.kind != V_NUM ||
                        args[0].dict->items[intercept_index].value.kind != V_NUM)
                        error_at(p, "predict expects a model returned by linear_fit");
                    else builtin_result = number_value(
                        args[0].dict->items[slope_index].value.number * args[1].number +
                        args[0].dict->items[intercept_index].value.number);
                }
            } else if (!strcmp(name, "dict")) {
                if (argc != 0) error_at(p, "dict expects no arguments");
                else builtin_result = dict_value();
            } else if (!strcmp(name, "dict_set")) {
                if (argc != 3 || args[0].kind != V_DICT || args[1].kind != V_STR)
                    error_at(p, "dict_set expects a dictionary, string key and value");
                else if (!dict_set(args[0].dict, args[1].string, args[2]))
                    error_at(p, "could not store dictionary entry");
                else builtin_result = args[0];
            } else if (!strcmp(name, "dict_get") || !strcmp(name, "dict_has")) {
                if (argc != 2 || args[0].kind != V_DICT || args[1].kind != V_STR)
                    error_at(p, "dictionary lookup expects a dictionary and string key");
                else {
                    int index = dict_find(args[0].dict, args[1].string);
                    if (!strcmp(name, "dict_has")) builtin_result = bool_value(index >= 0);
                    else if (index >= 0) builtin_result = args[0].dict->items[index].value;
                }
            } else if (!strcmp(name, "dict_keys")) {
                if (argc != 1 || args[0].kind != V_DICT)
                    error_at(p, "dict_keys expects one dictionary");
                else {
                    List *keys = heap_list_new();
                    if (!keys) error_at(p, "out of memory creating dictionary keys");
                    else {
                        for (size_t i = 0; i < args[0].dict->length; i++)
                            if (!list_append(keys, string_value(args[0].dict->items[i].key))) error_at(p, "out of memory listing dictionary keys");
                        builtin_result = (Value){.kind=V_LIST, .list=keys};
                    }
                }
            } else is_builtin = 0;
            if (is_builtin) { free(name); return builtin_result; }
            Function *fn = find_function(p, name);
            if (!fn) { error_at(p, "call to undefined function"); free(name); return number_value(0); }
            Value result = call_function(p, fn, args, argc); free(name); return result;
        }
        int i = find_var(p, name);
        if (i < 0) { error_at(p, "Undefined variable"); free(name); return number_value(0); }
        Value result = p->vars[i].value; free(name); return result;
    }
    if (accept_sym(p, "(")) { Value v = expression(p, 0); if (!accept_sym(p, ")")) error_at(p, "expected ')'"); return v; }
    error_at(p, "expected expression"); return number_value(0);
}
static int precedence(const char *op) {
    if (!strcmp(op, "or")) return 0;
    if (!strcmp(op, "and")) return 1;
    if (!strcmp(op, "==") || !strcmp(op, "!=") || !strcmp(op, "<") || !strcmp(op, "<=") || !strcmp(op, ">") || !strcmp(op, ">=")) return 2;
    if (!strcmp(op, "+") || !strcmp(op, "-")) return 3;
    if (!strcmp(op, "*") || !strcmp(op, "/") || !strcmp(op, "%")) return 4;
    return -1;
}
static void skip_expression(Parser *p, int min_prec);
static void skip_primary(Parser *p) {
    if (accept_sym(p, "-") || accept_sym(p, "+")) { skip_primary(p); return; }
    if (is_word(p, "not")) { p->pos++; skip_expression(p, 2); return; }
    if (accept_sym(p, "(")) {
        skip_expression(p, 0);
        if (!accept_sym(p, ")")) error_at(p, "expected ')' after skipped expression");
        return;
    }
    if (current(p)->kind == T_NUM || current(p)->kind == T_STR) { p->pos++; return; }
    if (current(p)->kind == T_IDENT) {
        p->pos++;
        if (accept_sym(p, "(")) {
            if (!accept_sym(p, ")")) {
                do { skip_expression(p, 0); } while (accept_sym(p, ","));
                if (!accept_sym(p, ")")) error_at(p, "expected ')' after skipped call arguments");
            }
        }
        return;
    }
    error_at(p, "expected expression");
    if (current(p)->kind != T_END) p->pos++;
}
static void skip_expression(Parser *p, int min_prec) {
    skip_primary(p);
    while (!p->failed) {
        if (accept_sym(p, "[")) {
            skip_expression(p, 0);
            if (!accept_sym(p, "]")) error_at(p, "expected ']' after skipped index");
            continue;
        }
        if (!(current(p)->kind == T_SYM || is_word(p, "and") || is_word(p, "or"))) break;
        int prec = precedence(current(p)->text);
        if (prec < min_prec) break;
        p->pos++;
        skip_expression(p, prec + 1);
    }
}
static Value expression(Parser *p, int min_prec) {
    Value left;
    if (accept_sym(p, "-")) { left = primary(p); if (left.kind != V_NUM) error_at(p, "unary minus requires a number"); left.number = -left.number; }
    else if (accept_sym(p, "+")) { left = primary(p); if (left.kind != V_NUM) error_at(p, "unary plus requires a number"); }
    else if (is_word(p, "not")) {
        p->pos++;
        Value operand = expression(p, 2);
        left = bool_value(!truthy(operand));
    }
    else left = primary(p);
    while (current(p)->kind == T_SYM || is_word(p, "and") || is_word(p, "or")) {
        if (accept_sym(p, "[")) {
            Value index = expression(p, 0);
            if (!accept_sym(p, "]")) { error_at(p, "expected ']' after list index"); break; }
            if (left.kind == V_LIST && left.list) {
                if (index.kind != V_NUM || !isfinite(index.number) || index.number < 0 || floor(index.number) != index.number ) { error_at(p, "list index must be a non-negative integer"); break; }
                if (index.number >= (double)left.list->length) { error_at(p, "list index out of range"); break; }
                left = left.list->items[(size_t)index.number];
            } else if (left.kind == V_STR) {
                if (index.kind != V_NUM || !isfinite(index.number) || floor(index.number) != index.number || index.number < (double)LLONG_MIN || index.number >= -(double)LLONG_MIN) { error_at(p, "string index must be an integer"); break; }
                Value character = nil_value();
                if (!string_character_at(left.string, (long long)index.number, &character)) { error_at(p, "Cannot access item: string index out of range or invalid UTF-8"); break; }
                left = character;
            } else if (left.kind == V_DICT && left.dict) {
                if (index.kind != V_STR) { error_at(p, "dictionary index must be a string"); break; }
                int found = dict_find(left.dict, index.string);
                if (found < 0) { error_at(p, "dictionary key not found"); break; }
                left = left.dict->items[found].value;
            } else { error_at(p, "indexing requires a list or dictionary"); break; }
            continue;
        }
        const char *op = current(p)->text; int prec = precedence(op);
        if (prec < min_prec) break;
        int operator_line = current(p)->line;
        p->pos++;
        if ((!strcmp(op, "and") && !truthy(left)) || (!strcmp(op, "or") && truthy(left))) {
            skip_expression(p, prec + 1);
            continue;
        }
        Value right = expression(p, prec + 1);
        if (!strcmp(op, "and")) { left = truthy(left) ? right : left; continue; }
        if (!strcmp(op, "or")) { left = truthy(left) ? left : right; continue; }
        Value result = number_value(0);
        if (!strcmp(op, "+") && left.kind == V_STR && right.kind == V_STR) {
            size_t left_length = strlen(left.string), right_length = strlen(right.string);
            if (left_length <= SIZE_MAX - right_length - 1) {
                size_t total = left_length + right_length;
                HeapObject *joined_object = (HeapObject *)heap_allocate(sizeof(HeapObject) + total + 1, H_STRING);
                if (joined_object) {
                    char *joined = (char *)(joined_object + 1);
                    memcpy(joined, left.string, left_length);
                    memcpy(joined + left_length, right.string, right_length);
                    joined[total] = '\0';
                    result = (Value){.kind=V_STR,.string=joined};
                } else error_at(p, "out of memory concatenating strings");
            } else error_at(p, "string concatenation is too large");
        } else if (left.kind == V_NUM && right.kind == V_NUM) {
            double a = left.number, b = right.number;
            if (!strcmp(op, "+")) result = number_value(a + b);
            else if (!strcmp(op, "-")) result = number_value(a - b);
            else if (!strcmp(op, "*")) result = number_value(a * b);
            else if (!strcmp(op, "/")) {
                if (b == 0) { error_at(p, "division by zero"); p->error_line = operator_line; }
                else result = number_value(a / b);
            } else if (!strcmp(op, "%")) {
                if (b == 0) { error_at(p, "division by zero"); p->error_line = operator_line; }
                else result = number_value(fmod(a, b));
            }
            else if (!strcmp(op, "==")) result = bool_value(a == b);
            else if (!strcmp(op, "!=")) result = bool_value(a != b);
            else if (!strcmp(op, "<")) result = bool_value(a < b);
            else if (!strcmp(op, "<=")) result = bool_value(a <= b);
            else if (!strcmp(op, ">")) result = bool_value(a > b);
            else if (!strcmp(op, ">=")) result = bool_value(a >= b);
        } else if (left.kind == V_STR && right.kind == V_STR && (!strcmp(op, "==") || !strcmp(op, "!="))) {
            int equal = !strcmp(left.string, right.string); result = bool_value(!strcmp(op, "==") ? equal : !equal);
        } else error_at(p, "incompatible operands");
        left = result;
    }
    return left;
}
static size_t matching_brace(Parser *p, size_t open) {
    int depth = 0;
    for (size_t i = open; i < p->count; i++) {
        if (p->tokens[i].kind == T_SYM && !strcmp(p->tokens[i].text, "{")) depth++;
        else if (p->tokens[i].kind == T_SYM && !strcmp(p->tokens[i].text, "}")) { depth--; if (!depth) return i; }
    }
    return p->count;
}
static size_t matching_parenthesis(Parser *p, size_t open) {
    int depth = 0;
    for (size_t i = open; i < p->count; i++) {
        if (p->tokens[i].kind == T_SYM && !strcmp(p->tokens[i].text, "(")) depth++;
        else if (p->tokens[i].kind == T_SYM && !strcmp(p->tokens[i].text, ")")) { depth--; if (!depth) return i; }
    }
    return p->count;
}
static void statements(Parser *p, size_t stop);
static char *read_file(const char *path);
static int path_is_inside_root(const char *root, const char *path) {
    size_t n = strlen(root);
    return !strncmp(root, path, n) && (path[n] == '/' || path[n] == '\0');
}
static int import_module(Parser *p, const char *relative_path) {
    size_t length = strlen(relative_path);
    if (length < 3 || strcmp(relative_path + length - 3, ".fr")) {
        error_at(p, "imported modules must use the .fr extension"); return 0;
    }
    char joined[PATH_MAX], resolved[PATH_MAX], base[PATH_MAX];
    if (relative_path[0] == '/') {
        if (snprintf(joined, sizeof(joined), "%s", relative_path) >= (int)sizeof(joined)) {
            error_at(p, "module path is too long"); return 0;
        }
    } else {
        snprintf(base, sizeof(base), "%s", p->current_file[0] ? p->current_file : p->root_dir);
        char *slash = strrchr(base, '/');
        if (slash) *slash = '\0'; else snprintf(base, sizeof(base), "%s", p->root_dir);
        if (snprintf(joined, sizeof(joined), "%s/%s", base, relative_path) >= (int)sizeof(joined)) {
            error_at(p, "module path is too long"); return 0;
        }
    }
    if (!realpath(joined, resolved) || !path_is_inside_root(p->root_dir, resolved)) {
        error_at(p, "module not found or import escapes the project root"); return 0;
    }
    for (size_t i = 0; i < p->imported_count; i++)
        if (!strcmp(p->imported[i], resolved)) return 1;
    for (size_t i = 0; i < p->importing_count; i++)
        if (!strcmp(p->importing[i], resolved)) {
            error_at(p, "circular module import"); return 0;
        }
    if (p->importing_count >= 128 || p->imported_count >= 256) {
        error_at(p, "too many imported modules"); return 0;
    }
    char *source = read_file(resolved);
    if (!source) { error_at(p, "cannot read imported module"); return 0; }
    TokenList module = {0};
    if (!tokenize(source, &module)) {
        free(source); error_at(p, "lexical error in imported module"); return 0;
    }
    char previous_file[PATH_MAX];
    snprintf(previous_file, sizeof(previous_file), "%s", p->current_file);
    snprintf(p->current_file, sizeof(p->current_file), "%s", resolved);
    p->importing[p->importing_count++] = copy_text(resolved, strlen(resolved));
    Token *previous_tokens = p->tokens; size_t previous_count = p->count, previous_pos = p->pos;
    p->tokens = module.items; p->count = module.count; p->pos = 0;
    statements(p, module.count - 1);
    p->tokens = previous_tokens; p->count = previous_count; p->pos = previous_pos;
    snprintf(p->current_file, sizeof(p->current_file), "%s", previous_file);
    free(p->importing[--p->importing_count]); p->importing[p->importing_count] = NULL;
    if (!p->failed) {
        size_t slot = p->imported_count++;
        p->imported[slot] = copy_text(resolved, strlen(resolved));
        p->imported_token_lists[slot] = module;
        p->imported_sources[slot] = source;
    } else {
        for (size_t i = 0; i < module.count; i++) free(module.items[i].text);
        free(module.items); free(source);
    }
    return !p->failed;
}
static int append_type_text(char *out, size_t capacity, size_t *length, const char *text) {
    size_t n = strlen(text);
    if (*length >= capacity || n > capacity - *length - 1) return 0;
    memcpy(out + *length, text, n); *length += n; out[*length] = '\0';
    return 1;
}
static int parse_native_type(Parser *p, char *out, size_t capacity, size_t *length, int depth) {
    if (depth > 32 || current(p)->kind != T_IDENT) return 0;
    char name[16]; snprintf(name, sizeof(name), "%s", current(p)->text); p->pos++;
    if (!strcmp(name, "int") || !strcmp(name, "float") ||
        !strcmp(name, "string") || !strcmp(name, "bool"))
        return append_type_text(out, capacity, length, name);
    if (!strcmp(name, "list")) {
        if (!accept_sym(p, "<") || !append_type_text(out, capacity, length, "list<") ||
            !parse_native_type(p, out, capacity, length, depth + 1) ||
            !accept_sym(p, ">")) return 0;
        return append_type_text(out, capacity, length, ">");
    }
    if (!strcmp(name, "dict")) {
        if (!accept_sym(p, "<") || current(p)->kind != T_IDENT ||
            strcmp(current(p)->text, "string")) return 0;
        p->pos++;
        if (!append_type_text(out, capacity, length, "dict<string,") ||
            !accept_sym(p, ",") ||
            !parse_native_type(p, out, capacity, length, depth + 1) ||
            !accept_sym(p, ">")) return 0;
        return append_type_text(out, capacity, length, ">");
    }
    return 0;
}
static void statement(Parser *p) {
    skip_lines(p);
    if (is_word(p, "import")) {
        p->pos++;
        Token *path = current(p);
        if (path->kind != T_STR) { error_at(p, "expected a string module path after import"); return; }
        char *module_path = copy_text(path->text, strlen(path->text)); p->pos++;
        import_module(p, module_path); free(module_path); return;
    }
    if (is_word(p, "try")) {
        p->pos++;
        if (!is_sym(p, "{")) { error_at(p, "expected '{' after try"); return; }
        size_t try_open = p->pos;
        size_t try_close = matching_brace(p, try_open);
        if (try_close >= p->count) { error_at(p, "unterminated try block"); return; }
        p->pos = try_open + 1;
        statements(p, try_close);
        int caught = p->failed;
        char caught_message[256];
        if (caught) snprintf(caught_message, sizeof(caught_message), "%s", p->error_message);
        p->pos = try_close + 1;
        skip_lines(p);
        if (!is_word(p, "catch")) {
            if (!caught) error_at(p, "expected catch after try block");
            return;
        }
        p->pos++;
        Token *error_name = current(p);
        if (error_name->kind != T_IDENT) { error_at(p, "expected error variable after catch"); return; }
        char *error_id = copy_text(error_name->text, strlen(error_name->text));
        p->pos++;
        if (!is_sym(p, "{")) { free(error_id); error_at(p, "expected '{' after catch variable"); return; }
        size_t catch_open = p->pos;
        size_t catch_close = matching_brace(p, catch_open);
        if (catch_close >= p->count) { free(error_id); error_at(p, "unterminated catch block"); return; }
        if (caught) {
            p->failed = 0;
            p->error_message[0] = '\0';
            p->error_line = 0;
            set_var(p, error_id, string_value(caught_message), 1);
            p->pos = catch_open + 1;
            statements(p, catch_close);
        }
        free(error_id);
        p->pos = catch_close + 1;
        return;
    }
    if (is_word(p, "break") || is_word(p, "continue")) {
        int is_break = is_word(p, "break");
        if (p->loop_depth == 0) { error_at(p, is_break ? "'break' can only be used inside a loop" : "'continue' can only be used inside a loop"); return; }
        p->loop_control = is_break ? 1 : 2;
        p->pos++;
        return;
    }
    if (is_word(p, "fn")) {
        p->pos++;
        Token *name = current(p);
        if (name->kind != T_IDENT) { error_at(p, "expected function name"); return; }
        if (p->function_count >= 256) { error_at(p, "too many functions"); return; }
        Function fn = {0}; fn.name = copy_text(name->text, strlen(name->text)); p->pos++;
        if (!accept_sym(p, "(")) { error_at(p, "expected '(' after function name"); return; }
        if (!accept_sym(p, ")")) {
            do {
                Token *param = current(p);
                if (param->kind != T_IDENT || fn.param_count >= 32) { error_at(p, "invalid function parameter list"); return; }
                fn.params[fn.param_count++] = copy_text(param->text, strlen(param->text)); p->pos++;
            } while (accept_sym(p, ","));
            if (!accept_sym(p, ")")) { error_at(p, "expected ')' after function parameters"); return; }
        }
        if (!is_sym(p, "{")) { error_at(p, "expected function body"); return; }
        size_t close = matching_brace(p, p->pos);
        if (close >= p->count) { error_at(p, "unterminated function body"); return; }
        fn.body_start = p->pos + 1; fn.body_end = close; fn.tokens = p->tokens; fn.token_count = p->count;
        if (find_function(p, fn.name)) { error_at(p, "duplicate function declaration"); return; }
        p->functions[p->function_count++] = fn; p->pos = close + 1; return;
    }
    if (is_word(p, "class")) {
        p->pos++;
        Token *name_token = current(p);
        if (name_token->kind != T_IDENT) { error_at(p, "expected class name"); return; }
        if (find_class(p, name_token->text)) { error_at(p, "Type already defined"); return; }
        if (p->class_count >= 128) { error_at(p, "too many classes"); return; }
        ClassDescriptor descriptor = {0};
        descriptor.tokens = p->tokens;
        descriptor.token_count = p->count;
        descriptor.name = copy_text(name_token->text, strlen(name_token->text));
        p->pos++;
        if (is_word(p, "extends")) {
            p->pos++;
            Token *parent = current(p);
            if (parent->kind != T_IDENT) { error_at(p, "expected parent class name"); return; }
            if (!find_class(p, parent->text)) { error_at(p, "parent class must be defined before child class"); return; }
            descriptor.parent_name = copy_text(parent->text, strlen(parent->text));
            p->pos++;
        }
        if (!accept_sym(p, "{")) { error_at(p, "expected '{' after class declaration"); return; }
        size_t class_close = matching_brace(p, p->pos - 1);
        if (class_close >= p->count) { error_at(p, "unterminated class body"); return; }
        while (!p->failed && p->pos < class_close) {
            skip_lines(p);
            if (p->pos >= class_close) break;
            if (!is_word(p, "fn")) { error_at(p, "class bodies may contain methods only"); break; }
            p->pos++;
            Token *method_name = current(p);
            if (method_name->kind != T_IDENT) { error_at(p, "expected method name"); break; }
            for (size_t i = 0; i < descriptor.method_count; i++)
                if (!strcmp(descriptor.methods[i].name, method_name->text)) {
                    error_at(p, "duplicate method declaration"); break;
                }
            if (p->failed) break;
            if (descriptor.method_count >= 64) { error_at(p, "too many class methods"); break; }
            ClassMethod method = {0};
            method.name = copy_text(method_name->text, strlen(method_name->text));
            p->pos++;
            if (!accept_sym(p, "(")) { error_at(p, "expected '(' after method name"); break; }
            if (!accept_sym(p, ")")) {
                do {
                    Token *param = current(p);
                    if (param->kind != T_IDENT || method.param_count >= 32) {
                        error_at(p, "invalid method parameter list"); break;
                    }
                    for (size_t j = 0; j < method.param_count; j++)
                        if (!strcmp(method.params[j], param->text)) {
                            error_at(p, "duplicate method parameter"); break;
                        }
                    if (p->failed) break;
                    method.params[method.param_count++] = copy_text(param->text, strlen(param->text));
                    p->pos++;
                } while (accept_sym(p, ","));
                if (p->failed) break;
                if (!accept_sym(p, ")")) { error_at(p, "expected ')' after method parameters"); break; }
            }
            if (!is_sym(p, "{")) { error_at(p, "expected method body"); break; }
            size_t method_close = matching_brace(p, p->pos);
            if (method_close >= class_close) { error_at(p, "unterminated method body"); break; }
            method.body_start = p->pos + 1;
            method.body_end = method_close;
            descriptor.methods[descriptor.method_count++] = method;
            p->pos = method_close + 1;
        }
        if (!p->failed) {
            p->class_count++;
            p->classes[p->class_count - 1] = descriptor;
            p->pos = class_close + 1;
        }
        return;
    }
    if (is_word(p, "return")) {
        if (p->call_depth == 0) { error_at(p, "return outside function"); return; }
        p->pos++;
        if (current(p)->kind == T_NEWLINE || current(p)->kind == T_END || is_sym(p, "}"))
            p->return_value = nil_value();
        else p->return_value = expression(p, 0);
        p->returning = 1; return;
    }
    if ((is_word(p, "dict") || is_word(p, "list")) && p->pos + 1 < p->count &&
        p->tokens[p->pos + 1].kind == T_SYM && !strcmp(p->tokens[p->pos + 1].text, "<")) {
        char type_name[256] = ""; size_t type_length = 0;
        if (!parse_native_type(p, type_name, sizeof(type_name), &type_length, 0)) {
            error_at(p, "invalid native collection type (dictionary keys must be string)"); return;
        }
        Token *name = current(p);
        if (name->kind != T_IDENT) { error_at(p, "expected variable name after collection type"); return; }
        char *id = copy_text(name->text, strlen(name->text)); p->pos++;
        if (!accept_sym(p, "=")) { free(id); error_at(p, "expected '=' after typed variable name"); return; }
        Value value = expression(p, 0);
        if (!p->failed) set_typed_var(p, id, type_name, value);
        free(id); return;
    }
    if (is_word(p, "let")) {
        p->pos++; Token *name = current(p); if (name->kind != T_IDENT) { error_at(p, "expected variable name"); return; }
        char *id = copy_text(name->text, strlen(name->text)); p->pos++;
        if (!accept_sym(p, "=")) { error_at(p, "expected '='"); return; }
        Value v = expression(p, 0); set_var(p, id, v, 1); free(id); return;
    }
    if (is_word(p, "print")) {
        p->pos++; Value v = expression(p, 0);
        if (!p->failed) { print_value(v); putchar('\n'); }
        return;
    }
    int parenthesized_match_selector = 0;
    if (p->pos + 1 < p->count && p->tokens[p->pos + 1].kind == T_SYM &&
        !strcmp(p->tokens[p->pos + 1].text, "(")) {
        size_t close_paren = matching_parenthesis(p, p->pos + 1);
        parenthesized_match_selector = close_paren + 1 < p->count &&
            p->tokens[close_paren + 1].kind == T_SYM &&
            !strcmp(p->tokens[close_paren + 1].text, "{");
    }
    int match_selector_starts = parenthesized_match_selector || (p->pos + 1 < p->count &&
        (p->tokens[p->pos + 1].kind == T_NUM || p->tokens[p->pos + 1].kind == T_STR ||
         p->tokens[p->pos + 1].kind == T_IDENT ||
         (p->tokens[p->pos + 1].kind == T_SYM &&
          (!strcmp(p->tokens[p->pos + 1].text, "[") || !strcmp(p->tokens[p->pos + 1].text, "{"))) ||
         (p->tokens[p->pos + 1].kind == T_SYM &&
          (!strcmp(p->tokens[p->pos + 1].text, "-") || !strcmp(p->tokens[p->pos + 1].text, "+")) &&
          p->pos + 3 < p->count && p->tokens[p->pos + 2].kind == T_NUM &&
          p->tokens[p->pos + 3].kind == T_SYM && !strcmp(p->tokens[p->pos + 3].text, "{"))));
    if (is_word(p, "match") && match_selector_starts) {
        p->pos++;
        Value selected = expression(p, 0);
        size_t open = p->pos;
        if (!is_sym(p, "{")) { error_at(p, "expected '{' after match value"); return; }
        size_t close = matching_brace(p, open);
        if (close >= p->count) { error_at(p, "unterminated match statement"); return; }
        int rooted_selected = heap_root_push(p, selected);
        if (!rooted_selected) p->gc_defer_depth++;
        int matched = 0, has_default = 0;
        size_t default_open = 0, default_close = 0;
        p->pos = open + 1;
        while (!p->failed && p->pos < close) {
            skip_lines(p);
            if (p->pos >= close) break;
            if (is_word(p, "case")) {
                p->pos++;
                Token *pattern_token = current(p);
                int literal = pattern_token->kind == T_NUM || pattern_token->kind == T_STR ||
                    is_word(p, "true") || is_word(p, "false") || is_word(p, "null") ||
                    (is_sym(p, "-") && p->pos + 1 < p->count && p->tokens[p->pos + 1].kind == T_NUM) ||
                    (is_sym(p, "+") && p->pos + 1 < p->count && p->tokens[p->pos + 1].kind == T_NUM);
                if (!literal) { error_at(p, "Match cases must use literal values"); break; }
                Value pattern = expression(p, 0);
                size_t case_open = p->pos;
                if (!is_sym(p, "{")) { error_at(p, "expected '{' after match case value"); break; }
                size_t case_close = matching_brace(p, case_open);
                if (case_close >= close) { error_at(p, "unterminated match case block"); break; }
                if (!matched && match_values_equal(selected, pattern)) {
                    matched = 1;
                    p->pos = case_open + 1;
                    statements(p, case_close);
                }
                p->pos = case_close + 1;
                skip_lines(p);
            } else if (is_word(p, "default")) {
                if (has_default) { error_at(p, "a match statement may contain only one default clause"); break; }
                has_default = 1;
                p->pos++;
                if (!is_sym(p, "{")) { error_at(p, "expected '{' after default"); break; }
                default_open = p->pos;
                default_close = matching_brace(p, default_open);
                if (default_close >= close) { error_at(p, "unterminated default block"); break; }
                p->pos = default_close + 1;
                skip_lines(p);
            } else {
                error_at(p, "expected case or default in match statement");
                break;
            }
        }
        if (!p->failed && !matched && has_default) {
            p->pos = default_open + 1;
            statements(p, default_close);
        }
        if (rooted_selected) heap_root_pop(p); else p->gc_defer_depth--;
        p->pos = close + 1;
        return;
    }
    if (is_word(p, "for")) {
        p->pos++;
        size_t header_open = p->pos;
        if (!accept_sym(p, "(")) { error_at(p, "expected '(' after for"); return; }
        int explicit_declaration = 0;
        if (is_word(p, "let") || is_word(p, "var")) { explicit_declaration = 1; p->pos++; }
        Token *name = current(p);
        if (name->kind != T_IDENT) { error_at(p, "expected loop variable after for"); return; }
        char *loop_name = copy_text(name->text, strlen(name->text));
        if (!loop_name) { error_at(p, "out of memory storing loop variable"); return; }
        p->pos++;
        if (!explicit_declaration && is_word(p, "in")) {
            p->pos++;
            Value iterable = expression(p, 0);
            if (!accept_sym(p, ")")) { free(loop_name); error_at(p, "expected ')' after for iterable"); return; }
            size_t open = p->pos;
            if (!is_sym(p, "{")) { free(loop_name); error_at(p, "expected '{' after for header"); return; }
            size_t close = matching_brace(p, open);
            if (close >= p->count) { free(loop_name); error_at(p, "unterminated for block"); return; }
            if (iterable.kind != V_LIST && iterable.kind != V_STR && iterable.kind != V_DICT) {
                free(loop_name); error_at(p, "'for' loop requires a list, string, or dictionary"); return;
            }
            size_t string_count = 0;
            if (iterable.kind == V_STR) {
                string_count = string_character_count(iterable.string);
                if (string_count == SIZE_MAX) { free(loop_name); error_at(p, "'for' loop string is not valid UTF-8"); return; }
            }
            int rooted_iterable = heap_root_push(p, iterable);
            if (!rooted_iterable) p->gc_defer_depth++;
            p->loop_depth++;
            size_t index = 0;
            for (;;) {
                if (p->failed || p->returning || p->loop_control) break;
                Value item = nil_value();
                if (iterable.kind == V_LIST) {
                    if (!iterable.list || index >= iterable.list->length) break;
                    item = iterable.list->items[index++];
                } else if (iterable.kind == V_DICT) {
                    if (!iterable.dict || index >= iterable.dict->length) break;
                    item = string_value(iterable.dict->items[index++].key);
                } else {
                    if (index >= string_count) break;
                    if (!string_character_at(iterable.string, (long long)index, &item)) {
                        error_at(p, "'for' loop could not decode UTF-8 string item"); break;
                    }
                    index++;
                }
                int existing = find_var(p, loop_name);
                if (!set_var(p, loop_name, item, existing < 0)) break;
                p->pos = open + 1;
                statements(p, close);
                if (p->loop_control == 1) { p->loop_control = 0; break; }
                if (p->loop_control == 2) p->loop_control = 0;
                if (!p->failed && !p->returning && p->call_depth == 0 &&
                    p->gc_defer_depth == 0 && heap_object_count >= HEAP_COLLECTION_THRESHOLD)
                    heap_collect(p);
            }
            p->loop_depth--;
            if (rooted_iterable) heap_root_pop(p); else p->gc_defer_depth--;
            p->pos = close + 1;
            free(loop_name);
            return;
        }

        if (!accept_sym(p, "=")) { free(loop_name); error_at(p, "expected 'in' or '=' after for loop variable"); return; }
        Value initial = expression(p, 0);
        if (!set_var(p, loop_name, initial, 1)) { free(loop_name); return; }
        if (current(p)->kind != T_NEWLINE) { free(loop_name); error_at(p, "expected ';' after for initializer"); return; }
        p->pos++;
        size_t condition_start = p->pos;
        Value condition = expression(p, 0);
        if (current(p)->kind != T_NEWLINE) { free(loop_name); error_at(p, "expected ';' after for condition"); return; }
        p->pos++;
        Token *increment_token = current(p);
        if (increment_token->kind != T_IDENT) { free(loop_name); error_at(p, "expected increment variable in for header"); return; }
        char *increment_name = copy_text(increment_token->text, strlen(increment_token->text));
        if (!increment_name) { free(loop_name); error_at(p, "out of memory storing for increment variable"); return; }
        p->pos++;
        if (!accept_sym(p, "=")) { free(loop_name); free(increment_name); error_at(p, "expected '=' in for increment"); return; }
        size_t increment_start = p->pos;
        size_t header_close = matching_parenthesis(p, header_open);
        if (header_close >= p->count || increment_start >= header_close) {
            free(loop_name); free(increment_name); error_at(p, "invalid for increment expression"); return;
        }
        p->pos = header_close + 1;
        size_t open = p->pos;
        if (!is_sym(p, "{")) { free(loop_name); free(increment_name); error_at(p, "expected '{' after for header"); return; }
        size_t close = matching_brace(p, open);
        if (close >= p->count) { free(loop_name); free(increment_name); error_at(p, "unterminated for block"); return; }
        int rooted_condition = heap_root_push(p, condition);
        if (!rooted_condition) p->gc_defer_depth++;
        p->loop_depth++;
        int first_condition = 1;
        while (!p->failed && !p->returning) {
            if (!first_condition) {
                p->pos = condition_start;
                condition = expression(p, 0);
                if (rooted_condition) heap_root_update(p, condition);
            }
            first_condition = 0;
            if (p->failed || !truthy(condition)) break;
            p->pos = open + 1;
            statements(p, close);
            if (p->loop_control == 1) { p->loop_control = 0; break; }
            if (p->loop_control == 2) p->loop_control = 0;
            if (p->failed || p->returning) break;
            p->pos = increment_start;
            Value increment = expression(p, 0);
            if (p->failed) break;
            if (p->pos != header_close) { error_at(p, "invalid for increment expression"); break; }
            if (!set_var(p, increment_name, increment, 0)) break;
            if (p->call_depth == 0 && p->gc_defer_depth == 0 &&
                heap_object_count >= HEAP_COLLECTION_THRESHOLD) heap_collect(p);
        }
        p->loop_depth--;
        if (rooted_condition) heap_root_pop(p); else p->gc_defer_depth--;
        p->pos = close + 1;
        free(loop_name);
        free(increment_name);
        return;
    }
    if (is_word(p, "if") || is_word(p, "while")) {
        int loop = is_word(p, "while"); p->pos++; size_t cond_start = p->pos;
        Value condition = expression(p, 0); size_t open = p->pos;
        if (!is_sym(p, "{")) { error_at(p, "expected '{' after condition"); return; }
        size_t close = matching_brace(p, open);
        if (close >= p->count) { error_at(p, "unterminated block"); return; }
        int rooted_condition = heap_root_push(p, condition);
        if (!rooted_condition) p->gc_defer_depth++;
        if (loop) {
            p->loop_depth++;
            while (!p->failed && !p->returning) {
                p->pos = cond_start; condition = expression(p, 0);
                if (rooted_condition) heap_root_update(p, condition);
                if (!truthy(condition)) break;
                p->pos = open + 1; statements(p, close);
                if (p->loop_control == 1) { p->loop_control = 0; break; }
                if (p->loop_control == 2) p->loop_control = 0;
                /* The loop body has returned, so its expression and call
                 * temporaries are gone. Root active enclosing conditions
                 * before reclaiming objects between iterations. */
                if (!p->failed && !p->returning && p->call_depth == 0 &&
                    p->gc_defer_depth == 0 &&
                    heap_object_count >= HEAP_COLLECTION_THRESHOLD)
                    heap_collect(p);
            }
            p->loop_depth--;
            p->pos = close + 1;
        } else {
            int branch_taken = truthy(condition);
            if (branch_taken) { p->pos = open + 1; statements(p, close); }
            size_t branch_separator = close + 1;
            p->pos = branch_separator;
            skip_lines(p);
            while (!p->failed && (is_word(p, "elif") || is_word(p, "else"))) {
                int is_elif = is_word(p, "elif");
                p->pos++;
                if (!is_elif && is_word(p, "if")) {
                    is_elif = 1;
                    p->pos++;
                }
                if (is_elif) {
                    size_t elif_condition_start = p->pos;
                    Value elif_condition = expression(p, 0);
                    size_t elif_open = p->pos;
                    if (!is_sym(p, "{")) { error_at(p, "expected '{' after elif condition"); break; }
                    size_t elif_close = matching_brace(p, elif_open);
                    if (elif_close >= p->count) { error_at(p, "unterminated elif block"); break; }
                    if (!branch_taken && truthy(elif_condition)) {
                        p->pos = elif_open + 1;
                        statements(p, elif_close);
                        branch_taken = 1;
                    }
                    branch_separator = elif_close + 1;
                    p->pos = branch_separator;
                    skip_lines(p);
                    (void)elif_condition_start;
                    continue;
                }
                if (!is_sym(p, "{")) { error_at(p, "expected '{' after else"); break; }
                size_t else_open = p->pos;
                size_t else_close = matching_brace(p, else_open);
                if (else_close >= p->count) { error_at(p, "unterminated else block"); break; }
                if (!branch_taken) {
                    p->pos = else_open + 1;
                    statements(p, else_close);
                }
                branch_separator = else_close + 1;
                p->pos = branch_separator;
                break;
            }
            if (!p->failed) p->pos = branch_separator;
        }
        if (rooted_condition) heap_root_pop(p); else p->gc_defer_depth--;
        return;
    }
    if (current(p)->kind == T_IDENT && p->pos + 1 < p->count && p->tokens[p->pos + 1].kind == T_SYM && !strcmp(p->tokens[p->pos + 1].text, "=")) {
        char *id = copy_text(current(p)->text, strlen(current(p)->text)); p->pos += 2;
        Value v = expression(p, 0); set_var(p, id, v, 0); free(id); return;
    }
    if (current(p)->kind == T_IDENT && p->pos + 1 < p->count &&
        p->tokens[p->pos + 1].kind == T_SYM && !strcmp(p->tokens[p->pos + 1].text, "(")) {
        (void)expression(p, 0);
        return;
    }
    error_at(p, "unsupported statement in native MVP");
}
static void statements(Parser *p, size_t stop) {
    int outermost = p->execution_depth++ == 0;
    while (!p->failed && !p->returning && !p->loop_control && p->pos < stop && current(p)->kind != T_END) {
        skip_lines(p); if (p->pos >= stop) break;
        statement(p);
        if (current(p)->kind != T_NEWLINE && p->pos < stop && !is_sym(p, "}")) {
            error_at(p, "expected end of statement");
            break;
        }
        skip_lines(p);
        /* Collect only after a complete outermost statement. At this point
         * expression temporaries have been committed to variables or dropped. */
        if (outermost && p->call_depth == 0 && p->gc_defer_depth == 0 &&
            heap_object_count >= HEAP_COLLECTION_THRESHOLD) heap_collect(p);
    }
    p->execution_depth--;
}
static char *read_file(const char *path) {
    FILE *f = fopen(path, "rb"); if (!f) return NULL;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return NULL; }
    long n = ftell(f); if (n < 0 || fseek(f, 0, SEEK_SET) != 0) { fclose(f); return NULL; }
    if ((uintmax_t)n >= (uintmax_t)SIZE_MAX) { fclose(f); return NULL; }
    char *data = (char *)malloc((size_t)n + 1); if (!data) { fclose(f); return NULL; }
    size_t got = fread(data, 1, (size_t)n, f); fclose(f); data[got] = '\0'; return data;
}
int main(int argc, char **argv) {
    if (argc != 2) { fprintf(stderr, "Usage: forever-native program.fr\n"); return 2; }
    char *source = read_file(argv[1]); if (!source) { fprintf(stderr, "Forever native: cannot read source file\n"); return 2; }
    TokenList list = {0};
    if (!tokenize(source, &list)) {
        fprintf(stderr, "Forever native: lexical error\n");
        free(source); runtime_memory_cleanup(); return 1;
    }
    Parser parser = {0};
    if (!getcwd(parser.root_dir, sizeof(parser.root_dir))) {
        fprintf(stderr, "Forever native: cannot determine project root\n");
        for (size_t i = 0; i < list.count; i++) free(list.items[i].text);
        free(list.items); free(source); runtime_memory_cleanup(); return 2;
    }
    if (!realpath(argv[1], parser.current_file) || !path_is_inside_root(parser.root_dir, parser.current_file)) {
        fprintf(stderr, "Forever native: entry file must be inside the project root\n");
        for (size_t i = 0; i < list.count; i++) free(list.items[i].text);
        free(list.items); free(source); runtime_memory_cleanup(); return 2;
    }
    parser.tokens = list.items;
    parser.count = list.count;
    statements(&parser, list.count - 1);
    if (parser.failed)
        fprintf(stderr, "Forever native error at line %d: %s\n",
                parser.error_line, parser.error_message[0] ? parser.error_message : "runtime error");
    for (size_t i = 0; i < list.count; i++) free(list.items[i].text);
    free(list.items); free(source);
    heap_destroy_all();
    runtime_memory_cleanup();
    return parser.failed ? 1 : 0;
}
