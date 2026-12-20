# Permission-gated C FFI (v1.43)

## Design

Forever does not let source code load arbitrary shared libraries or search for arbitrary native symbols. The host application registers a fixed set of logical libraries and functions before execution.

FFI is disabled by default. The host must explicitly enable the capability and provide the registry. A Forever program cannot enable it, add registry entries or raise its call budget.

## Source API

```fr
let result = ffi_call("math_ext", "add_i64", [20, 22])
print result
```

The source names only a registered logical library and symbol. It does not provide a filesystem path, memory address or raw function pointer.

## Host registry contract

Each registered symbol declares:

- argument types and exact arity;
- return type;
- a capability label for host policy and audit;
- the host callable implementation.

Initial ABI types are `i64`, `f64`, `bool`, `string` and `void`. Integer ranges, finite floats, exact Booleans and valid UTF-8 strings are checked on both sides of the call. No implicit conversions occur.

## Security constraints

- FFI disabled unless the embedding host opts in.
- No `dlopen`, arbitrary symbol lookup, path-based library loading or native install/build hooks.
- No raw pointers, callbacks, structs, unions, variadic calls or function pointers.
- Per-host call budget shared by all module namespaces.
- Audit entries record library, symbol and capability label; argument values are not recorded.
- Host exceptions are converted to Forever runtime errors.
- The C11 implementation must use an explicit host function table; Python support does not imply native support.

## Completion gates

Tests must cover default denial, unregistered library/symbol, wrong arity, invalid argument/return types, integer overflow, non-finite floats, malformed Unicode, host failure, call budget exhaustion, audit records and shared limits across module namespaces.

Out of scope: arbitrary dynamic loading, pointer ownership, memory mapping, callbacks, async FFI, struct layout, C++ ABI, native build plugins and remote library retrieval.

## Implemented v1.43 subset

The Python reference runtime now accepts a host-provided `ffi_registry` and explicit `ffi_enabled=True` through `Interpreter`, `run_source` and `ForeverSession`. Source calls the registered function with `ffi_call(library, symbol, arguments)`.

- FFI is disabled by default.
- Registry entries are logical names and callable host functions with exact argument/return signatures and a capability label.
- `i64`, `f64`, `bool`, `string` and `void` are validated on the boundary.
- Call count and audit log are shared across isolated module interpreters.
- Audit records include library, symbol and capability, never argument values.
- No shared library is loaded and no native symbol is discovered by Forever source.

Native C11 FFI registration and bytecode compiler support are not implemented. This milestone's FFI is Python-host integration only.
