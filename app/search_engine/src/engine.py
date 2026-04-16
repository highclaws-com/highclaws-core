import os
import requests
import psycopg
from pgvector.psycopg import register_vector
from typing import List, Dict, Any, Optional

from emb_provider import emb_provider_api

HF_TOKEN = os.environ.get("HF_TOKEN")
EMBED_DIM = os.environ.get("EMBED_DIM")
_, EMBED_MAX_TOKENS = emb_provider_api(dict(token=HF_TOKEN), "placeholder.")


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
                cur.execute(f"""
                    CREATE TABLE IF NOT EXISTS document_vec_trunks (
                        chunk_id SERIAL PRIMARY KEY,
                        file_hash TEXT NOT NULL,
                        start_byte INTEGER NOT NULL,
                        end_byte INTEGER NOT NULL,
                        vector halfvec({EMBED_DIM}),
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

    @classmethod
    def split_chunks(cls, text: str, max_chars=1000, overlap=100):
        """
        Splits text into chunks of at most `max_chars`, with specified `overlap`.
        Returns a list of dictionaries containing chunk metadata (excluding vectors).
        """
        chunks = []
        text_length = len(text)
        start = 0
        while start < text_length:
            end = min(start + max_chars, text_length)

            # Try to find a nice breaking point (newline or space) if not at the end
            if end < text_length:
                # Look back up to overlap characters for a newline
                last_newline = text.rfind("\n", max(start, end - overlap), end)
                if last_newline != -1:
                    end = last_newline + 1
                else:
                    # Look back for a space
                    last_space = text.rfind(" ", max(start, end - overlap), end)
                    if last_space != -1:
                        end = last_space + 1

            chunk_dict = {
                "start_byte": start,
                "end_byte": end,
                "text": text[start:end],
            }
            chunks.append(chunk_dict)

            if end == text_length:
                break

            start = max(0, end - overlap)

        return chunks

    @classmethod
    def embedding(cls, chunk_text):
        vector, _ = emb_provider_api(dict(token=HF_TOKEN), chunk_text)
        assert EMBED_DIM and len(vector) >= int(EMBED_DIM), (
            f"EMBED_DIM {EMBED_DIM} not satisfied by vector of length {len(vector)}!"
        )
        return vector[: int(EMBED_DIM)]

    def insert_semantic_text(self, docs: List[Dict[str, Any]]):
        max_chars = EMBED_MAX_TOKENS * 4
        overlap = int(0.1 * max_chars)

        all_chunks = []
        for doc in docs:
            doc_chunks = self.split_chunks(
                doc["text"], max_chars=max_chars, overlap=overlap
            )
            for chunk in doc_chunks:
                all_chunks.append(
                    (
                        doc["file_hash"],
                        chunk["start_byte"],
                        chunk["end_byte"],
                        self.embedding(chunk["text"]),
                        doc.get("tags", []),
                    )
                )
        if not all_chunks:
            return 0

        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO document_vec_trunks (file_hash, start_byte, end_byte, vector, tags)
                    VALUES (%s, %s, %s, %s, %s)
                """,
                    all_chunks,
                )
        return len(all_chunks)

    def insert_full_text(self, docs: List[Dict[str, Any]]):
        if not docs:
            return

        docs_payload = []
        for doc in docs:
            docs_payload.append(
                {
                    "file_hash": doc["file_hash"],
                    "text": doc["text"],
                    "tags": doc.get("tags", []),
                }
            )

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

        K = 60
        rrf_scores = {}
        # metadata_map: file_hash -> [contribution, metadata_dict]
        metadata_map = {}

        # 1. Process FTS ranks
        for rank, r in enumerate(fts_results, 1):
            file_hash = r["file_hash"]
            contribution = 1.0 / (K + rank)
            rrf_scores[file_hash] = rrf_scores.get(file_hash, 0.0) + contribution

            metadata_map[file_hash] = [
                contribution,
                {
                    "snippet": r.get("snippet", ""),
                    "start_byte": r.get("start_byte"),
                    "end_byte": r.get("end_byte"),
                    "fts_score": r.get("score", 0.0),
                    "vec_score": 0.0,
                },
            ]

        # 2. Process Vector ranks (best chunk per file_hash)
        seen_vec_hashes = set()
        vec_rank = 0
        for r in vec_results:
            file_hash = r["file_hash"]
            if file_hash in seen_vec_hashes:
                continue

            vec_rank += 1
            seen_vec_hashes.add(file_hash)

            contribution = 1.0 / (K + vec_rank)
            rrf_scores[file_hash] = rrf_scores.get(file_hash, 0.0) + contribution

            if file_hash not in metadata_map:
                metadata_map[file_hash] = [
                    contribution,
                    {
                        "snippet": r.get("snippet", ""),
                        "start_byte": r.get("start_byte"),
                        "end_byte": r.get("end_byte"),
                        "fts_score": 0.0,
                        "vec_score": r.get("score", 0.0),
                    },
                ]
            else:
                curr_best_contrib, meta = metadata_map[file_hash]
                # Update vec_score regardless of whether we keep the snippet
                meta["vec_score"] = r.get("score", 0.0)
                if contribution > curr_best_contrib:
                    meta.update(
                        {
                            "snippet": r.get("snippet", ""),
                            "start_byte": r.get("start_byte"),
                            "end_byte": r.get("end_byte"),
                        }
                    )
                    metadata_map[file_hash][0] = contribution

        # 3. Combine and sort
        final_results = []
        for file_hash, total_score in rrf_scores.items():
            meta = metadata_map[file_hash][1]
            final_results.append(
                {
                    "file_hash": file_hash,
                    "score": total_score,
                    "fts_score": meta["fts_score"],
                    "vec_score": meta["vec_score"],
                    "snippet": meta["snippet"],
                    "start_byte": meta["start_byte"],
                    "end_byte": meta["end_byte"],
                }
            )

        final_results.sort(key=lambda x: x["score"], reverse=True)
        return final_results[:limit]
