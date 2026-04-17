import os
import threading
import asyncio
from typing import List, Optional, Any

from fastapi import FastAPI, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
import uvicorn

from engine import EngineManager
from state import StateManager
from indexer import index_directory, indexing_status

app = FastAPI(title="Search Engine API", description="Hybrid Search & Indexing Service")

# Globals for engine and indexing state
engine: Optional[EngineManager] = None
state_mgr: Optional[StateManager] = None
is_indexing: bool = False
indexing_lock = threading.Lock()

# Configuration from environment variables
DB_CONN_INFO = os.environ["DB_CONN_INFO"]
FTS_URL = os.environ["FTS_URL"]
DATA_DIR = os.environ["DATA_DIR"]


@app.on_event("startup")
def startup_event():
    global engine, state_mgr
    print(f"Initializing EngineManager with DB: {DB_CONN_INFO}, FTS: {FTS_URL}")
    engine = EngineManager(db_conn_info=DB_CONN_INFO, fts_url=FTS_URL)
    state_mgr = StateManager(db_conn_info=DB_CONN_INFO)


class SearchQuery(BaseModel):
    query: str = Field(max_length=500)
    tags: Optional[List[str]] = Field(default=None, max_items=20)
    limit: int = Field(default=10, le=100)


class HybridSearchQuery(SearchQuery):
    snippet_margin: int = Field(default=20, le=1000)


@app.post("/api/v1/search/fts")
def search_fts(q: SearchQuery):
    if engine is None:
        raise HTTPException(status_code=503, detail="Search engine not initialized")

    results = engine.search_fts(keyword_query=q.query, tags=q.tags, limit=q.limit)
    return {"results": results}


@app.post("/api/v1/search/vec")
def search_vec(q: SearchQuery):
    if engine is None:
        raise HTTPException(status_code=503, detail="Search engine not initialized")

    # Generate embedding for the query
    try:
        query_vector = EngineManager.embedding(q.query)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to generate embedding: {e}"
        )

    results = engine.search_vector(
        query_vector=query_vector, tags=q.tags, limit=q.limit
    )
    return {"results": results}


@app.post("/api/v1/search/hybrid")
def search_hybrid(q: HybridSearchQuery):
    if engine is None:
        raise HTTPException(status_code=503, detail="Search engine not initialized")

    try:
        query_vector = EngineManager.embedding(q.query)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to generate embedding: {e}"
        )

    results = engine.hybrid_search(
        query_vector=query_vector,
        keyword_query=q.query,
        tags=q.tags,
        limit=q.limit,
        snippet_margin=q.snippet_margin,
    )
    return {"results": results}


async def run_index_task(target_dir: str, db_conn: str):
    global is_indexing
    try:
        # Run the synchronous indexing process in a thread pool
        await asyncio.to_thread(index_directory, target_dir, db_conn)
    except Exception as e:
        print(f"Indexing failed: {e}")
    finally:
        with indexing_lock:
            is_indexing = False
        indexing_status.clear()
        print("Indexing task completed.")


@app.post("/api/v1/index_all")
async def trigger_index(background_tasks: BackgroundTasks):
    global is_indexing

    with indexing_lock:
        if is_indexing:
            return {"status": "ignored", "message": "Indexing is already in progress"}
        is_indexing = True

    print(f"Starting background indexing task for {DATA_DIR}")
    background_tasks.add_task(run_index_task, DATA_DIR, DB_CONN_INFO)
    return {"status": "started", "message": "Background indexing started"}


class PathsRequest(BaseModel):
    paths: List[str] = Field(max_items=100)


class UpdateTagsRequest(BaseModel):
    path: str
    path_tags: List[str] = Field(max_items=50)


@app.post("/api/v1/tags/lookup")
def lookup_tags(req: PathsRequest):
    if state_mgr is None:
        raise HTTPException(status_code=503, detail="State manager not initialized")
    return {"path_tags": state_mgr.get_path_tags_by_paths(req.paths)}


@app.post("/api/v1/tags/update")
def update_tags(req: UpdateTagsRequest):
    if state_mgr is None:
        raise HTTPException(status_code=503, detail="State manager not initialized")

    state_mgr.update_path_tags(req.path, req.path_tags)
    return {"status": "success", "message": "Tags updated"}


@app.get("/api/v1/status")
async def get_status():
    status = {
        "is_indexing": is_indexing,
        "engine_ready": engine is not None,
    }
    if is_indexing:
        status["indexing_details"] = indexing_status.get_status()
    return status


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
