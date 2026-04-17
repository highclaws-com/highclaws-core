#!/bin/bash
set -e

PORT=${1:-8000}
API_URL="http://127.0.0.1:${PORT}"
CLI="node cli/search-cli.js --url $API_URL"

echo "=========================================="
echo "1. Triggering Indexing"
echo "=========================================="
$CLI index
echo ""

echo "Waiting for indexing to complete..."
sleep 1
while true; do
    STATUS=$($CLI status | jq -r '.is_indexing')
    if [ "$STATUS" == "false" ] || [ "$STATUS" == "null" ]; then
        echo "Indexing completed or not running."
        break
    fi
    echo "Still indexing..."
    sleep 2
done

echo ""
echo "=========================================="
echo "2. FTS Search for 'cats'"
echo "=========================================="
$CLI fts-search "cats" --limit 2

echo ""
echo "=========================================="
echo "3. Vector Search for 'dogs'"
echo "=========================================="
$CLI vec-search "dogs" --limit 2

echo ""
echo "=========================================="
echo "4. Hybrid Search for 'friends'"
echo "=========================================="
$CLI hybrid-search "friends" --limit 2

echo ""
echo "=========================================="
echo "5. Vector Search for 'loyal' (Semantic test)"
echo "=========================================="
$CLI vec-search "loyal" --limit 2

echo ""
echo "=========================================="
echo "6. FTS Search for 'cute'"
echo "=========================================="
$CLI fts-search "cute" --limit 2
