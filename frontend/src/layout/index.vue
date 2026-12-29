<template>
  <div class="shell" :class="{ compact: prefs.collapsed && !mobile, revealed: drawer }">
    <WorkspaceSearch />
    <PreflightDialog />
    <button v-if="drawer" class="shade" aria-label="Close" @click="drawer = false" />
    <aside class="rail">
      <router-link to="/home" class="logo" aria-label="TestHub">
        <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
          <rect width="32" height="32" rx="9" fill="#476cff" />
          <path d="M7 10h18M16 11v13" stroke="white" stroke-width="3.5" stroke-linecap="round" />
          <path
            d="M6 18l4 4 10-12"
            stroke="#8ce9ec"
            stroke-width="3.5"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
        <strong>TestHub</strong>
      </router-link>
      <nav :aria-label="t('work.navigation')">
        <router-link class="entry" to="/home" :title="t('work.home')">
          <el-icon><House /></el-icon><span>{{ t('work.home') }}</span>
        </router-link>
        <small>{{ t('work.navigation') }}</small>
        <template v-for="group in groups" :key="group.title">
          <router-link
            v-if="group.paths.length === 1"
            :to="group.paths[0]"
            class="entry"
            :title="t(group.title)"
          >
            <el-icon><component :is="group.icon" /></el-icon><span>{{ t(group.title) }}</span>
          </router-link>
          <template v-else>
            <button
              class="entry"
              :class="{ active: group === current }"
              :title="t(group.title)"
              :aria-expanded="expanded === group.title"
              @click="toggleGroup(group)"
            >
              <el-icon><component :is="group.icon" /></el-icon><span>{{ t(group.title) }}</span>
              <el-icon class="carat"
                ><ArrowDown v-if="expanded === group.title" /><ArrowRight v-else
              /></el-icon>
            </button>
            <div v-if="expanded === group.title" class="children">
              <router-link
                v-for="link in group.paths"
                :key="link"
                :to="link"
                :class="{ picked: link === currentLink }"
                >{{ t(labels[link]) }}</router-link
              >
            </div>
          </template>
        </template>
      </nav>
      <button
        class="entry fold"
        :title="t(prefs.collapsed ? 'work.expand' : 'work.collapse')"
        @click="toggle"
      >
        <el-icon><Expand v-if="prefs.collapsed" /><Fold v-else /></el-icon>
        <span>{{ t('work.collapse') }}</span>
      </button>
    </aside>
    <div class="stage">
      <header class="bar">
        <button class="bare mobile-menu" :aria-label="t('work.expand')" @click="toggle">
          <el-icon><Expand /></el-icon>
        </button>
        <div class="crumbs">
          <router-link to="/home">{{ t('work.home') }}</router-link>
          <template v-if="route.path !== '/home'">
            <span v-if="current && current.paths.length > 1">{{ t(current.title) }}</span>
            <router-link :to="currentLink">{{ t(labels[currentLink]) }}</router-link>
            <span v-if="currentLink !== route.path">{{ pageSuffix }}</span>
            <button
              v-if="labels[route.path]"
              class="bare favorite"
              :class="{ starred }"
              :title="t(starred ? 'work.unstar' : 'work.star')"
              :aria-pressed="starred"
              @click="ws.star(route.path)"
            >
              <el-icon><StarFilled v-if="starred" /><Star v-else /></el-icon>
            </button>
          </template>
        </div>
        <div v-if="ws.picker" class="project-select" :title="t('work.switchProject')">
          <el-select
            filterable
            :model-value="ws.picker.current() || 0"
            :placeholder="t('work.switchProject')"
            :aria-label="t('work.switchProject')"
            :no-data-text="t('work.noProjects')"
            @change="ws.picker.select"
          >
            <template #prefix
              ><el-icon><FolderOpened /></el-icon
            ></template>
            <el-option v-if="!ws.picker.required" :value="0" :label="t('work.all')" />
            <el-option v-for="p in ws.options" :key="p.id" :value="p.id" :label="p.name" />
          </el-select>
        </div>
        <button class="search-trigger" :aria-label="t('work.search')" @click="ws.searchOpen = true">
          <el-icon><Search /></el-icon><span>{{ t('work.search') }}</span
          ><kbd>{{ shortcut }}</kbd>
        </button>
        <nav class="indicators">
          <router-link
            to="/center/tasks?status=running&amp;mine=1"
            :title="t('center.running')"
            :aria-label="t('center.running') + ' ' + center.running"
          >
            <el-icon><VideoPlay /></el-icon><b v-if="center.running">{{ center.running }}</b>
          </router-link>
          <router-link
            to="/center/notifications"
            :title="t('center.notifications')"
            :aria-label="t('center.notifications') + ' ' + center.unread.length"
          >
            <el-icon><Bell /></el-icon><b v-if="center.unread.length">{{ center.unread.length }}</b>
          </router-link>
        </nav>
        <el-dropdown trigger="click" @command="command">
          <button class="bare identity">
            <el-avatar :size="31" :src="user.avatarUrl || undefined">{{
              user.displayName?.slice(0, 1).toUpperCase()
            }}</el-avatar>
            <span>{{ user.displayName }}</span
            ><el-icon><ArrowDown /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="preferences">{{ t('center.preferences') }}</el-dropdown-item>
              <el-dropdown-item command="profile">{{ t('nav.profile') }}</el-dropdown-item>
              <el-dropdown-item command="lang">{{
                locale === 'zh-cn' ? 'English' : '简体中文'
              }}</el-dropdown-item>
              <el-dropdown-item divided command="logout">{{ t('nav.logout') }}</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </header>
      <nav v-if="prefs.tabs && ws.tabs.length" class="tabs">
        <div v-for="tab in ws.tabs" :key="tab.path" :class="{ active: tab.path === route.path }">
          <router-link :to="tab.to">{{ pageTitle(tab.path, t) }}</router-link>
          <button
            class="bare"
            :aria-label="t('common.close') + ' ' + pageTitle(tab.path, t)"
            @click="closeTab(tab)"
          >
            <el-icon><Close /></el-icon>
          </button>
        </div>
      </nav>
      <main ref="main" class="stage-body" :class="{ dashboard: route.path === '/home' }">
        <router-view v-if="access.ready" :key="viewKey" />
        <el-skeleton v-else animated :rows="6" />
      </main>
    </div>
  </div>
