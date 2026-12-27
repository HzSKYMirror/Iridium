"""Iridium 定时 Tips：本地/云端提示，定时向全服广播。

设计要点：
- 本地 Tips 单独存放在数据目录下的 tips.yml（首次加载自动生成）。
- 云端 Tips 从配置的 url 获取并缓存，只在插件加载时请求一次，
  之后一直使用缓存，直到 !!MCDR reload plugin 才重新请求（每次重载随机不同）。
- 是否启用、间隔、来源（cloud/local）、云端缓存条数均在 iridium.yml 配置。
"""

import json
import random
import threading
import urllib.request
from pathlib import Path
from typing import List, Optional

from mcdreforged.api.all import *

from iridium.config import config, _load_yaml_text
from iridium.join_tip import parse_colored_pieces
from iridium.utils import check_permission, online_player_names
from iridium.version_util import tr

TIPS_FILE_NAME = "tips.yml"

DEFAULT_CLOUD_URL = (
	"https://www.skymirror.top/apis/public.api.hitokotohub.puresky.top"
	"/v1alpha1/sentence/random?limit="
)

# 单次接口返回上限（当前约 20 条）；用于估算需要请求几次以凑满缓存
_PER_REQUEST_LIMIT = 20
# 云端请求超时（秒）
_HTTP_TIMEOUT = 15.0

# 内置兜底 Tips（本地文件缺失且云端失败时使用）
_DEFAULT_TIPS: List[str] = [
	"§e[提示] §f不要挖直上或直下，小心头顶的岩浆和水",
	"夜晚外出很危险，新人在家「挖三填一」更安全",
	"留意脚下与头顶，坠落和岩浆是最常见的死因",
	"下线前记好坐标，方便下次快速回到基地",
	"遇到不熟悉的方块或结构，先观察再动手",
]

# ---- 模块级运行状态 ----
_tips: List[str] = []
_ready = threading.Event()
_scheduler_thread: Optional[threading.Thread] = None
_stop_event = threading.Event()
_unloaded = threading.Event()
_state_lock = threading.Lock()


# ================= 本地 Tips =================
def tips_file_path(server: PluginServerInterface) -> Path:
	return Path(server.get_data_folder()) / TIPS_FILE_NAME


def build_default_tips_text() -> str:
	lines = [
		"# Iridium 本地 Tips（当 tips_source: \"local\" 时使用）",
		"# 每行一条，支持 § 颜色代码；修改后执行 !!MCDR reload plugin 生效",
		"tips:",
	]
	for tip in _DEFAULT_TIPS:
		lines.append("  - " + json.dumps(tip, ensure_ascii=False))
	return "\n".join(lines) + "\n"


def ensure_tips_file(server: PluginServerInterface) -> None:
	path = tips_file_path(server)
	if path.is_file():
		return
	try:
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(build_default_tips_text(), encoding="utf-8")
		server.logger.info(tr("tips_local_created", str(path)))
	except Exception as e:
		server.logger.error(f"写入本地 Tips 文件失败 {path}: {e}")


def parse_tips_text(text: str) -> List[str]:
	"""把 tips.yml 文本解析成去重后的字符串列表。"""
	try:
		data = _load_yaml_text(text)
	except Exception:
		data = None
	items = None
	if isinstance(data, dict):
		items = data.get("tips")
	elif isinstance(data, list):
		items = data
	if not isinstance(items, list):
		return []
	out: List[str] = []
	seen = set()
	for it in items:
		s = str(it).strip() if it is not None else ""
		if s and s not in seen:
			seen.add(s)
			out.append(s)
	return out


def load_local_tips(server: PluginServerInterface) -> List[str]:
	ensure_tips_file(server)
	path = tips_file_path(server)
	try:
		return parse_tips_text(path.read_text(encoding="utf-8"))
	except Exception as e:
		server.logger.error(f"读取本地 Tips 失败 {path}: {e}")
		return []


# ================= 云端 Tips =================
def _build_cloud_url(base: str, count: int) -> str:
	base = (base or "").strip() or DEFAULT_CLOUD_URL
	if base.endswith("="):
		return f"{base}{count}"
	sep = "&" if "?" in base else "?"
	return f"{base}{sep}limit={count}"


