# Embedding contract

Resolved on 2026-08-16. The database fingerprint contains only values that define the
semantic vector space. Changing one of these values requires a metadata migration and
full re-embedding.

| Setting | Pinned value |
| --- | --- |
| Semantic contract version | `qwen3-question-similarity-v1` |
| Semantic fingerprint | `65cf39f97240f34d1b48291fc60fc8f6c9f9c1aa25577fb33f2f2921ef103517` |
| Model | `Qwen/Qwen3-Embedding-0.6B` |
| Model/tokenizer revision | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` |
| Native embedding dimension | `1024` (no Matryoshka truncation) |
| Pooling | Last token (`last_token`) |
| Output normalization | L2 normalization enabled explicitly on every `/embed` request |
| Similarity | Cosine similarity (`pgvector` cosine distance) |
| Maximum input length | 512 tokens (the model supports 32K; this application embeds short questions) |
| Truncation | Request-level truncation disabled; over-length input is rejected, direction explicitly `right` |
| Instruction / prefix | None for both saved and incoming questions |
| Preprocessing | `question-normalization-v1`, described below |

## Runtime configuration

These settings are recorded in the diagnostic runtime fingerprint but are not part of database
compatibility. They can change without modifying or re-indexing stored vectors.

| Setting | Current value |
| --- | --- |
| TEI | `1.9.3`, git `06670157fb6c1523482219bdb2d1660277d38088` |
| TEI image | `ghcr.io/huggingface/text-embeddings-inference:cpu-1.9.3` |
| Backend / precision | TEI Candle CPU, `float32`, unquantized |
| Client/inference batch shape | Up to 16 inputs per client request; CPU backend executes at most 4 per inference batch |
| Request admission | 16 logical inputs |
| CPU execution | 16 Rayon, OpenMP, and MKL threads; 16 tokenization workers |
| TEI server auto-truncate | Enabled; every application request explicitly sends `truncate=false` |

## Symmetric question procedure

There is one application entry point: `EmbeddingService.embed_questions`. Both ingestion
and user-query retrieval pass the original question to it. It applies the pre-existing,
now-versioned normalization procedure identically:

1. Unicode NFKC normalization.
2. Remove Arabic diacritics and tatweel.
3. Canonicalize Arabic alef/ya/waw/hamza variants.
4. Replace punctuation other than `+ # . / -` with spaces.
5. Collapse whitespace, trim, and lowercase.
6. Add no prompt or instruction.
7. Tokenize with the tokenizer files at the pinned model revision, including its EOS behavior.
8. Last-token pool and return the native 1024-dimensional, L2-normalized vector.

The model card recommends an asymmetric query instruction for passage retrieval. This
application compares short questions to short questions, so applying that instruction to
only one side would violate the intended symmetric space. No instruction is used on either
side.

The application sends lists in chunks of at most 16 inputs. TEI admits 16 concurrent logical
inputs, allowing one client batch to enter the queue without HTTP 429 responses. The CPU backend
supports at most four requests in each model inference batch, so TEI schedules a full client batch
internally. The 512-token ceiling preserves the application's per-question limit and is shared
by every inference batch. TEI v1.9.3's
CPU backend reports an effective `max_batch_requests=4` after warmup even when `1` is requested.
These values affect throughput, not database compatibility.

## Storage guard

`embedding_configuration` has one row containing contract metadata, the semantic fingerprint,
and a `ready` flag. Startup, ingestion, and query paths reject a missing, semantically mismatched,
or not-ready configuration. Runtime-only metadata is not compared by the database guard.
Migration `0005` deletes incompatible historical user-question vectors,
nulls every saved-question vector, changes vector width to 1024, and sets `ready=false` when
saved questions exist. The re-index command publishes not-ready before work begins and only
sets ready after every saved question has a valid new vector.

Migration `0009` replaces the former full-runtime fingerprint with the semantic fingerprint.
It updates metadata only: it does not delete rows, clear vectors, change `ready`, or run re-indexing.

No approximate vector index existed before this migration, and none is introduced. Search
uses full pgvector cosine ordering, so there is no ANN index to rebuild. Candidate generation
does not use token equality, SQL `LIKE`, trigram similarity, or any other keyword signal;
only embedding similarity feeds candidates to the reranker.

## Reproducibility limits

CPU/GPU backends, batch shapes, thread counts, TEI releases, and numerical precision can produce
small floating-point differences while remaining in the same semantic vector space. They are
captured by the runtime fingerprint for diagnostics and do not invalidate stored vectors. This
does not promise bit-for-bit identity across hardware or runtimes; model/revision, dimension,
pooling, normalization, instructions, and preprocessing remain strictly guarded.

The current application has no embedding-score acceptance threshold: cosine similarity only
selects reranker candidates. The separate Qwen reranker threshold remains unchanged. Run
`docker compose run --rm api evaluate-embeddings` for a relational semantic smoke test, and
calibrate any future cosine threshold using labeled production question pairs rather than the
old model's scores. The separate Qwen reranker acceptance threshold is currently `0.2`.
