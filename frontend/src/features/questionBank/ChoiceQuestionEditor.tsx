/**
 * 选择题编辑器
 * 支持任意数量选项、单选/多选均兼容
 */
import type { ChoiceQuestion, OptionItem } from '../../types/api'
import { QuestionMetaFields } from './QuestionMetaFields'

interface Props {
  value: ChoiceQuestion
  onChange: (q: ChoiceQuestion) => void
}

function makeOptionId(index: number): string {
  return String.fromCharCode(65 + index) // A, B, C, ...
}

export function ChoiceQuestionEditor({ value, onChange }: Props) {
  function patch(partial: Partial<ChoiceQuestion>) {
    onChange({ ...value, ...partial })
  }

  function addOption() {
    const newId = makeOptionId(value.options.length)
    patch({ options: [...value.options, { id: newId, text: '' }] })
  }

  function removeOption(idx: number) {
    const removed = value.options[idx]
    // 过滤后按新位置重排字母 id（删 B → 剩余 A C D 重排为 A B C）
    const kept = value.options.filter((_, i) => i !== idx)
    const reassigned = kept.map((o, i) => ({ ...o, id: makeOptionId(i) }))
    // 被删选项的旧 id → 重排后同位置的新 id 映射
    const oldToNew: Record<string, string> = {}
    kept.forEach((o, i) => { oldToNew[o.id] = makeOptionId(i) })
    patch({
      options: reassigned,
      correct_option_ids: value.correct_option_ids
        .filter((id) => id !== removed.id)
        .map((id) => oldToNew[id] ?? id),
    })
  }

  function updateOption(idx: number, partial: Partial<OptionItem>) {
    const updated = value.options.map((o, i) => (i === idx ? { ...o, ...partial } : o))
    patch({ options: updated })
  }

  function toggleCorrect(optId: string) {
    const already = value.correct_option_ids.includes(optId)
    patch({
      correct_option_ids: already
        ? value.correct_option_ids.filter((id) => id !== optId)
        : [...value.correct_option_ids, optId],
    })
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

      <div className="qb-options-section">
        <div className="qb-options-header">
          <span className="muted" style={{ fontSize: 12 }}>选项（勾选正确答案）</span>
          <button type="button" className="btn btn-outline qb-btn-small" onClick={addOption}>
            + 选项
          </button>
        </div>
        {value.options.map((opt, idx) => (
          <div key={opt.id} className="qb-option-row">
            <input
              type="checkbox"
              checked={value.correct_option_ids.includes(opt.id)}
              onChange={() => toggleCorrect(opt.id)}
              title="标记为正确答案"
            />
            <span className="qb-option-id">{opt.id}</span>
            <input
              className="qb-option-text"
              placeholder={`选项 ${opt.id}`}
              value={opt.text}
              onChange={(e) => updateOption(idx, { text: e.target.value })}
            />
            <button
              type="button"
              className="btn-icon qb-btn-del"
              onClick={() => removeOption(idx)}
              title="删除此选项"
              disabled={value.options.length <= 2}
            >
              ✕
            </button>
          </div>
        ))}
      </div>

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

      <QuestionMetaFields value={value} onChange={(p) => patch(p as Partial<ChoiceQuestion>)} />
    </div>
  )
}
