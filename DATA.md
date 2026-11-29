# LabelPath data notes

This file describes the public FDA label snapshot used to build `data/labelpath.rl`. It is not medical advice.

**Not medical advice, not for clinical use, and not a substitute for the official label or a licensed clinician.** LabelPath is a graph of public label text only.

## Source

- Dataset: openFDA drug labeling API
- Endpoint: https://api.fda.gov/drug/label.json
- Documentation: https://open.fda.gov/apis/drug/label/
- Field definitions: https://open.fda.gov/fields/druglabel.yaml
- Query parameters: https://open.fda.gov/apis/query-parameters/
- Authentication and rate limits: https://open.fda.gov/apis/authentication/
- Terms of service: https://open.fda.gov/terms/

No API key was used for this snapshot. The official authentication page lists unauthenticated limits of 240 requests per minute and 1,000 requests per day, per IP address. The downloader waits 0.5 seconds between requests and caches each seed’s chosen record under `data/raw/`.

## Attribution

From the openFDA terms of service (https://open.fda.gov/terms/), under “Attribution”:

> Data provided by the U.S. Food and Drug Administration (https://open.fda.gov)

The same terms page says that, unless otherwise noted, openFDA content is public domain with a Creative Commons CC0 1.0 Universal dedication, and that some third-party works may be limited. This project uses the public drug-label API records described above and attributes them anyway.

## Official “do not rely on this for medical care” wording

openFDA states this in more than one place. Both wordings below are quoted from official pages fetched on 19 November 2026 (US Eastern time).

From the Drug Labeling overview, “Responsible use of the data” (https://open.fda.gov/apis/drug/label/):

> Do not rely on openFDA to make decisions regarding medical care. Always speak to your health provider about the risks and benefits of FDA-regulated products. We may limit or otherwise restrict your access to the API in line with our Terms of Service.

From every API response `meta.disclaimer`, which matches the example on https://open.fda.gov/apis/drug/label/understanding-the-api-results/:

> Do not rely on openFDA to make decisions regarding medical care. While we make every effort to ensure that data is accurate, you should assume all results are unvalidated. We may limit or otherwise restrict your access to the API in line with our Terms of Service.

The overview page also includes a longer “Disclaimer” about reformatted SPL content, OTC monograph products, and unapproved drugs. Read that page for the full text.

## Retrieval date

- Snapshot retrieved: **19 November 2026 (US Eastern time)**
- Stored on each cached file as `retrieved_at`, and in `data/raw/manifest.json`
- The openFDA `meta.last_updated` value observed on those responses was `2026-11-19`

Re-running `scripts/download_snapshot.py` skips seeds that already have a cached file unless you pass `--force`.

## Seed list summary

The seed list is `data/seed_drugs.txt`. It is a seed list of generic names used as openFDA search terms, **not medical advice**, not a formulary, and not a complete drug list.

- 294 unique generic names
- 293 labels found and cached under `data/raw/`
- 1 missed: **cholecalciferol**. Searches returned only combination products (for example vitamins plus cholecalciferol, or alendronate sodium and cholecalciferol). The matcher rejects combination `generic_name` values that include `and`, so no standalone cholecalciferol label was kept. See `data/raw/missed.txt`.

The list includes a lab-relevant core (anticoagulants and DOACs, phytonadione, protamine, idarucizumab, antifibrinolytics, iron products, epoetin alfa and related supportive agents, and common antibiotics) plus everyday and chronic outpatient medicines so the graph has overlap.

## How one label was chosen per drug

For each seed, the downloader requested:

`https://api.fda.gov/drug/label.json?search=openfda.generic_name:"<seed>"&sort=effective_time:desc&limit=25`

It kept the most recent record (by `effective_time`, official format `YYYYmmdd`) whose `openfda.generic_name` matched the seed after conservative normalization (lowercase; trailing salt, ester, or dose-form tokens such as sodium, hydrochloride, tosylate, or acetonide; trailing biosimilar `-xxxx` suffixes). Combination products were not treated as a match for a single-ingredient seed.

If that newest match had none of the kept section fields, the newest match that did have at least one kept section was used instead. The most recent label can be a repackaged product; the warfarin snapshot record, for example, is a REMEDYREPACK ANDA label that still includes the boxed warning, indications, contraindications, interactions, and warnings-and-cautions sections.

Only a trimmed record is stored: `set_id`, `id`, `effective_time`, the kept sections, and `openfda.generic_name`, `openfda.brand_name`, `openfda.substance_name`, and `openfda.application_number`.

## Field mapping

Official field names and descriptions below come from https://open.fda.gov/fields/druglabel.yaml and from live API records. Section fields are arrays of strings in the API; ingest joins them into one `Section.text` value.

| Stored / graph field | openFDA field | Official description (abridged) |
| --- | --- | --- |
| `Label.set_id` | `set_id` | “The Set ID, A globally unique identifier (GUID) for the labeling, stable across all versions or revisions.” |
| (kept in raw JSON) | `id` | “The document ID, A globally unique identifier (GUID) for the particular revision of a labeling document.” |
| `Label.effective_time` | `effective_time` | “Date reference to the particular version of the labeling document.” Format `YYYYmmdd`. |
| `Drug.generic_name` | `openfda.generic_name` | “Generic name(s) of the drug product.” |
| `Drug.brand_names` | `openfda.brand_name` | “Brand or trade name of the drug product.” |
| `Ingredient.name` via `CONTAINS` | `openfda.substance_name` | “The list of active ingredients of a drug product.” |
| `Drug.application_numbers` | `openfda.application_number` | NDA, ANDA, or BLA number (or monograph citation) reported by the labeler. |
| `Section` kind `indications_and_usage` | `indications_and_usage` | A statement of the product’s indications for use; “This field may also describe any relevant limitations of use.” |
| `Section` kind `contraindications` | `contraindications` | Situations in which the product is contraindicated or should not be used because the risk clearly outweighs any possible benefit. |
| `Section` kind `boxed_warning` | `boxed_warning` | “Information about contraindications or serious warnings, particularly those that may lead to death or serious injury.” |
| `Section` kind `drug_interactions` | `drug_interactions` | Practical guidance on preventing clinically significant drug/drug and drug/food interactions. |
| `Section` kind `warnings_and_cautions` | `warnings_and_cautions` | Present on many prescription labels. The official YAML currently says “Documentation forthcoming.” |

`Label.source_url` is not an openFDA field. It is built from `set_id` as the public DailyMed page `https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={set_id}`, which was checked against the warfarin `set_id` in this snapshot.

## Graph construction (no LLM)

Ingest (`scripts/ingest.py`) reads only `data/raw/` and does not use the network. It deletes and rebuilds `data/labelpath.rl` in one Relate transaction, so re-running is safe.

- `(:Drug {key, generic_name, brand_names, application_numbers})` — one node per seed that has a cached label. `key` is the normalized seed name.
- `(:Label {set_id, effective_time, source_url})` and `(Drug)-[:HAS_LABEL]->(Label)-[:HAS_SECTION {kind}]->(:Section {kind, text})`.
- `(:Ingredient {key, name})` from `openfda.substance_name`, with `(Drug)-[:CONTAINS]->(Ingredient)`.
- `(:Condition {key, name})` only when a phrase from the documented list in `data/condition_phrases.txt` appears as a whole-phrase, word-boundary match. Longer phrases win over overlapping shorter ones (so “malignant hypertension” is not also stored as “hypertension”). `(Drug)-[:INDICATED_FOR {source_set_id, source_kind, summary}]->(Condition)` is created only from `indications_and_usage`. `(Drug)-[:CONTRAINDICATED_IN {source_set_id, source_kind, summary}]->(Condition)` is created only from `contraindications`. This is a conservative phrase list, not a medical ontology. Before a phrase match is kept, ingest checks the sentence around it (`indication_hit_excluded` and `contraindication_hit_excluded` in `labelpath/textutil.py`). In `indications_and_usage` it skips a match that follows a limitation cue in the same sentence (“not indicated,” “not approved,” “not recommended,” “should not be used,” “not for treating,” “may induce”), a match within three words after “without” (but not “with or without”), a match whose sentence starts with safety, efficacy, effectiveness, or use and ends with “has not been established” or “is not recommended,” and any match inside the FDA antihypertensive class-labeling paragraph that many blood-pressure labels repeat (“Lowering blood pressure reduces the risk…,” “patients with diabetes or hyperlipidemia,” “additional approved indications and effects (e.g., on angina, heart failure…)”). In `contraindications` it skips a match that follows “except” or “unless” in the same sentence. When the first occurrence of a phrase is skipped, a later occurrence in the same section can still be used.
- `(Drug)-[:LABELED_INTERACTION {summary, source_set_id, source_kind, matched_name}]->(Drug|Ingredient)` only when an interaction-related section (`drug_interactions`, `contraindications`, `boxed_warning`, or `warnings_and_cautions`) names another snapshot drug or ingredient with a word-boundary match. A name inside a monoamine reuptake class phrase (“serotonin norepinephrine reuptake inhibitors,” “norepinephrine-dopamine reuptake inhibitor,” “reuptake of serotonin and norepinephrine”) is not counted; a later mention of the same name in that section still is. A drug is not linked to itself, and is not linked to its own ingredients. The relationship properties point back to the source section. In prose, this is a label mention, not a confirmed clinical interaction. A mention in `warnings_and_cautions` or `boxed_warning` can be a dosing transition, a reversal agent, or a trial comparator, not necessarily an adverse interaction.

Known limits of this conservative matching, observed in this snapshot:

- The warfarin label discusses “vitamin K,” not the generic name “phytonadione,” so no direct `LABELED_INTERACTION` was created between those two seeds.
- The heparin label in this snapshot did not name protamine in the scanned sections; the protamine boxed warning does name heparin.
- The omeprazole label in this snapshot (`set_id` e235ef89-3592-4ca1-8c13-d7ce84b1001c, ANDA075576) refers to NEXIUM (the esomeprazole brand) in places, for example the Warnings and Precautions heading “5.11 Concomitant use of NEXIUM with Methotrexate.” That is the label’s own text; LabelPath stores and shows it as written.
- The context rules above are wording rules written against this snapshot, not a parser. Before they were added, 63 of 426 `INDICATED_FOR` edges came from limitation sentences or the antihypertensive class paragraph (for example, 16 blood-pressure drugs were linked to hyperlipidemia), 33 `LABELED_INTERACTION` edges pointed to norepinephrine only because a label named the SNRI drug class, and warfarin was linked by `CONTRAINDICATED_IN` to thromboembolism from an exception clause. Other wording can still slip through: the isoniazid label lists “chronic peptic ulcer disease” among conditions that raise tuberculosis risk, and that is stored as an `INDICATED_FOR` match. Read the quote.

## Store built from the 19 November 2026 snapshot

After ingest of the 293 cached labels (store rebuilt 28 November 2026, US Eastern time):

| Nodes | Count | Relationships | Count |
| --- | ---: | --- | ---: |
| Drug | 293 | HAS_LABEL | 293 |
| Label | 293 | HAS_SECTION | 1062 |
| Section | 1062 | CONTAINS | 298 |
| Ingredient | 296 | INDICATED_FOR | 363 |
| Condition | 79 | CONTRAINDICATED_IN | 199 |
| **Total nodes** | **2023** | LABELED_INTERACTION | 1874 |
|  |  | **Total relationships** | **4089** |

Sizes on the Linux dry-run machine (a Mac may differ by a few bytes, but should be in the same range):

- `data/raw/` (293 trimmed label JSON files, plus `manifest.json` and `missed.txt`): 3,570,889 bytes (~3.4 MiB; `du -sh` reported 4.1M)
- `data/labelpath.rl` (Relate single-file store): 7,041,024 bytes (6.8M as reported by `du -sh`)

The single-file `.rl` layout is used because one file is easy to commit, copy, and inspect, and judges can query it offline with the Relate CLI or the Python client.
