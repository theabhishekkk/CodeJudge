import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  // The code editor is one large chunk that only loads on pages showing code.
  build: { chunkSizeWarningLimit: 900 },
  server: {
    port: 5173,
    host: '0.0.0.0',
  },
  preview: {
    port: 4173,
  },
});
