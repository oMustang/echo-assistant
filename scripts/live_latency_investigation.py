"""Run varied live cases through the application's isolated test database.
No application behavior is modified. First case is an excluded warm-up.
"""
import asyncio, importlib.util, json, sys, time
from pathlib import Path

spec = importlib.util.spec_from_file_location('replay', Path(__file__).with_name('replay_conversation.py'))
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)
replay.CASES = [
 ['Hey Echo, ready to talk?'],
 ['I finally cleaned my desk.', 'What color should I make your little robot head?'],
 ['Do a search for bagel spots in U District, Seattle.', 'Which of those is actually in the neighborhood?'],
 ['Search for the admission price for the Museum of Flight in Seattle.', 'Does that include children?'],
 ['Find a place to repair a bicycle in Wallingford, Seattle.'],
 ['Look up whether Seattle Public Library Central Library opens on Sundays.'],
 ['Explain why the moon has phases in one short sentence.'],
 ['Do a search for the official height of Mount Rainier.'],
 ['I am thinking about adding a search button to my robot.'],
]
BaseSearch = replay.Search
class TracedSearch(BaseSearch):
 async def discover(self, query):
  tick=time.perf_counter(); sources=await super().discover(query)
  print('RETRIEVAL_TRACE',json.dumps(dict(stage='discover',query=query,seconds=time.perf_counter()-tick,urls=[s.get('url') for s in sources])),flush=True)
  return sources
 async def enrich(self,sources,query):
  tick=time.perf_counter(); result=await super().enrich(sources,query)
  print('RETRIEVAL_TRACE',json.dumps(dict(stage='enrich',query=query,seconds=time.perf_counter()-tick,sources=result)),flush=True)
  return result
replay.Search=TracedSearch
sys.argv=[sys.argv[0],'--live-search'] + sys.argv[1:]
asyncio.run(replay.main())
