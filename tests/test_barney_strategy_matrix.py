from datetime import datetime,timezone
from decimal import Decimal as D
from option_bot.barney_strategy_matrix import close_vs_defend,ema50_experiment,STRATEGY_CHOICES
NOW=datetime(2026,11,18,16,0,tzinfo=timezone.utc)
def test_ema50_filter_rejects_nov18_countertrend_signal_without_touching_control():
 s={'status':'SIGNAL_OBSERVED','direction':'BULLISH','evidence':{
 'price':'733.65','vwap':'731.7677','ema50':'731.617','ema50_slope':'-0.001467'}}
 decision=ema50_experiment(s)
 assert decision['status']=='TEST_REJECT' and not decision['test_allows_entry']
 assert s['direction']=='BULLISH'
def test_ema50_filter_accepts_aligned_bear_and_fails_closed_without_slope():
 s={'status':'SIGNAL_OBSERVED','direction':'BEARISH','evidence':{
 'price':'729','vwap':'730','ema50':'731','ema50_slope':'-.04'}}
 assert ema50_experiment(s)['test_allows_entry']
 del s['evidence']['ema50_slope']
 assert ema50_experiment(s)['status']=='DATA_UNAVAILABLE'
def test_defense_comparator_never_invents_expectancy_or_trades():
 p={'entry_price':'0.9','current_price':'2.0','maximum_loss':'410', 'product':{'multiplier':'100'}}
 prop={'max_risk':D('340'),'credit':D('.7')}
 result=close_vs_defend(p,prop,NOW)
 assert result['close_now_gross_pnl_usd']=='-110.0'
 assert result['maximum_loss_reduction_usd']=='70'
 assert result['selected_action']=='RESEARCH_DEFENSE_VS_CLOSE'
 assert result['broker_submissions']==0
 assert 'expected_pnl_usd' not in result
 assert 'PUT_BROKEN_WING' in STRATEGY_CHOICES['BULLISH']
def test_incomplete_quotes_cannot_certify_defense():
 p={'entry_price':'0.9','current_price':None,'maximum_loss':'410','product':{'multiplier':'100'}}
 assert close_vs_defend(p,None,NOW)['status']=='DATA_UNAVAILABLE'
