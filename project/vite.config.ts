import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The React app calls relative /api/* URLs; in development Vite proxies them to FastAPI.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    strictPort: true,
    open: false,
    proxy: {
      '/api': {
        target: process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});
