from __future__ import annotations

from collections import defaultdict

from .chunking import build_document
from .config import Settings
from .embeddings import EmbeddingProvider
from .models import CatalogRunResult, ChunkDraft, ConceptKind, RelationType
from .sources import load_sources
from .store import LanceCatalogStore
from .utils import slugify, stable_id


class CatalogBuilder:
    def __init__(
        self,
        store: LanceCatalogStore,
        embedder: EmbeddingProvider,
        settings: Settings,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.settings = settings

    def rebuild_from_manifest(self, manifest_path_or_url: str) -> CatalogRunResult:
        self.store.reset()
        loaded = load_sources(manifest_path_or_url, self.settings.fetch_timeout_seconds)
        result = self._upsert_loaded_sources(loaded)
        self.rebuild_relations()
        result.relations = self.store.stats().relations
        return result

    def ingest_manifest(self, manifest_path_or_url: str) -> CatalogRunResult:
        loaded = load_sources(manifest_path_or_url, self.settings.fetch_timeout_seconds)
        result = self._upsert_loaded_sources(loaded)
        self.rebuild_relations()
        result.relations = self.store.stats().relations
        return result

    def rebuild_relations(self) -> None:
        documents = self.store.all_documents()
        chunks = self.store.all_chunks()
        relations: list[dict[str, object]] = []
        doc_chunks: dict[str, list[dict]] = defaultdict(list)
        for chunk in chunks:
            doc_chunks[chunk["document_id"]].append(chunk)
        for document in documents:
            document_id = document["document_id"]
            framework_id = f"{ConceptKind.FRAMEWORK.value}:{slugify(document['framework'])}"
            relations.extend(self._document_relations(document, framework_id))
            ordered_chunks = sorted(doc_chunks[document_id], key=lambda row: row["ordinal"])
            for index, chunk in enumerate(ordered_chunks):
                relations.extend(self._chunk_relations(document, chunk))
                if index + 1 < len(ordered_chunks):
                    relations.append(self._relation(RelationType.PRECEDES, "chunk", chunk["chunk_id"], "chunk", ordered_chunks[index + 1]["chunk_id"], chunk["section_path"]))
                if index + 1 < len(ordered_chunks) and _shared_terms(chunk, ordered_chunks[index + 1]):
                    relations.append(self._relation(RelationType.RELATED_TO, "chunk", chunk["chunk_id"], "chunk", ordered_chunks[index + 1]["chunk_id"], "shared imports or symbols"))
        self.store.replace_relations(relations)

    def _upsert_loaded_sources(self, loaded_sources) -> CatalogRunResult:
        """Batch process all sources with parallel embedding across all chunks.

        Architecture:
        - Collect ALL chunk drafts from ALL sources first
        - Embed ALL dense inputs in ONE parallel call (utilizes 4 endpoints)
        - Embed ALL code inputs in ONE parallel call
        - Then build and insert all records
        """
        result = CatalogRunResult(sources=len(loaded_sources))
        documents: list[dict[str, object]] = []
        all_chunk_drafts: list[tuple[dict, ChunkDraft]] = []  # (document, chunk_draft)
        concepts: dict[str, dict[str, object]] = {}

        # Phase 1: Build all documents and chunk drafts
        for loaded in loaded_sources:
            document, chunk_drafts = build_document(loaded, self.settings)
            documents.append(document)
            result.documents += 1
            framework_concept = _concept(ConceptKind.FRAMEWORK, loaded.metadata.framework)
            concepts[framework_concept["concept_id"]] = framework_concept
            for chunk in chunk_drafts:
                all_chunk_drafts.append((document, chunk))

        # Phase 2: Batch embed ALL texts in parallel (single call per type)
        result.chunks = len(all_chunk_drafts)
        dense_inputs = [_dense_input(chunk) for _, chunk in all_chunk_drafts]
        code_inputs = [_code_input(chunk) for _, chunk in all_chunk_drafts]

        dense_vectors = self.embedder.embed_texts(dense_inputs)
        code_vectors = self.embedder.embed_texts(code_inputs)

        # Phase 3: Build chunk records with vectors
        chunks: list[dict[str, object]] = []
        for i, (document, chunk) in enumerate(all_chunk_drafts):
            dense_vector = dense_vectors[i]
            code_vector = code_vectors[i]
            chunk_id = stable_id(document["document_id"], str(chunk.ordinal), chunk.section_path)
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "document_id": document["document_id"],
                    "title": document["title"],
                    "source_url": document["source_url"],
                    "vendor": document["vendor"],
                    "framework": document["framework"],
                    "language": document["language"],
                    "domain": document["domain"],
                    "subdomain": document["subdomain"],
                    "topics": document["topics"],
                    "source_kind": document["source_kind"],
                    "ordinal": chunk.ordinal,
                    "chunk_kind": chunk.chunk_kind,
                    "section_path": chunk.section_path,
                    "summary": chunk.summary,
                    "content": chunk.content,
                    "lexical_text": chunk.lexical_text,
                    "symbols": chunk.symbols,
                    "imports": chunk.imports,
                    "dense_vector": dense_vector,
                    "code_vector": code_vector,
                    "token_count": chunk.token_count,
                }
            )
            for symbol in chunk.symbols:
                concepts[_concept(ConceptKind.SYMBOL, symbol)["concept_id"]] = _concept(ConceptKind.SYMBOL, symbol)
            for item in chunk.imports:
                concepts[_concept(ConceptKind.API, item)["concept_id"]] = _concept(ConceptKind.API, item)

        # Phase 4: Insert all records
        self.store.upsert_documents(documents)
        self.store.upsert_chunks(chunks)
        self.store.upsert_concepts(list(concepts.values()))
        result.concepts = len(concepts)
        return result

    def _document_relations(self, document: dict, framework_id: str) -> list[dict[str, object]]:
        relations = [self._relation(RelationType.BELONGS_TO, "document", document["document_id"], "concept", framework_id, document["framework"])]
        relations.append(self._relation(RelationType.BELONGS_TO, "document", document["document_id"], "concept", f"{ConceptKind.DOMAIN.value}:{document['domain']}", document["domain"]))
        subdomain_id = f"{ConceptKind.SUBDOMAIN.value}:{document['domain']}:{document['subdomain']}"
        relations.append(self._relation(RelationType.BELONGS_TO, "document", document["document_id"], "concept", subdomain_id, document["subdomain"]))
        for topic in document["topics"]:
            topic_id = f"{ConceptKind.TOPIC.value}:{document['domain']}-{document['subdomain']}:{topic}"
            relations.append(self._relation(RelationType.BELONGS_TO, "document", document["document_id"], "concept", topic_id, topic))
        return relations

    def _chunk_relations(self, document: dict, chunk: dict) -> list[dict[str, object]]:
        relations = [self._relation(RelationType.HAS_CHUNK, "document", document["document_id"], "chunk", chunk["chunk_id"], chunk["section_path"])]
        for topic in chunk["topics"]:
            topic_id = f"{ConceptKind.TOPIC.value}:{document['domain']}-{document['subdomain']}:{topic}"
            relations.append(self._relation(RelationType.HAS_TOPIC, "chunk", chunk["chunk_id"], "concept", topic_id, topic))
        for symbol in chunk["symbols"]:
            relations.append(self._relation(RelationType.USES_API, "chunk", chunk["chunk_id"], "concept", f"{ConceptKind.SYMBOL.value}:{slugify(symbol)}", symbol))
        for item in chunk["imports"]:
            relations.append(self._relation(RelationType.IMPORTS_SYMBOL, "chunk", chunk["chunk_id"], "concept", f"{ConceptKind.API.value}:{slugify(item)}", item))
        return relations

    @staticmethod
    def _relation(kind: RelationType, from_type: str, from_id: str, to_type: str, to_id: str, evidence: str) -> dict[str, object]:
        return {
            "relation_id": stable_id(kind.value, from_type, from_id, to_type, to_id),
            "from_type": from_type,
            "from_id": from_id,
            "to_type": to_type,
            "to_id": to_id,
            "relation_type": kind.value,
            "weight": 1.0,
            "evidence": evidence,
        }


def _concept(kind: ConceptKind, name: str) -> dict[str, object]:
    slug = slugify(name)
    return {
        "concept_id": f"{kind.value}:{slug}",
        "kind": kind.value,
        "name": name,
        "slug": slug,
        "parent_id": None,
        "aliases": [name.replace("-", " "), name.replace("_", " ")],
        "search_text": f"{kind.value} {name}",
    }


def _dense_input(chunk) -> str:
    return f"{chunk.title}\n{chunk.section_path}\n{chunk.summary}\n{chunk.content[:4000]}"


def _code_input(chunk) -> str:
    text = chunk.content if chunk.chunk_kind in {"code", "mixed"} else chunk.lexical_text
    return text[:4000]


def _shared_terms(left: dict, right: dict) -> bool:
    return bool(set(left.get("symbols", [])) & set(right.get("symbols", []))) or bool(set(left.get("imports", [])) & set(right.get("imports", [])))
