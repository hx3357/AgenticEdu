import { useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useDebug } from '../../debug/DebugContext'
import type { AnswerBlock, ReferenceChunk } from '../../../types/api'
import { AnswerIcon } from '../icons'

interface Props {
  block: AnswerBlock
  /** 流式生成中时为 true，此时 content 可能为空或不完整 */
  isStreaming?: boolean
}

// 鼠标离开徽章或 tooltip 后等待此时间（ms）再隐藏，
// 使鼠标在两者之间短暂移动时不触发消失。
const TOOLTIP_HIDE_DELAY = 120

// tooltip 宽度，与 CSS 中保持一致
const TOOLTIP_WIDTH = 300

/** 悬浮显示引用详情的小徽章（Portal 版，完全脱离 DOM 层级，不被任何父容器遮挡） */
function ReferenceBadge({ chunk }: { chunk: ReferenceChunk }) {
  const badgeRef = useRef<HTMLSpanElement>(null)
  const [visible, setVisible] = useState(false)
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: 0, left: 0 })
  const hideTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const { isDebug } = useDebug()

  function scheduleHide() {
    hideTimer.current = setTimeout(() => setVisible(false), TOOLTIP_HIDE_DELAY)
  }

  function cancelHide() {
    if (hideTimer.current !== null) {
      clearTimeout(hideTimer.current)
      hideTimer.current = null
    }
  }

  function handleBadgeEnter() {
    cancelHide()
    if (badgeRef.current) {
      const rect = badgeRef.current.getBoundingClientRect()
      // 优先向右展开；若超出视口右边缘则向左对齐
      const left =
        rect.left + TOOLTIP_WIDTH > window.innerWidth
          ? rect.right - TOOLTIP_WIDTH
          : rect.left
      setPos({ top: rect.bottom + 4, left })
    }
    setVisible(true)
  }

  return (
    <>
      <span
        ref={badgeRef}
        className="reference-badge"
        onMouseEnter={handleBadgeEnter}
        onMouseLeave={scheduleHide}
      >
        [{chunk.id}]
      </span>

      {visible &&
        createPortal(
          <div
            className="reference-badge__tooltip"
            style={{ top: pos.top, left: pos.left }}
            onMouseEnter={cancelHide}
            onMouseLeave={scheduleHide}
          >
            <span className="reference-badge__tooltip-source">
              {chunk.source}
              {chunk.page ? `  第${chunk.page}页` : ''}
              {isDebug && <em>  (相似度 {chunk.score.toFixed(2)})</em>}
            </span>
            <span className="reference-badge__tooltip-content">{chunk.content}</span>
          </div>,
          document.body,
        )}
    </>
  )
}

export function AnswerBlockView({ block, isStreaming = false }: Props) {
  const hasReference = block.reference && block.reference.length > 0

  return (
    <div id={`block-${block.block_id}`} className="context-block context-block--answer">
      <div className="context-block__header">
        <AnswerIcon size={15} className="context-block__icon" />
        <span className="context-block__role-label">助手</span>
      </div>

      {block.content === '' && isStreaming ? (
        <div className="message-loading-dots">
          <span />
          <span />
          <span />
        </div>
      ) : (
        <div className="markdown-content">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{block.content}</ReactMarkdown>
        </div>
      )}

      {hasReference && (
        <>
          <hr className="reference-divider" />
          <div className="reference-list">
            {block.reference.map((chunk) => (
              <ReferenceBadge key={chunk.id} chunk={chunk} />
            ))}
          </div>
        </>
      )}
    </div>
  )
}
