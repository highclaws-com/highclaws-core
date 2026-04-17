import os
import time
import argparse
import hashlib
import threading

from ext_parser import parse_file
from engine import EngineManager
from state import StateManager


class IndexingStatus:
    def __init__(self):
        self.lock = threading.Lock()
        self.fast_buffer = []
        self.slow_buffer = []

    def update(self, fast_buffer, slow_buffer):
        with self.lock:
            # Store at most last 100 items for visibility
            self.fast_buffer = list(fast_buffer[-100:])
            self.slow_buffer = list(slow_buffer[-100:])

    def clear(self):
        with self.lock:
            self.fast_buffer = []
            self.slow_buffer = []

    def get_status(self):
        with self.lock:
            return {
                "fast_buffer": self.fast_buffer,
                "slow_buffer": self.slow_buffer
            }

indexing_status = IndexingStatus()


def get_search_subject_hash(meta_data: str, filepath: str) -> str:
    hasher = hashlib.sha1()
    hasher.update(meta_data.encode("utf-8"))
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            hasher.update(chunk)
    return hasher.hexdigest()


def meta_scan(state_manager, abs_filepath, scan_start_time):
    parse_result = parse_file(abs_filepath, dry_run=True)
    if parse_result is None:
        return False

    try:
        stat = os.stat(abs_filepath)
        mtime = int(stat.st_mtime)
    except OSError:
        # File might have been deleted since os.walk
        return False

    state = state_manager.get_file_state(abs_filepath)
    if state and state["mtime"] == mtime:
        return None

    parse_result = parse_file(abs_filepath)
    if parse_result is None or parse_result["text"] is None:
        return False

    # Lookup up-to-date tags from state DB and potentially update the indexed tags
    path_tags = state_manager.get_path_tags(abs_filepath)
    auto_tags = [
        f"[filename:{parse_result['filename']}]",
        f"[ext:{parse_result['ext']}]",
    ]
    tags = list(set(path_tags + auto_tags))
    tags.sort()  # Ensure consistent ordering for hash stability
    tags_line = "".join(tags)

    hash = get_search_subject_hash(tags_line, abs_filepath)
    fulltext = parse_result["text"].strip()

    # Check if hash already exists in Postgres (via StateManager's index)
    is_duplicate = bool(state_manager.get_paths_by_hash(hash))

    # Update Postgres state tracking
    state_manager.upsert_file_state(abs_filepath, hash, mtime, scan_start_time)

    if not is_duplicate:
        return (
            {  # for fulltext search
                "hash": hash,
                "text": tags_line + "\n\n" + fulltext,
                "tags": tags,
            },
            {  # for vector search
                "hash": hash,
                "text": fulltext,
                "tags": tags,
            },
        )


def index_directory(
    target_dir: str,
    db_conn_info: str,
    fast_buffer_update_cycles: int = 1000,
    slow_buffer_update_cycles: int = 1000,
    stop_dirs=["/.git/", "/node_modules/", "/__pycache__/"],
):
    scan_start_time = int(time.time())
    print(f"Starting index of {target_dir} at {scan_start_time}")

    state_manager = StateManager(db_conn_info=db_conn_info)
    engine_manager = EngineManager(
        db_conn_info=db_conn_info,
        fts_url=os.environ.get("FTS_URL", "http://127.0.0.1:8080"),
    )

    print(f"\nPhase 1: Meta-Scan and Indexing ...")
    new_files = 0
    fast_buffer, slow_buffer = [], []
    slow_buffer_paths = []
    
    indexing_status.clear()

    for root, _, files in os.walk(target_dir):
        for filename in files:
            filepath = os.path.join(root, filename)
            abs_filepath = os.path.abspath(filepath)

            in_stop_dir = False
            for stop_dir in stop_dirs:
                if stop_dir in abs_filepath:
                    in_stop_dir = True
                    break
            if in_stop_dir:
                continue

            to_be_indexed = meta_scan(state_manager, abs_filepath, scan_start_time)
            if to_be_indexed is False:
                continue
            elif to_be_indexed is None:
                fast_buffer.append(abs_filepath)
                indexing_status.update(fast_buffer, slow_buffer_paths)
                if len(fast_buffer) >= fast_buffer_update_cycles:
                    state_manager.update_last_seen(fast_buffer, scan_start_time)
                    fast_buffer.clear()
                    indexing_status.update(fast_buffer, slow_buffer_paths)
            else:
                print("[added to index queue]", abs_filepath, flush=True)
                slow_buffer.append(to_be_indexed)
                slow_buffer_paths.append(abs_filepath)
                indexing_status.update(fast_buffer, slow_buffer_paths)
                if len(slow_buffer) >= slow_buffer_update_cycles:
                    engine_manager.insert_keywords_docs(
                        list(map(lambda x: x[0], slow_buffer))
                    )
                    engine_manager.insert_semantic_docs(
                        list(map(lambda x: x[1], slow_buffer))
                    )
                    new_files += len(slow_buffer)
                    slow_buffer.clear()
                    slow_buffer_paths.clear()
                    indexing_status.update(fast_buffer, slow_buffer_paths)

    # Flush remaining updates
    if fast_buffer:
        state_manager.update_last_seen(fast_buffer, scan_start_time)
        fast_buffer.clear()
    if slow_buffer:
        engine_manager.insert_keywords_docs(list(map(lambda x: x[0], slow_buffer)))
        engine_manager.insert_semantic_docs(list(map(lambda x: x[1], slow_buffer)))
        new_files += len(slow_buffer)
        slow_buffer.clear()
        slow_buffer_paths.clear()
    
    indexing_status.clear()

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

    if new_files > 0:
        print("\nPhase 3: Optimizing Vector Index...")
        engine_manager.build_vector_index()

    print(f"\nTotal {new_files} new indexed files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local File Indexer")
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
