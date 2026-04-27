/**
 * 题目类型注册表（数据驱动）
 *
 * 新增题目类型步骤：
 *  1. 定义 XxxQuestion 类型（types/api.ts）
 *  2. 实现 XxxQuestionEditor 组件
 *  3. 在 QUESTION_TYPE_REGISTRY 中登记
 */
import React from 'react'
import type { ChoiceQuestion, QuestionUnion, ShortAnswerQuestion } from '../../types/api'
import { ChoiceQuestionEditor } from './ChoiceQuestionEditor'
import { ShortAnswerQuestionEditor } from './ShortAnswerQuestionEditor'

export interface QuestionTypeSpec<Q extends QuestionUnion = QuestionUnion> {
  type: Q['type']
  label: string
  createDefault(): Q
  validate(q: Q): string | null
  Editor: React.ComponentType<{ value: Q; onChange: (q: Q) => void }>
}

function makeId(): string {
  return `q_${Math.random().toString(36).slice(2, 10)}`
}

const choiceSpec: QuestionTypeSpec<ChoiceQuestion> = {
  type: 'choice',
  label: '选择题',
  createDefault: () => ({
    id: makeId(),
    type: 'choice',
    stem: '',
    analysis: null,
    exam_point_summary: '',
    cognitive_dimension: '',
    difficulty: '',
    options: [
      { id: 'A', text: '' },
      { id: 'B', text: '' },
    ],
    correct_option_ids: [],
  }),
  validate(q) {
    if (!q.stem.trim()) return '题干不能为空'
    if (q.options.length < 2) return '至少需要 2 个选项'
    if (q.options.some((o) => !o.text.trim())) return '选项文本不能为空'
    if (q.correct_option_ids.length === 0) return '请选择至少一个正确答案'
    return null
  },
  Editor: ChoiceQuestionEditor as React.ComponentType<{ value: QuestionUnion; onChange: (q: QuestionUnion) => void }>,
}

const shortAnswerSpec: QuestionTypeSpec<ShortAnswerQuestion> = {
  type: 'short_answer',
  label: '简答题',
  createDefault: () => ({
    id: makeId(),
    type: 'short_answer',
    stem: '',
    analysis: null,
    exam_point_summary: '',
    cognitive_dimension: '',
    difficulty: '',
    correct_answer: '',
  }),
  validate(q) {
    if (!q.stem.trim()) return '题干不能为空'
    if (!q.correct_answer.trim()) return '参考答案不能为空'
    return null
  },
  Editor: ShortAnswerQuestionEditor as React.ComponentType<{ value: QuestionUnion; onChange: (q: QuestionUnion) => void }>,
}

export const QUESTION_TYPE_REGISTRY: Record<string, QuestionTypeSpec> = {
  choice: choiceSpec,
  short_answer: shortAnswerSpec,
}

/** 认知维度选项（含未填写） */
export const COGNITIVE_DIMENSION_OPTIONS: { value: string; label: string }[] = [
  { value: '', label: '未填写' },
  { value: 'memorize', label: '记忆' },
  { value: 'understand', label: '理解' },
  { value: 'apply', label: '应用' },
  { value: 'analyze', label: '分析' },
]

/** 难度选项（含未填写） */
export const DIFFICULTY_OPTIONS: { value: string; label: string }[] = [
  { value: '', label: '未填写' },
  { value: 'easy', label: '简单' },
  { value: 'medium', label: '中等' },
  { value: 'hard', label: '困难' },
]
