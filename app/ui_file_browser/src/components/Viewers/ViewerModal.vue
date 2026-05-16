<script setup>
import { ref, onMounted, onUnmounted, computed, watch } from 'vue';
import { useTranslation } from 'i18next-vue';
import Button from 'primevue/button';
import Tooltip from 'primevue/tooltip';
import CodeViewer from './CodeViewer.vue';
import PdfViewer from './PdfViewer.vue';
import VideoViewer from './VideoViewer.vue';
import ImageViewer from './ImageViewer.vue';
import PhotopeaViewer from './PhotopeaViewer.vue';
import WopiViewer from './WopiViewer.vue';
import AudioViewer from './AudioViewer.vue';
import GenericViewer from './GenericViewer.vue';
import MarkdownViewer from './MarkdownViewer.vue';

const props = defineProps({
  file: Object,
  apiBase: String,
  hasNext: Boolean,
  hasPrev: Boolean,
  currentDir: String
});

const emit = defineEmits(['close', 'next', 'prev']);

const { t } = useTranslation();
const vTooltip = Tooltip;

const copied = ref(false);
const isFullscreen = ref(false);
const videoPlaybackUrl = ref('');
const videoPlaybackType = ref('');
const videoPlaybackLoading = ref(false);
const videoPlaybackError = ref('');
let videoPlaybackRequest = 0;

const copyPath = async () => {
  try {
    await navigator.clipboard.writeText(props.file.path);
  } catch {
    // Fallback for insecure contexts
    const ta = document.createElement('textarea');
    ta.value = props.file.path;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  } finally {
    copied.value = true;
    setTimeout(() => { copied.value = false; }, 1500);
  }
};

const handleKeydown = (e) => {
  // Only trigger if not typing in an input/textarea (like Monaco editor)
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
  
  if (e.key === 'ArrowRight' && props.hasNext) {
    emit('next');
  } else if (e.key === 'ArrowLeft' && props.hasPrev) {
    emit('prev');
  } else if (e.key === 'Escape') {
    emit('close');
  }
};

onMounted(() => {
  window.addEventListener('keydown', handleKeydown);
});

onUnmounted(() => {
  videoPlaybackRequest++;
  if (isVideo.value) {
    fetch(`${props.apiBase}/file/playback/stop`, { method: 'POST', keepalive: true }).catch(() => {});
  }
  window.removeEventListener('keydown', handleKeydown);
});

const extension = computed(() => {
  if (!props.file.name.includes('.')) return '';
  return props.file.name.split('.').pop().toLowerCase();
});

