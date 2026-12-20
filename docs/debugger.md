# Forever source debugger (v1.47)

## Start

```bash
forever debug program.fr
```

The debugger stops before the first source statement. Commands:

| Command | Action |
|---|---|
| `step` / `s` | Execute one statement and stop at the next executed statement. |
| `next` / `n` | Step over ordinary function calls. |
| `continue` / `c` | Run until a breakpoint. |
| `break LINE` / `b LINE` | Set a one-based source line breakpoint. |
| `clear LINE` / `cl LINE` | Remove a breakpoint. |
| `print NAME` / `p NAME` | Display one visible variable. |
| `locals` / `l` | Display visible variables. |
| `where` / `w` | Show current source line. |
| `help` / `h` | Show commands. |
| `quit` / `q` | Stop debugging. |

## Safety and limitations

The debugger does not evaluate arbitrary expressions. It only reads variable values and does not execute debugger commands as Forever code.

The CLI currently debugs the Python reference interpreter. Imported module internals, lazy generator stepping, host tool/FFI execution, native C11 runtime, bytecode VM and WASM output are not fully integrated. Call stacks, watches, conditional/exception breakpoints and persistent sessions remain future work.