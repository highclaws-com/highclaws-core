<template>
  <div class="chat-shell">
    <aside class="session-sidebar">
      <div class="sidebar-header">
        <span>Sessions</span>
        <button type="button" class="new-chat-btn" @click="newChat" title="New chat">+</button>
      </div>
      <ul class="session-list">
        <li
          v-for="session in sessions"
          :key="session.id"
          class="session-item"
          :class="{ active: session.id === activeSessionId }"
          @click="loadSession(session.id)"
        >
          <span class="session-title">{{ session.preview || session.title || session.id }}</span>
          <span class="session-time">{{ dayjs.unix(session.last_active).fromNow() }}</span>
          <button class="session-delete" @click.stop="deleteSession(session.id)" title="Delete">×</button>
        </li>
        <li v-if="sessions.length === 0" class="session-empty">No sessions yet</li>
      </ul>
    </aside>

    <section class="hermes-chat" aria-label="Hermes chat">
      <div ref="scrollArea" class="message-list">
        <article v-for="message in messages" :key="message.id" class="message" :class="`message-${message.role}`">
          <div class="message-stack">
            <template v-for="part in message.parts" :key="part.id">
              <div v-if="part.type === 'text' && hasVisibleText(part.text)" class="message-bubble">
                <p class="message-text">{{ cleanText(part.text) }}</p>
              </div>

              <div v-else-if="part.type === 'tool'" class="tool-bubble">
                <div class="tool-heading">
                  <span aria-hidden="true">🛠️</span>
                  <div>
                    <strong>{{ part.name || 'tool' }}</strong>
                    <span>{{ toolState(part.status) }}</span>
                  </div>
                </div>

                <div v-if="part.input !== undefined" class="tool-section">
                  <span>Input</span>
                  <div class="json-block"><JsonRenderer :value="part.input" /></div>
                </div>

                <div v-if="part.output !== undefined" class="tool-section">
                  <span>Output</span>
                  <div class="json-block"><JsonRenderer :value="part.output" /></div>
                </div>
              </div>
            </template>
          </div>
        </article>

        <div v-if="error" class="error-box">
          <strong>Request failed</strong>
          <span>{{ error }}</span>
          <button type="button" @click="error = ''">Dismiss</button>
        </div>
      </div>

      <form class="composer" @submit.prevent="sendMessage">
        <textarea
          v-model="input"
          rows="2"
          :disabled="isBusy"
          @keydown.enter.exact.prevent="sendMessage"
        />
        <button
          class="send-button"
          :class="{ 'send-button-stop': isBusy }"
          :type="isBusy ? 'button' : 'submit'"
          :disabled="!isBusy && !canSend"
          :aria-label="isBusy ? 'Stop response' : 'Send message'"
          @click="isBusy && stopResponse()"
        >
          <span v-if="isBusy" class="loading-icon" aria-hidden="true"></span>
          <span>{{ isBusy ? 'Stop' : 'Send' }}</span>
        </button>
      </form>
    </section>
  </div>
</template>

<script setup>
import { createParser } from 'eventsource-parser'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import JsonRenderer from './JsonRenderer.vue'

dayjs.extend(relativeTime)

const props = defineProps({
  endpoint: {
    type: String,
    default: import.meta.env.VITE_HERMES_RESPONSES_URL || 'http://localhost/openai-endpoint/v1/responses'
  },
  apiKey: {
    type: String,
    default: import.meta.env.VITE_HERMES_API_KEY || 'hermes-api-server-key'
  },
  model: {
    type: String,
    default: import.meta.env.VITE_HERMES_MODEL || 'hermes-agent'
  },
  apiBase: {
    type: String,
    default: import.meta.env.VITE_HERMES_API_BASE || 'http://localhost/openai-endpoint'
  }
})

const input = ref('')
const error = ref('')
const isBusy = ref(false)
const messages = ref([])
const scrollArea = ref(null)
const sessions = ref([])
const activeSessionId = ref(null)
let currentConversationId = null
let abortController = null

const canSend = computed(() => input.value.trim().length > 0 && !isBusy.value)

