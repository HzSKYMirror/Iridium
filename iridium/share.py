import json
import math
import re
import threading
import time
from typing import Dict, Optional, Tuple

from mcdreforged.api.all import *

from iridium.config import config
from iridium.utils import (
	check_permission,
	is_air as _is_air,
	item_id,
	looks_like_item_snbt,
	parse_selected_item,
	require_player,
	rcon_query,
	safe_execute,
	sanitize_name,
	snbt_entries,
	snbt_fields,
	strip_data_prefix,
)
from iridium.version_util import is_at_least, require_version, tr

# pending share requests: player -> (src, version, expire_ts, timer)
_pending: Dict[str, Tuple[CommandSource, Version, float, threading.Timer]] = {}
_pending_lock = threading.Lock()

PENDING_TTL = 5.0
# Keep tellraw well under typical command-length limits
MAX_SNBT_LEN = 20000

PLAYER_DATA_RE = re.compile(
	r"^(?P<name>\S+) has the following entity data: (?P<data>.*)$",
	re.IGNORECASE,
)


def _can_read_selected_item(version: Version) -> bool:
	return is_at_least(version, "1.8")


def _query_command(player: str, version: Version) -> str:
	name = sanitize_name(player)
	if is_at_least(version, "1.13"):
		return f"data get entity {name} SelectedItem"
	return f"entitydata {name} {{}}"


def _sound_command(player: str, version: Version) -> str:
	name = sanitize_name(player)
	# Play at the player so @a nearby can hear; default command origin is often too far
	if is_at_least(version, "1.13"):
		return f"execute at {name} run playsound minecraft:entity.arrow.hit_player master @a ~ ~ ~ 64 1"
	if is_at_least(version, "1.9"):
		return f"execute {name} ~ ~ ~ playsound minecraft:entity.arrow.hit_player master @a ~ ~ ~ 64 1"
	return f"execute {name} ~ ~ ~ playsound random.successful_hit @a ~ ~ ~ 64 1"


def _item_id(item_snbt: str) -> str:
	return item_id(item_snbt) or "?"


def _unquote(value: str) -> str:
	if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
		return value[1:-1].replace("\\" + value[0], value[0]).replace("\\\\", "\\")
	return value


def _extract_custom_name(item_snbt: str) -> Optional[str]:
	fields = snbt_fields(item_snbt)
	components = snbt_fields(fields.get("components", ""))
	display = snbt_fields(snbt_fields(fields.get("tag", "")).get("display", ""))
	value = components.get("minecraft:custom_name") or components.get("custom_name") or display.get("Name")
	if not value:
		return None
	name = _unquote(value)
	if name.startswith("{"):
		name = _unquote(snbt_fields(name).get("text", ""))
	return _strip_mc_codes(name).strip() or None


def _humanize_id(item_id: str) -> str:
	"""kubejs:time_twister_wireless -> Time Twister Wireless"""
	path = item_id.split(":", 1)[-1]
	parts = [p for p in path.replace("-", "_").split("_") if p]
	if not parts:
		return item_id
	return " ".join(p[:1].upper() + p[1:] for p in parts)


def _translate_key(item_id: str) -> str:
	"""Guess client language key from item id (best-effort)."""
	if ":" not in item_id:
		return f"item.minecraft.{item_id}"
	ns, path = item_id.split(":", 1)
	if ns == "minecraft":
		return f"item.minecraft.{path}"
	return f"item.{ns}.{path}"


def _display_json(item_snbt: str) -> str:
	custom = _extract_custom_name(item_snbt)
	if custom:
		return json.dumps({"text": custom}, ensure_ascii=False)
	name = _item_id(item_snbt)
	return json.dumps({"translate": _translate_key(name), "fallback": _humanize_id(name)})


