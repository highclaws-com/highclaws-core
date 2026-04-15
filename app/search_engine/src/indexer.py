import os
import time
import argparse
import hashlib
from typing import List, Dict, Any

from ext_parser import parse_file
from engine import EngineManager
from state import StateManager


def generate_placeholder_embedding(text: str) -> List[float]:
    """
    Placeholder for the actual remote embedding API call.
    Returns a dummy vector of fixed dimension (e.g., 512 for nomic-embed-text-v1.5).
    """
    return [0.0] * 512


def chunk_text(
    text: str,
    file_hash: str,
    tags: List[str] = None,
    max_chars: int = 1000,
    overlap: int = 100,
) -> List[Dict[str, Any]]:
    """
    Splits text into chunks of at most `max_chars`, with specified `overlap`.
    Returns a list of dictionaries containing chunk metadata (excluding vectors).
    """
    if tags is None:
        tags = []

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

        chunk_text_content = text[start:end]

        chunk_dict = {
            "file_hash": file_hash,
            "start_byte": start,  # Using character offsets
            "end_byte": end,
            # 'text' is kept here if we want to debug, but it won't be stored in Postgres vector table
            "text": chunk_text_content,
            "tags": tags,
        }
        chunks.append(chunk_dict)

        if end == text_length:
            break

        start = end - overlap  # Step back for overlap
        if start < 0:
            start = 0

    return chunks


def get_tags_from_path(filepath: str) -> List[str]:
    """Generates tags based on the file path heuristics."""
    tags = []
    path_parts = filepath.split(os.sep)
    for part in path_parts[:-1]:
        if part and part not in [".", ".."]:
            tags.append(part.lower())
    return list(set(tags))


def get_file_hash(filepath: str) -> str:
    """Computes SHA-256 hash of a file directly from disk."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            hasher.update(chunk)
    return hasher.hexdigest()


def index_directory(target_dir: str, db_conn_info: str):
    scan_start_time = int(time.time())

    state_manager = StateManager(db_conn_info=db_conn_info)
    engine_manager = EngineManager(
        db_conn_info=db_conn_info, tantivy_index_path="tantivy_index"
    )

    print(f"Starting index of {target_dir} at {scan_start_time}")

    fast_path_count = 0
    slow_path_new_count = 0
    slow_path_duplicate_count = 0
    failed_parse_count = 0
    total_new_chunks = 0

    fast_path_paths = []

    # Phase 1: Meta-Scan (using os.walk as stand-in for JuiceFS dump)
    for root, _, files in os.walk(target_dir):
        for filename in files:
            filepath = os.path.join(root, filename)
            abs_filepath = os.path.abspath(filepath)

            try:
                stat = os.stat(abs_filepath)
                mtime = int(stat.st_mtime)
            except OSError:
                continue  # File might have been deleted since os.walk

            db_state = state_manager.get_file_state(abs_filepath)

            if db_state and db_state["mtime"] == mtime:
                # Branch A: The Fast Path (File Unchanged)
                fast_path_paths.append(abs_filepath)
                fast_path_count += 1

                # Batch update to save Postgres transactions
                if len(fast_path_paths) >= 1000:
                    state_manager.update_last_seen(fast_path_paths, scan_start_time)
                    fast_path_paths.clear()
            else:
                # Branch B: The Slow Path (New or Modified File)
                file_hash = get_file_hash(abs_filepath)

                # Check if hash already exists in Postgres (via StateManager's index)
                existing_paths = state_manager.get_paths_by_hash(file_hash)

                if existing_paths:
                    # Duplicate/Copied file -> Do nothing to Vectors
                    state_manager.upsert_file_state(
                        abs_filepath, file_hash, mtime, scan_start_time
                    )
                    slow_path_duplicate_count += 1
                else:
                    # New or Modified content -> Need to parse, chunk, and embed
                    parse_result = parse_file(abs_filepath)
                    if parse_result is None or not parse_result["text"].strip():
                        failed_parse_count += 1
                        continue

                    tags = get_tags_from_path(abs_filepath)

                    chunks = chunk_text(
                        text=parse_result["text"],
                        file_hash=file_hash,
                        tags=tags,
                        max_chars=1000,
                        overlap=100,
                    )

                    if chunks:
                        # Insert full text into Tantivy FTS index
                        engine_manager.insert_full_text(
                            [
                                {
                                    "file_hash": file_hash,
                                    "text": parse_result["text"],
                                    "tags": tags,
                                }
                            ]
                        )

                        # Generate embeddings for each chunk
                        for c in chunks:
                            c["vector"] = generate_placeholder_embedding(c["text"])

                        # Insert new chunks into PostgreSQL pgvector table
                        engine_manager.insert_vector(chunks)
                        total_new_chunks += len(chunks)

                    # Update Postgres state tracking
                    state_manager.upsert_file_state(
                        abs_filepath, file_hash, mtime, scan_start_time
                    )
                    slow_path_new_count += 1

    # Flush remaining fast path updates
    if fast_path_paths:
        state_manager.update_last_seen(fast_path_paths, scan_start_time)

    print(f"\nPhase 1 (Meta-Scan) Complete.")
    print(f"  Fast Path (Unchanged): {fast_path_count}")
    print(f"  Slow Path (New/Mod): {slow_path_new_count}")
    print(f"  Slow Path (Duplicate): {slow_path_duplicate_count}")
    print(f"  Failed/Ignored Files: {failed_parse_count}")

    # Phase 2: Cleanup (Handling Deletions & Moves)
    print("\nPhase 2: Cleanup...")
    deleted_hash_count = 0
    for batch in state_manager.iter_orphaned_hashes(scan_start_time):
        engine_manager.delete_by_hashes(batch)
        deleted_hash_count += len(batch)

    if deleted_hash_count > 0:
        print(
            f"  Deleted {deleted_hash_count} orphaned document hashes from Tantivy & Postgres."
        )

    # Prune ghost paths from Postgres state
    state_manager.remove_ghost_paths(scan_start_time)
    print("  Removed ghost paths from Postgres State.")

    # Build or update the ivfflat index if new data was added.
    # pgvector recommends building ivfflat only after some data is present.
    if total_new_chunks > 0:
        print("\nPhase 3: Optimizing Vector Index...")
        engine_manager.build_vector_index()
        print("  Vector index built/updated.")

    print("\nIndexing run complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Local File Vector Search Indexer (v2 - Postgres/Tantivy)"
    )
    parser.add_argument("directory", type=str, help="Directory to index")
    parser.add_argument(
        "--db",
        type=str,
        default="dbname=postgres user=postgres",
        help="PostgreSQL connection string",
    )
    args = parser.parse_args()

    index_directory(args.directory, args.db)
