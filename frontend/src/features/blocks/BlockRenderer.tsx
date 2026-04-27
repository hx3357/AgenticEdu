/**
 * BlockRenderer
 *
 * 多态渲染入口：先查注册表，未命中则按 role 回退到 FallbackBlockView。
 * 特殊处理：
 *  - AnswerBlock：额外传入 isStreaming 属性
 *  - quiz_set FunctionBlock：路由至 QuizSetBlockView，需要外部传入 returnBlock / callbacks
 */

import type React from 'react'
import type { AnswerBlock, BaseContextBlock, FunctionBlock, ReturnBlock } from '../../types/api'
import { BLOCK_TYPE } from '../../types/api'
import { getBlockRenderer } from './registry'
import { FallbackBlockView } from './views/FallbackBlockView'
import { QuizSetBlockView } from './views/QuizSetBlockView'

interface Props {
  block: BaseContextBlock
  /** 标记此 block 正在流式生成（仅对 AnswerBlock 有意义） */
  isStreaming?: boolean
  /** quiz_set block 对应的作答 ReturnBlock（存在时切换为只读态） */
  returnBlock?: ReturnBlock | null
  /** quiz_set 提交回调 */
  onQuizSubmit?: (quizBlockId: string, answers: Array<{ question_id: string; user_answer: string }>) => void
  /** quiz_set 放弃回调 */
  onQuizAbandon?: (quizBlockId: string) => void
  /** quiz_set 正在提交中（loading 态） */
  isQuizSubmitting?: boolean
}

const QUIZ_SET_FUNCTION_NAME = 'quiz_set'

export function BlockRenderer({
  block,
  isStreaming = false,
  returnBlock,
  onQuizSubmit,
  onQuizAbandon,
  isQuizSubmitting,
}: Props) {
  // quiz_set FunctionBlock 特化
  if (block.block_type === BLOCK_TYPE.FUNCTION) {
    const fb = block as FunctionBlock
    if (fb.function_name === QUIZ_SET_FUNCTION_NAME) {
      return (
        <QuizSetBlockView
          block={fb}
          returnBlock={returnBlock}
          onSubmit={onQuizSubmit}
          onAbandon={onQuizAbandon}
          isSubmitting={isQuizSubmitting}
        />
      )
    }
  }

  const Renderer = getBlockRenderer(block.block_type)

  if (!Renderer) {
    return <FallbackBlockView block={block} />
  }

  if (block.block_type === 'answer') {
    const AnswerRenderer = Renderer as React.ComponentType<{ block: AnswerBlock; isStreaming?: boolean }>
    return <AnswerRenderer block={block as AnswerBlock} isStreaming={isStreaming} />
  }

  return <Renderer block={block} />
}
