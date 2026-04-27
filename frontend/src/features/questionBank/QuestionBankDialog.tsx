/**
 * 教师端题库编辑二级 Modal
 *
 * 打开时拉取完整题库，提供题单/题目的结构化 CRUD，
 * 保存时调用 PUT /question-bank（后端会自动补全元信息三元组并 embed）。
 */
import { useState, useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Modal } from '../../components/Modal'
import { useAuth } from '../auth/AuthContext'
import {
  deleteQuestionBank,
  getQuestionBank,
  upsertQuestionBank,
} from '../../services/api/questionBank'
import { displayNotification } from '../notifications/NotificationContext'
import type { QuestionSet } from '../../types/api'
import { QuestionSetEditor } from './QuestionSetEditor'

const QB_MODAL_MAX_WIDTH = 860

interface Props {
  open: boolean
  courseId: string
  courseName: string
  onClose: () => void
}

function emptySet(): QuestionSet {
  return { title: '', description: '', questions: [] }
}

export function QuestionBankDialog({ open, courseId, courseName, onClose }: Props) {
  const { token } = useAuth()
  const queryClient = useQueryClient()

  // getQuestionBank 在 404 时返回 null（未建立题库），其余非 2xx 才抛错
  const { data, isLoading, isError } = useQuery({
    queryKey: ['questionBank', courseId],
    queryFn: () => getQuestionBank(token!, courseId),
    enabled: open && !!token,
    // null 返回值（404 → 无题库）不应触发重试
    retry: false,
  })

  const [sets, setSets] = useState<QuestionSet[]>([])

  // data 为 null 时表示后端 404（课程尚无题库），视为空题库
  useEffect(() => {
    if (data) {
      setSets(data.bank.sets)
    } else if (!isLoading) {
      // null（404）或 undefined（未请求）都初始化为空列表
      setSets([])
    }
  }, [data, isLoading])

  const saveMutation = useMutation({
    mutationFn: () => upsertQuestionBank(token!, courseId, { sets }),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ['questionBank', courseId] })
      await queryClient.invalidateQueries({ queryKey: ['courseDetail', courseId] })
      const r = res.enrich_report
      displayNotification({
        type: 'info',
        title: '题库保存成功',
        content: `自动补全 ${r.enriched_count} 题，跳过 ${r.skipped_count} 题${r.failed_count > 0 ? `，失败 ${r.failed_count} 题` : ''}`,
      })
      onClose()
    },
    onError: (err: Error) => {
      displayNotification({ type: 'error', title: '保存失败', content: err.message })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: () => deleteQuestionBank(token!, courseId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['questionBank', courseId] })
      await queryClient.invalidateQueries({ queryKey: ['courseDetail', courseId] })
      displayNotification({ type: 'info', title: '操作成功', content: '题库已删除' })
      onClose()
    },
    onError: (err: Error) => {
      displayNotification({ type: 'error', title: '删除失败', content: err.message })
    },
  })

  function addSet() {
    setSets((prev) => [...prev, emptySet()])
  }

  function updateSet(idx: number, updated: QuestionSet) {
    setSets((prev) => prev.map((s, i) => (i === idx ? updated : s)))
  }

  function removeSet(idx: number) {
    setSets((prev) => prev.filter((_, i) => i !== idx))
  }

  function moveSet(idx: number, dir: -1 | 1) {
    const next = [...sets]
    const target = idx + dir
    if (target < 0 || target >= next.length) return
      ;[next[idx], next[target]] = [next[target], next[idx]]
    setSets(next)
  }

  // data !== null 且不在 loading 时说明题库已存在（用于显示「删除题库」按钮）
  const hasBank = data !== null && data !== undefined

  return (
    <Modal open={open} title={`${courseName} — 题库编辑`} onClose={onClose} maxWidth={QB_MODAL_MAX_WIDTH}>
      {isLoading ? (
        <div className="muted">加载题库中...</div>
      ) : isError ? (
        <div className="muted">加载题库失败，请关闭后重试。</div>
      ) : (
        <>
          {sets.length === 0 && (
            <div className="muted qb-empty-hint">暂无题单，点击下方「+ 新增题单」开始创建。</div>
          )}

          {sets.map((s, idx) => (
            <QuestionSetEditor
              key={idx}
              value={s}
              setIndex={idx}
              onChange={(updated) => updateSet(idx, updated)}
              onRemove={() => removeSet(idx)}
              onMoveUp={() => moveSet(idx, -1)}
              onMoveDown={() => moveSet(idx, 1)}
              isFirst={idx === 0}
              isLast={idx === sets.length - 1}
            />
          ))}

          <button type="button" className="btn btn-outline qb-add-set-btn" onClick={addSet}>
            + 新增题单
          </button>

          <div className="qb-dialog-footer">
            <button
              type="button"
              className="btn"
              onClick={() => saveMutation.mutate()}
              disabled={saveMutation.isPending}
            >
              {saveMutation.isPending ? '保存中（AI 归纳元信息）...' : '保存题库'}
            </button>
            {hasBank && (
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => {
                  if (window.confirm('确认删除整个题库？此操作不可撤销。'))
                    deleteMutation.mutate()
                }}
                disabled={deleteMutation.isPending}
              >
                {deleteMutation.isPending ? '删除中...' : '删除题库'}
              </button>
            )}
            <button type="button" className="btn btn-outline" onClick={onClose}>
              取消
            </button>
          </div>
        </>
      )}
    </Modal>
  )
}
