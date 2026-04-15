#!/bin/bash
set -e

API_URL="http://127.0.0.1:8080"

echo "=========================================="
echo "1. Indexing .md files from project root"
echo "=========================================="

for file in *.md; do
  if [ -f "$file" ]; then
    echo "Indexing $file..."
    jq -n --arg file_hash "$file" --rawfile text "$file" '{file_hash: $file_hash, text: $text}' \
      | curl -s -X POST "$API_URL/index" -H "Content-Type: application/json" -d @-
    echo ""
  fi
done

echo ""
echo "=========================================="
echo "2. Searching for keyword 'docker'"
echo "=========================================="
curl -s "$API_URL/search?q=docker&limit=3" | jq .

echo ""
echo "=========================================="
echo "3. Searching 'docker' OR 'WOPI' (space-separated, implicit OR)"
echo "=========================================="
curl -s "$API_URL/search?q=docker%20WOPI&limit=5" | jq .

echo ""
echo "=========================================="
echo "4. Searching 'docker' AND 'swarm' with longer snippet"
echo "=========================================="
# To require BOTH terms, use the 'AND' operator or the '+' modifier.
curl -s "$API_URL/search?q=docker%20AND%20swarm&limit=3&snippet_length=500" | jq .

echo ""
echo "=========================================="
echo "5. Retrieving documents (README.md)"
echo "=========================================="
curl -s -X POST "$API_URL/docs" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["README.md"]}' | jq .

echo ""
echo "=========================================="
echo "6. Deleting README.md"
echo "=========================================="
curl -s -X POST "$API_URL/delete" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["README.md"]}'
echo ""

echo ""
echo "=========================================="
echo "7. Searching again to verify deletion"
echo "=========================================="
curl -s "$API_URL/search?q=README&limit=3" | jq .
