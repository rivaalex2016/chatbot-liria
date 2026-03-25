from typing import List, Dict, Optional
from qdrant_client import QdrantClient
from qdrant_client.http import models as rest
from sentence_transformers import SentenceTransformer, CrossEncoder
class RAGPipeline:
    """
    RAG robusto para 5k+ documentos:
    - Vector search con alto recall
    - (Opcional) filtros por metadata (section, doc_code, doc_version, page_type)
    - Dedup
    - Rerank (opcional)
    - Contexto con citas correctas (page_doc/page_file)
    """
    def __init__(
        self,
        qdrant: QdrantClient,
        docs_collection: str,
        embed_model: str,
        rerank_model: Optional[str] = None,
    ):
        self.qdrant = qdrant
        self.docs_collection = docs_collection
        self.embedder = SentenceTransformer(embed_model)
        self.reranker = None
        if rerank_model:
            try:
                self.reranker = CrossEncoder(rerank_model)
            except Exception:
                self.reranker = None

    def _embed(self, text: str) -> List[float]:
        return self.embedder.encode(text, normalize_embeddings=True).tolist()
    def _mk_filter(
        self,
        section: Optional[str] = None,
        doc_code: Optional[str] = None,
        doc_version: Optional[int] = None,
        page_type: Optional[str] = None,
        chunk_kind: Optional[str] = None,
    ) -> Optional[rest.Filter]:
        must = []
        def _add_kw(key: str, value):
            if value is None:
                return
            must.append(rest.FieldCondition(key=key, match=rest.MatchValue(value=value)))
        _add_kw("section", section.upper() if isinstance(section, str) else section)
        _add_kw("doc_code", doc_code)
        _add_kw("doc_version", doc_version)
        _add_kw("page_type", page_type)
        _add_kw("chunk_kind", chunk_kind)
        if not must:
            return None
        return rest.Filter(must=must)
    def infer_intent_filters(self, question: str) -> Dict:
        """
        Heurística simple para preguntas estructurales:
        - versión/cambios/baja/eliminar/agregar -> sección REVISIONES si existe
        """
        q = (question or "").lower()
        is_change_q = any(
            k in q for k in [
                "versión", "version", "cambio", "cambios", "revisiones",
                "se elimina", "se eliminó", "se elimina", "se da de baja",
                "baja", "se agrega", "se agregó", "razón del cambio", "por qué", "porque"
            ]
        )
        if is_change_q:
            return {
                "section": "REVISIONES",
                "chunk_kind": None,  
            }
        return {}
    def retrieve(
        self,
        question: str,
        limit: int = 120,
        filters: Optional[Dict] = None
    ) -> List[Dict]:
        qvec = self._embed(question)
        flt = None
        if filters:
            flt = self._mk_filter(
                section=filters.get("section"),
                doc_code=filters.get("doc_code"),
                doc_version=filters.get("doc_version"),
                page_type=filters.get("page_type"),
                chunk_kind=filters.get("chunk_kind"),
            )
        res = self.qdrant.query_points(
            collection_name=self.docs_collection,
            query=qvec,
            limit=limit,
            with_payload=True,
            query_filter=flt
        )
        items: List[Dict] = []
        for p in res.points:
            payload = p.payload or {}
            text = payload.get("text", "") or ""
            if not text.strip():
                continue
            page = payload.get("page_doc")
            if page is None:
                page = payload.get("page_file")
            if page is None:
                page = payload.get("page", "?")
            items.append({
                "score_vec": getattr(p, "score", None),
                "file_name": payload.get("file_name", "Documento"),
                "source_path": payload.get("source_path"),
                "doc_code": payload.get("doc_code"),
                "doc_version": payload.get("doc_version"),
                "section": payload.get("section"),
                "page_type": payload.get("page_type"),
                "chunk_kind": payload.get("chunk_kind"),
                "page": page,
                "chunk_index": payload.get("chunk_index", ""),
                "text": text
            })
        return items
    def dedupe(self, items: List[Dict], max_per_file: int = 10, max_per_page: int = 3) -> List[Dict]:
        file_counts = {}
        page_counts = {}
        out: List[Dict] = []
        for it in items:
            f = it.get("file_name", "Documento")
            p = str(it.get("page", "?"))
            file_counts.setdefault(f, 0)
            page_counts.setdefault((f, p), 0)
            if file_counts[f] >= max_per_file:
                continue
            if page_counts[(f, p)] >= max_per_page:
                continue
            file_counts[f] += 1
            page_counts[(f, p)] += 1
            out.append(it)
        return out
    def rerank(self, question: str, items: List[Dict], top_k: int = 25) -> List[Dict]:
        """
        top_k recomendado 12–25. 80 suele meter ruido y bajar precisión.
        """
        if not items:
            return []
        if not self.reranker:
            return items[:top_k]
        pairs = [(question, it["text"]) for it in items]
        scores = self.reranker.predict(pairs)
        for it, s in zip(items, scores):
            it["score_rerank"] = float(s)
        items.sort(key=lambda x: x.get("score_rerank", -1e9), reverse=True)
        return items[:top_k]
    def build_context(self, items: List[Dict]) -> str:
        """
        Contexto trazable:
        [archivo | pág X | sección | código | versión]
        """
        blocks = []
        for it in items:
            file_name = it.get("file_name", "Documento")
            page = it.get("page", "?")
            section = it.get("section")
            doc_code = it.get("doc_code")
            doc_version = it.get("doc_version")
            parts = [file_name, f"pág. {page}"]
            if section:
                parts.append(str(section))
            if doc_code:
                parts.append(str(doc_code))
            if doc_version is not None:
                parts.append(f"V{int(doc_version):03d}")
            header = "[" + " | ".join(parts) + "]"
            text = (it.get("text") or "").strip()
            if text:
                blocks.append(f"{header}\n{text}")
        return "\n\n---\n\n".join(blocks)

    def retrieve_with_routing(self, question: str, limit: int = 120) -> List[Dict]:
        """
        1) intenta con filtros si aplica
        2) si trae muy poco, hace fallback sin filtro
        """
        f = self.infer_intent_filters(question)
        if f:
            items = self.retrieve(question, limit=limit, filters=f)
            if len(items) >= 8:
                return items
        return self.retrieve(question, limit=limit, filters=None)