</template>

<script setup>
import WorkspaceSearch from '@/components/WorkspaceSearch.vue'
import PreflightDialog from '@/components/PreflightDialog.vue'
defineOptions({ name: 'AppLayout' })
import { ref, computed, watch, nextTick, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useUserStore } from '@/stores/user'
import { useAppStore } from '@/stores/app'
import { useCenter } from '@/stores/center'
import { useAccess } from '@/stores/access'
import { useWorkspace } from '@/stores/workspace'
import { labels, groups, groupFor, parentPage, pageTitle } from './navigation'

const user = useUserStore()
const app = useAppStore()
const center = useCenter()
const access = useAccess()
const ws = useWorkspace()
const prefs = computed(() => ws.prefs)
const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const main = ref()
const expanded = ref('')
const drawer = ref(false)
const media = window.matchMedia('(max-width: 900px)')
const mobile = ref(media.matches)
function resize() {
  mobile.value = media.matches
  drawer.value = false
}
media.addEventListener('change', resize)
onUnmounted(() => media.removeEventListener('change', resize))
const shortcut = /Mac/i.test(navigator.platform) ? '⌘ K' : 'Ctrl K'
const current = computed(() => groupFor(route.path))
const currentLink = computed(
  () => current.value?.paths.find((p) => route.path.startsWith(p + '/')) || parentPage(route.path)
)
const pageSuffix = computed(() =>
  labels[route.path]
    ? t(labels[route.path])
    : t(route.path.endsWith('/edit') ? 'work.edit' : 'work.detail') +
      (route.params.id ? ' #' + route.params.id : '')
)
const starred = computed(() => prefs.value.favorites.includes(route.path))
const viewKey = computed(() =>
  route.query.origin || route.query.request || route.query.focus || route.query.case
    ? JSON.stringify([
        route.path,
        route.query.origin,
        route.query.request,
        route.query.focus,
        route.query.case,
        route.query.regression,
        route.query.project
      ])
    : route.meta.resetOnIdChange || route.params.id
      ? (route.meta.viewKey ?? route.path)
      : undefined
)

