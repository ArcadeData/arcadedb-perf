# arcadedb-perf

Continuous performance results for [ArcadeDB](https://github.com/ArcadeData/arcadedb): the raw result files and a static
dashboard (GitHub Pages, Apache ECharts).

## What is measured

The runs are scheduled by the private infra repo on `perf-01`:

- **Weeknights** (Monday to Friday): the latest `main` commit at scale `S`.
- **Saturday**: the latest `main` commit at scale `M`, plus the LDBC graph analytics.
- **Each release**: scale `M` (giving the nightly `M` lines a release point), then scale `L`, the release benchmark.

Each run measures the same commit twice, once as the JVM image and once as the native image. Unless a workload says
otherwise, each case runs 2 warm-ups and then 5 repetitions, and a chart point is the median of the 5. See
[Scales](#scales) for what the scales mean, and [Tests](#tests) for what every chart on the dashboard measures.

| Workload | What it covers | Main metrics |
|---|---|---|
| [`ingestion`](#ingestion) | CSV bulk import, transactional insert from 1 and 8 threads | `records_per_s` |
| [`graph-oltp`](#graph-oltp) | point lookups, 1-3 hop traversals and a MATCH pattern, each in Cypher and SQL | `queries_per_s`, latency percentiles |
| [`vector`](#vector) | vector index build, k-NN search with the recall of the result | `queries_per_s`, `recall_at_10`, `build_s` |
| [`fulltext`](#fulltext) | full-text index build, BM25 searches, hybrid text + vector search | `queries_per_s`, `build_s` |
| [`facet`](#facet) | faceted counts, alone and while records are inserted | `queries_per_s`, `facet_lag_ms` |
| [`timeseries`](#timeseries) | time-series ingest (line protocol, SQL), range and aggregate queries | `points_per_s`, `queries_per_s` |
| [`hybrid-rag`](#hybrid-rag) | multi-tenant RAG retrieval: filtered vector, text and graph queries, the full pipeline | `queries_per_s`, `recall_at_100` |
| [`protocols`](#protocols) | the same operations over HTTP, gRPC, Bolt and PostgreSQL, 1 and 16 clients | `ops_per_s`, latency percentiles |
| [`mixed`](#mixed) | ingest, search, compaction, DDL, time series and vector updates at the same time | per-loop p99, `max_commit_gap_ms` |
| [`ha`](#ha) | 3-node replicated cluster: write throughput and replication lag | `records_per_s`, `lag_p95_ms` |
| [`ramp`](#ramp) | the highest request rate the server sustains under an open-loop ramp | `knee_per_s` |
| [`soak`](#soak) | a 2-hour mixed run watching heap, threads and open files for leaks | growth per hour |
| [`correctness`](#correctness) | counts and recall stay right after deletes and re-inserts | `check_s`, pass/fail |
| [`issues`](#issues) | guards for past performance issues: slow form against reference form | `factor`, `exponent` |
| [`graph-analytics`](#graph-analytics) | LDBC Graphalytics (PR, WCC, BFS, LCC, CDLP, SSSP). JVM only: Graphalytics runs embedded | `processing_s` |

Every metric carries a unit and a direction (higher or lower is better). Peak RSS and on-disk size are recorded as well.
A case that fails is kept as data: it shows as a red marker on the charts and the line is never interpolated across it.
Different machines never share a line.

The X axis is the date of the measured commit, not the day it was measured: a release benchmarked today sits at the date of
its code, between the nightlies of the commits around it. The tooltip shows both dates. Runs recorded before 2026-11-21
were dated afterwards, from the GitHub API.

## Scales

A scale is the size of the data set every workload generates before it measures. The data is synthetic and deterministic
(a fixed seed): two runs at the same scale load exactly the same records. Only runs at the same scale share a chart line,
so a workload page has one tab per scale (S, M, L, and the LDBC dataset for graph analytics); `workload.html?w=<workload>&s=<scale>`
opens a given tab.

| Scale | Used by | Typical length (both variants) |
|---|---|---|
| `XS` | the bench's own tests and quick local checks, never published | minutes |
| `S` | the weeknight nightly (Monday to Friday), and local runs | about 3.5 hours (budget: 4 hours) |
| `M` | the Saturday nightly, with the LDBC graph analytics and the 2-hour soak; each release (so the `M` lines get a release point) | about 12 hours (budget: 15 hours) |
| `L` | each release only: the release benchmark | several hours |

The weeknight `S` lines therefore have the most points. The `M` lines get one point a week plus the releases, and `L`
gets the releases only. A workload page opens on `S` unless the link names another scale. Some workloads skip a scale:
`bulk-import-csv` and `ramp` do not run at `S`, `soak` runs at `M` only, and graph analytics runs on Saturdays only.

What the original workloads load at each scale (the other workloads give their sizes in [Tests](#tests)):

| Workload | What the scale sets | `XS` | `S` | `M` | `L` |
|---|---|---:|---:|---:|---:|
| `ingestion` | rows imported (`bulk-import-csv`, not run at `S`) and inserted (`tx-insert-1t`, `tx-insert-8t`) | 10 k | 500 k | 2 M | 10 M |
| `graph-oltp` | users | 1 k | 20 k | 200 k | 1 M |
| | friendships (edges between users), plus 1 photo and 5 likes per user | 5 k | 200 k | 2 M | 10 M |
| `vector` | 128-dimension vectors, cosine similarity | 2 k | 80 k | 200 k | 1 M |
| | k=10 queries per repetition, checked against an exact brute-force answer | 50 | 1 k | 1 k | 1 k |
| `fulltext` | documents of 200 words, each with a 128-dimension embedding for `hybrid` | 2 k | 50 k | 500 k | 2 M |
| | posts of 10 tokens for the `bm25-broad-or` cases | 2 k | 100 k | 300 k | 1 M |
| | queries per repetition (`bm25-broad-or` cases; the other cases run 1 k) | 1 k | 1 k | 500 | 250 |
| `facet` | records | 10 k | 200 k | 2 M | 10 M |
| | queries per repetition | 200 | 1 k | 200 | 200 |
| `graph-analytics` | not scaled: always the LDBC Graphalytics graph `datagen-7_5-fb` (34 M edges), shown as its scale | | | | |

Fixed at every scale:

- **Queries per repetition**: 1,000 for `graph-oltp`; the scaled query counts are in the table above.

- **Vectors** are drawn like real embeddings: 64 clusters in a 16-dimension latent space projected into 128 dimensions,
  with a little noise. Queries come from the same space and run with the engine's default search settings, so the
  `vector` charts show what a user gets out of the box. A `knn-k10` case whose `recall_at_10` falls under 0.9 is
  recorded as failed, with its numbers, so a fast but wrong index never looks like an improvement.
- **The server under test**: one container per variant, limited to 16 GB of memory with an 8 GB heap, pinned to the
  P-cores (see [The machine](#the-machine)). A warm-up or repetition that runs longer than 30 minutes (150 for the soak), or a case longer than 120 minutes in all,
  is recorded as timed out.

The sizes are defined in the bench sources of the ArcadeDB repository (`bench/src/main/java/com/arcadedb/bench/workload/`,
one `*Workload` class per workload); each result file records the bench commit that produced it (`config.benchCommit`).
A change of size or of data shape keeps the same chart line, but the points before and after it are not comparable: the
tooltip of every point shows its bench commit. The vector data changed on 2026-11-20 (uniform vectors before, embedding-like
after, ArcadeData/arcadedb#12614).

## Tests

This section describes every workload and every case (test) on the dashboard. A workload page shows a short version of
these descriptions and links back here. The code is in the ArcadeDB repository, under
`bench/src/main/java/com/arcadedb/bench/workload/`.

These rules hold for every workload unless its section says otherwise:

- **The server under test** runs in a Docker container. The bench client drives it from outside: over HTTP, or over
  another wire protocol where the section says so. Nothing is measured embedded, except graph analytics.
- **Loading the data is not timed.** It is built once per server and reused while its counts match. Only bulk import,
  transactional insert and the index builds load or index inside a timed repetition.
- **Latency** (`latency_p50_ms`, `latency_p95_ms`, `latency_p99_ms`) is measured on the client for each operation,
  including reading the whole answer. The chart point is the median of the 5 per-repetition percentiles.
- **Throughput** (`*_per_s`) is usually the number of operations divided by the sum of their latencies, so it is the
  rate of one busy client. Where a section says "wall clock", it is the operations divided by the elapsed time.
- **`peak_rss_bytes`** is the highest working set of the server's container during the repetition. **`disk_bytes`** is
  the size of the database on disk once it has settled.
- **A failed case** is shown as a red marker. A case fails when the server throws, when a timeout is exceeded, or when a
  check below says so. Some checks keep the numbers of the failed repetition, so the point still has a value.

### ingestion

Loads records into the server. Each row has `id, name, age, city, score`, generated from a fixed seed. The type has no
schema and no index.

| Case | What it does |
|---|---|
| `bulk-import-csv` | Each repetition drops the type and times `IMPORT DATABASE` of a CSV file that is already in the container. Afterwards `count(*)` must equal the number of rows. It also records `total_s`, `disk_bytes` and `peak_rss_bytes`. It is not run at `S`, where an import takes under 5 seconds and the repetitions scatter too much; the older `S` points remain. |
| `tx-insert-1t` | One client inserts every row, 500 rows per `sqlscript` transaction (`BEGIN; INSERT ...; COMMIT`), one HTTP request per transaction. The latency is per 500-row transaction. |
| `tx-insert-8t` | The same, with 8 clients in parallel, each inserting its share. The throughput is wall clock. |

Rows: 500 k at `S`, 2 M at `M`, 10 M at `L`.

### graph-oltp

Short read-only graph queries on a social graph:

- `User` vertices, with an indexed `id`.
- One `Photo` per user.
- `FriendOf` edges between random users.
- 5 `Likes` per user, skewed towards a few popular photos.

Each repetition runs the same 1,000 random user ids, one query after another on one client. Every case exists in an
openCypher (`-cypher`) and an SQL (`-sql`) form, so the two query engines can be compared.

| Case | Query |
|---|---|
| `point-lookup-cypher` / `-sql` | One user by indexed id: `MATCH (u:User {id: $id}) RETURN u.id` / `SELECT id FROM User WHERE id = :id`. |
| `hop1-cypher` / `-sql` | Counts the user's distinct friends (one `FriendOf` hop). |
| `hop2-cypher` / `-sql` | Counts the distinct users two `FriendOf` hops away (friends of friends). |
| `hop3-cypher` / `-sql` | The same, three hops away. Cypher does not walk the same relationship twice in one path and SQL `out()` chains do, so at three hops the two counts can differ. |
| `pattern-like-cypher` / `-sql` | Counts the friends who liked a photo the user also liked. The pattern has 4 edges and closes back on the user: Cypher `MATCH`, SQL `MATCH {...}`. |

Users / friendships: 20 k / 200 k at `S`, 200 k / 2 M at `M`, 1 M / 10 M at `L`. No case checks its answer.

### vector

An `LSM_VECTOR` index (128 dimensions, cosine similarity) over embedding-like vectors. The vectors come from 64
clusters in a 16-dimension latent space, projected into 128 dimensions with a little noise.

| Case | What it does |
|---|---|
| `build` | Each repetition drops the index and times `CREATE INDEX ... LSM_VECTOR` over every vector. It also records `disk_bytes` and `peak_rss_bytes`. |
| `knn-k10` | Runs top-10 nearest-neighbour queries, `vectorNeighbors('Vec[v]', :q, 10)`, with the engine's default search settings. `recall_at_10` is the share of the exact brute-force top 10 that each answer contains, averaged over the queries. A recall under 0.9 fails the case and keeps its numbers, so a fast but wrong index never looks like an improvement. The throughput is wall clock, and it includes the client's recall computation. |

Vectors / queries: 80 k / 1,000 at `S`, 200 k / 1,000 at `M`, 1 M / 1,000 at `L`.

### fulltext

BM25 full-text search. There are two corpora:

- `Doc`: documents of 200 dictionary words, each with a 128-dimension random vector.
- `Post`: short posts of 10 tokens drawn from 100. About 10% of them carry a `deleted_at` date.

The search terms come from existing documents, so a query always has matches.

| Case | What it does |
|---|---|
| `build` | Each repetition drops the `FULL_TEXT` index on `Doc.body` and times `CREATE INDEX`. It also records `disk_bytes` (the whole database) and `peak_rss_bytes`. |
| `bm25-single-term` | Top 10 by score for one word: `SEARCH_INDEX('Doc[body]', :q) ORDER BY $score DESC LIMIT 10`. |
| `bm25-multi-term` | The same, for two words of one document joined by `AND`. |
| `bm25-phrase` | The same, for a quoted two-word phrase. The index keeps no positions, so a phrase matches like an `AND` of its words. |
| `hybrid` | One SQL query that fuses a BM25 top 10 and a vector top 10 with reciprocal rank fusion (`vector.fuse`, RRF). |
| `bm25-broad-or` | An `OR` of 6 common tokens that matches 35-55% of the posts, top 50 by score. Every query must return 50 rows. |
| `bm25-broad-or-filtered` | The same queries with `AND deleted_at IS NULL`. A deleted post in an answer fails the case. |

Documents / posts: 50 k / 100 k at `S`, 500 k / 300 k at `M`, 2 M / 1 M at `L`. Each repetition runs 1,000 queries; the
broad cases run 500 at `M` and 250 at `L`.

### facet

Faceted counts served from columnar indexes. Each query returns the top brands, the top tags and a three-bucket
file-size histogram:
`SELECT @rid FROM FacetAsset FACETS brand TERMS TOP 1000, tags TERMS TOP 1000, size: fileSize RANGES (...) LIMIT 1`.
The queries alternate between no filter and `WHERE fileSize >= 1024`.

| Case | What it does |
|---|---|
| `facet-query-after-load` | One client runs the facet queries once the load has settled. |
| `facet-under-ingest` | The same queries while 2 writers insert records, one per transaction. `ingest_records_per_s` is the writers' rate (wall clock). `facet_lag_ms` is how far the facets trail the inserts at the end of the repetition, as the server reports it. The inserted records are deleted after each repetition. |

Records: 200 k at `S`, 2 M at `M`, 10 M at `L`. Queries per repetition: 1,000 at `S`, 200 elsewhere.

### timeseries

A `TIMESERIES` type, `sensor`, with tags `sensor_id` and `region` and fields `temperature` and `humidity`. One point per
second per sensor. Before every case, a known verification series must aggregate to the expected count, minimum and
maximum.

| Case | What it does |
|---|---|
| `ingest-line-protocol` | Writes points in batches of 500 over the InfluxDB line protocol endpoint (`/api/v1/ts/<db>/write`). The latency is per batch. The point count is checked afterwards. |
| `ingest-sql` | The same points as `sqlscript` batches of 500 `INSERT` statements. |
| `range-query` | The raw points of one random sensor over a random 1-hour window. Each repetition runs 1,000 queries, and any empty answer fails it. |
| `aggregate-query` | Hourly `avg`, `min` and `max` of one sensor over a random 1-hour window, computed with `ts.timeBucket('1h', ts) ... GROUP BY`. |
| `aggregate-continuous` | Reads the same hourly figures from a continuous aggregate (`CREATE CONTINUOUS AGGREGATE`). It then writes a burst of points into hours that already exist and reports the ingest rate while the aggregate is maintained, as `ingest_points_per_s_maintained`. |

Ingested points per repetition: 500 k at `S`, 1 M at `M`, 2 M at `L`. The read data set holds 50 sensors × 4 h at `S`,
100 sensors × 12 h at `M`, and 200 sensors × 24 h at `L`.

### hybrid-rag

Retrieval shapes of a multi-tenant RAG application:

- `Chunk` records, each with a 60-word body, a 128-dimension embedding, a `tenant` (0-9) and a `visibility`.
- `Entity` vertices, linked to the chunks by `Mentions` edges (a few hub entities get most of them) and to each other by
  `Related` edges.

A chunk is visible to a tenant when it is `public`, or `private` and of that tenant. Every query filters on this rule,
and every row returned is checked on the client: a row that the tenant must not see fails the case. So does a
repetition in which every answer is empty. Each repetition runs 1,000 operations, cycling through the tenants.

| Case | What it does |
|---|---|
| `vector-k100-filtered` | The 400 nearest chunks, filtered to the visible ones, top 100. `recall_at_100` is measured against the exact filtered top 100; under about 0.9 the case fails. |
| `fulltext-filtered` | A one-word full-text search filtered by visibility, top 50 by score. |
| `hop2-filtered` | A Cypher walk chunk → entity → related entity → chunk, filtered by visibility. Half of the walks start near a hub entity. |
| `rag-pipeline` | The whole pipeline as one operation: the vector query, the text query, reciprocal rank fusion of both on the client (top 10), then the 2-hop walk from each of the 10. Throughput is in `pipelines_per_s`. |

Chunks: 50 k at `S`, 200 k at `M`, 1 M at `L`. There is one entity for every 20 chunks.

### protocols

The same operations over every wire protocol that the server offers, so the cost of each protocol can be compared:

- `http`: the HTTP/JSON `RemoteDatabase` client.
- `grpc`: gRPC, plaintext.
- `bolt`: Bolt, with the Neo4j Java driver.
- `pg`: the PostgreSQL protocol over JDBC, with each statement prefixed by `{cypher}`.

Every query is openCypher. A case is named `<operation>-<protocol>-<clients>`:

- `1c` is one client running every operation in sequence.
- `16c` is 16 clients in parallel, each with its own connection.

Connections are opened before the clock starts. Each repetition runs 1,000 operations in total.

| Operation | What it does |
|---|---|
| `point` | One user by id: `MATCH (u:User {id: $id}) RETURN u.id, u.name`. |
| `hop1` | A user's friends, ordered by id. |
| `page1000` | A page of 1,000 users from a random id, ordered by id. |
| `merge500` | One transaction: `UNWIND $rows AS r MERGE (u:User {id: r.id}) SET u.name = r.name`, with 500 rows. |
| `tx10` | One transaction of 10 `MERGE ... SET` statements. |
| `vector-param` | Sends 15 vectors of 768 floats as a parameter and returns them, which measures the encoding of large parameters. |

Before timing, every protocol's answers are compared with HTTP's on 20 parameter sets. Writes are read back over HTTP.
Any difference fails the case. Users: 20 k at `S`, 200 k at `M`, with 5 `FriendOf` edges per user on average.

### mixed

A database under every kind of load at once. Nine client threads run for a fixed window (90 s at `S` and `M`),
3 repetitions after 1 warm-up:

- **ingest** (2 threads): 100-document transactions.
- **search** (2 threads): BM25 and k-NN queries, alternating.
- **compaction** (1 thread): `COMPACT INDEX` of each index in turn, every 2 s.
- **ddl** (1 thread): creates and drops a scratch type with an index, every second.
- **timeseries** (1 thread): 500-point line-protocol writes.
- **vector_churn** (1 thread): transactions that update 50 embeddings.

There is one case, `mixed-phase`. It reports:

- `<loop>_p99_ms` and `<loop>_ops` for each loop.
- `ops_per_s` over all loops (wall clock).
- `max_commit_gap_ms`, the longest stretch of the window with no commit from any writing loop. A stall shows here.

A loop error (other than a retried conflict), or a thread that does not stop, fails the case. So does a document or
point count afterwards that differs from what was acknowledged, or a scratch type left behind. Base documents: 50 k at
`S`, 200 k at `M`.

### ha

A 3-node Raft cluster (majority quorum) of the image under test. All three nodes run on the same host, each on its own
slice of the P-cores, so the numbers show the cost of replication, not of a network. Each insert is one transaction sent
to the leader.

After every repetition:

- every acknowledged write must be present on every node;
- every node's content digest must equal the leader's;
- a node that died, or no leader within 60 s, fails the case.

`unknown_writes` counts writes that threw. `leader_changes` is recorded for information only.

| Case | What it does |
|---|---|
| `write-throughput-1w` | One client inserts as fast as it can for the window (15 s at `S`, 45 s at `M` and `L`). Reports `records_per_s` and the latency per insert. |
| `write-throughput-8w` | The same, with 8 concurrent writers. |
| `replication-lag` | One writer at a steady 100 writes/s. One poller per follower keeps reading the highest id that follower holds. The lag of a write is the time from the leader's acknowledgement to the first poll that shows it on a follower. Reports `lag_p50_ms`, `lag_p95_ms` and `lag_max_ms`. |

### ramp

Finds the knee: the highest request rate that the server sustains. The load is open loop: requests arrive on a schedule,
whether or not earlier ones have finished, and latency counts from the scheduled time. So a slow server cannot slow the
load down and hide its own delay.

`knee-point-lookup-cypher` sends point lookups (`MATCH (u:User {id: $id}) RETURN u.id`) on the `graph-oltp` graph from
128 clients:

1. The rate starts at 100/s and grows by 25% per step.
2. At the first step that breaks, 3 bisections refine the knee.

A step breaks when any of these holds:

- its p99 exceeds 50 ms;
- more than 0.1% of its requests fail;
- a request finds every client busy;
- a request is still unfinished 30 s after the step.

| Metric | What it reports |
|---|---|
| `knee_per_s` | The highest passing rate. |
| `knee_p99_ms` | That step's p99. |
| `break_*` flags | What broke the step above the knee. |
| `client_limited` | 1 when the client, not the server, was the limit. This fails the case. |

The ramp runs 3 repetitions after 1 warm-up, at `M` and `L` only (not at `S`).

### soak

`mixed-2h` runs the [`mixed`](#mixed) load for 2 hours. The corpus is held steady: each ingest batch also deletes an
old one once the corpus has grown by about 10%. Every 10 seconds the server's heap in use, thread count and open files
are sampled. The first 15 minutes are left out, then a slope per hour is fitted:

- **heap**: over the floor of each 5-minute window, as a fraction of the mean floor;
- **threads and open files**: over the median of each minute.

The case fails when the heap floor grows more than 5% per hour, or threads or open files grow more than 10 per hour. It
also reports the per-loop p99 and `max_commit_gap_ms` of the window. It runs at scale `M` on the Saturday nightly only,
1 repetition.

### correctness

Checks that answers stay right while the data changes. One client deletes and re-inserts records every repetition and
then checks the answers. `check_s` is the time the changes and checks take. A wrong answer fails the case.

| Case | What it checks |
|---|---|
| `count-star-vs-iterated` | Deletes 5% of the records and inserts fewer back. `count(*)` must then equal the client's count and a full iteration of every bucket of the type. |
| `index-vs-scan-count` | Rewrites 5% of the rows with new values. Then 4 predicates (`=`, `BETWEEN`, `IN`, `>`) are counted twice: through an index on `v`, and by a full scan of the unindexed copy `v_copy`. Both counts must equal the client's own ledger. The query plans are checked once, to make sure that one path uses the index and the other does not. |
| `vector-recall-after-churn` | Replaces 10% of the vectors with new ones, then runs 1,000 top-10 queries. Recall against the exact answer over the live vectors must stay at or above 0.9. |

Records: 3 M at `S`, 20 M at `M`. Vectors: 80 k at `S`, 200 k at `M`.

### issues

Guards for performance issues fixed in the past, one case per GitHub issue of ArcadeData/arcadedb, `issue-<number>`.
Most cases time a slow form of a query against an equivalent reference form. Before timing, both forms must return the
same rows.

- **`factor`** is the slow form's time divided by the reference form's time. It must stay under the limit of the case.
- **`slow_ms`** and **`reference_ms`** are the time per execution of each form.
- **`exponent`** (in the two cases marked so) is the slope of log time against log input size, across 3 sizes: 1 means
  linear growth, 2 quadratic.

A verdict over the limit is timed again, and the case fails only when it fails twice. Verdicts are not judged when the
slow form takes under 5 ms.

| Case | Slow form against reference form | Limit |
|---|---|---|
| `issue-12725` | Cypher `IN` over 100 literal strings, against the same list as a parameter. | factor 3 |
| `issue-12713` | SQL `DATETIME` compared with a string literal, against a typed parameter. | factor 2.5 |
| `issue-12281` | `5 = id`, `:lo < id` and `NOT (id >= 3)` on an indexed id, against `id = 5`, `id > :lo` and `id < 3`. | factor 10 |
| `issue-11963` | A unique key `AND` a low-selectivity tenant, against the unique key alone: the planner must pick the unique index. | factor 10 |
| `issue-12522` | Cypher unlabelled node by an indexed `uuid`, `MATCH (n {uuid: $u})`, against the labelled form. | factor 20 |
| `issue-12141` | Cypher `WITH d ORDER BY d.key LIMIT 10`, against `RETURN ... ORDER BY ... LIMIT 10`, on a unique index. | factor 4 |
| `issue-11701` | SQL `ORDER BY` an indexed key `LIMIT 10` over a supertype, against the same query with `WHERE k >= 0`. | factor 5 |
| `issue-11871` | SQL `min(k)` over a range with `LIMIT` or `TIMEOUT`, against the same without. | factor 5 |
| `issue-11682` | Cypher `WHERE n.key IN $ids` on an index, with 4 k, 8 k and 16 k ids. It must grow linearly. | exponent 1.3 |
| `issue-11700` | An SQL keyset page (`graph_name = :v AND external_id > :after ORDER BY external_id LIMIT 100`) on 3 type sizes. The page time must not grow with the type. | exponent 0.55 |

### graph-analytics

[LDBC Graphalytics](https://ldbcouncil.org/benchmarks/graphalytics/) run by the official framework (Mode 1) on the
`datagen-7_5-fb` graph (34 M edges), with ArcadeDB embedded in the framework's JVM. That is why there is no native line.
The graph does not change with the scale: the tab shows the data set's name.

Each algorithm runs in two modes:

- **`olap-*`** builds an in-memory Graph Analytical View (a compact adjacency structure) first and runs on it. If the
  view cannot be built within 10 minutes, the job falls back to OLTP and still reports as `olap`.
- **`oltp-*`** runs the same algorithm directly on the stored records.

`processing_s` is the framework's processing time. It excludes the load, the view build and writing the output. 1 run
per case.

| Algorithm | What it computes |
|---|---|
| `pr` | PageRank |
| `wcc` | Weakly connected components |
| `bfs` | Breadth-first search: the depth of every vertex from a source |
| `lcc` | Local clustering coefficient |
| `cdlp` | Community detection by label propagation |
| `sssp` | Single-source shortest paths over weighted edges |

## The machine

Results come from `perf-01`: bare metal, Ubuntu 24.04 LTS, Intel Core i5-13500 (6 P-cores, 8 E-cores), 62 GB RAM, NVMe
RAID. The server under test is pinned to the P-core threads, the benchmark client to the E-cores, the CPU governor is set
to `performance` and turbo is off during a run. The exact values of each run are stored in its `machine` and `config`
fields. The machine does nothing else while a run is going.

## Rerun locally

Build or download the bench CLI from the ArcadeDB repository, then:

```
java -jar arcadedb-bench-<ver>-cli.jar run --workload all --scale S --image jvm --out ./out
java -jar arcadedb-bench-<ver>-cli.jar list
```

A laptop run is valid data but is a different machine: its numbers must not be compared with `perf-01`.

## Layout

- `data/<yyyy>/<mm>/<run-id>.json`: the raw result files, unchanged. **This is the source of truth.** The charts are
  derived from it and can be rebuilt from it.
- `site/`: the static dashboard (`index.html`, `workload.html?w=<workload>[&s=<scale>]`, `app.js`, `style.css`). No build step.
- `site/series/`, `site/index.json`, `site/latest.json`: written and committed by the nightly export (publish step of the
  private infra repo), deployed by Pages. Not edited by hand.
- `site/cases.json`: the description of each workload and case shown on the dashboard, written by hand. Keep it in step
  with [Tests](#tests) when a workload changes. `tools/check_site.py site` reports a case without a description.
- `site/fixtures/`: hand-built sample data in the exact export format, for developing the dashboard. Synthetic numbers.
  Regenerate with `tools/gen_fixtures.py`. It is deployed with the site but nothing links to it.
- `data/2026/11/<run-id>.json`: a sample raw file that the fixture tooltips point at. It is not a real result.

## Develop the dashboard

The dashboard shares light theme backgrounds, text, and borders with [ArcadeData/design-system](https://github.com/ArcadeData/design-system).
The navy dark theme and chart series colours stay in `site/style.css`. To refresh the shared file, run
`../design-system/scripts/vendor.sh site` from this repository with a clean sibling checkout of the design system.
Use `../design-system/scripts/vendor.sh site --check` to verify the copy against that checkout.

```
./serve-fixtures.sh          # http://localhost:8000, serves a git-ignored copy in site-preview/ with the fixtures
python3 tools/check_site.py  # every file referenced by index.json exists and parses
node --check site/app.js
```

ECharts 5.5.0 is loaded from cdnjs with a subresource integrity hash and a Content-Security-Policy that allows scripts from
this origin and cdnjs only.

## Owed

- Step 5: after the first real nightly, open the Pages URL and check the latest point's commit against the native image's
  `org.opencontainers.image.revision` label from that night.
- Enable GitHub Pages (source: GitHub Actions) when the repo is created.
- ECharts 5.5.1 is not on cdnjs (the path 404s and the API lists no files). The pages load 5.5.0 with its SRI hash.
  Move to 5.6.0 or newer and recompute the hash when wanted.
