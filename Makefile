CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
LDLIBS ?= -lm

.PHONY: native native-test native-ir-test clean
native:
	mkdir -p build
	$(CC) $(CFLAGS) native/forever.c $(LDLIBS) -o build/forever-native

native-test: native
	sh tests/native_smoke.sh ./build/forever-native

native-ir-test:
	mkdir -p build
	$(CC) $(CFLAGS) native/ir.c tests/native_ir_test.c -o build/native-ir-test
	./build/native-ir-test

clean:
	rm -rf build
