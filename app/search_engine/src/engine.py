import requests
import psycopg
from pgvector.psycopg import register_vector
from typing import List, Dict, Any, Optional
import os


class EngineManager:
    """
    Manages PostgreSQL for vector chunks and Tantivy via an HTTP daemon for FTS.
    """

    def __init__(
        self,
        db_conn_info: str = "dbname=postgres user=postgres",
        fts_url: str = "http://127.0.0.1:8080",
    ):
        self.conn_info = db_conn_info
        self.fts_url = fts_url.rstrip("/")
        self._init_db()

    def _get_connection(self):
        conn = psycopg.connect(self.conn_info, autocommit=True)
        try:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        except psycopg.errors.InsufficientPrivilege:
            pass
        register_vector(conn)
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS document_vec_trunks (
                        chunk_id SERIAL PRIMARY KEY,
                        file_hash TEXT NOT NULL,
                        start_byte INTEGER NOT NULL,
                        end_byte INTEGER NOT NULL,
                        vector halfvec(512),
                        tags TEXT[]
                    )
                """)
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_vec_hash ON document_vec_trunks (file_hash)"
                )
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_vec_tags ON document_vec_trunks USING GIN (tags)"
                )

    def build_vector_index(self, lists: int = 100):
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    CREATE INDEX IF NOT EXISTS idx_vec_vector
                    ON document_vec_trunks USING ivfflat (vector halfvec_cosine_ops)
                    WITH (lists = {lists})
                    """
                )

    def insert_vector(self, chunks: List[Dict[str, Any]]):
        if not chunks:
            return
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                data = [
                    (
                        c["file_hash"],
                        c["start_byte"],
                        c["end_byte"],
                        c["vector"],
                        c["tags"],
                    )
                    for c in chunks
                ]
                cur.executemany(
                    """
                    INSERT INTO document_vec_trunks (file_hash, start_byte, end_byte, vector, tags)
                    VALUES (%s, %s, %s, %s, %s)
                """,
                    data,
                )

    def insert_full_text(self, full_text_docs: List[Dict[str, Any]]):
        if not full_text_docs:
            return

        docs_payload = []
        for doc in full_text_docs:
            docs_payload.append({
                "file_hash": doc["file_hash"],
                "text": doc["text"],
                "tags": doc.get("tags", []),
            })

        try:
            requests.post(
                f"{self.fts_url}/index_docs",
                json={"docs": docs_payload, "commit": True},
                timeout=10,
            )
        except requests.RequestException as e:
            print(f"Warning: Failed to index FTS documents: {e}")

    def delete_by_hashes(self, hashes: List[str], batch_size: int = 128):
        if not hashes:
            return

        # 1. Prune Postgres
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                for i in range(0, len(hashes), batch_size):
                    batch = hashes[i : i + batch_size]
                    cur.execute(
                        "DELETE FROM document_vec_trunks WHERE file_hash = ANY(%s)",
                        (batch,),
                    )

        # 2. Prune Tantivy FTS via Daemon
        try:
            requests.post(f"{self.fts_url}/delete", json={"hashes": hashes}, timeout=30)
        except requests.RequestException as e:
            print(f"Warning: Failed to delete from FTS daemon: {e}")

    def search_vector(
        self,
        query_vector: List[float],
        tags: Optional[List[str]] = None,
        limit: int = 10,
        snippet_margin: int = 20,
    ):
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                query = """
                    SELECT file_hash, start_byte, end_byte, vector <-> %s::halfvec AS distance
                    FROM document_vec_trunks
                """
                params = [query_vector]
                if tags:
                    query += " WHERE tags @> %s"
                    params.append(tags)
                query += " ORDER BY distance ASC LIMIT %s"
                params.append(limit)

                cur.execute(query, params)
                rows = cur.fetchall()

                # Fetch full text for snippets
                hashes_to_fetch = list(set([row[0] for row in rows]))
                doc_texts = {}
                if hashes_to_fetch:
                    try:
                        resp = requests.post(
                            f"{self.fts_url}/docs",
                            json={"hashes": hashes_to_fetch},
                            timeout=10,
                        )
                        if resp.status_code == 200:
                            doc_texts = resp.json().get("docs", {})
                    except requests.RequestException as e:
                        print(f"Warning: Failed to fetch docs from FTS daemon: {e}")

                results = []

                for row in rows:
                    file_hash = row[0]
                    start_byte = row[1]
                    end_byte = row[2]
                    dist = row[3]

                    text = doc_texts.get(file_hash, "")
                    snippet = ""
                    if text:
                        ctx_start = max(0, start_byte - snippet_margin)
                        ctx_end = min(len(text), end_byte + snippet_margin)
                        snippet = text[ctx_start:ctx_end]
                        if ctx_start > 0:
                            snippet = "..." + snippet
                        if ctx_end < len(text):
                            snippet = snippet + "..."

                    results.append(
                        {
                            "file_hash": file_hash,
                            "start_byte": start_byte,
                            "end_byte": end_byte,
                            "score": max(0.0, 1.0 - dist),
                            "snippet": snippet,
                        }
                    )
                return results

    def search_fts(
        self, keyword_query: str, tags: Optional[List[str]] = None, limit: int = 10
    ):
        try:
            payload = {"q": keyword_query, "limit": limit}
            if tags:
                payload["tags"] = tags
            resp = requests.post(
                f"{self.fts_url}/search",
                json=payload,
                timeout=10,
            )
            if resp.status_code == 200:
                return resp.json()
            return []
        except requests.RequestException as e:
            print(f"Warning: Failed to query FTS daemon: {e}")
            return []

    def search_hybrid(
        self,
        query_vector: List[float],
        keyword_query: str,
        tags: Optional[List[str]] = None,
        limit: int = 10,
        snippet_margin: int = 20,
    ):
        # Over-fetch candidates (limit * 2) from both engines to ensure that documents
        # ranked highly in one engine but just outside the top N in the other are still
        # retrieved, allowing for a more accurate combined hybrid score and final ranking.
        vec_results = self.search_vector(
            query_vector, tags=tags, limit=limit * 2, snippet_margin=snippet_margin
        )
        fts_results = self.search_fts(keyword_query, tags=tags, limit=limit * 2)

        hybrid_scores = {}
        snippets = {}

        # Normalize FTS scores
        fts_max = max([r["score"] for r in fts_results]) if fts_results else 1.0
        if fts_max == 0:
            fts_max = 1.0

        for r in fts_results:
            file_hash = r["file_hash"]
            norm_fts = r["score"] / fts_max
            hybrid_scores[file_hash] = {
                "fts_score": norm_fts,
                "vec_score": 0.0,
                "start_byte": r.get("start_byte"),
                "end_byte": r.get("end_byte"),
            }
            snippets[file_hash] = r["snippet"]

        # Group Vector results by file_hash (take best score)
        vec_best = {}
        for r in vec_results:
            file_hash = r["file_hash"]
            if file_hash not in vec_best or r["score"] > vec_best[file_hash]["score"]:
                vec_best[file_hash] = r

        for file_hash, best_r in vec_best.items():
            vec_score = best_r["score"]

            if file_hash not in hybrid_scores:
                hybrid_scores[file_hash] = {
                    "fts_score": 0.0,
                    "vec_score": 0.0,
                    "start_byte": None,
                    "end_byte": None,
                }

            hybrid_scores[file_hash]["vec_score"] = vec_score
            hybrid_scores[file_hash]["start_byte"] = best_r["start_byte"]
            hybrid_scores[file_hash]["end_byte"] = best_r["end_byte"]

            if (
                file_hash not in snippets
                or vec_score > hybrid_scores[file_hash]["fts_score"]
            ):
                snippets[file_hash] = best_r.get("snippet", "")

        # Merge and calculate final score
        final_results = []
        for file_hash, scores in hybrid_scores.items():
            final_score = (0.5 * scores["fts_score"]) + (0.5 * scores["vec_score"])
            final_results.append(
                {
                    "file_hash": file_hash,
                    "score": final_score,
                    "fts_score": scores["fts_score"],
                    "vec_score": scores["vec_score"],
                    "snippet": snippets.get(file_hash, ""),
                    "start_byte": scores["start_byte"],
                    "end_byte": scores["end_byte"],
                }
            )

        final_results.sort(key=lambda x: x["score"], reverse=True)
        return final_results[:limit]
