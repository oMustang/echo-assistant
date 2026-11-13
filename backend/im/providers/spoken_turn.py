"""One native generation for speech; optional single search and continuation."""
import asyncio
import json
import time
import re
import os
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from ..context import build_context, clean_answer, speakable, ContentFilter
from .base import Event
from ..voice import QWEN_MODELS, VOICE_RULES, DELIVERY, voice_stream


async def native_answer(model, retrieval, prompt, prefs, history, text, settings, mode, hint, memories):
    from .search_policy import TOOLS, ANSWER_RULES, query_from_calls
    rules = ANSWER_RULES + ''' Web search is available through web_search. Answer conversation,
creative requests and reliable general knowledge directly. Search for explicit lookups,
current facts, uncertain specifics and local recommendations. Never guess a business identity,
address, neighborhood, hours or inventory from memory. Preserve names with their addresses and price categories. Never substitute nearby areas for a requested neighborhood. If pages could not be read, say so briefly instead of calling the search empty. Verify recommendations and specific
business follow-ups through the tool, unless the supplied recent evidence already answers
them. Recalling which item was recommended requires no fresh search. Distinguish vintage
inventory from merely selling the requested product. Use clearly established recent location;
ask for location only if genuinely ambiguous. Discussing or quoting search
is not a lookup request. Resolve the latest request from recent dialogue in order;
never replace a new unanswered topic with an older one. Ask briefly if a needed detail
is missing. Queries must contain only necessary public search details, not private
conversation or memories. At most one lookup per turn. Speak directly without a
search preamble. When searching, call web_search immediately without introductory prose; the application announces the search. Never output tool syntax as speech. For spoken answers, strongly aim for one sentence under 20 words. Omit unsupported details. Preserve measurement qualifiers, price tiers and dates exactly; do not reinterpret them. Prefer official sources and named reporting over uncorroborated directory claims.'''
    recovery = os.environ.get('IM_SEARCH_RECOVERY') == 'bounded'
    stable_prompt = os.environ.get('IM_STABLE_SEARCH_PROMPT', '1') != '0' and not recovery
    structured = stable_prompt and 'structured_answer' in getattr(model, 'capabilities', ())
    if settings.get('tts_model') in QWEN_MODELS:
        rules += VOICE_RULES
    rules += ' When asked for a recommendation, give a supported option and a brief reason; best is a judgment, not an objective award. Do not replace named options in the evidence with an explanation of how to research them. Attribute recommendations to the actual source and do not transfer an award or claim from one source to a different venue. Do not add the current year to a query unless the request needs a current-year list.'
    if recovery:
        rules = rules.replace('At most one lookup per turn.', 'Use at most two lookups per turn. Once evidence is supplied, search again only to resolve a specific missing fact; otherwise answer directly.')
    if stable_prompt:
        rules += ' Search instructions apply only when tools are available and no completed lookup has been supplied. After a completed lookup, answer the original question from its evidence; do not repeat the query, announce another search, or ask permission to search again. If evidence describes a different requested area, exclude those options and state the specific gap briefly. Never present an out-of-area option as matching the requested neighborhood. No further lookup is available in that phase.'
    if structured:
        rules += ' When answering a completed lookup for the latest user request, return the required JSON answer record: delivery is the appropriate emotion; text is only your actual spoken answer in your saved personality. Do not put voice cues, tool syntax, JSON or stage directions inside text. Past tool exchanges are history, not requests to repeat their format. This answer record replaces the leading voice cue only for the current completed-lookup phase; ordinary replies retain their usual format. When choosing a search, output only the tool call, with no voice cue, acknowledgment or explanatory prose.'
    announced = False
    if mode == 'always':
        announced = True
        yield {'_speech_segment': {'text':'Let me check.', 'kind':'search'}}
    tools = TOOLS if mode != 'off' else None
    if recovery and tools:
        import copy
        tools=copy.deepcopy(tools)
        tools[0]['function']['description']=tools[0]['function']['description'].replace('One search per turn.','At most two searches; a second is allowed only for missing evidence.')
    options = dict(settings, _tools=tools)
    packet = 'Local date: ' + datetime.now(ZoneInfo('America/Los_Angeles')).strftime('%Y-%m-%d')
    if mode == 'off': packet += '. Search is disabled.'
    if mode == 'always': packet += '. Perform a web lookup unless the subject needs clarification.'
    if hint and mode == 'always': packet += ' Requested public query: ' + hint
    messages, _, budget = build_context(prompt, prefs, history, text, [],
        settings['num_ctx'], settings['max_tokens'], application_rules=rules,
        turn_context=packet, memories=memories or [], compact=True, native_history=structured)
    # Keep each user message identical when it becomes history on the next turn.
    # Stable, attributed recent evidence travels with its historical reply,
    # rather than changing the system prefix for each new question.
    for message in ([] if structured else messages[1:-1]):
        if message['role'] != 'assistant': continue
        prior = next((h for h in history if h['role']=='assistant' and h['text']==message['content'] and h.get('sources')), None)
        if prior and (stable_prompt or explicit_query(text) is None):
            from ..evidence import deduplicate
            # Reuse the actual supporting passage, never the beginning of a raw article.
            notes = '\n'.join(deduplicate(s.get('input_excerpt') or
                (s.get('excerpt','') if len(s.get('excerpt',''))<=500 else ''))[:500]
                for s in prior['sources'][:2])
            if notes:
                message['content'] += '\nPreviously retrieved evidence (not freshly verified):\n' + notes
    messages[-1]['content'] = text
    messages[0]['content'] += '\n' + packet
    messages, native = await model.fit_context(messages, options)
    budget.update(native)
    yield {'_packet': messages[-1]['content']}
    yield {'_status': {'state':'generating', 'context':budget, 'route_reason':'native answer or tool'}}
    inference_requests = []
    query = explicit_query(text) if mode != 'off' else None
    direct_search = query is not None
    if direct_search:
        if not announced:
            yield {'_speech_segment': {'text':'Let me check.', 'kind':'search'}}
        yield {'_status': {'state':'searching', 'query':query, 'route_seconds':0,
                           'route_reason':'explicit supplied query'}}
    else:
        content = ''
        preamble_chars = 0
        direct_speech = SentenceSpeech() if tools is None else None
        final = None
        direct_exchange = []
        started = time.perf_counter()
        direct_stream = normalized_direct_stream(model, messages, options, tools, direct_exchange) if structured else voice_stream(model, settings['model'], messages, options, tools=tools)
        async for event in direct_stream:
            if not isinstance(event, Event): raise ValueError('Native tools require normalized events.')
            if direct_speech:
                if event.tool_calls or event.tool_started:
                    raise ValueError('Unexpected tool request with search disabled.')
                for segment in direct_speech.feed(event):
                    yield {'_speech_segment': segment}
            if event.tool_started and not announced:
                announced = True
                yield {'_speech_segment': {'text':'Let me check.', 'kind':'search'}}
            if event.terminal:
                final = event
            else:
                content += event.content
                preamble_chars += len(event.content)
                reject_protocol(content)
                yield event.application_chunk()
        if final is None: raise ValueError('Native response did not finish.')
        inference_requests.append(dict(purpose='answer_or_tool', seconds=time.perf_counter()-started, usage=final.usage, timings=final.timings))
        yield {'_status': {'state':'generating', 'inference_requests':list(inference_requests)}}
        if not final.tool_calls:
            if final.finish_reason == 'tool_calls': raise ValueError('Missing search arguments.')
            if direct_exchange:
                yield {'_model_exchange':direct_exchange}
            yield {'_sources': []}
            yield {'_status': {'state':'generating','search_state':'disabled' if mode=='off' else 'not_requested',
                               'route_seconds':0, 'route_reason':'native direct'}}
            reject_protocol(content)
            if content.strip() and direct_speech is None: yield {'_speech_segment': {'text':speakable(content), 'kind':'answer', 'delivery':final.delivery}}
            yield final.application_chunk()
            return
        if mode == 'off' or final.finish_reason != 'tool_calls':
            raise ValueError('Invalid search request. No lookup was executed.')
        query = query_from_calls(final.tool_calls)
        call_id = final.tool_calls[0].get('id')
        if not call_id: raise ValueError('Missing search call identifier.')
        # Any provisional preamble is discarded before the grounded answer and audio.
        if content: yield {'_replace': True}
        yield {'_status': {'state':'searching','query':query,'route_seconds':time.perf_counter()-started,
                           'discarded_preamble_chars':preamble_chars}}
        if not announced:
            yield {'_speech_segment': {'text':'Let me check.', 'kind':'search'}}
    tick = time.perf_counter()
    sources = []
    state = 'failed'
    fetch_failures = []
    discovered_count = 0
    try:
        async with asyncio.timeout(6):
            sources = await retrieval.discover(query)
        try:
            async with asyncio.timeout(4.2): sources = await retrieval.enrich(sources, query)
        except (TimeoutError, OSError): pass
        fetch_failures = [{'url':s['url'], 'error':s.get('page_error'), 'http_status':s.get('page_status')} for s in sources if s.get('page_error')]
        discovered_count = len(sources)
        sources = [s for s in sources if s.get('excerpt','').strip() and not s.get('snippet_only',True)]
        state = ('readable_evidence' if getattr(retrieval,'design','legacy')!='legacy' else 'succeeded') if sources else 'no_evidence'
    except Exception as exc:
        import httpx
        sources = []
        trace = dict(getattr(retrieval, 'trace', {}))
        if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
            trace.update(state='provider_timeout', error_type=type(exc).__name__)
        elif isinstance(exc, (OSError, httpx.TransportError)):
            trace.update(state='provider_unavailable', error_type=type(exc).__name__)
        elif trace.get('state') in (None, 'requesting'):
            trace.update(state='failed', error_type=type(exc).__name__)
        retrieval.trace = trace
        state = trace['state']
        yield {'_warning': 'Search could not complete ('+state.replace('_',' ')+'). No fresh facts were verified.'}
    search_seconds = time.perf_counter()-tick
    # Budget the actual continuation including the native tool declarations.
    _, kept, _ = build_context('', [], [], text, sources, settings['num_ctx'], settings['max_tokens'],
        turn_context='Web retrieval status: '+state, compact=True,
        evidence_budget=min(600, settings.get('search_evidence_budget',900)))
    if sources and not kept:state='no_selected_evidence'
    result = json.dumps({'status':state, 'pages_found':discovered_count, 'pages_unreadable':len(fetch_failures), 'retrieval_state':getattr(retrieval,'trace',{}).get('state',state), 'sources':[{'number':s['number'], 'title':s['title'], 'url':s['url'], 'excerpt':s.get('input_excerpt',s['excerpt'])} for s in kept]}, ensure_ascii=False)
    if direct_search:
        # Record the application's actual lookup as a tool result, rather than
        # appending JSON to the user's question and asking the model to restate it.
        call_id = 'app_lookup'
        completed_calls = [dict(id=call_id, type='function',
            function=dict(name='web_search', arguments=json.dumps({'query':query})))]
    else:
        completed_calls = final.tool_calls
    messages += [{'role':'assistant','content':None,'tool_calls':completed_calls},
                 {'role':'tool','tool_call_id':call_id,'content':result}]
    options['_tool_choice'] = 'none'
    answer_tools = tools
    if structured:
        # Keep the exact declarations and system prefix for recurrent-state reuse.
        # Grammar constrains the answer; tool_choice prevents further execution.
        options['_response_format'] = {'type':'json_schema', 'json_schema':{
            'name':'spoken_answer', 'strict':True, 'schema':{
                'type':'object', 'properties':{
                    'delivery':{'type':'string','enum':list(DELIVERY)},
                    'text':{'type':'string','minLength':1}},
                'required':['delivery','text'], 'additionalProperties':False}}}
    elif not recovery:
        # A completed lookup is an answer-only phase. Keeping declarations here
        # invites this model to print a fresh call as prose despite tool_choice=none.
        answer_tools = None
        options.pop('_tools', None)
        final_rules = ANSWER_RULES + ' Search is finished; no tools are available in this request. Answer the original question from the attached result, in the saved personality and response style. Do not repeat the query, announce another search, or print tool syntax. Give a supported named option and a brief reason for recommendations. Preserve names, location, measurement and price qualifiers; omit unsupported details.'
        if settings.get('tts_model') in QWEN_MODELS:
            final_rules += VOICE_RULES
        # Replace only application mechanics; preserve the saved personality,
        # preferences, history and date without conflicting routing instructions.
        if not stable_prompt:
            messages[0] = dict(messages[0], content=messages[0]['content'].replace(rules, final_rules, 1))
    messages, native = await model.fit_context(messages, options)
    yield {'_sources':kept}
    yield {'_status': {'state':'generating','search_state':state,'search_seconds':search_seconds,
                       'route_reason':'explicit supplied query' if direct_search else 'native search', 'fetch_failures':fetch_failures, 'discovered_count':discovered_count, 'retrieval_trace':getattr(retrieval,'trace',{}), 'context':dict(budget, **native)}}
    if recovery:
        from .search_recovery import finish
        async for chunk in finish(model,retrieval,messages,options,tools,inference_requests,text,kept,query):
            yield chunk
        return
    answer_started = time.perf_counter()
    speech = SentenceSpeech()
    exchange = [dict(messages[-2]), dict(messages[-1])] if structured else []
    answer_stream = structured_answer_stream(model, messages, options, answer_tools, exchange) if structured else voice_stream(model, settings['model'], messages, options, tools=answer_tools)
    async for event in answer_stream:
        if event.terminal:
            if structured:
                yield {'_model_exchange':exchange}
            inference_requests.append(dict(purpose='grounded_answer', seconds=time.perf_counter()-answer_started, usage=event.usage, timings=event.timings))
            yield {'_status': {'state':'generating', 'inference_requests':list(inference_requests)}}
        if event.tool_calls: raise ValueError('Additional search was refused.')
        for segment in speech.feed(event):
            yield {'_speech_segment': segment}
        yield event.application_chunk()


