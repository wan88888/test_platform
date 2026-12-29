import assert from 'node:assert/strict'
import { Buffer } from 'node:buffer'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { normalizePath } from 'vite'
import { treeSitterBrowser } from './tree-sitter-browser.mjs'

const file = normalizePath(fileURLToPath(import.meta.resolve('web-tree-sitter')))
const source = await readFile(file, 'utf8')
const plugin = treeSitterBrowser()

async function loadParser(label) {
  const { code } = await plugin.transform(source, file + '?v=dev')
  const url = 'data:text/javascript;base64,' + Buffer.from(code).toString('base64')
  return (await import(url + '#' + label)).default
}

test('WASM 下载失败时初始化必须结束', { timeout: 3000 }, async () => {
  const Parser = await loadParser('offline')
  await assert.rejects(Parser.init({ locateFile: () => 'offline://tree-sitter.wasm' }))
})

test('开发模式下使用随应用发布的 WASM 解析 Bash 命令', async () => {
  const Parser = await loadParser('bash')
  await Parser.init({ wasmBinary: await readFile('public/tree-sitter.wasm') })
  const language = await Parser.Language.load(await readFile('public/tree-sitter-bash.wasm'))
  const parser = new Parser()
  parser.setLanguage(language)
  const tree = parser.parse('curl "https://example.invalid" -d "key=中文"')
  try {
    assert.equal(tree.rootNode.hasError, false)
    assert.equal(tree.rootNode.firstNamedChild.type, 'command')
    assert.equal(tree.rootNode.firstNamedChild.lastNamedChild.text, '"key=中文"')
  } finally {
    tree.delete()
    parser.delete()
  }
})

test('只处理目标模块，遇到未知运行时结构时终止构建', async () => {
  assert.equal(await plugin.transform('export default 1', '/app/src/tree-sitter.js'), undefined)
  await assert.rejects(plugin.transform('export default 1', file), /运行时已变更/)
  await assert.rejects(plugin.transform(source + "\nrequire('path')", file), /CommonJS/)
})
