import argparse
import os
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from api.agent_core import embed_texts, embedding_config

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

    repo_root = REPO_ROOT
    load_dotenv(repo_root / "api" / ".env")
    provider = embedding_config()
    if not provider:
        raise SystemExit("missing_siliconflow_api_key: set SILICONFLOW_API_KEY in api/.env")
    _, _, embedding_model = provider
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
        metadata={
            "hnsw:space": "cosine",
            "embedding_provider": "siliconflow",
            "embedding_model": embedding_model,
            "index_version": os.getenv("RAG_INDEX_VERSION", "rag_v2"),
        },
    )

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, str | int]] = []
    inserted = 0

    def flush() -> None:
        nonlocal inserted
        if not ids:
            return
        batch_embeddings = embed_texts(list(documents))
        collection.upsert(
            ids=list(ids),
            documents=list(documents),
            embeddings=batch_embeddings,
            metadatas=list(metadatas),
        )
        inserted += len(ids)
        ids.clear()
        documents.clear()
        metadatas.clear()

    for row in chunks:
        content = str(row["content"])
        ids.append(f"chunk-{int(row['chunk_id'])}")
        documents.append(content)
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
