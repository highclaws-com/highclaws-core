# WebDAV Curl Tests

Run these after deploying `webdav`.

```bash
cd app/webdav/test
WEBDAV_TOKEN='your-secret-token' ./webdav_curl_test.sh
```

Optional variables:

```bash
WEBDAV_URL='http://127.0.0.1:8079'
WEBDAV_USER='webdav'
TEST_PREFIX='webdav-curl-test-manual'
```

The script tests:

- bad-token rejection
- health endpoint
- `MKCOL`
- `PUT`
- `GET`
- `PROPFIND`
- overwrite via `PUT`
- `COPY`
- `MOVE`
- `DELETE`
- encoded traversal rejection
- cross-host `Destination` rejection

It creates and deletes a temporary collection under the WebDAV root.
