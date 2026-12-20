#!/bin/sh
set -eu
binary="${1:-./build/forever-native}"
actual="$("$binary" examples/native_smoke.fr)"
expected='0
1
2
native runtime works
120
5
[4, 7, 9]
7
{"name": Forever, "version": 2}
Forever
true
[name, version]
dark
3
{"nested": {"ready": true}}
native file API works
true
written by Forever
dictionary
6
3
11
[0, 0, 0]
[3]
[2, 2]
[[1, 3], [2, 4]]
[[19, 22], [43, 50]]
{"slope": 2, "intercept": 1}
9'
if [ "$actual" != "$expected" ]; then
  printf 'native smoke output mismatch\nExpected:\n%s\nActual:\n%s\n' "$expected" "$actual" >&2
  exit 1
fi
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
printf 'print missing_name\n' > "$tmp"
if "$binary" "$tmp" >/dev/null 2>&1; then
  echo "native runtime accepted an undefined variable" >&2
  exit 1
fi
cat > "$tmp" <<'EOF'
fn add(a, b) {
  return a + b
}
print add(1)
EOF
if "$binary" "$tmp" >/dev/null 2>&1; then
  echo "native runtime accepted the wrong function argument count" >&2
  exit 1
fi
actual_import="$(./build/forever-native examples/native_import_smoke.fr)"
expected_import='module loaded
inner module loaded
nested import works'
if [ "$actual_import" != "$expected_import" ]; then
  printf 'native import output mismatch\nExpected:\n%s\nActual:\n%s\n' "$expected_import" "$actual_import" >&2
  exit 1
fi
actual_try="$(./build/forever-native examples/native_try_smoke.fr)"
expected_try='division by zero
normal path
function error caught'
if [ "$actual_try" != "$expected_try" ]; then
  printf 'native try/catch output mismatch\nExpected:\n%s\nActual:\n%s\n' "$expected_try" "$actual_try" >&2
  exit 1
fi
actual_csv="$(./build/forever-native examples/native_csv_smoke.fr)"
expected_csv='Ada, A
London
said "hello"
9
blue
2'
if [ "$actual_csv" != "$expected_csv" ]; then
  printf 'native CSV output mismatch\nExpected:\n%s\nActual:\n%s\n' "$expected_csv" "$actual_csv" >&2
  exit 1
fi
actual_metrics="$(./build/forever-native examples/native_metrics_smoke.fr)"
expected_metrics='1.66666666666667
0.666666666666667
0.5
0.5
0.5
0.5'
if [ "$actual_metrics" != "$expected_metrics" ]; then
  printf 'native metrics output mismatch\nExpected:\n%s\nActual:\n%s\n' "$expected_metrics" "$actual_metrics" >&2
  exit 1
fi
tmp_out="build/native-security-test.fr"
trap 'rm -f "$tmp_out"' EXIT
printf 'print file_exists("../outside.txt")\n' > "$tmp_out"
if ./build/forever-native "$tmp_out" >/dev/null 2>&1; then
  echo "native runtime allowed file access outside the project root" >&2
  exit 1
fi
# Reject malformed CSV input rather than silently accepting partial data.
invalid_csv="build/native-invalid.csv"
invalid_program="build/native-invalid.fr"
invalid_model="build/native-invalid-model.json"
trap 'rm -f "$tmp_out" "$invalid_csv" "$invalid_program" "$invalid_model"' EXIT
assert_csv_rejected() {
  printf '%b' "$1" > "$invalid_csv"
  printf 'print load_csv("build/native-invalid.csv")\n' > "$invalid_program"
  if "$binary" "$invalid_program" >/dev/null 2>&1; then
    echo "native runtime accepted malformed CSV input" >&2
    exit 1
  fi
}
assert_csv_rejected 'name,name\nAda,1\n'
assert_csv_rejected 'name,age\nAda\n'
assert_csv_rejected '"unterminated,field\n'
assert_csv_rejected '"Ada"x,1\n'
actual_json="$(./build/forever-native examples/native_json_smoke.fr)"
expected_json='{"name":"Forever","ready":true,"scores":[1,2.5,null],"message":"line\nquote\""}
false
12
{"items":[1,true,null],"ok":false}
{"unicode":"A🚀","values":[-250,0,0.001],"empty":[]}
{"name":"Forever","ready":true,"scores":[1,2.5,null],"message":"line\nquote\""}
1
0'
if [ "$actual_json" != "$expected_json" ]; then
  printf 'native JSON output mismatch\nExpected:\n%s\nActual:\n%s\n' "$expected_json" "$actual_json" >&2
  exit 1