watch(
  () => route.path,
  (path) => {
    expanded.value = current.value?.title
    drawer.value = false
    if (main.value) main.value.scrollTop = 0
    ws.visit(path)
  },
  { immediate: true }
)

watch(
  [() => route.fullPath, () => prefs.value.tabs],
  ([, enabled]) => {
    if (!enabled) {
      ws.tabs = []
      return
    }
    if (
      route.path === '/home' ||
      !route.matched.some((record) => record.components?.default?.name === 'AppLayout')
    )
      return
    const current = ws.tabs.find((tab) => tab.path === route.path)
    if (current) current.to = route.fullPath
    else ws.tabs = [...ws.tabs.slice(-9), { path: route.path, to: route.fullPath }]
    nextTick(() =>
      document.querySelector('.tabs .active')?.scrollIntoView({ inline: 'nearest', block: 'nearest' })
    )
  },
  { immediate: true }
)

async function closeTab(tab) {
  const remaining = ws.tabs.filter((item) => item.path !== tab.path)
  if (tab.path === route.path && (await router.push(remaining.at(-1)?.to || '/home'))) return
  ws.tabs = remaining
}

function toggle() {
  if (mobile.value) drawer.value = !drawer.value
  else prefs.value.collapsed = !prefs.value.collapsed
}
function toggleGroup(group) {
  const reopen = prefs.value.collapsed && !mobile.value
  if (reopen) prefs.value.collapsed = false
  expanded.value = !reopen && expanded.value === group.title ? '' : group.title
}
async function command(action) {
  if (action === 'preferences') router.push('/center/preferences')
  if (action === 'profile') router.push('/ai-generation/profile')
  if (action === 'lang') app.setLanguage(locale.value === 'zh-cn' ? 'en' : 'zh-cn')
  if (action === 'logout') {
    if (route.path !== '/home' && (await router.push('/home'))) return
    await user.logout()
  }
}
</script>

