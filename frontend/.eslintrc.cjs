module.exports = {
  root: true,
  env: { browser: true, es2022: true },
  parser: 'vue-eslint-parser',
  parserOptions: {
    ecmaVersion: 2023,
    sourceType: 'module',
    parser: { js: 'espree', ts: '@typescript-eslint/parser' }
  },
  plugins: ['vue'],
  globals: {
    defineOptions: 'readonly',
    defineProps: 'readonly',
    defineEmits: 'readonly',
    defineExpose: 'readonly',
    withDefaults: 'readonly'
  },
  rules: {
    'no-undef': 'error',
    'no-dupe-keys': 'error',
    'no-unreachable': 'error',
    'vue/no-parsing-error': 'error',
    'vue/no-duplicate-attributes': 'error',
    'vue/no-mutating-props': 'error'
  },
  overrides: [
    { files: ['*.config.*', '*.cjs'], env: { node: true } }
  ]
}
