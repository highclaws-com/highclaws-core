import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const cdnPrefix = process.env.VITE_CDN_PREFIX || '.'
process.env.VITE_CDN_PREFIX = cdnPrefix

export default defineConfig({
  base: `${cdnPrefix}/`,
  plugins: [
    vue()
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  server: {
    port: 3000,
    host: true
  },
  build: {
    target: 'es2015',
    outDir: 'dist',
    minify: 'esbuild',
    rollupOptions: {
      // Vite supports multiple Rollup entry points, each emitted as an independent bundle.
      input: {
        index: fileURLToPath(new URL('./index.html', import.meta.url)),
        notice: fileURLToPath(new URL('./src/notice.js', import.meta.url))
      },
      output: {
        entryFileNames: 'assets/[name].js',
        chunkFileNames: 'assets/[name].js',
        assetFileNames: 'assets/[name][extname]'
      }
    }
  }
})
