import { useEffect, useReducer, useRef } from 'react'
import { getWsBaseUrl } from '../services/api/client'
import { displayNotification } from '../features/notifications/NotificationContext'
import type { AnswerBlock } from '../types/api'

// 与后端 settings.max_question_length 保持一致
const MAX_QUESTION_LENGTH = 2000

// ---------------------------------------------------------------------------
// 状态机类型
// ---------------------------------------------------------------------------

export type ChatStatus = 'ready' | 'loading' | 'generating'

interface ChatStreamState {
  status: ChatStatus
  streamingContent: string
}

type ChatAction =
  | { type: 'SEND' }
  | { type: 'FIRST_CHUNK'; chunk: string }
  | { type: 'APPEND_CHUNK'; chunk: string }
  | { type: 'COMPLETE' }
  | { type: 'ERROR' }

function reducer(state: ChatStreamState, action: ChatAction): ChatStreamState {
  switch (action.type) {
    case 'SEND':
      if (state.status !== 'ready') return state
      return { status: 'loading', streamingContent: '' }
    case 'FIRST_CHUNK':
      if (state.status !== 'loading') return state
      return { status: 'generating', streamingContent: action.chunk }
    case 'APPEND_CHUNK':
      if (state.status !== 'generating') return state
      return { ...state, streamingContent: state.streamingContent + action.chunk }
    case 'COMPLETE':
    case 'ERROR':
      return { status: 'ready', streamingContent: '' }
  }
}

// ---------------------------------------------------------------------------
// 后端 WebSocket 消息类型
// ---------------------------------------------------------------------------

interface WsChunkMessage {
  type: 'chunk'
  content: string
}

interface WsCompleteMessage {
  type: 'complete'
  /** AnswerBlock 序列化后的完整 dict */
  block: AnswerBlock
  session_id: string
}

interface WsErrorMessage {
  type: 'error'
  content: string
}

interface WsWarningMessage {
  type: 'warning'
  content: string
}

type WsMessage = WsChunkMessage | WsCompleteMessage | WsErrorMessage | WsWarningMessage

// ---------------------------------------------------------------------------
// Hook 接口
// ---------------------------------------------------------------------------

interface UseChatStreamOptions {
  courseId: string
  sessionId: string
  token: string
  /**
   * 生成完成后的回调：
   *   block        - 服务端返回的权威 AnswerBlock
   *   question     - 已发送的问题文本（quiz 续轮时为空字符串）
   *   isQuizSubmit - 是否为 quiz 提交/放弃触发的续轮
   */
  onMessageComplete: (block: AnswerBlock, question: string, isQuizSubmit: boolean) => void
}

interface SubmitQuizOptions {
  quizBlockId: string
  answers: Array<{ question_id: string; user_answer: string }>
  mode: 'submit' | 'abandon'
}

interface UseChatStreamReturn {
  chatStatus: ChatStatus
  streamingContent: string
  sendMessage: (question: string) => void
  submitQuiz: (opts: SubmitQuizOptions) => void
}

// ---------------------------------------------------------------------------
// Hook 实现
// ---------------------------------------------------------------------------

