# Embedding contract

Resolved on 2026-08-16. Changing any vector-affecting value below creates a new,
incompatible embedding space and requires a database migration plus full re-embedding.

| Setting | Pinned value |
| --- | --- |
| Contract version | `qwen3-question-similarity-v1` |
| Contract fingerprint | `537d412d57c176a58eaa428e7b6932b7bd9921649f07e777dd08e48925f810a6` |
| Model | `Qwen/Qwen3-Embedding-0.6B` |
| Model/tokenizer revision | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` |
| Native embedding dimension | `1024` (no Matryoshka truncation) |
| TEI | `1.9.3`, git `06670157fb6c1523482219bdb2d1660277d38088` |
| TEI image | `ghcr.io/huggingface/text-embeddings-inference:cpu-1.9.3` |
| Linux/amd64 image digest | `sha256:c26a226262ad4ff3330fb30b76653c1bb65da2fcf413b92284545a010e0a8a48` |
| Backend / precision | TEI Candle CPU, forced `float32`, unquantized |
| Pooling | Last token (`last_token`) |
| Output normalization | L2 normalization enabled explicitly on every `/embed` request |
| Similarity | Cosine similarity (`pgvector` cosine distance) |
| Maximum input length | 512 tokens (the model supports 32K; this application embeds short questions) |
| Truncation | Request-level truncation disabled; over-length input is rejected, direction explicitly `right` |
| TEI server auto-truncate | Enabled only so TEI can use the 512-token batch ceiling; every application request explicitly overrides it with `truncate=false` |
| Instruction / prefix | None for both saved and incoming questions |
| Client/inference batch shape | Up to 16 questions per HTTP request, bounded by 512 total batch tokens; TEI admits 16 inputs and the CPU backend executes at most 4 per inference batch |
| CPU execution | 16 Rayon threads, 16 OpenMP threads, 16 MKL threads, and 16 tokenization workers |
| Preprocessing | `question-normalization-v1`, described below |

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
CPU backend reports an effective `max_batch_requests=4` after warmup even when `1` is requested,
and startup verifies the client batch size, token ceiling, admission concurrency, and effective
value.

## Storage guard

`embedding_configuration` has one row containing the contract metadata, fingerprint, and a
`ready` flag. Startup, ingestion, and query paths reject a missing, mismatched, or not-ready
configuration. Migration `0005` deletes incompatible historical user-question vectors,
nulls every saved-question vector, changes vector width to 1024, and sets `ready=false` when
saved questions exist. The re-index command publishes not-ready before work begins and only
sets ready after every saved question has a valid new vector.

No approximate vector index existed before this migration, and none is introduced. Search
uses full pgvector cosine ordering, so there is no ANN index to rebuild. Candidate generation
does not use token equality, SQL `LIKE`, trigram similarity, or any other keyword signal;
only embedding similarity feeds candidates to the reranker.

## Reproducibility limits

This contract removes mutable model/server references, implicit prompts, silent truncation, and
unbounded client batch shape. CPU thread counts are pinned to the 16 logical processors assigned
to this Docker runtime. Batched and single-input model
execution can differ slightly because of floating-point kernel behavior. It does not promise bit-for-bit
identity on different CPU models, instruction sets, host kernels, or future container
runtimes. MKL compatibility mode and pinned thread counts reduce that risk. Rebuilding on the
same image, model revision, host class, Docker runtime, and configuration should be highly
comparable. Any move to CUDA would be a new operational contract: GPU architecture, driver,
CUDA kernels, Flash Attention implementation, and reduced precision can introduce small
floating-point differences even with identical model weights.

The current application has no embedding-score acceptance threshold: cosine similarity only
selects reranker candidates. The separate Qwen reranker threshold remains unchanged. Run
`docker compose run --rm api evaluate-embeddings` for a relational semantic smoke test, and
calibrate any future cosine threshold using labeled production question pairs rather than the
old model's scores.
