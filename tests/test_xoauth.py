import base64
import hashlib
import threading
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from observatory.dispatch import credentials, xoauth
from observatory.dispatch.xclient import XClient, XError


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload, self.text = status, payload, str(payload)

    def json(self):
        return self._payload


class FakeSession:
    """Records requests; answers token, users/me and create-post calls."""

    def __init__(self, username="genesis_logger", token_status=200, rotate=True):
        self.calls, self.username, self.token_status, self.rotate = [], username, token_status, rotate

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        if url == xoauth.TOKEN_URL:
            payload = {"access_token": "access-1", "token_type": "bearer"}
            if self.rotate:
                payload["refresh_token"] = "refresh-2"
            return FakeResponse(self.token_status, payload if self.token_status == 200 else {"error": "invalid_request"})
        if url == xoauth.REVOKE_URL:
            return FakeResponse(200, {"revoked": True})
        return FakeResponse(201, {"data": {"id": str(len(self.calls))}})

    def get(self, url, **kw):
        self.calls.append(("GET", url, kw))
        return FakeResponse(200, {"data": {"username": self.username}})


@pytest.fixture
def keychain(monkeypatch):
    store = {credentials.X_CLIENT_ID: "client-id", credentials.X_REFRESH_TOKEN: "refresh-1"}
    monkeypatch.setattr(credentials, "get", store.get)
    monkeypatch.setattr(credentials, "store", lambda n, v: store.__setitem__(n, v))
    return store


CFG = SimpleNamespace(x_handle="genesis_logger")


def test_pkce_challenge_is_s256_of_verifier():
    verifier, challenge = xoauth.pkce_pair()
    assert 43 <= len(verifier) <= 128
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert challenge == expected and "=" not in challenge


def test_authorize_url_requests_posting_and_refresh_scopes():
    q = parse_qs(urlsplit(xoauth.authorize_url("cid", "http://127.0.0.1:48217/callback", "st", "ch")).query)
    assert q["code_challenge_method"] == ["S256"] and q["state"] == ["st"]
    assert {"tweet.write", "offline.access", "users.read"} <= set(q["scope"][0].split())
    assert q["redirect_uri"] == ["http://127.0.0.1:48217/callback"]


def test_parse_callback_checks_state_and_errors():
    assert xoauth.parse_callback("/callback?state=s&code=abc", "s") == "abc"
    with pytest.raises(xoauth.AuthError, match="State mismatch"):
        xoauth.parse_callback("/callback?state=other&code=abc", "s")
    with pytest.raises(xoauth.AuthError, match="access_denied"):
        xoauth.parse_callback("https://127.0.0.1/callback?error=access_denied&state=s", "s")


def test_callback_server_receives_redirect_on_loopback():
    with xoauth.CallbackServer("http://127.0.0.1:0/callback") as server:
        result = {}
        t = threading.Thread(target=lambda: result.update(path=server.wait(10)))
        t.start()
        requests.get(f"http://127.0.0.1:{server.port}/favicon.ico", timeout=5)
        r = requests.get(f"http://127.0.0.1:{server.port}/callback?state=s&code=xyz", timeout=5)
        t.join(10)
    assert r.status_code == 200
    assert xoauth.parse_callback(result["path"], "s") == "xyz"


def test_callback_server_refuses_non_loopback():
    with pytest.raises(xoauth.AuthError, match="loopback"):
        xoauth.CallbackServer("https://example.com/callback")


def test_confidential_client_uses_basic_auth():
    s = FakeSession()
    xoauth.refresh("cid", "secret", "r", s)
    _, _, kw = s.calls[0]
    assert kw["auth"] == ("cid", "secret") and "client_id" not in kw["data"]


def test_public_client_sends_client_id_in_body():
    s = FakeSession()
    xoauth.exchange_code("cid", None, "code", "verifier", "http://127.0.0.1:48217/callback", s)
    _, _, kw = s.calls[0]
    assert kw["auth"] is None and kw["data"]["client_id"] == "cid"
    assert kw["data"]["code_verifier"] == "verifier"


def test_client_stores_rotated_refresh_token_and_posts_with_bearer(keychain):
    s = FakeSession()
    client = XClient(CFG, session=s)
    assert keychain[credentials.X_REFRESH_TOKEN] == "refresh-2"
    client.create_post("hello", reply_to="99")
    method, url, kw = s.calls[-1]
    assert url == "https://api.x.com/2/tweets"
    assert kw["headers"]["Authorization"] == "Bearer access-1"
    assert kw["json"] == {"text": "hello", "reply": {"in_reply_to_tweet_id": "99"}}


def test_client_refuses_wrong_account(keychain):
    s = FakeSession(username="someone_else")
    with pytest.raises(XError, match="Refusing to post"):
        XClient(CFG, session=s)
    assert not any(url == "https://api.x.com/2/tweets" for _, url, _ in s.calls)


def test_failed_refresh_points_to_authorize(keychain):
    with pytest.raises(XError, match="credentials authorize x"):
        XClient(CFG, session=FakeSession(token_status=400))
