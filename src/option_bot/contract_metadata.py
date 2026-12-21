"""Approved static exchange specifications; never substitutes market evidence."""
from decimal import Decimal

VERIFIED_ON = '2026-10-05'
INDEX_SOURCES = {
 'SPXW': 'https://www.cboe.com/tradable_products/sp_500/spx_weekly_options/specifications/',
 'XSP': 'https://www.cboe.com/tradable_products/sp_500/mini_spx_options/specifications',
 'MRUT': 'https://www.cboe.com/tradable_products/ftse_russell/mini_russell_2000_index_options/mrut_specifications/',
 'DJX': 'https://www.cboe.com/tradable_products/dow_jones/dow_jones_industrial_average_options/specifications',
 'MBTX': 'https://cdn.cboe.com/resources/membership/Cboe_Mini_Bitcoin_US_ETF_Index_Options_Contract_Specifications.pdf',
 'MBTXW': 'https://www.cboe.com/tradable-products/cryptocurrency/bitcoin-etf-index-options/',
}
EQUITIES = {'NVDA','GOOGL','AAPL','MSFT','AMZN','META','AVGO','TSLA'}
EQUITY_SOURCE = 'https://cdn.cboe.com/resources/spx/Cboe_IndexOptionsGuide_Digital.pdf'

def enrich_contract(symbol, row):
 r=dict(row)
 chain=r.get('chain_symbol')
 permitted={'SPX':{'SPXW'},'XSP':{'XSP'},'MRUT':{'MRUT'},'MBTX':{'MBTX','MBTXW'},'DJX':{'DJX'}}
 if symbol in EQUITIES: permitted[symbol]={symbol}
 if chain not in permitted.get(symbol,set()):raise ValueError('UNVERIFIED_CONTRACT_PRODUCT')
 expected='american' if symbol in EQUITIES else 'european'
 if r.get('exercise_style') is not None and str(r['exercise_style']).lower()!=expected:
  raise ValueError('CONTRACT_METADATA_CONFLICT')
 if Decimal(str(r.get('trade_value_multiplier'))) != 100:raise ValueError('CONTRACT_MULTIPLIER_UNVERIFIED')
 if not isinstance(r.get('settle_on_open'),bool):raise ValueError('CONTRACT_SETTLEMENT_UNVERIFIED')
 if chain in {'SPXW','XSP','MRUT'} and r['settle_on_open'] is not False:raise ValueError('CONTRACT_SETTLEMENT_CONFLICT')
 r['exercise_style']=expected
 r['metadata_provenance']={'source':'CBOE_PRODUCT_SPECIFICATION','source_url':INDEX_SOURCES.get(chain,EQUITY_SOURCE),'verified_on':VERIFIED_ON,'fields':['exercise_style'],'market_evidence_source':'ROBINHOOD_MCP_RESEARCH'}
 return r
