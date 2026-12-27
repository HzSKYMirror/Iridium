import re
import threading
from datetime import datetime
from typing import List, Optional, Tuple

from mcdreforged.api.all import *

from iridium.config import config
from iridium.utils import online_player_names, sanitize_name
from iridium.version_util import tr

SERVER_NAME_RE = re.compile(r"[^A-Za-z0-9_-]")
MAX_SERVER_NAME_LEN = 32
_timers = {}
_timer_lock = threading.Lock()

_COLOR_MAP = {
	"0": RColor.black,
	"1": RColor.dark_blue,
	"2": RColor.dark_green,
	"3": RColor.dark_aqua,
	"4": RColor.dark_red,
	"5": RColor.dark_purple,
	"6": RColor.gold,
	"7": RColor.gray,
	"8": RColor.dark_gray,
	"9": RColor.blue,
	"a": RColor.green,
	"b": RColor.aqua,
	"c": RColor.red,
	"d": RColor.light_purple,
	"e": RColor.yellow,
	"f": RColor.white,
}

_STYLE_MAP = {
	"k": RStyle.obfuscated,
	"l": RStyle.bold,
	"m": RStyle.strikethrough,
	"n": RStyle.underlined,
	"o": RStyle.italic,
}


def server_days() -> Optional[int]:
	raw = (config.motd_start_day or "").strip()
	if not raw:
		return None
	for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
		try:
			start = datetime.strptime(raw, fmt)
		except ValueError:
			continue
		return max(0, (datetime.now() - start).days) + 1
	return None


def online_hint(server: ServerInterface) -> str:
	names = online_player_names(server)
	if names is not None:
		return str(len(names))
	try:
		info = server.get_server_information()
		if info is not None and getattr(info, "player_count", None) is not None:
			return str(info.player_count)
	except Exception:
		pass
	return "?"


def replace_placeholders(line: str, player: str, server: ServerInterface) -> str:
	days = server_days()
	days_text = str(days) if days is not None else "?"
	# Sanitize player name before it can re-enter the {link:...} parser or § codes
	safe_player = sanitize_name(player) or "Player"
	return (
		line.replace("{player}", safe_player)
		.replace("{days}", days_text)
		.replace("{day}", days_text)
		.replace("{online}", online_hint(server) if "{online}" in line else "")
	)


def parse_colored_pieces(segment: str) -> List[RText]:
	"""Split a string with § color codes into RText pieces."""
	pieces: List[RText] = []
	color: Optional[RColor] = None
	styles: List[RStyle] = []
	buf = ""

	def flush() -> None:
		nonlocal buf
		if not buf:
			return
		pieces.append(RText(buf, color=color, styles=list(styles) if styles else None))
		buf = ""

	i = 0
	n = len(segment)
	while i < n:
		if segment[i] == "§" and i + 1 < n:
			code = segment[i + 1].lower()
			i += 2
			if code == "r":
				flush()
				color = None
				styles = []
				continue
			if code in _COLOR_MAP:
				flush()
				color = _COLOR_MAP[code]
				styles = []
				continue
			if code in _STYLE_MAP:
				flush()
				style = _STYLE_MAP[code]
				if style not in styles:
					styles.append(style)
				continue
			buf += f"§{code}"
			continue
		buf += segment[i]
		i += 1
	flush()
	return pieces or [RText(segment or "")]


def _apply_click(piece: RText, url: str) -> RText:
	return piece.c(RAction.open_url, url).h(RText(url, RColor.gray))


def sanitize_server_name(raw: str) -> str:
	"""把子服标识清洗成安全的 /server 参数；删除非法字符并限制长度。"""
	name = SERVER_NAME_RE.sub("", str(raw or "")).lstrip("@")[:MAX_SERVER_NAME_LEN]
	return name


def get_server_entries() -> dict:
	"""把 config.motd_servers 规整成 {标识: (显示名, 颜色)}。"""
	out = {}
	for entry in (config.motd_servers or []):
		if not isinstance(entry, dict):
			continue
		name = sanitize_server_name(entry.get("name"))
		if not name:
			continue
		display = str(entry.get("display") or name).strip() or name
		color = str(entry.get("color") or "").strip()
		out[name] = (display, color)
	return out


def _apply_server_click(piece: RText, name: str) -> RText:
	return piece.c(RAction.run_command, f"/server {name}").h(
		RText(tr("motd_server_hover", name), RColor.gray)
	)


def _render_server_token(raw: str, entries: dict) -> List[RText]:
	name = sanitize_server_name(raw)
	entry = entries.get(name)
	if entry is None:
		return [RText(raw)]
	display, color = entry
	colored = parse_colored_pieces(display)
	if color and color[0] in _COLOR_MAP:
		colored = [p.set_color(_COLOR_MAP[color[0]]) for p in colored]
	return [_apply_server_click(p, name) for p in colored] or [
		_apply_server_click(RText(name, _COLOR_MAP.get(color[0], RColor.aqua)), name)
	]


