import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { BlockRenderer } from '../features/blocks'
import { displayNotification } from '../features/notifications/NotificationContext'
import { createSession, getSessionDetail, listSessions, resetSession } from '../services/api/chat'
import { useChatStream } from '../hooks/useChatStream'
import type { AnswerBlock, BaseContextBlock, ContextBlock, FunctionBlock, ReturnBlock } from '../types/api'
import { BLOCK_TYPE } from '../types/api'

const QUIZ_SET_FUNCTION_NAME = 'quiz_set'

export function ChatPage() {
  const { courseId } = useParams()
  const { token } = useAuth()
  const queryClient = useQueryClient()
  const [selectedSession, setSelectedSession] = useState('')
  const [question, setQuestion] = useState('')
  const [blocks, setBlocks] = useState<ContextBlock[]>([])

  // 消息列表滚动锚点
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const sessionsQuery = useQuery({
    queryKey: ['sessions', courseId],
    queryFn: () => listSessions(token!, courseId!),
    enabled: !!token && !!courseId,
  })

  useEffect(() => {
    if (sessionsQuery.data?.default_session_id && !selectedSession) {
      setSelectedSession(sessionsQuery.data.default_session_id)
    }
  }, [selectedSession, sessionsQuery.data])

  const detailQuery = useQuery({
    queryKey: ['session-detail', selectedSession],
    queryFn: () => getSessionDetail(token!, selectedSession),
    enabled: !!token && !!selectedSession,
  })

  useEffect(() => {
    if (detailQuery.data) {
      // 处理反序列化警告
      const warnings = detailQuery.data.warnings ?? []
      for (const w of warnings) {
        displayNotification({ caller: 'ChatPage', type: 'warning', title: '上下文加载警告', content: w })
      }
      setBlocks(detailQuery.data.blocks ?? [])
    }
  }, [detailQuery.data])

  const { chatStatus, streamingContent, sendMessage, submitQuiz } = useChatStream({
    courseId: courseId ?? '',
    sessionId: selectedSession,
    token: token ?? '',
    onMessageComplete: (answerBlock: AnswerBlock, sentQuestion: string, isQuizSubmit: boolean) => {
      if (isQuizSubmit) {
        // quiz 批改回合：只追加 AnswerBlock，不追加本地 QuestionBlock
        setBlocks((prev) => [...prev, answerBlock])
      } else {
        // 普通聊天：追加本地 QuestionBlock + AnswerBlock
        const questionBlock: BaseContextBlock = {
          block_id: `local-q-${Date.now()}`,
          block_index: -1,
          block_type: BLOCK_TYPE.QUESTION,
          role: 'user',
          content: sentQuestion,
        }
        setBlocks((prev) => [...prev, questionBlock, answerBlock])
        setQuestion('')
      }
      void queryClient.invalidateQueries({ queryKey: ['session-detail', selectedSession] })
    },
  })

  // quiz_set 相关：建 call_block_id -> ReturnBlock 索引
  const returnBlockMap = useMemo<Map<string, ReturnBlock>>(() => {
    const map = new Map<string, ReturnBlock>()
    for (const b of blocks) {
      if (b.block_type === BLOCK_TYPE.RETURN) {
        const rb = b as ReturnBlock
        if (rb.call_block_id) {
          map.set(rb.call_block_id, rb)
        }
      }
    }
    return map
  }, [blocks])

  const handleQuizSubmit = useCallback(
    (quizBlockId: string, answers: Array<{ question_id: string; user_answer: string }>) => {
      submitQuiz({ quizBlockId, answers, mode: 'submit' })
    },
    [submitQuiz],
  )

  const handleQuizAbandon = useCallback(
    (quizBlockId: string) => {
      submitQuiz({ quizBlockId, answers: [], mode: 'abandon' })
    },
    [submitQuiz],
  )

  // 历史 blocks + 流式"幽灵" AnswerBlock
  const displayBlocks = useMemo<ContextBlock[]>(() => {
    if (chatStatus === 'loading') {
      const ghostQuestion: BaseContextBlock = {
        block_id: 'ghost-q',
        block_index: -1,
        block_type: BLOCK_TYPE.QUESTION,
        role: 'user',
        content: question,
      }
      const ghostAnswer: AnswerBlock = {
        block_id: 'ghost-a',
        block_index: -1,
        block_type: BLOCK_TYPE.ANSWER,
        role: 'assistant',
        content: '',
        reference: [],
      }
      return [...blocks, ghostQuestion, ghostAnswer]
    }
    if (chatStatus === 'generating') {
      const ghostQuestion: BaseContextBlock = {
        block_id: 'ghost-q',
        block_index: -1,
        block_type: BLOCK_TYPE.QUESTION,
        role: 'user',
        content: question,
      }
      const ghostAnswer: AnswerBlock = {
        block_id: 'ghost-a',
        block_index: -1,
        block_type: BLOCK_TYPE.ANSWER,
        role: 'assistant',
        content: streamingContent,
        reference: [],
      }
      return [...blocks, ghostQuestion, ghostAnswer]
    }
    return blocks
  }, [blocks, chatStatus, streamingContent, question])

  // blocks 更新时自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [displayBlocks])

  const activeSessionTitle = useMemo(
    () => sessionsQuery.data?.sessions.find((item) => item.session_code === selectedSession)?.title ?? '会话',
    [selectedSession, sessionsQuery.data],
  )

  const isBusy = chatStatus !== 'ready'

  return (
    <div className="chat-layout">
      <aside className="chat-sessions">
        <div className="chat-sessions-head">
          <strong>会话列表</strong>
          <button
            className="btn btn-outline"
            onClick={async () => {
              const created = await createSession(token!, courseId!, `新会话-${Date.now().toString().slice(-4)}`)
              setSelectedSession(created.session.session_code)
              await queryClient.invalidateQueries({ queryKey: ['sessions', courseId] })
            }}
          >
            新建
          </button>
        </div>
        {(sessionsQuery.data?.sessions ?? []).map((session) => (
          <button
            key={session.session_code}
            className={`session-item ${session.session_code === selectedSession ? 'active' : ''}`}
            onClick={() => setSelectedSession(session.session_code)}
          >
            {session.title}
          </button>
        ))}
      </aside>
      <section className="chat-main">
        <div className="chat-head">
          <h3>{activeSessionTitle}</h3>
          <button
            className="btn btn-outline"
            onClick={async () => {
              if (!selectedSession) return
              await resetSession(token!, selectedSession)
              await queryClient.invalidateQueries({ queryKey: ['session-detail', selectedSession] })
            }}
          >
            重置上下文
          </button>
        </div>
        <div className="chat-messages">
          {displayBlocks.map((block, idx) => {
            const isQuizSet =
              block.block_type === BLOCK_TYPE.FUNCTION &&
              (block as FunctionBlock).function_name === QUIZ_SET_FUNCTION_NAME
            const returnBlock = isQuizSet ? (returnBlockMap.get(block.block_id) ?? null) : undefined

            return (
              <BlockRenderer
                key={block.block_id ?? idx}
                block={block}
                isStreaming={block.block_id === 'ghost-a' && chatStatus === 'loading'}
                returnBlock={returnBlock}
                onQuizSubmit={isQuizSet ? handleQuizSubmit : undefined}
                onQuizAbandon={isQuizSet ? handleQuizAbandon : undefined}
                isQuizSubmitting={isQuizSet ? isBusy : undefined}
              />
            )
          })}
          {/* 滚动锚点 */}
          <div ref={messagesEndRef} />
        </div>
        <form
          className="chat-input"
          onSubmit={(e) => {
            e.preventDefault()
            sendMessage(question)
          }}
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="输入问题..."
            disabled={isBusy}
          />
          <button className="btn" type="submit" disabled={isBusy}>
            {isBusy ? <span className="btn-spinner" /> : '发送'}
          </button>
        </form>
      </section>
    </div>
  )
}
