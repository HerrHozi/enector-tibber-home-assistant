"""Local KSEM web login. Supply the device-specific settings at setup."""

import re

import aiohttp


class InvalidAuth(Exception):
    pass


class CannotConnect(Exception):
    pass


class Client:
    def __init__(self, data, testing=True):
        self.host = data["host"].strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", self.host):
            raise ValueError
        pin = bytes.fromhex(data["fingerprint"].replace(":", ""))
        if len(pin) != 32:
            raise ValueError
        self.pin = aiohttp.Fingerprint(pin)
        self.testing = testing
        self.form = {
            k: data[k] for k in ("username", "password", "client_id", "client_secret")
        }
        self.session = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar())

    async def authenticate(self, *, fingerprint):
        async with self.session.post(
            f"https://{self.host}/api/web-login/token",
            data={"grant_type": "password", **self.form},
            ssl=fingerprint,
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=10),
        ) as response:
            if response.status in (400, 401, 403):
                raise InvalidAuth
            if response.status != 200:
                raise CannotConnect
            token = (await response.json(content_type=None)).get("access_token")
            if not isinstance(token, str) or not token:
                raise CannotConnect
            return token
