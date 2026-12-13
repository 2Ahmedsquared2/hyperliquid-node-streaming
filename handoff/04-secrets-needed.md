# Secrets needed

**The code reads no environment variables and needs no secrets** (see `.env.example`). The public WebSocket and the hl-visor download are unauthenticated.

Configuration (not secrets): `HL_HOME` (default `~/hl`), `HL_DATA` (default `~/hl/data`), `KEEP_HOURS` (prune, default 6).

For the work around the repo:
| Name | For | Where Ahmed gets or rotates it |
|---|---|---|
| GitHub access (`gh auth login` / `GH_TOKEN`) | Opening and merging PRs | github.com -> Settings -> Developer settings -> Personal access tokens |
| AWS credentials (later, for live runs only) | Running the node box | Owned by the AWS Reason/Ahmed; AWS console -> IAM. **Not needed overnight.** |

Never put wallet keys here; this project needs none.
