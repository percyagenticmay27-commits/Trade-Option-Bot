from decimal import Decimal
from pathlib import Path

import pytest

from option_bot.config import ConfigError, OptionBotConfig
from option_bot.domain import OperatingMode, StrategyType


PAPER_URL = "https://paper-api.alpaca.markets"


def environment(**overrides: str) -> dict[str, str]:
    values = {
        "APCA_API_KEY_ID": "paper-key",
        "APCA_API_SECRET_KEY": "paper-secret",
        "APCA_API_BASE_URL": PAPER_URL,
        "OPTION_BOT_TIMEZONE": "America/New_York",
        "OPTION_BOT_DB_PATH": "results/option_bot.sqlite3",
    }
    values.update(overrides)
    return values


def test_loads_exact_paper_configuration(tmp_path: Path) -> None:
    config_file = tmp_path / "option-001.json"
    config_file.write_text(
        '{"module_id":"OPTION-001","strategy_type":"0DTE_OPTIONS",'
        '"symbols":["NVDA","GOOGL","AAPL","MSFT","AMZN","META","AVGO","TSLA",'
        '"SPX","XSP","MRUT","MBTX","DJX"],"max_loss_per_trade":"100.00",'
        '"spx_max_loss_per_trade":"500.00","max_daily_defined_loss":"500.00","max_daily_entries":2,'
        '"entry_start":"09:45","entry_end":"12:00","mandatory_exit":"15:30",'
        '"enabled_strategy_types":["0DTE_OPTIONS"],'
        '"market_data_provider":"ROBINHOOD_MCP_RESEARCH",'
        '"order_submission_enabled":false}',
        encoding="utf-8",
    )

    config = OptionBotConfig.load(environment(), config_file)

    assert config.operating_mode is OperatingMode.PAPER
    assert config.strategy_type is StrategyType.ODTE_OPTIONS
    assert config.paper_only is True
    assert config.symbols == (
        "NVDA", "GOOGL", "AAPL", "MSFT", "AMZN", "META", "AVGO", "TSLA",
        "SPX", "XSP", "MRUT", "MBTX", "DJX",
    )
    assert str(config.max_loss_per_trade) == "100.00"
    assert str(config.spx_max_loss_per_trade) == "500.00"
    assert config.loss_limit_for("SPX") == Decimal("500.00")
    assert config.loss_limit_for("XSP") == Decimal("100.00")
    assert config.loss_limit_for("AAPL") == Decimal("100.00")
    assert str(config.max_daily_defined_loss) == "500.00"
    assert config.max_daily_entries == 2
    assert StrategyType.WHEEL_OPTIONS not in config.enabled_strategy_types


def test_rejects_any_broker_order_submission(tmp_path: Path) -> None:
    payload = Path("configs/option-001.json").read_text().replace(
        '"order_submission_enabled": false',
        '"order_submission_enabled": true',
    )
    config_file = tmp_path / "option-001.json"
    config_file.write_text(payload)

    with pytest.raises(ConfigError, match="forbids broker order submission"):
        OptionBotConfig.load(environment(), config_file)


def test_robinhood_only_config_does_not_require_alpaca_credentials() -> None:
    """Catches the paper scanner retaining an unnecessary Alpaca dependency."""
    values = {
        "OPTION_BOT_TIMEZONE": "America/New_York",
        "OPTION_BOT_DB_PATH": "results/option_bot.sqlite3",
    }

    config = OptionBotConfig.load(values, Path("configs/option-001.json"))

    assert config.paper_only is True
    assert config.order_submission_enabled is False
    assert config.market_data_provider == "ROBINHOOD_MCP_RESEARCH"


def test_rejects_non_eastern_timezone() -> None:
    with pytest.raises(ConfigError, match="America/New_York"):
        OptionBotConfig.load(
            environment(OPTION_BOT_TIMEZONE="UTC"), Path("configs/option-001.json")
        )
