// Admin 侧边栏导航项
export const ADMIN_NAV_ITEMS = [
  { path: '/admin', label: '管理页面', end: true },
  { path: '/admin/courses', label: '课程管理', end: false },
] as const

// CourseCard 上的 RAG 测试按钮文案
export const BTN_TEST_RAG = '测试 RAG'

// RagTestDialog 标题
export const RAG_DIALOG_TITLE = 'RAG 检索测试'

// RagTestDialog 查询按钮文案
export const BTN_RAG_QUERY = '查询'

// RagTestDialog 空结果提示
export const RAG_EMPTY_RESULT = '未检索到结果'

// RagTestDialog top_k 输入的下限（前端校验用，后端仍以 clamp 为准）
export const RAG_TOP_K_MIN = 1
