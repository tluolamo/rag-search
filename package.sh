#!/usr/bin/env bash
set -euo pipefail

# Exclusion patterns (regex)
EXCLUDE_PATTERNS=(
    "docs/presentation.md"
    "^\.github/"
    "^package\.sh$"
    "^\.amazonq/"
    "^scripts/prompts/"
    "^.docker-nokeychain/"
)

ZIP_FILE="rag-search-source.zip"

# Remove existing zip file
[ -f "$ZIP_FILE" ] && rm "$ZIP_FILE"

# Build grep command with all exclusions
GREP_CMD="cat"
for pattern in "${EXCLUDE_PATTERNS[@]}"; do
    GREP_CMD="$GREP_CMD | grep -v '$pattern'"
done

# Create zip
eval "git ls-files | $GREP_CMD | zip -@ $ZIP_FILE"
echo "Created $ZIP_FILE"
