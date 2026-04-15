#!/bin/bash
set -e

API_URL="http://127.0.0.1:8080"

echo "=========================================="
echo "1. Indexing test documents one by one"
echo "=========================================="

echo "Indexing README.md..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '[{
  "file_hash": "README.md",
  "text": "Welcome to the search engine project README. This project uses docker for containerization and wopi for document integrations.",
  "tags": ["readme", "doc", "test"]
}]'
echo ""

echo "Indexing docker_guide.md..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '[{
  "file_hash": "docker_guide.md",
  "text": "This is the docker guide. We use docker and swarm for orchestration. It is very scalable and easy to deploy.",
  "tags": ["docker", "devops", "markdown", "test"]
}]'
echo ""

echo "Indexing wopi_setup.md..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '[{
  "file_hash": "wopi_setup.md",
  "text": "WOPI setup instructions. The wopi protocol is heavily used for office document editing in our stack.",
  "tags": ["wopi", "office", "markdown"]
}]'
echo ""

echo "Indexing random_notes.txt..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '[{
  "file_hash": "random_notes.txt",
  "text": "Just some random notes about server maintenance, security, and general devops practices. Not related to docker.",
  "tags": ["notes", "personal", "devops"]
}]'
echo ""

echo ""
echo "=========================================="
echo "2. Searching for keyword 'docker' (no tag filter)"
echo "=========================================="
# Should match README.md, docker_guide.md, and random_notes.txt
curl -s "$API_URL/search?q=docker&limit=3" | jq .

echo ""
echo "=========================================="
echo "3. Searching for keyword 'docker' with tag 'markdown'"
echo "=========================================="
# Should ONLY match docker_guide.md
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=markdown" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "4. Searching for keyword 'docker' with multiple valid tags ('markdown', 'test')"
echo "=========================================="
# Should match docker_guide.md (has both tags)
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=markdown" --data-urlencode "tags=test" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "5. Searching for keyword 'docker' with one valid tag and one non-existent tag ('markdown', 'fake_tag')"
echo "=========================================="
# Because BOTH are required (AND logic), this should yield nothing
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=markdown" --data-urlencode "tags=fake_tag" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "6. Searching for keyword 'docker' with non-existent tag 'fake_tag'"
echo "=========================================="
# Should yield nothing
curl -s -G "$API_URL/search" --data-urlencode "q=docker" --data-urlencode "tags=fake_tag" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "7. Searching 'devops' with tag containing underscore 'devops_guide'"
echo "=========================================="
# Since we use STRING for the tags field (no tokenization/splitting), 'devops_guide' stays perfectly intact.
curl -s -G "$API_URL/search" --data-urlencode "q=devops" --data-urlencode "tags=devops_guide" --data-urlencode "limit=3" | jq .

echo ""
echo "=========================================="
echo "8. Searching 'docker' OR 'wopi' (space-separated, implicit OR)"
echo "=========================================="
# Should match README.md, docker_guide.md, wopi_setup.md, random_notes.txt
curl -s "$API_URL/search?q=docker%20wopi&limit=5" | jq .

echo ""
echo "=========================================="
echo "9. Searching 'docker' AND 'swarm' with longer snippet"
echo "=========================================="
# Should ONLY match docker_guide.md
# To require BOTH terms, use the 'AND' operator or the '+' modifier.
curl -s "$API_URL/search?q=docker%20AND%20swarm&limit=3&snippet_length=500" | jq .

echo ""
echo "=========================================="
echo "10. Retrieving documents (README.md)"
echo "=========================================="
curl -s -X POST "$API_URL/docs" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["README.md"]}' | jq .

echo ""
echo "=========================================="
echo "11. Deleting README.md"
echo "=========================================="
curl -s -X POST "$API_URL/delete" \
  -H "Content-Type: application/json" \
  -d '{"hashes": ["README.md"]}'
echo ""

echo ""
echo "=========================================="
echo "12. Searching again to verify deletion"
echo "=========================================="
# Should yield NO results for README
curl -s "$API_URL/search?q=README&limit=3" | jq .

echo ""
echo "=========================================="
echo "12. Testing Commit Delay (commit=false)"
echo "=========================================="
echo "Indexing 'delayed_doc.md' with commit=false..."
curl -s -X POST "$API_URL/index_docs?commit=false" -H "Content-Type: application/json" -d '[{
  "file_hash": "delayed_doc.md",
  "text": "This document is indexed but not committed yet. It should not appear in searches.",
  "tags": ["delay", "test"]
}]'
echo ""

echo "Searching for 'delayed' (should be empty)..."
curl -s "$API_URL/search?q=delayed" | jq .

echo "Triggering commit..."
curl -s -X POST "$API_URL/index_docs?commit=true" -H "Content-Type: application/json" -d '[]'
echo ""

echo "Searching for 'delayed' again (should match)..."
curl -s "$API_URL/search?q=delayed" | jq .
