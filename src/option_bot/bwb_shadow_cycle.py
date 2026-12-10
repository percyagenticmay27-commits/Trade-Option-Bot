"""Two forward-only butterfly books using the unchanged parent signal gates."""
import json
import os
from dataclasses import replace
from pathlib import Path
from decimal import Decimal as D
from option_bot.bwb_structures import generate
from option_bot.local_paper import LocalPaperSimulation, _atomic
from option_bot.live_scan import evaluate_live_scan
from option_bot.evidence import EvidenceEngine
from option_bot.providers.robinhood_research import load_robinhood_research_surface, load_robinhood_research_bars
from option_bot.reversal_shadow_cycle import run_cycle as reversal_cycle


def run_cycles(config,root,now,*,baseline_entries=False,reversal_entries=False,events=None,force_close=False,force_expiry_holds=False):
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    capped=replace(config,max_loss_per_trade=min(config.max_loss_per_trade,D(100)),
                   spx_max_loss_per_trade=min(config.spx_max_loss_per_trade,D(100)))
    model_path=Path(__file__).resolve().parents[2]/'configs/evidence-model-v1.json'
    model=json.loads(model_path.read_text())
    source=Path(os.environ.get('ROBINHOOD_RESEARCH_SNAPSHOT_PATH',str(root/'robinhood_option_research.json')))
    reports=[]
    for name in ('baseline_bwb_shadow','early_reversal_bwb_shadow'):
        try:
            if name=='early_reversal_bwb_shadow':
                r=reversal_cycle(capped,root,now,allow_entries=reversal_entries,events=events,
                    force_close=force_close,force_expiry_holds=force_expiry_holds,
                    structure_generator=generate,ledger_prefix=name)
            else:
                evaluations=()
                if baseline_entries and not force_close:
                    def forbidden(*a,**k):raise RuntimeError('BROKER_TRANSPORT_FORBIDDEN')
                    evaluations=evaluate_live_scan(symbols=tuple(s for s in ('SPX','XSP') if s in config.symbols),
                        trade_date=now.date().isoformat(),as_of=now,paper_transport=forbidden,market_transport=forbidden,
                        event_report=events or {},evidence_engine=EvidenceEngine.from_file(model_path),
                        max_loss=D(100),max_loss_for_symbol=capped.loss_limit_for,
                        trade_threshold=int(model['trade_threshold']),watch_threshold=int(model['watch_threshold']),
                        research_surface_provider=lambda s,e,t:load_robinhood_research_surface(source,s,e,t),
                        research_bars_provider=lambda s,t:load_robinhood_research_bars(source,s),
                        score_advisory=model.get('technical_score_policy')=='ADVISORY_DIRECTION_AND_RANKING',
                        directional_credit_only=model.get('candidate_collection_policy') in {'DIRECTION_FIRST_CREDIT_ONLY_V1','DIRECTION_FIRST_CREDIT_PLUS_CALL_DEBIT_V2'},
                        call_debit_enabled=model.get('candidate_collection_policy')=='DIRECTION_FIRST_CREDIT_PLUS_CALL_DEBIT_V2',
                        bollinger_condor=model.get('bollinger_condor_policy')=='BB20_5MIN_2SIGMA_PLUS_020_V1',
                        structure_generator=generate)
                manager=LocalPaperSimulation(capped);manager.path=root/(name+'_paper_ledger.json')
                paper=manager.cycle(evaluations,source,now,allow_entries=baseline_entries and not force_close,
                    force_close=force_close,force_expiry_holds=force_expiry_holds)
                r={'generated_at_et':now.isoformat(),'paper_only':True,'broker_submissions':0,
                   'strategy':name,'parent':'OPTION-001','max_loss_per_trade':'100',
                   'open_count':len(paper['open']),'completed_count':len(paper['completed']),
                   'new_events':paper['new_events'],'execution_rejections':paper['execution_rejections'],
                   'results':[{'symbol':e.symbol,'decision':e.decision.value,'reasons':list(e.reason_codes),
                               'details':e.decision_details} for e in evaluations]}
                _atomic(root/('option_001_'+name+'_latest.json'),r)
                with (root/('option_001_'+name+'_observations.jsonl')).open('a') as f:f.write(json.dumps(r,default=str)+'\n')
            reports.append(r)
        except (OSError,ValueError,TypeError,KeyError,ArithmeticError) as exc:
            r={'generated_at_et':now.isoformat(),'strategy':name,'status':'DATA_UNAVAILABLE',
               'reason':str(exc)[:250],'paper_only':True,'broker_submissions':0}
            _atomic(root/('option_001_'+name+'_latest.json'),r); reports.append(r)
    return reports
