# Pattern matching, destructuring and generators (v1.41)

This document defines the v1.41 additions. The initial list-destructuring declaration is implemented in the Python reference parser/runtime and covered by tests. Structural match patterns and lazy generators below remain design targets until their parser, runtime, tests and examples land.

## Structural match patterns

The existing literal form remains valid:

```fr
match status {
    case "ready" { print "Ready" }
    case 404 { print "Not found" }
    default { print "Unknown" }
}
```

Add wildcard, binding and fixed-length list patterns:

```fr
match value {
    case 0 { print "zero" }
    case _ { print "non-zero" }
}

match pair {
    case [0, second] { print second }
    case [first, second] { print first + second }
}
```

- A bare identifier binds the corresponding value inside that case body.
- `_` matches without binding.
- Primitive literals retain the current match equality rules.
- List patterns recursively match lists of exactly the same length.
- Bindings are local to the case body; duplicate names within one pattern are errors.
- First matching case wins. There is no fallthrough.

Or-patterns, guards, rest patterns, dictionary patterns and object patterns are deferred.

## List destructuring

<text>Implemented slice: fixed-length list binding through `let [name, name] = expression`.</text>

```fr
let [first, second] = [10, 20]
print first
print second
```

The right-hand expression is evaluated once. It must be a list of exactly the requested length. A mismatch raises a runtime error and must not partially create bindings. Existing scalar declarations remain unchanged.

## Lazy generators

```fr
fn countdown(start: int) {
    let current = start
    while current > 0 {
        yield current
        current = current - 1
    }
}

let values = countdown(3)
for (value in values) {
    print value
}
```

A call to a generator function creates a lazy iterator. Its body starts on first iteration, and each resume continues until the next `yield`. A yielded `null` is distinct from exhaustion. `next(iterator)` uses an explicit result representation so callers can distinguish a value from completion. Existing foreach syntax consumes lists, strings, dictionaries and generators.

## Compatibility and implementation gates

1. Keep existing literal match, scalar let, function and foreach behavior unchanged.
2. Add parser and negative-diagnostic tests before enabling each syntax form.
3. Verify destructuring is atomic on length/type mismatch.
4. Verify generator laziness, repeated resume, yielded null, exhaustion, nested loops, break/continue and exceptions.
5. Run the full Python suite and existing native/conformance/sanitizer gates.
6. Do not claim native generator or structural-pattern support until the C11 runtime implements and passes the same shared cases.

This milestone does not introduce tuple values, user-defined iterator protocols, async generators, generator delegation, or generator serialization.
