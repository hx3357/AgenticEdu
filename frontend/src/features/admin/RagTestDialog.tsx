import { useState } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { Modal } from '../../components/Modal'
import {
  listVectorCollections,
  queryVectorCollection,
} from '../../services/api/debug'
import type { RagChunk } from '../../services/api/debug'
import {
  RAG_DIALOG_TITLE,
  BTN_RAG_QUERY,
  RAG_EMPTY_RESULT,
  RAG_TOP_K_MIN,
} from './constants'

interface RagTestDialogProps {
  open: boolean
  onClose: () => void
  /** 打开时预选的 collection 名称（如 course_<id>） */
  defaultCollection?: string
}

const CONTENT_COLLAPSE_THRESHOLD = 300

export function RagTestDialog({ open, onClose, defaultCollection }: RagTestDialogProps) {
  const { token } = useAuth()

  const {
    data: collectionsData,
    isLoading: collectionsLoading,
    error: collectionsError,
  } = useQuery({
    queryKey: ['debug-vector-collections'],
    queryFn: () => listVectorCollections(token!),
    enabled: !!token && open,
  })

  const maxTopK = collectionsData?.max_top_k ?? 50
  const defaultTopK = collectionsData?.default_top_k ?? 5

  const [selectedCollection, setSelectedCollection] = useState<string>(defaultCollection ?? '')
  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState<number>(defaultTopK)
  const [results, setResults] = useState<RagChunk[] | null>(null)
  const [expandedIndexes, setExpandedIndexes] = useState<Set<number>>(new Set())

  // 当 collections 加载后初始化默认值
  const resolvedCollection =
    selectedCollection ||
    defaultCollection ||
    collectionsData?.collections[0]?.name ||
    ''

  const queryMutation = useMutation({
    mutationFn: () =>
      queryVectorCollection(token!, {
        collection_name: resolvedCollection,
        query,
        top_k: topK,
      }),
    onSuccess: (data) => {
      setResults(data.documents)
      setExpandedIndexes(new Set())
    },
  })

  function handleCollectionChange(name: string) {
    setSelectedCollection(name)
    setResults(null)
  }

  function handleTopKChange(raw: string) {
    const val = parseInt(raw, 10)
    if (!isNaN(val)) {
      setTopK(Math.max(RAG_TOP_K_MIN, Math.min(val, maxTopK)))
    }
  }

  function toggleExpand(idx: number) {
    setExpandedIndexes((prev) => {
      const next = new Set(prev)
      if (next.has(idx)) {
        next.delete(idx)
      } else {
        next.add(idx)
      }
      return next
    })
  }

  return (
    <Modal open={open} title={RAG_DIALOG_TITLE} onClose={onClose} maxWidth={720}>
      <div className="rag-query-form">
        {/* Collection 选择 */}
        {collectionsLoading && <div className="muted">加载 collection 列表中...</div>}
        {collectionsError && (
          <div className="error">加载失败: {(collectionsError as Error).message}</div>
        )}
        {collectionsData && (
          <label>
            <span className="muted" style={{ fontSize: 12 }}>Collection</span>
            <select
              value={resolvedCollection}
              onChange={(e) => handleCollectionChange(e.target.value)}
              style={{ width: '100%', padding: '10px', borderRadius: 'var(--radius)', border: '1px solid var(--color-border)' }}
            >
              {collectionsData.collections.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.name} ({c.document_count} chunks)
                  {c.course_name ? ` — ${c.course_name}` : ''}
                </option>
              ))}
            </select>
          </label>
        )}

        {/* Query 输入行 */}
        <div className="rag-query-row">
          <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <span className="muted" style={{ fontSize: 12 }}>查询文本</span>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="输入查询内容..."
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && query.trim() && resolvedCollection) {
                  queryMutation.mutate()
                }
              }}
            />
          </label>

          <div className="rag-topk-wrap">
            <label>Top-K</label>
            <input
              type="number"
              className="rag-topk-input"
              value={topK}
              min={RAG_TOP_K_MIN}
              max={maxTopK}
              onChange={(e) => handleTopKChange(e.target.value)}
            />
          </div>

          <button
            className="btn"
            style={{ alignSelf: 'flex-end' }}
            disabled={!query.trim() || !resolvedCollection || queryMutation.isPending}
            onClick={() => queryMutation.mutate()}
          >
            {queryMutation.isPending ? (
              <span className="btn-spinner" />
            ) : (
              BTN_RAG_QUERY
            )}
          </button>
        </div>

        {/* 错误提示 */}
        {queryMutation.isError && (
          <div className="error">
            查询失败: {(queryMutation.error as Error).message}
          </div>
        )}
      </div>

      {/* 结果区域 */}
      {results !== null && (
        <div className="rag-chunk-list">
          {results.length === 0 ? (
            <div className="panel muted">{RAG_EMPTY_RESULT}</div>
          ) : (
            results.map((chunk, idx) => {
              const isLong = chunk.content.length > CONTENT_COLLAPSE_THRESHOLD
              const isExpanded = expandedIndexes.has(idx)
              return (
                <div key={idx} className="rag-chunk-card">
                  {/* 元数据行 */}
                  <div className="rag-chunk-meta">
                    <span className="rag-chunk-score">
                      相似度: {chunk.score.toFixed(4)}
                    </span>
                    {Object.entries(chunk.metadata).map(([k, v]) => (
                      <span key={k}>
                        {k}: {String(v)}
                      </span>
                    ))}
                  </div>
                  {/* 内容 */}
                  <div
                    className={`rag-chunk-content${isLong && !isExpanded ? ' collapsed' : ''}`}
                  >
                    {chunk.content}
                  </div>
                  {isLong && (
                    <button className="rag-chunk-toggle" onClick={() => toggleExpand(idx)}>
                      {isExpanded ? '收起' : '展开全文'}
                    </button>
                  )}
                </div>
              )
            })
          )}
        </div>
      )}
    </Modal>
  )
}
