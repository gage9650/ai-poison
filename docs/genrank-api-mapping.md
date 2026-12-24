# GenRank API mapping for AI POISON

Status: integration design based on GenRank API v2.13.1 (checked 2026-12-24).
Base URL: https://www.genrank.com/api/v2
Attribution required in the product: `Source: GenRank.com`.

## Important semantic boundary

The existing AI POISON snapshot shape contains `ai_rankings[].ai_service`, `brand`, `rank`, and `score`. GenRank's category ranking endpoint is an aggregate category ranking, not a per-AI-surface ranking. Do not copy its `rank` or `score` into per-model game fields and label them as model-specific results.

For per-surface measurements, use the category matrix endpoint. Its `surfaces` array identifies the AI surfaces and its `rows[].cells` contains `model_id`, `trials`, and `mentions` for each entity. A derived inclusion rate may be calculated as `mentions / trials` when trials > 0. If AI POISON uses that rate to rank brands within each surface, label it explicitly as an AI POISON-derived metric, not a GenRank score or official per-model rank. Preserve raw counts and model_id so the calculation is auditable.

## Endpoint plan

### 1. Resolve the category

- `GET /categories?language=ko&q=<category text>`
- Select a category only by an exact/explicitly configured key; do not silently choose the first fuzzy match.
- If there are multiple plausible matches, stop and request human configuration rather than guessing.

### 2. Fetch per-surface brand measurements

- `GET /categories/{key}/matrix?language=ko&limit=50`
- Use `surfaces[].name` as the display name and `surfaces[].model_id` as the stable identifier.
- Join each `rows[]` entity with its `cells[]` by `model_id`.
- Derived rate: `mentions / trials`; when trials is zero, the rate is null and must not be ranked as zero.
- Keep aggregate category rankings from `/categories/{key}/rankings` as a separate metric if needed.

### 3. Fetch citation/source measurements

- `GET /categories/{key}/citations?language=ko&limit=20&urls=0`
- The API source taxonomy is `portal | social | community | directory | shopping | media | reference | public | other`.
- The current AI POISON snapshot schema only accepts `뉴스 | 커뮤니티 | 리뷰 | 블로그`. There is no lossless mapping between these taxonomies.
- Until the snapshot schema is deliberately revised, only map `community` to `커뮤니티` and `media` to `뉴스` if the game semantics explicitly accept those approximations. Do not relabel portal, directory, shopping, reference, public, or other as blog/review. Preserve unrepresentable source types in raw provenance or report them as omitted; never fabricate a type.

## Request accounting and transport

- Every API request must include `Authorization: Bearer $GENRANK_API_KEY` and the required `language=ko` parameter.
- Never expose the key in browser code, logs, fixtures, committed files, or error messages.
- The per-minute limit counts HTTP requests. The daily and monthly quotas normally count requests; `GET /questions/results` counts each returned question as one daily/monthly unit.
- AI POISON's quota manager should reserve one request and one quota unit for ordinary endpoints such as `/matrix` and `/citations`. For `/questions/results`, reserve one HTTP request and the requested number of question units.
- Honor `Retry-After` on 429 and 503. Do not immediately retry a 429; refused requests still count toward the minute window.
- Persist and send `ETag` using `If-None-Match`; handle 304 by reusing the cached body.
- Respect `Cache-Control`, `X-GenRank-Stale`, and the 5-minute server cache. Keep the raw response, fetch time, ETag, language, category key, week/window, and methodology version in cache metadata.
- The Korean index is weekly. Use `/runs?language=ko` and only treat an edition as final when its run is `completed`.

## Safe implementation sequence

1. Add deterministic parsing/mapping functions with fixture-based tests and no network access.
2. Add a bounded HTTP client (timeouts, response-size cap, one request at a time) and quota reservation.
3. Add ETag cache and 304/stale handling.
4. Validate the transformed snapshot against `schemas/snapshot.schema.json`.
5. Keep mock fallback as the default when credentials are absent or the remote API is unavailable.
6. Do not enable the live workflow until a human adds `GENRANK_API_KEY` to GitHub Actions Secrets and explicitly enables the live mode.

## References

- API reference: https://www.genrank.com/data/api
- Plain-text API reference: https://www.genrank.com/api/v2/docs.md
- Terms: https://www.genrank.com/terms?hl=en
