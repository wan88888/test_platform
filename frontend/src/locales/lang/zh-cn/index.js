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

  // 评审模块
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

  // API测试模块
  apiTesting: apiTestingModule,

  // UI自动化测试模块
  uiAutomation: uiAutomationModule,

  // APP自动化测试模块
  appAutomation: appAutomationModule,

  // 配置中心模块
  configuration: configurationModule,

  // AI助手模块
  assistant: assistantModule,

  // 数据工厂模块
  dataFactory: dataFactoryModule,

  // 通知模块
  notification: notificationModule,

  // 智能评分器模块
  llmJudge: llmJudgeModule,

  // 监控中心模块
  monitor: monitorModule,

  // 性能测试模块
  performanceTesting: performanceTestingModule,

  // MCP 管理端模块
  mcp: mcpModule,

  // 文档中心
  docs: docsModule.docs
}
