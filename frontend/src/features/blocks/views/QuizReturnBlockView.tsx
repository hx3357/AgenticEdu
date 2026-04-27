/**
 * QuizReturnBlockView
 *
 * 渲染 block_type="return" 的 ReturnBlock（quiz 作答回执）：
 *  - 显示 "已提交题目「题干前N字」…" 或 "已放弃题目…"
 *  - 提供"查看题单"按钮，平滑滚动到对应的 quiz_set FunctionBlock
 */

import type { CSSProperties } from 'react'
import type { ReturnBlock } from '../../../types/api'

interface Props {
  block: ReturnBlock
}

const MAX_STEMS_SHOWN = 3

export function QuizReturnBlockView({ block }: Props) {
  const rv = block.return_value
  const status = rv?.status ?? 'submitted'
  const stems = rv?.stems_preview ?? []

  const colorStyle: CSSProperties = block.color
    ? {
        borderColor: block.color,
        backgroundColor: `color-mix(in srgb, ${block.color} 8%, transparent)`,
      }
    : {}

  function scrollToQuizBlock() {
    if (!block.call_block_id) return
    const target = document.getElementById(`block-${block.call_block_id}`)
    target?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  // 构建题目摘要文案
  const actionLabel = status === 'abandoned' ? '已放弃题目' : '已提交题目'
  const total = stems.length
  let stemsText = ''
  if (total > 0) {
    const shown = stems.slice(0, MAX_STEMS_SHOWN)
    stemsText = shown.map((s) => `「${s}…」`).join(' ')
    if (total > MAX_STEMS_SHOWN) {
      stemsText += ` 等 ${total} 题`
    }
  }

  return (
    <div id={`block-${block.block_id}`} className="context-block context-block--function" style={colorStyle}>
      <div className="quiz-return-block">
        <span className="quiz-return-block__status">{actionLabel}</span>
        {stemsText && <span className="quiz-return-block__stems">{stemsText}</span>}
        {block.call_block_id && (
          <button
            className="btn btn-outline btn-xs quiz-return-block__link"
            onClick={scrollToQuizBlock}
            title="跳转到对应题单"
          >
            查看题单
          </button>
        )}
      </div>
    </div>
  )
}
