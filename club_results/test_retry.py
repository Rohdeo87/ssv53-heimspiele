from unittest.mock import MagicMock, patch

import pytest
import requests

from .collector import FetchError, Fetcher, HB_CLUB, TransientError


def reply(status, headers=None):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status_code = status
    response.headers = headers or {}
    response.iter_content.return_value = [b"ok"]
    return response


@pytest.fixture
def client():
    fetcher = Fetcher()
    with patch.object(fetcher.session, "get") as get, patch("time.sleep") as sleep:
        yield fetcher, get, sleep
    fetcher.close()


@pytest.mark.parametrize("failure", [requests.Timeout(), requests.ConnectionError(), reply(502), reply(503)])
def test_retry_short_failure(client, failure):
    fetcher, get, sleep = client
    get.side_effect = [failure, reply(200)]
    assert fetcher._request(HB_CLUB, 128)[0] == b"ok"
    assert get.call_count == fetcher.request_count == 2
    sleep.assert_any_call(4)


@pytest.mark.parametrize("code,wait", [(403, 86400), (406, 86400), (429, 7200), (503, 7200)])
def test_respect_pause(client, code, wait):
    fetcher, get, sleep = client
    get.return_value = reply(code, {"Retry-After": "7200"})
    for _ in range(2):
        with pytest.raises(FetchError) as error:
            fetcher._request(HB_CLUB, 128)
        assert error.value.retry_seconds == wait
    assert get.call_count == 1
    sleep.assert_not_called()


def test_single_retry_per_call_and_two_maximum(client):
    fetcher, get, _ = client
    get.return_value = reply(504)
    for count in (2, 4, 5):
        with pytest.raises(TransientError):
            fetcher._request(HB_CLUB, 128)
        assert get.call_count == count


def test_no_retry_when_time_is_short(client):
    fetcher, get, sleep = client
    fetcher.started -= 95
    get.side_effect = requests.Timeout()
    with pytest.raises(TransientError):
        fetcher._request(HB_CLUB, 128)
    assert get.call_count == 1
    sleep.assert_not_called()