fi
assert_json_rejected() {
  printf '%s\n' "$1" > "$invalid_program"
  if "$binary" "$invalid_program" >/dev/null 2>&1; then
    echo "native runtime accepted malformed JSON input" >&2
    exit 1
  fi
}
assert_json_rejected 'print json_parse("{")'
assert_json_rejected 'print json_parse("{\"x\":1,\"x\":2}")'
assert_json_rejected 'print json_parse("NaN")'
assert_json_rejected 'print json_parse("\\\"bad\\q\\\"")'
assert_json_rejected 'print json_parse("[1,]")'
printf 'let cyclic = dict()\ndict_set(cyclic, "self", cyclic)\nprint json_stringify(cyclic)\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime serialized a cyclic dictionary as JSON" >&2
  exit 1
fi
printf 'let cyclic = dict()\ndict_set(cyclic, "self", cyclic)\nsave_model("build/cyclic-model.json", cyclic)\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime saved a cyclic model as JSON" >&2
  exit 1
fi

assert_json_rejected 'print json_parse("\"\\uD800\"")'
deep_json=""
depth=0
while [ "$depth" -lt 65 ]; do
  deep_json="${deep_json}["
  depth=$((depth + 1))
done
deep_json="${deep_json}0"
depth=0
while [ "$depth" -lt 65 ]; do
  deep_json="${deep_json}]"
  depth=$((depth + 1))
done
printf 'print json_parse("%s")\n' "$deep_json" > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime accepted excessively nested JSON" >&2
  exit 1
fi

printf '{"duplicate":1,"duplicate":2}' > "$invalid_model"
printf 'print load_model("build/native-invalid-model.json")\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime accepted malformed model JSON" >&2
  exit 1
fi
printf '\377' > "$invalid_model"
printf 'print load_model("build/native-invalid-model.json")\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime accepted invalid UTF-8 model JSON" >&2
  exit 1
fi
printf '\342\202' > "$invalid_model"
printf 'print load_model("build/native-invalid-model.json")\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime accepted truncated UTF-8 model JSON" >&2
  exit 1
fi
printf 'save_model("../outside-model.json", {"value": 1})\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime allowed model writes outside the project root" >&2
  exit 1
fi
printf 'save_model("build/model.json")\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime accepted save_model with missing value" >&2
  exit 1
fi
printf 'load_model(12)\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime accepted a non-string model path" >&2
  exit 1
fi
printf '{"kind":"dense_nn","model_format_version":2}' > "$invalid_model"
printf 'load_model("build/native-invalid-model.json")\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime accepted a future neural model format version" >&2
  exit 1
fi
printf 'save_model("build/model.json", {"kind":"dense_nn","model_format_version":2})\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native runtime saved an unsupported neural model format version" >&2
  exit 1
fi
# Native inference for persisted dense neural-network models.
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[2,2,1],"hidden_activation":"relu","output_activation":"linear","weights":[[[1,0],[0,1]],[[2,3]]],"biases":[[0,0],[1]],"loss_history":[]}' > build/native-nn-model.json
printf 'let model = load_model("build/native-nn-model.json")\nprint nn_predict(model, [2, 4])\n' > "$invalid_program"
actual_nn="$("$binary" "$invalid_program")"
if [ "$actual_nn" != '[17]' ]; then
  printf 'native neural inference mismatch: expected [17], got %s\n' "$actual_nn" >&2
  exit 1
