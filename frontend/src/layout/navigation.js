export const labels = {
  '/center/tasks': 'center.tasks',
  '/center/notifications': 'center.notifications',
  '/center/preferences': 'center.preferences',
  '/ai-generation/requirement-analysis': 'menu.aiCaseGeneration',
  '/ai-generation/generated-testcases': 'menu.aiGeneratedTestcases',
  '/ai-generation/projects': 'menu.projectManagement',
  '/ai-generation/testcases': 'menu.testCases',
  '/ai-generation/versions': 'menu.versionManagement',
  '/ai-generation/reviews': 'menu.reviewList',
  '/ai-generation/review-templates': 'menu.reviewTemplates',
  '/ai-generation/executions': 'menu.testPlan',
  '/ai-generation/reports': 'menu.testReport',
  '/api-testing/dashboard': 'menu.dashboard',
  '/api-testing/projects': 'menu.projectManagement',
  '/api-testing/interfaces': 'menu.interfaceManagement',
  '/api-testing/automation': 'menu.automationTesting',
  '/api-testing/history': 'menu.requestHistory',
  '/api-testing/environments': 'menu.environmentManagement',
  '/api-testing/reports': 'menu.testReport',
  '/api-testing/scheduled-tasks': 'menu.scheduledTasks',
  '/api-testing/notification-logs': 'menu.notificationList',
  '/defects/dashboard': 'menu.defectDashboard',
  '/defects/list': 'menu.defectList',
  '/defects/create': 'menu.defectCreate',
  '/defects/reports': 'menu.defectReport',
  '/ui-automation/dashboard': 'menu.dashboard',
  '/ui-automation/projects': 'menu.projectManagement',
  '/ui-automation/elements-enhanced': 'menu.elementManagement',
  '/ui-automation/test-cases': 'menu.caseManagement',
  '/ui-automation/scripts-enhanced': 'menu.scriptGeneration',
  '/ui-automation/scripts': 'menu.scriptList',
  '/ui-automation/suites': 'menu.suiteManagement',
  '/ui-automation/executions': 'menu.executionRecords',
  '/ui-automation/reports': 'menu.testReport',
  '/ui-automation/scheduled-tasks': 'menu.scheduledTasks',
  '/ui-automation/notification-logs': 'menu.notificationList',
  '/app-automation/dashboard': 'menu.dashboard',
  '/app-automation/projects': 'menu.projectManagement',
  '/app-automation/devices': 'menu.deviceManagement',
  '/app-automation/packages': 'menu.packageManagement',
  '/app-automation/elements': 'menu.elementManagement',
  '/app-automation/scene-builder': 'menu.caseDesign',
  '/app-automation/test-cases': 'menu.testCases',
  '/app-automation/test-suites': 'menu.suiteManagement',
  '/app-automation/executions': 'menu.executionRecords',
  '/app-automation/reports': 'menu.testReport',
  '/app-automation/scheduled-tasks': 'menu.scheduledTasks',
  '/app-automation/notification-logs': 'menu.notificationList',
  '/ai-intelligent-mode/testing': 'menu.aiIntelligentTesting',
  '/ai-intelligent-mode/cases': 'menu.aiCaseManagement',
  '/ai-intelligent-mode/execution-records': 'menu.aiExecutionRecords',
  '/configuration/access': 'work.access',
  '/configuration/ai-model': 'menu.aiModelConfig',
  '/configuration/prompt-config': 'menu.promptConfig',
  '/configuration/generation-config': 'menu.generationConfig',
  '/configuration/ui-env': 'menu.uiEnvConfig',
  '/configuration/app-env': 'work.appEnv',
  '/configuration/ai-mode': 'menu.aiModeConfig',
  '/configuration/scheduled-task': 'menu.scheduledTaskConfig',
  '/configuration/dify': 'menu.difyConfig',
  '/llm-judge/dashboard': 'menu.judgeDashboard',
  '/llm-judge/single': 'menu.judgeSingle',
  '/llm-judge/batch': 'menu.judgeBatch',
  '/llm-judge/history': 'menu.judgeHistory',
  '/llm-judge/knowledge': 'menu.judgeKnowledgeBase',
  '/llm-judge/rubrics': 'menu.judgeRubrics',
  '/monitor/dashboard': 'menu.monitorDashboard',
  '/monitor/checks': 'menu.monitorChecks',
  '/monitor/alerts': 'menu.monitorAlerts',
  '/monitor/targets': 'menu.monitorTargets',
  '/monitor/channels': 'menu.monitorChannels',
  '/performance-testing/dashboard': 'menu.perfDashboard',
  '/performance-testing/projects': 'menu.perfProjects',
  '/performance-testing/scenarios': 'menu.perfScenarios',
  '/performance-testing/executions': 'menu.perfExecutions',
  '/performance-testing/comparison': 'menu.perfComparison',
  '/performance-testing/comparison-reports': 'menu.perfComparisonReports',
  '/performance-testing/scheduled': 'menu.perfScheduled',
  '/mcp/console': 'menu.mcpConsole',
  '/docs-center': 'menu.docsCenter',
  '/ai-generation/assistant': 'home.aiEvaluator',
  '/data-factory': 'home.dataFactory',
  '/ai-generation/testcases/create': 'testcase.newCase',
  '/ai-generation/reviews/create': 'work.newReview',
  '/ai-generation/testcases/import-records': 'testcase.importRecords',
  '/ai-generation/profile': 'nav.profile',
  '/home': 'work.home',
  '/api-testing/ai-service-config': 'work.apiConfig',
  '/ui-automation/scripts/editor': 'menu.scriptGeneration'
}