const isMarkdown = computed(() => extension.value === 'md');
const isCode = computed(() => !isMarkdown.value && ['js', 'ts', 'vue', 'py', 'json', 'txt', 'html', 'css', 'go', 'yaml', 'yml', 'ini', 'config', 'cfg', 'toml', 'env', 'sh', 'bash', 'xml', 'sql', 'dockerfile', 'makefile', 'log', 'csv', 'rs', 'rb', 'php', 'java', 'c', 'cpp', 'h', 'hpp', 'swift', 'kt', 'r', 'lua', 'pl', 'ex', 'exs', 'zig', 'nim', 'conf', 'properties'].includes(extension.value));
const isPdf = computed(() => ['pdf'].includes(extension.value));
const isVideo = computed(() => ['mp4', 'm4v', 'mov', 'webm', 'ogg', 'ogv', 'mkv', 'avi', 'wmv', 'flv', 'mpeg', 'mpg', '3gp', '3g2', 'ts', 'm2ts', 'mts'].includes(extension.value));
const isImage = computed(() => ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg'].includes(extension.value));
const isPhotopea = computed(() => ['psd', 'ai', 'xd', 'sketch', 'xcf'].includes(extension.value));
const isOffice = computed(() => ['doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'ods', 'odp'].includes(extension.value));
const isAudio = computed(() => ['mp3', 'wav', 'ogg', 'flac', 'aac', 'm4a'].includes(extension.value));

const fileUrl = computed(() => {
  return `${props.apiBase}/file/content?path=${encodeURIComponent(props.file.path)}`;
});

const loadVideoPlayback = async () => {
  if (!isVideo.value) return;

  const requestId = ++videoPlaybackRequest;

  videoPlaybackLoading.value = true;
  videoPlaybackError.value = '';
  videoPlaybackUrl.value = '';
  videoPlaybackType.value = '';

  try {
    const res = await fetch(`${props.apiBase}/file/playback/start?path=${encodeURIComponent(props.file.path)}`);
    if (!res.ok) throw new Error(`Video stream preparation failed (${res.status})`);

    let playback = await res.json();
    while (playback.status === 'processing' || playback.status === 'idle') {
      await new Promise(resolve => setTimeout(resolve, 1500));
      if (requestId !== videoPlaybackRequest) return;

      const statusRes = await fetch(`${props.apiBase}/file/playback/status`);
      if (!statusRes.ok) throw new Error(`Video stream preparation failed (${statusRes.status})`);
      playback = await statusRes.json();
    }

    if (requestId !== videoPlaybackRequest) return;
    if (playback.status !== 'ready') throw new Error(playback.error || 'Video stream preparation failed');

    videoPlaybackType.value = playback.type;
    videoPlaybackUrl.value = playback.url.startsWith('http')
      ? playback.url
      : `${props.apiBase}/${playback.url.replace(/^\/+/, '')}`;
  } catch (err) {
    if (requestId !== videoPlaybackRequest) return;
    videoPlaybackError.value = err.message || 'Failed to prepare video stream';
  } finally {
    if (requestId !== videoPlaybackRequest) return;
    videoPlaybackLoading.value = false;
  }
};

watch(() => props.file.path, loadVideoPlayback, { immediate: true });

const handleBackdropClick = (event) => {
  if (event.target.classList.contains('viewer-backdrop')) emit('close');
};
</script>

<template>
  <Teleport to="body">
    <div
      class="viewer-backdrop"
      :class="{ fullscreen: isFullscreen }"
      @click="handleBackdropClick"
    >
      <div class="viewer-panel" :class="{ fullscreen: isFullscreen }">
        <div class="viewer-header">
          <div class="viewer-title">
            <span>{{ file.name }}</span>
            <Button
              :icon="copied ? 'pi pi-check' : 'pi pi-copy'"
              text
              rounded
              size="small"
              severity="secondary"
              @click="copyPath"
              v-tooltip="copied ? t('copied') : t('copy_path')"
              :aria-label="copied ? t('copied') : t('copy_path')"
            />
          </div>

          <div class="viewer-nav">
            <Button
              icon="pi pi-chevron-left"
              text
              rounded
              severity="secondary"
              :disabled="!hasPrev"
              @click="emit('prev')"
              v-tooltip="t('previous_file')"
              :aria-label="t('previous_file')"
            />
            <Button
              icon="pi pi-chevron-right"
              text
              rounded
              severity="secondary"
              :disabled="!hasNext"
              @click="emit('next')"
              v-tooltip="t('next_file')"
              :aria-label="t('next_file')"
            />
          </div>

          <div class="viewer-file-actions">
            <Button
              as="a"
              :href="fileUrl"
              target="_blank"
              download
              icon="pi pi-download"
              text
              rounded
              severity="secondary"
              v-tooltip="t('download')"
              :aria-label="t('download')"
            />
            <Button
              class="fullscreen-toggle"
              :icon="isFullscreen ? 'pi pi-window-minimize' : 'pi pi-window-maximize'"
              text
              rounded
              severity="secondary"
              @click="isFullscreen = !isFullscreen"
              v-tooltip="isFullscreen ? t('windowed') : t('fullscreen')"
              :aria-label="isFullscreen ? t('windowed') : t('fullscreen')"
            />
            <Button
              icon="pi pi-times"
              text
              rounded
              severity="danger"
              @click="emit('close')"
              v-tooltip="t('close')"
              :aria-label="t('close')"
            />
          </div>
        </div>

        <div class="viewer-content">
          <MarkdownViewer
            v-if="isMarkdown"
            :key="fileUrl"
            :file-url="fileUrl"
            :current-dir="currentDir"
            :api-base="apiBase"
          />
          <CodeViewer
            v-else-if="isCode"
            :key="fileUrl"
            :file-url="fileUrl"
            :language="extension"
          />
          <PdfViewer v-else-if="isPdf" :key="fileUrl" :file-url="fileUrl" />
          <template v-else-if="isVideo">
            <div v-if="videoPlaybackLoading" class="viewer-status">
              Preparing compatible video stream...
            </div>
            <div v-else-if="videoPlaybackError" class="viewer-status viewer-error">
              {{ videoPlaybackError }}
            </div>
            <VideoViewer
              v-else
              :key="videoPlaybackUrl"
              :file-url="videoPlaybackUrl"
              :type="videoPlaybackType"
            />
          </template>
          <ImageViewer
            v-else-if="isImage"
            :key="fileUrl"
            :file-url="fileUrl"
            :file-name="file.name"
          />
          <PhotopeaViewer v-else-if="isPhotopea" :key="fileUrl" :file-url="fileUrl" />
          <WopiViewer v-else-if="isOffice" :key="fileUrl" :file="file" />
          <AudioViewer
            v-else-if="isAudio"
            :key="fileUrl"
            :file-url="fileUrl"
            :file-name="file.name"
          />
          <GenericViewer v-else :key="fileUrl" :file="file" :file-url="fileUrl" />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.viewer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1100;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 2rem;
  background: color-mix(in srgb, black 40%, transparent);
}

.viewer-backdrop.fullscreen {
  padding: 0;
}

.viewer-panel {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 72rem;
  height: 90vh;
  height: 90dvh;
  overflow: hidden;
  border: 1px solid var(--p-surface-800);
  border-radius: var(--p-border-radius-xl);
  background: var(--p-surface-950);
  color: var(--p-surface-0);
  box-shadow: var(--p-overlay-modal-shadow);
}

.viewer-panel.fullscreen {
  width: 100vw;
  max-width: none;
  height: 100vh;
  height: 100dvh;
  border-radius: 0;
}

.viewer-header {
  display: grid;
  align-items: center;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  gap: 1rem;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--p-surface-800);
  background: var(--p-surface-950);
}

.viewer-title,
.viewer-file-actions,
.viewer-nav {
  display: flex;
  align-items: center;
}

.viewer-title {
  justify-self: start;
  min-width: 0;
  gap: 0.5rem;
}

.viewer-title span {
  overflow: hidden;
  color: var(--p-surface-100);
  font-size: 1rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.viewer-file-actions {
  justify-self: end;
  gap: 0.25rem;
}

.viewer-nav {
  justify-self: center;
  gap: 0.125rem;
  padding: 0.125rem;
  border: 1px solid var(--p-surface-800);
  border-radius: var(--p-border-radius-md);
  background: var(--p-surface-900);
}

.viewer-content {
  position: relative;
  flex: 1;
  min-height: 0;
  width: 100%;
  overflow: hidden;
  background: color-mix(in srgb, black 50%, transparent);
}

.viewer-status {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  padding: 1.5rem;
  color: var(--p-surface-300);
  text-align: center;
}

.viewer-error {
  color: var(--p-red-300);
}

@media (max-width: 760px) {
  .viewer-backdrop {
    padding: 0;
  }

  .viewer-panel {
    max-width: none;
    height: 100vh;
    height: 100dvh;
    border-radius: 0;
  }

  .viewer-header {
    grid-template-columns: 1fr auto;
    gap: 0.75rem;
  }

  .viewer-title {
    grid-column: 1 / -1;
  }

  .viewer-nav {
    justify-self: start;
  }

  .fullscreen-toggle {
    display: none;
  }
}
</style>
