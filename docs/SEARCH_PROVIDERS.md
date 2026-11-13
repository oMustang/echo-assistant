# Search providers and privacy

Default: local SearXNG, local page extraction and local answer generation. Public queries still leave the computer for upstream search engines; this is not offline web search.

Optional Brave comparison: set `IM_SEARCH_PROVIDER=brave` and `BRAVE_SEARCH_API_KEY` in the environment launching `scripts/test-echo`. Configure the key locally, never in chat, source files or benchmark artifacts. Quit the running test app before relaunching. Leave `IM_SEARCH_PROVIDER` unset for SearXNG. Missing/invalid credentials do not silently switch providers.

Only the public query plus language, country and result count are sent to Brave. No conversation history, personality, saved memories, end-user identifiers or cookies are sent. HTTPS protects the request in transit. Brave receives the account's API token and connection IP. Standard API accounts are not anonymous; Brave's policy states query logs may be retained up to 90 days. Enterprise zero-retention is a separate option. A VPN could change the visible IP, but the account token would still identify the API customer.

This integration uses Brave web search for discovery and reads actual pages locally, rather than treating search snippets as verified full-page evidence. LLM Context is a possible later comparison, not implemented here. No account was created or paid plan activated.

Policy checked November 11, 2026: https://api-dashboard.search.brave.com/privacy-policy

Run live evaluation with `PYTHONPATH=backend .venv/bin/python scripts/live_latency_investigation.py --cases /path/to/cases.json --repeat 3 --fresh`. Cases are a JSON array of conversations, each conversation an array of strings. First turn is marked warm-up. Results and source snapshots are local and may contain request text: do not publish them without review. `--fresh` clears application retrieval caches, but cannot clear upstream search-engine caches. `--controlled` selects temperature0/seed42; default uses saved settings. Browser speech playback is not measured by this runner.

Speech diagnostics: browser Performance entries beginning `echo:` record segment received, TTS request, audio ready and actual `playing` event. Inspect them locally with `performance.getEntriesByType("mark").filter(e => e.name.startsWith("echo:"))`. Entries identify turns/segments, not spoken content. These marks are instrumentation, not proof of audible latency or interruption correctness.

Optional free Tavily trial: launch the test app with `IM_SEARCH_PROVIDER=tavily IM_NO_BROWSER=1 scripts/test-echo --profile q8-4096` after stopping the existing test app. Leave the provider unset to retain SearXNG. This uses Tavily's documented keyless mode, basic search, three results and extracted full-page Markdown; hosted answer generation is disabled. It never reads a Tavily API key or activates a paid fallback. HTTP 429 stops requests for that provider instance. Keyless quota is unpublished; do not assume the keyed free account's allowance applies. Public queries and page requests still leave the computer; keyless does not establish anonymity or zero retention. Documentation: https://docs.tavily.com/documentation/keyless and https://www.tavily.com/privacy.

November 12 wider trial: 12 requests succeeded without a key, but source selection and model grounding still failed several tasks. Provider remains optional. Full real-model and browser-speech results: benchmark-results/tavily-evaluation-20261112/REPORT.md. Do not interpret the fast acknowledgment as answer latency.