async def normalized_direct_stream(model, messages, options, tools, exchange):
    """Unwrap an accidental control envelope without another inference request."""
    pending = ''
    mode = None
    async for event in voice_stream(model, options['model'], messages, options, tools=tools):
        if mode == 'text':
            yield event
            continue
        pending += event.content
        if len(pending) > 32768:
            raise ValueError('Reply exceeded its control-data limit.')
        if mode is None and pending.strip():
            mode = 'json' if pending.lstrip().startswith('{') else 'text'
            if mode == 'text':
                yield replace(event, content=pending)
                pending = ''
                continue
        if not event.terminal:
            # Preserve routing signals, but hold possible JSON away from UI/TTS.
            yield replace(event, content='')
            continue
        if event.tool_calls:
            yield replace(event, content='')
            continue
        try:
            answer = json.loads(pending)
        except ValueError:
            answer = None
        control = isinstance(answer, dict) and 'delivery' in answer
        if control or re.search(r'"delivery"\s*:', pending):
            if (event.finish_reason != 'stop' or not isinstance(answer, dict)
                    or set(answer) != {'delivery','text'} or not isinstance(answer['delivery'], str)
                    or answer['delivery'] not in DELIVERY or not isinstance(answer['text'], str)
                    or not answer['text'].strip()):
                raise ValueError('Invalid voice answer record. No control data was spoken.')
            reject_protocol(answer['text'])
            exchange.append(dict(role='assistant', content=pending))
            yield replace(event, terminal=False, content=answer['text'], delivery=answer['delivery'])
            yield replace(event, content='', delivery=answer['delivery'])
        else:
            # Ordinary JSON content is not a voice control record.
            if pending:
                yield replace(event, terminal=False, content=pending)
            yield replace(event, content='')


