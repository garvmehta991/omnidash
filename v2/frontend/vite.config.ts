import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:5001',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://127.0.0.1:5001',
        ws: true,
      },
      '/vault': {
        target: 'http://127.0.0.1:5001',
        changeOrigin: true,
      },
      '/calendar.ics': {
        target: 'http://127.0.0.1:5001',
        changeOrigin: true,
      },
      '/healthz': {
        target: 'http://127.0.0.1:5001',
        changeOrigin: true,
      },
    },
  },
  build: {
    target: 'esnext',
    outDir: 'dist',
    assetsInlineLimit: 4096,
  },
});