<style scoped>
.shell {
  display: flex;
  height: 100dvh;
  background: #f5f7fb;
  color: #192640;
  overflow: hidden;
}
.shell button {
  font: inherit;
  cursor: pointer;
}
.rail {
  width: 218px;
  flex: none;
  background: #14223b;
  color: #bdcce3;
  display: flex;
  flex-direction: column;
  padding: 0 12px;
  z-index: 5;
}
.logo {
  display: flex;
  gap: 11px;
  align-items: center;
  color: white;
  text-decoration: none;
  height: 72px;
  flex: none;
  padding: 0 13px;
  font: 22px/1 system-ui;
  letter-spacing: -0.6px;
}
.rail nav {
  overflow: auto;
  flex: 1;
  scrollbar-width: thin;
  scrollbar-color: #354563 transparent;
}
.rail small {
  display: block;
  margin: 24px 14px 10px;
  color: #8fa3c4;
  font-size: 12px;
}
.rail .entry {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 11px 13px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: inherit;
  text-decoration: none;
  width: 100%;
  margin: 3px 0;
  text-align: left;
  line-height: 20px;
}
.rail .entry:hover,
.entry.active,
.children a:hover {
  background: #243856;
  color: #fff;
}
.entry .el-icon {
  font-size: 18px;
}
.entry .carat {
  margin-left: auto;
  font-size: 12px;
}
.rail .entry.router-link-active {
  background: #4269ed;
  color: white;
}
.children {
  margin: 4px 0 9px 21px;
  border-left: 1px solid #3a4a66;
  padding-left: 9px;
}
.children a {
  display: block;
  color: inherit;
  text-decoration: none;
  padding: 10px 12px;
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.35;
}
.children a.picked {
  color: #fff;
  background: #3159ca;
}
.rail .fold {
  margin: 12px 0;
}
.compact .rail {
  width: 70px;
}
.compact .rail :is(span, small, strong, .carat, .children) {
  display: none;
}
.compact .logo,
.compact .entry {
  padding-inline: 0;
  justify-content: center;
}
.stage {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
}
.tabs {
  display: flex;
  overflow-x: auto;
  background: white;
  border-bottom: 1px solid #e6eaf2;
  padding: 0 14px;
  gap: 10px;
  flex: none;
}
.tabs div {
  display: flex;
  align-items: center;
  gap: 8px;
  border-bottom: 2px solid transparent;
  padding: 9px 7px;
  white-space: nowrap;
  color: #667790;
  font-size: 12px;
}
.tabs a {
  color: inherit;
  text-decoration: none;
}
.tabs .active {
  color: #295ade;
  border-color: currentColor;
}
.stage-body {
  flex: 1;
  overflow: auto;
  padding: 16px;
  min-height: 0;
}
.stage-body.dashboard {
  padding: 0;
}
.indicators {
  display: flex;
  gap: 10px;
}
.indicators a {
  position: relative;
  display: grid;
  place-items: center;
  color: #49617e;
  width: 30px;
  height: 34px;
  font-size: 21px;
}
.indicators a:hover,
.indicators a.router-link-active {
  color: #3863e4;
}
.indicators b {
  position: absolute;
  right: -6px;
  top: -2px;
  border-radius: 12px;
  padding: 0 4px;
  color: white;
  font: 600 11px/16px sans-serif;
  background: #3863e4;
}
.indicators a:last-child b {
  background: #d44957;
}
.bar {
  height: 62px;
  flex: none;
  background: white;
  border-bottom: 1px solid #e6eaf2;
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 0 26px;
}
.crumbs {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
  min-width: 0;
  color: #73819a;
}
.crumbs a,
.crumbs span {
  color: inherit;
  text-decoration: none;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.crumbs :is(a, span) + :is(a, span):before {
  content: '/';
  color: #cbd2df;
  margin-right: 12px;
}
.crumbs a:hover {
  color: #3863e4;
}
.crumbs :is(a, span):last-child,
.crumbs a:last-of-type {
  color: #182a48;
  font-weight: 600;
}
.project-select {
  width: clamp(150px, 16vw, 245px);
}
.shell .bare,
.search-trigger {
  border: 0;
  background: none;
  color: #50617d;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0;
}
.shell .favorite {
  font-size: 18px;
}
.shell .starred {
  color: #e29a19;
}
.shell .search-trigger {
  background: #f4f6fa;
  padding: 7px 10px;
  border-radius: 7px;
  min-width: 180px;
  color: #64738a;
  font-size: 13px;
}
.search-trigger kbd {
  margin-left: auto;
  font: 11px system-ui;
  border: 1px solid #dce2ed;
  background: white;
  border-radius: 4px;
  padding: 1px 5px;
}
.identity span {
  max-width: 105px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.identity .el-avatar {
  background: #eaf0ff;
  color: #345ee3;
  font-weight: 600;
}
.shell .mobile-menu {
  display: none;
}
.shade {
  position: fixed;
  inset: 0;
  z-index: 4;
  border: 0;
  background: #10213b66;
}
@media (max-width: 1140px) {
  .bar {
    gap: 12px;
    padding: 0 15px;
  }
  .search-trigger span,
  .identity > span:not(.el-avatar) {
    display: none;
  }
  .shell .search-trigger {
    min-width: 0;
  }
}
@media (max-width: 900px) {
  .rail {
    display: none;
  }
  .revealed .rail {
    display: flex;
    position: fixed;
    inset: 0 auto 0 0;
  }
  .shell .mobile-menu {
    display: flex;
    font-size: 19px;
  }
  .crumbs span,
  .crumbs a:not(:last-of-type),
  .crumbs a:before,
  .rail .fold {
    display: none;
  }
}
@media (max-width: 620px) {
  .bar {
    gap: 6px;
    padding: 0 9px;
  }
  .indicators {
    gap: 4px;
  }
  .crumbs {
    display: none;
  }
  .shell .project-select {
    width: auto;
    flex: 1;
    min-width: 0;
  }
  .shell .search-trigger {
    margin-left: auto;
  }
  .crumbs {
    gap: 5px;
  }
  .project-select {
    width: 135px;
  }
  .search-trigger kbd,
  .identity .el-icon {
    display: none;
  }
  .stage-body {
    padding: 6px;
  }
}
</style>
