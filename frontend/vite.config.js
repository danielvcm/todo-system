import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { resolve } from 'node:path';
export default defineConfig({
    plugins: [react()],
    base: '/local/todo-system/',
    build: {
        rollupOptions: {
            input: {
                index: resolve(__dirname, 'index.html'),
                panel: resolve(__dirname, 'src/panel.tsx')
            },
            output: {
                entryFileNames: function (chunk) {
                    return chunk.name === 'panel' ? 'panel.js' : 'assets/[name]-[hash].js';
                }
            }
        }
    },
    test: {
        environment: 'jsdom',
        globals: true,
        setupFiles: './src/test/setup.ts'
    }
});
