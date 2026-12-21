from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from option_bot.scheduled_events import apply_scheduled_event_policy
ET=ZoneInfo('America/New_York')
def report(title='Consumer Price Index',source='BLS',kind='ECONOMIC_RELEASE',clock='08:30'):
 return {'scheduled_calendar_status':'AVAILABLE','scheduled_source_status':{'BLS':'AVAILABLE','FEDERAL_RESERVE':'AVAILABLE'},'scheduled_events':[{'source':source,'kind':kind,'title':title,'scheduled_at_et':f'2026-10-07T{clock}:00-04:00','url':'https://www.bls.gov/schedule/news_release/bls.ics' if source=='BLS' else 'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'}],'scan_as_of_et':'2026-10-07T10:00:00-04:00','event_risk_window':{'before_minutes':30,'after_minutes':30},'symbols':[{'symbol':'SPX','headline_gate':'BLOCKED','reason_codes':['RISK_HEADLINE_REQUIRES_REVIEW']}]}
def test_cpi_does_not_block_whole_day():
 assert apply_scheduled_event_policy(report())['event_gate']=='CLEAR'
@pytest.mark.parametrize('title,source,kind,clock,event_type',[('Employment Situation','BLS','ECONOMIC_RELEASE','08:30','JOBS_REPORT'),('Consumer Price Index','BLS','ECONOMIC_RELEASE','08:30','CPI_REPORT'),('FOMC Chair press conference','FEDERAL_RESERVE','FOMC_PRESS_CONFERENCE','14:30','FED_CHAIR_EVENT')])
def test_verified_window_records_exact_block(title,source,kind,clock,event_type):
 p=report(title,source,kind,clock);p['scan_as_of_et']=f'2026-10-07T{clock}:00-04:00'
 r=apply_scheduled_event_policy(p)
 assert r['event_gate']=='BLOCKED'
 b=r['event_blocks'][0]
 assert b['event_type']==event_type
 assert b['official_event_name']==title
 assert b['official_source_url']==p['scheduled_events'][0]['url']
 assert b['scheduled_at_et']==p['scan_as_of_et']
 assert b['block_window_start_et'] and b['block_window_end_et'] and b['reason']
@pytest.mark.parametrize('title',['PPI','PCE','JOLTS','ADP','Weekly unemployment claims','Inflation forecast'])
def test_excluded_release(title):
 p=report(title);p['scan_as_of_et']='2026-10-07T08:30:00-04:00'
 assert apply_scheduled_event_policy(p)['event_gate']=='CLEAR'
def test_unverified_url_is_not_event_block():
 p=report();p['scheduled_events'][0]['url']='https://news.example/cpi';p['scan_as_of_et']='2026-10-07T08:30:00-04:00'
 assert apply_scheduled_event_policy(p)['event_gate']!='BLOCKED'
def test_missing_official_source_is_unavailable():
 p=report();p['scheduled_source_status']['BLS']='UNAVAILABLE';p['scheduled_calendar_status']='UNAVAILABLE'
 r=apply_scheduled_event_policy(p)
 assert r['event_gate']=='UNAVAILABLE'
 assert 'OFFICIAL_CALENDAR_UNAVAILABLE:BLS' in r['reason_codes']

@pytest.mark.parametrize('title,source,kind,clock',[('Employment Situation','BLS','ECONOMIC_RELEASE','08:30'),('Consumer Price Index','BLS','ECONOMIC_RELEASE','08:30'),('FOMC interest-rate decision','FEDERAL_RESERVE','FOMC_RATE_DECISION','14:00'),('FOMC Chair press conference','FEDERAL_RESERVE','FOMC_PRESS_CONFERENCE','14:30')])
def test_outside_each_event_window(title,source,kind,clock):
 p=report(title,source,kind,clock)
 p['scan_as_of_et']='2026-10-07T16:00:00-04:00'
 assert apply_scheduled_event_policy(p)['event_gate']=='CLEAR'
