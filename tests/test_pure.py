"""Pure-function unit tests (no live MCDR server required)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcdreforged.api.all import Version

from iridium.calculator import CalcError, safe_eval
from iridium.hat import (
	_components_to_command_inner,
	_extract_head_item,
	_hand_slot,
	_head_slot,
	_item_to_command_form,
	_is_air,
)
from iridium.head import _give_head_command
from iridium.utils import (
	extract_compound,
	looks_like_item_snbt,
	parse_selected_item,
	sanitize_cmd,
	sanitize_name,
	strip_data_prefix,
)


def test_strip_prefix():
	payload = 'Notch has the following entity data: {id:"minecraft:stone",Count:1b}'
	assert strip_data_prefix(payload) == '{id:"minecraft:stone",Count:1b}'


def test_parse_selected_item():
	nbt = '{SelectedItem:{id:"minecraft:diamond_sword",Count:1b,tag:{Damage:1}},SelectedItemSlot:0}'
	assert parse_selected_item(nbt) == '{id:"minecraft:diamond_sword",Count:1b,tag:{Damage:1}}'


def test_extract_compound():
	nbt = '{foo:1,SelectedItem:{id:"minecraft:apple",Count:3b},bar:2}'
	assert extract_compound(nbt, "SelectedItem") == '{id:"minecraft:apple",Count:3b}'


def test_extract_list_field():
	nbt = '{HandItems:[{id:"minecraft:stone",Count:1b},{}]}'
	value = extract_compound(nbt, "HandItems")
	assert value is not None
	assert value.startswith("[")
	assert "minecraft:stone" in value


def test_parse_hand_items_fallback():
	nbt = '{HandItems:[{id:"minecraft:stone",Count:2b},{}]}'
	item = parse_selected_item(nbt)
	assert item == '{id:"minecraft:stone",Count:2b}'


def test_looks_like_item_snbt():
	assert looks_like_item_snbt('{id:"minecraft:stone",Count:1b}')
	assert not looks_like_item_snbt("No data found for SelectedItem")
	assert not looks_like_item_snbt("")
	assert not looks_like_item_snbt("{}")


def test_head_commands():
	assert (
		_give_head_command("Steve", "Notch", Version("1.20.5"))
		== 'give Steve minecraft:player_head[minecraft:profile="Notch"] 1'
	)
	assert (
		_give_head_command("Steve", "Notch", Version("1.16.5"))
		== 'give Steve minecraft:player_head{SkullOwner:"Notch"} 1'
	)
	assert (
		_give_head_command("Steve", "Notch", Version("1.12.2"))
		== 'give Steve minecraft:skull 1 3 {SkullOwner:"Notch"}'
	)
	assert (
		_give_head_command("Steve", 'Evil"name', Version("1.16.5"))
		== 'give Steve minecraft:player_head{SkullOwner:"Evilname"} 1'
	)
	assert (
		_give_head_command("Steve", 'Notch;give @a diamond', Version("1.16.5"))
		== 'give Steve minecraft:player_head{SkullOwner:"Notchgiveadiamond"} 1'
	)
	# component / NBT breakout attempts
	assert (
		_give_head_command("Steve", 'alex"}{id:"minecraft:stone', Version("1.16.5"))
		== 'give Steve minecraft:player_head{SkullOwner:"alexidminecraftstone"} 1'
	)
	assert (
		_give_head_command("Steve", 'x[minecraft:profile=y]', Version("1.20.5"))
		== 'give Steve minecraft:player_head[minecraft:profile="xminecraftprofiley"] 1'
	)
	# executor name is sanitized too
	assert (
		_give_head_command('Steve";give', "Notch", Version("1.16.5"))
		== 'give Stevegive minecraft:player_head{SkullOwner:"Notch"} 1'
	)
	# length cap
	assert (
		_give_head_command("Steve", "A" * 100, Version("1.16.5"))
		== 'give Steve minecraft:player_head{SkullOwner:"' + "A" * 32 + '"} 1'
	)


def test_item_form_modern():
	part, count = _item_to_command_form(
		'{id:"minecraft:diamond",count:2,components:{"minecraft:custom_name":"x"}}',
		Version("1.20.5"),
	)
	assert part == 'minecraft:diamond[minecraft:custom_name="x"]'
	assert count == 2


def test_components_to_command_inner():
	inner = _components_to_command_inner(
		'{"minecraft:custom_name":{text:"hi"}, "minecraft:damage":1, "minecraft:enchantments":{}}'
	)
	assert 'minecraft:custom_name={text:"hi"}' in inner
	assert "minecraft:damage=1" in inner
	assert "minecraft:enchantments={}" in inner


def test_item_form_legacy():
	part, count = _item_to_command_form(
		'{id:"minecraft:stone",Count:1b,tag:{display:{Name:"hi"}}}',
		Version("1.12.2"),
	)
	assert part == 'minecraft:stone{display:{Name:"hi"}}'
	assert count == 1


def test_slots():
	assert _head_slot(Version("1.20.1")) == "armor.head"
	assert _head_slot(Version("1.12.2")) == "slot.armor.head"
	assert _hand_slot(Version("1.20.1")) == "weapon.mainhand"
	assert _hand_slot(Version("1.12.2")) == "slot.weapon"
	assert _hand_slot(Version("1.8.9"), 3) == "slot.hotbar.3"
	assert _hand_slot(Version("1.8.9")) == "slot.hotbar.0"


def test_head_extract_1_12():
	payload = (
		'Steve has the following entity data: '
		'{SelectedItem:{id:"minecraft:stone",Count:1b},'
		'Inventory:[{Slot:103b,id:"minecraft:iron_helmet",Count:1b},{Slot:0b,id:"minecraft:dirt",Count:1b}]}'
	)
	item = _extract_head_item(payload, Version("1.12.2"))
	assert item is not None
	assert "iron_helmet" in item


def test_is_air():
	assert _is_air(None)
	assert _is_air("{}")
	assert _is_air('{id:"minecraft:air"}')
	assert not _is_air('{id:"minecraft:stone",Count:1b}')


def test_calculator():
	assert safe_eval("1+2*3") == 7
	assert safe_eval("(1+2)*(3-1)") == 6
	assert abs(safe_eval("10/4") - 2.5) < 1e-9
	assert safe_eval("2**10") == 1024
	assert safe_eval("2^10") == 1024
	try:
		safe_eval("__import__('os')")
		raise AssertionError("should reject")
	except CalcError:
		pass
	try:
		safe_eval("1;print(1)")
		raise AssertionError("should reject")
	except CalcError:
		pass


class _DummyServer:
	def get_server_information(self):
		return None


def test_motd_days_and_links():
	from datetime import datetime

	from iridium import join_tip
	from iridium.config import Config, apply_config

	cfg = Config()
	cfg.motd_start_day = "2020-01-01"
	cfg.motd_enabled = True
	apply_config(cfg)
	days = join_tip.server_days()
	assert days is not None
	assert days == (datetime.now() - datetime(2020, 1, 1)).days + 1

	pieces = join_tip.render_motd_line(
		"§e欢迎 §f{player}§e，官网 {link:§b打开|https://example.com}",
		"Steve",
		_DummyServer(),
	)
	assert pieces
	joined = "".join(p.to_plain_text() for p in pieces)
	assert "Steve" in joined
	assert "打开" in joined


def test_motd_placeholder_replacement():
	from iridium import join_tip
	from iridium.config import Config, apply_config

	cfg = Config()
	cfg.motd_start_day = ""
	cfg.motd_lines = ["hi {player} / {days} / {online}"]
	apply_config(cfg)
	text = join_tip.replace_placeholders("hi {player} / {days} / {online}", "Alex", _DummyServer())
	assert text == "hi Alex / ? / ?"


def test_motd_server_switch():
	from iridium import join_tip
	from iridium.config import Config, apply_config

	cfg = Config()
	cfg.motd_start_day = ""
	cfg.motd_lines = ["{server:survival} | {server:creative}"]
	cfg.motd_servers = [
		{"name": "survival", "display": "生存服", "color": "b"},
		{"name": "creative", "display": "创造服"},
	]
	apply_config(cfg)
	pieces = join_tip.render_motd_line(cfg.motd_lines[0], "Steve", _DummyServer())
	assert len(pieces) == 3
	assert pieces[0].to_plain_text() == "生存服"
	assert pieces[0].to_json_object()["clickEvent"] == {
		"action": "run_command", "value": "/server survival"
	}
	assert pieces[2].to_plain_text() == "创造服"
	assert pieces[2].to_json_object()["clickEvent"]["value"] == "/server creative"


def test_motd_server_mixed_with_link():
	from iridium import join_tip
	from iridium.config import Config, apply_config

	cfg = Config()
	cfg.motd_start_day = ""
	cfg.motd_lines = ["{server:survival} {link:官网|https://www.skymirror.top}"]
	cfg.motd_servers = [{"name": "survival", "display": "生存服"}]
	apply_config(cfg)
	pieces = join_tip.render_motd_line(cfg.motd_lines[0], "Steve", _DummyServer())
	events = [p.to_json_object().get("clickEvent", {}).get("value") for p in pieces]
	assert "/server survival" in events
	assert "https://www.skymirror.top" in events


def test_motd_server_sanitize():
	from iridium import join_tip
	from iridium.config import Config, apply_config

	assert join_tip.sanitize_server_name("survival") == "survival"
	assert join_tip.sanitize_server_name("@hub-2") == "hub-2"
	assert join_tip.sanitize_server_name('x";give @a diamond') == "xgiveadiamond"
	assert join_tip.sanitize_server_name("A" * 100) == "A" * 32
	cfg = Config()
	cfg.motd_start_day = ""
	cfg.motd_lines = ["{server:unknown}"]
	cfg.motd_servers = []
	apply_config(cfg)
	pieces = join_tip.render_motd_line("{server:unknown}", "Steve", _DummyServer())
	assert "".join(p.to_plain_text() for p in pieces) == "unknown"


def test_sanitize_name_and_cmd():
	assert sanitize_name("Steve") == "Steve"
	assert sanitize_name('Evil";give') == "Evilgive"
	assert sanitize_name("A" * 100) == "A" * 32
	assert sanitize_name("") == ""
	assert sanitize_cmd("give x\ngive y") == "give x give y"
	assert sanitize_cmd("a\r\nb") == "a  b"


def test_is_at_least_accepts_str():
	from mcdreforged.api.all import Version

	from iridium.version_util import is_at_least

	assert is_at_least(Version("1.20.1"), "1.8") is True
	assert is_at_least("1.20.1", "1.8") is True
	assert is_at_least("1.7.10", "1.13") is False
	assert is_at_least("1.12.2", "1.13") is False
	assert is_at_least("not-a-version", "1.8") is False


def test_share_query_sanitizes_player():
	from mcdreforged.api.all import Version

	from iridium.share import _build_tellraw, _query_command

	cmd = _query_command('Steve";op', Version("1.16.5"))
	assert 'Steveop' in cmd
	assert '";' not in cmd
	tr = _build_tellraw('Bad"name', '{id:"minecraft:stone",Count:1b}', Version("1.20.1"))
	assert "Badname" in tr


def test_extract_display_name():
	from iridium.share import _display_json, _humanize_id, _item_id, _translate_key

	assert _item_id('{id:"minecraft:stone",Count:1b}') == "minecraft:stone"
	assert _translate_key("minecraft:diamond") == "item.minecraft.diamond"
	assert _translate_key("kubejs:time_twister_wireless") == "item.kubejs.time_twister_wireless"
	assert _humanize_id("kubejs:time_twister_wireless") == "Time Twister Wireless"
	assert _humanize_id("minecraft:fluix_covered_cable") == "Fluix Covered Cable"
	assert '"text"' in _display_json('{id:"minecraft:diamond",tag:{display:{Name:"Shiny"}}}')
	disp = _display_json('{id:"kubejs:time_twister_wireless",Count:1b}')
	assert '"translate"' in disp
	assert "Time Twister Wireless" in disp
	assert "fallback" in disp
	assert "kubejs:time_twister_wireless" not in disp


def test_strip_json_comments():
	from datetime import date

	from iridium.config import _strip_json_comments, build_default_config_text

	# legacy JSON comment stripper still works
	assert json.loads(_strip_json_comments('{"a": 1 // x\n}'))["a"] == 1
	assert json.loads(_strip_json_comments('{"a": "http://x"}'))["a"] == "http://x"


def test_default_yaml_config():
	from datetime import date

	from iridium.config import _load_yaml_text, build_default_config_text

	data = _load_yaml_text(build_default_config_text())
	assert data["share"]["permission"] == 1
	assert data["head"]["permission"] == 1
	assert data["tips"]["permission"] == 2
	assert data["motd"]["start_day"] == date.today().strftime("%Y-%m-%d")
	assert any("skymirror.top" in line for line in data["motd"]["lines"])
	assert any("skymirror.top/qq" in line for line in data["motd"]["lines"])


def test_legacy_json_to_yaml_parse():
	from iridium.config import _try_load_dict_from_text

	assert _try_load_dict_from_text('{"permission": 2}')["permission"] == 2
	assert _try_load_dict_from_text('{\n // c\n "permission": 3\n} ')["permission"] == 3
	assert _try_load_dict_from_text("permission: 4\nmotd_start_day: '2020-01-01'\n")["permission"] == 4


def test_tips_cloud_url():
	from iridium.tips import _build_cloud_url

	assert (
		_build_cloud_url("https://x/sentence/random?limit=", 50)
		== "https://x/sentence/random?limit=50"
	)
	assert (
		_build_cloud_url("https://x/sentence/random", 10)
		== "https://x/sentence/random?limit=10"
	)
	assert _build_cloud_url("", 7).endswith("?limit=7")


def test_tips_extract_sentences():
	from iridium.tips import _extract_sentences

	data = {"sentences": [{"content": "A"}, {"content": "B"}]}
	assert _extract_sentences(data) == ["A", "B"]
	assert _extract_sentences(["a", "b", {"text": "c"}]) == ["a", "b", "c"]
	assert _extract_sentences({"data": {"sentences": [{"content": "x"}]}}) == ["x"]
	assert _extract_sentences(None) == []
	assert _extract_sentences({"sentences": []}) == []


def test_tips_parse_local():
	from iridium.tips import build_default_tips_text, parse_tips_text

	parsed = parse_tips_text(build_default_tips_text())
	assert len(parsed) >= 3
	assert all(isinstance(s, str) and s for s in parsed)
	# dedupe + ignore blanks
	text = "tips:\n  - a\n  - a\n  - ''\n  - b\n"
	assert parse_tips_text(text) == ["a", "b"]
	assert parse_tips_text("not a mapping") == []


def test_tips_fetch_pagination():
	from iridium import tips as tips_mod

	calls = {"n": 0}

	def fake_get_json(url):
		calls["n"] += 1
		# server caps a single response at 20 items
		limit = int(url.rsplit("=", 1)[-1])
		limit = min(limit, 20)
		base = calls["n"] * 1000
		return {"sentences": [{"content": f"tip-{base + i}"} for i in range(limit)]}

	original = tips_mod._http_get_json
	tips_mod._http_get_json = fake_get_json
	try:
		result = tips_mod.fetch_cloud_tips("https://x/random?limit=", 40)
	finally:
		tips_mod._http_get_json = original
	assert len(result) == 40
	assert len(set(result)) == 40
	# 20 + 20 => 2 requests
	assert calls["n"] == 2


def test_tips_render_plain():
	from iridium.tips import _render_tip

	msg = _render_tip("[Tips]", "§e你好")
	assert "你好" in msg.to_plain_text()
	assert "Tips" in msg.to_plain_text()


def test_tips_count_real_players():
	from iridium.tips import _count_real_players

	assert _count_real_players(["Steve", "Alex"], ["bot"]) == 2
	assert _count_real_players(["bot_1", "Alex"], ["bot"]) == 1
	assert _count_real_players(["BOT_X", "bot_y"], ["bot"]) == 0
	assert _count_real_players([], ["bot"]) == 0
	assert _count_real_players(["bot_1", "Steve"], []) == 2
	assert _count_real_players(["bot_1", "Steve"], ["", "bot"]) == 1


def test_default_config_has_tips():
	from iridium.config import _load_yaml_text, build_default_config_text

	data = _load_yaml_text(build_default_config_text())
	tips = data["tips"]
	assert tips["enabled"] is True
	assert tips["permission"] == 2
	assert tips["interval_seconds"] == 300
	assert tips["source"] == "cloud"
	assert tips["cache_size"] == 40
	assert "limit=" in tips["cloud_url"]
	assert tips["ignore_prefixes"] == ["bot"]


def test_config_normalize_legacy_flat():
	from iridium.config import Config, config_to_flat, normalize_to_blocks

	old = {
		"permission": 2,
		"head_cooldown_seconds": 99,
		"motd_lines": ["hi"],
		"tips_enabled": False,
		"force_version": "1.20.1",
	}
	blocks, changed = normalize_to_blocks(old)
	assert changed is True
	# 新字段被补齐
	assert blocks["motd"]["servers"][0]["name"] == "lobby"
	assert blocks["tips"]["cache_size"] == 40
	assert blocks["tips"]["interval_seconds"] == 300
	assert blocks["tips"]["permission"] == 2
	# 用户值不被覆盖
	assert blocks["head"]["cooldown_seconds"] == 99
	assert blocks["tips"]["enabled"] is False
	cfg = Config.deserialize(config_to_flat(blocks, "2026-12-16"))
	assert cfg.permission == 2
	assert cfg.share_permission == 2
	assert cfg.head_permission == 2
	assert cfg.tips_permission == 2
	assert cfg.head_cooldown_seconds == 99
	assert cfg.force_version == "1.20.1"


def test_config_normalize_blocks_and_permissions():
	from iridium.config import Config, config_to_flat, normalize_to_blocks

	partial = {
		"share": {"permission": 0, "sound": False},
		"tips": {"permission": 1, "interval_seconds": 60},
	}
	blocks, changed = normalize_to_blocks(partial)
	assert changed is True
	assert blocks["share"]["enabled"] is True
	assert blocks["hat"]["permission"] == 1
	assert blocks["tips"]["cache_size"] == 40
	cfg = Config.deserialize(config_to_flat(blocks, "2026-12-16"))
	assert cfg.share_permission == 0
	assert cfg.share_sound is False
	assert cfg.hat_permission == 1
	assert cfg.tips_permission == 1
	assert cfg.tips_interval_seconds == 60


def test_join_config_migration():
	from iridium.config import Config, config_to_flat, normalize_to_blocks

	data = {"permission": 3, "hat_permission": 2, "join_tip": {"delay_seconds": 0}}
	blocks, changed = normalize_to_blocks(data)
	assert changed and normalize_to_blocks(blocks)[1] is False
	cfg = Config.deserialize(config_to_flat(blocks, ""))
	assert cfg.join_tip and cfg.join_tip_delay_seconds == 0
	assert cfg.join_tip_permission == 3 and cfg.hat_permission == 2
	assert normalize_to_blocks({"join_tip": False})[0]["join_tip"]["enabled"] is False


def test_join_permissions_and_online():
	from unittest.mock import Mock, patch
	from iridium import join_tip, tips
	from iridium.config import config

	server = Mock()
	server.get_permission_level.return_value = 1
	api = server.get_plugin_instance.return_value
	api.get_player_list.return_value = ["Bot_1", "Steve"]
	assert join_tip.online_hint(server) == "2" and tips._has_players(server)
	api.get_player_list.return_value = ["Bot_1"]
	assert not tips._has_players(server)
	with patch.multiple(config, motd_permission=2, join_tip_permission=1, hat_enabled=False, head_permission=3):
		join_tip.send_join_message(server, "Steve")
		server.tell.assert_called_once()
		text = server.tell.call_args[0][1].to_plain_text()
		assert "!!share" in text and "!!hat" not in text and "!!head" not in text
		server.get_permission_level.return_value = 0
		join_tip.send_join_message(server, "Steve")
		server.tell.assert_called_once()


def test_unload_pending_work():
	from unittest.mock import Mock, patch
	from iridium import join_tip, share, tips
	from iridium.config import config

	server = Mock()
	server.is_rcon_running.return_value = False
	server.get_server_information.return_value.version = "1.20.4"
	src = Mock(is_player=True)
	src.get_info.return_value.player = "Steve"
	with patch.multiple(config, tips_enabled=True, join_tip_delay_seconds=30.0):
		join_tip.on_player_joined(server, "Steve", None)
		join_tip.on_player_left(server, "Steve")
		assert not join_tip._timers
		share.do_share(server, src)
		assert "Steve" in share._pending
		share.cancel_pending()
		assert not share._pending
		tips._ready.clear()
		tips.start_scheduler(server)
		thread = tips._scheduler_thread
		tips.stop_scheduler()
		assert not thread.is_alive()
		server.broadcast.assert_not_called()


def test_swap_offhand_check():
	from unittest.mock import Mock
	from iridium.hat import _do_swap

	hand = 'Steve has the following entity data: {id:"minecraft:stone", count:1}'
	for version, path in [("1.20.4", "Inventory[{Slot:-106b}]"), ("1.21.5", "equipment.offhand")]:
		for check in (None, "", "Test failed", "unknown result"):
			server = Mock()
			server.rcon_query.side_effect = [hand, check, '{id:"minecraft:shield"}']
			assert not _do_swap(server, Mock(), "Steve", Version(version))
			server.execute.assert_not_called()
		server = Mock()
		server.rcon_query.side_effect = [hand, "Steve has the following entity data: 2"]
		assert _do_swap(server, Mock(), "Steve", Version(version))
		assert path in server.rcon_query.call_args[0][0]
		assert server.execute.call_count == 4


def test_swap_legacy_and_flattened():
	from unittest.mock import Mock
	from iridium.hat import _do_swap, _replace_with

	hand = '{id:"minecraft:stone", Count:2b, Damage:3s, tag:{display:{Name:"},["}}}'
	legacy = _replace_with("Steve", "slot.armor.head", hand, Version("1.12.2"))
	assert legacy.endswith('minecraft:stone 2 3 {display:{Name:"},["}}')
	server = Mock()
	server.rcon_query.side_effect = [hand, '[{Slot:103b, id:"minecraft:iron_helmet", Count:1b, tag:{Damage:2}}]']
	assert _do_swap(server, Mock(), "Steve", Version("1.16.5"))
	assert server.rcon_query.call_args_list[0][0][0] == "data get entity Steve SelectedItem"
	assert server.execute.call_args[0][0].endswith("weapon.mainhand minecraft:iron_helmet{Damage:2}")
	server.reset_mock()
	server.rcon_query.side_effect = [hand, '[{Slot:103b,id:"minecraft:iron_helmet"']
	assert not _do_swap(server, Mock(), "Steve", Version("1.16.5"))
	server.execute.assert_not_called()


def test_share_components_and_nested_items():
	from iridium.share import _build_tellraw, _extract_item, _item_id

	item = ('{components:{"minecraft:custom_name":{text:"A ] } B"},'
		'"minecraft:custom_data":{id:"minecraft:air",list:[I;1,2]}},id:"minecraft:stone",count:3}')
	assert not _is_air(item) and _item_id(item) == "minecraft:stone"
	assert _extract_item("{SelectedItem:" + item + "}", Version("1.12.2")) == item
	assert parse_selected_item('{HandItems:[{},{id:"minecraft:apple"}]}') is None
	for version in ("1.20.5", "1.21.5"):
		command = _build_tellraw("Steve", item, Version(version))
		display = json.loads(command.split(" ", 2)[2])[-1]
		assert display["text"] == "A ] } B"
		stack = display["hover_event"] if version == "1.21.5" else display["hoverEvent"]["contents"]
		assert stack["id"] == "minecraft:stone" and stack["count"] == 3
		assert stack["components"]["minecraft:custom_data"]["list"] == [1, 2]


def test_calculator_limits():
	assert safe_eval("2^64") == 2**64
	for expression in ("(2^64)^64", "(-1)^0.5", "(9999999999.0)^64"):
		try:
			safe_eval(expression)
		except CalcError:
			continue
		raise AssertionError(expression)


if __name__ == "__main__":
	fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
	failed = 0
	for fn in fns:
		try:
			fn()
			print(f"PASS {fn.__name__}")
		except Exception as e:
			failed += 1
			print(f"FAIL {fn.__name__}: {e}")
	print(f"\n{len(fns) - failed}/{len(fns)} passed")
	sys.exit(1 if failed else 0)