fi
printf 'let model = load_model("build/native-nn-model.json")\nprint nn_predict(model, [2])\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native neural inference accepted an input with the wrong width" >&2
  exit 1
fi
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[1,1,1],"hidden_activation":"unknown","weights":[[[1]],[[1]]],"biases":[[0],[0]]}' > build/native-nn-model.json
printf 'let model = load_model("build/native-nn-model.json")\nprint nn_predict(model, [1])\n' > "$invalid_program"
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native neural inference accepted an unsupported activation" >&2
  exit 1
fi
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[2,2,1],"hidden_activation":"relu","output_activation":"linear","weights":[[[1,0],[0,1]],[[2,3]]],"biases":[[0,0],[1]],"loss_history":[]}' > build/native-nn-model.json
printf 'let model = load_model("build/native-nn-model.json")\nprint nn_predict_many(model, [[2, 4], [1, 1]])\n' > "$invalid_program"
actual_batch="$("$binary" "$invalid_program")"
if [ "$actual_batch" != '[[17], [6]]' ]; then
  printf 'native batch inference mismatch: expected [[17], [6]], got %s\n' "$actual_batch" >&2
  exit 1
fi
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[1,1,2],"hidden_activation":"tanh","output_activation":"softmax","weights":[[[0.5]],[[1],[-1]]],"biases":[[0],[0,0]],"loss_history":[]}' > build/native-nn-model.json
printf 'let model = load_model("build/native-nn-model.json")\nprint nn_classify(model, [1])\nprint nn_classify_many(model, [[1], [-1]])\n' > "$invalid_program"
actual_classes="$("$binary" "$invalid_program")"
expected_classes='0
[0, 1]'
if [ "$actual_classes" != "$expected_classes" ]; then
  printf 'native classifier output mismatch: expected %s, got %s\n' "$expected_classes" "$actual_classes" >&2
  exit 1
fi
# Verify native softmax probabilities, not only the winning class index.
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[1,1,2],"hidden_activation":"tanh","output_activation":"softmax","weights":[[[0]],[[0],[0]]],"biases":[[0],[0,0]]}' > build/native-nn-model.json
cat > "$invalid_program" <<'EOF'
let model = load_model("build/native-nn-model.json")
let probabilities = nn_predict(model, [3])
print probabilities
print probabilities[0] + probabilities[1]
print nn_classify(model, [3])
print nn_classify_many(model, [[3], [-3]])
EOF
actual_softmax="$("$binary" "$invalid_program")"
expected_softmax='[0.5, 0.5]
1
0
[0, 0]'
if [ "$actual_softmax" != "$expected_softmax" ]; then
  printf 'native softmax probability mismatch: expected %s, got %s\n' "$expected_softmax" "$actual_softmax" >&2
  exit 1
fi
# Legacy version-0 models remain readable by the native inference runtime.
printf '%s' '{"kind":"dense_nn","architecture":[1,1,1],"hidden_activation":"sigmoid","weights":[[[0.5]],[[1]]],"biases":[[0],[0]]}' > build/native-nn-model.json
printf 'let model = load_model("build/native-nn-model.json")\nprint nn_predict(model, [0])\n' > "$invalid_program"
actual_legacy="$("$binary" "$invalid_program")"
if [ "$actual_legacy" != '[0.5]' ]; then
  printf 'native legacy model mismatch: expected [0.5], got %s\n' "$actual_legacy" >&2
  exit 1
