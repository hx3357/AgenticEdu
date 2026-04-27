/**
 * 单个题单编辑器（题单标题/描述 + 题目列表）
 */
import type { QuestionSet, QuestionUnion } from '../../types/api'
import { QUESTION_TYPE_REGISTRY } from './registry'

interface Props {
  value: QuestionSet
  setIndex: number
  onChange: (updated: QuestionSet) => void
  onRemove: () => void
  onMoveUp: () => void
  onMoveDown: () => void
  isFirst: boolean
  isLast: boolean
}

export function QuestionSetEditor({
  value,
  setIndex,
  onChange,
  onRemove,
  onMoveUp,
  onMoveDown,
  isFirst,
  isLast,
}: Props) {
  function patchSet(partial: Partial<QuestionSet>) {
    onChange({ ...value, ...partial })
  }

  function updateQuestion(idx: number, updated: QuestionUnion) {
    const questions = value.questions.map((q, i) => (i === idx ? updated : q))
    patchSet({ questions })
  }

  function removeQuestion(idx: number) {
    patchSet({ questions: value.questions.filter((_, i) => i !== idx) })
  }

  function moveQuestion(idx: number, dir: -1 | 1) {
    const qs = [...value.questions]
    const target = idx + dir
    if (target < 0 || target >= qs.length) return
    ;[qs[idx], qs[target]] = [qs[target], qs[idx]]
    patchSet({ questions: qs })
  }

  function addQuestion(type: string) {
    const spec = QUESTION_TYPE_REGISTRY[type]
    if (!spec) return
    patchSet({ questions: [...value.questions, spec.createDefault()] })
  }

  return (
    <div className="qb-set-card">
      {/* 题单头部 */}
      <div className="qb-set-header">
        <div className="qb-set-meta">
          <input
            className="qb-set-title-input"
            placeholder="题单标题"
            value={value.title}
            onChange={(e) => patchSet({ title: e.target.value })}
          />
          <input
            className="qb-set-desc-input"
            placeholder="题单描述（可选）"
            value={value.description}
            onChange={(e) => patchSet({ description: e.target.value })}
          />
        </div>
        <div className="qb-set-actions">
          <button
            type="button"
            className="btn-icon"
            onClick={onMoveUp}
            disabled={isFirst}
            title="上移题单"
          >
            ↑
          </button>
          <button
            type="button"
            className="btn-icon"
            onClick={onMoveDown}
            disabled={isLast}
            title="下移题单"
          >
            ↓
          </button>
          <button
            type="button"
            className="btn btn-danger btn-icon"
            onClick={() => {
              if (window.confirm(`确认删除题单「${value.title || `题单 ${setIndex + 1}`}」及其所有题目？`))
                onRemove()
            }}
            title="删除题单"
          >
            ✕
          </button>
        </div>
      </div>

      {/* 题目列表 */}
      {value.questions.length === 0 && (
        <div className="muted qb-empty-hint">暂无题目，请点击下方按钮添加</div>
      )}
      {value.questions.map((q, idx) => {
        const spec = QUESTION_TYPE_REGISTRY[q.type]
        if (!spec) return null
        const { Editor } = spec
        return (
          <div key={q.id ?? idx} className="qb-question-card">
            <div className="qb-question-header">
              <span className="qb-question-num muted">
                {setIndex + 1}-{idx + 1}
              </span>
              <span className="qb-question-type-badge">{spec.label}</span>
              <div className="qb-question-actions">
                <button
                  type="button"
                  className="btn-icon"
                  onClick={() => moveQuestion(idx, -1)}
                  disabled={idx === 0}
                  title="上移题目"
                >
                  ↑
                </button>
                <button
                  type="button"
                  className="btn-icon"
                  onClick={() => moveQuestion(idx, 1)}
                  disabled={idx === value.questions.length - 1}
                  title="下移题目"
                >
                  ↓
                </button>
                <button
                  type="button"
                  className="btn btn-danger btn-icon"
                  onClick={() => {
                    if (window.confirm('确认删除此题目？')) removeQuestion(idx)
                  }}
                  title="删除题目"
                >
                  ✕
                </button>
              </div>
            </div>
            <Editor value={q} onChange={(updated) => updateQuestion(idx, updated)} />
          </div>
        )
      })}

      {/* 添加题目按钮 */}
      <div className="qb-add-question-bar">
        {Object.values(QUESTION_TYPE_REGISTRY).map((spec) => (
          <button
            key={spec.type}
            type="button"
            className="btn btn-outline qb-btn-small"
            onClick={() => addQuestion(spec.type)}
          >
            + {spec.label}
          </button>
        ))}
      </div>
    </div>
  )
}
