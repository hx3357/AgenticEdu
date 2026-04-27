/**
 * ContextBlock 类型图标
 * 每种 block_type 及 role 对应独立 SVG 图标。
 */

import type { BlockRole } from '../../types/api'

interface IconProps {
  size?: number
  className?: string
}

/** 用户提问图标 */
export function QuestionIcon({ size = 16, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <circle cx="8" cy="8" r="7" stroke="currentColor" strokeWidth="1.5" />
      <text x="8" y="12" textAnchor="middle" fontSize="10" fill="currentColor" fontWeight="bold">
        ?
      </text>
    </svg>
  )
}

/** Agent 回答图标 */
export function AnswerIcon({ size = 16, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect x="1" y="2" width="14" height="10" rx="2" stroke="currentColor" strokeWidth="1.5" />
      <path d="M4 14l3-2h5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

/** 功能调用图标（用户侧） */
export function FunctionCallIcon({ size = 16, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M3 3h2l1.5 10M7 3h6M10 3l-2 10M5 7h5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

/** 功能返回图标（agent 侧） */
export function FunctionReturnIcon({ size = 16, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M3 3h10l-1 10H4L3 3z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M6 7l2 2 2-2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

/** 系统消息图标 */
export function SystemIcon({ size = 16, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect x="1" y="3" width="14" height="10" rx="2" stroke="currentColor" strokeWidth="1.5" />
      <path d="M4 8h8M4 11h5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

/** 工具调用图标（LLM 发起） */
export function ToolCallIcon({ size = 16, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M10 2a4 4 0 0 1 1 7.9V14H9v-4.1A4 4 0 0 1 10 2z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M7 5H3M5 8H2M7 11H4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

/** 工具返回图标 */
export function ToolReturnIcon({ size = 16, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M10 2a4 4 0 0 1 1 7.9V14H9v-4.1A4 4 0 0 1 10 2z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M4 6l2 2-2 2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

/** 根据 role 返回默认回退图标 */
export function RoleFallbackIcon({ role, size = 16, className }: IconProps & { role: BlockRole }) {
  if (role === 'user') return <QuestionIcon size={size} className={className} />
  if (role === 'assistant') return <AnswerIcon size={size} className={className} />
  return <SystemIcon size={size} className={className} />
}
