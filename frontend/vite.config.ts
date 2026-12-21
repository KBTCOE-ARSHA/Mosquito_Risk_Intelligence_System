import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  // Server-only settings: upstream URLs and credentials do not belong in the browser bundle.
  const env = loadEnv(mode, '.', ['STORAGE_API_TARGET', 'CHATBOT_LOCAL_TARGET']);
  const storage = env.STORAGE_API_TARGET || 'http://127.0.0.1:8091';
  // Local development can use Windows Chatbot independently of the Ubuntu storage tunnel.
  const chatbot = env.CHATBOT_LOCAL_TARGET || '';
  const proxy = {
    '^/api(?:/|$)': { target: storage, rewrite: (path: string) => path.replace(/^\/api(?=\/|$)/, '') },
    ...Object.fromEntries(['ui', 'dashboard', 'static', 'ask', 'auth', 'reports', 'hotspot-candidates',
      'operational', 'public', 'hotspots', 'health'].map(path => [`^/${path}(?:/|\\?|$)`, {
        target: chatbot || storage,
        rewrite: (requestPath: string) => chatbot ? requestPath : `/chatbot${requestPath}`,
      }])),
  };
  return {
    // Concurrent regression servers must not rename the same dependency cache on Windows.
    cacheDir: `node_modules/.vite/${mode}`,
    plugins: [react()],
    server: {
      port: process.platform === 'win32' ? 15173 : 5173,
      proxy,
    },
    preview: { proxy },
  };
});
