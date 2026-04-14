# Architecture for Local File Vector Search

This document outlines the enterprise-grade hybrid architecture for efficiently indexing local files (stored on a JuiceFS mount) for both Vector Search and Full-Text Search (FTS).

## System Goals
1. **Minimize Compute & I/O Costs:** Avoid reading file contents over the network (JuiceFS) or re-computing vector embeddings unless a file has actually changed.
2. **Unified State & Vector Storage:** Use PostgreSQL to maintain ACID-compliant state tracking and vector storage.
3. **Optimized Resource Usage (500MB RAM Target):** Utilize PostgreSQL's `ivfflat` index with quantization (`halfvec` or `bit`) to ensure the vector index easily fits within a tight 500MB memory budget.
4. **Cutting-Edge FTS Performance:** Leverage Tantivy for Full-Text Search (running as an isolated Rust HTTP daemon) to access advanced early-termination optimizations (WAND/BMW), native Chinese support (Jieba via Cang-Jie), and blazing-fast snippet highlighting that traditional database FTS lacks.
5. **Zero-Pollution Scanning:** Prevent the indexer from generating false `.accesslog` entries or updating `atime` on the mount by directly reading the JuiceFS metadata engine.

---

## Supported File Types & Indexing Scope
The system will index the filenames of all files, regardless of extension. For file content, the indexer will restrict processing and vector embedding to the following file types:

*   **Documentation & Plain Text:** `.txt`, `.md`, `.pdf`
*   **Structured Data & Configuration:** `.json`, `.jsonl`, `.yaml`, `.yml`, `.csv`, `.tsv`, `.xml`, `.ini`, `.toml`, `.conf`
*   **Source Code:**
    *   Web: `.html`, `.htm`, `.css`, `.js`, `.ts`, `.jsx`, `.tsx`, `.vue`
    *   Backend/Scripts: `.py`, `.go`, `.rs`, `.java`, `.c`, `.cpp`, `.h`, `.sh`, `.bash`, `.rb`, `.php`
*   **Office Documents:** `.docx`, `.pptx`, `.xlsx`

