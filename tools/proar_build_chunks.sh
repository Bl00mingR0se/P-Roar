#!/bin/sh
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Apache License 2.0 - Copyright (c) 2026 Bl00mingR0se
# tools/proar_build_chunks.sh - Incremental .pcache chunk verifier + ARM64 shard merger
# Usage: sh tools/proar_build_chunks.sh <out.bin> <manifest.pmanifest> <shard1.pcache> [shard2.pcache ...]
set -eu

if [ $# -lt 3 ]; then
  echo "Usage: $0 <out.bin> <manifest.pmanifest> <shard1.pcache> [shard2.pcache ...]" >&2
  exit 1
fi

OUT_BIN="$1"
MANIFEST="$2"
shift 2

echo "=== [1/2] Two-stage chunk cache check (proar_chunk verify) ==="
CACHE_HIT=0
if [ -s "$MANIFEST" ] && proar_chunk verify "$MANIFEST"; then
  CACHE_HIT=1
  echo "CACHE HIT: all shards valid"
else
  echo "CACHE MISS: rebuilding manifest..."
  proar_chunk manifest "$MANIFEST" "$@"
  proar_chunk verify "$MANIFEST"
fi

echo "=== [2/2] Merge .pcache shards (proar_pcache merge) ==="
if [ "$CACHE_HIT" -eq 1 ] && [ -s "$OUT_BIN" ]; then
  echo "UP TO DATE: $OUT_BIN skipped (unchanged shards)"
  exit 0
fi

proar_pcache merge "$OUT_BIN" "$@"
echo "BUILD OK: $OUT_BIN"
