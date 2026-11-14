<template>
  <canvas ref="canvas" class="beach-canvas" aria-hidden="true" />
</template>

<script setup lang="ts">
// Footer beach in three.js: a bumpy sand slope on the right, sea on the left
// whose waves roll in toward the sand and run up it. three.js is fetched only
// after the page has loaded and the browser is idle, so it never delays the
// content above; the animation runs only while the footer is on screen.
import { onMounted, onUnmounted, ref, watch } from "vue";

const props = defineProps<{ isDark: boolean }>();
// Emitted when the beach can't be drawn, so the footer can show something else
const emit = defineEmits<{ fail: [] }>();
const canvas = ref<HTMLCanvasElement>();

type Beach = Awaited<ReturnType<typeof createBeach>>;
let beach: Promise<Beach> | undefined;
let io: IntersectionObserver | undefined;
let visible = false;
let unmounted = false;

const whenIdle = (fn: () => void) =>
  "requestIdleCallback" in window
    ? requestIdleCallback(fn, { timeout: 3000 })
    : setTimeout(fn, 1000);

function load() {
  if (unmounted) return;
  beach = createBeach(canvas.value!, props.isDark);
  // three.js failed to download or the renderer couldn't start
  beach.then(
    (b) => !unmounted && b.run(visible),
    () => {
      beach = undefined;
      emit("fail");
    },
  );
}

onMounted(() => {
  // three.js needs WebGL2; give up at once rather than download it for nothing
  if (!document.createElement("canvas").getContext("webgl2")) {
    emit("fail");
    return;
  }
  io = new IntersectionObserver(
    ([entry]) => {
      visible = entry.isIntersecting;
      beach?.then((b) => !unmounted && b.run(visible));
    },
    { rootMargin: "200px" },
  );
  io.observe(canvas.value!);
  const start = () => whenIdle(load);
  if (document.readyState === "complete") start();
  else addEventListener("load", start, { once: true });
});

watch(
  () => props.isDark,
  (dark) => beach?.then((b) => b.theme(dark)),
);

onUnmounted(() => {
  unmounted = true;
  io?.disconnect();
  beach?.then((b) => b.dispose());
});

// Sand rises to the right, then levels off so the now much wider plane
// doesn't turn into a cliff; a few uneven sines make it lumpy
const sandHeight = (x: number, z: number) =>
  0.09 * Math.min(x, 10) +
  0.12 * Math.sin(0.9 * x + 1.7 * z) +
  0.08 * Math.sin(2.3 * x - 0.6 * z + 1) +
  0.05 * Math.sin(3.7 * z + 0.4 * x);

async function createBeach(el: HTMLCanvasElement, dark: boolean) {
  const THREE = await import("three");
  const renderer = new THREE.WebGLRenderer({ canvas: el, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
  camera.position.set(0, 4, 12);
  camera.lookAt(0, 0, 0);
  const hemi = new THREE.HemisphereLight();
  const sun = new THREE.DirectionalLight();
  sun.position.set(-3, 5, 4);
  scene.add(hemi, sun);

  // Reaches far back (z from -48 to 8) and wide, so the sea runs up to the horizon
  // instead of ending partway up the canvas
  const plane = () =>
    new THREE.PlaneGeometry(200, 56, 300, 80).rotateX(-Math.PI / 2).translate(0, 0, -20);

  const sandGeo = plane();
  const sp = sandGeo.attributes.position;
  for (let i = 0; i < sp.count; i++) sp.setY(i, sandHeight(sp.getX(i), sp.getZ(i)));
  const sandMat = new THREE.MeshStandardMaterial({ roughness: 1, flatShading: true });

  const waterGeo = plane();
  const wp = waterGeo.attributes.position;
  const colors = new THREE.BufferAttribute(new Float32Array(wp.count * 3), 3);
  waterGeo.setAttribute("color", colors);
  const waterMat = new THREE.MeshStandardMaterial({
    vertexColors: true,
    roughness: 0.3,
    flatShading: true,
    transparent: true,
    opacity: 0.92,
  });
  scene.add(new THREE.Mesh(sandGeo, sandMat), new THREE.Mesh(waterGeo, waterMat));

  let running = false;
  const sea = new THREE.Color();
  const foam = new THREE.Color();
  const c = new THREE.Color();

  function theme(dark: boolean) {
    // Day: warm sand under sunlight. Night: the same sand, grey under a cool dim moon
    sandMat.color.set(dark ? "#8f8a7c" : "#e6cf9c");
    sea.set(dark ? "#1b3a63" : "#2f9fd6");
    foam.set(dark ? "#9fb6d6" : "#ffffff");
    hemi.color.set(dark ? "#6c7fb8" : "#ffffff");
    hemi.groundColor.set(dark ? "#1a1f33" : "#c9a97a");
    hemi.intensity = dark ? 0.7 : 1.6;
    sun.color.set(dark ? "#b9c8ff" : "#fff1d6");
    sun.intensity = dark ? 0.8 : 2.2;
    if (!running) frame(0);
  }

  function frame(ms: number) {
    const t = ms / 1000;
    // Sea level surges up and down at two uneven rates, so the water runs up the slope
    const surge = 0.25 * Math.sin(t * 0.5) + 0.12 * Math.sin(t * 1.31 + 1);
    for (let i = 0; i < wp.count; i++) {
      const x = wp.getX(i);
      const z = wp.getZ(i);
      // Wave fronts travel toward the sand (+x); a wobbling phase along z bends them into
      // rounded, uneven lobes. A small cross ripple runs along the surface.
      const wave = 0.12 * Math.sin(1.2 * x - 1.6 * t + 0.8 * Math.sin(0.7 * z + 0.3 * t));
      const y = surge + wave + 0.05 * Math.sin(2.1 * z + 1.1 * t + 0.5 * x);
      wp.setY(i, y);
      // Foam where the water is shallow over the sand, and on the wave crests
      const shallow = 1 - (y - sandHeight(x, z)) / 0.25;
      const f = Math.min(1, Math.max(0, shallow, (wave - 0.08) / 0.04));
      c.copy(sea).lerp(foam, f);
      colors.setXYZ(i, c.r, c.g, c.b);
    }
    wp.needsUpdate = colors.needsUpdate = true;
    renderer.render(scene, camera);
  }

  const resize = new ResizeObserver(() => {
    const { clientWidth: w, clientHeight: h } = el;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    if (!running) frame(0);
  });
  resize.observe(el);
  theme(dark);

  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  return {
    theme,
    run(on: boolean) {
      running = on && !still;
      renderer.setAnimationLoop(running ? frame : null);
    },
    dispose() {
      renderer.setAnimationLoop(null);
      resize.disconnect();
      [sandGeo, waterGeo, sandMat, waterMat, renderer].forEach((o) => o.dispose());
    },
  };
}
</script>

<style scoped>
/* Covers the footer and rises 72px above it. The top 72px fades a little into the sky:
   the sand keeps 40% at the very top, and a second layer adds back most of the sea
   on the left (masks add up), so the sea keeps about 85% */
.beach-canvas {
  position: absolute;
  top: -72px;
  left: 0;
  display: block;
  width: 100%;
  height: calc(100% + 72px);
  pointer-events: none;
  mask-image:
    linear-gradient(rgb(0 0 0 / 0.05), #000 100px),
    linear-gradient(to right, rgb(0 0 0 / 0.1) 55%, transparent 50%);
}
</style>
