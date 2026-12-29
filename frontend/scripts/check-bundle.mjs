import assert from 'node:assert/strict'
import { Buffer } from 'node:buffer'
import { gzipSync } from 'node:zlib'
import { build, createLogger } from 'vite'

// 使用生产配置在内存中构建，无需覆盖 dist 或依赖带哈希的文件名。
const warnings = []
const logger = createLogger('warn')
const warn = logger.warn
logger.warn = (message, options) => {
  warnings.push(message)
  warn.call(logger, message, options)
}
const { output } = await build({ build: { write: false }, customLogger: logger })
assert.equal(warnings.length, 0, 'Unexpected production build warnings')
const chunks = output.filter((item) => item.type === 'chunk')
const files = new Map(output.map((item) => [item.fileName, item]))
for (const chunk of chunks) {
  assert(Buffer.byteLength(chunk.code) <= 500_000, `${chunk.fileName} exceeds 500 kB`)
}

// 检查最终产物，防止依赖升级后重新引入动态脚本或 Node 的浏览器占位模块。
const isRuntime = (id) => id.endsWith('/web-tree-sitter/tree-sitter.js')
const parser = chunks.find((chunk) => chunk.moduleIds.some(isRuntime))
// 同一分包还有 curlconverter 输出给用户的 require(...) 代码示例，只检查解析器自身。
const runtime = parser?.modules[parser.moduleIds.find(isRuntime)].code
assert(runtime, 'Missing web-tree-sitter browser runtime')
assert(!/\b(?:eval|require)\s*\(/.test(runtime), 'Unexpected eval or require in Tree-sitter')
assert(!parser.moduleIds.some((id) => id.includes('vite-browser-external')), 'Unexpected Node dependency')

function pageAssets(routes) {
  const assets = new Set()
  function visit(chunk) {
    if (assets.has(chunk.fileName)) return
    assets.add(chunk.fileName)
    for (const css of chunk.viteMetadata.importedCss) assets.add(css)
    for (const file of chunk.imports) visit(files.get(file))
  }
  visit(chunks.find((chunk) => chunk.isEntry))
  for (const route of routes) {
    const chunk = chunks.find((item) => item.facadeModuleId?.endsWith('/src/' + route))
    assert(chunk?.isDynamicEntry, `${route} must load on demand`)
    visit(chunk)
  }
  return [...assets].map((file) => files.get(file))
}

function checkPage(name, routes, budget) {
  let bytes = 0
  for (const asset of pageAssets(routes)) {
    for (const id of asset.moduleIds ?? []) {
      assert(
        !/\/node_modules\/(echarts|zrender|xlsx|curlconverter|web-tree-sitter)\//.test(id) &&
          !/\/src\/locales\/lang\/[^/]+\/index\.js$/.test(id),
        `${name} should not preload ${id}`
      )
    }
    bytes += gzipSync(asset.type === 'chunk' ? asset.code : asset.source).length
  }
  console.log(`${name} JS + CSS (gzip): ${bytes} bytes / ${budget} bytes`)
  assert(bytes <= budget, `${name} exceeds its startup budget`)
}

checkPage('Login', ['views/auth/Login.vue'], 260_000)
checkPage('Home', ['layout/index.vue', 'views/Home.vue'], 300_000)

// 直达页面也必须有完整组件样式，不能依赖之前访问过的页面。
for (const [routes, selector] of [
  [['layout/index.vue', 'views/api-testing/ProjectManagement.vue'], '.el-descriptions__label'],
  [['views/data-factory/DataFactory.vue'], '.el-empty__description']
]) {
  assert(pageAssets(routes).some((asset) => asset.source?.includes(selector)), `Missing CSS for ${selector}`)
}