def _extract_sentences(data) -> List[str]:
	"""从接口返回中提取句子文本，兼容 dict/ list 多种结构。"""
	if data is None:
		return []
	items = None
	if isinstance(data, dict):
		for key in ("sentences", "items", "list", "result"):
			v = data.get(key)
			if isinstance(v, list):
				items = v
				break
		if items is None and isinstance(data.get("data"), dict):
			return _extract_sentences(data["data"])
		if items is None and isinstance(data.get("data"), list):
			items = data["data"]
	elif isinstance(data, list):
		items = data
	if not items:
		return []
	out: List[str] = []
	for it in items:
		if isinstance(it, str):
			s = it
		elif isinstance(it, dict):
			s = it.get("content") or it.get("text") or it.get("sentence") or ""
		else:
			s = str(it)
		s = str(s).strip()
		if s:
			out.append(s)
	return out


def _http_get_json(url: str):
	req = urllib.request.Request(
		url,
		headers={"User-Agent": "Iridium (+https://www.skymirror.top)", "Accept": "application/json"},
	)
	with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT) as resp:
		raw = resp.read()
	return json.loads(raw.decode("utf-8"))


def fetch_cloud_tips(base_url: str, count: int, logger=None, stop: Optional[threading.Event] = None) -> List[str]:
	"""请求云端 Tips 并缓存 count 条。

	接口单次返回有上限，因此会在加载时多次请求以凑满 count（去重）。
	"""
	try:
		count = int(count)
	except Exception:
		count = 0
	if count <= 0:
		return []
	tips: List[str] = []
	seen = set()
	max_attempts = min(15, max(1, (count + _PER_REQUEST_LIMIT - 1) // _PER_REQUEST_LIMIT + 3))
	for attempt in range(max_attempts):
		remaining = count - len(tips)
		if remaining <= 0 or (stop is not None and stop.is_set()):
			break
		url = _build_cloud_url(base_url, remaining)
		try:
			data = _http_get_json(url)
		except Exception as e:
			if logger is not None:
				logger.warning(f"云端 Tips 请求失败(第 {attempt + 1} 次): {type(e).__name__}")
			break
		batch = _extract_sentences(data)
		if not batch:
			break
		added = 0
		for s in batch:
			if s not in seen:
				seen.add(s)
				tips.append(s)
				added += 1
				if len(tips) >= count:
					break
		if added == 0:
			break
	return tips[:count]


# ================= 渲染 & 广播 =================
def _render_tip(prefix: str, content: str) -> RTextList:
	parts: List[RText] = []
	if prefix:
		parts.extend(parse_colored_pieces(prefix))
		parts.append(RText(" "))
	parts.extend(parse_colored_pieces(content))
	return RTextList(*parts)


def _count_real_players(names: List[str], ignore_prefixes: List[str]) -> int:
	"""统计“真实在线玩家”数量，忽略名称命中给定前缀（默认 bot 开头）的玩家。"""
	prefixes = [str(p).lower() for p in (ignore_prefixes or []) if str(p)]
	count = 0
	for name in names:
		lowered = str(name).lower()
		if prefixes and any(lowered.startswith(p) for p in prefixes):
			continue
		count += 1
	return count


def _has_players(server: PluginServerInterface) -> bool:
	"""是否存在至少一个真实在线玩家（用 OnlinePlayerAPI，忽略 bot；不可用时退回人数）。"""
	names = online_player_names(server)
	if names is not None:
		return _count_real_players(names, config.tips_ignore_prefixes) > 0
	try:
		info = server.get_server_information()
		if info is not None and getattr(info, "player_count", None) is not None:
			return info.player_count > 0
	except Exception:
		pass
	return True


def broadcast_current(server: PluginServerInterface, force: bool = False) -> bool:
	with _state_lock:
		tips = list(_tips)
	if not tips:
		return False
	if not force and not _has_players(server):
		return False
	content = random.choice(tips)
	try:
		server.broadcast(_render_tip(config.tips_prefix, content))
		return True
	except Exception as e:
		server.logger.debug(f"广播 Tips 失败: {e}")
		return False


# ================= 调度 =================
def _interval_seconds() -> float:
	try:
		v = int(config.tips_interval_seconds)
	except Exception:
		v = 300
	if v <= 0:
		v = 300
	return float(v)


def _loop(server: PluginServerInterface, stop: threading.Event) -> None:
	interval = _interval_seconds()
	while not _ready.is_set():
		if stop.wait(0.1):
			return
	while not stop.is_set():
		broadcast_current(server)
		if stop.wait(interval):
			break


def start_scheduler(server: PluginServerInterface) -> None:
	global _scheduler_thread, _stop_event
	if not config.tips_enabled or _unloaded.is_set():
		return
	with _state_lock:
		if _scheduler_thread is not None and _scheduler_thread.is_alive():
			return
		_stop_event = threading.Event()
		_scheduler_thread = threading.Thread(
			target=_loop, args=(server, _stop_event), name="Iridium-Tips", daemon=True
		)
		_scheduler_thread.start()
	server.logger.info(tr("tips_scheduler_started", config.tips_interval_seconds))


def stop_scheduler() -> None:
	global _scheduler_thread
	with _state_lock:
		_stop_event.set()
		th = _scheduler_thread
		_scheduler_thread = None
	if th is not None and th is not threading.current_thread():
		th.join(timeout=1)


def shutdown() -> None:
	_unloaded.set()
	stop_scheduler()


# ================= 加载准备 =================
def _load_cloud(server: PluginServerInterface, unloaded: threading.Event) -> None:
	global _tips
	try:
		tips = fetch_cloud_tips(config.tips_cloud_url, config.tips_cache_size, server.logger, unloaded)
		if unloaded.is_set():
			return
		if not tips:
			local = load_local_tips(server)
			if local:
				tips = local
				server.logger.warning(tr("tips_cloud_fallback", len(tips)))
			else:
				tips = list(_DEFAULT_TIPS)
				server.logger.warning(tr("tips_cloud_empty"))
		with _state_lock:
			_tips = tips
		server.logger.info(tr("tips_cloud_loaded", len(tips)))
	except Exception as e:
		server.logger.error(f"加载云端 Tips 失败: {type(e).__name__}")
		with _state_lock:
			_tips = list(_DEFAULT_TIPS)
	finally:
		if not unloaded.is_set():
			_ready.set()


def prepare(server: PluginServerInterface) -> None:
	"""插件加载时调用：生成本地文件并按来源准备缓存。"""
	global _tips, _unloaded
	_unloaded.set()
	_unloaded = threading.Event()
	_ready.clear()
	with _state_lock:
		_tips = []
	ensure_tips_file(server)

	if not config.tips_enabled:
		server.logger.info(tr("tips_disabled"))
		_ready.set()
		return

	source = (config.tips_source or "cloud").strip().lower()
	if source == "local":
		_tips = load_local_tips(server)
		server.logger.info(tr("tips_local_loaded", len(_tips)))
		_ready.set()
		return

	# 云端：后台加载，避免阻塞插件加载；加载完成前调度线程会等待
	loader = threading.Thread(
		target=_load_cloud, args=(server, _unloaded), name="Iridium-Tips-Loader", daemon=True
	)
	loader.start()


# ================= 事件 & 命令 =================
def on_server_startup(server: PluginServerInterface) -> None:
	if config.tips_enabled:
		start_scheduler(server)


def on_server_stop(server: PluginServerInterface, server_return_code: int) -> None:
	stop_scheduler()


def _cmd_status(server: PluginServerInterface, src: CommandSource) -> None:
	if not check_permission(src, config.tips_permission):
		return
	source = (config.tips_source or "cloud").strip().lower()
	with _state_lock:
		n = len(_tips)
	enabled = "on" if config.tips_enabled else "off"
	src.reply(
		RTextList(
			RText("[Iridium] ", RColor.gray),
			RText(
				tr("tips_status", enabled, source, config.tips_interval_seconds, n),
				RColor.aqua,
			),
		)
	)


def _cmd_now(server: PluginServerInterface, src: CommandSource) -> None:
	if not check_permission(src, config.tips_permission):
		return
	if not _has_players(server):
		src.reply(RText(tr("tips_no_players"), RColor.red))
		return
	if broadcast_current(server, force=True):
		src.reply(RText(tr("tips_now_sent"), RColor.green))
	else:
		src.reply(RText(tr("tips_none"), RColor.red))


def register(server: PluginServerInterface) -> None:
	if not config.tips_enabled:
		return
	server.register_event_listener(MCDRPluginEvents.SERVER_STARTUP, on_server_startup)
	server.register_event_listener(MCDRPluginEvents.SERVER_STOP, on_server_stop)

	builder = SimpleCommandBuilder()
	builder.command("!!tips", lambda src: _cmd_status(server, src))
	builder.command("!!tips now", lambda src: _cmd_now(server, src))
	builder.register(server)
	server.register_help_message("!!tips", tr("tips_help"), permission=config.tips_permission)
