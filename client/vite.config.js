import { createLogger, defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { resolve } from 'path'
import { readFileSync } from 'fs'
import { visualizer } from 'rollup-plugin-visualizer'
import { createDevProxyDiagnostics } from './devProxyDiagnostics.js'

// Read root package.json for app version (one level up from client/)
// Falls back to '0.0.0' in Docker where only client/ is in the build context
let appVersion = '0.0.0'
try {
  const rootPkg = JSON.parse(readFileSync(resolve(process.cwd(), '..', 'package.json'), 'utf-8'))
  appVersion = rootPkg.version
} catch { /* Docker build - root package.json not available */ }

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // Load env from parent directory (root .env) for local development
  const fileEnv = loadEnv(mode, resolve(process.cwd(), '..'), '')

  // In Docker, env vars are set via ENV in Dockerfile, accessible via process.env
  // Priority: process.env (Docker) > fileEnv (local .env) > defaults
  const getEnv = (key, defaultValue = '') => {
    return process.env[key] || fileEnv[key] || defaultValue
  }

  // Ports come from the env layering (process env from the CLI, else the
  // repo .env loaded above). No numeric fallbacks in code: the canonical
  // defaults live in .env.template.
  const requireEnv = (key) => {
    const value = getEnv(key)
    if (!value) throw new Error(`${key} is not set - defaults live in .env.template (copy to .env)`)
    return value
  }

  // APP_VERSION: from root package.json locally, or VITE_APP_VERSION build arg in Docker
  const version = getEnv('VITE_APP_VERSION', '') || appVersion

  // Bundle visualizer: set ANALYZE=1 to emit dist/stats.html alongside the
  // normal build output. Zero cost when ANALYZE is unset — the plugin is
  // simply not added to the plugin chain. See docs-internal/credentials_scaling
  // for bundle-budget targets (main < 200 KB gz, per-panel < 50 KB gz).
  const analyze = !!getEnv('ANALYZE', '')

  // React Compiler 1.0 — auto-memoization. Scoped to the credentials
  // module first (Phase 7.5 of the credentials-scaling plan) so any perf
  // regressions are isolated from the rest of the app. Expand the
  // `sources` predicate module-by-module as each area is verified.
  //
  // Ref: docs-internal/credentials_scaling/research_react_stack.md
  //      docs-internal/platform_refactor/PLATFORM_REFACTOR_RFC.md Phase 7.5
  // Phase 7: broadened from credentials-only to the whole src/ now that
  // antd is retired. Exclude node_modules and the generated shadcn ui/
  // files (they don't benefit from the compiler and it can confuse CVA).
  const reactCompilerConfig = {
    target: '19',
    sources: (filename) => {
      if (typeof filename !== 'string') return false
      const normalized = filename.replace(/\\/g, '/')
      if (!normalized.includes('/src/')) return false
      if (normalized.includes('/src/components/ui/')) return false
      return true
    },
  }

  const proxyDiagnostics = createDevProxyDiagnostics(createLogger())

  return {
    customLogger: proxyDiagnostics.logger,
    plugins: [
      tailwindcss(),
      react({
        babel: {
          plugins: [
            ['babel-plugin-react-compiler', reactCompilerConfig],
          ],
        },
      }),
      ...(analyze
        ? [
            visualizer({
              filename: 'dist/stats.html',
              gzipSize: true,
              brotliSize: true,
              template: 'treemap',
              sourcemap: true,
            }),
          ]
        : []),
    ],
    // Expose VITE_ prefixed env vars to client code via import.meta.env
    define: {
      __APP_VERSION__: JSON.stringify(version),
      'import.meta.env.VITE_PYTHON_SERVICE_URL': JSON.stringify(getEnv('VITE_PYTHON_SERVICE_URL', '')),
      'import.meta.env.VITE_WHATSAPP_SERVICE_URL': JSON.stringify(getEnv('VITE_WHATSAPP_SERVICE_URL', '')),
      'import.meta.env.VITE_ANDROID_RELAY_URL': JSON.stringify(getEnv('VITE_ANDROID_RELAY_URL', '')),
    },
    resolve: {
      // Compiler hooks and React DOM must share one React dispatcher, even
      // when Bun's isolated or linked packages contain another React copy.
      dedupe: ['react', 'react-dom'],
      alias: {
        '@': resolve(process.cwd(), 'src'),
      },
    },
    server: {
      port: parseInt(requireEnv('VITE_CLIENT_PORT')),
      strictPort: false,
      host: true,
      // Same-origin dev: the app lives at the canonical port (5678) in
      // dev AND prod. Vite forwards the backend-owned prefixes to
      // uvicorn (5679 in dev via .env.dev); production has no Vite —
      // uvicorn serves the SPA itself on 5678. Keeps OAuth callback
      // URLs (…:5678/api/...) valid in both modes and removes the
      // cross-origin dependence in dev.
      //
      // changeOrigin MUST stay false: the backend derives OAuth redirect
      // URIs from the incoming Host header (services/oauth_utils.get_base_url
      // -> websocket.base_url). changeOrigin:true would rewrite Host to the
      // proxy target (localhost:5679), so the derived redirect URI would be
      // :5679 — breaking the browser-facing :5678 callback the OAuth app is
      // registered with (e.g. Microsoft AADSTS50011 redirect-URI mismatch).
      // Preserving the original Host keeps the :5678 callback correct.
      //
      // /.well-known goes to the backend too, which answers 404 there: an MCP
      // client refused at /mcp looks under it for sign-in metadata, and
      // must not be handed the app's page.
      proxy: Object.fromEntries(
        ['/api', '/ws', '/webhook', '/health', '/mcp', '/.well-known'].map((prefix) => [
          prefix,
          {
            target: `http://localhost:${requireEnv('PYTHON_BACKEND_PORT')}`,
            changeOrigin: false,
            ws: prefix === '/ws',
            configure: prefix === '/ws' ? proxyDiagnostics.configureWebSocketProxy : undefined,
          },
        ])
      ),
    },
    optimizeDeps: {
      // `company dev --force` sets VITE_FORCE to re-run dependency
      // pre-bundling — Vite's own recovery for "Outdated Optimize Dep"
      // (equivalent to `vite --force`, which can't be threaded through
      // the `bun run client:start` -> `bun --cwd=client run start`
      // indirection as an argv flag).
      force: !!getEnv('VITE_FORCE', ''),
      // Pre-bundle the heavy deps reached through lazily-loaded panels
      // (chat/markdown stack, canvas) so a late discovery can't trigger
      // a mid-session re-optimization — the root cause of the
      // "Outdated Optimize Dep" 504 (vitejs/vite#14284).
      include: [
        'reactflow',
        'react-markdown',
        'remark-gfm',
        'remark-breaks',
        'prismjs',
        'react-simple-code-editor',
        '@uiw/react-json-view',
        // Normal mode's orb loads three lazily on first view.
        'three',
      ],
    },
    build: {
      // ES2022 unlocks native `findLast`, optional-chaining-assignment,
      // class-fields without polyfills. Browser baseline: Chrome 94+,
      // Firefox 93+, Safari 15.4+ — within React 19 / Tailwind 4's range.
      target: 'es2022',
      // Lowered from 1500 KB once manualChunks splits out the heavy libs.
      // 850 KB sits above the largest chunk today: `vendor-icons`, all of
      // lucide-react at about 630 KB raw, whole because `lucide:<Name>`
      // icons are looked up by name at run time. The cap still catches new
      // chunk bloat in the entry / route bundles.
      chunkSizeWarningLimit: 850,
      // Emit sourcemaps only when running the bundle analyzer so the
      // visualizer can attribute bytes to source files accurately.
      // Skipped in normal production builds to keep build time down.
      sourcemap: analyze,
      rollupOptions: {
        // Rollup warns when a comment mentions `@__PURE__` where it cannot
        // attach the annotation, then drops the comment. zod 4.6 has two
        // such comments, in prose. There is nothing to act on in a
        // dependency; the same warning from src/ still prints.
        onwarn(warning, warn) {
          if (warning.code === 'INVALID_ANNOTATION' && warning.id?.includes('node_modules')) return
          warn(warning)
        },
        output: {
          // Split heavy npm libs into their own cacheable chunks so the
          // main bundle stays lean and unrelated dependency churn doesn't
          // bust the user's cache. Group rationale:
          //   vendor-react    — core framework + form runtime
          //   vendor-flow     — reactflow is huge and only canvas pages use it
          //   vendor-radix    — accessibility primitives, used widely
          //   vendor-icons    — lucide, the generic UI glyphs
          //   vendor-brand-icons — the lobehub brand marks; apart from
          //                     lucide, which changes far more often
          //   vendor-query    — TanStack Query + persistence
          //   vendor-markdown — markdown rendering stack (chat / docs panels)
          //   vendor-three    — WebGL for Normal mode's orb, loaded on demand
          //   vendor-genui    — json-render, for generated UIs (the hire
          //                     setup screen), loaded with the first one
          //   vendor-misc     — small but heavyweight utilities
          // Anything not listed falls into the default route/entry chunks.
          // A listed module's unlisted dependencies join its chunk, so zod
          // (json-render's one dependency, used eagerly by forms and
          // stores) is listed with the form runtime: left out, it would
          // move into vendor-genui and drag that chunk into the first load.
          manualChunks: {
            'vendor-react': [
              'react',
              'react-dom',
              'react-hook-form',
              '@hookform/resolvers',
              'zod',
            ],
            'vendor-flow': ['reactflow'],
            'vendor-radix': ['radix-ui'],
            'vendor-icons': ['lucide-react'],
            'vendor-brand-icons': ['@lobehub/icons'],
            'vendor-query': [
              '@tanstack/react-query',
              '@tanstack/query-sync-storage-persister',
              '@tanstack/react-query-persist-client',
              '@lukemorales/query-key-factory',
            ],
            'vendor-markdown': [
              'react-markdown',
              'remark-gfm',
              'remark-breaks',
              'prismjs',
              'react-simple-code-editor',
              '@uiw/react-json-view',
            ],
            'vendor-three': ['three'],
            'vendor-genui': ['@json-render/core', '@json-render/react'],
            'vendor-misc': [
              'idb-keyval',
              'fuzzysort',
              'cmdk',
              'sonner',
              'qrcode.react',
            ],
          },
        },
      },
    },
  }
})