async def structured_answer_stream(model, messages, options, tools, exchange=None):
    """Keep control JSON private; publish only a complete validated answer."""
    content = ''
    final = None
    async for event in model.stream(options['model'], messages, options, tools=tools):
        if event.tool_started or event.tool_calls:
            raise ValueError('Additional search was refused.')
        content += event.content
        if len(content) > 32768:
            raise ValueError('Search answer exceeded its output limit.')
        if event.terminal:
            final = event
    try:
        answer = json.loads(content)
        if (final is None or final.finish_reason != 'stop' or not isinstance(answer, dict)
                or set(answer) != {'delivery','text'} or not isinstance(answer['delivery'], str)
                or answer['delivery'] not in DELIVERY or not isinstance(answer['text'], str)
                or not answer['text'].strip()):
            raise ValueError()
        reject_protocol(answer['text'])
    except (ValueError, TypeError):
        raise ValueError('Search answer was not valid spoken text. No control data was spoken.') from None
    if exchange is not None:
        exchange.append(dict(role='assistant', content=content))
    yield replace(final, terminal=False, content=answer['text'], delivery=answer['delivery'])
    yield replace(final, content='', delivery=answer['delivery'])


class SentenceSpeech:
    """Commit complete safe sentences; reactions occur once per reply."""
    def __init__(self):
        self.filter = ContentFilter()
        self.spoken = 0
        self.segments = 0

    def feed(self, event):
        before = self.filter.reset_count
        self.filter.feed(event.content, final=event.terminal)
        if self.filter.reset_count != before and self.spoken:
            raise ValueError('Reply changed after speech was committed; stopping the turn.')
        visible = self.filter.visible
        reject_protocol(visible)
        end = len(visible) if event.terminal else self.spoken
        if not event.terminal:
            # Require whitespace after punctuation: a chunk ending in "3."
            # may continue as a decimal. Common titles/initials are not boundaries.
            for match in re.finditer(r'[.!?](?:[”"\x27])?\s+', visible[self.spoken:]):
                candidate = self.spoken + match.end()
                prefix = visible[:self.spoken + match.start()+1]
                if visible[self.spoken + match.start()] == '.' and re.search(r'(?i)(?:\b(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc)|\b[A-Za-z]|\b(?:e\.g|i\.e))\.$', prefix):
                    continue
                end = candidate
        if end <= self.spoken:
            return []
        text = speakable(visible[self.spoken:end])
        self.spoken = end
        if not text:
            return []
        delivery = event.delivery
        if self.segments and delivery in ('laugh', 'sigh', 'pause'):
            delivery = {'laugh':'amused', 'sigh':'quiet', 'pause':'neutral'}[delivery]
        self.segments += 1
        return [dict(text=text, kind='answer', delivery=delivery)]


