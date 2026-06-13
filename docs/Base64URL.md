# Why Base64URL Encoding is Essential for Web Routing

When passing arbitrary data (like file paths or binary tokens) through a URL, standard Base64 encoding can introduce subtle and critical routing bugs. This document explains the problem and why the **Base64URL** encoding standard (RFC 4648) is the necessary solution.

## The Problem: Standard Base64 in URLs

Standard Base64 encodes data using a 64-character alphabet: `A-Z`, `a-z`, `0-9`, `+` (plus), and `/` (slash). It also uses `=` (equals) for padding at the end.

While perfectly fine for email attachments or data storage, Base64 characters like `+`, `/`, and `=` have special meanings in URLs:
- **`/` (Slash):** Separates path segments (e.g., `/folder/file`).
- **`+` (Plus):** Often interpreted as a space in query parameters.
- **`=` (Equals):** Separates keys and values in query strings (e.g., `?key=value`).

### A Real-World Routing Bug

Consider a file browser application where a file's full path is Base64 encoded and sent to an Express.js backend as a route parameter:
`GET /wopi/files/:id`

If we have the file path: `/disk-2/我的 文档.docx`

Standard Base64 encodes this string to:
`L2Rpc2stMi/miJHnmoQg5paH5qGjLmRvY3g=`

Notice the `/` right in the middle of the encoded string (`...Mi/miJH...`).

#### Why did this specific slash appear?
Base64 works by taking 3 bytes (24 bits) of data and splitting them into 4 chunks of 6 bits each.
Let's look at the exact transition between the folder name and the filename in the string: `2/我`
1. The character `2` is byte `50` (Binary: `00110010`)
2. The character `/` is byte `47` (Binary: `00101111`)
3. The Chinese character `我` is 3 bytes in UTF-8. The first byte is `230` (Binary: `11100110`)

Putting those 3 bytes together gives a 24-bit sequence:
`00110010 00101111 11100110`

Base64 splits this into 6-bit chunks to find the encoded characters:
1. `001100` = 12 = **`M`**
2. `100010` = 34 = **`i`**
3. `111111` = 63 = **`/`**  <-- *This is the problem!*
4. `100110` = 38 = **`m`**

This binary alignment produced the sequence `Mi/m` inside the encoded URL.

#### The Express Router Failure (404 Not Found)
When the frontend makes a request to `/wopi/files/L2Rpc2stMi/miJHnmoQg5paH5qGjLmRvY3g=`, Express breaks the URL into path segments based on the slashes:
1. `/wopi` (Matches route)
2. `/files` (Matches route)
3. `/L2Rpc2stMi` (Matches the `:id` parameter)
4. `/miJHnmoQg5paH5qGjLmRvY3g=` (Unexpected extra path segment)

Express thinks you are asking for a folder named `L2Rpc2stMi` and a file named `miJH...`. Since the route `app.get('/wopi/files/:id', ...)` does not expect an extra path segment, it rejects the request with a **404 Not Found**.

Because the appearance of a `/` in Base64 depends on the exact binary alignment of the underlying data, this bug is intermittent. For example, the path `/folder-1/foo` standard Base64 encodes to `L2ZvbGRlci0xL2Zvbw==`, which coincidentally does not contain a `/`, so it would work perfectly.

## The Solution: Base64URL

**Base64URL** was created specifically to solve these web-compatibility issues by modifying the standard Base64 alphabet to be "URL-safe":
* Replaces `+` with `-` (hyphen)
* Replaces `/` with `_` (underscore)
* Drops the `=` padding entirely (padding is mathematically redundant for decoding)

Using Base64URL on our problematic file path `/disk-2/我的 文档.docx` yields:
`L2Rpc2stMi_miJHnmoQg5paH5qGjLmRvY3g`

Notice the `/` became `_` and the `=` at the end was stripped.

When the frontend sends the request to `/wopi/files/L2Rpc2stMi_miJHnmoQg5paH5qGjLmRvY3g`, Express correctly reads the entire string as the unbroken `:id` parameter. The backend can then decode the Base64URL string back into the correct file path.

### Implementation

**Frontend (JavaScript in Browser)**
Browsers only provide `btoa()` for standard Base64, and it only supports 8-bit characters. To handle UTF-8 and Base64URL:

```javascript
const encodeBase64UrlUTF8 = (str) => {
  return btoa(String.fromCharCode.apply(null, new TextEncoder().encode(str)))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=/g, '');
};
```

**Backend (Node.js)**
Node.js natively supports `base64url` decoding:

```javascript
const decodedString = Buffer.from(req.params.id, 'base64url').toString('utf8');
```
