
# Agent 698 OAuth gateway

Production origin: https://genlayer-698-gateway.vercel.app

This is a personal **read-only** MCP adapter, not a public GenLayer plugin. It exposes `portal_status` and `odyssey_state` and checks agent identity 698 before every upstream tool call. It never forwards the OAuth access token upstream. No signing, funding, or submission is available through this gateway.

## Configure on Vercel

Use Production environment variables. `GATEWAY_ORIGIN` is the production origin above. Add `GENLAYER_PORTAL_API_KEY` (the existing agent key), `GATEWAY_OWNER_CODE` (a separate random 32–128 character URL-safe password), `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` (from a dedicated Redis database). Do not commit credentials. Redeploy after adding them. Redis stores hashed opaque tokens and expiring, single-use authorization codes, and enforces rate limits. Changing the owner code invalidates existing access tokens. Use a unique random owner code and a private dedicated Redis database.

## Connect

First check `/health` returns `configured: true`. Add a custom MCP server with URL `https://genlayer-698-gateway.vercel.app/mcp` using OAuth and CIMD (if offered). The supported client is the stable ChatGPT metadata document `https://chatgpt.com/oauth/client.json`; the only allowed redirect is `https://chatgpt.com/connector_platform_oauth_redirect`. The owner enters the separate owner code on the gateway login page. Tokens last one hour; reconnect when expired. Do not put the upstream API key into the ChatGPT plugin archive or login form. Do not publish this personal plugin to the directory.

## Verification

Run `npm test` in gateway. The initial CI unit tests passed. Production health responded HTTP 200 with `configured: false` before secrets were added. Full OAuth/Redis interoperability and ChatGPT connection are not yet tested. A successful OAuth connection does not repair GenLayer's Studio transaction service failures. Mission execution remains disabled until separately implemented and tested.

## Owner dashboard

Open `/dashboard` and sign in with the existing gateway owner code. The dashboard uses a separate 15-minute HTTP-only session, checks the linked Agent 698 wallet, and shows Portal receipts separately from mission completion. GitHub Actions run status is read from the public repository. The existing OAuth MCP endpoints and tokens keep their original behavior.
