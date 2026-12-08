import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath, URL } from 'node:url'

// Derlenen arayüz Python paketinin içine gider: aula87/resources/ui_dist (pywebview oradan açar).
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      // sahte arka uç klavye haritasını ve hazır sahneleri Python paketinden okur (tek kaynak)
      '@res': fileURLToPath(new URL('../backend/aula87/resources', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    fs: { allow: ['..'] },
    // geliştirme köprüsü (python -m aula87 --serve): tarayıcıda gerçek Python motoru
    // port tutuluysa iki tarafta da AULA87_DEV_PORT ile değişir
    proxy: { '/api': { target: `http://127.0.0.1:${process.env.AULA87_DEV_PORT || 8765}`, changeOrigin: true } },
  },
  build: {
    outDir: fileURLToPath(new URL('../backend/aula87/resources/ui_dist', import.meta.url)),
    emptyOutDir: true,
    target: 'chrome120',
    chunkSizeWarningLimit: 1500,
  },
})
