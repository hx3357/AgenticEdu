import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useAuth } from '../features/auth/AuthContext'
import { createSession, getSessionDetail, listSessions, resetSession } from '../services/api/chat'
import { useChatStream } from '../hooks/useChatStream'
import type { ChatMessage } from '../types/api'

export function ChatPage() {
  const { courseId } = useParams()
  const { token } = useAuth()
  const queryClient = useQueryClient()
  const [selectedSession, setSelectedSession] = useState('')
  const [question, setQuestion] = useState('')
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([])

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
    if (detailQuery.data?.session.messages) {
      setChatMessages(detailQuery.data.session.messages)
    }
  }, [detailQuery.data])

  const { chatStatus, streamingContent, sendMessage } = useChatStream({
    courseId: courseId ?? '',
    sessionId: selectedSession,
    token: token ?? '',
    onMessageComplete: (fullAnswer, sentQuestion) => {
      setChatMessages((prev) => [
        ...prev,
        { role: 'user', content: sentQuestion },
        { role: 'assistant', content: fullAnswer },
      ])
      setQuestion('')
      void queryClient.invalidateQueries({ queryKey: ['session-detail', selectedSession] })
    },
  })

  // 历史消息 + 流式"幽灵"气泡，loading/generating 期间同时追加用户提问和助手占位消息
  const displayMessages = useMemo<ChatMessage[]>(() => {
    if (chatStatus === 'loading') {
      return [
        ...chatMessages,
        { role: 'user', content: question },
        { role: 'assistant', content: '' },
      ]
    }
    if (chatStatus === 'generating') {
      return [
        ...chatMessages,
        { role: 'user', content: question },
        { role: 'assistant', content: streamingContent },
      ]
    }
    return chatMessages
  }, [chatMessages, chatStatus, streamingContent, question])

  // 消息更新时自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [displayMessages])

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
          {displayMessages.map((item, idx) => (
            <div key={`${item.role}-${idx}`} className={`message message-${item.role}`}>
              <div className="message-role">{item.role === 'user' ? '学生' : '助手'}</div>
              {item.role === 'assistant' ? (
                item.content === '' && chatStatus === 'loading' ? (
                  // loading 状态：三点跳动加载动画
                  <div className="message-loading-dots">
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                ) : (
                  <div className="markdown-content">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{item.content}</ReactMarkdown>
                  </div>
                )
              ) : (
                <div>{item.content}</div>
              )}
            </div>
          ))}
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