const addMessage = (role, parts) => {
  const message = {
    id: uid('message'),
    role,
    parts: parts.map((part) => ({ id: uid(part.type), ...part }))
  }
  messages.value.push(message)
  return messages.value[messages.value.length - 1]
}

const fetchSessions = async () => {
  try {
    const res = await fetch(`${props.apiBase}/api/sessions?source=api_server&limit=10`, {
      headers: { Authorization: `Bearer ${props.apiKey}` }
    })
    if (!res.ok) return
    const data = await res.json()
    sessions.value = data.data || []
  } catch {
    sessions.value = []
  }
}

const loadSession = async (sessionId) => {
  if (activeSessionId.value === sessionId) return
  activeSessionId.value = sessionId
  currentConversationId = sessionId
  messages.value = []
  error.value = ''

  try {
    const res = await fetch(`${props.apiBase}/api/sessions/${sessionId}/messages`, {
      headers: { Authorization: `Bearer ${props.apiKey}` }
    })
    if (!res.ok) throw new Error(`Failed to load session: ${res.status}`)
    const data = await res.json()

    let currentAssistantMessage = null

    for (const msg of data.data || []) {
      if (msg.role === 'user') {
        const text = typeof msg.content === 'string' ? msg.content : ''
        if (text) addMessage('user', [{ type: 'text', text }])
        currentAssistantMessage = null
      } else if (msg.role === 'assistant') {
        const parts = []
        const text = typeof msg.content === 'string' ? msg.content : ''
        if (text) parts.push({ type: 'text', text })

        if (msg.tool_calls) {
          for (const tc of msg.tool_calls) {
            parts.push({
              type: 'tool',
              callId: tc.id,
              name: tc.function?.name,
              status: 'running',
              input: parseMaybeJson(tc.function?.arguments)
            })
          }
        }
        currentAssistantMessage = addMessage('assistant', parts)
      } else if (msg.role === 'tool' && currentAssistantMessage) {
        upsertToolPart(currentAssistantMessage, msg.tool_call_id, {
          status: 'completed',
          output: parseToolOutput(msg.content)
        })
      }
    }
  } catch (e) {
    error.value = e.message || String(e)
  }
}

const newChat = () => {
  activeSessionId.value = null
  currentConversationId = null
  messages.value = []
  error.value = ''
}

const deleteSession = async (sessionId) => {
  try {
    await fetch(`${props.apiBase}/api/sessions/${sessionId}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${props.apiKey}` }
    })
    if (activeSessionId.value === sessionId) {
      activeSessionId.value = null
      messages.value = []
    }
    await fetchSessions()
  } catch {
  }
}

const sendMessage = async () => {
  const text = input.value.trim()
  if (!text || isBusy.value) return

  addMessage('user', [{ type: 'text', text }])
  const assistantMessage = addMessage('assistant', [])

  input.value = ''
  error.value = ''
  isBusy.value = true
  abortController = new AbortController()

  try {
    if (!currentConversationId) {
      currentConversationId = uid('conv')
    }

    const body = {
      model: props.model,
      stream: true,
      store: true,
      input: [{ role: 'user', content: text }],
      conversation: currentConversationId
    }

    const response = await fetch(props.endpoint, {
      method: 'POST',
      signal: abortController.signal,
      headers: {
        Accept: 'text/event-stream',
        'Content-Type': 'application/json',
        Authorization: `Bearer ${props.apiKey}`
      },
      body: JSON.stringify(body)
    })

    if (!response.ok || !response.body) {
      throw new Error(await response.text() || `Hermes request failed with ${response.status}`)
    }

    const sessionId = response.headers.get('X-Hermes-Session-Id')
    if (sessionId && !activeSessionId.value) {
      activeSessionId.value = sessionId
    }

    await readResponsesStream(response.body, assistantMessage)
    await fetchSessions()
  } catch (requestError) {
    if (requestError.name !== 'AbortError') {
      error.value = requestError.message || String(requestError)
    }
  } finally {
    if (assistantMessage.parts.length === 0) {
      messages.value = messages.value.filter((message) => message.id !== assistantMessage.id)
    }
    isBusy.value = false
    abortController = null
  }
}

