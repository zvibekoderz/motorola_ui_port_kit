#!/usr/bin/env bash
# Patch only classes.dex; all other DEX files and APK resources remain unchanged.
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

rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR"
unzip -p "$INPUT_APK" classes.dex > "$WORK_DIR/classes-original.dex"
java -jar "$BAKSMALI_JAR" d "$WORK_DIR/classes-original.dex" -o "$WORK_DIR/smali"
python3 "$ROOT/scripts/patch_launcher_smali.py" "$WORK_DIR" --report "$REPORT"
java -jar "$SMALI_JAR" a "$WORK_DIR/smali" -o "$WORK_DIR/classes-patched.dex"
python3 "$ROOT/scripts/replace_apk_classes_dex.py" \
  "$INPUT_APK" "$WORK_DIR/classes-patched.dex" "$OUTPUT_APK"
unzip -tq "$OUTPUT_APK" >/dev/null
