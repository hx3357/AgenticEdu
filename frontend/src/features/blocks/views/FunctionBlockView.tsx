import { type CSSProperties, useState } from 'react'
import type { FunctionBlock } from '../../../types/api'
import { FunctionCallIcon, FunctionReturnIcon } from '../icons'

interface Props {
  block: FunctionBlock
}

export function FunctionBlockView({ block }: Props) {
  const isCall = block.role === 'user'
  const Icon = isCall ? FunctionCallIcon : FunctionReturnIcon
  const roleLabel = isCall ? '功能调用' : '功能返回'

  const [hovered, setHovered] = useState(false)

  // 后端指定颜色时，将其作为边框色和背景（10% 透明度）注入内联样式
  const colorStyle: CSSProperties = block.color
    ? {
        borderColor: block.color,
        backgroundColor: `color-mix(in srgb, ${block.color} 10%, transparent)`,
      }
    : {}

  function scrollToCallBlock() {
    if (!block.call_block_id) return
    const target = document.getElementById(`block-${block.call_block_id}`)
    target?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  return (
    <div
      id={`block-${block.block_id}`}
      className="context-block context-block--function"
      style={colorStyle}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <div className="context-block__header">
        <Icon size={15} className="context-block__icon" />
        <span className="context-block__role-label">{roleLabel}</span>
        <code className="context-block__function-name">{block.function_name}</code>

        {/* 返回 block 才显示"定位调用"按钮 */}
        {!isCall && block.call_block_id && hovered && (
          <button
            className="btn btn-xs btn-outline context-block__locate-btn"
            onClick={scrollToCallBlock}
            title="定位到对应的功能调用"
          >
            ↑ 定位调用
          </button>
        )}
      </div>

      {block.content && (
        <div className="context-block__content">{block.content}</div>
      )}

      {Object.keys(block.arguments).length > 0 && (
        <pre className="context-block__arguments">
          {JSON.stringify(block.arguments, null, 2)}
        </pre>
      )}
    </div>
  )
}
