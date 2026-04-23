import type { JSX } from 'react'
import type { Course, UserRole } from '../../types/api'
import type { DisplayNotificationParams } from '../notifications/types'

/** 状态回调的触发时机 */
export type StatusHook = 'beforeEnterChat' | 'beforeEdit'

/** 回调上下文，由调用方注入 */
export interface StatusContext {
  course: Course
  role: UserRole
  /** 当前登录用户的 ID，用于在回调中判断是否为课程创建者 */
  userId: number
  notify: (params: DisplayNotificationParams) => void
}

/** 一条课程状态的完整定义 */
export interface StatusDefinition {
  /** 与后端 status_flags 对应的唯一 key */
  key: string
  /** 图标的 aria-label 及 tooltip 文案 */
  label: string
  /** 纯 SVG 图标组件，接受可选 size（默认 16） */
  Icon: (props: { size?: number }) => JSX.Element
  /** 各触发时机的可选回调 */
  callbacks?: Partial<Record<StatusHook, (ctx: StatusContext) => void>>
}