export function useChatStream({
  courseId,
  sessionId,
  token,
  onMessageComplete,
}: UseChatStreamOptions): UseChatStreamReturn {
  const [state, dispatch] = useReducer(reducer, { status: 'ready', streamingContent: '' })

  // 保持 state 的最新引用，供非 React 回调（ws.onclose）读取，避免闭包陷阱
  const stateRef = useRef(state)
  useEffect(() => {
    stateRef.current = state
  }, [state])

  // WebSocket 实例
  const wsRef = useRef<WebSocket | null>(null)

  // 每个 hook 实例使用固定 clientId，避免重渲染时 ID 变动
  const clientIdRef = useRef(`client-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`)

  // 标记当前消息是否为第一个 chunk
  const isFirstChunkRef = useRef(true)

  // 已发送但尚未完成的问题，供 onMessageComplete 回调使用
  const pendingQuestionRef = useRef('')

  // 当前是否为 quiz 提交/放弃触发的续轮
  const isQuizSubmitRef = useRef(false)

  // 实时累积所有 chunk，作为 complete.block 解析失败时的 fallback content
  const accumulatedRef = useRef('')

  // onMessageComplete 始终持有最新引用，避免旧闭包问题
  const onMessageCompleteRef = useRef(onMessageComplete)
  useEffect(() => {
    onMessageCompleteRef.current = onMessageComplete
  }, [onMessageComplete])

  // beforeunload 守卫：生成中/加载中时阻止意外刷新/关闭
  useEffect(() => {
    if (state.status === 'ready') return
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [state.status])

  // 组件卸载时关闭 WebSocket
  useEffect(() => {
    return () => {
      wsRef.current?.close()
    }
  }, [])

  function sendMessage(question: string): void {
    const trimmed = question.trim()

    // --- 前端校验 ---
    if (!trimmed) {
      displayNotification({ caller: 'useChatStream', type: 'warning', title: '输入有误', content: '请输入问题后再发送' })
      return
    }
    if (!sessionId) {
      displayNotification({ caller: 'useChatStream', type: 'warning', title: '操作有误', content: '请先选择一个会话' })
      return
    }
    if (trimmed.length > MAX_QUESTION_LENGTH) {
      displayNotification({
        caller: 'useChatStream',
        type: 'warning',
        title: '输入过长',
        content: `问题最多 ${MAX_QUESTION_LENGTH} 字符，当前 ${trimmed.length} 字符`,
      })
      return
    }
    if (stateRef.current.status !== 'ready') return

    // --- 初始化状态 ---
    dispatch({ type: 'SEND' })
    pendingQuestionRef.current = trimmed
    isQuizSubmitRef.current = false
    accumulatedRef.current = ''
    isFirstChunkRef.current = true

    _openWs((ws) => {
      ws.send(
        JSON.stringify({
          type: 'chat',
          token,
          course_id: courseId,
          session_id: sessionId,
          question: trimmed,
        }),
      )
    })
  }

  function _openWs(onOpen: (ws: WebSocket) => void): void {
    if (wsRef.current) {
      wsRef.current.onclose = null
      wsRef.current.close()
    }

    const ws = new WebSocket(`${getWsBaseUrl()}/chat/${clientIdRef.current}`)
    wsRef.current = ws

    ws.onopen = () => onOpen(ws)

    ws.onmessage = (event: MessageEvent) => {
      let msg: WsMessage
      try {
        msg = JSON.parse(event.data as string) as WsMessage
      } catch {
        displayNotification({ caller: 'useChatStream', type: 'error', title: '协议错误', content: '收到无法解析的服务器消息' })
        dispatch({ type: 'ERROR' })
        return
      }

      if (msg.type === 'chunk') {
        accumulatedRef.current += msg.content
        if (isFirstChunkRef.current) {
          isFirstChunkRef.current = false
          dispatch({ type: 'FIRST_CHUNK', chunk: msg.content })
        } else {
          dispatch({ type: 'APPEND_CHUNK', chunk: msg.content })
        }
      } else if (msg.type === 'complete') {
        dispatch({ type: 'COMPLETE' })
        try {
          const block = msg.block
          if (!block.content?.trim()) {
            block.content = accumulatedRef.current
          }
          onMessageCompleteRef.current(block, pendingQuestionRef.current, isQuizSubmitRef.current)
        } catch (parseErr) {
          displayNotification({
            caller: 'useChatStream',
            type: 'error',
            title: '消息解析失败',
            content: `AnswerBlock 解析异常: ${String(parseErr)}`,
          })
        }
      } else if (msg.type === 'error') {
        displayNotification({ caller: 'useChatStream', type: 'error', title: '回答出错', content: msg.content })
        dispatch({ type: 'ERROR' })
      } else if (msg.type === 'warning') {
        displayNotification({ caller: 'useChatStream', type: 'warning', title: '上下文加载警告', content: msg.content })
      }
    }

    ws.onerror = () => {
      if (stateRef.current.status !== 'ready') {
        displayNotification({ caller: 'useChatStream', type: 'error', title: '连接异常', content: '与服务器的连接发生错误，请重试' })
        dispatch({ type: 'ERROR' })
      }
    }

    ws.onclose = (event: CloseEvent) => {
      if (!event.wasClean && stateRef.current.status !== 'ready') {
        displayNotification({ caller: 'useChatStream', type: 'error', title: '连接断开', content: '与服务器的连接意外断开，请重试' })
        dispatch({ type: 'ERROR' })
      }
    }
  }

  function submitQuiz({ quizBlockId, answers, mode }: SubmitQuizOptions): void {
    if (!sessionId) {
      displayNotification({ caller: 'useChatStream', type: 'warning', title: '操作有误', content: '请先选择一个会话' })
      return
    }
    if (stateRef.current.status !== 'ready') return

    dispatch({ type: 'SEND' })
    pendingQuestionRef.current = ''
    isQuizSubmitRef.current = true
    accumulatedRef.current = ''
    isFirstChunkRef.current = true

    _openWs((ws) => {
      ws.send(
        JSON.stringify({
          type: mode === 'submit' ? 'quiz_submit' : 'quiz_abandon',
          token,
          course_id: courseId,
          session_id: sessionId,
          quiz_block_id: quizBlockId,
          answers,
        }),
      )
    })
  }

  return {
    chatStatus: state.status,
    streamingContent: state.streamingContent,
    sendMessage,
    submitQuiz,
  }
}
