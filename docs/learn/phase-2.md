# Phase 2: Knowledge base and hybrid retrieval

## What we built and why

A language model alone can make things up and cannot say where an answer comes from. So the
interviewer will work from our own notes and questions. This phase built that library and the search
that finds the right passage for any question: ten notes, 80 questions, a script that loads them, and
a retrieval pipeline in which each stage can be switched off and measured.

## Key concepts

- **RAG (retrieval-augmented generation):** search first, then give the found text to the model and
  let it answer from that text with citations.
- **Chunk:** the unit we search, here one `##` section. Too large: the vector is an average of several
  topics. Too small: the answer is cut apart. The title is added so that a chunk makes sense alone.
- **Embedding:** a list of 1,536 numbers for the meaning of a text. Similar meaning, similar
  direction. Good at paraphrases, weak at rare exact terms such as "epoll".
- **BM25:** classic word search. A word counts more if it is rare in all documents (IDF), and repeating
  it helps less each time. Good at exact terms, blind to paraphrases.
- **RRF (reciprocal rank fusion):** merges two rankings by position: each list gives a document about
  1 / (constant + rank). It ignores the scores, because a cosine of 0.6 and a BM25 score of 11 cannot
  be added in a meaningful way.
- **Cross-encoder (reranker):** reads query and passage together and judges how well they fit. More
  precise than comparing two separate vectors, but one model call per passage. So: a cheap search for
  30 candidates, the expensive model only for those.
- **MMR (maximal marginal relevance):** picks results one by one and subtracts points for similarity
  to what is already chosen. Five passages that say the same are worth little more than one.
- **Alias:** a second name for a collection. We build the new index beside the old one and move the
  alias in one step, so nobody ever searches a half-built index.
- **Content hash:** a fingerprint of the text. Same hash, nothing to embed, nothing to pay.
- **Deterministic ids (UUID v5):** calculated from the file and heading or the question key, so the
  same item has the same id in Postgres, in Qdrant and on every computer.
- **Recall@5 and MRR:** how many of the right passages are in the top five, and how high the first
  right one stands (1 for first place, 1/2 for second).

## Files to read, in order

1. `server/knowledge/notes/dbms.md`, then two or three entries of `questions.json`
2. `server/scripts/ingest.py`, starting with the function `ingest`
3. `server/app/services/vectorstore.py`: first `build` and `switch`, then `search`
4. `server/app/services/retriever.py`: `_search` from top to bottom, then `mmr`
5. `server/tests/test_retriever.py`, then `test_ingest.py`
6. `docs/architecture.md`, the two sections on search and ingest

## Rejected alternatives

- **pgvector:** decision 1.
- **LangChain or LlamaIndex for retrieval:** the pipeline is about 100 lines. With our own code, each
  step can be explained, tested and switched off.
- **Splitting by a fixed number of characters:** cuts sentences and ideas apart. Our notes have
  headings, and a section that is too long is an error for the author to fix.
- **Adding weighted scores instead of RRF:** needs weights that must be tuned again for each model.
- **Committing Postgres before building the index:** decision 15.
- **The reranker on the free host:** measured and rejected, decision 17.

## Interview questions

1. **Why hybrid search?** Embeddings find "customers who never ordered" in a passage on left joins.
   BM25 finds "DENSE_RANK". Each misses what the other finds.
2. **Why RRF and not a weighted sum?** The two scores have different, unstable ranges. Ranks are
   comparable without any tuning.
3. **Why not rerank everything?** The cross-encoder needs one model call per passage. With 30 it
   already took 1.6 seconds on four CPUs.
4. **How did you make the reranker faster?** By measuring. The default batch of 64 pads every text to
   the longest one, and the default number of threads is that of the host, not of the container. One
   pair at a time with four threads took 1.6 instead of 9.5 seconds and half the memory.
5. **What if Qdrant loses all data?** The text is in Postgres. `--rebuild` creates the index again, and
   a normal ingest notices the loss as well.
6. **How do you update the index without downtime?** New collection, check the number of points, move
   the alias atomically, delete the old collection.
7. **How is the cache invalidated?** Not by deleting. The version of the knowledge base is part of the
   key, so after an ingest old entries are never asked for again and expire.
8. **Why filter inside the search and not afterwards?** Filtering the top 30 afterwards could leave
   two results or none, although good ones exist further down.
9. **What happens if someone changes the embedding model?** Each point stores its model. The search
   refuses to mix them, and the next ingest embeds everything again.
10. **How do you know that the search is good?** 50 queries with known right passages, worded
    differently from the notes. Phase 8 runs each combination of stages on them. The weakness: we wrote
    both the notes and the queries, and 50 is a small number.

## Exercise

In `retriever.py`, set `MMR_LAMBDA` to 1.0 and run `uv run pytest -k mmr`. Explain which test fails and
why. Then set it to 0.0 and predict the order of the results before you run the tests. Put it back.
