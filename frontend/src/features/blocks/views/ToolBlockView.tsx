import type { ToolBlock, ToolReturnBlock } from '../../../types/api'
import { ToolCallIcon, ToolReturnIcon } from '../icons'

interface ToolCallProps {
  block: ToolBlock
}

interface ToolReturnProps {
  block: ToolReturnBlock
}

export function ToolBlockView({ block }: ToolCallProps) {
  if (block.show_call_details === false) {
    return null
  }
  return (
    <div id={`block-${block.block_id}`} className="context-block context-block--tool-call">
      <div className="context-block__header">
        <ToolCallIcon size={15} className="context-block__icon" />
        <span className="context-block__role-label">调用了</span>
        <code className="context-block__function-name">{block.tool_name}</code>
        <span className="context-block__role-label">工具</span>
      </div>
    </div>
  )
}

export function ToolReturnBlockView({ block }: ToolReturnProps) {
  if (block.show_call_details === false) {
    return null
  }
  return (
    <div id={`block-${block.block_id}`} className="context-block context-block--tool-return">
      <div className="context-block__header">
        <ToolReturnIcon size={15} className="context-block__icon" />
        <code className="context-block__function-name">{block.tool_name}</code>
        <span className="context-block__role-label">
          {block.is_error ? '工具执行出错' : '工具已返回结果'}
        </span>
      </div>
    </div>
  )
}
