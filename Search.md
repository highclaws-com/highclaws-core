# Architecture for Local File Vector Search

This document outlines the architecture for efficiently indexing local files (stored on a JuiceFS mount) into LanceDB for vector search, utilizing a dedicated Redis instance for metadata management.

## System Goals
1. **Minimize Compute & I/O Costs:** Avoid reading file contents over the network (JuiceFS) or re-computing vector embeddings unless a file has actually changed.
2. **Prevent Database Bloat:** Avoid LanceDB's append-only fragmentation by offloading highly mutable state (like `last_seen` timestamps) to Redis.
3. **Ensure Filesystem Safety:** Use a completely separate Redis instance from the one managing JuiceFS metadata to guarantee zero risk of corruption or out-of-memory (OOM) evictions affecting the filesystem.
4. **Zero-Pollution Scanning:** Prevent the indexer from generating false `.accesslog` entries or updating `atime` on the mount by directly reading the JuiceFS metadata engine.

---

## Core Components

### 1. Vector Store: LanceDB
Acts strictly as an immutable vector database. It is only written to when a file's content changes or a new file is created.
* **Columns:** `vector` (embeddings), `file_hash` (Scalar Index), `file_path`.
* **Note:** We avoid frequent `UPDATE` or `DELETE` operations here to prevent the creation of tombstone records and storage bloat.

### 2. State Manager: Dedicated Redis
Acts as a highly mutable, fast, in-memory cache to track the state of the filesystem during routine scans.
* **Must be a separate Redis instance/process** from the JuiceFS Redis.

#### Redis Schema (Path-Centric)
* **Key:** `path:<absolute_file_path>` (e.g., `path:/mount/juicefs/docs/file.txt`)
* **Value (Hash Map):** 
  * `hash`: The SHA-256 hash of the file's content.
  * `mtime`: The Last Modified Unix timestamp from the filesystem `stat`.
  * `last_seen`: The Unix timestamp of the current indexing run.

---

## The Indexing Workflow

The periodic indexing script follows this highly optimized execution path:

### Phase 1: Meta-Scan (Bypassing the FUSE Mount with Streaming)
To avoid triggering `.accesslog` entries and polluting user access metrics on the POSIX mount point, the indexer interacts directly with the JuiceFS metadata engine. To handle massive filesystems (millions of files) without causing Out-Of-Memory (OOM) crashes or excessive disk I/O, the indexer streams the metadata dump directly into memory.

1. **Initialize:** Record the `scan_start_time`.
2. **Streaming Offline Traverse:** Do not use `os.walk` or `os.stat` on the JuiceFS mount point. Instead, spawn a subprocess running `juicefs dump redis://<juicefs-meta-url>` and pipe its `stdout` directly into the Python process. This command connects directly to the JuiceFS backend Redis and streams the entire filesystem tree (inodes, sizes, `mtime`, paths) as a JSON payload, bypassing FUSE entirely.
3. **Iterative Parse & Compare:** Use an iterative JSON parser (like `ijson` in Python) to read the stream chunk-by-chunk. This ensures the memory footprint remains tiny (~10MB) even if the underlying JSON data is multi-gigabytes. For each valid file record parsed from the stream:
4. **Redis Lookup:** Query your dedicated *indexer* Redis for the key `path:<absolute_file_path>`.

**Branch A: The Fast Path (File Unchanged)**
* **Condition:** The path exists in the indexer Redis AND the indexer Redis `mtime` matches the `mtime` from the JuiceFS `dump.json`.
* **Action:** Update the `last_seen` timestamp in the indexer Redis to the current time. 
* **Result:** Zero file reads on the mount, zero `.accesslog` entries triggered, zero LanceDB operations.

**Branch B: The Slow Path (New or Modified File)**
* **Condition:** The path does not exist in the indexer Redis, OR the `mtime` differs.
* **Action:**
  1. *Note: Only for these changed files, you MUST access the file via the POSIX mount to read its content. This will trigger a legitimate `.accesslog` read entry.*
  2. Read the file content from the mount and compute its cryptographic `hash`.
  3. Query LanceDB's scalar index for this `hash`.
     * *If Hash Exists (Moved/Renamed file):* `UPDATE` the `file_path` in LanceDB.
     * *If Hash Missing (New/Modified content):* Compute the vector embeddings and `INSERT` into LanceDB.
  4. Update/Create the indexer Redis key with the new `hash`, new `mtime`, and current `last_seen`.

### Phase 2: Cleanup (Handling Deletions)
Once the directory scan is 100% complete, files that were deleted from the disk will naturally be left behind in Redis with an old `last_seen` timestamp.

1. **Identify Ghosts:** Query Redis for all keys where `last_seen < scan_start_time`.
2. **Extract Hashes:** Retrieve the `hash` values for these obsolete keys.
3. **Prune LanceDB:** Issue a `DELETE` command to LanceDB: `DELETE WHERE file_hash IN (<obsolete_hashes>)`.
4. **Prune Redis:** Delete the obsolete keys from Redis.
5. **Optimize (Optional but recommended):** Run `table.compact_files()` and `table.cleanup_old_versions()` on LanceDB to permanently erase the deleted vectors from disk.

---

## Advantages of this Architecture
* **Zero `.accesslog` Pollution:** Bypassing `os.walk`/`os.stat` means the indexer leaves absolutely no trace on the POSIX mount point for the 99% of files that haven't changed.
* **Diskless Streaming:** By piping `juicefs dump` output directly into memory, we avoid wasting Gigabytes of disk I/O to store intermediate JSON.
* **Infinite Scalability:** Using iterative JSON parsing guarantees low, predictable memory usage (~10MB) even when scanning mounts with millions of files.
* **JuiceFS Optimized:** Relying on the metadata engine dump saves massive amounts of FUSE-level metadata network I/O.
* **Cost Effective:** Expensive LLM/Embedding API calls are strictly limited to new or altered content.
* **Lean LanceDB:** By keeping `last_seen` timestamps in Redis, LanceDB is spared from thousands of daily update operations, avoiding severe storage bloat.
* **Isolated Failure Domains:** If the indexer's Redis crashes or fills up, JuiceFS remains completely unaffected.