import type { QuestionBlock } from '../../../types/api'
import { QuestionIcon } from '../icons'

interface Props {
  block: QuestionBlock
}

export function QuestionBlockView({ block }: Props) {
  return (
    <div id={`block-${block.block_id}`} className="context-block context-block--question">
      <div className="context-block__header">
        <QuestionIcon size={15} className="context-block__icon" />
        <span className="context-block__role-label">学生</span>
      </div>
      <div className="context-block__content">{block.content}</div>
    </div>
  )
}
