# Additional Sundarbans RAG dataset

Generated from the public source repository: https://github.com/SundarbansWebOps/SundarbansWeb

## Files

- `chunks_additional.jsonl` — merged, ready-to-ingest JSONL file (230 records).
- `data_crawl4ai/source_extracts/resources_courses.jsonl` — 23 course-specific Study Corner records, including descriptions, note titles/links and PYQ titles/links.
- `data_crawl4ai/source_extracts/resources_branch_catalog.jsonl` — 138 course-catalogue records across Data Science & Applications, Electronic Systems, Aeronautics and Space Technology, and Management and Data Science.
- `data_crawl4ai/source_extracts/events_archive.jsonl` — 43 events from the Git-tracked static archive, including title, wing, type, date, attendance label, description and poster URL.
- `data_crawl4ai/source_extracts/council_2023_24.jsonl` — 26 chunks covering the complete `src/data/tenure-2023.md` tenure report.

## JSONL schema

Each line is one independent record with the fields expected by `ingest.py`:

```json
{
  "chunk_id": "stable_unique_id",
  "page_id": "resources_course_or_events_archive_or_council_2023_24",
  "route": "/resources",
  "category": "academic_resources",
  "source_url": "https://sundarbans.iitmbs.org/#/resources",
  "section_index": 0,
  "text": "Retrieval-ready source text with relevant titles and URLs"
}
```

The file was validated for valid JSON on every line, required fields, non-empty text, and unique `chunk_id` values.

## Incremental ingestion

The original `chunks.jsonl` is preserved. `ingest.py` now supports selecting the input JSONL through the `CHUNKS_FILE` environment variable.

From the repository root, after installing the existing ingestion requirements and configuring `.env` with `DATABASE_URL` and `GEMINI_API_KEY`:

```bash
CHUNKS_FILE=chunks_additional.jsonl python ingest.py
```

This will embed and upsert only these additional records into the existing `sundarbans_chunks` table. Existing records are not deleted. The configured Gemini model and embedding dimension remain controlled by the existing environment variables.

## Coverage and limitations

- Resources: the full Git-tracked branch catalogue plus all 23 course JSON files present in `src/data/study/courses/`. The catalogue contains courses for all four programmes; detailed notes/PYQ link records are only present for the 23 Study Corner course JSON files in the source repository.
- Events: the 43-event static snapshot in `src/data/events.data.js`. The live site also loads public/live/upcoming event rows through the Supabase `list_public_events` RPC. Those runtime rows are not embedded here because the repository does not contain the live database records. Refresh those separately if the chatbot must answer about newly published or upcoming events.
- Council 2023–24: all text from `src/data/tenure-2023.md`, split into retrieval-sized sections without rewriting the source wording.

No private/member-only data, admin data, or database secrets were accessed.
