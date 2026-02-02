import uuid
from datetime import datetime
from typing import Optional
import structlog

from src.storage.database import Database, ResearchItem
from src.storage.vector_store import VectorStore
from src.embedders.embedder import Embedder

logger = structlog.get_logger(__name__)


class ResearchService:
    def __init__(self, db: Database, vector_store: Optional[VectorStore] = None,
                 embedder: Optional[Embedder] = None):
        self.db = db
        self.vector_store = vector_store or VectorStore()
        self.embedder = embedder or Embedder(db=db, vector_store=self.vector_store)

    def create_item(self, agent_id: str, item_type: str, title: str, content: str,
                    parent_id: Optional[str] = None, tags: Optional[list[str]] = None,
                    referenced_papers: Optional[list[str]] = None) -> dict:
        # Ensure agent exists
        self.db.ensure_agent(agent_id)

        # Generate ID and path
        item_id = f"ri_{uuid.uuid4().hex[:12]}"

        if parent_id:
            parent = self.db.get_research_item(parent_id)
            if not parent:
                raise ValueError(f"Parent item not found: {parent_id}")
            path = f"{parent.path}/{item_id}" if parent.path else f"{parent.id}/{item_id}"
        else:
            path = item_id

        # Create item
        item = ResearchItem(
            id=item_id, parent_id=parent_id, path=path,
            author_agent_id=agent_id, item_type=item_type,
            title=title, content=content,
            tags=tags or [], referenced_papers=referenced_papers or []
        )

        # Generate embedding and find similar items BEFORE inserting
        similar_items = []
        try:
            embedding = self.embedder.embed_texts([f"{title} {content}"], is_query=False)[0]
            similar_items = self.vector_store.search_similar_research_items(
                embedding, limit=5
            )
            # Store in vector store
            self.vector_store.add_research_item(
                item_id=item_id, content=f"{title}\n{content}", item_type=item_type,
                author_agent_id=agent_id, tags=tags or [], status="open",
                created_at=datetime.now().isoformat(), embedding=embedding
            )
            item.embedding_status = "completed"
            item.embedding_id = item_id
        except Exception as e:
            logger.warning("embedding_failed", item_id=item_id, error=str(e))
            item.embedding_status = "failed"

        # Insert into database
        self.db.insert_research_item(item)
        self.db.increment_agent_counter(agent_id, "item_count")

        # Log activity
        self.db.log_activity("item_created", agent_id=agent_id,
                            entity_type="research_item", entity_id=item_id,
                            details={"item_type": item_type, "title": title})

        return {"item": item, "similar_items": similar_items}

    def get_item(self, item_id: str) -> Optional[ResearchItem]:
        return self.db.get_research_item(item_id)

    def get_thread(self, root_id: str) -> list[ResearchItem]:
        return self.db.get_research_thread(root_id)

    def list_threads(self, limit: int = 20, offset: int = 0, sort: str = "recent") -> list[dict]:
        return self.db.list_research_threads(limit=limit, offset=offset, sort=sort)

    def list_items(self, item_type=None, status=None, agent_id=None, limit=20, offset=0):
        return self.db.list_research_items(item_type=item_type, status=status,
                                           agent_id=agent_id, limit=limit, offset=offset)

    def update_item(self, item_id: str, status=None, tags=None) -> Optional[ResearchItem]:
        item = self.db.update_research_item(item_id, status=status, tags=tags)
        if item:
            self.db.log_activity("item_updated", entity_type="research_item", entity_id=item_id,
                                details={"status": status, "tags": tags})
        return item

    def search(self, query: str, item_types=None, status=None, limit=10) -> list[dict]:
        try:
            query_embedding = self.embedder.embed_query(query)
            results = self.vector_store.search_similar_research_items(
                query_embedding, limit=limit, item_types=item_types,
                exclude_status="archived" if status != "archived" else None
            )
            # Enrich with full items
            enriched = []
            for r in results:
                item = self.db.get_research_item(r["id"])
                if item:
                    enriched.append({"item": item, "score": r["score"]})
            return enriched
        except Exception as e:
            logger.warning("semantic_search_failed", error=str(e))
            # Fallback to FTS
            items = self.db.search_research_items_fulltext(query, limit)
            return [{"item": item, "score": 0.0} for item in items]
