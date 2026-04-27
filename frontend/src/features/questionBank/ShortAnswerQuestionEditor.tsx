/**
 * 简答题编辑器
 */
import type { ShortAnswerQuestion } from '../../types/api'
import { QuestionMetaFields } from './QuestionMetaFields'

interface Props {
  value: ShortAnswerQuestion
  onChange: (q: ShortAnswerQuestion) => void
}

export function ShortAnswerQuestionEditor({ value, onChange }: Props) {
  function patch(partial: Partial<ShortAnswerQuestion>) {
    onChange({ ...value, ...partial })
  }

  return (
    <div className="qb-question-editor">
      <label className="qb-field-label">
        题干
        <textarea
          className="qb-stem"
          rows={3}
          placeholder="请输入题干..."
          value={value.stem}
          onChange={(e) => patch({ stem: e.target.value })}
        />
      </label>

      <label className="qb-field-label">
        参考答案
        <textarea
          className="qb-answer"
          rows={3}
          placeholder="请输入参考答案..."
          value={value.correct_answer}
          onChange={(e) => patch({ correct_answer: e.target.value })}
        />
      </label>

      <label className="qb-field-label" style={{ marginTop: 8 }}>
        解析（可空）
        <textarea
          className="qb-analysis"
          rows={2}
          placeholder="（选填）"
          value={value.analysis ?? ''}
          onChange={(e) => patch({ analysis: e.target.value || null })}
        />
      </label>

      <QuestionMetaFields value={value} onChange={(p) => patch(p as Partial<ShortAnswerQuestion>)} />
    </div>
  )
}
