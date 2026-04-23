import { useEffect, useReducer, useRef } from 'react'
import { getWsBaseUrl } from '../services/api/client'
import { displayNotification } from '../features/notifications/NotificationContext'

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

interface WsMessage {
  type: 'chunk' | 'complete' | 'error'
  content: string
  session_id?: string
}

// ---------------------------------------------------------------------------
// Hook 接口
// ---------------------------------------------------------------------------

interface UseChatStreamOptions {
  courseId: string
  sessionId: string
  token: string
  /** 生成完成后的回调：传入权威完整回答和已发送的问题 */
  onMessageComplete: (fullAnswer: string, question: string) => void
}

interface UseChatStreamReturn {
  chatStatus: ChatStatus
  streamingContent: string
  sendMessage: (question: string) => void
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

  // 标记当前消息是否为第一个 chunk（避免闭包拿到过期 status）
  const isFirstChunkRef = useRef(true)

  // 已发送但尚未完成的问题，供 onMessageComplete 回调使用
  const pendingQuestionRef = useRef('')

  // 实时累积所有 chunk，作为 complete.content 为空时的 fallback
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
      // 触发浏览器原生"离开页面？"对话框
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
    accumulatedRef.current = ''
    isFirstChunkRef.current = true

    // 关闭上一个可能未完成的连接
    if (wsRef.current) {
      wsRef.current.onclose = null // 阻止旧连接的 onclose 触发 ERROR
      wsRef.current.close()
    }

    const ws = new WebSocket(`${getWsBaseUrl()}/chat/${clientIdRef.current}`)
    wsRef.current = ws

    ws.onopen = () => {
      ws.send(
        JSON.stringify({
          token,
          course_id: courseId,
          session_id: sessionId,
          question: trimmed,
        }),
      )
    }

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
        // 以后端 complete.content 为权威值，fallback 到前端累积内容
        const fullAnswer = msg.content?.trim() || accumulatedRef.current
        dispatch({ type: 'COMPLETE' })
        onMessageCompleteRef.current(fullAnswer, pendingQuestionRef.current)
      } else if (msg.type === 'error') {
        displayNotification({ caller: 'useChatStream', type: 'error', title: '回答出错', content: msg.content })
        dispatch({ type: 'ERROR' })
      }
    }

    ws.onerror = () => {
      if (stateRef.current.status !== 'ready') {
        displayNotification({ caller: 'useChatStream', type: 'error', title: '连接异常', content: '与服务器的连接发生错误，请重试' })
        dispatch({ type: 'ERROR' })
      }
    }

    ws.onclose = (event: CloseEvent) => {
      // 仅在非正常关闭且处于进行中状态时提示错误
      if (!event.wasClean && stateRef.current.status !== 'ready') {
        displayNotification({ caller: 'useChatStream', type: 'error', title: '连接断开', content: '与服务器的连接意外断开，请重试' })
        dispatch({ type: 'ERROR' })
      }
    }
  }

  return {
    chatStatus: state.status,
    streamingContent: state.streamingContent,
    sendMessage,
  }
}
