# Gradual types and static checking (v1.40)

Forever retains dynamic execution by default. The optional checker analyzes the existing annotation syntax for primitive and recursive collection types:

```fr
int count = 3
string title = "Forever"
list<list<int>> matrix = [[1, 2], [3, 4]]
dict<string,list<int>> groups = {"a": [1, 2]}
```

Run `forever check program.fr` to parse and statically inspect declarations, assignments, common operators, collection literals and indexing. The checker reports known incompatibilities before execution. Unannotated values, unknown function return types, object members and other unsupported inference cases remain `any`/dynamic; they are not rejected merely because the checker cannot infer them.

## Gradual compatibility

- Existing programs need no annotations and continue to execute with the normal interpreter.
- Static checking is opt-in and never executes the source.
- Existing runtime type checks remain in place; the static checker is an earlier diagnostic layer, not a replacement.
- Recursive `list<T>` and `dict<K,V>` annotations are checked structurally.
- Function parameter/return annotations and user-defined generic functions are not yet part of the grammar; they remain future work rather than implied support.
