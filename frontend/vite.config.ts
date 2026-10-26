import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Same routing as deploy/Caddyfile: /api/* is stripped; the chatbot's own routes pass through.
const backend = 'http://127.0.0.1:8091';
const proxy = {
  '/api': { target: backend, rewrite: (path: string) => path.replace(/^\/api/, '') },
  ...Object.fromEntries(['/ui', '/dashboard', '/static', '/ask', '/auth', '/reports', '/hotspot-candidates',
    '/operational', '/public', '/hotspots', '/health'].map(path => [path, backend])),
};

export default defineConfig(({ mode }) => ({
  // Concurrent regression servers must not rename the same dependency cache on Windows.
  cacheDir: `node_modules/.vite/${mode}`,
  plugins: [react()],
  server: {
    port: 5173,
    proxy,
  },
  preview: { proxy },
}));
