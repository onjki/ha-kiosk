"""Verify discovered and manually entered hosts with direct tablet enrollment."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from homeassistant.helpers.network import NoURLAvailableError
from .enroll import Pending
from .scanner import scanner_url
from . import DOMAIN
from .client import connect, PairingError


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return DashboardOptions()

    host = ""

    async def async_step_zeroconf(self, discovery_info):
        try:
            self.host = str(next(ip for ip in discovery_info.ip_addresses if ip.version == 4))
        except StopIteration:
            return self.async_abort(reason="no_ipv4")
        pin = discovery_info.properties.get("pin")
        if not pin:
            return self.async_abort(reason="missing_pin")
        await self.async_set_unique_id(pin)
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": discovery_info.hostname}
        return await self.async_step_user()

    async def async_step_reauth(self, entry_data):
        self.host = entry_data["host"]
        return await self.async_step_user()

    async def async_step_reconfigure(self, user_input=None):
        self.host = self._get_reconfigure_entry().data["host"]
        return await self.async_step_user(user_input)

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            self.host = user_input["host"].strip()
            return await self.async_step_method()
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required("host", default=self.host): str,
        }))

    async def async_step_method(self, user_input=None):
        return self.async_show_menu(step_id="method", menu_options=["approve", "camera", "pin", "legacy"])

    async def begin(self, method):
        self.pending = Pending()
        try:
            expected = self.unique_id
            if self.source == "reauth":
                expected = self._get_reauth_entry().unique_id
            elif self.source == "reconfigure":
                expected = self._get_reconfigure_entry().unique_id
            await self.pending.begin(self.host, method, expected)
        except PairingError:
            return self.async_abort(reason="closed")
        except (OSError, TimeoutError, ValueError):
            return self.async_abort(reason="unreachable")
        return None

    async def async_step_approve(self, user_input=None):
        if user_input is None:
            error = await self.begin("approve")
            if error:
                return error
            code = self.pending.code
            return self.async_show_form(step_id="approve", data_schema=vol.Schema({}),
                                        description_placeholders={"code": code[:4] + " " + code[4:]})
        return await self.finish("")

    async def async_step_pin(self, user_input=None):
        if user_input is None:
            error = await self.begin("code")
            if error:
                return error
            return self.async_show_form(step_id="pin", data_schema=vol.Schema({
                vol.Required("pin"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}))
        return await self.finish(user_input["pin"].replace(" ", ""))

    async def async_step_camera(self, user_input=None):
        if user_input is not None:
            self.scanned = user_input["scan"]
            return self.async_external_step_done(next_step_id="scanned")
        error = await self.begin("code")
        if error:
            return error
        try:
            url = scanner_url(self.hass, self.flow_id)
        except NoURLAvailableError:
            self.pending.close()
            return self.async_abort(reason="needs_https")
        return self.async_external_step(step_id="camera", url=url)

    async def async_step_scanned(self, user_input=None):
        return await self.finish(self.scanned)

    async def finish(self, secret):
        try:
            pairing = await self.pending.finish(secret)
        except (PairingError, ValueError, OSError, TimeoutError):
            return self.async_abort(reason="expired")
        return await self.async_step_legacy({"pairing": pairing})

    def async_remove(self):
        if getattr(self, "pending", None):
            self.pending.close()
        super().async_remove()

    async def async_step_legacy(self, user_input=None):

        errors = {}
        if user_input is not None:
            pairing = user_input["pairing"].strip().lower()
            try:
                _, writer, state = await connect(self.host, pairing)
            except PairingError:
                errors["base"] = "invalid_auth"
            except (OSError, ValueError, TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                writer.close()
                pin = pairing.split(".")[0]
                data = dict(host=self.host, pairing=pairing)
                if self.source in ("reauth", "reconfigure"):
                    entry = self._get_reauth_entry() if self.source == "reauth" else self._get_reconfigure_entry()
                    if pin != entry.unique_id:
                        return self.async_abort(reason="wrong_device")
                    return self.async_update_reload_and_abort(entry, data_updates=data)
                if self.unique_id and self.unique_id != pin:
                    return self.async_abort(reason="wrong_device")
                await self.async_set_unique_id(pin)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=state["hostname"], data=data)
        return self.async_show_form(step_id="legacy", errors=errors, data_schema=vol.Schema({
            vol.Required("pairing"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        }))


class DashboardOptions(config_entries.OptionsFlow):
    """Manage the default room without changing tablet authentication."""

    async def async_step_init(self, user_input=None):
        from homeassistant.exceptions import HomeAssistantError
        from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

        entry = self.config_entry
        tablet = getattr(entry, "runtime_data", None)
        if not tablet or not tablet.last_update_success:
            return self.async_abort(reason="dashboard_offline")
        if tablet.data.get("dashboard_config") not in ("local", "managed"):
            return self.async_abort(reason="dashboard_missing")
        saved = entry.options.get("dashboard", {})
        values = {**saved, **{f"slot_{i}": e for i, e in enumerate(saved.get("controls", []), 1)}}
        values.update(entry.options.get("doorbell", {}))
        errors = {}
        if user_input is not None:
            values = user_input
            settings = {k: values[k] for k in ("temperature", "humidity", "weather", "thermostat")
                        if values.get(k)}
            room = values.get("room", "").strip()
            if room:
                settings["room"] = room
            controls = [values[key] for i in range(1, 8) if values.get(key := f"slot_{i}")]
            if controls:
                settings["controls"] = controls
            if values.get("reset"):
                settings = {}
            elif bool(values.get("ring_sensor")) != bool(values.get("door_camera")):
                errors["base"] = "doorbell_pair"
            elif len(controls) != len(set(controls)):
                errors["base"] = "duplicate_control"
            elif len(room) > 32 or (room and not room.isprintable()):
                errors["room"] = "invalid_room"
            if not errors:
                try:
                    await tablet.command("dashboard", settings)
                except HomeAssistantError:
                    errors["base"] = "delivery_failed"
                else:
                    options = {**entry.options, "dashboard": settings}
                    options.pop("doorbell", None)
                    if values.get("ring_sensor") and not values.get("reset"):
                        options["doorbell"] = {k: values[k] for k in ("ring_sensor", "door_camera")}
                    return self.async_create_entry(title="", data=options)

        def optional(key):
            return vol.Optional(key, description={"suggested_value": values[key]} if key in values else {})

        schema = {optional("room"): str}
        schema[optional("ring_sensor")] = EntitySelector(EntitySelectorConfig(domain="binary_sensor"))
        schema[optional("door_camera")] = EntitySelector(EntitySelectorConfig(domain="camera"))
        for i in range(1, 8):
            schema[optional(f"slot_{i}")] = EntitySelector(EntitySelectorConfig(
                domain=["light", "switch", "fan", "input_boolean"]))
        for key, domain in (("temperature", "sensor"), ("humidity", "sensor"),
                            ("weather", "weather"), ("thermostat", "climate")):
            schema[optional(key)] = EntitySelector(EntitySelectorConfig(domain=domain))
        schema[vol.Optional("reset", default=False)] = bool
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema), errors=errors)
