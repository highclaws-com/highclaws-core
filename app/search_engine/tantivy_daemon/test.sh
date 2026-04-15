#!/bin/bash

# Ensure we exit on error
set -e

API_URL="http://127.0.0.1:8080"

# Move to the project root to find .md files easily
cd "$(dirname "$0")/../../.."

echo "=========================================="
echo "1. Indexing .md files from root directory"
echo "=========================================="

for file in *.md; do
  if [ -f "$file" ]; then
    echo "Indexing $file..."
    # Safely build the JSON payload using jq to handle special characters in text
    jq -n --arg file_hash "$file" --rawfile text "$file" '{file_hash: $file_hash, text: $text}' \
      | curl -s -X POST "$API_URL/index" -H "Content-Type: application/json" -d @-
    echo ""
  fi
done

echo ""
echo "=========================================="
echo "2. Searching for keyword 'Docker'"
echo "=========================================="
curl -s "$API_URL/search?q=Docker&limit=3" | jq .

echo ""
echo "=========================================="
echo "3. Retrieving documents (README.md)"
echo "=========================================="
curl -s -X POST "$API_URL/docs" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["README.md"]}' | jq .

echo ""
echo "=========================================="
echo "4. Deleting a document (RootlessDocker.md)"
echo "=========================================="
echo "Deleting RootlessDocker.md..."
curl -s -X POST "$API_URL/delete" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["RootlessDocker.md"]}'
echo ""

echo ""
echo "=========================================="
echo "5. Searching again to verify deletion (query 'RootlessDocker')"
echo "=========================================="
curl -s "$API_URL/search?q=RootlessDocker&limit=3" | jq .

echo ""
echo "Done!"
