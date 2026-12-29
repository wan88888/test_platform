import center from './center.js'
import flow from './flow.js'
import work from './work.js'
import elementZhCn from 'element-plus/es/locale/lang/zh-cn'
import common from './common.js'
import navModule from './nav.js'
import auth from './auth.js'
import projectModule from './project.js'
import testcaseModule from './testcase.js'

export default {
  work,
  center,
  flow,
  // 模块化导出
  common,
  auth,
  // 导航模块
  nav: navModule.nav,
  modules: navModule.modules,
  menu: navModule.menu,

  // 项目模块
  project: projectModule.project,
  home: projectModule.home,
  profile: projectModule.profile,

  // 测试用例模块
  testcase: testcaseModule.testcase,
  testSuite: testcaseModule.testSuite,

  // Element Plus 语言包
  ...elementZhCn
}
