CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
LDLIBS ?= -lm

.PHONY: native native-test native-sanitize-test clean
native:
	mkdir -p build
	$(CC) $(CFLAGS) native/forever.c $(LDLIBS) -o build/forever-native

native-test: native
	sh tests/native_smoke.sh ./build/forever-native

clean:
	rm -rf build

native-sanitize-test:
	mkdir -p build
	$(CC) -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer native/forever.c $(LDLIBS) -fsanitize=address,undefined -o build/forever-native-sanitize
	ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 sh tests/native_smoke.sh ./build/forever-native-sanitize
	ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 python tests/native_conformance.py ./build/forever-native-sanitize
