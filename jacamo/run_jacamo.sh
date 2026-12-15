#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
JACAMO_BIN="$ROOT_DIR/.jacamo_runtime/bin/jacamo"

if [[ ! -f "$JACAMO_BIN" ]]; then
  echo "Downloading JaCaMo 1.3.1 runtime..."
  mkdir -p "$ROOT_DIR/.jacamo_runtime"
  curl -L -sS "https://github.com/jacamo-lang/jacamo/releases/download/v1.3.1/jacamo-bin-1.3.1.zip" -o "$ROOT_DIR/.jacamo_runtime/jacamo-bin-1.3.1.zip"
  unzip -q -o "$ROOT_DIR/.jacamo_runtime/jacamo-bin-1.3.1.zip" -d "$ROOT_DIR/.jacamo_runtime"
  chmod +x "$JACAMO_BIN"
fi

echo "[1/2] Compiling CArtAgO Java Artifacts & Jason Internal Actions..."
mkdir -p "$ROOT_DIR/jacamo/build/classes"
javac -encoding UTF-8 -proc:none -cp "$JACAMO_BIN" -d "$ROOT_DIR/jacamo/build/classes" \
  "$ROOT_DIR/jacamo/src/env/orchestra/env/"*.java \
  "$ROOT_DIR/jacamo/src/env/orchestra/"*.java

echo "[2/2] Starting JaCaMo 1.3.1 JVM (Jason + CArtAgO + Moise+)..."
cd "$ROOT_DIR/jacamo"
exec java -Djava.awt.headless=true -cp "$ROOT_DIR/jacamo/build/classes:$JACAMO_BIN" jacamo.infra.JaCaMoLauncher orchestra.jcm --log-conf logging.properties
