import { Agent } from 'node:http';
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // Build-time only. Neither storage nor a server response selects a test data source.
  define: { __C360_TEST_FIXTURE__: false },
  server: {
    port: 5173,
    host: 'localhost',
    proxy: {
      '/api': {
        target: loadEnv(mode, process.cwd(), 'VITE_API_PROXY_TARGET').VITE_API_PROXY_TARGET || 'http://127.0.0.1:8001',
        changeOrigin: false,
        agent: new Agent({ keepAlive: true, maxSockets: 16, maxFreeSockets: 8, timeout: 90_000 }),
        proxyTimeout: 90_000,
      },
    },
  },
}));