fi
# Native evaluation reports regression metrics over a batch.
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[2,2,1],"hidden_activation":"relu","output_activation":"linear","weights":[[[1,0],[0,1]],[[2,3]]],"biases":[[0,0],[1]]}' > build/native-nn-model.json
cat > "$invalid_program" <<'EOF'
let model = load_model("build/native-nn-model.json")
print nn_evaluate(model, [[2, 4], [1, 1]], [[15], [4]])
EOF
actual_evaluation="$("$binary" "$invalid_program")"
expected_evaluation='{"samples": 2, "outputs": 1, "mse": 4, "mae": 2, "rmse": 2}'
if [ "$actual_evaluation" != "$expected_evaluation" ]; then
  printf 'native neural evaluation mismatch: expected %s, got %s\n' "$expected_evaluation" "$actual_evaluation" >&2
  exit 1
fi
cat > "$invalid_program" <<'EOF'
let model = load_model("build/native-nn-model.json")
print nn_evaluate(model, [[2, 4]], [[1, 2]])
EOF
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native neural evaluation accepted targets with the wrong output width" >&2
  exit 1
fi
# Native classification evaluation reports confusion and per-class metrics.
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[1,1,2],"hidden_activation":"tanh","output_activation":"softmax","weights":[[[0]],[[0],[0]]],"biases":[[0],[2,0]]}' > build/native-nn-model.json
cat > "$invalid_program" <<'EOF'
let model = load_model("build/native-nn-model.json")
let metrics = nn_classification_evaluate(model, [[1], [-1]], [[1, 0], [0, 1]])
print metrics["accuracy"]
print metrics["confusion_matrix"]
print metrics["macro_f1"]
EOF
actual_classification="$( "$binary" "$invalid_program" )"
expected_classification='0.5
[[1, 0], [1, 0]]
0.333333333333333'
if [ "$actual_classification" != "$expected_classification" ]; then
  printf 'native classification evaluation mismatch: expected %s, got %s\\n' "$expected_classification" "$actual_classification" >&2
  exit 1
fi
cat > "$invalid_program" <<'EOF'
let model = load_model("build/native-nn-model.json")
print nn_classification_evaluate(model, [[1]], [[1, 1]])
EOF
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native classification evaluation accepted invalid target dimensions" >&2
  exit 1
fi
# Native gradient-descent training returns a new model and reduces regression error.
printf '%s' '{"kind":"dense_nn","model_format_version":1,"architecture":[1,1,1],"hidden_activation":"tanh","output_activation":"linear","weights":[[[1]],[[1]]],"biases":[[0],[0]],"loss_history":[]}' > build/native-nn-model.json
cat > "$invalid_program" <<'EOF'
let model = load_model("build/native-nn-model.json")
let features = [[1], [2]]
let targets = [[2], [4]]
let trained = nn_train(model, features, targets, 10, 0.05)
let before = nn_evaluate(model, features, targets)
let after = nn_evaluate(trained, features, targets)
print before["mse"] > 0
print after["mse"] < before["mse"]
print trained["loss_history"][0] == before["mse"]
print nn_evaluate(model, features, targets)["mse"] == before["mse"]
EOF
actual_training="$( "$binary" "$invalid_program" )"
expected_training='true
true
true
true'
if [ "$actual_training" != "$expected_training" ]; then
  printf 'native neural training mismatch: expected %s, got %s\\n' "$expected_training" "$actual_training" >&2
  exit 1
fi
cat > "$invalid_program" <<'EOF'
let model = load_model("build/native-nn-model.json")
print nn_train(model, [[1]], [[2]], 0, 0.05)
EOF
if "$binary" "$invalid_program" >/dev/null 2>&1; then
  echo "native neural training accepted zero epochs" >&2
  exit 1
fi
rm -f build/native-nn-model.json
actual_multiline="$("$binary" examples/native_ir_multiline.fr)"
if [ "$actual_multiline" != '11' ]; then
  printf 'native multiline source example mismatch: expected 11, got %s\\n' "$actual_multiline" >&2
  exit 1
fi
echo "native runtime smoke tests passed"
