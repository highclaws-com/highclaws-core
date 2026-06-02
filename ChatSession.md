# Hermes Chat Session State Resolution

This document outlines the mechanics of how the Hermes API server handles stateful chat sessions, the edge cases that cause context loss, and how both the Frontend (UI) and Backend (API Server) fixes resolve these issues.

## The Architecture of State

There are three distinct places where state is tracked during a chat session:
1. **Frontend (Browser UI):** Maintains the active tab state and manages what variables are sent in the API payload.
2. **Backend Memory (Ephemeral Cache):** The `/v1/responses` endpoint uses an in-memory dictionary (`_response_store`) to quickly map a `conversation` string to the history of a session.
3. **Backend Database (SessionDB / SQLite):** The persistent database that permanently stores the actual conversation history, tool calls, and issues real Session IDs (UUIDs).

---

## Scenario 1: A Single Active Chat
*A user opens a new tab, types "Message 1", waits for the answer, and then types "Message 2" without reloading the page.*

### BEFORE the Fixes (Why it broke):
1. **Frontend sends "Message 1"**: It sends an empty `conversation` field because it is a new chat.
2. **Backend receives "Message 1"**:
   * **Database:** Creates a new session, gets a real DB ID (e.g., `UUID_1`). Saves Message 1.
   * **Memory:** Does *not* create a memory map because the UI did not provide a `conversation` string to map it to.
   * **Response:** Sends the answer back, attaching the header `X-Hermes-Session-Id: UUID_1`.
3. **Frontend receives answer**: It sees `UUID_1` in the header and sets `activeSessionId = UUID_1`.
4. **Frontend sends "Message 2"**: Because `activeSessionId` is set, the UI explicitly sends `conversation: "UUID_1"`.
5. **Backend receives "Message 2"**:
   * **Memory Check:** It looks in its ephemeral memory for the string `"UUID_1"`. It finds absolutely nothing (because step 2 never saved it).
   * **The Failure:** Because the memory check failed, the backend assumes this is a completely brand new chat.
   * **Database:** It ignores `UUID_1`, creates a brand new session (`UUID_2`), and saves Message 2 there. Context is completely lost.

### AFTER the Frontend Fix (`currentConversationId`):
1. **Frontend prepares "Message 1"**: Before sending, the UI generates a random, stable string (e.g., `conv_abc`).
2. **Frontend sends "Message 1"**: Sends `conversation: "conv_abc"`.
3. **Backend receives "Message 1"**:
   * **Database:** Creates a new session (`UUID_1`).
   * **Memory:** It sees the string `"conv_abc"` and saves a mapping: `"conv_abc" -> [History of Message 1]`.
   * **Response:** Returns `X-Hermes-Session-Id: UUID_1`.
4. **Frontend receives answer**: It updates the sidebar with `UUID_1`, but deliberately keeps using `"conv_abc"` as the conversation ID payload.
5. **Frontend sends "Message 2"**: Sends `conversation: "conv_abc"`.
6. **Backend receives "Message 2"**:
   * **Memory Check:** It looks up `"conv_abc"` in memory. It finds it!
   * **The Success:** It pulls the history out of memory, realizes this belongs to `UUID_1`, and gracefully appends Message 2 to the existing context.

---

## Scenario 2: Resuming an Old Chat
*A user refreshes their browser, clicks an old session from the left sidebar, and types "Message 3".*

### BEFORE the Backend Fix (Why it broke):
1. **Frontend is Refreshed**: The UI has lost `"conv_abc"`.
2. **User clicks an old session (`UUID_1`)**: The UI loads the history to the screen.
3. **Frontend sends "Message 3"**: Because the UI lost the ephemeral string, it relies on the database ID and sends `conversation: "UUID_1"`.
4. **Backend receives "Message 3"**:
   * **Memory Check:** Looks for `"UUID_1"` in ephemeral memory. Finds nothing (either because the string was never mapped, or the server restarted and memory was wiped).
   * **The Failure:** Because the memory check fails, the backend assumes it's a new chat. It creates `UUID_3` in the database. The old context is ignored.

### AFTER the Backend Fix (`api_server.py` modification):
1. **Frontend is Refreshed**: (Same as above)
2. **User clicks an old session (`UUID_1`)**: (Same as above)
3. **Frontend sends "Message 3"**: Sends `conversation: "UUID_1"`.
4. **Backend receives "Message 3"**:
   * **Memory Check:** Looks for `"UUID_1"` in ephemeral memory. Finds nothing.
   * **THE NEW FALLBACK:** The backend says, "Memory failed. Let me check if `"UUID_1"` is a real Database ID."
   * **Database Check:** It queries the SQLite database for `UUID_1` and finds the existing session.
   * **The Success:** It extracts the entire historical context from the database, resumes the thought process, and appends Message 3 to `UUID_1`.

---

## Summary
* The **Frontend Fix** (`app/chat/src/components/HermesChat.vue`) ensures the backend's *Ephemeral Memory* stays connected by providing a stable identifier while the user is actively typing in a single tab.
* The **Backend Fix** (`app/sandbox_env_default/hermes/fork/gateway/platforms/api_server.py`) ensures the backend can seamlessly recover context from the *Persistent Database* when the ephemeral memory is inevitably wiped by a browser refresh or server restart.
