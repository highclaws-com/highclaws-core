import os
import psycopg
from pgvector.psycopg import register_vector
import tantivy
from typing import List, Dict, Any, Optional


class EngineManager:
    """
    Manages PostgreSQL for vector chunks and Tantivy for full-text search indices.
    """
    def __init__(self, db_conn_info: str = "dbname=postgres user=postgres", tantivy_index_path: str = "tantivy_index"):
        self.conn_info = db_conn_info
        self.tantivy_index_path = tantivy_index_path
        self._init_db()
        self._init_tantivy()

    def _get_connection(self):
        conn = psycopg.connect(self.conn_info, autocommit=True)
        # Attempt to create extension if we have permissions
        try:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        except psycopg.errors.InsufficientPrivilege:
            # Assumes the extension was already created by an admin
            pass
        register_vector(conn)
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS document_vec_trunks (
                        chunk_id SERIAL PRIMARY KEY,
                        file_hash TEXT NOT NULL,
                        start_byte INTEGER NOT NULL,
                        end_byte INTEGER NOT NULL,
                        vector halfvec(1536),
                        tags TEXT[]
                    )
                ''')
                # Index for fast deletion by hash
                cur.execute('CREATE INDEX IF NOT EXISTS idx_vec_hash ON document_vec_trunks (file_hash)')

    def build_vector_index(self, lists: int = 100):
        """
        Creates or replaces the ivfflat index.
        Note: ivfflat should be built after some data is loaded for optimal clustering.
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(f"CREATE INDEX IF NOT EXISTS idx_vec_vector ON document_vec_trunks USING ivfflat (vector halfvec_cosine_ops) WITH (lists = {lists})")

    def _init_tantivy(self):
        os.makedirs(self.tantivy_index_path, exist_ok=True)

        schema_builder = tantivy.SchemaBuilder()
        schema_builder.add_text_field("file_hash", stored=True, tokenizer_name="default")

        # Index positions for snippet generation fallback.
        # We can switch tokenizer_name="jieba" in Tantivy if natively compiled, but python fallback is "default" or "en_stem".
        schema_builder.add_text_field("text", stored=True, index_option="position")

        schema = schema_builder.build()

        meta_path = os.path.join(self.tantivy_index_path, "meta.json")
        if not os.path.exists(meta_path):
            self.index = tantivy.Index(schema, path=self.tantivy_index_path)
        else:
            self.index = tantivy.Index.open(self.tantivy_index_path)

    def insert_vector(self, chunks: List[Dict[str, Any]]):
        if not chunks:
            return
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                data = [
                    (c['file_hash'], c['start_byte'], c['end_byte'], c['vector'], c['tags']) for c in chunks
                ]
                cur.executemany('''
                    INSERT INTO document_vec_trunks (file_hash, start_byte, end_byte, vector, tags)
                    VALUES (%s, %s, %s, %s, %s)
                ''', data)

    def insert_full_text(self, full_text_docs: List[Dict[str, Any]]):
        if not full_text_docs:
            return

        # Insert into Tantivy for FTS
        writer = self.index.writer()
        for doc in full_text_docs:
            tdoc = tantivy.Document()
            tdoc.add_text("file_hash", doc['file_hash'])
            tdoc.add_text("text", doc['text'])
            writer.add_document(tdoc)
        writer.commit()

    def delete_by_hashes(self, hashes: List[str], batch_size: int = 128):
        if not hashes:
            return

        # 1. Prune Postgres
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                for i in range(0, len(hashes), batch_size):
                    batch = hashes[i:i + batch_size]
                    cur.execute("DELETE FROM document_vec_trunks WHERE file_hash = ANY(%s)", (batch,))

        # 2. Prune Tantivy
        writer = self.index.writer()
        for h in hashes:
            writer.delete_documents("file_hash", h)
        writer.commit()

    def search_vector(self, query_vector: List[float], tag: Optional[str] = None, limit: int = 10):
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                query = """
                    SELECT file_hash, start_byte, end_byte, vector <-> %s::halfvec AS distance
                    FROM document_vec_trunks
                """
                params = [query_vector]
                if tag:
                    query += " WHERE %s = ANY(tags)"
                    params.append(tag)
                query += " ORDER BY distance ASC LIMIT %s"
                params.append(limit)

                cur.execute(query, params)
                results = []

                self.index.reload()
                searcher = self.index.searcher()

                for row in cur.fetchall():
                    fh = row[0]
                    sb = row[1]
                    eb = row[2]
                    dist = row[3]

                    # Fetch snippet from Tantivy
                    t_query = self.index.parse_query(fh, ["file_hash"])
                    t_result = searcher.search(t_query, 1)
                    snippet = ""
                    if t_result.hits:
                        doc = searcher.doc(t_result.hits[0][1])
                        text = doc["text"][0] if "text" in doc else ""

                        margin = 20
                        ctx_start = max(0, sb - margin)
                        ctx_end = min(len(text), eb + margin)
                        snippet = text[ctx_start:ctx_end]
                        if ctx_start > 0:
                            snippet = "..." + snippet
                        if ctx_end < len(text):
                            snippet = snippet + "..."

                    results.append({
                        "file_hash": fh,
                        "start_byte": sb,
                        "end_byte": eb,
                        "score": max(0.0, 1.0 - dist),
                        "snippet": snippet
                    })
                return results

    def search_fts(self, keyword_query: str, tag: Optional[str] = None, limit: int = 10):
        self.index.reload()
        searcher = self.index.searcher()
        query = self.index.parse_query(keyword_query, ["text"])

        result = searcher.search(query, limit)
        output = []

        # Initialize Tantivy's native Snippet Generator
        schema = self.index.schema
        snippet_generator = tantivy.SnippetGenerator.create(searcher, query, schema, "text")

        for score, doc_address in result.hits:
            doc = searcher.doc(doc_address)
            file_hash = doc["file_hash"][0]
            text = doc["text"][0] if "text" in doc else ""

            # Generate highlighted snippet (words wrapped in <b>...</b>) natively via Tantivy
            snippet_obj = snippet_generator.snippet_from_doc(doc)
            snippet_html = snippet_obj.to_html() if snippet_obj else ""

            start_byte = None
            end_byte = None
            if snippet_obj:
                fragment = snippet_obj.fragment()
                idx = text.find(fragment)
                if idx != -1:
                    start_byte = idx
                    end_byte = idx + len(fragment)

            output.append({
                "file_hash": file_hash,
                "start_byte": start_byte,
                "end_byte": end_byte,
                "score": score,
                "snippet": snippet_html
            })

        return output

    def search_hybrid(self, query_vector: List[float], keyword_query: str, tag: Optional[str] = None, limit: int = 10):
        # Fetch slightly more to ensure good intersection overlap
        vec_results = self.search_vector(query_vector, tag=tag, limit=limit * 2)
        fts_results = self.search_fts(keyword_query, tag=tag, limit=limit * 2)

        hybrid_scores = {}
        snippets = {}

        # Normalize FTS scores
        fts_max = max([r["score"] for r in fts_results]) if fts_results else 1.0
        if fts_max == 0:
            fts_max = 1.0

        for r in fts_results:
            fh = r["file_hash"]
            norm_fts = r["score"] / fts_max
            hybrid_scores[fh] = {"fts_score": norm_fts, "vec_score": 0.0, "start_byte": r.get("start_byte"), "end_byte": r.get("end_byte")}
            snippets[fh] = r["snippet"]

        # Group Vector results by file_hash (take best score)
        vec_best = {}
        for r in vec_results:
            fh = r["file_hash"]
            if fh not in vec_best or r["score"] > vec_best[fh]["score"]:
                vec_best[fh] = r

        for fh, best_r in vec_best.items():
            vec_score = best_r["score"]

            if fh not in hybrid_scores:
                hybrid_scores[fh] = {"fts_score": 0.0, "vec_score": 0.0, "start_byte": None, "end_byte": None}

            hybrid_scores[fh]["vec_score"] = vec_score
            hybrid_scores[fh]["start_byte"] = best_r["start_byte"]
            hybrid_scores[fh]["end_byte"] = best_r["end_byte"]

            # If the vector score is better or there is no FTS snippet, prefer the exact chunk snippet
            if fh not in snippets or vec_score > hybrid_scores[fh]["fts_score"]:
                snippets[fh] = best_r.get("snippet", "")

        # Merge and calculate final score
        final_results = []
        for fh, scores in hybrid_scores.items():
            final_score = (0.5 * scores["fts_score"]) + (0.5 * scores["vec_score"])
            final_results.append({
                "file_hash": fh,
                "score": final_score,
                "fts_score": scores["fts_score"],
                "vec_score": scores["vec_score"],
                "snippet": snippets.get(fh, ""),
                "start_byte": scores["start_byte"],
                "end_byte": scores["end_byte"]
            })

        # Sort descending by final score
        final_results.sort(key=lambda x: x["score"], reverse=True)

        return final_results[:limit]
