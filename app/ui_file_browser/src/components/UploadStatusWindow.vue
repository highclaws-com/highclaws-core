<template>
  <div class="upload-widget">
    <div class="upload-widget-header">
      <span class="upload-widget-title">
        {{ t('recent_uploads', { done: completedCount, total: uploads.length }) }}
      </span>
      <div class="upload-widget-actions">
        <Button :label="t('clear')" text size="small" @click="$emit('clear')" />
        <Button
          icon="pi pi-times"
          text
          rounded
          size="small"
          severity="secondary"
          @click="$emit('close')"
          v-tooltip="t('close')"
          :aria-label="t('close')"
        />
      </div>
    </div>

    <div class="upload-list">
      <div v-for="item in uploads" :key="item.id" class="upload-item">
        <div class="upload-row">
          <span class="upload-name" :title="item.name">{{ item.name }}</span>
          <div class="upload-status">
            <span v-if="item.status === 'pending'" class="upload-status-text">
              {{ t('pending') }}
            </span>
            <span v-else-if="item.status === 'uploading'" class="upload-status-text uploading">
              {{ item.progress }}%
            </span>
            <i v-else-if="item.status === 'success'" class="pi pi-check-circle success-icon" />
            <i v-else class="pi pi-exclamation-circle error-icon" />
            <Button
              v-if="item.status === 'pending' || item.status === 'uploading'"
              icon="pi pi-times"
              text
              rounded
              size="small"
              severity="danger"
              @click="$emit('cancel', item.id)"
              v-tooltip="t('cancel_upload')"
              :aria-label="t('cancel_upload')"
            />
            <Button
              v-else
              icon="pi pi-times"
              text
              rounded
              size="small"
              severity="secondary"
              @click="$emit('remove', item.id)"
              v-tooltip="t('remove')"
              :aria-label="t('remove')"
            />
          </div>
        </div>

        <div class="upload-progress-track">
          <div
            class="upload-progress-bar"
            :class="{
              success: item.status === 'success',
              error: item.status === 'error' || item.status === 'cancelled',
            }"
            :style="{ width: uploadProgressWidth(item) }"
          />
        </div>

        <div v-if="item.errorMsg" class="upload-error">
          {{ item.errorMsg }}
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useTranslation } from 'i18next-vue'
import Button from 'primevue/button'
import Tooltip from 'primevue/tooltip'

const props = defineProps({
  uploads: { type: Array, required: true },
})

defineEmits(['cancel', 'clear', 'close', 'remove'])

const { t } = useTranslation()
const vTooltip = Tooltip

const completedCount = computed(() => props.uploads.filter((item) => item.status === 'success').length)

const uploadProgressWidth = (item) => {
  if (item.status === 'pending') return '0%'
  if (item.status === 'error' || item.status === 'cancelled') return '100%'
  return `${item.progress}%`
}
</script>

<style scoped>
.upload-widget {
  position: fixed;
  right: 1.5rem;
  bottom: 1.5rem;
  z-index: 1000;
  display: flex;
  flex-direction: column;
  width: min(20rem, calc(100vw - 2rem));
  overflow: hidden;
  border: 1px solid var(--p-surface-200);
  border-radius: 0.85rem;
  background: var(--p-surface-0);
  box-shadow: var(--p-overlay-popover-shadow);
}

.p-dark .upload-widget {
  border-color: var(--p-surface-700);
  background: var(--p-surface-900);
}

.upload-widget-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.65rem 0.85rem;
  border-bottom: 1px solid var(--p-surface-200);
  background: var(--p-surface-50);
}

.p-dark .upload-widget-header {
  border-color: var(--p-surface-700);
  background: var(--p-surface-800);
}

.upload-widget-title {
  min-width: 0;
  color: var(--p-text-color);
  font-size: 0.875rem;
  font-weight: 700;
}

.upload-widget-actions,
.upload-row,
.upload-status {
  display: flex;
  align-items: center;
}

.upload-widget-actions {
  flex-shrink: 0;
  gap: 0.125rem;
}

.upload-list {
  display: grid;
  gap: 0.5rem;
  max-height: 16rem;
  overflow-y: auto;
  padding: 0.5rem;
}

.upload-item {
  display: grid;
  gap: 0.4rem;
  padding: 0.55rem;
  border: 1px solid var(--p-surface-100);
  border-radius: 0.65rem;
  background: var(--p-surface-50);
}

.p-dark .upload-item {
  border-color: var(--p-surface-700);
  background: var(--p-surface-800);
}

.upload-row {
  justify-content: space-between;
  gap: 0.5rem;
}

.upload-name {
  min-width: 0;
  overflow: hidden;
  color: var(--p-text-color);
  font-size: 0.75rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.upload-status {
  flex-shrink: 0;
  gap: 0.125rem;
}

.upload-status-text {
  color: var(--p-text-muted-color);
  font-size: 0.625rem;
  font-weight: 700;
}

.upload-status-text.uploading {
  color: var(--p-primary-color);
}

.success-icon {
  color: var(--p-green-500);
}

.error-icon,
.upload-error {
  color: var(--p-red-500);
}

.upload-progress-track {
  height: 0.35rem;
  overflow: hidden;
  border-radius: 999px;
  background: var(--p-surface-200);
}

.p-dark .upload-progress-track {
  background: var(--p-surface-700);
}

.upload-progress-bar {
  height: 100%;
  border-radius: inherit;
  background: var(--p-primary-color);
  transition: width 0.25s ease;
}

.upload-progress-bar.success {
  background: var(--p-green-500);
}

.upload-progress-bar.error {
  background: var(--p-red-500);
}

.upload-error {
  font-size: 0.675rem;
  line-height: 1.25;
}

@media (max-width: 760px) {
  .upload-widget {
    right: 0.75rem;
    bottom: 0.75rem;
    width: calc(100vw - 1.5rem);
  }
}
</style>
