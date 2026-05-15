const assert = require('assert/strict');
const { parsePropfind } = require('./webdav');

const xml = `<?xml version="1.0" encoding="utf-8"?>
<D:multistatus xmlns:D="DAV:">
  <D:response>
    <D:href>/docs/</D:href>
    <D:propstat>
      <D:prop>
        <D:resourcetype><D:collection/></D:resourcetype>
        <D:getlastmodified>Thu, 14 May 2026 12:00:00 GMT</D:getlastmodified>
      </D:prop>
      <D:status>HTTP/1.1 200 OK</D:status>
    </D:propstat>
  </D:response>
  <D:response>
    <D:href>/docs/report%20one.pdf</D:href>
    <D:propstat>
      <D:prop>
        <D:getcontentlength>12345</D:getcontentlength>
        <D:getlastmodified>Thu, 14 May 2026 12:01:00 GMT</D:getlastmodified>
      </D:prop>
      <D:status>HTTP/1.1 200 OK</D:status>
    </D:propstat>
  </D:response>
  <d:response xmlns:d="DAV:">
    <d:href>http://webdav.local/docs/%E6%96%87%E4%BB%B6.txt</d:href>
    <d:propstat>
      <d:prop>
        <d:getcontentlength>7</d:getcontentlength>
        <d:getlastmodified>Thu, 14 May 2026 12:02:00 GMT</d:getlastmodified>
      </d:prop>
      <d:status>HTTP/1.1 200 OK</d:status>
    </d:propstat>
  </d:response>
  <x:response xmlns:x="DAV:">
    <x:href>/docs/archive/</x:href>
    <x:propstat>
      <x:prop>
        <x:resourcetype><x:collection></x:collection></x:resourcetype>
      </x:prop>
      <x:status>HTTP/1.1 200 OK</x:status>
    </x:propstat>
  </x:response>
</D:multistatus>`;

const items = parsePropfind(xml, '/docs');

assert.equal(items.length, 3);
assert.deepEqual(items[0], {
  name: 'report one.pdf',
  isDir: false,
  size: 12345,
  mtime: 'Thu, 14 May 2026 12:01:00 GMT',
  path: '/docs/report one.pdf',
});
assert.deepEqual(items[1], {
  name: '文件.txt',
  isDir: false,
  size: 7,
  mtime: 'Thu, 14 May 2026 12:02:00 GMT',
  path: '/docs/文件.txt',
});
assert.deepEqual(items[2], {
  name: 'archive',
  isDir: true,
  size: 0,
  mtime: '',
  path: '/docs/archive',
});

console.log('webdav.test.js passed');