*Note: For binary formats like PDFs, Office Documents, and Images, the file is converted to text/markdown on the fly (e.g., using Microsoft's `markitdown`). The converted text acts as the single source of truth for byte-offsets.*

---

## Core Components

### 1. Unified State & Vector Store: PostgreSQL (`pgvector`)
PostgreSQL acts as the single source of truth for filesystem state and vector chunks. By using the `pgvector` extension, it provides true ANN indexing while strictly enforcing 1:N mappings.

* **Table 1: `file_state` (Metadata & File Tracking)**
  * `path` (TEXT PRIMARY KEY): Absolute file path.
  * `hash` (TEXT NOT NULL): SHA-256 hash of the file.
  * `mtime` (INTEGER): Last modified time.
  * `last_seen` (INTEGER): Timestamp of the last successful scan.
* **Table 2: `document_vec_trunks` (Vector Chunks)**
  * `chunk_id` (SERIAL PRIMARY KEY)
  * `file_hash` (TEXT): Links back to `file_state`.
  * `start_byte` (INTEGER): Chunk start offset in the converted text/markdown representation.
  * `end_byte` (INTEGER): Chunk end offset in the converted text/markdown representation.
  * `vector` (VECTOR/HALFVEC): The embedding, indexed using `ivfflat` for low RAM usage.
  * `tags` (TEXT[]): Metadata tags for pre-filtering.

### 2. Full-Text Search Engine: Tantivy HTTP Daemon (Rust)
Tantivy acts as a dedicated, highly optimized disk-based index strictly for Full-Text Search, running as a microservice on port `8080`.
* **Why a Rust Daemon?** Wrapping Tantivy in a Python C-Extension (like `tantivy-py`) limits tokenization extensibility. A pure Rust HTTP daemon completely sidesteps FFI issues, allows native injection of `cang-jie` (Jieba) tokenization, and prevents Python GIL blocking.
* **Schema:**
  * `file_hash` (String, Indexed, Stored)
  * `text` (Text, Indexed, Stored with Cang-Jie Tokenizer & Positions)

---

## The Indexing Workflow

### Phase 1: Meta-Scan (Bypassing the FUSE Mount with Streaming)
1. **Initialize:** Record the `scan_start_time`.
2. **Streaming Offline Traverse:** Stream `juicefs dump redis://<juicefs-meta-url>` directly into memory to bypass FUSE `.accesslog` triggers.
3. **PostgreSQL Lookup:** Query `SELECT hash, mtime FROM file_state WHERE path = ?`.

**Branch A: The Fast Path (File Unchanged)**
* **Condition:** The path exists AND `mtime` matches.
* **Action:** Batch `UPDATE file_state SET last_seen = ? WHERE path = ?`.
* **Result:** Zero file reads, zero embedding compute.

**Branch B: The Slow Path (New or Modified File)**
* **Condition:** Path missing OR `mtime` differs.
* **Action:**
  1. Read file and compute `hash`.
  2. Query Postgres: `SELECT 1 FROM document_vec_trunks WHERE file_hash = ? LIMIT 1`.
     * *If Hash Exists (Duplicate):* Upsert path into `file_state`.
     * *If Hash Missing (New/Modified):*
       1. Read and parse file to text.
       2. **Tantivy Insert:** Send the full parsed text to the Tantivy daemon `POST /index`.
       3. **Chunk & Embed:** Split text into chunks, compute vectors.
       4. **Postgres Insert:** Batch `INSERT` vectors and metadata into `document_vec_trunks`.
  3. Upsert `file_state` in Postgres.

### Phase 2: Cleanup (Handling Deletions & Moves)
1. **Identify Orphaned Hashes:** Find hashes in `file_state` where all associated paths have `last_seen < scan_start_time`.
2. **Prune Postgres Vectors:** `DELETE FROM document_vec_trunks WHERE file_hash IN (<orphaned_hashes>)`.
3. **Prune Tantivy Docs:** Send a `POST /delete` command to the Tantivy daemon with the orphaned hashes.
4. **Prune Postgres State:** `DELETE FROM file_state WHERE last_seen < scan_start_time`.

---

## The Searching Workflow
The hybrid architecture queries both systems independently and merges results at the application layer.

1. **Vector Search (PostgreSQL):**
   ```sql
   SELECT file_hash, start_byte, end_byte, vector <-> '[...]' AS distance
   FROM document_vec_trunks
   WHERE tags @> ARRAY['memory']
   ORDER BY distance ASC LIMIT 10;
   ```

2. **Full-Text Search (Tantivy Daemon):**
   * Execute keyword query against the daemon (`GET /search?q="machine learning"`).
   * The daemon utilizes BMW algorithms to instantly return the top `file_hash` matches.
   * The daemon generates a **highlighted search snippet** for the matching text.

3. **Context Window Expansion (Optional):**
   For top-scoring chunks from the Vector Search, execute a secondary range query in Postgres to pull neighboring text or reconstruct it via chunk offsets.

4. **Path Resolution:**
   `SELECT path FROM file_state WHERE hash = ?` to resolve all current locations for the returned results.

---

## Advantages of this Architecture
* **Best-of-Breed FTS:** Tantivy provides WAND optimizations, native Jieba Chinese tokenization, and dynamic snippets that standard database FTS cannot match.
* **True Concurrency:** Using a Rust daemon for Tantivy sidesteps the Python GIL entirely.
* **Memory Efficient Vectors:** Using `ivfflat` with `halfvec` quantization in `pgvector` keeps the vector index entirely within a tight 500MB RAM budget, preventing OOM crashes.
* **True Deduplication:** 1:N mapping in Postgres ensures duplicate files only consume storage once.
* **JuiceFS Optimized:** Relying on the metadata engine dump saves massive amounts of FUSE-level network I/O.
