<template>
  <div class="login-combined-container">
    <EmailPassword
      @claw-focus="(f) => $emit('claw-focus', f)"
      @claw-blur="() => $emit('claw-blur')"
      @login-failed="loginFailed = true"
    />

    <div class="helper-links">
      <div v-if="loginFailed" class="helper-link">
        <span class="text-secondary">{{ $t('forgot_password') }}</span>
        <RouterLink to="/signin/email" class="primary-link">{{ $t('click_here') }}</RouterLink>
      </div>
      <div class="helper-link">
        <span class="text-secondary">{{ $t('no_account') }}</span>
        <RouterLink to="/signup/email" class="primary-link">{{ $t('signup_here') }}</RouterLink>
      </div>
    </div>

    <div class="section-divider">
      <div class="line"></div>
      <span class="text">{{ $t('or_continue_with') }}</span>
      <div class="line"></div>
    </div>

    <OAuth2
      @claw-focus="(f) => $emit('claw-focus', f)"
      @claw-blur="() => $emit('claw-blur')"
    />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import axios from 'axios'
import EmailPassword from './EmailPassword.vue'
import OAuth2 from './OAuth2.vue'

defineEmits(['claw-focus', 'claw-blur'])

const loginFailed = ref(false)

const authBase = import.meta.env.VITE_AUTH_BASE_URL.replace(/\/$/, '')

onMounted(async () => {
  const params = new URLSearchParams(window.location.search)

  if (params.get('logout') === 'true') {
    await axios.post(`${authBase}/logout`)
    return
  }

  try {
    const resp = await axios.get(`${authBase}/session`, { timeout: 3000 })
    if (resp.data?.uid) {
      const argKey = import.meta.env.VITE_REDIRECT_URL_ARGKEY || 'next'
      const fallback = import.meta.env.VITE_REDIRECT_URL_FALLBACK || '/'
      const next = params.get(argKey) || fallback
      window.location.assign(next)
    }
  } catch (_e) { /* not authenticated, show login page */ }
})
</script>

<style scoped>
.login-combined-container {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.helper-links {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  font-size: 0.875rem;
  text-align: center;
  margin-top: -0.5rem;
}

.text-secondary {
  color: var(--p-text-color-secondary, var(--p-gray-500));
}

.primary-link {
  color: var(--p-primary-color, var(--p-blue-500));
  text-decoration: none;
  font-weight: 500;
}

.primary-link:hover {
  text-decoration: underline;
}

.section-divider {
  display: flex;
  align-items: center;
  margin: 1.5rem 0;
  opacity: 0.6;
}

.section-divider .line {
  flex: 1;
  height: 1px;
  background: var(--p-surface-300);
}

.section-divider .text {
  padding: 0 1rem;
  font-size: 0.8rem;
  font-weight: 600;
  text-transform: uppercase;
}
</style>
