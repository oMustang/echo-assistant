# Echo speed and grounded recall update

Keep context at **4096** during diagnosis. The installer sets the existing saved context to 4096 and backs up the database first.

Changes: no main-model search routing pass; a stable system prefix for all search modes; bounded evidence in the question packet; retain completed packets in subsequent conversation history; batch history retirement; indexed local recall of user statements from the same conversation; explicit “remember that …” facts across chats; memory inspection/deletion in Settings; read-only doctor; unknown duration fields stay null. History loads now use two database queries instead of one connection per message.

The model and speech stack stay as configured. Saved personality is used verbatim. Search Auto uses local rules, so it cannot understand every ambiguous follow-up. Use Search Always with a focused query when needed. Search Off remains off. Reddit constraints exclude unrelated domains. Search failures are passed honestly to the answer model. Prompt rules reduce hallucinations but cannot guarantee factual correctness: generated recommendations still require real-model evaluation.

Conversation rollover changes the retained prefix and can still trigger a model rebuild. No foreground summarization is performed. Old messages remain in SQLite; only bounded matching user statements are recalled. This does not guarantee lossless recall: lexical search can miss paraphrases. Cross-chat recall uses explicit saves only. Deleting a conversation also deletes its saved facts. Deleting memory revokes derived packets, which causes one subsequent cache rebuild. `memory/saved.md` is a readable snapshot, not an editable source of truth. Existing conversations' user messages are indexed on first startup; a large initial archive can take time once.

## Install on your Mac

1. Stop IM with Control+C in its Terminal. Leave Docker running.
2. Put `update_echo_latency.py` in the existing `inner-monologue` folder.
3. In Terminal, from that folder: `python3 update_echo_latency.py`
4. Run `./scripts/start` and refresh the browser with Command+Shift+R.

The updater checks file hashes before writing and refuses unknown edited versions. It backs up changed files and the SQLite database under `patch-backups`. It does not change your saved personality, model or voices.

## One diagnostic command

With IM stopped, run:

```sh
./scripts/benchmark-latency
```

This generates short answers on the installed model, with 4096 context, using synthetic questions/evidence and your saved personality. It does not create production chats, use live web searches, or speak. It writes `benchmark-results/<timestamp>/summary.json`, `runs.jsonl` and metadata. Send those files for analysis. Defaults to 30 measured runs per case, plus one warm-up. `--runs 3` is a quick check. Cases: identical request, changed suffix, fixed evidence, and expanding history/rollover. This measures text inference; web-network and audio latency are excluded. Prompt-cache status is unknown because the API does not expose reliable cache-hit counts here.

Do not run interactive chats or other model jobs concurrently. No runtime replacement or performance improvement on your Mac is claimed until these results are measured. If warm prefill still takes 5–12 seconds, investigate Ollama/MLX cache behavior before adding a second model. The original plan's backend comparison remains the next gate; this update does not silently install a different runtime.

## Rollback

Stop IM. Run the generated `restore.py` in the printed backup directory with `python3`. This restores code only, keeping subsequent chats. Added database tables are backward-compatible and remain on disk. The `im.sqlite3.snapshot` is an emergency database backup from before installation; replacing the live database with it would discard newer chats, so do not do that routinely.

## Validation

Automated tests cover single-call routing, identical system prefix across modes, packet retention, 4096 budgeting with a long personality, 100-turn simulated rollover/early recall, scoped memory, deletion, failed search, Reddit filtering and cancellation. Existing thinking filters and audio tests remain in the suite. These use fake generation and do not prove real-model accuracy, voice tone or target-Mac speed.
