from decimal import Decimal
import pytest
from option_bot.contract_metadata import enrich_contract

def row():
 return {'chain_symbol':'SPXW','settle_on_open':False,'trade_value_multiplier':'100.0000'}

def test_missing_style_resolved_with_source():
 r=enrich_contract('SPX',row())
 assert r['exercise_style']=='european'
 assert r['metadata_provenance']['source_url'].startswith('https://www.cboe.com/')

@pytest.mark.parametrize('change',[{'exercise_style':'american'},{'settle_on_open':True},{'trade_value_multiplier':'10'}])
def test_conflicts_fail_closed(change):
 r=row();r.update(change)
 with pytest.raises(ValueError):enrich_contract('SPX',r)

def test_unknown_product_not_guessed():
 with pytest.raises(ValueError):enrich_contract('UNKNOWN',{'chain_symbol':'UNKNOWN'})
