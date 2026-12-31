# GenRank API mapping for AI POISON

Status: integration design checked against GenRank API v2.13.1 on 2026-12-25.
Latest public Korean edition observed: 2026-12-20; methodology v7.2.
Base URL: https://www.genrank.com/api/v2
Attribution required in the product: `Source: GenRank.com`.

## Important semantic boundary

The existing AI POISON snapshot shape contains `ai_rankings[].ai_service`, `brand`, `rank`, and `score`. GenRank's category ranking endpoint is an aggregate category ranking, not a per-AI-surface ranking. Do not copy its `rank` or `score` into per-model game fields and label them as model-specific results.

For per-surface measurements, use the category matrix endpoint. Its `surfaces[]` identifies AI surfaces and `rows[].cells[]` contains `model_id`, `trials`, and `mentions` for each entity. A derived inclusion rate may be calculated as `mentions / trials` when trials > 0. If AI POISON uses that rate to rank brands within each surface, label it explicitly as an AI POISON-derived metric, not a GenRank score or official per-model rank. Preserve raw counts and model_id so the calculation is auditable. The API publishes counts, not derived shares.

## Endpoint plan

### 1. Resolve the category

- `GET /categories?language=ko&q=<category text>`
- Select a category only by an exact/explicitly configured key; do not silently choose the first fuzzy match.
- If there are multiple plausible matches, stop and request human configuration rather than guessing.

### 2. Fetch per-surface brand measurements

- `GET /categories/{key}/matrix?language=ko&limit=50`
- Use `surfaces[].name` as the display name and `surfaces[].model_id` as the stable identifier.
- Join each `rows[]` entity with its `cells[]` by `model_id`; cells are in surfaces order but should still be joined by id.
- Derived rate: `mentions / trials`; when trials is zero, the rate is null and must not be ranked as zero.
- Use a documented tie policy (competition rank, stable tie-break by entity name/id).
- Preserve surface `role` and `weight`; do not treat observed surfaces as scored surfaces without an explicit game rule.
- Keep aggregate category rankings from `/categories/{key}/rankings` as a separate metric if needed.

### 3. Fetch citation/source measurements

- `GET /categories/{key}/citations?language=ko&limit=20&urls=0`
- Response includes per-surface `answers[]`, all nine `types[]`, and `domains[]`; each source type uses `portal | social | community | directory | shopping | media | reference | public | other`.
- The current AI POISON snapshot schema only accepts `뉴스 | 커뮤니티 | 리뷰 | 블로그`. There is no lossless mapping between these taxonomies.
- Do not relabel portal, directory, shopping, reference, public, or other as blog/review. Preserve raw citation data separately or report unrepresentable types as omitted.
- Do not invent `base_trust` from citation counts. Keep the existing explicit game source/trust catalogue until the gameplay meaning of source trust is deliberately redesigned.

## Request accounting and transport

- Every API request must include `Authorization: Bearer $GENRANK_API_KEY` and the required `language=ko` parameter.
- Never expose the key in browser code, logs, fixtures, committed files, or error messages.
- The per-minute limit counts HTTP requests. Ordinary read routes consume one daily and monthly quota unit per request. `GET /questions/results` consumes one daily/monthly unit per returned question (up to 50); the minute limit still counts one HTTP request.
- For ordinary endpoints such as `/matrix` and `/citations`, reserve one request and one quota unit. For `/questions/results`, reserve one request and the number of questions expected to be returned.
- Honor `Retry-After` on 429 and 503. Do not immediately retry a 429; refused requests still count toward the minute window.
- Persist and send `ETag` using `If-None-Match`; handle 304 by reusing the cached body.
- Respect `Cache-Control`, `X-GenRank-Stale`, and the 5-minute server cache. Keep the raw response, fetch time, ETag, language, category key, week/window, and methodology version in cache metadata.
- The Korean index is weekly. Use `/runs?language=ko` and only treat an edition as final when its run is `completed`.
- The official headers `X-RateLimit-Remaining`, `X-Quota-Remaining`, and `X-Quota-Month-Remaining` should be treated as authoritative telemetry; local quota accounting is a conservative guard, not the provider's source of truth.

## Safe implementation sequence

1. Use deterministic parsing/mapping functions with fixture-based tests and no network access.
2. Add a bounded HTTP client (timeouts, response-size cap, one request at a time) and quota reservation.
3. Add ETag cache and 304/stale handling.
4. Validate the transformed snapshot against `schemas/snapshot.schema.json`.
5. Keep mock fallback as the default when credentials are absent or the remote API is unavailable.
6. Do not enable the live workflow until a human adds `GENRANK_API_KEY` to GitHub Actions Secrets and explicitly enables the live mode.

## References

- API reference: https://www.genrank.com/data/api
- Plain-text API reference: https://www.genrank.com/api/v2/docs.md
- Data & API overview: https://www.genrank.com/data?hl=ko
- Terms: https://www.genrank.com/terms?hl=en

## Implemented transport module (2026-12-26)

- `tools/genrank_client.py` provides a standard-library GET client; no third-party HTTP dependency is required.
- Credentials are injected at runtime. The module does not read or print a committed key.
- Every outbound attempt reserves one HTTP request and one daily/monthly quota unit before network I/O. This is correct for category/matrix/citation reads. If a future integration calls `/questions/results`, reserve one HTTP request and the expected number of returned questions instead.
- The client sends `If-None-Match` from its local cache and reuses the cached JSON on 304.
- Response size and network timeout are bounded. A single retry is permitted only for 429/503 when `Retry-After` is present; the delay is capped at 10 seconds. Each retry reserves another request because it is another HTTP request.
- The transport module is not yet wired into `agents/harvester.py`. Harvester still uses its existing mock snapshot path. Live mode must remain disabled until category/question configuration, a human-provided GitHub Actions secret, and end-to-end schema validation are in place.
- The local quota ledger's thread lock is process-local. Before enabling concurrent workflows that share a ledger, use a cross-process lock or a single serialized workflow/concurrency group; GitHub Actions concurrency on a workflow alone does not coordinate separate workflows unless they share the same group.