export const groups = [
  { title: 'center.title', icon: 'List', paths: ['/center/tasks', '/center/notifications', '/center/preferences'] },
  {
    title: 'work.management',
    icon: 'FolderOpened',
    paths: [
      '/ai-generation/projects',
      '/ai-generation/testcases',
      '/ai-generation/versions',
      '/ai-generation/reviews',
      '/ai-generation/review-templates',
      '/ai-generation/executions',
      '/ai-generation/reports'
    ]
  },
  {
    title: 'work.bugs',
    icon: 'Tickets',
    paths: ['/defects/dashboard', '/defects/list', '/defects/create', '/defects/reports']
  },
  {
    title: 'modules.apiTesting',
    icon: 'Connection',
    paths: [
      '/api-testing/dashboard',
      '/api-testing/projects',
      '/api-testing/interfaces',
      '/api-testing/automation',
      '/api-testing/history',
      '/api-testing/environments',
      '/api-testing/reports',
      '/api-testing/scheduled-tasks',
      '/api-testing/notification-logs'
    ]
  },
  {
    title: 'work.ui',
    icon: 'Monitor',
    paths: [
      '/ui-automation/dashboard',
      '/ui-automation/projects',
      '/ui-automation/elements-enhanced',
      '/ui-automation/test-cases',
      '/ui-automation/scripts-enhanced',
      '/ui-automation/scripts',
      '/ui-automation/suites',
      '/ui-automation/executions',
      '/ui-automation/reports',
      '/ui-automation/scheduled-tasks',
      '/ui-automation/notification-logs'
    ]
  },
  {
    title: 'work.app',
    icon: 'Cellphone',
    paths: [
      '/app-automation/dashboard',
      '/app-automation/projects',
      '/app-automation/devices',
      '/app-automation/packages',
      '/app-automation/elements',
      '/app-automation/scene-builder',
      '/app-automation/test-cases',
      '/app-automation/test-suites',
      '/app-automation/executions',
      '/app-automation/reports',
      '/app-automation/scheduled-tasks',
      '/app-automation/notification-logs'
    ]
  },
  {
    title: 'modules.performanceTesting',
    icon: 'Odometer',
    paths: [
      '/performance-testing/dashboard',
      '/performance-testing/projects',
      '/performance-testing/scenarios',
      '/performance-testing/executions',
      '/performance-testing/comparison',
      '/performance-testing/comparison-reports',
      '/performance-testing/scheduled'
    ]
  },
  {
    title: 'work.ai',
    icon: 'MagicStick',
    paths: [
      '/ai-generation/requirement-analysis',
      '/ai-generation/generated-testcases',
      '/ai-generation/assistant',
      '/ai-intelligent-mode/testing',
      '/ai-intelligent-mode/cases',
      '/ai-intelligent-mode/execution-records',
      '/llm-judge/dashboard',
      '/llm-judge/single',
      '/llm-judge/batch',
      '/llm-judge/history',
      '/llm-judge/knowledge',
      '/llm-judge/rubrics'
    ]
  },
  { title: 'work.tools', icon: 'Grid', paths: ['/data-factory'] },
  {
    title: 'modules.monitor',
    icon: 'DataLine',
    paths: [
      '/monitor/dashboard',
      '/monitor/checks',
      '/monitor/alerts',
      '/monitor/targets',
      '/monitor/channels'
    ]
  },
  {
    title: 'work.settings',
    icon: 'Setting',
    paths: [
      '/configuration/access',
      '/configuration/ai-model',
      '/configuration/prompt-config',
      '/configuration/generation-config',
      '/configuration/ui-env',
      '/configuration/app-env',
      '/configuration/ai-mode',
      '/configuration/scheduled-task',
      '/configuration/dify',
      '/mcp/console'
    ]
  },
  { title: 'modules.docs', icon: 'Reading', paths: ['/docs-center'] }
]

export const modules = {
  projects: ['work.management', '/ai-generation/testcases'],
  api: ['modules.apiTesting', '/api-testing/interfaces'],
  ui: ['work.ui', '/ui-automation/test-cases'],
  app: ['work.app', '/app-automation/test-cases'],
  perf: ['modules.performanceTesting', '/performance-testing/scenarios']
}

export function parentPage(path) {
  if (/^\/defects\/\d+/.test(path)) return '/defects/list'
  if (path.startsWith('/ai-generation/task-detail/')) return '/ai-generation/generated-testcases'
  return (
    Object.keys(labels)
      .filter((p) => path === p || path.startsWith(p + '/'))
      .sort((a, b) => b.length - a.length)[0] || '/home'
  )
}

export function groupFor(path) {
  const page = parentPage(path)
  return groups.find((group) => group.paths.some((p) => page === p || page.startsWith(p + '/')))
}

export function pageTitle(path, t) {
  const group = groupFor(path)
  const number = path.match(/\/(\d+)(?:\/edit)?$/)?.[1]
  const name = t(labels[parentPage(path)]) + (number ? ' #' + number : '')
  return group && group.paths.length > 1 ? t(group.title) + ' / ' + name : name
}
