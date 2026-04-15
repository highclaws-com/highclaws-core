#!/bin/bash
set -e

API_URL="http://127.0.0.1:8080"

echo "=========================================="
echo "1. Indexing .md files from project root"
echo "=========================================="

for file in *.md; do
  if [ -f "$file" ]; then
    echo "Indexing $file..."
    jq -n --arg file_hash "$file" --arg tag "markdown" --arg tag2 "test" --rawfile text "$file" '{file_hash: $file_hash, text: $text, tags: [$tag, "doc", $tag2]}' \
      | curl -s -X POST "$API_URL/index" -H "Content-Type: application/json" -d @-
    echo ""
  fi
done

echo ""
echo "=========================================="
echo "2. Searching for keyword 'docker' (no tag filter)"
echo "=========================================="
curl -s "$API_URL/search?q=docker&limit=3" | jq .

echo ""
echo "=========================================="
echo "3. Searching for keyword 'docker' with tag 'markdown'"
echo "=========================================="
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=markdown" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "4. Searching for keyword 'docker' with multiple valid tags ('markdown', 'test')"
echo "=========================================="
# Using multiple parameters of the same name maps to a Vec in axum
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=markdown" --data-urlencode "tags=test" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "5. Searching for keyword 'docker' with one valid tag and one non-existent tag ('markdown', 'fake_tag')"
echo "=========================================="
# Because BOTH are required in our implementation (AND), this should yield nothing
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=markdown" --data-urlencode "tags=fake_tag" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "6. Searching for keyword 'docker' with non-existent tag 'fake_tag'"
echo "=========================================="
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=fake_tag" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "7. Searching 'docker' OR 'wopi' (space-separated, implicit OR)"
echo "=========================================="
curl -s "$API_URL/search?q=docker%20wopi&limit=5" | jq .

echo ""
echo "=========================================="
echo "8. Searching 'docker' AND 'swarm' with longer snippet"
echo "=========================================="
# To require BOTH terms, use the 'AND' operator or the '+' modifier.
curl -s "$API_URL/search?q=docker%20AND%20swarm&limit=3&snippet_length=500" | jq .

echo ""
echo "=========================================="
echo "9. Retrieving documents (README.md)"
echo "=========================================="
curl -s -X POST "$API_URL/docs" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["README.md"]}' | jq .

echo ""
echo "=========================================="
echo "10. Deleting README.md"
echo "=========================================="
curl -s -X POST "$API_URL/delete" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["README.md"]}'
echo ""

echo ""
echo "=========================================="
echo "11. Searching again to verify deletion"
echo "=========================================="
curl -s "$API_URL/search?q=README&limit=3" | jq .
