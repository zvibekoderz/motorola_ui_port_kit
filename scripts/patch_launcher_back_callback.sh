#!/usr/bin/env bash
# Patch launcher compatibility code in every present classes*.dex entry.
set -euo pipefail

if [[ $# -ne 4 ]]; then
  echo "Usage: $0 input.apk output.apk work-dir report.json" >&2
  exit 2
fi

INPUT_APK=$1
OUTPUT_APK=$2
WORK_DIR=$3
REPORT=$4
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

: "${BAKSMALI_JAR:?Set BAKSMALI_JAR}"
: "${SMALI_JAR:?Set SMALI_JAR}"
for tool in "$BAKSMALI_JAR" "$SMALI_JAR"; do
  [[ -s "$tool" ]] || { echo "Missing smali tool: $tool" >&2; exit 2; }
done
for command in unzip java python3; do
  command -v "$command" >/dev/null
 done

rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR"
entries=()
if unzip -Z1 "$INPUT_APK" | grep -Fx 'classes.dex' >/dev/null; then
  entries+=(classes.dex)
fi
if unzip -Z1 "$INPUT_APK" | grep -Fx 'classes2.dex' >/dev/null; then
  entries+=(classes2.dex)
fi
if [[ ${#entries[@]} -eq 0 ]]; then
  echo "APK has no classes.dex or classes2.dex" >&2
  exit 2
fi

for entry in "${entries[@]}"; do
  if [[ "$entry" == "classes.dex" ]]; then
    smali_dir=smali
  else
    smali_dir="smali_classes${entry#classes}"
    smali_dir="${smali_dir%.dex}"
  fi
  unzip -p "$INPUT_APK" "$entry" > "$WORK_DIR/$entry"
  java -jar "$BAKSMALI_JAR" d "$WORK_DIR/$entry" -o "$WORK_DIR/$smali_dir"
done

python3 "$ROOT/scripts/patch_launcher_smali.py" "$WORK_DIR" --report "$REPORT"

current="$INPUT_APK"
for entry in "${entries[@]}"; do
  if [[ "$entry" == "classes.dex" ]]; then
    smali_dir=smali
  else
    smali_dir="smali_classes${entry#classes}"
    smali_dir="${smali_dir%.dex}"
  fi
  java -jar "$SMALI_JAR" a "$WORK_DIR/$smali_dir" -o "$WORK_DIR/$entry-patched"
  next="$WORK_DIR/$entry-patched.apk"
  python3 "$ROOT/scripts/replace_apk_classes_dex.py" \
    --entry "$entry" "$current" "$WORK_DIR/$entry-patched" "$next"
  current="$next"
done

cp "$current" "$OUTPUT_APK"
unzip -tq "$OUTPUT_APK" >/dev/null
