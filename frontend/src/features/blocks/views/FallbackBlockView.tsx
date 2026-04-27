import type { BaseContextBlock } from '../../../types/api'
import { RoleFallbackIcon } from '../icons'

interface Props {
  block: BaseContextBlock
}

const ROLE_LABEL: Record<string, string> = {
  user: '学生',
  assistant: '助手',
  system: '系统',
}

export function FallbackBlockView({ block }: Props) {
  return (
    <div id={`block-${block.block_id}`} className={`context-block context-block--fallback context-block--${block.role}`}>
      <div className="context-block__header">
        <RoleFallbackIcon role={block.role} size={15} className="context-block__icon" />
        <span className="context-block__role-label">{ROLE_LABEL[block.role] ?? block.role}</span>
        <span className="context-block__type-badge">{block.block_type}</span>
      </div>
      <div className="context-block__content">{block.content}</div>
    </div>
  )
}
