/**
 * 管理员题库 JSON 原始编辑器
 *
 * - 显示题库的 JSON 表示，管理员可直接编辑
 * - 「格式化」：对当前 textarea 内容 pretty-print
 * - 「保存」：JSON.parse → PUT /question-bank；后端校验失败时在页内显示 detail
 * - 「重置为服务器值」：回滚到最近一次从服务器拉到的内容
 * - 保存成功后不自动关闭，方便继续调试
 */
import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Modal } from '../../components/Modal'
import { useAuth } from '../auth/AuthContext'
import { getQuestionBank, upsertQuestionBank } from '../../services/api/questionBank'
import { displayNotification } from '../notifications/NotificationContext'

const EMPTY_BANK = JSON.stringify({ sets: [] }, null, 2)

interface Props {
  open: boolean
  courseId: string
  courseName: string
  onClose: () => void
}

export function QuestionBankJsonDialog({ open, courseId, courseName, onClose }: Props) {
  const { token } = useAuth()
  const queryClient = useQueryClient()
  const [text, setText] = useState(EMPTY_BANK)
  const [parseError, setParseError] = useState<string | null>(null)
  const [apiError, setApiError] = useState<string | null>(null)
  const serverTextRef = useRef(EMPTY_BANK)

  // getQuestionBank 在 404 时返回 null（未建立题库），其余非 2xx 才抛错
  const { data, isLoading, isError } = useQuery({
    queryKey: ['questionBank', courseId],
    queryFn: () => getQuestionBank(token!, courseId),
    enabled: open && !!token,
    retry: false,
  })

  useEffect(() => {
    // data 为 null 时表示课程尚未建立题库，显示空模板
    const json = data ? JSON.stringify(data.bank, null, 2) : EMPTY_BANK
    serverTextRef.current = json
    setText(json)
  }, [data])

  const saveMutation = useMutation({
    mutationFn: async () => {
      let parsed: { sets: unknown[] }
      try {
        parsed = JSON.parse(text) as { sets: unknown[] }
      } catch (e) {
        throw new Error(`JSON 解析失败: ${(e as Error).message}`)
      }
      return upsertQuestionBank(token!, courseId, parsed)
    },
    onSuccess: async () => {
      setApiError(null)
      await queryClient.invalidateQueries({ queryKey: ['questionBank', courseId] })
      await queryClient.invalidateQueries({ queryKey: ['courseDetail', courseId] })
      displayNotification({ type: 'info', title: '保存成功', content: '题库已更新' })
    },
    onError: (err: Error) => {
      setApiError(err.message)
    },
  })

  function handleFormat() {
    setParseError(null)
    try {
      const obj = JSON.parse(text)
      setText(JSON.stringify(obj, null, 2))
    } catch (e) {
      setParseError(`JSON 格式错误: ${(e as Error).message}`)
    }
  }

  function handleReset() {
    setText(serverTextRef.current)
    setParseError(null)
    setApiError(null)
  }

  return (
    <Modal open={open} title={`题库管理（JSON）— ${courseName}`} onClose={onClose} maxWidth={780}>
      {isLoading ? (
        <div className="muted">加载题库中...</div>
      ) : isError ? (
        <div className="muted">加载题库失败，请关闭后重试。</div>
      ) : (
        <>
          <div className="qb-json-toolbar">
            <button type="button" className="btn btn-outline qb-btn-small" onClick={handleFormat}>
              格式化
            </button>
            <button type="button" className="btn btn-outline qb-btn-small" onClick={handleReset}>
              重置为服务器值
            </button>
          </div>

          <textarea
            className="qb-json-editor"
            value={text}
            onChange={(e) => {
              setText(e.target.value)
              setParseError(null)
              setApiError(null)
            }}
            spellCheck={false}
          />

          {parseError && <div className="qb-json-error">{parseError}</div>}
          {apiError && <div className="qb-json-error">{apiError}</div>}

          <div className="qb-dialog-footer">
            <button
              type="button"
              className="btn"
              onClick={() => saveMutation.mutate()}
              disabled={saveMutation.isPending}
            >
              {saveMutation.isPending ? '保存中...' : '保存'}
            </button>
            <button type="button" className="btn btn-outline" onClick={onClose}>
              关闭
            </button>
          </div>
        </>
      )}
    </Modal>
  )
}
