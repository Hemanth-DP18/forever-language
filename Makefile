CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
LDLIBS ?= -lm

.PHONY: native native-test clean
native:
	mkdir -p build
	$(CC) $(CFLAGS) native/forever.c $(LDLIBS) -o build/forever-native

native-test: native
	sh tests/native_smoke.sh ./build/forever-native

clean:
	rm -rf build
