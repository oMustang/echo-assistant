"""One optional evidence-recovery search, never an unbounded research loop."""
import asyncio,json,time
from .base import Event
from ..context import ContentFilter,build_context,speakable

async def finish(model,retrieval,messages,options,tools,records,question,initial_sources,initial_query):
    from .search_policy import query_from_calls
    from .spoken_turn import reject_protocol
    all_sources=list(initial_sources)
    known_queries={initial_query}
    for attempt in range(2):
        unavailable=getattr(retrieval,'trace',{}).get('state') in ('engine_unavailable','engine_cooldown')
        opts=dict(options,_tool_choice='auto' if attempt==0 and not unavailable else 'none')
        messages,native=await model.fit_context(messages,opts)
        filt=ContentFilter();final=None;tick=time.perf_counter()
        # With tools enabled, do not speak provisional prose before knowing
        # whether the model is requesting evidence instead of answering.
        async for event in model.stream(opts['model'],messages,opts,tools=tools):
            if not isinstance(event,Event):raise ValueError('Recovery requires normalized native events.')
            filt.feed(event.content,final=event.terminal)
            reject_protocol(filt.visible)
            if event.terminal:final=event
        if final is None:raise ValueError('Grounded response did not finish.')
        records.append(dict(purpose='grounded_answer' if not final.tool_calls else 'evidence_recovery_request',seconds=time.perf_counter()-tick,usage=final.usage,timings=final.timings))
        yield {'_status':dict(state='generating',inference_requests=list(records),context=native)}
        if not final.tool_calls:
            answer=filt.visible
            if answer.strip():
                yield {'message':{'content':answer}}
                yield {'_speech_segment':{'text':speakable(answer),'kind':'answer'}}
            yield final.application_chunk()
            return
        if attempt or final.finish_reason!='tool_calls':raise ValueError('Search recovery budget exhausted.')
        query=query_from_calls(final.tool_calls)
        if query in known_queries:raise ValueError('Repeated search was refused; evidence remains unverified.')
        known_queries.add(query)
        call_id=final.tool_calls[0].get('id')
        if not call_id:raise ValueError('Recovery tool call identifier missing.')
        yield {'_status':dict(state='searching',query=query,route_reason='bounded evidence recovery',recovery_count=1)}
        tick=time.perf_counter();sources=[];state='failed'
        try:
            async with asyncio.timeout(6.5):
                sources=await retrieval.discover(query)
                sources=await retrieval.enrich(sources,query)
            sources=[s for s in sources if not s.get('snippet_only',True) and s.get('excerpt','').strip()]
            state='readable_evidence' if sources else 'no_evidence'
        except Exception:
            state=getattr(retrieval,'trace',{}).get('state','failed')
        _,kept,_=build_context('',[],[],question,sources,opts['num_ctx'],opts['max_tokens'],compact=True,evidence_budget=450)
        for source in kept:
            existing=next((x for x in all_sources if x['url']==source['url']),None)
            if existing:source['number']=existing['number']
            else:
                source['number']=max((x['number'] for x in all_sources),default=0)+1
                all_sources.append(source)
        packet=json.dumps(dict(status=state,question=question,sources=[dict(number=s['number'],url=s['url'],title=s['title'],excerpt=s.get('input_excerpt',s['excerpt'])) for s in kept]))
        messages=messages+[dict(role='assistant',content=None,tool_calls=final.tool_calls),dict(role='tool',tool_call_id=call_id,content=packet)]
        yield {'_sources':all_sources}
        yield {'_status':dict(state='generating',recovery_seconds=time.perf_counter()-tick,recovery_state=state,retrieval_trace=getattr(retrieval,'trace',{}))}
