from unittest.mock import Mock, patch

from app.config import load_config
from app.sources.x_twitter import XTwitterSource


def source(monkeypatch, tmp_path, provider=""):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "stub")
    monkeypatch.setenv("SLACK_CHANNEL_ID", "stub")
    monkeypatch.setenv("TWITTERAPI_KEY", "legacy")
    settings = tmp_path / "config.yaml"
    settings.write_text("sources:\n  x_twitter:\n    enabled: true\n" + provider)
    return XTwitterSource(load_config(settings))


@patch("app.sources.x_twitter.requests.get")
def test_default_stays_on_legacy_host(get, monkeypatch, tmp_path):
    monkeypatch.setenv("BLIPBIRD_API_KEY", "other")
    x = source(monkeypatch, tmp_path)
    get.return_value.status_code = 410
    assert x._search("demo", 123, 5) == []
    assert x.last_error == "provider_http_410"
    get.assert_called_once()
    assert get.call_args.args[0] == "https://api.twitterapi.io/twitter/tweet/advanced_search"
    assert get.call_args.kwargs["headers"]["X-API-Key"] == "legacy"


def test_no_credential_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("BLIPBIRD_API_KEY", raising=False)
    assert not source(monkeypatch, tmp_path, "    provider: blipbird").is_available()
    assert not source(monkeypatch, tmp_path, "    provider: typo").is_available()


@patch("app.sources.x_twitter.requests.get")
def test_incremental_search_and_failed_page(get, monkeypatch, tmp_path):
    monkeypatch.setenv("BLIPBIRD_API_KEY", "new")
    x = source(monkeypatch, tmp_path, "    provider: blipbird")
    monkeypatch.setattr(x, "_wait_for_slot", lambda: None)
    page = Mock(status_code=200)
    page.json.return_value = {"tweets": [{"id": "1"}], "has_next_page": True, "next_cursor": "c"}
    get.side_effect = [page, Mock(status_code=402)]
    assert x._search("demo", 123, 5) == [{"id": "1"}]
    assert x.last_error == "provider_credit_exhausted"
    assert get.call_count == 2
    for call in get.call_args_list:
        assert call.args[0] == "https://api.blipbird.com/twitter/tweet/advanced_search"
        assert call.kwargs["headers"]["X-API-Key"] == "new"
        assert call.kwargs["allow_redirects"] is False
    assert get.call_args.kwargs["params"] == {
        "query": "demo since_time:123", "queryType": "Latest", "cursor": "c"
    }
