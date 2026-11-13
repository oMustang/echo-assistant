# Search rebuild experiments

The user's selected upstream is Brave web search through the existing SearXNG instance, with no Brave API account/key. Default engine selection is `brave`, paced and with a180-second cooldown after upstream failures. Engine failures are not empty results. `IM_SEARCH_ENGINE=auto` restores the old multi-engine discovery/fallback behavior; this is available for rollback, not recommended while those engines fail.

Experimental interfaces (not accepted as the default design):

- `IM_SEARCH_DESIGN=web`: bounded multi-page reading from the selected engine, retains completed pages at deadline, and selects coherent evidence units across documents.
- `IM_SEARCH_DESIGN=source`: independently resolves entity pages with Wikimedia and official domains via WikidataP856, follows a small number of relevant same-domain links. This is an experiment, not a universal local-business search replacement. Wikimedia APIs also rate-limit and incomplete domain metadata does not imply the organization lacks a website.
- `IM_SEARCH_RECOVERY=bounded`: after retrieval, the answer generation may request one additional search to fill missing evidence. No unconditional extra model call on successful answers; search speech is held until tool-vs-answer classification finishes, so first-audio tradeoffs must be measured. One source numbering space persists through recovery. Ordinary direct conversation retains its original stream path.

Fallback: leave `IM_SEARCH_DESIGN` unset (or `legacy`) and leave `IM_SEARCH_RECOVERY` unset. The original27B model and4k test profile remain selected. Use `IM_SEARCH_ENGINE=auto` only if explicitly comparing the earlier engine behavior. Full rollback backups and RESTORE.md are in local-backups/20261112-140243-540328 (production) and20261112-140243-739162 (testing).

Example isolated experiment after stopping the owned test session:

```sh
IM_SEARCH_DESIGN=web IM_SEARCH_RECOVERY=bounded IM_SEARCH_ENGINE=brave ./scripts/test-echo --profile q8-4096
```

These switches are not proof of accuracy. Do not enable a candidate for normal use until live quality gates pass. See benchmark-results/search-rebuild-20261112 and RUN_STATE.md for actual results. No hosted API, account or paid provider is automatically enabled.
