#!/usr/bin/env bash
set -euo pipefail

WEBDAV_URL="${WEBDAV_URL:-http://127.0.0.1:8079}"
WEBDAV_USER="${WEBDAV_USER:-webdav}"
WEBDAV_TOKEN="${WEBDAV_TOKEN:?Set WEBDAV_TOKEN to your WebDAV secret token}"
TEST_PREFIX="${TEST_PREFIX:-webdav-curl-test-$(date +%s)}"

BASE="${WEBDAV_URL%/}"
AUTH=(-u "${WEBDAV_USER}:${WEBDAV_TOKEN}")
TMP_DIR="$(mktemp -d)"

cleanup() {
  curl -fsS "${AUTH[@]}" -X DELETE "${BASE}/${TEST_PREFIX}" >/dev/null 2>&1 || true
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

pass() { printf '[PASS] %s\n' "$1"; }
fail() { printf '[FAIL] %s\n' "$1" >&2; exit 1; }

expect_status() {
  local expected="$1"
  local label="$2"
  shift 2
  local status
  status="$(curl -sS -o "${TMP_DIR}/response" -w '%{http_code}' "$@")"
  if [[ "${status}" != "${expected}" ]]; then
    printf 'Expected %s, got %s for %s\n' "${expected}" "${status}" "${label}" >&2
    printf 'Response:\n' >&2
    sed 's/^/  /' "${TMP_DIR}/response" >&2 || true
    exit 1
  fi
  pass "${label} (${status})"
}

expect_status_any() {
  local allowed="$1"
  local label="$2"
  shift 2
  local status
  status="$(curl -sS -o "${TMP_DIR}/response" -w '%{http_code}' "$@")"
  if [[ ! " ${allowed} " =~ " ${status} " ]]; then
    printf 'Expected one of [%s], got %s for %s\n' "${allowed}" "${status}" "${label}" >&2
    printf 'Response:\n' >&2
    sed 's/^/  /' "${TMP_DIR}/response" >&2 || true
    exit 1
  fi
  pass "${label} (${status})"
}

printf 'Testing WebDAV at %s with prefix /%s\n' "${BASE}" "${TEST_PREFIX}"

printf 'hello from webdav curl test\n' > "${TMP_DIR}/local.txt"
printf 'replacement content\n' > "${TMP_DIR}/replacement.txt"

expect_status "401" "wrong token is rejected" \
  -u "${WEBDAV_USER}:wrong-token" -X PROPFIND "${BASE}/" -H 'Depth: 1'

expect_status "200" "health endpoint" \
  "${BASE}/healthz"

expect_status_any "201 405" "create test collection" \
  "${AUTH[@]}" -X MKCOL "${BASE}/${TEST_PREFIX}"

expect_status_any "201 204" "upload file with PUT" \
  "${AUTH[@]}" -T "${TMP_DIR}/local.txt" "${BASE}/${TEST_PREFIX}/local.txt"

expect_status "200" "download uploaded file" \
  "${AUTH[@]}" "${BASE}/${TEST_PREFIX}/local.txt"
cmp "${TMP_DIR}/response" "${TMP_DIR}/local.txt" || fail "downloaded file content mismatch"
pass "downloaded file content matches"

expect_status "207" "list collection with PROPFIND" \
  "${AUTH[@]}" -X PROPFIND "${BASE}/${TEST_PREFIX}/" \
  -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data '<?xml version="1.0"?><D:propfind xmlns:D="DAV:"><D:prop><D:resourcetype/><D:getcontentlength/><D:getlastmodified/></D:prop></D:propfind>'
grep -q 'local.txt' "${TMP_DIR}/response" || fail "PROPFIND response did not include local.txt"
pass "PROPFIND response includes uploaded file"

expect_status_any "201 204" "replace file with PUT" \
  "${AUTH[@]}" -T "${TMP_DIR}/replacement.txt" "${BASE}/${TEST_PREFIX}/local.txt"

expect_status_any "201 204" "copy file" \
  "${AUTH[@]}" -X COPY "${BASE}/${TEST_PREFIX}/local.txt" \
  -H "Destination: ${BASE}/${TEST_PREFIX}/copied.txt"

expect_status_any "201 204" "move/rename file" \
  "${AUTH[@]}" -X MOVE "${BASE}/${TEST_PREFIX}/copied.txt" \
  -H "Destination: ${BASE}/${TEST_PREFIX}/renamed.txt"

expect_status "200" "download renamed file" \
  "${AUTH[@]}" "${BASE}/${TEST_PREFIX}/renamed.txt"
cmp "${TMP_DIR}/response" "${TMP_DIR}/replacement.txt" || fail "renamed file content mismatch"
pass "renamed file content matches"

expect_status_any "204 200" "delete renamed file" \
  "${AUTH[@]}" -X DELETE "${BASE}/${TEST_PREFIX}/renamed.txt"

expect_status_any "400 404" "encoded traversal is rejected" \
  "${AUTH[@]}" "${BASE}/%2e%2e/etc/passwd"

expect_status "400" "cross-host Destination is rejected" \
  "${AUTH[@]}" -X MOVE "${BASE}/${TEST_PREFIX}/local.txt" \
  -H "Destination: http://evil.local/${TEST_PREFIX}/evil.txt"

expect_status_any "204 200" "delete uploaded file" \
  "${AUTH[@]}" -X DELETE "${BASE}/${TEST_PREFIX}/local.txt"

expect_status_any "204 200" "delete test collection" \
  "${AUTH[@]}" -X DELETE "${BASE}/${TEST_PREFIX}"

trap - EXIT
rm -rf "${TMP_DIR}"
printf 'All WebDAV curl tests passed.\n'
