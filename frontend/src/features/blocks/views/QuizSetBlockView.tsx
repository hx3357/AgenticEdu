/**
 * QuizSetBlockView
 *
 * 渲染 function_name="quiz_set" 的 FunctionBlock：
 *  - 分页显示题目（每页 1 题）
 *  - 选择题：选项按钮；简答题：多行文本框
 *  - 底部：上一题 / 下一题 + 提交 / 放弃
 *  - 若对应 ReturnBlock 存在（外部通过 returnBlock prop 传入）则切换为只读回顾视图
 */

import { type CSSProperties, useState } from 'react'
import type { FunctionBlock, QuizQuestion, QuizReturnValue, ReturnBlock } from '../../../types/api'

interface Props {
  block: FunctionBlock
  /** 对应的作答 ReturnBlock（call_block_id === block.block_id），有则只读 */
  returnBlock?: ReturnBlock | null
  /** 提交答案回调 */
  onSubmit?: (quizBlockId: string, answers: Array<{ question_id: string; user_answer: string }>) => void
  /** 放弃回调 */
  onAbandon?: (quizBlockId: string) => void
  /** 当前是否正在流式生成（提交中）*/
  isSubmitting?: boolean
}

const DIFFICULTY_LABELS: Record<string, string> = {
  easy: '简单',
  medium: '中等',
  hard: '困难',
}

const TYPE_LABELS: Record<string, string> = {
  choice: '选择题',
  short_answer: '简答题',
}

export function QuizSetBlockView({ block, returnBlock, onSubmit, onAbandon, isSubmitting }: Props) {
  const args = block.arguments as { quiz_id?: string; questions?: QuizQuestion[] }
  const questions: QuizQuestion[] = args?.questions ?? []
  const quizId: string = args?.quiz_id ?? block.block_id

  const [currentIdx, setCurrentIdx] = useState(0)
  // answers: question_id -> user_answer string
  const [answers, setAnswers] = useState<Record<string, string>>({})

  const isReadonly = !!returnBlock
  const returnValue: QuizReturnValue | null = returnBlock?.return_value ?? null

  // 从 ReturnBlock 中重建只读答案映射
  const readonlyAnswers: Record<string, string> = {}
  if (returnValue?.answers) {
    for (const a of returnValue.answers) {
      readonlyAnswers[a.question_id] = a.user_answer
    }
  }

  const effectiveAnswers = isReadonly ? readonlyAnswers : answers

  const colorStyle: CSSProperties = block.color
    ? {
        borderColor: block.color,
        backgroundColor: `color-mix(in srgb, ${block.color} 8%, transparent)`,
      }
    : {}

  if (questions.length === 0) {
    return (
      <div id={`block-${block.block_id}`} className="context-block context-block--function" style={colorStyle}>
        <div className="context-block__header">
          <span className="context-block__role-label">题单</span>
          <span className="quiz-set-block__badge">无题目</span>
        </div>
      </div>
    )
  }

  const current: QuizQuestion = questions[currentIdx]
  const total = questions.length

  function handleOptionClick(optId: string) {
    if (isReadonly) return
    setAnswers((prev) => ({ ...prev, [current.id]: optId }))
  }

  function handleTextChange(val: string) {
    if (isReadonly) return
    setAnswers((prev) => ({ ...prev, [current.id]: val }))
  }

  function handleSubmit() {
    if (!onSubmit) return
    const answerList = questions.map((q) => ({
      question_id: q.id,
      user_answer: answers[q.id] ?? '',
    }))
    onSubmit(quizId, answerList)
  }

  function handleAbandon() {
    if (!onAbandon) return
    onAbandon(quizId)
  }

  const statusLabel =
    returnValue?.status === 'abandoned' ? '已放弃' : returnValue?.status === 'submitted' ? '已提交' : null

  return (
    <div id={`block-${block.block_id}`} className="context-block context-block--function" style={colorStyle}>
      <div className="quiz-set-block">
        {/* 头部 */}
        <div className="quiz-set-block__header">
          <span>题单</span>
          {statusLabel && <span className="quiz-set-block__badge">{statusLabel}</span>}
          {!isReadonly && <span className="quiz-set-block__badge">{total} 题</span>}
        </div>

        {/* 题目卡片 */}
        <div className="quiz-question-card">
          {/* 元信息 */}
          <div className="quiz-question-card__meta">
            <span>第 {currentIdx + 1} / {total} 题</span>
            {current.type && <span>{TYPE_LABELS[current.type] ?? current.type}</span>}
            {current.difficulty && <span>{DIFFICULTY_LABELS[current.difficulty] ?? current.difficulty}</span>}
          </div>

          {/* 题干 */}
          <div className="quiz-question-card__stem">{current.stem}</div>

          {/* 选项 / 输入框 */}
          {current.type === 'choice' && Array.isArray(current.options) ? (
            <div className="quiz-question-card__options">
              {current.options.map((opt) => {
                const selected = effectiveAnswers[current.id] === opt.id
                return (
                  <button
                    key={opt.id}
                    className={[
                      'quiz-option',
                      selected ? 'quiz-option--selected' : '',
                      isReadonly ? 'quiz-option--disabled' : '',
                    ]
                      .filter(Boolean)
                      .join(' ')}
                    onClick={() => handleOptionClick(opt.id)}
                    disabled={isReadonly}
                  >
                    <span className="quiz-option__key">{opt.id}</span>
                    <span>{opt.text}</span>
                  </button>
                )
              })}
            </div>
          ) : (
            <textarea
              className="quiz-short-answer-input"
              placeholder={isReadonly ? '（未作答）' : '请输入你的回答…'}
              value={effectiveAnswers[current.id] ?? ''}
              onChange={(e) => handleTextChange(e.target.value)}
              disabled={isReadonly}
            />
          )}
        </div>

        {/* 分页 */}
        <div className="quiz-set-block__pagination">
          <button
            className="btn btn-outline btn-xs"
            onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
            disabled={currentIdx === 0}
          >
            ← 上一题
          </button>
          <span>{currentIdx + 1} / {total}</span>
          <button
            className="btn btn-outline btn-xs"
            onClick={() => setCurrentIdx((i) => Math.min(total - 1, i + 1))}
            disabled={currentIdx === total - 1}
          >
            下一题 →
          </button>
        </div>

        {/* 操作按钮（仅未作答时显示） */}
        {!isReadonly && (
          <div className="quiz-set-block__actions">
            <button
              className="btn btn-outline btn-xs"
              onClick={handleAbandon}
              disabled={isSubmitting}
            >
              放弃作答
            </button>
            <button
              className="btn btn-xs"
              style={{ background: '#eab308', color: '#fff', border: 'none' }}
              onClick={handleSubmit}
              disabled={isSubmitting}
            >
              {isSubmitting ? '提交中…' : '提交答案'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
