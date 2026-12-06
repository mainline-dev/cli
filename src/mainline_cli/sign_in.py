"""Signing in to Mainline through the browser, as the Claude Code plugin
does. The CLI is identified by the document its Mainline serves at
/oauth/clients/cli.json, and asks to read and to write, which a team allows
coding agents to do. The browser comes back to a page on this computer. The
sign-in is kept in the operating system's keychain, per server, never in a
file, and refreshed as Mainline allows."""

import asyncio
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import keyring
from mcp.client.auth import OAuthClientProvider
from mcp.client.auth.utils import union_scopes
from mcp.shared._httpx_utils import create_mcp_http_client
from mcp.shared.auth import AuthorizationCodeResult, OAuthClientInformationFull, OAuthClientMetadata, OAuthToken

SERVICE = "mainline-cli"
SCOPES = "mainline:read mainline:write offline_access"


class SignInRefused(Exception):
    pass


def client_metadata_url(server_url):
    parsed = urlparse(server_url)
    return f"{parsed.scheme}://{parsed.netloc}/oauth/clients/cli.json"


class KeychainStorage:
    def __init__(self, server_url, keychain=keyring):
        self.server_url = server_url
        self.keychain = keychain

    async def get_tokens(self):
        kept = self.keychain.get_password(SERVICE, f"{self.server_url} tokens")
        return OAuthToken.model_validate_json(kept) if kept else None

    async def set_tokens(self, tokens):
        self.keychain.set_password(SERVICE, f"{self.server_url} tokens", tokens.model_dump_json())

    async def get_client_info(self):
        kept = self.keychain.get_password(SERVICE, f"{self.server_url} client")
        return OAuthClientInformationFull.model_validate_json(kept) if kept else None

    async def set_client_info(self, client_info):
        self.keychain.set_password(SERVICE, f"{self.server_url} client", client_info.model_dump_json())

    def forget(self):
        for what in ("tokens", "client"):
            try:
                self.keychain.delete_password(SERVICE, f"{self.server_url} {what}")
            except keyring.errors.PasswordDeleteError:
                pass


class LoopbackCallback:
    """A page on 127.0.0.1, on a port the system picks, that the browser is
    sent back to once the person has answered."""

    def __init__(self):
        answers = self.answers = []
        arrived = self.arrived = threading.Event()

        class Page(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlparse(self.path)
                if url.path != "/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                answers.append({key: values[0] for key, values in parse_qs(url.query).items()})
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"Signed in. You can close this tab and go back to the terminal.")
                arrived.set()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Page)
        self.redirect_uri = f"http://127.0.0.1:{self.server.server_port}/callback"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    async def wait(self):
        await asyncio.to_thread(self.arrived.wait)
        answer = self.answers[-1]
        self.arrived.clear()
        if "code" not in answer:
            raise SignInRefused(answer.get("error", "Mainline did not sign the CLI in."))
        return AuthorizationCodeResult(code=answer["code"], state=answer.get("state"), iss=answer.get("iss"))

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class AskingToWrite(OAuthClientProvider):
    """Mainline's challenge names only reading, and the MCP client asks for
    what the challenge names, so the CLI adds what it needs back in."""

    async def _perform_authorization_code_grant(self):
        self.context.client_metadata.scope = union_scopes(self.context.client_metadata.scope, SCOPES)
        return await super()._perform_authorization_code_grant()


class SignIn:
    """Connections to one Mainline, signing in through the browser when the
    keychain has no sign-in that still works."""

    def __init__(self, server_url, say, keychain=keyring, open_browser=webbrowser.open):
        self.server_url = server_url
        self.say = say
        self.storage = KeychainStorage(server_url, keychain)
        self.open_browser = open_browser
        self.callback = None

    def connect(self):
        from mcp.client.streamable_http import streamable_http_client

        return streamable_http_client(self.server_url, http_client=create_mcp_http_client(auth=self._provider()))

    def _provider(self):
        if self.callback is None:
            self.callback = LoopbackCallback()
        metadata = OAuthClientMetadata(
            redirect_uris=[self.callback.redirect_uri],
            client_name="Mainline CLI",
            scope=SCOPES,
            grant_types=["authorization_code", "refresh_token"],
            token_endpoint_auth_method="none",
        )
        return AskingToWrite(
            server_url=self.server_url,
            client_metadata=metadata,
            storage=self.storage,
            redirect_handler=self._send_browser,
            callback_handler=self.callback.wait,
            client_metadata_url=client_metadata_url(self.server_url),
        )

    async def _send_browser(self, url):
        self.say("Sign in to Mainline in your browser. If it doesn't open, go to:")
        self.say(url)
        self.open_browser(url)

    def close(self):
        if self.callback:
            self.callback.close()
