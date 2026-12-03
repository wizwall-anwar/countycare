import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { resolve } from 'path';

// Build the React islands into Django's static tree with stable filenames,
// so templates can reference them with {% static 'frontend/main.js' %}.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: resolve(__dirname, '../core/static/frontend'),
    emptyOutDir: true,
    rollupOptions: {
      input: resolve(__dirname, 'src/main.jsx'),
      output: {
        entryFileNames: 'main.js',
        assetFileNames: 'main.[ext]',
        chunkFileNames: '[name].js',
      },
    },
  },
});
