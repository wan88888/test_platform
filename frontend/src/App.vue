<template>
  <el-config-provider :locale="elementLocale">
    <div id="app">
      <router-view />
      <div v-if="navigationFailed" class="navigation-error" role="alert">
        <span>{{ $t('common.pageLoadFailed') }}</span>
        <el-button size="small" type="primary" @click="reload">{{ $t('common.refresh') }}</el-button>
        <el-button v-if="$route.matched.length" size="small" @click="navigationFailed = false">
          {{ $t('common.close') }}
        </el-button>
      </div>
    </div>
  </el-config-provider>
</template>

<script setup>
import { computed, ref, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import { useAppStore } from '@/stores/app'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import en from 'element-plus/es/locale/lang/en'

// 分包下载失败时保留当前页面和未提交内容，首次打开直达链接也有恢复入口。
const router = useRouter()
const navigationFailed = ref(false)
const reload = () => window.location.reload()
const offError = router.onError(() => { navigationFailed.value = true })
const offAfter = router.afterEach((_to, _from, failure) => {
  if (!failure) navigationFailed.value = false
})
onBeforeUnmount(() => {
  offError()
  offAfter()
})

const appStore = useAppStore()

const elementLocale = computed(() => {
  return appStore.language === 'zh-cn' ? zhCn : en
})
</script>

<style>
#app {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
    'Hiragino Sans GB', 'Microsoft YaHei', 'Helvetica Neue', Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  height: 100vh;
  width: 100vw;
}
.navigation-error {
  position: fixed;
  top: 16px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 4000;
  display: flex;
  align-items: center;
  gap: 12px;
  width: max-content;
  max-width: calc(100% - 32px);
  padding: 12px 16px;
  border-radius: 8px;
  color: #303133;
  background: #fff;
  box-shadow: 0 4px 18px #16223a24;
}
</style>
