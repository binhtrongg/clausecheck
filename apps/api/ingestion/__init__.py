"""Law ingestion pipeline, one subpackage per stage:

- extract: read the official PDF into body lines and footnotes
- parse: build articles, clauses, points, references and amendment records
- check: structural and text quality checks
- chunk: retrieval chunks from the parsed articles

paths.py holds the data locations.
"""
