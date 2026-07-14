import argparse
import hashlib
import math
import sqlite3
from pathlib import Path


def hash_embedding(text: str, dimensions: int = 384) -> list[float]:
    vector = [0.0] * dimensions
    normalized = text.lower()
    tokens = [token for token in normalized.replace("\n", " ").split(" ") if token]
    if not tokens:
        tokens = [normalized[:128] or "empty"]

    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8", errors="ignore"), digest_size=16).digest()
        bucket = int.from_bytes(digest[:4], "big") % dimensions
        sign = -1.0 if digest[4] % 2 else 1.0
        vector[bucket] += sign

    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def load_chunks(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        """
        SELECT
          resume_chunks.id AS chunk_id,
          resume_chunks.resume_id AS resume_id,
          resume_chunks.chunk_index AS chunk_index,
          resume_chunks.content AS content,
          resumes.file_name AS file_name,
          resumes.file_path AS file_path
        FROM resume_chunks
        JOIN resumes ON resumes.id = resume_chunks.resume_id
        ORDER BY resume_chunks.id
        """
    ).fetchall()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/store/resumes.sqlite3")
    parser.add_argument("--chroma-dir", default="data/store/chroma")
    parser.add_argument("--collection", default="resume_chunks")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--batch-size", type=int, default=200)
    args = parser.parse_args()

    try:
        import chromadb
    except ImportError as error:
        raise SystemExit(
            "missing_chromadb: run `pip install -r api/requirements.txt` first"
        ) from error

    repo_root = Path(__file__).resolve().parents[2]
    db_path = (repo_root / args.db).resolve()
    chroma_dir = (repo_root / args.chroma_dir).resolve()
    chroma_dir.mkdir(parents=True, exist_ok=True)

    if not db_path.exists():
        raise SystemExit(f"db_not_found: {db_path}")

    conn = sqlite3.connect(str(db_path))
    chunks = load_chunks(conn)
    if not chunks:
        raise SystemExit("no_chunks: build SQLite resumes/chunks before Chroma")

    client = chromadb.PersistentClient(path=str(chroma_dir))
    if args.reset:
        try:
            client.delete_collection(args.collection)
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=args.collection,
        metadata={"hnsw:space": "cosine", "embedding": "local_hash_v1"},
    )

    ids: list[str] = []
    documents: list[str] = []
    embeddings: list[list[float]] = []
    metadatas: list[dict[str, str | int]] = []
    inserted = 0

    def flush() -> None:
        nonlocal inserted
        if not ids:
            return
        collection.upsert(
            ids=list(ids),
            documents=list(documents),
            embeddings=list(embeddings),
            metadatas=list(metadatas),
        )
        inserted += len(ids)
        ids.clear()
        documents.clear()
        embeddings.clear()
        metadatas.clear()

    for row in chunks:
        content = str(row["content"])
        ids.append(f"chunk-{int(row['chunk_id'])}")
        documents.append(content)
        embeddings.append(hash_embedding(content))
        metadatas.append(
            {
                "chunk_id": int(row["chunk_id"]),
                "resume_id": int(row["resume_id"]),
                "chunk_index": int(row["chunk_index"]),
                "file_name": str(row["file_name"]),
                "file_path": str(row["file_path"]),
            }
        )
        if len(ids) >= args.batch_size:
            flush()
    flush()

    print(
        f"chroma={chroma_dir} collection={args.collection} chunks={inserted} total={collection.count()}"
    )


if __name__ == "__main__":
    main()
