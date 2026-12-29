import { transformWithEsbuild } from 'vite'

// curlconverter 在浏览器中也会引入 web-tree-sitter 0.24 的通用 CommonJS 运行时。
// 仅对这一份运行时生成浏览器 ESM，开发预构建和生产构建共用同一处理路径。
export function treeSitterBrowser() {
  return {
    name: 'testhub:tree-sitter-browser',
    enforce: 'pre',
    async transform(source, id) {
      if (!id.includes('/web-tree-sitter/')) return
      const [file] = id.split('?')
      if (!file.endsWith('/node_modules/web-tree-sitter/tree-sitter.js')) return

      let runtime = source
      function replaceOnce(pattern, replacement) {
        const next = runtime.replace(pattern, replacement)
        if (next === runtime || next.match(pattern)) {
          throw new Error('web-tree-sitter 运行时已变更，请重新检查浏览器适配。')
        }
        runtime = next
      }

      // 去掉本地声明后，esbuild 才能将嵌套函数里的 Node 条件一起折叠。
      replaceOnce(/^var ENVIRONMENT_IS_NODE = [^;\n]+;/m, '')

      // 0.24 未将初始化失败传给 Parser.init，断网时会让动态导入一直等待。
      replaceOnce(/new Promise\(resolveInitPromise =>/, 'new Promise((resolveInitPromise, rejectInitPromise) =>')
      replaceOnce(
        /(instantiateAsync\(wasmBinary, wasmBinaryFile, info, receiveInstantiationResult\));/,
        '$1.catch(rejectInitPromise);'
      )

      // Bash 语法只需要 WASM。拒绝 Emscripten 的 EM_ASM / EM_JS 扩展。
      const rejectScript = `
        function rejectEmbeddedJS() {
          throw new Error("Embedded JavaScript in Tree-sitter grammars is not supported")
        }
      `
      const result = await transformWithEsbuild(runtime + rejectScript, file, {
        format: 'esm',
        target: 'es2022',
        minifySyntax: true,
        define: {
          ENVIRONMENT_IS_NODE: 'false',
          process: 'undefined',
          eval: 'rejectEmbeddedJS'
        }
      })
      if (/\b(?:eval|require)\s*\(/.test(result.code)) {
        throw new Error('web-tree-sitter 浏览器模块仍包含动态脚本或 CommonJS 依赖。')
      }
      return result
    }
  }
}
