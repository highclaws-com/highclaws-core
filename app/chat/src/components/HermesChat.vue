<template>
  <section class="hermes-chat" aria-label="Hermes chat">
    <div ref="scrollArea" class="message-list">
      <div v-if="messages.length === 0" class="empty-state">
        <p>Ask anything.</p>
      </div>

      <article v-for="message in messages" :key="message.id" class="message" :class="`message-${message.role}`">
        <div class="message-stack">
          <template v-for="part in message.parts" :key="part.id">
            <div v-if="part.type === 'text' && visibleText(part.text)" class="message-bubble">
              <p class="message-text">{{ visibleText(part.text) }}</p>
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
                <pre>{{ formatValue(part.input) }}</pre>
              </div>

              <div v-if="part.output !== undefined" class="tool-section">
                <span>Output</span>
                <pre>{{ formatValue(part.output) }}</pre>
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
        :placeholder="placeholder"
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
</template>

<script setup>
import { createParser } from 'eventsource-parser'
import { computed, nextTick, ref, watch } from 'vue'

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
  placeholder: {
    type: String,
    default: 'Ask Hermes anything...'
  }
})

const input = ref('')
const error = ref('')
const isBusy = ref(false)
const messages = ref([])
const scrollArea = ref(null)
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

const touchMessages = () => {
  messages.value = [...messages.value]
}

const sendMessage = async () => {
  const text = input.value.trim()
  if (!text || isBusy.value) return

  const conversationHistory = buildConversationHistory()
  const userMessage = addMessage('user', [{ type: 'text', text }])
  const assistantMessage = addMessage('assistant', [])

  input.value = ''
  error.value = ''
  isBusy.value = true
  abortController = new AbortController()

  try {
    const response = await fetch(props.endpoint, {
      method: 'POST',
      signal: abortController.signal,
      headers: {
        Accept: 'text/event-stream',
        'Content-Type': 'application/json',
        Authorization: `Bearer ${props.apiKey}`
      },
      body: JSON.stringify({
        model: props.model,
        stream: true,
        store: false,
        input: [{ role: 'user', content: text }],
        conversation_history: conversationHistory
      })
    })

    if (!response.ok || !response.body) {
      throw new Error(await response.text() || `Hermes request failed with ${response.status}`)
    }

    await readResponsesStream(response.body, assistantMessage)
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
    appendAssistantText(assistantMessage, data.delta)
    return
  }

  if (eventType === 'response.output_item.added' || eventType === 'response.output_item.done') {
    handleOutputItem(data.item, assistantMessage)
    return
  }

  if (eventType === 'response.failed') {
    error.value = data.error?.message || 'Hermes response failed.'
  }
}

const appendAssistantText = (message, text) => {
  let part = message.parts.find((entry) => entry.type === 'text' && entry.streaming)
  if (!part) {
    part = { id: uid('text'), type: 'text', text: '', streaming: true }
    message.parts.push(part)
  }
  part.text += text
  touchMessages()
}

const handleOutputItem = (item, assistantMessage) => {
  if (!item) return

  if (item.type === 'function_call') {
    upsertToolPart(assistantMessage, item.call_id || item.id, {
      name: item.name,
      status: item.status === 'completed' ? 'completed' : 'running',
      input: parseMaybeJson(item.arguments)
    })
  }

  if (item.type === 'function_call_output') {
    upsertToolPart(assistantMessage, item.call_id || item.id, {
      status: item.status === 'failed' ? 'failed' : 'completed',
      output: parseToolOutput(item.output)
    })
  }
}

const upsertToolPart = (message, callId, patch) => {
  const id = callId || uid('tool')
  let part = message.parts.find((entry) => entry.type === 'tool' && entry.callId === id)
  if (!part) {
    part = { id: uid('tool'), type: 'tool', callId: id, status: 'running' }
    message.parts.push(part)
  }
  Object.assign(part, patch)
  touchMessages()
}

const buildConversationHistory = () => {
  return messages.value
    .map((message) => ({ role: message.role, content: messageText(message) }))
    .filter((message) => message.content && (message.role === 'user' || message.role === 'assistant'))
}

const messageText = (message) => {
  return message.parts
    .filter((part) => part.type === 'text')
    .map((part) => visibleText(part.text))
    .filter(Boolean)
    .join('\n')
}

const visibleText = (text) => {
  return String(text ?? '').replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, '').trim()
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

const formatValue = (value) => {
  if (typeof value === 'string') return value
  return JSON.stringify(value, null, 2)
}

let nextId = 0

const uid = (prefix) => {
  if (globalThis.crypto?.randomUUID) {
    return `${prefix}_${globalThis.crypto.randomUUID()}`
  }

  nextId += 1
  return `${prefix}_${Date.now().toString(36)}_${nextId.toString(36)}`
}

watch(messages, async () => {
  await nextTick()
  if (scrollArea.value) {
    scrollArea.value.scrollTop = scrollArea.value.scrollHeight
  }
}, { deep: true })
</script>
