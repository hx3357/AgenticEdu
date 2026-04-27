export type UserRole = 'admin' | 'teacher' | 'student'

export interface User {
  id: number
  username: string
  role: UserRole
}

export interface LoginResponse {
  access_token: string
  token_type: string
  user: User
}

export interface Course {
  id?: number
  course_code?: string
  course_id?: string
  course_name: string
  description: string
  thumbnail_path: string
  class_time: string
  semester: string
  department: string
  document_count?: number
  status?: string
  status_flags?: string[]
  teacher_id?: number | null
  has_question_bank?: boolean
}

export interface SessionItem {
  id: number
  session_code: string
  course_id: number
  user_id: number
  title: string
  is_default: number
  last_message_at: string | null
  created_at: string
  updated_at: string
}

// ---------------------------------------------------------------------------
// ContextBlock 体系
// ---------------------------------------------------------------------------

export type BlockRole = 'system' | 'user' | 'assistant'

/** 与后端 BlockType 枚举镜像 */
export const BLOCK_TYPE = {
  QUESTION: 'question',
  ANSWER: 'answer',
  FUNCTION: 'function',
  RETURN: 'return',
  TOOL: 'tool',
  TOOL_RETURN: 'tool_return',
} as const

export type BlockType = (typeof BLOCK_TYPE)[keyof typeof BLOCK_TYPE]

/** RAG 引用 chunk */
export interface ReferenceChunk {
  id: number
  content: string
  source: string
  page: string
  score: number
}

/** ContextBlock 基类（前端侧），用于未知子类的回退渲染 */
export interface BaseContextBlock {
  block_id: string
  block_index: number
  /** 使用 string 而非 BlockType，兼容后端未来新增的子类 */
  block_type: string
  role: BlockRole
  content: string
  created_at?: string
}

export interface QuestionBlock extends BaseContextBlock {
  block_type: 'question'
}

export interface AnswerBlock extends BaseContextBlock {
  block_type: 'answer'
  reference: ReferenceChunk[]
}

/** quiz_set FunctionBlock 内单道题目（已脱敏，无答案字段） */
export interface QuizQuestion {
  id: string
  type: 'choice' | 'short_answer'
  stem: string
  options?: Array<{ id: string; text: string }>
  difficulty?: string
  cognitive_dimension?: string
  exam_point_summary?: string
}

/** quiz_set FunctionBlock 的 arguments 结构 */
export interface QuizSetArguments {
  quiz_id: string
  questions: QuizQuestion[]
}

export interface FunctionBlock extends BaseContextBlock {
  block_type: 'function'
  function_name: string
  arguments: Record<string, unknown>
  /** 返回 block 指向调用 block 的 block_id（role=user 时为 null） */
  call_block_id: string | null
  /** 前端渲染颜色（CSS 合法颜色字符串），为 null/undefined 时采用默认样式 */
  color?: string | null
}

export interface ToolBlock extends BaseContextBlock {
  block_type: 'tool'
  tool_name: string
  arguments: Record<string, unknown>
  /** 对应 ToolReturnBlock.block_id（回填后非 null） */
  call_block_id: string | null
  tool_schema?: Record<string, unknown> | null
  /** 为 false 时不渲染本块（与工具声明 show_call_details 一致；缺省为 true 以兼容旧数据） */
  show_call_details?: boolean
}

export interface ToolReturnBlock extends BaseContextBlock {
  block_type: 'tool_return'
  tool_name: string
  /** 对应发起调用的 ToolBlock.block_id */
  call_block_id: string | null
  result: unknown
  is_error: boolean
  /** 与对应 ToolBlock 成对；为 false 时不渲染本块 */
  show_call_details?: boolean
}

/** 作答 ReturnBlock 的结构化 return_value */
export interface QuizReturnValue {
  status: 'submitted' | 'abandoned'
  submitted_at: string
  quiz_block_id: string
  /** 每题 id 与用户作答 */
  answers: Array<{ question_id: string; user_answer: string }>
  /** 每题题干前 N 字，用于摘要展示 */
  stems_preview: string[]
}

export interface ReturnBlock extends BaseContextBlock {
  block_type: 'return'
  /** 指向对应 FunctionBlock 的 block_id */
  call_block_id: string | null
  return_value: QuizReturnValue | null
  visible_to_llm?: boolean
  /** 与对应 FunctionBlock 保持一致的渲染颜色 */
  color?: string | null
}

/** Discriminated union；未知 block_type 保持 BaseContextBlock 类型 */
export type ContextBlock = QuestionBlock | AnswerBlock | FunctionBlock | ReturnBlock | ToolBlock | ToolReturnBlock | BaseContextBlock

// ---------------------------------------------------------------------------
// 题库体系
// ---------------------------------------------------------------------------

export type QuestionType = 'choice' | 'short_answer'

/** 认知维度枚举值（空字符串表示未填写） */
export type CognitiveDimension = '' | 'memorize' | 'understand' | 'apply' | 'analyze'

/** 难度枚举值（空字符串表示未填写） */
export type DifficultyLevel = '' | 'easy' | 'medium' | 'hard'

/** 题目公共字段 */
export interface BaseQuestion {
  id: string
  type: QuestionType
  stem: string
  analysis: string | null
  exam_point_summary: string
  cognitive_dimension: CognitiveDimension
  difficulty: DifficultyLevel
  /** 服务端填充，三元组任意为空时为 true；前端只读展示 */
  is_incomplete?: boolean
}

export interface OptionItem {
  id: string
  text: string
}

export interface ChoiceQuestion extends BaseQuestion {
  type: 'choice'
  options: OptionItem[]
  correct_option_ids: string[]
}

export interface ShortAnswerQuestion extends BaseQuestion {
  type: 'short_answer'
  correct_answer: string
}

export type QuestionUnion = ChoiceQuestion | ShortAnswerQuestion

export interface QuestionSet {
  title: string
  description: string
  questions: QuestionUnion[]
}

export interface QuestionBank {
  sets: QuestionSet[]
  question_count: number
  incomplete_count: number
}

export interface QuestionBankMeta {
  has_bank: boolean
  set_count: number
  question_count: number
  incomplete_count: number
}

/** PUT /question-bank 响应 */
export interface UpsertQuestionBankResponse {
  message: string
  bank: QuestionBank
  enrich_report: {
    enriched_count: number
    skipped_count: number
    failed_count: number
    failed_questions: string[]
  }
}

/** /ask 接口响应 */
export interface AskResponse {
  block_id: string
  block_index: number
  block_type: string
  role: BlockRole
  content: string
  reference: ReferenceChunk[]
  course_id: string
  session_id: string
  warnings: string[]
}

/** /sessions/{id} 接口响应中的 session 详情 */
export interface SessionDetail extends SessionItem {
  blocks: ContextBlock[]
}
