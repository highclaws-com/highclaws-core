# Hermes & Model Proxy Connector Architecture

This document outlines the system architecture for how Discord messages are handled, processed by Hermes, and routed through the Model Proxy, specifically focusing on the `openai-codex` OAuth integration. It also documents a debugging case study regarding Server-Sent Events (SSE) streaming translation and the workflow for patching and deploying hotfixes to the Docker containers.

## Overall Architecture

The system is orchestrated via Docker Compose (`sandbox_server.yml`). The core components involved in handling a user message are:

1. **Discord:** The user sends a message to the Discord bot.
2. **Hermes (`sandbox_env` service):**
   - Acts as the main conversational agent.
   - Receives the message from Discord via its configured bot token.
   - For main chat interactions, it streams the response back to the user.
   - For background "auxiliary tasks" (like `title_generation` to name the chat session), it sends a synchronous, non-streaming (`stream: false`) request to the LLM.
3. **Model Proxy (`sandbox_model_proxy` service):**
   - An instance of `clawshell` running as a proxy between Hermes and external LLM providers.
   - In the case of the `openai-codex` provider, it routes requests to OpenAI's ChatGPT/Codex endpoints using an OAuth token.
   - **Crucial limitation of Codex:** The upstream OpenAI ChatGPT/Codex endpoint *only* accepts streaming requests (`stream: true`).
   - The proxy intercepts non-streaming requests from Hermes, modifies the payload to request a stream, buffers the SSE (Server-Sent Events) chunks returned by OpenAI, and translates them back into a standard, non-streaming JSON completion object before returning it to Hermes.
4. **Upstream Provider (OpenAI):** Processes the prompt and returns the generated text.

## Debugging Case Study: Codex SSE Translation

### The Problem
Hermes was crashing during the `title_generation` auxiliary task. The error log in Discord showed:
```
Auxiliary title generation failed: Auxiliary title_generation: LLM returned invalid response (type=str): 'event: response.created\ndata: {"type":"response.created",...'. Expected object...
```
Hermes expected a parsed JSON object (a standard Chat Completion) because it sent a `stream: false` request. However, it received raw SSE string chunks.

### Root Cause Analysis
The issue was localized to the `clawshell` Model Proxy, involving two distinct bugs that prevented it from correctly translating the forced stream back into a static JSON response:

1. **Flawed Original Request Detection:**
   Clawshell needs to know if the *original* client (Hermes) requested a stream. However, it was checking the *transformed* request body for the `"stream"` flag. Since the Codex fixup forcefully injected `"stream": true` into the body before this check occurred, Clawshell mistakenly concluded that Hermes wanted a stream, and passed the raw SSE chunks straight through.

2. **Missing Upstream Content-Type Header:**
   After fixing the first issue (so Clawshell knew to buffer the response), the translation still failed internally (`Response translation failed, returning original error=json error: expected value at line 1 column 1`). Clawshell relied strictly on the `Content-Type: text/event-stream` header to identify SSE streams. The OpenAI Responses API omitted this header. Consequently, Clawshell attempted to parse the raw `event: ... \n data: ...` text as standard JSON, failed, and fell back to returning the raw text.

### The Fixes
1. **Fix 1 (`src/app.rs`):** Updated the `stream_requested` logic to inspect the original `body_bytes` rather than the mutated JSON payload.
2. **Fix 2 (`src/app.rs`):** Added a fallback detection mechanism. If the `Content-Type` header doesn't explicitly state it's an event stream, Clawshell checks if the buffered response body starts with `event: ` or `data: ` before deciding how to translate it.

## Hotfix & Deployment Workflow

During development and debugging, you can hot-swap the compiled Rust binary directly into the running Docker container without needing to completely rebuild and restart the entire heavy image image from scratch every time.

### 1. Build the Binary Locally
First, compile the `clawshell` binary in release mode on the host machine:
```bash
cd app/sandbox_model_proxy/clawshell
cargo build --release --locked
```

### 2. Copy to the Container
Copy the freshly compiled binary from the `target/release/` directory directly into the running proxy container, overwriting the existing executable:
```bash
docker cp target/release/clawshell sandbox-51-sandbox_model_proxy-1:/usr/local/bin/clawshell
```

### 3. Restart the Container
Restart the specific container to force it to pick up the new binary:
```bash
docker restart sandbox-51-sandbox_model_proxy-1
```

### 4. Verification
You can verify the proxy's behavior by executing a curl request directly inside the container, mimicking Hermes:
```bash
docker exec sandbox-51-sandbox_model_proxy-1 curl -s http://127.0.0.1:18790/v1/chat/completions \
  -H 'Authorization: Bearer vk-openai-codex' \
  -H 'Content-Type: application/json' \
  -d '{"model": "openai/gpt-5.4-mini", "messages": [{"role": "user", "content": "hi"}], "stream": false}'
```
This should now return a properly formatted JSON chat completion object rather than raw SSE chunks.