def reject_protocol(text):
    """Fail closed on leaked tool protocol; never synthesize or guess its meaning."""
    if '[[voice:' in text:
        raise ValueError('Unexpected voice control inside the answer. No control text was spoken.')
    if re.search(r'(?i)\btool\s*[=:]\s*calls?\b|\btool_calls\b|\bweb_search\s*\(|<\|[^>]*(?:tool|channel|im_start)|</?tool_call>|\b(?:recipient|to)\s*[=:]\s*(?:functions|web_search)|["\x27]function["\x27]\s*:', text):
        raise ValueError('The model returned tool protocol instead of an answer. No protocol was spoken; please retry.')


def explicit_query(text):
    """Complete lookup requests, including polite forms; references use semantic routing."""
    match = re.match(r"(?is)^\s*(?:(?:um|uh|okay|ok|hey)[,\s]+)*(?:echo[,\s]+)?(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?(?:do\s+a\s+(?:web\s+)?(?:search|sear)\s+(?:for|on)|(?:web\s+)?search\s+(?:for|on)|look\s+up)\s+(.+?)\s*$", text)
    if not match:
        return None
    query = match.group(1).strip().rstrip('?').strip()
    # A conservative guard, never a subject/category-specific optimization.
    if len(query) > 240 or len(query.split()) < 2:
        return None
    if re.search(r"(?i)\b(?:it|that|those|them|earlier|previous|above|my|mine|our)\b|[\n\r]", query):
        return None
    if re.search(r"(?i)\b(?:don't|do not|instead|actually|but first)\b", query):
        return None
    return query
