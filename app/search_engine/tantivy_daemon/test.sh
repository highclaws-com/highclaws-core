#!/bin/bash
set -e

PORT=${1:-8080}
API_URL="http://127.0.0.1:${PORT}"

echo "=========================================="
echo "1. Indexing test documents one by one"
echo "=========================================="

echo "Indexing README.md..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '{
  "docs": [{
    "file_hash": "README.md",
    "text": "Welcome to the search engine project README. This project uses docker for containerization and wopi for document integrations.",
    "tags": ["readme", "doc", "test"]
  }]
}'
echo ""

echo "Indexing docker_guide.md..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '{
  "docs": [{
    "file_hash": "docker_guide.md",
    "text": "This is the docker guide. We use docker and swarm for orchestration. It is very scalable and easy to deploy.",
    "tags": ["docker", "devops", "markdown", "test"]
  }]
}'
echo ""

echo "Indexing wopi_setup.md..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '{
  "docs": [{
    "file_hash": "wopi_setup.md",
    "text": "WOPI setup instructions. The wopi protocol is heavily used for office document editing in our stack.",
    "tags": ["wopi", "office", "markdown"]
  }]
}'
echo ""

echo "Indexing random_notes.txt..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '{
  "docs": [{
    "file_hash": "random_notes.txt",
    "text": "Just some random notes about server maintenance, security, and general devops practices. Not related to docker.",
    "tags": ["notes", "personal", "devops"]
  }]
}'
echo ""

echo ""
echo "=========================================="
echo "2. Searching for keyword 'docker' (no tag filter)"
echo "=========================================="
# Should match README.md, docker_guide.md, and random_notes.txt
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "docker", "limit": 3}' | jq .

echo ""
echo "=========================================="
echo "3. Searching for keyword 'docker' with tag 'markdown'"
echo "=========================================="
# Should ONLY match docker_guide.md
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "docker", "tags": ["markdown"], "limit": 3}' | jq .

echo ""
echo "=========================================="
echo "4. Searching for keyword 'docker' with multiple valid tags ('markdown', 'test')"
echo "=========================================="
# Should match docker_guide.md (has both tags)
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "docker", "tags": ["markdown", "test"], "limit": 3}' | jq .

echo ""
echo "=========================================="
echo "5. Searching for keyword 'docker' with one valid tag and one non-existent tag ('markdown', 'fake_tag')"
echo "=========================================="
# Because BOTH are required (AND logic), this should yield nothing
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "docker", "tags": ["markdown", "fake_tag"], "limit": 3}' | jq .

echo ""
echo "=========================================="
echo "6. Searching for keyword 'docker' with non-existent tag 'fake_tag'"
echo "=========================================="
# Should yield nothing
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "docker", "tags": ["fake_tag"], "limit": 3}' | jq .

echo ""
echo "=========================================="
echo "7. Searching 'devops' with tag containing underscore 'devops_guide'"
echo "=========================================="
# Since we use STRING for the tags field (no tokenization/splitting), 'devops_guide' stays perfectly intact.
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "devops", "tags": ["devops_guide"], "limit": 3}' | jq .

echo ""
echo "=========================================="
echo "8. Searching 'docker' OR 'wopi' (space-separated, implicit OR)"
echo "=========================================="
# Should match README.md, docker_guide.md, wopi_setup.md, random_notes.txt
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "docker wopi", "limit": 5}' | jq .

echo ""
echo "=========================================="
echo "9. Searching 'docker' AND 'swarm' with longer snippet"
echo "=========================================="
# Should ONLY match docker_guide.md
# To require BOTH terms, use the 'AND' operator or the '+' modifier.
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "docker AND swarm", "limit": 3, "snippet_length": 500}' | jq .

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
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "README", "limit": 3}' | jq .

echo ""
echo "=========================================="
echo "13. Testing Commit Delay (commit=false)"
echo "=========================================="
echo "Indexing 'delayed_doc.md' with commit=false..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '{
  "commit": false,
  "docs": [{
    "file_hash": "delayed_doc.md",
    "text": "This document is indexed but not committed yet. It should not appear in searches.",
    "tags": ["delay", "test"]
  }]
}'
echo ""

echo "Searching for 'delayed' (should be empty)..."
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "delayed"}' | jq .

echo "Triggering commit..."
curl -s -X POST "$API_URL/index_docs" -H "Content-Type: application/json" -d '{
  "commit": true,
  "docs": []
}'
echo ""

echo "Searching for 'delayed' again (should match)..."
curl -s -X POST "$API_URL/search" -H "Content-Type: application/json" -d '{"q": "delayed"}' | jq .
