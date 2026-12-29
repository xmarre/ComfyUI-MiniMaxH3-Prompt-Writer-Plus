# Creative brief API

Use the Writer's ComfyUI server and the same `Comfy-User` header as the editor in multi-user mode. Keep the server behind your usual access controls. The database contains plain text. All write requests use JSON with `Content-Type: application/json`.

## Selecting a brief

1. Search with `GET /h3studio/briefs?q=studio%20portrait&sort=name&limit=10&offset=0`. All whitespace-separated terms must appear in the name or body. Matching uses literal substrings with Unicode case folding. Omit `q` to browse. Sort by `recent` (default) or `name`. The default limit is 25, maximum 100.
2. Read `items`, `total`, `offset` and `limit`. Each item has `id`, `name`, `updated_at` (UTC), `revision` and a preview of up to 120 characters. Use `GET /h3studio/briefs/{id}` for the full `creative_brief`. Select by ID because page positions can change between requests.
3. For video requests to `POST /h3studio/assemble` or `POST /h3studio/generate`, remove `creative_brief` and supply the selected ID. Keep the other request fields, including the session and reference settings. For example, given an existing inline request and a selected result in JavaScript,

   ```js
   const { creative_brief, ...settings } = request;
   const payload = { ...settings, brief_id: item.id, brief_revision: item.revision };
   ```

The optional integer `brief_revision` requires the current version to match. A stale selection returns HTTP 409. Fetch the entry again and review its contents before retrying. Omitting the revision selects the latest text when the request starts. The server resolves it once before normal validation and generation, including Continuum planning. API selection leaves open browser drafts unchanged. Music3 uses inline text.

## Managing entries

| Method and path | Request fields |
| --- | --- |
| POST /h3studio/briefs | name, creative_brief |
| POST /h3studio/briefs/{id} | name, creative_brief, revision |
| DELETE /h3studio/briefs/{id} | revision |

Create and update return ID, name, revision and timestamp. Use the existing text for a rename. Names are trimmed and unique per user, ignoring case. Names and briefs must contain non-whitespace text and fit 160 and 8,000 UTF-16 code units respectively. The server preserves spaces, line breaks and semantic markers in saved text. Updates retain the ID and increment the revision. Revisions detect conflicts and do not provide version history. Deletion is permanent.

Invalid inputs return HTTP 400, missing entries 404, and name or revision conflicts 409. Read the JSON field `error.message` for details.
