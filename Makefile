CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
LDLIBS ?= -lm

.PHONY: native native-test native-ir-test native-ir-v2-test clean
native:
	mkdir -p build
	$(CC) $(CFLAGS) native/forever.c $(LDLIBS) -o build/forever-native

native-test: native
	sh tests/native_smoke.sh ./build/forever-native

native-ir-test:
	mkdir -p build
	$(CC) $(CFLAGS) native/ir.c tests/native_ir_test.c -o build/native-ir-test
	./build/native-ir-test

native-ir-v2-test:
	mkdir -p build
	$(CC) $(CFLAGS) native/ir.c native/ir_v2.c native/ir_v2_source.c native/ir_v2_expression_env.c native/ir_v2_bool_expression_env.c native/ir_v2_typed_expression_env.c native/ir_v2_statements.c native/ir_v2_if_else.c native/ir_v2_merge.c native/ir_v2_multi_merge.c native/ir_v2_compiler_context.c tests/native_ir_v2_test.c -o build/native-ir-v2-test
	./build/native-ir-v2-test
	$(CC) $(CFLAGS) native/ir.c native/ir_v2.c native/ir_v2_source.c native/ir_v2_expression_env.c native/ir_v2_bool_expression_env.c native/ir_v2_typed_expression_env.c native/ir_v2_statements.c native/ir_v2_if_else.c native/ir_v2_merge.c native/ir_v2_multi_merge.c native/ir_v2_compiler_context.c tests/native_ir_v2_cfg_test.c -o build/native-ir-v2-cfg-test
	./build/native-ir-v2-cfg-test
	$(CC) $(CFLAGS) native/ir.c native/ir_v2.c native/ir_v2_source.c native/ir_v2_expression_env.c native/ir_v2_bool_expression_env.c native/ir_v2_typed_expression_env.c native/ir_v2_statements.c native/ir_v2_if_else.c native/ir_v2_merge.c native/ir_v2_multi_merge.c native/ir_v2_compiler_context.c tests/native_ir_v2_merge_test.c -o build/native-ir-v2-merge-test
	./build/native-ir-v2-merge-test
	$(CC) $(CFLAGS) native/ir.c native/ir_v2.c native/ir_v2_source.c native/ir_v2_expression_env.c native/ir_v2_bool_expression_env.c native/ir_v2_typed_expression_env.c native/ir_v2_statements.c native/ir_v2_if_else.c native/ir_v2_merge.c native/ir_v2_multi_merge.c native/ir_v2_compiler_context.c tests/native_ir_v2_multi_merge_test.c -o build/native-ir-v2-multi-merge-test
	./build/native-ir-v2-multi-merge-test
	$(CC) $(CFLAGS) native/ir_v2_compiler_context.c tests/native_ir_v2_compiler_context_test.c -o build/native-ir-v2-context-test
	./build/native-ir-v2-context-test

clean:
	rm -rf build
