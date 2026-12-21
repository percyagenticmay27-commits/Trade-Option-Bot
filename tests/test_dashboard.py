from option_bot.config import REQUIRED_SYMBOLS
from option_bot.dashboard import DashboardRenderer
from option_bot.reporting import ReportBuilder


def test_dashboard_contains_required_executive_sections_and_all_symbols(tmp_path) -> None:
    bundle = ReportBuilder(tmp_path).build("2026-09-14", render=False)
    html = DashboardRenderer().render(bundle)
    for text in (
        "PAPER TRADING ONLY", "Market session", "Best neutral setup",
        "Best directional setup", "Selected trades", "Open positions",
        "Completed trades", "Experience Learner", "Rejected candidates",
        "System health", "Evidence details", "Debit/Credit",
        "Entry price", "Maximum profit", "Maximum loss",
    ):
        assert text in html
    for symbol in REQUIRED_SYMBOLS:
        assert f">{symbol}<" in html


def test_dashboard_is_accessible_responsive_and_honest(tmp_path) -> None:
    html = DashboardRenderer().render(ReportBuilder(tmp_path).build("2026-09-14", render=False))
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
    assert '<th scope="col">Symbol</th>' in html
    assert "Not available" in html and "data-evidence-id=" in html
    assert "aria-label=\"Filter symbols\"" in html
    assert "https://" not in html


def test_dynamic_text_is_escaped(tmp_path) -> None:
    bundle = ReportBuilder(tmp_path).build("2026-09-14", render=False)
    bundle.leaderboard[0]["reason"] = "<script>alert(1)</script>"
    html = DashboardRenderer().render(bundle)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_system_health_shows_baseline_and_research_scope_separately(tmp_path):
    from option_bot.reporting import ReportBundle
    from option_bot.dashboard import DashboardRenderer
    summary=dict(paper_only=True,market_session='CURRENT',trade_date='2026-11-20',
      best_neutral=None,best_directional='SPX',selected_count=0,open_count=0,
      completed_count=1,health='DEGRADED',operational_health='HEALTHY',baseline_index_health='HEALTHY',
      management_execution_health='HEALTHY',research_unavailable_count=11)
    html=DashboardRenderer().render(ReportBundle(summary,[],{},{}))
    assert 'Operational health: HEALTHY' in html
    assert 'Full research coverage: DEGRADED' in html
    assert 'Baseline SPX/XSP: HEALTHY' in html
    assert 'Latest paper management: HEALTHY' in html
    assert 'Additional research symbols missing: 11' in html
