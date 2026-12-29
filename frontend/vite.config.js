import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import * as icons from '@element-plus/icons-vue'
import { resolve } from 'path'
import { treeSitterBrowser } from './scripts/tree-sitter-browser.mjs'

const backendTarget = process.env.TESTHUB_BACKEND_URL || 'http://127.0.0.1:8000'

export default defineConfig({
  envDir: resolve(__dirname, '..'),
  // Vue I18n 直接解释消息 AST，避免禁用字符串求值时在进入接口页前就中断渲染。
  define: { __INTLIFY_JIT_COMPILATION__: true },
  plugins: [
    treeSitterBrowser(),
    vue(),
    Components({
      dirs: [],
      dts: false,
      resolvers: [
        ElementPlusResolver(),
        (name) => {
          if (Object.hasOwn(icons, name)) return { name, from: '@element-plus/icons-vue' }
        },
      ],
    }),
  ],
  resolve: {
    alias: [
      { find: '@', replacement: resolve(__dirname, 'src') },
      // 让 CommonJS 依赖和 Vue 单文件组件共用已编译模板的运行时。
      { find: /^vue$/, replacement: 'vue/dist/vue.runtime.esm-bundler.js' },
    ],
  },
  css: {
    preprocessorOptions: {
      scss: {
        api: 'modern-compiler', // 使用现代 Sass API
        silenceDeprecations: ['legacy-js-api'], // 静默旧警告
      }
    }
  },
  optimizeDeps: {
    esbuildOptions: {
      target: 'es2022'
    },
    // 模板编译时才生成的入口提前预构建，避免打开新路由时重建依赖并刷新页面。
    include: ['element-plus/es', 'element-plus/es/components/*/style/css'],
    // 保留原始入口给 treeSitterBrowser 处理，避免被 curlconverter 预构建内联。
    exclude: ['tree-sitter', 'web-tree-sitter'],
  },
  build: {
    target: 'es2022',
    rollupOptions: {
      output: {
        manualChunks(id) {
          // 框架和图形渲染引擎独立缓存，业务页面仍由路由决定何时加载。
          if (/\/node_modules\/(?:@vue|vue|vue-router|pinia|@intlify|vue-i18n)\//.test(id)) return 'vue'
          if (id.includes('/node_modules/zrender/')) return 'zrender'
          if (id.includes('/node_modules/lodash-es/')) return 'lodash'
          // 合并登录页与工作台共用的基础组件及样式，避免每个小组件单独请求。
          if (/\/node_modules\/(?:@element-plus\/icons-vue|element-plus\/es\/(?:hooks|utils|constants))\//.test(id)) {
            return 'element-base'
          }
          const component = id.match(/\/element-plus\/(?:es\/components\/|theme-chalk\/el-)([\w-]+)/)?.[1]
          if (!component) return
          if (/^(button|dropdown|icon|input|overlay|popper|scrollbar|tag|tooltip)(-|$)/.test(component)) return 'element-base'
          if (/^(alert|avatar|checkbox|dialog|loading|pagination|select|skeleton)(-|$)/.test(component)) {
            return 'element-workspace'
          }
        },
      },
    },
  },
  server: {
    port: 3000,
    // 飞书回调必须与登录页同源，端口占用时不要自动切换到下一个端口。
    strictPort: true,
    host: '0.0.0.0',
    headers: {
      'Cache-Control': 'no-cache, no-store, must-revalidate',
      'Pragma': 'no-cache',
      'Expires': '0',
    },
    proxy: {
      '^/api/': {
        target: backendTarget,
        changeOrigin: true,
        secure: false,
      },
      '^/media/': {
        target: backendTarget,
        changeOrigin: true,
        secure: false,
      },
      '^/app-automation-templates/': {
        target: backendTarget,
        changeOrigin: true,
        secure: false,
      },
      '^/app-automation-reports/': {
        target: backendTarget,
        changeOrigin: true,
        secure: false,
      },
      '^/ws/': {
        target: backendTarget.replace(/^http/, 'ws'),
        ws: true,
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on('error', () => {})
          proxy.on('proxyReqWs', (proxyReq, req, socket) => {
            socket.on('error', () => {})
          })
        },
      },
    },
  },
  assetsInclude: ['**/*.wasm'],
})
