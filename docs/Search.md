# Hybrid Search Architecture

The search engine is a FastAPI service that indexes local files into two search backends:

- PostgreSQL with `pgvector` for semantic/vector search.
- A Tantivy HTTP daemon for full-text search.

Both backends store search documents by content hash. PostgreSQL state tables map current file paths to those hashes and track which hashes have been indexed.

## Main Components

- `src/daemon.py`: FastAPI API layer. It exposes indexing, search, tag lookup/update, and status endpoints.
- `src/indexer.py`: Filesystem scanner and indexing pipeline.
- `src/state.py`: PostgreSQL state tables for paths, tags, and indexed hashes.
- `src/engine.py`: Vector schema/search, Tantivy client calls, result enrichment, and index cleanup.
- `tantivy_wrapper`: Rust HTTP service that owns the Tantivy full-text index.

## PostgreSQL Schemas

### `file_state`

Tracks current known filesystem path state.

```sql
CREATE TABLE IF NOT EXISTS file_state (
    path TEXT PRIMARY KEY,
    hash TEXT NOT NULL,
    mtime BIGINT NOT NULL,
    last_seen BIGINT NOT NULL
);
```

Indexes:

- `idx_hash` on `(hash)` for mapping search hashes back to paths.
- `idx_last_seen` on `(last_seen)` for stale path cleanup.
- `idx_hash_last_seen` on `(hash, last_seen)` for live-hash checks.
- `idx_last_seen_path` on `(last_seen, path)` for scoped cleanup.

Purpose:

- Decides whether a path changed by comparing `mtime`.
- Maps live paths to content hashes.
- Provides `paths` and `mtime` during search result enrichment.
- Marks whether a file was seen in the current scan with `last_seen`.

### `indexed_state`

Tracks hashes that have been written to the search indexes.

```sql
CREATE TABLE IF NOT EXISTS indexed_state (
    hash TEXT PRIMARY KEY,
    indexed_time TIMESTAMPTZ NOT NULL,
    filebody_indexed BOOLEAN NOT NULL DEFAULT FALSE
);
```

Purpose:

- Records that a hash has been indexed.
- Tracks whether the file body was indexed into vector search via `filebody_indexed`.
- Acts as the cleanup source of truth for indexed hashes that may need pruning.

### `path_tags`

Stores manual tags per path.

```sql
CREATE TABLE IF NOT EXISTS path_tags (
    path TEXT PRIMARY KEY,
    tags TEXT[]
);
```

Purpose:

- Stores user-managed tags for a path.
- Tag updates set `file_state.mtime = 0` for that path, forcing the next index run to recompute the hash and refresh search indexes.

### `document_vec_chunks`

Stores vector-search chunks.

```sql
CREATE TABLE IF NOT EXISTS document_vec_chunks (
    chunk_id SERIAL PRIMARY KEY,
    hash TEXT NOT NULL,
    start_byte INTEGER NOT NULL,
    end_byte INTEGER NOT NULL,
    vector halfvec(EMBED_DIM),
    tags TEXT[]
);
```

Indexes:

- `idx_vec_hash` on `(hash)`.
- `idx_vec_tags` as a GIN index on `(tags)`.
- `idx_vec_vector` as an IVFFlat index on `(vector halfvec_cosine_ops)`, created by optimization when there are at least 1,000 chunks.

Purpose:

- Stores embeddings and chunk byte ranges for semantic search.
- Search returns chunk hash, byte range, and cosine distance.

### `document_texts`

Stores full vector-search text by hash for snippets.

```sql
CREATE TABLE IF NOT EXISTS document_texts (
    hash TEXT PRIMARY KEY,
    text TEXT NOT NULL
);
```

Purpose:

- Provides source text for vector snippets.
- Deleted together with vector chunks when a hash is pruned.

## Tantivy FTS Schema

The Tantivy daemon stores full-text chunks outside PostgreSQL.

Fields:

- `hash`: stored string, used for deletion and enrichment.
- `text`: indexed and stored full-text content.
- `tags`: string terms for tag filtering.
- `start_byte`: stored chunk start offset.
- `end_byte`: stored chunk end offset.
- `mtime`: stored and fast field for modification-time filtering.

The daemon exposes:

- `POST /index_docs`: add FTS chunks.
- `POST /search`: search text with optional tags and mtime filters.
- `POST /delete`: delete all Tantivy docs for a list of hashes.

## Hash Model

The search subject hash is SHA-1 over:

- Normalized tag metadata.
- File contents.

The tag metadata includes manual `path_tags` plus automatic tags:

- `[filename:<filename>]`
- `[ext:<extension>]`

Because tags are included in the hash, a tag-only change creates a new search hash just like a content change. This lets indexed search documents reflect both content and tag state.

## Indexing Flow

Indexing starts through:

- `POST /api/v1/index` for a full `DATA_DIR` scan.
- `POST /api/v1/index/{worktree}` for a scoped scan under one worktree.

Only one index run is allowed at a time by `indexing_lock` and `is_indexing`.

For each file:

1. The indexer builds a virtual path relative to the scan root. Scoped scans prefix paths with `/{worktree}`.
2. Ignored directories such as `/.git/`, `/node_modules/`, and `/__pycache__/` are skipped.
3. `probe_file()` rejects unsupported files.
4. `file_state` is read by virtual path.
5. If `mtime` is unchanged, the path is added to `fast_buffer` and only `last_seen` is refreshed.
6. If the file changed, the file is parsed, tags are loaded, and a new hash is computed from tags plus file contents.
7. `file_state` is upserted with the current path, hash, `mtime`, and scan timestamp.
8. If no path already referenced the new hash before the upsert, the file is queued for indexing.

