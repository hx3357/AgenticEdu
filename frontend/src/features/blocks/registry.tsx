/**
 * Block 渲染注册表
 *
 * 前端已知的 block_type 对应具体渲染组件；
 * 未命中注册表时由 BlockRenderer 按 role 回退到 FallbackBlockView。
 *
 * 特殊规则：
 *  - FUNCTION block 由 FunctionBlockView 兜底，quiz_set 子类型由 BlockRenderer 层单独处理
 *  - RETURN block 注册到 QuizReturnBlockView（quiz 作答回执）
 */

import type { ComponentType } from 'react'
import type { AnswerBlock, BaseContextBlock, FunctionBlock, QuestionBlock, ReturnBlock, ToolBlock, ToolReturnBlock } from '../../types/api'
import { BLOCK_TYPE } from '../../types/api'
import { AnswerBlockView } from './views/AnswerBlockView'
import { FunctionBlockView } from './views/FunctionBlockView'
import { QuestionBlockView } from './views/QuestionBlockView'
import { QuizReturnBlockView } from './views/QuizReturnBlockView'
import { ToolBlockView, ToolReturnBlockView } from './views/ToolBlockView'

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const blockRenderers: Partial<Record<string, ComponentType<{ block: any }>>> = {
  [BLOCK_TYPE.QUESTION]: QuestionBlockView as ComponentType<{ block: QuestionBlock }>,
  [BLOCK_TYPE.ANSWER]: AnswerBlockView as ComponentType<{ block: AnswerBlock }>,
  [BLOCK_TYPE.FUNCTION]: FunctionBlockView as ComponentType<{ block: FunctionBlock }>,
  [BLOCK_TYPE.RETURN]: QuizReturnBlockView as ComponentType<{ block: ReturnBlock }>,
  [BLOCK_TYPE.TOOL]: ToolBlockView as ComponentType<{ block: ToolBlock }>,
  [BLOCK_TYPE.TOOL_RETURN]: ToolReturnBlockView as ComponentType<{ block: ToolReturnBlock }>,
}

export function getBlockRenderer(blockType: string): ComponentType<{ block: BaseContextBlock }> | undefined {
  return blockRenderers[blockType] as ComponentType<{ block: BaseContextBlock }> | undefined
}
