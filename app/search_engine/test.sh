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

set -x

echo "=========================================="
echo "Searcing by file name"
echo "=========================================="
$CLI fts-search "doc1"
$CLI fts-search "南京长江大桥"
$CLI fts-search "貓狗朋友" --snippet-length 800
$CLI vec-search "loyal" --limit 2
$CLI hybrid-search "大桥" --limit 1
