# Gradual types and static checking (v1.40)

Forever retains dynamic execution by default. The optional `forever check program.fr` command analyzes known declarations without executing the program.

The implemented variable annotation syntax includes primitive and recursive collection types:

```fr
int count = 3
string title = "Forever"
list<list<int>> matrix = [[1, 2], [3, 4]]
dict<string,list<int>> groups = {"a": [1, 2]}
```

The checker currently inspects declarations, assignments, common operators, collection literals and indexing. Unannotated values, unknown function return types, object members and unsupported inference cases remain dynamic; they are not rejected merely because the checker cannot infer them.

## Planned function type extension

The accepted design for completing the 1.40 function-type scope is:

```fr
fn identity<T>(value: T) -> T {
    return value
}

fn first(values: list<int>) -> int {
    return values[0]
}

let answer = identity(42)
```

Here `T` is a function-local type parameter inferred from call arguments. Repeated uses of `T` must agree; recursive `list<T>` and `dict<K,V>` shapes are unified structurally. An unknown/dynamic input remains dynamic. Explicit type arguments, bounds, overloads, variance, higher-kinded types, and generic runtime specialization are out of scope.

**Important:** This syntax is a design contract, not implemented syntax in the current branch yet. The current parser still accepts only unannotated function parameter lists. Do not use the examples above as executable code until the implementation and tests land.

## Gradual compatibility

- Existing programs need no annotations and continue to execute with the normal interpreter.
- Static checking is opt-in and never executes the source.
- Existing runtime type checks remain in place; the static checker is an earlier diagnostic layer, not a replacement.
- Recursive `list<T>` and `dict<K,V>` variable annotations are checked structurally.
- Function parameter/return annotations and user-defined generic functions are still pending implementation; the accepted design is recorded in ADR-0012.
