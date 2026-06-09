1. UI Initialization (Browser -> Gateway -> Collabora)
  When you click foo.docx, your Vue frontend (WopiViewer.vue) creates an iframe and submits a hidden POST form into it.
   * URI: POST https://0515d894-20260407-185417.pandacalws.cloud/browser/dist/cool.html?WOPISrc=https%3A%2F%2F0515d894-20260407-185417.pandacalws.cloud%2Ffile-api%2Fwopi%2Ffiles%2FZm9vLmRvY3g= (base64 for foo.docx)
   * Payload: access_token=dummy_token_for_test&access_token_ttl=0
   * Action: The Gateway routes this _root_ request to the collabora_wopi container on port 9980. Collabora responds with the rich editor HTML/JS.

2. WebSocket Handshake (Browser -> Gateway -> Collabora)
  The loaded Collabora JS inside the iframe establishes a persistent WebSocket connection back to the Collabora server to send keystrokes and receive rendered document tiles.
   * URI: wss://0515d894-20260407-185417.pandacalws.cloud/cool/...
   * The frontend passes the WOPISrc and the access_token over this WebSocket to the Collabora backend (coolwsd C++ process).

3. CheckFileInfo Metadata (Collabora Backend -> Internet -> Gateway -> File API)
  To open the document, the Collabora backend server must fetch its metadata. It initiates an outbound server-to-server request.
   * URI: GET https://0515d894-20260407-185417.pandacalws.cloud/file-api/wopi/files/Zm9vLmRvY3g=
   * SSL Verification: The collabora_wopi container resolves the domain to your Swarm Proxy Gateway's public IP. It initiates a standard TLS connection. Collabora acts as a standard HTTPS client, using its internal Linux CA certificates
     to cryptographically verify the certificate served by your Proxy Gateway.
   * Authorization: Collabora includes the header Authorization: Bearer dummy_token_for_test (extracted from Step 1).
   * Gateway Routing: The request hits your Proxy Gateway. Because of your recent commit, the APISIX _meta filter matches ^/file-api/wopi/ and bypasses the jwt-auth plugin. It is routed down the mTLS tunnel to the sandbox gateway, which
     forwards it to file_browser_backend:8971.
   * Response: wopi.js receives the request, ignores the dummy token (currently), stats foo.docx, and returns a JSON payload (e.g., {"BaseFileName": "foo.docx", "Size": 1024, "UserCanWrite": true}).

4. GetFile Content (Collabora Backend -> Internet -> Gateway -> File API)
  Now knowing the file size and permissions, Collabora downloads the actual bytes of the document.
   * URI: GET https://0515d894-20260407-185417.pandacalws.cloud/file-api/wopi/files/Zm9vLmRvY3g=/contents
   * Authorization: Authorization: Bearer dummy_token_for_test
   * Response: wopi.js streams the binary contents of foo.docx back to the Collabora container.

5. Display and Interaction
  Collabora loads the file into memory, renders it, and starts streaming UI tiles down the WebSocket (established in Step 2) to your browser. 

6. Editing and Autosave (Collabora Backend -> Gateway -> File API)
  When the user types, Collabora periodically locks and saves the file back to your backend.
   * Locking: POST .../file-api/wopi/files/Zm9vLmRvY3g= with header X-WOPI-Override: LOCK. wopi.js assigns an exclusive lock string to prevent race conditions.
   * Saving: POST .../file-api/wopi/files/Zm9vLmRvY3g=/contents with the new binary payload. wopi.js writes this to a temporary file on JuiceFS and performs an atomic rename to overwrite foo.docx.

Summary of the Security Nuance
   - SSL (--o:ssl.termination=true): This parameter tells Collabora not to expect HTTPS on its inbound port 9980 (trusting the APISIX gateway to handle inbound TLS). However, for its outbound WOPI requests (Steps 3, 4, 6), it strictly
     enforces standard outbound HTTPS certificate validation.
   - Authorization Bypass: Because Collabora is a backend service, it doesn't possess your browser's JWT_Token cookie. It relies strictly on the access_token parameter passed via the iframe form, injected as an Authorization header.
