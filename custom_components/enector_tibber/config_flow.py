"""Single KSEM setup."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DOMAIN
from .ksem import Client, InvalidAuth


def secret():
    return selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
    )


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                client = Client(user_input)
                try:
                    await client.authenticate(fingerprint=client.pin)
                finally:
                    await client.session.close()
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Exception:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(client.host)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="ENECTOR", data=user_input)
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("host"): str,
                    vol.Required("fingerprint"): str,
                    vol.Required("username"): str,
                    vol.Required("password"): secret(),
                    vol.Required("client_id"): str,
                    vol.Required("client_secret"): secret(),
                }
            ),
        )


class Options(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        old = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required("testing", default=old.get("testing", True)): bool,
                    vol.Optional("battery", default=old.get("battery", "")): str,
                }
            ),
        )
