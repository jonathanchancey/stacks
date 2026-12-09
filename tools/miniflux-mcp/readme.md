# miniflux mcp

use the local stdio server to search stored miniflux entries or read recent
posts for a digest. it returns article links and plain-text excerpts from the
feed. the server only makes authenticated get requests to the miniflux api.

## set up

1. build the server with go 1.25 or later. run this from the repository root.

   ```sh
   go -C tools/miniflux-mcp build -mod=readonly -o /absolute/path/to/miniflux-mcp .
   ```

2. create a key in miniflux under **settings** > **api keys**. for an agent or
   a shared reader, use a dedicated non-admin account subscribed to the feeds
   that reader should see. miniflux api keys carry the account's permissions.
3. configure your mcp client to launch the binary by absolute path over stdio
   with these environment variables.

   | variable | value |
   | --- | --- |
   | `MINIFLUX_URL` | the https base url of miniflux, without `/v1` |
   | `MINIFLUX_API_KEY` | the api key, supplied from your client or local secret store |

   the host running your mcp client needs access to the internal miniflux
   gateway. keep the key out of repository configuration. to rotate it, update
   the client's secret, restart the server process, and revoke the old key.

## query entries

- call `list_entries` without arguments for the newest entries. add `search`
  for a topic or a quoted phrase.
- use `list_feeds` and `list_categories` to look up ids for `feed_id` and
  `category_id` filters.
- for a digest over a specific period, pass exclusive `published_after` and
  `published_before` bounds as whole-second rfc3339 timestamps. for example,
  use `2026-12-01T00:00:00Z` for the start of december in utc.
- each page returns 10 items by default. set `limit` from 1 to 25 and use
  `next_offset` as the next call's `offset` with the same filters.
- if `truncated` is true, matches remain beyond the maximum page offset of
  10,000. narrow the date range, feed, or category and query again.
- a page can contain fewer items if the full articles exceed the api response
  limit. if one article exceeds that limit, the page reports
  `oversized_entry_id` in place of its details. use `next_offset` if present
  to continue.

run `go -C tools/miniflux-mcp test -mod=readonly ./...` to exercise the mcp
tools against a mock miniflux api.
