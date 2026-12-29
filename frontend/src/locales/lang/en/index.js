import base from './base.js'
import execution from './execution.js'
import report from './report.js'
import reviewModule from './review.js'
import version from './version.js'
import requirementModule from './requirement.js'
import apiTestingModule from './api-testing.js'
import uiAutomationModule from './ui-automation.js'
import appAutomationModule from './app-automation.js'
import configurationModule from './configuration.js'
import assistantModule from './assistant.js'
import dataFactoryModule from './data-factory.js'
import notificationModule from './notification.js'
import llmJudgeModule from './llm-judge.js'
import monitorModule from './monitor.js'
import performanceTestingModule from './performance-testing.js'
import mcpModule from './mcp.js'
import docsModule from './docs.js'

export default {
  ...base,
  execution,
  report,
  version,

  // Review Module
  reviewList: reviewModule.reviewList,
  reviewForm: reviewModule.reviewForm,
  reviewDetail: reviewModule.reviewDetail,
  reviewTemplate: reviewModule.reviewTemplate,

  // 需求分析模块
  requirementAnalysis: requirementModule.requirementAnalysis,
  generatedTestCases: requirementModule.generatedTestCases,
  promptConfig: requirementModule.promptConfig,
  generationConfig: requirementModule.generationConfig,
  taskDetail: requirementModule.taskDetail,
  configGuide: requirementModule.configGuide,

  // API Testing Module
  apiTesting: apiTestingModule,

  // UI Automation Module
  uiAutomation: uiAutomationModule,

  // APP Automation Module
  appAutomation: appAutomationModule,

  // Configuration Center Module
  configuration: configurationModule,

  // AI Assistant Module
  assistant: assistantModule,

  // Data Factory Module
  dataFactory: dataFactoryModule,

  // Notification Module
  notification: notificationModule,

  // LLM Judge Module
  llmJudge: llmJudgeModule,

  // Monitor Module
  monitor: monitorModule,

  // Performance Testing Module
  performanceTesting: performanceTestingModule,

  // MCP Module
  mcp: mcpModule,

  // Docs Center
  docs: docsModule.docs
}