def _component_value(raw: str, depth: int = 0):
	"""Convert component SNBT to a JSON-compatible tellraw value."""
	if depth > 32:
		raise ValueError("nested component too deep")
	if raw.startswith("{"):
		return {k: _component_value(v, depth + 1) for k, v in snbt_fields(raw).items()}
	if raw.startswith("["):
		values = re.sub(r"^\[[BIL];", "[", raw)
		return [_component_value(v, depth + 1) for v in snbt_entries(values) or []]
	if re.fullmatch(r"[-+]?\d+[bBsSlL]?", raw):
		return int(raw.rstrip("bBsSlL"))
	if re.fullmatch(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?[fFdD]?", raw):
		value = float(raw.rstrip("fFdD"))
		if not math.isfinite(value):
			raise ValueError("non-finite component")
		return value
	if raw in ("true", "false"):
		return raw == "true"
	return _unquote(raw)


def _strip_mc_codes(text: str) -> str:
	return re.sub(r"§[0-9a-fk-orA-FK-OR]", "", text)


def _build_tellraw(player: str, item_snbt: str, version: Version) -> str:
	if len(item_snbt) > MAX_SNBT_LEN:
		# Never truncate an SNBT compound in the middle of a tag.
		item_snbt = json.dumps({"id": _item_id(item_snbt)})
	display = json.loads(_display_json(item_snbt))
	display["color"] = "aqua"
	if is_at_least(version, "1.20.5"):
		try:
			stack = _component_value(item_snbt)
		except (ValueError, OverflowError):
			stack = {"id": _item_id(item_snbt)}
		if is_at_least(version, "1.21.5"):
			display["hover_event"] = {"action": "show_item", **stack}
		else:
			display["hoverEvent"] = {"action": "show_item", "contents": stack}
	else:
		display["hoverEvent"] = {"action": "show_item", "value": item_snbt}

	payload = [
		{"text": "[Iridium] ", "color": "gray"},
		{"text": sanitize_name(player) or player, "color": "yellow"},
		{"text": f" {tr('share_showing')} "},
		display,
	]
	return "tellraw @a " + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _send_share(
	server: PluginServerInterface,
	src: CommandSource,
	player: str,
	item_snbt: str,
	version: Version,
) -> bool:
	if _is_air(item_snbt):
		src.reply(RText(tr("hand_is_empty"), RColor.red))
		return False
	safe_execute(server, _build_tellraw(player, item_snbt, version))
	if config.share_sound:
		safe_execute(server, _sound_command(player, version))
	server.logger.info(
		f"[Iridium] !!share: {player} shared item id={_item_id(item_snbt)} "
		f"({len(item_snbt)} chars)"
	)
	src.reply(RText(tr("share_done"), RColor.green))
	return True


def _extract_item(payload: str, version: Version) -> Optional[str]:
	"""Normalize an entity-data payload into a single-item SNBT string, or None."""
	if not payload:
		return None
	body = strip_data_prefix(payload)
	if is_at_least(version, "1.13"):
		return body if looks_like_item_snbt(body) else None
	return parse_selected_item(body)


def cancel_pending() -> None:
	with _pending_lock:
		for _, _, _, timer in _pending.values():
			timer.cancel()
		_pending.clear()


def do_share(server: PluginServerInterface, src: CommandSource) -> None:
	player = require_player(src)
	if player is None:
		return
	if not check_permission(src, config.share_permission):
		return
	version = require_version(server, src)
	if version is None:
		return
	if not _can_read_selected_item(version):
		src.reply(RText(tr("share_unsupported_version", str(version)), RColor.red))
		return

	query = _query_command(player, version)
	raw = rcon_query(server, query)
	if raw is not None:
		item = _extract_item(raw, version)
		if item is None:
			src.reply(RText(tr("hand_is_empty"), RColor.red))
			return
		_send_share(server, src, player, item, version)
		return

	def _timeout_notice() -> None:
		with _pending_lock:
			pending = _pending.get(player)
			if pending is None or pending[3] is not timer:
				return
			del _pending[player]
		src.reply(RText(tr("share_timeout"), RColor.red))

	timer = threading.Timer(PENDING_TTL, _timeout_notice)
	timer.daemon = True
	with _pending_lock:
		previous = _pending.get(player)
		if previous is not None:
			previous[3].cancel()
		_pending[player] = (src, version, time.monotonic() + PENDING_TTL, timer)
	timer.start()
	safe_execute(server, query)


def handle_info(server: PluginServerInterface, info: Info) -> None:
	if info.is_player or not info.content:
		return
	match = PLAYER_DATA_RE.match(info.content)
	if match is None:
		return
	name = match.group("name")
	with _pending_lock:
		pending = _pending.pop(name, None)
	if pending is None:
		return
	src, version, expire, timer = pending
	timer.cancel()
	if time.monotonic() >= expire:
		src.reply(RText(tr("share_timeout"), RColor.red))
		return
	item = _extract_item(match.group(0), version)
	if item is None:
		src.reply(RText(tr("hand_is_empty"), RColor.red))
		return
	_send_share(server, src, name, item, version)


def register(server: PluginServerInterface) -> None:
	if not config.share_enabled:
		return
	server.register_command(Literal("!!share").runs(lambda src: do_share(server, src)))
	server.register_help_message("!!share", tr("share_help"), permission=config.share_permission)
