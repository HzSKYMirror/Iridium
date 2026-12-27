import re
import time
from typing import Dict, List, Optional

from mcdreforged.api.all import *

from iridium.version_util import tr

DATA_PREFIX_RE = re.compile(r"^\S+ has the following entity data: ", re.IGNORECASE)
_FIELD_RE = re.compile(r"""(?:"([^"]+)"|'([^']+)'|([\w.+-]+))\s*:\s*(.+)""", re.DOTALL)
_ITEM_ID_RE = re.compile(r"(?:[a-z0-9_.-]+:)?[a-z0-9_./-]+")
# Only allow Minecraft-safe name characters
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_]")
MAX_NAME_LEN = 32

# player -> last success timestamp
_cooldowns: Dict[str, float] = {}


def sanitize_name(raw: str) -> str:
	"""Keep only [A-Za-z0-9_], cap length. Empty string means invalid."""
	return SAFE_NAME_RE.sub("", raw or "").strip()[:MAX_NAME_LEN]


def sanitize_cmd(text: str) -> str:
	"""Neutralize characters that could split a console/RCON command line."""
	# Newlines/carriage returns would create a second command on stdin
	return (text or "").replace("\r", " ").replace("\n", " ")


def safe_execute(server: PluginServerInterface, command: str) -> None:
	server.execute(sanitize_cmd(command))


def check_permission(src: CommandSource, level: int) -> bool:
	if src.has_permission(level):
		return True
	src.reply(RText(tr("required_permission", level), RColor.red))
	return False


def require_player(src: CommandSource) -> Optional[str]:
	if not src.is_player:
		src.reply(RText(tr("player_only"), RColor.red))
		return None
	return src.get_info().player


def check_cooldown(src: CommandSource, player: str, bucket: str, seconds: int) -> bool:
	"""Return True if the player may proceed. seconds <= 0 disables the limit."""
	if seconds <= 0:
		return True
	key = f"{bucket}:{player}"
	now = time.monotonic()
	last = _cooldowns.get(key)
	if last is not None and now - last < seconds:
		remain = max(1, int(seconds - (now - last) + 0.999))
		src.reply(RText(tr("on_cooldown", remain), RColor.red))
		return False
	return True


def mark_cooldown(player: str, bucket: str) -> None:
	_cooldowns[f"{bucket}:{player}"] = time.monotonic()


def strip_data_prefix(payload: str) -> str:
	"""Strip the '<name> has the following entity data: ' prefix."""
	return DATA_PREFIX_RE.sub("", payload, count=1).strip()


def snbt_entries(text: str) -> Optional[List[str]]:
	"""Split only top-level entries. Reject incomplete RCON replies before using any item."""
	text = text.strip()
	if len(text) < 2 or (text[0], text[-1]) not in (("{", "}"), ("[", "]")):
		return None
	entries = []
	start = 1
	stack = []
	quote = None
	escaped = False
	for i in range(1, len(text) - 1):
		char = text[i]
		if quote:
			if escaped:
				escaped = False
			elif char == "\\":
				escaped = True
			elif char == quote:
				quote = None
		elif char in ("'", '"'):
			quote = char
		elif char in "[{":
			stack.append("]" if char == "[" else "}")
		elif char in "]}":
			if not stack or stack.pop() != char:
				return None
		elif char == "," and not stack:
			entries.append(text[start:i].strip())
			start = i + 1
	if stack or quote:
		return None
	last = text[start:-1].strip()
	if last:
		entries.append(last)
	return entries


def snbt_fields(payload: str) -> Dict[str, str]:
	if not payload.lstrip().startswith("{"):
		return {}
	fields = {}
	for entry in snbt_entries(payload) or []:
		match = _FIELD_RE.fullmatch(entry)
		if match is None:
			return {}
		key = match[1] or match[2] or match[3]
		fields[key] = match[4]
	return fields


def extract_compound(payload: str, key: str) -> Optional[str]:
	return snbt_fields(payload).get(key)


def item_id(snbt: str) -> Optional[str]:
	value = snbt_fields(snbt).get("id", "").strip("\"'")
	return value if _ITEM_ID_RE.fullmatch(value) else None


def looks_like_item_snbt(snbt: str) -> bool:
	return bool(snbt and item_id(snbt))


def is_air(snbt: Optional[str]) -> bool:
	return not snbt or item_id(snbt) in (None, "minecraft:air", "air")


def parse_selected_item(entity_nbt: str) -> Optional[str]:
	"""Read only the main hand, never the second (offhand) entry."""
	fields = snbt_fields(entity_nbt)
	selected = fields.get("SelectedItem")
	if selected is None:
		hands = snbt_entries(fields.get("HandItems", ""))
		selected = hands[0] if hands else None
	return selected if selected and looks_like_item_snbt(selected) else None


def online_player_names(server: PluginServerInterface) -> Optional[List[str]]:
	try:
		api = server.get_plugin_instance("online_player_api")
		if api is not None:
			return list(api.get_player_list())
	except Exception:
		pass
	try:
		import online_player_api
		return list(online_player_api.get_player_list())
	except Exception:
		return None


def rcon_query(server: PluginServerInterface, command: str) -> Optional[str]:
	if not server.is_rcon_running():
		return None
	try:
		return server.rcon_query(command)
	except Exception as e:
		server.logger.debug(f"RCON query failed: {e}")
		return None
