# LabelPath

A local Relate graph of public FDA drug labels, so you can follow labeled connections between drugs, ingredients, and conditions — with a source snippet when one exists on a hop.

**Educational only, not medical advice.** Not for clinical use, and not a substitute for the official label or a licensed clinician. This is a graph of public label text only. openFDA says: “Do not rely on openFDA to make decisions regarding medical care.” Always speak to your health provider about the risks and benefits of FDA-regulated products. Data provided by the U.S. Food and Drug Administration (https://open.fda.gov). See [DATA.md](DATA.md) for the official wording, terms, and attribution.

## How LabelPath works

![How LabelPath works: public FDA drug labels are turned into connected facts on your computer, then a question such as whether apixaban's label mentions aspirin is answered with a quote from the label and its source.](docs/img/labelpath-flow.png)

*From public FDA drug labels to a sourced answer. Public openFDA data - educational only, not medical advice.*

### Try it in 60 seconds

From a clean clone, in the project root:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m labelpath serve --port 8765
```

Open http://127.0.0.1:8765/ and click **Try: apixaban → aspirin**. Full setup, tests, and CLI notes are below.

## Use case

LabelPath is for a person or an agent who wants to see *what the public label text actually says* about how two snapshot drugs are connected, or what boxed warnings and contraindication neighbors a drug has, without opening a hospital system or calling a remote database. It solves a documentation problem, not a clinical one: the interesting relationships are `LABELED_INTERACTION` edges (a label mention in an interaction-related section), ingredients a product contains, and conservatively phrase-matched indications and contraindications. `INDICATED_FOR`, `CONTRAINDICATED_IN`, and `LABELED_INTERACTION` point back to a source section and a snippet when those exist, and to a DailyMed page when a `set_id` exists; `CONTAINS` comes from the structured ingredient list and has no section snippet. A path is not a pharmacological pathway or a clinical interaction finding. A direct mention means one endpoint label names the other. A longer path can mean the two names are only connected through a third drug, ingredient, or condition — and when that happens, the UI and CLI say so plainly. No path in this snapshot does not mean the drugs are safe together: the snapshot covers 293 drugs, matches exact names only, and misses class mentions such as “anticoagulants.” Current DailyMed labels may differ from the snapshot (retrieved 19 November 2026, US Eastern time). A typical first result is the path from apixaban to aspirin, including a two-hop path via warfarin; on that documented demo path, each hop has a section name, a snippet, and a DailyMed link. A second checked example is clopidogrel → omeprazole → methotrexate (see below). A multi-drug mention scan shows every label mention among two to six drugs, in both directions.

## How it uses Relate

LabelPath uses Relate as an **embedded, single-file graph store** that is written once during ingest and then opened **read-only** for every query surface.

- **Mode:** single file (`data/labelpath.rl`)
- **Why this mode:** one `.rl` file is easy to commit, copy, and inspect. Judges can query the committed store offline with the Python client or the Relate CLI. This is not an in-memory-only demo; the file remains after the process exits.
- **What the graph models:** public FDA label text for a curated snapshot of 293 drugs (294 seed names; one miss). Nodes are `Drug`, `Label`, `Section`, `Ingredient`, and `Condition`. Relationships are `HAS_LABEL`, `HAS_SECTION`, `CONTAINS`, `INDICATED_FOR`, `CONTRAINDICATED_IN`, and `LABELED_INTERACTION` (a label mention, not a confirmed clinical finding). A fuller map is in [ARCHITECTURE.md](ARCHITECTURE.md) and [DATA.md](DATA.md).

Relate capabilities this project actually uses, and where:

| Capability | Where it is used |
| --- | --- |
| Embedded Python client (`relate-db==1.1.0`, `import relate`) | `scripts/ingest.py` writes the store; `labelpath/query.py` and tests open it |
| Cypher via Python, with bound parameters | Path queries, warnings, neighbors, and the multi-drug mention scan |
| Snapshot catalog, then Python name matching | Lookup: two read-only catalog queries load the 293 drugs and their ingredients (`LIMIT $limit`); matching is done in Python so salt forms and case still resolve |
| Read-only open (`relate.connect(path, read_only=True)`) | The query library, CLI, local UI, and tests |
| Relate CLI | Optional documented one-liners, and MCP |
| MCP (`relate serve --mcp stdio --database ./data/labelpath.rl --read-only`) | Official Relate MCP server; listed tools are `read_cypher` and `get_schema` |

This project does **not** use vector search, Bolt, the HTTP Query API, WebAssembly, or a pull from Neo4j/Aura.


## Why a graph

A table of rows can tell you that one label mentions another drug. A graph makes the difference between a one-sided mention and a mutual one visible, and it can show a path that only exists through a third name when neither endpoint label mentions the other directly.

In this snapshot, counted from the committed store with read-only Cypher:

- **1,373** undirected mention-linked drug pairs, of which **172** are mutual (each label names the other) and **1,201** are one-sided.
- The drugs named by the most other labels are **warfarin** (64), **phenytoin** (61), and **rifampin** (53).

Spot-checks of stored snippets:

- **Mutual:** clopidogrel and omeprazole. Clopidogrel’s warnings and drug interactions (FDA label ID `55731d95-0c99-ff61-e063-6394a90a1ab5`) say “Avoid concomitant use of omeprazole or esomeprazole.” Omeprazole’s matching sections (FDA label ID `e235ef89-3592-4ca1-8c13-d7ce84b1001c`) say “Avoid concomitant use of omeprazole with clopidogrel” and that “omeprazole decreases exposure to the active metabolite of clopidogrel.”
- **One-sided:** warfarin mentions aspirin in its drug interactions section (FDA label ID `61ab23a7-bc67-4777-854a-bf43c788a69a`) as part of a bleeding-drug-class list. This snapshot has no aspirin → warfarin mention edge.
- **One-sided:** apixaban mentions warfarin in warnings and cautions and in drug interactions (FDA label ID `41a133ef-e461-48ad-8221-b735bdd0ec25`), including a transition from ELIQUIS to warfarin. This snapshot has no warfarin → apixaban mention edge.

Example Cypher, for mutual mentions:

```cypher
MATCH (a:Drug)-[:LABELED_INTERACTION]->(b:Drug)-[:LABELED_INTERACTION]->(a)
WHERE a.key < b.key
RETURN a.key AS drug, b.key AS other
ORDER BY drug, other
```

## Setup and run

Prerequisites:

- Python 3.9 or later (developed on Python 3.9.6; also checked on 3.9.25). The code avoids syntax newer than 3.9.
- A project virtualenv named `venv/` (this repo uses `venv/`, not `.venv`).
- The packages in `requirements.txt` (`relate-db==1.1.0` and `pytest==8.4.2`).
- Optional, for MCP and Relate CLI one-liners: the official Relate CLI. Install from https://relatedb.ai/docs/get-started/install/ :

```bash
curl -sSfL https://relatedb.ai/install.sh | bash
export PATH="$HOME/.local/bin:$PATH"
relate --version
```

From a clean clone, in the project root:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m pytest
python -m labelpath serve --port 8765
```

`python -m pytest` should end with `71 passed`. If the Relate CLI is not installed, the MCP smoke test is skipped and the remaining tests still pass.

On Windows PowerShell, use `venv\Scripts\Activate.ps1` instead of `source`. This project is developed for macOS; macOS notes are in [MAC_SETUP.md](MAC_SETUP.md). The official CLI install command differs on Windows (see the install page above).

Open http://127.0.0.1:8765/ on the same machine and click **Try: apixaban → aspirin**, or add `?demo=1` to the URL. The UI binds to **127.0.0.1 only**, opens the store read-only, and always shows the educational disclaimer and openFDA attribution. The UI defaults to 2 hops and can be raised to 3. Stop the server with Ctrl+C.

CLI (venv active, from the project root). Every command prints `Educational only, not medical advice.` The CLI path command defaults to 3 hops.

```bash
python -m labelpath query lookup "warfarin sodium"
python -m labelpath query path apixaban aspirin --max-hops 3
python -m labelpath query path clopidogrel methotrexate --max-hops 2
python -m labelpath query path clopidogrel methotrexate --max-hops 2 --include-hubs
python -m labelpath query mention-scan apixaban aspirin warfarin --show-cypher
python -m labelpath query warnings warfarin
python -m labelpath query neighbors protamine
```

`--json` writes one JSON object to stdout (the disclaimer is a field in that object, and the line is also printed to stderr). `--database PATH` selects a store; the default is `data/labelpath.rl`.

If the Relate CLI is on your `PATH`, you can query the same store directly. Bind values as parameters; do not paste user text into a statement:

```bash
relate --database ./data/labelpath.rl --read-only --mode table --param key=warfarin \
  "MATCH (d:Drug {key: $key})-[:HAS_LABEL]->(:Label)-[:HAS_SECTION]->(s:Section) RETURN s.kind AS kind LIMIT 10"
```

Read-only MCP, including host-config snippets and example questions, is documented in [docs/MCP.md](docs/MCP.md). Official MCP output carries no disclaimer, so hosts must add it (a short system prompt is in [docs/AGENT_PROMPT.md](docs/AGENT_PROMPT.md)). A stdlib smoke test is `python scripts/mcp_smoke.py` (skipped by pytest if the CLI is missing).

Current UI screenshots are in [docs/img/](docs/img/). An older Linux capture remains in `docs/screenshots/`.

### Second example: clopidogrel → omeprazole → methotrexate

Another path checked against the committed store with read-only queries (28 November 2026). In the UI, type `clopidogrel` and `methotrexate`, keep the default 2 hops, and click **Find paths**. Generic hub conditions (here: anaphylaxis, 44 drugs; angioedema, 41; asthma, 15 — any condition contraindicated in more than 10 drugs) are excluded from path search by default, so the first result is no longer a shared `anaphylaxis` contraindication. The path shown is two mention hops via omeprazole, each with a section name, a snippet, and a DailyMed link. In this snapshot there is no direct clopidogrel–methotrexate edge; the UI states that neither endpoint label mentions the other directly. Stored snippets are trimmed excerpts of about 140 characters on each side of the match, cut at word boundaries. Pass `--include-hubs` (or the matching UI toggle) to include those hub conditions.

1. clopidogrel → omeprazole, section `drug_interactions`, label `set_id` `55731d95-0c99-ff61-e063-6394a90a1ab5`: “...concentrations of the active metabolite of clopidogrel and a reduction in platelet inhibition [ see Warnings and Precautions ( 5.1 ) ]. Omeprazole or Esomeprazole Avoid concomitant use of clopidogrel with omeprazole or esomeprazole. In clinical studies, omeprazole was shown to reduce...”
2. omeprazole → methotrexate, section `drug_interactions`, label `set_id` `e235ef89-3592-4ca1-8c13-d7ce84b1001c`. The omeprazole label's section 7.7 notes reports of this, mostly at high methotrexate doses. The stored snippet is the label's highlights line that points to 7.7: “...CYP2C19 and 3A4 (e.g. voriconazole) may raise omeprazole levels (7.3) Tacrolimus: omeprazole may increase serum levels of tacrolimus (7.4) Methotrexate: Omeprazole may increase serum levels of methotrexate ( 7.7 ) 7.1 Interference with Antiretroviral Therapy Concomitant use of atazanavir...”

A two-hop mention path means the names are connected through a third label, not that either endpoint names the other. It is not a pharmacological pathway or a clinical interaction finding. Educational only, not medical advice.

## Screenshots and diagram

Current screenshots of the local UI live in [docs/img/](docs/img/), captured on 27, 28 and 29 November 2026 (US Eastern time; the multi-drug scan screenshot was recaptured on 28 November after the scan diagram change, and the home page and path screenshots were retaken on 29 November after the intro wording and path diagram updates) against the read-only server on 127.0.0.1. The disclaimer banner is visible in each. Identical routes are grouped: one path is shown once, with every source snippet listed under it, and the matched drug name highlighted in the quote.

| | |
| --- | --- |
| ![LabelPath home page with the disclaimer banner](docs/img/01-home.png) | ![Apixaban to aspirin, starting with the direct mention](docs/img/02-path-apixaban-aspirin.png) |
| ![Apixaban to aspirin via warfarin, with grouped source snippets](docs/img/02-path-apixaban-aspirin-via-warfarin.png) | ![Clopidogrel to methotrexate, connected through omeprazole](docs/img/03-path-clopidogrel-methotrexate.png) |
| ![Boxed warning and contraindication snippets for warfarin](docs/img/04-warnings-warfarin.png) | ![Multi-drug mention scan for apixaban, aspirin, and warfarin](docs/img/05-med-list.png) |
| ![Show Cypher toggle under a result](docs/img/06-show-cypher.png) | ![Mutual mention between clopidogrel and omeprazole](docs/img/07-mutual-mention.png) |
| ![Contraindicated-in caveat on the warfarin warnings card](docs/img/08-warnings-caveat.png) | ![Why a graph: 1,373 mention-linked pairs, 172 mutual, 1,201 one-sided](docs/img/09-why-a-graph.png) |

The flow diagram (`docs/img/labelpath-flow.png`), the schema diagram, and the 3:2 thumbnail (`docs/img/labelpath-schema.png`, `docs/img/labelpath-thumbnail.png`) were made as hand-written HTML/SVG rendered with headless Google Chrome; the sources are in `docs/img/src/`.

## Architecture

![LabelPath graph: a Drug connects to a Condition by is used for or should not be used in, to another Drug by its label mentions, and to an Ingredient by contains. 293 drug labels, 4,089 connections.](docs/img/labelpath-schema.png)

*A drug connects to a condition (is used for, or should not be used in), to another drug (its label mentions), and to an ingredient (contains). 293 drug labels, 4,089 connections, checked against the 19 November 2026 snapshot. A mention is text from the label, not a clinical finding. Educational only, not medical advice.*

## Where the data lives

- **Persistent Relate store (committed, query this first):** `data/labelpath.rl`. On the Linux dry-run machine this file was 7,041,024 bytes after ingest. It was rebuilt on 28 November 2026 (US Eastern time) from the 293 cached labels retrieved on 19 November 2026: **2,023 nodes** and **4,089 relationships**.
- **Offline source snapshot:** `data/raw/` (293 trimmed label JSON files, plus `manifest.json` and `missed.txt`). Ingest does not use the network:

```bash
python scripts/ingest.py
```

`scripts/ingest.py` deletes and rebuilds its target store, so it is safe to re-run, but it will replace `data/labelpath.rl` unless you pass another path:

```bash
python scripts/ingest.py --database /tmp/labelpath-rebuilt.rl
```


Refreshing the snapshot (`python scripts/download_snapshot.py`) is optional, uses the network, and needs no API key. Already-cached seeds are skipped unless you pass `--force`. Details are in [DATA.md](DATA.md). The seed list is `data/seed_drugs.txt`.

## Known limitations and caveats

No path found does not mean two drugs are safe together. The snapshot covers 293 drugs, matches exact names only, and misses class mentions such as “anticoagulants.” Links go to the label on DailyMed (current version may differ from the snapshot, which was retrieved 19 November 2026, US Eastern time).

Extraction is conservative and does **not** use an LLM. Condition edges exist only when a phrase from `data/condition_phrases.txt` appears as a whole-phrase, word-boundary match. Longer phrases win over overlapping shorter ones (so “malignant hypertension” is not also stored as “hypertension”). Ingest also skips a match when the surrounding wording says it is not this label’s indication or contraindication: limitation sentences such as “not indicated for the treatment of hypertension,” “in patients without heart failure,” and the FDA antihypertensive class paragraph many blood-pressure labels share (“patients with diabetes or hyperlipidemia”). A drug name inside a class name such as “serotonin norepinephrine reuptake inhibitors” is not counted as a mention of that drug. These are wording rules written against this snapshot (see [DATA.md](DATA.md)), not a parser. This is not a medical ontology.

Observed gaps and quirks in this snapshot, also listed in [DATA.md](DATA.md):

- The warfarin label discusses “vitamin K,” not the generic name “phytonadione,” so there is no direct `LABELED_INTERACTION` between those two seeds.
- The heparin label in this snapshot did not name protamine in the scanned sections; the protamine boxed warning does name heparin.
- Phrase matches can still fire in the wrong context. Ingest skips a contraindication phrase that follows “except” or “unless” in the same sentence, so warfarin’s “Pregnancy, except in pregnant women with mechanical heart valves, who are at high risk of thromboembolism” no longer creates a thromboembolism contraindication, but other wording can slip through. For example, the isoniazid label lists “chronic peptic ulcer disease” among conditions that raise tuberculosis risk, and that is stored as an indication-section match. Read the quote.
- The most recent matching label can be a repackaged product. The warfarin snapshot record is a REMEDYREPACK ANDA label that still includes the boxed warning, indications, contraindications, interactions, and warnings-and-cautions sections.
- One seed was missed: **cholecalciferol**. Searches returned only combination products, which the matcher does not treat as a single-ingredient match. See `data/raw/missed.txt`.

## Data source and attribution

The graph is built from the public openFDA drug labeling API (https://open.fda.gov/apis/drug/label/). Data provided by the U.S. Food and Drug Administration (https://open.fda.gov). Field mapping, retrieval date, and the official “do not rely on this for medical care” quotations are in [DATA.md](DATA.md).

`Label.source_url` is not an openFDA field; it is constructed from `set_id` as the public DailyMed page.

## Versions

- Python package pin: `relate-db==1.1.0` in `requirements.txt` (the version used to write and query the committed store). PyPI’s current release as of 27 November 2026 is **1.4.0**; this project is not upgraded to it here, and this tree does not claim 1.4.0 compatibility beyond what you verify yourself.
- Relate CLI: the maintainer’s Mac still has **v1.1.0**. The official installer (`curl -sSfL https://relatedb.ai/install.sh | bash`) installed **v1.3.0** on a Linux dry-run machine on 25 November 2026. If your `relate --version` is newer than a docs page was verified against, follow that version’s changelog: https://relatedb.ai/docs/reference/changelog/
- Compatibility check: the committed `data/labelpath.rl` (written with `relate-db==1.1.0`) opened **read-only** under Relate CLI v1.3.0 (`relate serve --mcp stdio --database … --read-only`, and a CLI count query). This project does not start a writable CLI 1.3.0 session against that store, and it does not claim write or migration compatibility that has not been tested.
- Tests: `pytest==8.4.2` (pytest 9 requires Python 3.10+).

## Third-party tools

- [Relate](https://relatedb.ai/) / `relate-db` and the Relate CLI (Apache License 2.0): the embedded store, Cypher, the official CLI, and the official MCP server.
- [pytest](https://pytest.org/) 8.4.2: the test runner.
- [openFDA](https://open.fda.gov/) drug-label records: the dataset. Attribution is in [DATA.md](DATA.md).
- The local UI and the MCP smoke test use the Python standard library only (no extra package, no CDN).
- [Inter](https://rsms.me/inter/) typeface (SIL Open Font License 1.1, license text in `labelpath/static/fonts/Inter-OFL.txt`): a Latin subset is bundled and served locally for the UI, so no font CDN is needed.
- Headless Google Chrome: rendered the hand-written HTML/SVG flow diagram, schema diagram, and thumbnail to PNG, and captured the UI screenshots.
- Demo video narration: my own recorded voice. An ElevenLabs text-to-speech voice was used only for earlier draft cuts; it is not in the final video or in this repo.

There are no required paid services, no committed `.env`, and no API key in this snapshot. LabelPath does not call an LLM, so a judge does not need to enter any provider key. The Claude step in the demo video uses my own Claude Desktop as an optional MCP host for the read-only Relate server; it is not needed to run LabelPath.

## AI use

AI-assisted development was used for scaffolding and implementation. The demo video is narrated in my own recorded voice; an ElevenLabs text-to-speech draft was used only for earlier draft cuts and is not in the final video or this repo. Graph extraction did not use an LLM. No patient, employer, or hospital data was used. The dated log is in [AI_USE.md](AI_USE.md).

## License

Copyright 2026 Liam Dixon. This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE). Relate itself is also Apache-2.0.
