/**
 * 题目元信息折叠面板（考点概述 / 认知维度 / 难度）
 * 折叠默认收起，is_incomplete 时展示提示标签
 */
import { useState } from 'react'
import type { BaseQuestion } from '../../types/api'
import { COGNITIVE_DIMENSION_OPTIONS, DIFFICULTY_OPTIONS } from './registry'

interface QuestionMetaFieldsProps {
  value: BaseQuestion
  onChange: (patch: Partial<BaseQuestion>) => void
}

export function QuestionMetaFields({ value, onChange }: QuestionMetaFieldsProps) {
  const [open, setOpen] = useState(false)

  return (
    <div className="qb-meta-section">
      <button
        type="button"
        className="qb-meta-toggle"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <span className="qb-meta-toggle-label">元信息（用于检索）</span>
        {value.is_incomplete && (
          <span className="qb-incomplete-badge" title="三元组字段未完整填写，保存后将自动补全">
            待补全
          </span>
        )}
        <span className="qb-meta-arrow">{open ? '▲' : '▼'}</span>
      </button>

      {open && (
        <div className="qb-meta-body">
          <p className="qb-meta-hint muted">
            保存题库时后台将自动补全空字段，也可在此手动填写以覆盖自动结果。
          </p>

          <label className="qb-field-label">
            考点概述
            <textarea
              className="qb-meta-textarea"
              rows={2}
              placeholder="简要描述本题考查的核心知识点（留空将由 AI 自动生成）"
              value={value.exam_point_summary}
              onChange={(e) => onChange({ exam_point_summary: e.target.value })}
            />
          </label>

          <div className="qb-meta-row">
            <label className="qb-field-label">
              认知维度
              <select
                value={value.cognitive_dimension}
                onChange={(e) =>
                  onChange({ cognitive_dimension: e.target.value as BaseQuestion['cognitive_dimension'] })
                }
              >
                {COGNITIVE_DIMENSION_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="qb-field-label">
              难度
              <select
                value={value.difficulty}
                onChange={(e) =>
                  onChange({ difficulty: e.target.value as BaseQuestion['difficulty'] })
                }
              >
                {DIFFICULTY_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
      )}
    </div>
  )
}
