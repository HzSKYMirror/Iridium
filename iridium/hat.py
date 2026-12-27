import re
from typing import Optional, Tuple

from mcdreforged.api.all import *

from iridium.config import config
from iridium.utils import (
	check_cooldown,
	check_permission,
	extract_compound,
	is_air as _is_air,
	item_id,
	looks_like_item_snbt,
	mark_cooldown,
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


def _can_swap(version: Version) -> bool:
	return is_at_least(version, "1.8")


def _entitydata_query(player: str) -> str:
	return f"entitydata {sanitize_name(player)} {{}}"


def _selected_query(player: str, version: Version) -> str:
	name = sanitize_name(player)
	if is_at_least(version, "1.13"):
		return f"data get entity {name} SelectedItem"
	return _entitydata_query(player)


def _offhand_path(version: Version) -> str:
	if is_at_least(version, "1.21.5"):
		return "equipment.offhand"
	return "Inventory[{Slot:-106b}]"


def _head_slot(version: Version) -> str:
	if is_at_least(version, "1.13"):
		return "armor.head"
	return "slot.armor.head"


def _hand_slot(version: Version, hotbar_index: int = 0) -> str:
	if is_at_least(version, "1.13"):
		return "weapon.mainhand"
	if is_at_least(version, "1.9"):
		return "slot.weapon"
	return f"slot.hotbar.{hotbar_index}"


def _extract_head_item(payload: str, version: Version) -> Optional[str]:
	body = strip_data_prefix(payload)
	if is_at_least(version, "1.13") and not body.startswith("["):
		return None if _is_air(body) else body
	inventory = body if body.startswith("[") else extract_compound(body, "Inventory")
	entries = snbt_entries(inventory or "")
	if entries is None or not inventory.startswith("["):
		raise ValueError("invalid inventory")
	for entry in entries:
		slot = extract_compound(entry, "Slot")
		if slot is None or not re.fullmatch(r"-?\d+[bB]?", slot):
			raise ValueError("missing slot")
		if slot.rstrip("bB") == "103":
			if not looks_like_item_snbt(entry):
				raise ValueError("invalid helmet")
			return None if _is_air(entry) else entry
	return None


def _components_to_command_inner(components_compound: str) -> str:
	return ", ".join(f"{key}={value}" for key, value in snbt_fields(components_compound).items())


def _item_to_command_form(snbt: str, version: Version) -> Tuple[str, int]:
	name = item_id(snbt)
	if name is None:
		raise ValueError("invalid item")
	fields = snbt_fields(snbt)
	if is_at_least(version, "1.20.5"):
		inner = _components_to_command_inner(fields.get("components", ""))
		return (f"{name}[{inner}]" if inner else name), int(fields.get("count", "1"))
	tag = fields.get("tag", "")
	count = int(fields.get("Count", "1").rstrip("bB"))
	return name + (tag if tag != "{}" else ""), count


def _replace_with(player: str, slot: str, item_snbt: str, version: Version) -> str:
	name = sanitize_name(player)
	if item_snbt == "minecraft:air":
		part, count = "air", 1
	else:
		part, count = _item_to_command_form(item_snbt, version)
	if not is_at_least(version, "1.13"):
		# Before flattening, count and data value precede the optional tag.
		base, _, tag = part.partition("{")
		damage = int((extract_compound(item_snbt, "Damage") or "0").rstrip("sS"))
		cmd = f"replaceitem entity {name} {slot} {base} {count} {damage}"
		return cmd + " {" + tag if tag else cmd
	cmd = f"replaceitem entity {name} {slot} {part}"
	return f"{cmd} {count}" if count != 1 else cmd


def _extract_item_payload(payload: str, version: Version) -> Optional[str]:
	body = strip_data_prefix(payload)
	if is_at_least(version, "1.13"):
		return body if looks_like_item_snbt(body) else None
	return parse_selected_item(body)


def _do_swap(server: PluginServerInterface, src: CommandSource, player: str, version: Version) -> bool:
	name = sanitize_name(player)
	head_slot = _head_slot(version)

	# 1.17+: true swap via offhand buffer — no need to rebuild item NBT
	if is_at_least(version, "1.17"):
		hand_raw = rcon_query(server, _selected_query(player, version))
		if hand_raw is None:
			src.reply(RText(tr("hat_query_failed"), RColor.red))
			return False
		hand = _extract_item_payload(hand_raw, version)
		if hand is None or _is_air(hand):
			src.reply(RText(tr("hand_is_empty"), RColor.red))
			return False

		# A missing NBT path and an RCON error both lack an item. Require a positive
		# response from the server conditional before touching the offhand buffer.
		path = _offhand_path(version)
		# Check both layouts so an incorrect force_version cannot bypass the guard.
		check = rcon_query(server, (
			f"execute unless data entity {name} Inventory[{{Slot:-106b}}] "
			f"unless data entity {name} equipment.offhand run data get entity {name} SelectedItemSlot"
		))
		if not check or not re.fullmatch(r"[0-8]", strip_data_prefix(check)):
			off = rcon_query(server, f"data get entity {name} {path}") if check is not None else None
			busy = off and not _is_air(strip_data_prefix(off))
			src.reply(RText(tr("hat_offhand_busy" if busy else "hat_query_failed"), RColor.red))
			return False

		# 1) save head -> offhand  2) hand -> head  3) offhand -> hand  4) clear offhand
		safe_execute(
			server,
			f"item replace entity {name} weapon.offhand from entity {name} {head_slot}",
		)
		safe_execute(
			server,
			f"item replace entity {name} {head_slot} from entity {name} weapon.mainhand",
		)
		safe_execute(
			server,
			f"item replace entity {name} weapon.mainhand from entity {name} weapon.offhand",
		)
		safe_execute(server, f"item replace entity {name} weapon.offhand with air")
		src.reply(RText(tr("hat_success"), RColor.green))
		return True

	# 1.13 removed entitydata. Query the selected stack and inventory separately.
	dump = rcon_query(server, _selected_query(player, version))
	if not dump:
		src.reply(RText(tr("hat_query_failed"), RColor.red))
		return False
	hand = _extract_item_payload(dump, version)
	if _is_air(hand):
		src.reply(RText(tr("hand_is_empty"), RColor.red))
		return False
	inventory = dump
	if is_at_least(version, "1.13"):
		inventory = rcon_query(server, f"data get entity {name} Inventory")
		if not inventory or not strip_data_prefix(inventory).startswith("["):
			src.reply(RText(tr("hat_query_failed"), RColor.red))
			return False
	try:
		head = _extract_head_item(inventory, version)
		index = 0
		if not is_at_least(version, "1.9"):
			index = int(extract_compound(strip_data_prefix(dump), "SelectedItemSlot") or "-1")
			if not 0 <= index <= 8:
				raise ValueError("invalid hotbar slot")
		hand_slot = _hand_slot(version, index)
		to_head = _replace_with(player, head_slot, hand, version)
		to_hand = _replace_with(player, hand_slot, head or "minecraft:air", version)
	except ValueError:
		src.reply(RText(tr("hat_query_failed"), RColor.red))
		return False
	safe_execute(server, to_head)
	safe_execute(server, to_hand)

	src.reply(RText(tr("hat_success"), RColor.green))
	return True


def do_hat(server: PluginServerInterface, src: CommandSource) -> None:
	player = require_player(src)
	if player is None:
		return
	if not check_permission(src, config.hat_permission):
		return
	version = require_version(server, src)
	if version is None:
		return
	if not _can_swap(version):
		src.reply(RText(tr("hat_unsupported_version", str(version)), RColor.red))
		return
	if not server.is_rcon_running():
		src.reply(RText(tr("hat_need_rcon"), RColor.red))
		return
	if not check_cooldown(src, player, "hat", config.hat_cooldown_seconds):
		return

	if _do_swap(server, src, player, version):
		mark_cooldown(player, "hat")
		server.logger.info(f"[Iridium] !!hat: {player} swapped hand/head gear")


def register(server: PluginServerInterface) -> None:
	if not config.hat_enabled:
		return
	server.register_command(Literal("!!hat").runs(lambda src: do_hat(server, src)))
	server.register_help_message("!!hat", tr("hat_help"), permission=config.hat_permission)