Queued changed files are flushed in batches:

1. FTS documents are sent to Tantivy via `/index_docs`.
2. Vector chunks are embedded and inserted into `document_vec_chunks`.
3. Full vector text is upserted into `document_texts`.
4. `indexed_state` is upserted with `indexed_time` and whether body text was vector-indexed.

The `pre_existing` hash check avoids re-indexing duplicate content. If another path already has the same hash, `file_state` points the new path to the existing indexed hash instead.

## Search Flow

### FTS Search

`POST /api/v1/search/fts` calls Tantivy `/search`.

Inputs:

- Query text.
- Optional tags.
- Optional `mtime_gte` and `mtime_lte`.
- Optional `path_prefix`.
- Limit and snippet length.

Tantivy returns hash-level chunk hits with score, snippet, byte range, and mtime. The Python engine then enriches those hashes from `file_state`.

### Vector Search

`POST /api/v1/search/vec` embeds the query text, then searches `document_vec_chunks` by cosine distance.

Filters:

- Tags are matched against `document_vec_chunks.tags`.
- Mtime filters are applied by requiring the hash to appear in `file_state` with matching `mtime`.

The engine fetches `document_texts` for snippet generation and then enriches results from `file_state`.

### Hybrid Search

`POST /api/v1/search/hybrid` runs both vector and FTS searches with `limit * 2` candidates.

The merge logic:

- Keeps the best FTS chunk per hash.
- Keeps the best vector chunk per hash.
- Combines ranks with reciprocal rank fusion: `1 / (60 + rank)`.
- Sorts by combined score.
- Enriches final results from `file_state`.

### Enrichment

Search backends return hashes, not paths. `_enrich_with_state()` maps hashes to paths by querying `file_state`.

For each result hash, enrichment adds:

- `paths`: up to five paths with tags from `path_tags`.
- `mtime`: current mtime from `file_state`.

If `path_prefix` is provided, matching paths are ordered first. If a hash has no row in `file_state`, enrichment returns `paths: []`; that indicates an indexed hash has no current path owner.

## Cleanup Flow

Cleanup runs after all indexing writes are flushed.

The cleanup source is `indexed_state`, not `file_state`. This is important because content or tag changes overwrite `file_state.path` with a new hash. The old hash may disappear from `file_state` entirely, but it still exists in `indexed_state`, `document_vec_chunks`, `document_texts`, and Tantivy until cleanup removes it.

The cleanup query is implemented by `StateManager.iter_orphaned_indexed_hashes()`:

```sql
SELECT i.hash
FROM indexed_state i
WHERE NOT EXISTS (
    SELECT 1
    FROM file_state fs
    WHERE fs.hash = i.hash
    AND (
        fs.last_seen >= :scan_start_time
        -- scoped scan only:
        OR fs.path NOT LIKE :path_prefix_like
    )
);
```

Full scan meaning:

- A hash is live only if some current path with that hash was seen in this scan.
- Deleted paths keep old `last_seen` values, so hashes referenced only by deleted paths are orphaned.
- Replaced hashes disappear from current `file_state`, so they are also orphaned.

Scoped scan meaning:

- Paths inside the scoped prefix must be seen in this scan to keep their hashes live.
- Paths outside the scoped prefix are treated as live even if their `last_seen` is old, because the scoped scan did not inspect them.
- This prevents a scoped worktree cleanup from deleting hashes still used by paths outside that worktree.

For each orphaned batch, `EngineManager.delete_by_hashes()` runs:

1. Delete PostgreSQL vector rows from `document_vec_chunks`.
2. Delete snippet text from `document_texts`.
3. Delete Tantivy FTS docs through `/delete`.
4. If Tantivy deletion succeeds, delete the hash from `indexed_state`.

`indexed_state` is intentionally cleared last. If Tantivy deletion fails, the indexed marker remains, so the next index run can discover and retry the orphan cleanup.

After indexed hash cleanup, `remove_ghost_paths()` deletes stale `file_state` rows:

- Full scan: delete all rows with `last_seen < scan_start_time`.
- Scoped scan: delete stale rows only under the scoped path prefix.

Finally, `optimize_vector_index()` rebuilds the IVFFlat vector index when enough vector chunks exist.

## Why Cleanup Uses `indexed_state`

`file_state` represents current path ownership. It is not a complete record of indexed hashes.

Example content change:

```text
Before scan:
file_state: /a.txt -> H1
indexed_state: H1
Tantivy/vector: H1 chunks

After /a.txt changes:
file_state: /a.txt -> H2
indexed_state: H1, H2
Tantivy/vector: H1 chunks, H2 chunks
```

If cleanup only starts from `file_state`, it cannot find `H1` anymore. Starting from `indexed_state` finds `H1` because it is indexed but no current live path references it.

This prevents stale search hits whose enrichment produces `paths: []`.

## Important Invariants

- `file_state` answers: which paths currently own which hashes?
- `indexed_state` answers: which hashes have been indexed?
- Search indexes store chunks by hash.
- Result enrichment always maps hash back to paths through `file_state`.
- A valid indexed hash should normally have at least one live path in `file_state`.
- Orphaned indexed hashes are removed after each successful indexing pass.
