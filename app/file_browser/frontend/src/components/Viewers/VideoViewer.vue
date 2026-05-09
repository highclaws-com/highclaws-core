<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue';
import Artplayer from 'artplayer';
import Hls from 'hls.js';

const props = defineProps({
  fileUrl: String,
  type: String
});

const artRef = ref(null);
let art = null;
let hls = null;

onMounted(() => {
  if (artRef.value) {
    art = new Artplayer({
      container: artRef.value,
      url: props.fileUrl,
      type: props.type,
      volume: 0.5,
      isLive: false,
      muted: false,
      autoplay: true,
      pip: true,
      autoSize: true,
      autoMini: true,
      screenshot: true,
      setting: true,
      loop: true,
      flip: true,
      playbackRate: true,
      aspectRatio: true,
      fullscreen: true,
      fullscreenWeb: true,
      subtitleOffset: true,
      miniProgressBar: true,
      mutex: true,
      backdrop: true,
      playsInline: true,
      airplay: true,
      theme: '#23ade5',
      customType: {
        m3u8: (video, url) => {
          if (Hls.isSupported()) {
            if (hls) hls.destroy();
            hls = new Hls({
              startPosition: 0,
              maxBufferLength: 60,
              maxMaxBufferLength: 120,
            });
            hls.loadSource(url);
            hls.attachMedia(video);
            hls.on(Hls.Events.MANIFEST_PARSED, () => {
              video.currentTime = 0;
            });
          } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
            video.src = url;
            video.addEventListener('loadedmetadata', () => {
              video.currentTime = 0;
            }, { once: true });
          }
        },
      },
    });
  }
});

onBeforeUnmount(() => {
  if (hls) {
    hls.destroy();
    hls = null;
  }
  if (art) {
    art.destroy(false);
  }
});
</script>

<template>
  <div class="h-full w-full bg-black relative">
    <div ref="artRef" class="w-full h-full absolute inset-0"></div>
  </div>
</template>