const stopResponse = () => {
  abortController?.abort()
}

const readResponsesStream = async (body, assistantMessage) => {
  const decoder = new TextDecoder()
  const parser = createParser({
    onEvent: (event) => handleResponsesEvent(event.event, event.data, assistantMessage)
  })

  for await (const chunk of body) {
    parser.feed(decoder.decode(chunk, { stream: true }))
  }

  parser.feed(decoder.decode())
}

const handleResponsesEvent = (eventType, rawData, assistantMessage) => {
  const data = safeJsonParse(rawData)
  if (!data) return

  if (eventType === 'response.output_text.delta' && data.delta) {
    appendTextDelta(assistantMessage, data)
    return
  }

  if (eventType === 'response.output_item.added' || eventType === 'response.output_item.done') {
    handleOutputItem(data, assistantMessage)
    return
  }

  if (eventType === 'response.failed') {
    error.value = data.error?.message || 'Hermes response failed.'
  }
}

const appendTextDelta = (message, data) => {
  const lastPart = message.parts[message.parts.length - 1]
  if (lastPart?.type === 'text') {
    lastPart.text += data.delta
    return
  }

  message.parts.push({
    id: uid('text'),
    type: 'text',
    text: data.delta
  })
}

const handleOutputItem = (data, assistantMessage) => {
  const item = data.item
  if (!item || item.type === 'message') return

  if (item.type === 'function_call') {
    upsertStreamOutputPart(assistantMessage, data, {
      callId: item.call_id || item.id,
      name: item.name,
      status: item.status === 'completed' ? 'completed' : 'running',
      input: parseMaybeJson(item.arguments)
    })
  }

  if (item.type === 'function_call_output') {
    upsertStreamOutputPart(assistantMessage, data, {
      callId: item.call_id || item.id,
      status: item.status === 'failed' ? 'failed' : 'completed',
      output: parseToolOutput(item.output)
    })
  }
}

const upsertStreamOutputPart = (message, data, patch) => {
  const outputIndex = data.output_index ?? data.item?.id ?? uid('stream_item')
  const part = message.parts.find((entry) => entry.streamOutputIndex === outputIndex)
  if (part) {
    Object.assign(part, patch)
    return
  }

  message.parts.push({
    id: uid('tool'),
    type: 'tool',
    ...patch,
    streamOutputIndex: outputIndex
  })
}

const upsertToolPart = (message, callId, patch) => {
  const id = callId || uid('tool')
  let part = message.parts.find((entry) => entry.type === 'tool' && entry.callId === id)
  if (!part) {
    part = { id: uid('tool'), type: 'tool', callId: id, status: 'running' }
    message.parts.push(part)
  }
  Object.assign(part, patch)
}

const hasVisibleText = (text) => {
  return cleanText(text).trim().length > 0
}

const cleanText = (text) => {
  return String(text ?? '').replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, '')
}

const parseToolOutput = (output) => {
  if (!Array.isArray(output)) return parseMaybeJson(output)

  const text = output
    .map((part) => part?.text || part?.output_text || '')
    .filter(Boolean)
    .join('\n')

  return parseMaybeJson(text || output)
}

const parseMaybeJson = (value) => {
  if (typeof value !== 'string') return value
  return safeJsonParse(value) ?? value
}

const safeJsonParse = (value) => {
  try {
    return JSON.parse(value)
  } catch {
    return null
  }
}

const toolState = (status) => {
  if (status === 'running') return 'Running'
  if (status === 'completed') return 'Completed'
  if (status === 'failed') return 'Failed'
  return status || 'Tool'
}

let nextId = 0

const uid = (prefix) => {
  if (globalThis.crypto?.randomUUID) {
    return `${prefix}_${globalThis.crypto.randomUUID()}`
  }

  nextId += 1
  return `${prefix}_${Date.now().toString(36)}_${nextId.toString(36)}`
}

watch(() => messages.value.length, async () => {
  await nextTick()
  if (scrollArea.value) {
    scrollArea.value.scrollTop = scrollArea.value.scrollHeight
  }
})

onMounted(() => {
  fetchSessions()
})
</script>
