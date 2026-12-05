"""Knowledge base: official documents -> chunks with full-text and embeddings -> hybrid search.

    pdf.py     PDF -> clean lines with font size and weight (headers, footers, page numbers out)
    chunks.py  lines -> chunks by section, with the section path and vaccine tags
    store.py   Postgres: document versions, chunks, snapshots, one chunk by id
    search.py  hybrid search (two embedding rankings + German full text, RRF) on the active snapshot
    ingest.py  `make ingest`: the same path a new document version will take (PLAN 5A)

Public knowledge only: no patient data is ever stored here.
"""
