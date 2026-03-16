import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  base: process.env.VITE_UI_BASE || '/',
  plugins: [
    vue(),
    tailwindcss()
  ],
})
