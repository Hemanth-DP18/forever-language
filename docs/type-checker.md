# Gradual types and static checking (v1.40)

Forever retains dynamic execution by default. The optional `forever check program.fr` command analyzes known declarations without executing the program.

## Variable annotations

Primitive and recursive collection annotations are supported:

```fr
int count = 3
string title = "Forever"
list<list<int>> matrix = [[1, 2], [3, 4]]
dict<string,list<int>> groups = {"a": [1, 2]}
```

## Function annotations

Function parameters use `name: Type`; return annotations use `-> Type`:

```fr
fn add(left: int, right: int) -> int {
    return left + right
}
let total = add(2, 3)
```

The checker validates known call argument types, argument count, and explicit return expressions. Functions without annotations remain gradual and dynamically typed.

## Inferred generic functions

A function may declare local type parameters after its name. The checker infers them from call arguments and substitutes the inferred types into the return type:

```fr
fn identity<T>(value: T) -> T {
    return value
}

fn first<T>(values: list<T>) -> T {
    return values[0]
}

int answer = identity(42)
string first_name = first(["Ada", "Grace"])
```

Repeated occurrences of one type parameter must infer compatible types. Recursive collection shapes such as `list<T>` and `dict<string,T>` are unified structurally. Forward references and recursive function calls use the predeclared signatures. Dynamic/unknown arguments remain dynamic rather than being guessed.

## Runtime and compatibility

- Existing `fn name(parameters) { ... }` syntax remains valid.
- Parameter and return annotations are static-only. The tree-walking interpreter ignores type metadata and preserves runtime behavior.
- Static checking is opt-in and never executes the source.
- The checker currently checks explicit return expressions; it does not prove that every control-flow path returns a value.
- Explicit type arguments at call sites, bounds, overloads, variance, higher-kinded types, generic runtime specialization, and typed class methods/interfaces are not implemented.
- Object members and unsupported inference cases remain dynamic rather than being reported as fully checked.

The Python checker is not yet a native C11 type checker. No Python/native static-checking parity is claimed.
