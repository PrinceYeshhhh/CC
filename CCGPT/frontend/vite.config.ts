import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'
import { fileURLToPath } from 'url'
import { analyzer } from 'vite-bundle-analyzer'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  // Load env from frontend dir (not cwd) so .env.local is always found
  const env = loadEnv(mode, __dirname, '')
  const target = env.VITE_API_URL || 'http://127.0.0.1:8000'
  return ({
  plugins: [
    react(),
    // Add bundle analyzer in development
    mode === 'analyze' && analyzer({
      analyzerMode: 'server',
      analyzerPort: 8888,
      openAnalyzer: true,
    })
  ].filter(Boolean),
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src')
    }
  },
  server: {
    port: 5173,
    host: true,
    proxy: {
      '/api': {
        target,
        changeOrigin: true,
        secure: false,
        ws: true,
        configure: (proxy) => {
          proxy.on('proxyReq', () => {})
          proxy.on('error', (err, _req, _res) => {
            console.warn('[Vite proxy] Backend unreachable at', target, '-', err.message)
          })
        },
      },
      '/ws': {
        target,
        changeOrigin: true,
        ws: true,
        secure: false,
      },
    }
  },
  build: {
    outDir: 'dist',
    // Production: no source maps (smaller build, security). Use analyze mode for source maps.
    sourcemap: mode === 'analyze',
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['react', 'react-dom'],
          charts: ['recharts'],
          ui: ['@radix-ui/react-accordion', '@radix-ui/react-dialog', '@radix-ui/react-label', '@radix-ui/react-progress', '@radix-ui/react-select', '@radix-ui/react-tabs'],
          forms: ['react-hook-form', '@hookform/resolvers', 'zod'],
          utils: ['axios', 'date-fns', 'clsx', 'tailwind-merge', 'class-variance-authority'],
        }
      }
    }
  },
  optimizeDeps: {
    include: ['react', 'react-dom', 'axios']
  }
  })
})
