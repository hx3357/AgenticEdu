import { apiRequest } from './client'

export interface VectorCollectionInfo {
  name: string
  document_count: number
  course_id?: string
  course_name?: string
}

export interface VectorCollectionsResponse {
  collections: VectorCollectionInfo[]
  default_top_k: number
  max_top_k: number
}

export interface RagChunk {
  content: string
  metadata: Record<string, unknown>
  score: number
}

export interface VectorQueryPayload {
  collection_name: string
  query: string
  top_k: number
}

export interface VectorQueryResponse {
  documents: RagChunk[]
}

export function listVectorCollections(token: string): Promise<VectorCollectionsResponse> {
  return apiRequest<VectorCollectionsResponse>('/debug/vector/collections', { token })
}

export function queryVectorCollection(
  token: string,
  body: VectorQueryPayload,
): Promise<VectorQueryResponse> {
  return apiRequest<VectorQueryResponse>('/debug/vector/query', {
    method: 'POST',
    token,
    body,
  })
}
