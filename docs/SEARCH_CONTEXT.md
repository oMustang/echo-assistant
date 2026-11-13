# Search context policies

Settings → Conversation → Search memory selects the original history policy or compact history for speech. Compact mode retains original questions and completed assistant answers in active history. Archived packets and source excerpts remain unchanged in SQLite; optional history cannot crowd out the current evidence allowance. Existing chats use the same read-time policy without a destructive migration.

Brief/Balanced/Detailed trial 200/300/400 estimated evidence tokens. These are component estimates, not exact model token counts. Source titles and relevant passages stay in the input; full URLs/timestamps and full retrieved excerpts remain in the archive. The saved personality and 4096 context are preserved. No summarization model call is added.

Research recall is derived on demand from at most 40 completed, sourced answers in the same conversation. It is explicitly separate from user-fact memory and current verification. The model gets one bounded record; supported follow-up entity resolution uses exact phrase overlap between answer, source title and excerpt. Unknown entities remain unresolved rather than inferred. Deleting the source/message or revoking the originating user recall makes the derived record unavailable. User corrections remain in recent conversation and take precedence.

Compact mode requests speech-friendly answers without inline citations/URLs unless requested. Source provenance remains available in the UI and database. Output instructions are not guarantees: grounding and personality must be checked on real answers. `speakable` remains a defense against reading citations/URLs aloud.

The original policy remains selectable and is the default until the benchmark adoption gate is met. Changing history can require cache recomputation; local trimming does not guarantee a fast next prefill or reduced runner snapshot memory. No model unload per reply, runtime change or new model is introduced.

Raw benchmark results are local under `benchmark-results/`; reviewed aggregate results belong in docs. Native monitoring records top process memory, system pressure state, compression/swap and Ollama telemetry. RSS alone misses important Metal/wired memory. No Activity Monitor GUI access or screenshot automation is required.
