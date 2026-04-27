"""
题库服务

负责：
- question_bank_manifest（SQLite）的读写（仅存题单元信息 + 统计）
- Chroma question_bank_<course_code> collection 的全量 upsert / 读取 / 删除
- 调用 QuestionMetadataEnricher 完成三元组补全
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from app.config import settings
from app.db import get_db
from app.schemas.question_bank import (
    QuestionBankPayload,
    QuestionSetPayload,
    from_chroma_doc,
    to_chroma_doc,
)
from app.knowledge.questionbank.question_metadata_enricher import EnrichReport, QuestionMetadataEnricher

if TYPE_CHECKING:
    from app.agents.agent_manager import AgentManager
    from app.knowledge.vector_store import IVectorStore

logger = logging.getLogger(__name__)


class QuestionBankService:
    """题库持久化服务（模块级单例）"""

    def __init__(self) -> None:
        self.db = get_db()

    # ──────────────────────────────────────────────────────────
    # manifest CRUD（SQLite）
    # ──────────────────────────────────────────────────────────

    def has_bank(self, course_id: int) -> bool:
        """判断指定课程是否已建立题库"""
        row = self.db.conn.execute(
            "SELECT 1 FROM question_bank_manifest WHERE course_id = ?",
            (course_id,),
        ).fetchone()
        return row is not None

    def get_meta(self, course_id: int) -> Optional[Dict[str, Any]]:
        """读取题库摘要（不含题目内容），不存在返回 None"""
        row = self.db.conn.execute(
            "SELECT manifest_json FROM question_bank_manifest WHERE course_id = ?",
            (course_id,),
        ).fetchone()
        if not row:
            return None
        try:
            manifest = json.loads(row["manifest_json"])
        except (json.JSONDecodeError, TypeError):
            manifest = {}
        return {
            "has_bank": True,
            "set_count": len(manifest.get("sets", [])),
            "question_count": manifest.get("question_count", 0),
            "incomplete_count": manifest.get("incomplete_count", 0),
        }

    def _upsert_manifest(
        self,
        course_id: int,
        sets: List[QuestionSetPayload],
        question_count: int,
        incomplete_count: int,
    ) -> None:
        """写入或更新 manifest 行"""
        manifest = {
            "sets": [
                {"index": i, "title": s.title, "description": s.description}
                for i, s in enumerate(sets)
            ],
            "question_count": question_count,
            "incomplete_count": incomplete_count,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        manifest_json = json.dumps(manifest, ensure_ascii=False)
        self.db.conn.execute(
            """
            INSERT INTO question_bank_manifest (course_id, manifest_json, updated_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(course_id) DO UPDATE SET
                manifest_json = excluded.manifest_json,
                updated_at    = excluded.updated_at
            """,
            (course_id, manifest_json),
        )
        self.db.conn.commit()

    def _delete_manifest(self, course_id: int) -> bool:
        cursor = self.db.conn.execute(
            "DELETE FROM question_bank_manifest WHERE course_id = ?", (course_id,)
        )
        self.db.conn.commit()
        return cursor.rowcount > 0

    # ──────────────────────────────────────────────────────────
    # Chroma collection 命名辅助
    # ──────────────────────────────────────────────────────────

    @staticmethod
    def _collection_name(course_code: str) -> str:
        return f"{settings.vector_collection_question_bank_prefix}{course_code}"

    # ──────────────────────────────────────────────────────────
    # 读取题库（Chroma → 还原分组）
    # ──────────────────────────────────────────────────────────

    async def get_bank(
        self,
        vector_store: "IVectorStore",
        course_id: int,
        course_code: str,
    ) -> Optional[Dict[str, Any]]:
        """
        拉取完整题库：manifest（题单元信息）+ Chroma（题目内容）。
        按 set_index / question_index 重建分组后返回，不存在时返回 None。
        """
        if not self.has_bank(course_id):
            return None

        manifest_row = self.db.conn.execute(
            "SELECT manifest_json FROM question_bank_manifest WHERE course_id = ?",
            (course_id,),
        ).fetchone()
        manifest: Dict[str, Any] = {}
        if manifest_row:
            try:
                manifest = json.loads(manifest_row["manifest_json"])
            except (json.JSONDecodeError, TypeError):
                pass

        # 从 Chroma 拉全量题目
        collection_name = self._collection_name(course_code)
        try:
            await vector_store.ensure_collection(collection_name)
            raw = vector_store._collections[collection_name].get(
                include=["documents", "metadatas"]
            )
        except Exception as exc:
            logger.warning("get_bank: 读取 Chroma collection %s 失败: %s", collection_name, exc)
            raw = {"documents": [], "metadatas": []}

        # 还原题目列表，按 set_index / question_index 排序后分组
        questions_flat: List[Dict[str, Any]] = []
        metadatas = raw.get("metadatas") or []
        documents = raw.get("documents") or []
        for i, meta in enumerate(metadatas):
            doc = {"content": documents[i] if i < len(documents) else "", "metadata": meta}
            q = from_chroma_doc(doc)
            questions_flat.append(q)

        questions_flat.sort(key=lambda q: (q.get("set_index", 0), q.get("question_index", 0)))

        # 按 set_index 分组
        sets_map: Dict[int, List[Dict[str, Any]]] = {}
        for q in questions_flat:
            si = q.pop("set_index", 0)
            q.pop("question_index", None)
            sets_map.setdefault(si, []).append(q)

        # 读题单元信息（从 manifest）
        sets_meta = {s["index"]: s for s in manifest.get("sets", [])}
        max_set_idx = max(sets_map.keys(), default=-1)
        sets_out = []
        for si in range(max_set_idx + 1):
            meta_info = sets_meta.get(si, {"title": f"题单 {si + 1}", "description": ""})
            sets_out.append({
                "title": meta_info.get("title", f"题单 {si + 1}"),
                "description": meta_info.get("description", ""),
                "questions": sets_map.get(si, []),
            })

        return {
            "sets": sets_out,
            "question_count": manifest.get("question_count", len(questions_flat)),
            "incomplete_count": manifest.get("incomplete_count", 0),
        }

    # ──────────────────────────────────────────────────────────
    # 保存题库（全量 upsert）
    # ──────────────────────────────────────────────────────────

    async def upsert_bank(
        self,
        agent_manager: "AgentManager",
        course_id: int,
        course_code: str,
        payload: QuestionBankPayload,
    ) -> Dict[str, Any]:
        """
        全量覆盖保存题库：
        1. 为缺失 id 的题目分配稳定 id，注入 set_index / question_index
        2. 调用 QuestionMetadataEnricher 补全三元组
        3. 重建 Chroma collection + add_documents（触发 embedding）
        4. upsert manifest
        返回 { bank, enrich_report }
        """
        # ── Step 1：分配 id / index ──────────────────────────────
        import uuid as _uuid
        for set_idx, q_set in enumerate(payload.sets):
            for q_idx, question in enumerate(q_set.questions):
                if not question.get("id", "").strip():
                    question["id"] = f"q_{_uuid.uuid4().hex[:8]}"

        # ── Step 2：元信息补全 ───────────────────────────────────
        enricher = QuestionMetadataEnricher(agent_manager)
        enrich_report: EnrichReport = await enricher.enrich_bank(
            course_code=course_code,
            sets=payload.sets,
        )

        # ── Step 3：重建 Chroma collection ───────────────────────
        vector_store = agent_manager.vector_store
        collection_name = self._collection_name(course_code)
        await vector_store.delete_collection(collection_name)
        await vector_store.ensure_collection(collection_name)

        docs: List[Dict[str, Any]] = []
        incomplete_count = 0
        for set_idx, q_set in enumerate(payload.sets):
            for q_idx, question in enumerate(q_set.questions):
                doc = to_chroma_doc(question, set_index=set_idx, question_index=q_idx, set_title=q_set.title)
                if doc["metadata"]["is_incomplete"]:
                    incomplete_count += 1
                docs.append(doc)

        if docs:
            await vector_store.add_documents(collection_name=collection_name, documents=docs)
            logger.info(
                "upsert_bank: 课程 %s embed %d 道题（不完整 %d 道）",
                course_code, len(docs), incomplete_count,
            )

        # ── Step 4：upsert manifest ──────────────────────────────
        self._upsert_manifest(
            course_id=course_id,
            sets=payload.sets,
            question_count=len(docs),
            incomplete_count=incomplete_count,
        )

        # 构建响应用的 bank dict（回填 set_index/question_index 以备前端使用）
        sets_out = []
        for set_idx, q_set in enumerate(payload.sets):
            sets_out.append({
                "title": q_set.title,
                "description": q_set.description,
                "questions": q_set.questions,
            })

        return {
            "bank": {
                "sets": sets_out,
                "question_count": len(docs),
                "incomplete_count": incomplete_count,
            },
            "enrich_report": enrich_report.as_dict(),
        }

    # ──────────────────────────────────────────────────────────
    # 删除题库
    # ──────────────────────────────────────────────────────────

    async def delete_bank(
        self,
        vector_store: "IVectorStore",
        course_id: int,
        course_code: str,
    ) -> bool:
        """删除题库（manifest + Chroma collection），返回是否存在"""
        if not self.has_bank(course_id):
            return False
        self._delete_manifest(course_id)
        await vector_store.delete_collection(self._collection_name(course_code))
        logger.info("delete_bank: 已删除课程 %s 的题库", course_code)
        return True

    # ──────────────────────────────────────────────────────────
    # 题库元信息检索
    # ──────────────────────────────────────────────────────────

    @staticmethod
    def _build_where_filter(
        difficulties: Optional[List[str]],
        cognitive_dimensions: Optional[List[str]],
        question_types: Optional[List[str]],
    ) -> Optional[Dict[str, Any]]:
        """
        将各维度筛选条件组装为 Chroma where dict。

        - 单值 → {"field": {"$eq": val}}
        - 多值 → {"field": {"$in": [v1, v2, ...]}}
        - 多条件 → {"$and": [cond1, cond2, ...]}
        - 无条件 → None（Chroma 不接受空 dict）
        """
        def _field_cond(field: str, values: List[str]) -> Dict[str, Any]:
            if len(values) == 1:
                return {field: {"$eq": values[0]}}
            return {field: {"$in": values}}

        conditions: List[Dict[str, Any]] = []

        if difficulties:
            conditions.append(_field_cond("difficulty", difficulties))
        if cognitive_dimensions:
            conditions.append(_field_cond("cognitive_dimension", cognitive_dimensions))
        if question_types:
            conditions.append(_field_cond("type", question_types))

        if not conditions:
            return None

        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    async def search_questions(
        self,
        vector_store: "IVectorStore",
        course_code: str,
        *,
        difficulties: Optional[List[str]] = None,
        cognitive_dimensions: Optional[List[str]] = None,
        question_types: Optional[List[str]] = None,
        exam_point_summary: Optional[str] = None,
        top_k: int = settings.question_bank_search_top_k,
    ) -> List[Dict[str, Any]]:
        """
        题库元信息检索接口。

        支持精确过滤（各维度可多选，同维度多值取并集）与 exam_point_summary
        模糊搜索的任意组合。两者均提供时先做向量检索再按 where 过滤。

        Args:
            vector_store:        向量存储实例
            course_code:         课程 code，决定目标 collection
            difficulties:        难度筛选列表，如 ["easy", "hard"]
            cognitive_dimensions: 认知维度筛选列表，如 ["memorize", "apply"]
            question_types:      题型筛选列表，如 ["choice"]
            exam_point_summary:  考点关键词，非空时触发向量语义搜索
            top_k:               搜索最多返回条数，默认由配置决定

        Returns:
            题目 dict list；有语义搜索时按相关度降序，纯过滤时保持 Chroma 内部顺序。
        """
        collection_name = self._collection_name(course_code)
        where_filter = self._build_where_filter(
            difficulties, cognitive_dimensions, question_types
        )

        logger.info(
            "search_questions: course=%s exam_point=%r where=%s top_k=%d",
            course_code,
            (exam_point_summary or "")[:60],
            where_filter,
            top_k,
        )

        try:
            await vector_store.ensure_collection(collection_name)
            collection = vector_store._collections[collection_name]
        except Exception as exc:
            logger.warning("search_questions: 获取 collection %s 失败: %s", collection_name, exc)
            return []

        questions: List[Dict[str, Any]] = []

        if exam_point_summary and exam_point_summary.strip():
            # ── 语义搜索路径 ────────────────────────────────────
            logger.info("search_questions: 执行模糊搜索，top_k=%d", top_k)
            try:
                query_embedding = await vector_store.embedding_model.embed_text(
                    exam_point_summary.strip()
                )
                query_kwargs: Dict[str, Any] = dict(
                    query_embeddings=[query_embedding],
                    n_results=top_k,
                    include=["documents", "metadatas", "distances"],
                )
                if where_filter is not None:
                    query_kwargs["where"] = where_filter

                raw = collection.query(**query_kwargs)

                docs = raw.get("documents", [[]])[0] or []
                metas = raw.get("metadatas", [[]])[0] or []
                dists = raw.get("distances", [[]])[0] or []

                for i, meta in enumerate(metas):
                    doc = {
                        "content": docs[i] if i < len(docs) else "",
                        "metadata": meta,
                    }
                    q = from_chroma_doc(doc)
                    q["_score"] = round(1.0 - dists[i], 4) if i < len(dists) else 0.0
                    questions.append(q)

                logger.info(
                    "search_questions: 模糊搜索返回 %d 道题", len(questions)
                )
            except Exception as exc:
                logger.warning("search_questions: 模糊搜索失败: %s", exc)
                return []
        else:
            # ── 纯过滤路径 ──────────────────────────────────────
            logger.info("search_questions: 执行纯过滤检索")
            try:
                get_kwargs: Dict[str, Any] = dict(
                    include=["documents", "metadatas"],
                )
                if where_filter is not None:
                    get_kwargs["where"] = where_filter

                raw = collection.get(**get_kwargs)

                docs = raw.get("documents") or []
                metas = raw.get("metadatas") or []

                for i, meta in enumerate(metas):
                    doc = {
                        "content": docs[i] if i < len(docs) else "",
                        "metadata": meta,
                    }
                    questions.append(from_chroma_doc(doc))

                logger.info(
                    "search_questions: 纯过滤返回 %d 道题", len(questions)
                )
            except Exception as exc:
                logger.warning("search_questions: 纯过滤检索失败: %s", exc)
                return []

        if len(questions) > top_k:
            questions = questions[:top_k]

        return questions

    async def get_questions_by_ids(
        self,
        vector_store: "IVectorStore",
        course_code: str,
        question_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """
        按 question_id 列表从题库中批量拉取完整题目（含标答，用于批改 prompt 构建）。

        Args:
            vector_store:  向量存储实例
            course_code:   课程 code
            question_ids:  题目 id 列表

        Returns:
            题目 dict 列表（含 correct_option_ids / correct_answer 等答案字段），
            顺序与 question_ids 一致（找不到的题目跳过）。
        """
        if not question_ids:
            return []

        collection_name = self._collection_name(course_code)
        logger.info(
            "get_questions_by_ids: course=%s ids=%s",
            course_code,
            question_ids,
        )

        try:
            await vector_store.ensure_collection(collection_name)
            collection = vector_store._collections[collection_name]
        except Exception as exc:
            logger.warning("get_questions_by_ids: 获取 collection %s 失败: %s", collection_name, exc)
            return []

        try:
            if len(question_ids) == 1:
                where: Dict[str, Any] = {"question_id": {"$eq": question_ids[0]}}
            else:
                where = {"question_id": {"$in": question_ids}}

            raw = collection.get(
                where=where,
                include=["documents", "metadatas"],
            )
            docs = raw.get("documents") or []
            metas = raw.get("metadatas") or []

            id_to_question: Dict[str, Dict[str, Any]] = {}
            for i, meta in enumerate(metas):
                doc = {
                    "content": docs[i] if i < len(docs) else "",
                    "metadata": meta,
                }
                q = from_chroma_doc(doc)
                id_to_question[q.get("id", "")] = q

            ordered = [id_to_question[qid] for qid in question_ids if qid in id_to_question]
            logger.info("get_questions_by_ids: 返回 %d / %d 道题", len(ordered), len(question_ids))
            return ordered
        except Exception as exc:
            logger.warning("get_questions_by_ids: 查询失败: %s", exc)
            return []


question_bank_service = QuestionBankService()
