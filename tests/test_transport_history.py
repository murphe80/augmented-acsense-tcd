import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path
spec = importlib.util.spec_from_file_location('history', Path(__file__).parents[1]/'cloud/transport-delays/main.py')
h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
NOW = datetime(2026,11,22,tzinfo=timezone.utc)
def feed(delay=120, stamp=100, date='20261122', status='SCHEDULED'):
    return {'entity':[{'trip_update':{'timestamp':stamp,'trip':{'trip_id':'t','route_id':'r','direction_id':0,'start_date':date},'stop_time_update':[{'stop_id':'s','stop_sequence':1,'schedule_relationship':status,'departure':{'delay':delay}}]}}]}
class HistoryTests(unittest.TestCase):
    def test_replacement_retry_and_out_of_order(self):
        a=list(h.observations(feed())); b=list(h.observations(feed(180,200)))
        runs=h.merge({},a+b+a+b,NOW)
        self.assertEqual(len(runs),1)
        self.assertEqual(next(iter(h.summarize(runs,NOW)['days']['20261122'].values())),{'count':1,'totalSeconds':180})
    def test_early_and_skipped_replace_old_sample(self):
        for delay,status in [(-60,'SCHEDULED'),(200,'SKIPPED')]:
            runs=h.merge({},list(h.observations(feed()))+list(h.observations(feed(delay,200,status=status))),NOW)
            self.assertEqual(h.summarize(runs,NOW)['days'],{})
    def test_zero_included_and_window_boundary(self):
        rows=list(h.observations(feed(0,date='20261026')))+list(h.observations(feed(120,date='20261025')))
        summary=h.summarize(h.merge({},rows,NOW),NOW)
        self.assertEqual(list(summary['days']),['20261026'])
        self.assertEqual(next(iter(summary['days']['20261026'].values()))['count'],1)
    def test_cancelled_trip_without_stops_removes_contribution(self):
        cancelled=feed(stamp=200)
        update=cancelled['entity'][0]['trip_update']
        update['trip']['schedule_relationship']='CANCELED'
        update['stop_time_update']=[]
        runs=h.merge({},list(h.observations(feed()))+list(h.observations(cancelled)),NOW)
        self.assertEqual(h.summarize(runs,NOW)['days'],{})
    def test_formats_and_ignored_objects(self):
        entity=feed()['entity']
        self.assertEqual(list(h.observations({'stops':{'s':{'matchingTripUpdates':entity}}})),list(h.observations({'matching_trip_updates':entity})))
        self.assertFalse(h.eligible(h.SUMMARY))
        self.assertFalse(h.eligible('raw/gtfs_realtime/x.metadata.json'))
if __name__=='__main__': unittest.main()
