# Overview

**What:** notes and Python/shell tooling to run a Hyperliquid **non-validator node** (hl-visor) with streaming output, and to measure whether its data arrives earlier than the public WebSocket feed.

**End goal:** answer "is running your own Hyperliquid node worth it?" with measured numbers (p50/p90/p99 lead and the share of blocks where the node was first, at least 5 interleaved runs per setup), and publish them in README section 7 and a write-up (MATH408 article, styled like the MATH408 paper). The comparisons:
1. Node vs the public SDK/API.
2. Default peer vs pinned peer vs public.
3. Pinned peer, batched vs streaming.

The claim that matters is the lead in the slow tail, not the typical lead. "The node beats the public API" is the starting assumption, not a finding.

**Status:** a public student project. The tooling is built and tested on synthetic data only; it has never run against a real node.
