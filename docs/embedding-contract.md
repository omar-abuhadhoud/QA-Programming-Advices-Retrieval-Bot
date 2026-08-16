# Embedding contract

Resolved on 2026-08-16. The database fingerprint contains only values that define the
semantic vector space. Changing one of these values requires a metadata migration and
full re-embedding.

| Setting | Pinned value |
| --- | --- |
| Semantic contract version | `qwen3-question-similarity-v1` |
| Semantic fingerprint | `444447b4facf86daef800a6b757018baaf5f206e8b3a0823fc2d0910b2c39280` |
| Model | `Qwen/Qwen3-Embedding-0.6B` |
| Model/tokenizer revision | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` |
| Native embedding dimension | `1024` (no Matryoshka truncation) |
| Pooling | Last token (`last_token`) |
| Output normalization | L2 normalization enabled explicitly on every `/embed` request |
| Similarity | Cosine similarity (`pgvector` cosine distance) |
| Instruction / prefix | None for both saved and incoming questions |
| Preprocessing | `question-normalization-v1`, described below |

## Runtime configuration

These settings are recorded in the diagnostic runtime fingerprint but are not part of database
compatibility. They can change without modifying or re-indexing stored vectors.

| Setting | Current value |
| --- | --- |
| TEI | `1.9.3`, git `06670157fb6c1523482219bdb2d1660277d38088` |
| TEI image | `ghcr.io/huggingface/text-embeddings-inference:cuda-1.9.3` pinned by digest |
| Backend / precision | NVIDIA CUDA on the RTX 3080 Laptop GPU, `float16`, unquantized, Flash Attention enabled by the CUDA image |
| GPU binary | TEI Ampere (`text-embeddings-router-80`) selected explicitly for compute capability 8.6 |
| Client/inference batch shape | Up to 128 inputs per client request; dynamic batches capped at 128 requests / 16,384 total tokens |
| Request admission | 512 logical inputs |
| Tokenization | 16 tokenizer workers feed the GPU |
| Maximum input length | 16,384 tokens; runtime policy, not stored-vector compatibility |
| Request truncation | Disabled explicitly; over-length input is rejected |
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

Ingestion sends all parsed questions through `embed_questions`, which chunks unusually large
imports at 128 inputs per HTTP request. TEI then packs work dynamically within a 16,384-token
and 128-request inference-batch ceiling. Normal retrieval sends one question immediately for low
latency; simultaneous users' independent requests share TEI's queue and are dynamically batched.
The 512-request admission limit supplies backpressure without limiting ordinary batches. These
values affect throughput, not database compatibility.

The explicit Ampere entrypoint also works around TEI 1.9.3's launcher parsing on the installed
NVIDIA 610 driver: that driver labels its capability as `CUDA UMD Version`, while the launcher
looks for `CUDA Version` and otherwise selects the wrong compatibility library. Docker still
reserves the GPU through the NVIDIA runtime, and startup logs must show `FlashQwen3 ... on Cuda`.

## Runtime and storage validation

The embedding contract is pinned in application source rather than duplicated in a frequently
updated database table. API startup verifies model ID, model revision, pooling, vector dimension,
and normalization directly against TEI and rejects any saved question with a missing vector.
Migration `0005` historically deleted incompatible user-question vectors, cleared saved vectors,
and changed vector width to 1024 for the Qwen3 migration.

Migration `0009` replaces the former full-runtime fingerprint with the semantic fingerprint.
It updates metadata only: it does not delete rows, clear vectors, change `ready`, or run re-indexing.

Migration `0010` narrows that semantic fingerprint to vector-space identity and records the CUDA
runtime metadata. It also leaves every saved and user-question vector and the `ready` flag untouched.

Migration `0011` drops `embedding_configuration`. It does not touch either embedding column or any
question row. Re-indexing replaces all saved vectors inside one database transaction, so readers
see the prior complete set until the replacement set commits; failures roll the transaction back.

No approximate vector index existed before this migration, and none is introduced. Search
uses full pgvector cosine ordering, so there is no ANN index to rebuild. Candidate generation
does not use token equality, SQL `LIKE`, trigram similarity, or any other keyword signal;
only embedding similarity feeds candidates to the reranker.

## Reproducibility limits

CPU/GPU backends, input limits, truncation policy, batch shapes, thread counts, TEI releases, and numerical precision can produce
small floating-point differences while remaining in the same semantic vector space. They are
captured by the runtime fingerprint for diagnostics and do not invalidate stored vectors. This
does not promise bit-for-bit identity across hardware or runtimes; model/revision, dimension,
pooling, normalization, instructions, and preprocessing remain strictly guarded.

The current application has no embedding-score acceptance threshold: cosine similarity only
selects reranker candidates. The separate Qwen reranker threshold remains unchanged. Run
`docker compose run --rm api evaluate-embeddings` for a relational semantic smoke test, and
calibrate any future cosine threshold using labeled production question pairs rather than the
old model's scores. The separate Qwen reranker acceptance threshold is currently `0.2`.
