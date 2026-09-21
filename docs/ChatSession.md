# Hermes Chat Session Continuity

The file-browser chat uses the OpenAI-compatible Responses API at
`/openai-endpoint/v1/responses`.

## Identifiers

Three identifiers have different roles:

- `conversation`: a client-chosen stable key used to find the latest stored
  response while the API server process remains alive.
- `response_id`: the Responses API object ID used by `previous_response_id`
  chaining and response retrieval.
- `X-Hermes-Session-Id`: the persistent Hermes `SessionDB` transcript ID.

The file-browser creates a `conv_*` conversation key before the first request
and keeps using it for later turns in the same open chat. The API server maps
that key to the latest stored response and returns the persistent session ID in
`X-Hermes-Session-Id`.

## Active chat flow

For a normal turn, `ChatDrawer.vue` sends:

```json
{
  "model": "hermes-agent",
  "stream": true,
  "store": true,
  "input": [{"role": "user", "content": "..."}],
  "conversation": "conv_..."
}
```

With `store: true`, the API server stores the response, full conversation
history, instructions, and effective session ID in `ResponseStore`, then points
the conversation key at that response. The next request resolves the key and
continues from the stored history.

`conversation` and `previous_response_id` are mutually exclusive. Stateless
clients may instead supply explicit `conversation_history`.

## Resuming after reload or restart

The UI lists persistent sessions from `SessionDB`. When a saved session is
opened, its session ID is used as the conversation value. If no in-memory
conversation mapping exists, the API server checks whether that value is a real
`SessionDB` session ID and loads its messages and system prompt.

This fallback preserves context after a browser reload or API-server restart.
It is intentionally separate from `ResponseStore`, which is an in-process cache
for Responses API objects rather than the durable transcript store.

## Direct session continuation

API clients can also send `X-Hermes-Session-Id` where the route supports direct
session continuation. The response returns the effective session ID because
context compression may rotate the underlying transcript ID.

The client must always use the latest returned ID for later direct-session
requests.
