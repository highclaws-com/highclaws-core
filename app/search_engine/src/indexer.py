import os
import time
import argparse
import hashlib

from ext_parser import parse_file
from engine import EngineManager
from state import StateManager


def get_file_hash(filepath: str) -> str:
    hasher = hashlib.sha1()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            hasher.update(chunk)
    return hasher.hexdigest()


def index_directory(target_dir: str, db_conn_info: str):
    scan_start_time = int(time.time())
    print(f"Starting index of {target_dir} at {scan_start_time}")

    state_manager = StateManager(db_conn_info=db_conn_info)
    engine_manager = EngineManager(
        db_conn_info=db_conn_info,
        fts_url=os.environ.get("FTS_URL", "http://127.0.0.1:8080"),
    )

    print(f"\nPhase 1: Meta-Scan and Indexing ...")
    stop_dirs = ["/.git/", "/node_modules/", "/__pycache__/"]
    total_new_chunks = 0
    fast_path_paths = []
    for root, _, files in os.walk(target_dir):
        for filename in files:
            filepath = os.path.join(root, filename)
            abs_filepath = os.path.abspath(filepath)

            if parse_file(abs_filepath, dry_run=True) is None:
                continue

            skip = False
            for stop_dir in stop_dirs:
                if stop_dir in abs_filepath:
                    skip = True
                    break
            if skip:
                continue

            try:
                stat = os.stat(abs_filepath)
                mtime = int(stat.st_mtime)
            except OSError:
                continue  # File might have been deleted since os.walk

            print('[indexing]', abs_filepath, flush=True)

            db_state = state_manager.get_file_state(abs_filepath)

            if db_state and db_state["mtime"] == mtime:
                # Branch A: The Fast Path (File Unchanged)
                fast_path_paths.append(abs_filepath)

                # Batch update to save Postgres transactions
                if len(fast_path_paths) >= 1000:
                    state_manager.update_last_seen(fast_path_paths, scan_start_time)
                    fast_path_paths.clear()
            else:
                # Branch B: The Slow Path (New or Modified File)
                file_hash = get_file_hash(abs_filepath)

                # Check if hash already exists in Postgres (via StateManager's index)
                is_duplicate = bool(state_manager.get_paths_by_hash(file_hash))

                # Update Postgres state tracking
                state_manager.upsert_file_state(
                    abs_filepath, file_hash, mtime, scan_start_time
                )

                if not is_duplicate:
                    # New or Modified content -> Need to parse, chunk, and embed
                    parse_result = parse_file(abs_filepath)
                    if parse_result is None or not parse_result["text"].strip():
                        continue

                    tags = [f"ext_{parse_result['ext']}"]

                    # Insert full text into Tantivy FTS index
                    full_text = f"file name: {parse_result['filename']}\n\n{parse_result['text']}"
                    engine_manager.insert_full_text(
                        [
                            {
                                "file_hash": file_hash,
                                "text": full_text,
                                "tags": tags,
                            }
                        ]
                    )

                    # Insert semantic text into PG vector index
                    total_new_chunks += engine_manager.insert_semantic_text(
                        [
                            {
                                "file_hash": file_hash,
                                "text": parse_result["text"],
                                "tags": tags,
                            }
                        ]
                    )

    # Flush remaining fast path updates
    if fast_path_paths:
        state_manager.update_last_seen(fast_path_paths, scan_start_time)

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

    if total_new_chunks > 0:
        print("\nPhase 3: Optimizing Vector Index...")
        engine_manager.build_vector_index()

    print("\nIndexing run complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Local File Vector Search Indexer (v2 - Postgres/Tantivy)"
    )
    parser.add_argument("directory", type=str, nargs="?", help="Directory to index")
    parser.add_argument(
        "--db",
        type=str,
        default="dbname=postgres user=postgres",
        help="PostgreSQL connection string",
    )
    parser.add_argument(
        "--test-embed",
        type=str,
        help="Test embedding with a given text",
    )
    args = parser.parse_args()

    if args.directory:
        index_directory(args.directory, args.db)
    elif args.test_embed:
        vector = EngineManager.embedding(args.test_embed)
        print(f"Vector (first 10): {vector[:10]}...")
        print(f"Vector length: {len(vector)}")
    else:
        parser.print_help()
