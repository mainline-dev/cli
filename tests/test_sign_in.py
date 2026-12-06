"""Signing in to Mainline through the browser, as the plugin does. The
sign-in is kept in the operating system's keychain, never in a file."""

import asyncio
import threading
import urllib.request

from keyring.backend import KeyringBackend
from mcp.shared.auth import OAuthToken

from mainline_cli.sign_in import KeychainStorage, LoopbackCallback, client_metadata_url


class MemoryKeychain(KeyringBackend):
    priority = 1

    def __init__(self):
        self.kept = {}

    def get_password(self, service, username):
        return self.kept.get((service, username))

    def set_password(self, service, username, password):
        self.kept[(service, username)] = password

    def delete_password(self, service, username):
        self.kept.pop((service, username), None)


def test_a_sign_in_is_kept_in_the_keychain_for_its_server(tmp_path):
    keychain = MemoryKeychain()
    mainline = KeychainStorage("https://mainline.dev/mcp", keychain)
    elsewhere = KeychainStorage("https://mainline.example/mcp", keychain)

    asyncio.run(mainline.set_tokens(OAuthToken(access_token="a1", refresh_token="r1", token_type="Bearer")))

    assert asyncio.run(mainline.get_tokens()).access_token == "a1"
    assert asyncio.run(elsewhere.get_tokens()) is None
    assert list(tmp_path.iterdir()) == []


def test_the_browser_comes_back_to_a_page_on_this_computer():
    callback = LoopbackCallback()
    assert callback.redirect_uri.startswith("http://127.0.0.1:")
    assert callback.redirect_uri.endswith("/callback")

    url = f"{callback.redirect_uri}?code=abc&state=xyz&iss=https%3A%2F%2Fmainline.dev"
    threading.Thread(target=lambda: urllib.request.urlopen(url).read()).start()
    result = asyncio.run(callback.wait())
    callback.close()

    assert (result.code, result.state, result.iss) == ("abc", "xyz", "https://mainline.dev")


def test_the_cli_is_identified_by_the_document_its_mainline_serves():
    assert client_metadata_url("https://mainline.dev/mcp") == "https://mainline.dev/oauth/clients/cli.json"


def test_signing_in_asks_to_write_though_mainlines_challenge_asks_only_to_read():
    from urllib.parse import parse_qs, urlparse

    from mcp.shared.auth import OAuthClientInformationFull

    from mainline_cli.sign_in import SignIn, SignInRefused

    sent_to = []

    async def opened(url):
        sent_to.append(url)

    sign_in = SignIn("https://mainline.dev/mcp", say=lambda line: None, keychain=MemoryKeychain())
    provider = sign_in._provider()
    provider.context.redirect_handler = opened
    provider.context.client_info = OAuthClientInformationFull(
        client_id="https://mainline.dev/oauth/clients/cli.json", redirect_uris=[sign_in.callback.redirect_uri])
    provider.context.client_metadata.scope = "mainline:read"  # as Mainline's 401 challenge leaves it

    async def refused():
        raise SignInRefused("access_denied")

    provider.context.callback_handler = refused
    try:
        asyncio.run(provider._perform_authorization_code_grant())
    except SignInRefused:
        pass
    sign_in.close()

    asked = parse_qs(urlparse(sent_to[0]).query)["scope"][0].split()
    assert set(asked) == {"mainline:read", "mainline:write", "offline_access"}