def render_motd_line(line: str, player: str, server: ServerInterface) -> List[RText]:
	raw = replace_placeholders(line, player, server)
	entries = get_server_entries()

	# 统一扫描三类 token: 子服占位符 / 带文字链接 / 纯 URL 链接
	pattern = re.compile(
		r"\{server:(?P<server>[^}]+)\}"
		r"|\{link:(?P<link_text>[^|}]+)\|(?P<link_url>[^}]+)\}"
		r"|\{link:(?P<link_only>[^}|]+)\}"
	)
	tokens: List[Tuple[str, str, Optional[str], Optional[str]]] = []
	last = 0
	for match in pattern.finditer(raw):
		if match.start() > last:
			tokens.append(("text", raw[last : match.start()], None, None))
		if match.group("server") is not None:
			tokens.append(("server", match.group("server").strip(), None, match.group("server").strip()))
		elif match.group("link_text") is not None:
			tokens.append(("link", match.group("link_text"), match.group("link_url").strip(), None))
		else:
			url = match.group("link_only").strip()
			tokens.append(("link", url, url, None))
		last = match.end()
	if last < len(raw):
		tokens.append(("text", raw[last:], None, None))
	if not tokens:
		tokens.append(("text", raw, None, None))

	out: List[RText] = []
	for kind, text, url, srv_name in tokens:
		if kind == "text":
			out.extend(parse_colored_pieces(text))
			continue
		if kind == "server":
			out.extend(_render_server_token(srv_name or text, entries))
			continue
		assert url is not None
		if not url.lower().startswith(("http://", "https://")):
			out.extend(parse_colored_pieces(text))
			continue
		colored = parse_colored_pieces(text)
		if not colored:
			colored = [RText(text, RColor.aqua)]
		for piece in colored:
			out.append(_apply_click(piece, url))
	return out


def build_motd(player: str, server: ServerInterface) -> Optional[RTextList]:
	if not config.motd_enabled:
		return None
	lines = list(config.motd_lines or [])
	if not lines:
		return None
	parts: List[RText] = []
	for i, line in enumerate(lines):
		if i:
			parts.append(RText("\n"))
		parts.extend(render_motd_line(line, player, server))
	# Only auto-append the day footer when no line already uses {days}/{day}
	days = server_days()
	if days is not None and not any(("{days}" in ln or "{day}" in ln) for ln in lines):
		parts.append(RText("\n"))
		parts.append(RText(tr("motd_days", days), RColor.gray))
	return RTextList(*parts)


def command_line(cmd: str, desc: str) -> List[RText]:
	return [
		RText(cmd, RColor.aqua, styles=[RStyle.underlined])
		.c(RAction.suggest_command, cmd)
		.h(RText(tr("join_tip_click"), RColor.gray)),
		RText(" - ", RColor.dark_gray),
		RText(desc, RColor.white),
	]


def build_command_tip(permission: int) -> Optional[RTextList]:
	parts: List[RText] = [
		RText("[Iridium] ", RColor.gray),
		RText(tr("join_tip_header"), RColor.gold),
	]
	for cmd, key, enabled, required in (
		("!!share", "share_help", config.share_enabled, config.share_permission),
		("!!hat", "hat_help", config.hat_enabled, config.hat_permission),
		("!!head", "head_help_short", config.head_enabled, config.head_permission),
		("!!c 1+1", "calc_help", config.calc_enabled, config.calc_permission),
	):
		if not enabled or permission < required:
			continue
		parts.append(RText("\n"))
		parts.extend(command_line(cmd, tr(key)))
	return RTextList(*parts) if len(parts) > 2 else None


def send_join_message(server: ServerInterface, player: str) -> None:
	try:
		level = server.get_permission_level(player)
		if config.motd_enabled and level >= config.motd_permission:
			motd = build_motd(player, server)
			if motd is not None:
				server.tell(player, motd)
		if config.join_tip_enabled and config.join_tip and level >= config.join_tip_permission:
			tip = build_command_tip(level)
			if tip is not None:
				server.tell(player, tip)
	except Exception as e:
		server.logger.debug(f"join message failed for {player}: {e}")


def on_player_joined(server: PluginServerInterface, player: str, info: Info) -> None:
	if not config.motd_enabled and not config.join_tip:
		return
	delay = max(0.0, float(config.join_tip_delay_seconds))
	if delay <= 0:
		send_join_message(server, player)
		return

	def deliver() -> None:
		with _timer_lock:
			if _timers.get(player) is not timer:
				return
			del _timers[player]
		send_join_message(server, player)

	timer = threading.Timer(delay, deliver)
	timer.daemon = True
	with _timer_lock:
		previous = _timers.get(player)
		if previous:
			previous.cancel()
		_timers[player] = timer
	timer.start()


def on_player_left(server: PluginServerInterface, player: str) -> None:
	with _timer_lock:
		timer = _timers.pop(player, None)
		if timer:
			timer.cancel()


def cancel_pending() -> None:
	with _timer_lock:
		for timer in _timers.values():
			timer.cancel()
		_timers.clear()


def register(server: PluginServerInterface) -> None:
	if not config.motd_enabled and not config.join_tip_enabled:
		return
	# MCDR event name is PLAYER_JOINED (not PLAYER_JOIN)
	server.register_event_listener(MCDRPluginEvents.PLAYER_JOINED, on_player_joined)
	server.register_event_listener(MCDRPluginEvents.PLAYER_LEFT, on_player_left)
