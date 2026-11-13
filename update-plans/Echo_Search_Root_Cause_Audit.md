# Search root cause audit — November 11, 2026

Reviewed latest test conversation771694ff-b117-4862-a5ba-c35c5d1f7e0b, message/source archives and native timings. No production chat changes, model downloads or pushes.

## General failure chain

1. Retrieval upstreams returned rate limits/CAPTCHAs; directories and unrelated pages sometimes dominate selected results. No semantic assessment establishes that a fetched page actually answers the question. Successful retrieval status only means readable text exists.
2. Global prose deduplication removed identical rows across distinct ordered tables. The source chronology existed before processing and vanished afterward. Fixed by preserving table rows, whose position is meaningful.
3. Per-source budgeting could drop a complete table that did not fit rather than retain the requested row and necessary neighbors. Added general table-window selection retaining heading and adjacent rows. This is structural, not a book-specific answer or query rule.
4. Complete quoted questions were sent as exact-phrase queries. Reproduced zero results with outer quotes versus20 without. Added bounded relaxation only after empty results for whole quoted questions; intentional ordinary phrase searches remain intact.
5. Model/prompt grounding is unreliable: unsupported book titles, invented business names/addresses, unnecessary location clarification despite a supplied city, and missed tool calls. Existing safety instructions do not reliably prevent these. Retrieval repair alone does not establish acceptable accuracy.

## Evidence and limits

Controlled real-model reading check: old globally deduplicated evidence yielded an inability to determine chronological order; table-preserving evidence yielded a source-supported successor. This proves evidence corruption mattered, not that the complete model/prompt pipeline is reliable. Normal application replays still produced unsupported titles without search and incorrect order qualifiers after search. Do not present one corrected fact as overall search success, and do not treat the disputed user's book-order expectation as a runtime requirement.

The clean reading test used a minimal prompt; application replay uses personality, tools, recent history, native templates and evidence budgeting. These are confounded. Neither IQ3 quantization nor the model variant is isolated as the cause. Need identical evidence/messages/sampling comparisons before assigning blame.

Artifacts: diagnostics/grounding-audit-20261111.jsonl; benchmark-results/20261112-075602-conversation-replay; final table-window replay logged at /tmp/echo-chronology-window.log. Current backend tests205 pass. No browser/audio accuracy claim.

## Next decision experiment

Freeze varied unseen tasks and intact evidence packets. Test the current model with (a) minimal evidence-only prompt and (b) production Echo context. Then test a reference local model with identical packets and prompts. Keep evidence fixed to separate search variability from grounding. Record source-backed answer correctness, appropriate abstention, tool decision where applicable, first text, completion and speech latency separately. Include conflicting price tiers, geographic constraints, ordered tables and ordinary prose across unrelated subjects. Do not encode preferred answers into runtime behavior.

If all models fail the production packet but pass clean packets, fix assembly/prompt. If the current model fails clean packets that the reference passes, change model. If both pass fixed evidence but fail live search, replace/improve retrieval. The user chose to leave Brave optional/disabled and keep4k context. Do not substitute cloud summary scraping or assume anonymity.
