import json
import shutil
from datetime import date
from io import StringIO
from pathlib import Path
from typing import Any, List, Optional

from mcdreforged.api.all import *

try:
	from ruamel.yaml import YAML
except ImportError:  # pragma: no cover
	YAML = None  # type: ignore


def _today() -> str:
	return date.today().strftime("%Y-%m-%d")


class Config(Serializable):
	# 通用
	# 强制指定 MC 版本号（如 "1.12.2"），留空则自动检测
	force_version: str = ""

	# ===== 全局默认权限（新配置不再使用，仅兼容旧配置）=====
	permission: int = 1

	# 各功能是否启用（对应配置块中的 enabled）
	share_enabled: bool = True
	hat_enabled: bool = True
	head_enabled: bool = True
	calc_enabled: bool = True
	join_tip_enabled: bool = True
	motd_enabled: bool = True
	tips_enabled: bool = True

	# 各功能独立权限等级
	share_permission: int = 1
	hat_permission: int = 1
	head_permission: int = 1
	calc_permission: int = 1
	tips_permission: int = 2
	motd_permission: int = 1
	join_tip_permission: int = 1
	# !!head 冷却时间（秒），0 表示不限制
	head_cooldown_seconds: int = 60
	# !!hat 冷却时间（秒），0 表示不限制
	hat_cooldown_seconds: int = 3
	# !!share 是否播放提示音
	share_sound: bool = True
	# 玩家加入时是否提示可用命令
	join_tip: bool = True
	# 加入提示延迟（秒），避免和进服消息挤在一起
	join_tip_delay_seconds: float = 1.5
	# 是否发送进服 MOTD（开服天数 + 自定义行）
	motd_enabled: bool = True
	# 开服日期，格式 YYYY-MM-DD；默认为配置生成当天（当天算第 1 天）
	motd_start_day: str = _today()
	# MOTD 文本行
	motd_lines: List[str] = [
		"§6欢迎 §e{player}§6 加入服务器！",
		"§7服务器已开服 §b{days}§7 天",
		"§7官网: {link:§b点击打开官网|https://www.skymirror.top}",
		"§7QQ群: {link:§f985402607|https://skymirror.top/qq}",
	]

	# MOTD 可点击跳转的子服列表。每项: {name: "服务器标识", display: "显示名"(可选), color: "颜色代码"(可选)}
	# 在 motd_lines 中用 {server:<name>} 插入一个可点击的「跳转子服」文本。
	motd_servers: List[dict] = [
		{"name": "lobby", "display": "大厅服", "color": "b"},
	]
	# 是否定时向全服输出 Tips
	tips_enabled: bool = True
	# Tips 输出间隔（秒），默认 5 分钟
	tips_interval_seconds: int = 300
	# Tips 来源: "cloud" 云端（从 url 获取并缓存）或 "local" 本地 tips.yml
	tips_source: str = "cloud"
	# 云端模式下，插件加载时一次性缓存的条数
	tips_cache_size: int = 40
	# 云端 Tips 接口（末尾拼接缓存条数）
	tips_cloud_url: str = (
		"https://www.skymirror.top/apis/public.api.hitokotohub.puresky.top"
		"/v1alpha1/sentence/random?limit="
	)
	# Tips 输出前缀
	tips_prefix: str = "[Tips]"
	# 发送前忽略的玩家名前缀（默认忽略 bot 开头，用于判定“有无真实在线玩家”）
	tips_ignore_prefixes: List[str] = ["bot"]


# 当前配置：MCDR 数据目录 → config/iridium/iridium.yml
CONFIG_FILE_NAME = "iridium.yml"


def build_default_config_text() -> str:
	"""带注释的默认 YAML 配置（按功能分块）；开服日期为生成当天。"""
	today = _today()
	return f"""# Iridium 配置文件 (YAML)
# 修改后执行: !!MCDR reload plugin
# This file uses standard YAML. '#' starts a comment.
# 每个功能块统一结构: enabled(是否启用) / permission(权限等级) / 功能配置
# 权限: 0=控制台  1=普通玩家  2=OP/管理员；禁用功能请改各块的 enabled: false

# ===== 通用 =====
# 强制指定 Minecraft 版本（如 "1.12.2"、"1.20.1"）
# 留空则自动检测；检测失败时可手动填写
force_version: ""

# ===== !!share 展示手上物品 =====
share:
  enabled: true
  permission: 1
  sound: true

# ===== !!hat 主手与头部互换 =====
hat:
  enabled: true
  permission: 1
  cooldown_seconds: 3

# ===== !!head 获取头颅 =====
head:
  enabled: true
  permission: 1
  cooldown_seconds: 60

# ===== !!c 游戏内计算器 =====
calculator:
  enabled: true
  permission: 1

# ===== 玩家进服命令提示 =====
join_tip:
  enabled: true
  permission: 1
  delay_seconds: 1.5

# ===== 进服 MOTD =====
motd:
  enabled: true
  permission: 1
  start_day: "{today}"
  lines:
    - "§6欢迎 §e{{player}}§6 加入服务器！"
    - "§7服务器已开服 §b{{days}}§7 天"
    - "§7官网: {{link:§b点击打开官网|https://www.skymirror.top}}"
    - "§7QQ群: {{link:§f985402607|https://skymirror.top/qq}}"
  # 可点击跳转的子服列表；在 lines 中用 {{server:名称}} 插入
  # 每项: name=服务器标识（必填） display=显示名（可选，默认用 name） color=§颜色代码（可选）
  # 名称仅允许 [A-Za-z0-9_-]，最多 32 字符；@ 开头会被去掉
  servers:
    - name: "lobby"
      display: "大厅服"
      color: "b"

# ===== 定时 Tips =====
tips:
  enabled: true
  # 查看/发送 Tips 命令的权限等级
  permission: 2
  interval_seconds: 300
  # 来源: "cloud" 云端（从 url 获取并缓存） / "local" 本地（数据目录下的 tips.yml）
  source: "cloud"
  # 云端模式下，插件加载时一次性缓存的条数
  # 注意：接口单次返回有上限（当前约 20 条），插件会在加载时多次请求以凑满该数量
  # 插件只在加载时请求一次并缓存，之后一直使用缓存，直到 !!MCDR reload plugin 才会重新请求
  cache_size: 40
  cloud_url: "https://www.skymirror.top/apis/public.api.hitokotohub.puresky.top/v1alpha1/sentence/random?limit="
  prefix: "[Tips]"
  # 判定“有无真实在线玩家”时忽略的玩家名前缀（默认忽略 bot 开头）
  # 这些玩家仍会收到 Tips 广播，只是不会因为只有它们在在线而触发发送
  ignore_prefixes:
    - "bot"
"""


# 模块级单例；on_load 时原地更新字段，避免各模块持有过期引用
config = Config()


def apply_config(new_cfg: Config) -> None:
	config.permission = new_cfg.permission
	config.share_enabled = new_cfg.share_enabled
	config.hat_enabled = new_cfg.hat_enabled
	config.head_enabled = new_cfg.head_enabled
	config.calc_enabled = new_cfg.calc_enabled
	config.join_tip_enabled = new_cfg.join_tip_enabled
	config.motd_enabled = new_cfg.motd_enabled
	config.tips_enabled = new_cfg.tips_enabled
	config.share_permission = new_cfg.share_permission
	config.hat_permission = new_cfg.hat_permission
	config.head_permission = new_cfg.head_permission
	config.calc_permission = new_cfg.calc_permission
	config.tips_permission = new_cfg.tips_permission
	config.motd_permission = new_cfg.motd_permission
	config.join_tip_permission = new_cfg.join_tip_permission
	config.head_cooldown_seconds = new_cfg.head_cooldown_seconds
	config.hat_cooldown_seconds = new_cfg.hat_cooldown_seconds
	config.share_sound = new_cfg.share_sound
	config.force_version = new_cfg.force_version
	config.join_tip = new_cfg.join_tip
	config.join_tip_delay_seconds = new_cfg.join_tip_delay_seconds
	config.motd_enabled = new_cfg.motd_enabled
	config.motd_start_day = new_cfg.motd_start_day
	config.motd_lines = list(new_cfg.motd_lines)
	config.motd_servers = [dict(s) for s in (new_cfg.motd_servers or [])]
	config.tips_enabled = new_cfg.tips_enabled
	config.tips_interval_seconds = new_cfg.tips_interval_seconds
	config.tips_source = new_cfg.tips_source
	config.tips_cache_size = new_cfg.tips_cache_size
	config.tips_cloud_url = new_cfg.tips_cloud_url
	config.tips_prefix = new_cfg.tips_prefix
	config.tips_ignore_prefixes = list(new_cfg.tips_ignore_prefixes)


def _yaml():
	if YAML is None:
		raise RuntimeError("ruamel.yaml is required")
	return YAML(typ="safe")


def _yaml_rt():
	if YAML is None:
		raise RuntimeError("ruamel.yaml is required")
	return YAML(typ="rt")


def _load_yaml_text(text: str) -> Any:
	return _yaml().load(StringIO(text))


def _dump_yaml(data: dict) -> str:
	buf = StringIO()
	y = _yaml()
	y.default_flow_style = False
	y.dump(data, buf)
	return buf.getvalue()


def _strip_json_comments(text: str) -> str:
	"""Remove // line comments outside of strings (legacy JSON only)."""
	out = []
	i = 0
	n = len(text)
	in_string = False
	while i < n:
		c = text[i]
		if in_string:
			out.append(c)
			if c == "\\" and i + 1 < n:
				out.append(text[i + 1])
				i += 2
				continue
			if c == '"':
				in_string = False
			i += 1
			continue
		if c == '"':
			in_string = True
			out.append(c)
			i += 1
			continue
		if c == "/" and i + 1 < n and text[i + 1] == "/":
			while i < n and text[i] != "\n":
				i += 1
			continue
		out.append(c)
		i += 1
	return "".join(out)


def config_file_path(server: PluginServerInterface) -> Path:
	"""Canonical path: MCDR data folder → config/iridium/iridium.yml"""
	return Path(server.get_data_folder()) / CONFIG_FILE_NAME


def _working_dir(server: PluginServerInterface) -> Path:
	try:
		wd = server.get_mcdr_config().get("working_directory") or "."
		return Path(wd).expanduser()
	except Exception:
		return Path.cwd()


def _legacy_json_paths(server: PluginServerInterface) -> List[Path]:
	data_dir = Path(server.get_data_folder())
	wd = _working_dir(server)
	return [
		data_dir / "iridium.json",
		wd / "config" / "iridium.json",
	]


def _write_default(path: Path, server: PluginServerInterface) -> bool:
	try:
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(build_default_config_text(), encoding="utf-8")
		server.logger.info(f"已生成配置文件: {path}")
		return True
	except Exception as e:
		server.logger.error(f"写入配置文件失败 {path}: {e}")
		return False


def _try_load_dict_from_text(text: str) -> Optional[dict]:
	text = text.strip()
	if not text:
		return None
	if text.startswith("{"):
		return json.loads(_strip_json_comments(text))
	data = _load_yaml_text(text)
	return data if isinstance(data, dict) else None


def _migrate_legacy_json(server: PluginServerInterface, dest: Path) -> None:
	"""Convert old JSON config (with optional // comments) to YAML if dest is missing."""
	if dest.is_file():
		return
	for src in _legacy_json_paths(server):
		try:
			if not src.is_file():
				continue
			raw = src.read_text(encoding="utf-8")
			data = _try_load_dict_from_text(raw)
			if not data:
				continue
			dest.parent.mkdir(parents=True, exist_ok=True)
			# keep comments in default template + overlay known keys via dump
			cfg = Config.deserialize(data)
			overlay = {
				"permission": cfg.permission,
				"head_cooldown_seconds": cfg.head_cooldown_seconds,
				"hat_cooldown_seconds": cfg.hat_cooldown_seconds,
				"share_sound": cfg.share_sound,
				"force_version": cfg.force_version,
				"join_tip": cfg.join_tip,
				"join_tip_delay_seconds": cfg.join_tip_delay_seconds,
				"motd_enabled": cfg.motd_enabled,
				"motd_start_day": cfg.motd_start_day,
				"motd_lines": list(cfg.motd_lines),
				"motd_servers": [dict(s) for s in (cfg.motd_servers or [])],
				"tips_enabled": cfg.tips_enabled,
				"tips_interval_seconds": cfg.tips_interval_seconds,
				"tips_source": cfg.tips_source,
				"tips_cache_size": cfg.tips_cache_size,
				"tips_cloud_url": cfg.tips_cloud_url,
				"tips_prefix": cfg.tips_prefix,
				"tips_ignore_prefixes": list(cfg.tips_ignore_prefixes),
			}
			# Prefer commented default template when values match defaults is complex;
			# dump parsed values with a short header for clarity.
			header = (
				"# Iridium 配置 (从旧 JSON 迁移)\n"
				"# Migrated from legacy JSON config\n\n"
			)
			dest.write_text(header + _dump_yaml(overlay), encoding="utf-8")
			server.logger.info(f"已从旧 JSON 迁移配置: {src} -> {dest}")
			return
		except Exception as e:
			server.logger.warning(f"迁移旧配置失败 {src}: {e}")



# 分块结构：每个功能块 => {字段: 默认值}
# 用于：① 老扁平配置升级为分块；② 新版本给已有分块补齐缺失字段
_BLOCK_DEFAULTS = {
	"share": {"enabled": True, "permission": 1, "sound": True},
	"hat": {"enabled": True, "permission": 1, "cooldown_seconds": 3},
	"head": {"enabled": True, "permission": 1, "cooldown_seconds": 60},
	"calculator": {"enabled": True, "permission": 1},
	"join_tip": {"enabled": True, "permission": 1, "delay_seconds": 1.5},
	"motd": {
		"enabled": True, "permission": 1, "start_day": _today(),
		"lines": [
			"§6欢迎 §e{player}§6 加入服务器！",
			"§7服务器已开服 §b{days}§7 天",
			"§7官网: {link:§b点击打开官网|https://www.skymirror.top}",
			"§7QQ群: {link:§f985402607|https://skymirror.top/qq}",
		],
		"servers": [{"name": "lobby", "display": "大厅服", "color": "b"}],
	},
	"tips": {
		"enabled": True, "permission": 2, "interval_seconds": 300,
		"source": "cloud", "cache_size": 40,
		"cloud_url": (
			"https://www.skymirror.top/apis/public.api.hitokotohub.puresky.top"
			"/v1alpha1/sentence/random?limit="
		),
		"prefix": "[Tips]", "ignore_prefixes": ["bot"],
	},
}

# 老扁平键 -> (新块, 新字段)。老配置读取后转成新结构，不污染用户文件。
_LEGACY_KEY_MAP = {
	"permission": ("*", "permission"),
	"share_sound": ("share", "sound"),
	"hat_cooldown_seconds": ("hat", "cooldown_seconds"),
	"head_cooldown_seconds": ("head", "cooldown_seconds"),
	"join_tip": ("join_tip", "enabled"),
	"join_tip_delay_seconds": ("join_tip", "delay_seconds"),
	"motd_enabled": ("motd", "enabled"),
	"motd_start_day": ("motd", "start_day"),
	"motd_lines": ("motd", "lines"),
	"motd_servers": ("motd", "servers"),
	"tips_enabled": ("tips", "enabled"),
	"tips_interval_seconds": ("tips", "interval_seconds"),
	"tips_source": ("tips", "source"),
	"tips_cache_size": ("tips", "cache_size"),
	"tips_cloud_url": ("tips", "cloud_url"),
	"tips_prefix": ("tips", "prefix"),
	"tips_ignore_prefixes": ("tips", "ignore_prefixes"),
}


def _is_block_mapping(value) -> bool:
	return hasattr(value, "get") and hasattr(value, "keys")


def normalize_to_blocks(data: dict) -> tuple:
	"""把任意版本配置转成 (新分块 dict, 是否改动)。

	- 老扁平键映射到新块（permission 会写入所有功能块）
	- 已存在的分块保留用户值，并补齐缺失字段
	- force_version 等通用键原样保留
	"""
	result = {}
	changed = False
	for key, value in (data or {}).items():
		if key in _BLOCK_DEFAULTS:
			result[key] = value
		elif key in _LEGACY_KEY_MAP:
			changed = True
		else:
			result[key] = value

	# 把老扁平值搬进对应块
	for old_key, (block, field) in _LEGACY_KEY_MAP.items():
		if old_key not in (data or {}):
			continue
		value = (data or {})[old_key]
		if block == "*":
			for name, defaults in _BLOCK_DEFAULTS.items():
				if "permission" not in defaults:
					continue
				target = result.get(name)
				if not _is_block_mapping(target):
					target = {}
					result[name] = target
				if "permission" not in target:
					target["permission"] = value
			# 保留兼容字段供旧代码读取
			result[old_key] = value
			continue
		target = result.get(block)
		if not _is_block_mapping(target):
			target = {}
			result[block] = target
		if field not in target:
			target[field] = value

	# 给每个块补齐缺失字段
	for name, defaults in _BLOCK_DEFAULTS.items():
		target = result.get(name)
		if not _is_block_mapping(target):
			if target is None:
				result[name] = {}
				target = result[name]
				changed = True
			else:
				continue
		for field, default in defaults.items():
			if field not in target:
				value = default
				if isinstance(value, (list, dict)):
					import copy
					value = copy.deepcopy(value)
				target[field] = value
				changed = True
	return result, changed


def config_to_flat(data: dict, default_today: str) -> dict:
	"""把分块 dict 摊平成 Config.deserialize 需要的扁平 dict。"""
	blocks = {}
	for name in _BLOCK_DEFAULTS:
		block = data.get(name) if _is_block_mapping(data.get(name)) else {}
		blocks[name] = block

	def pick(block, field, default):
		value = blocks[block].get(field, default)
		return default if value is None else value

	perm_default = data.get("permission", 1)
	return {
		"force_version": data.get("force_version") or "",
		"permission": perm_default,
		"share_enabled": pick("share", "enabled", True),
		"hat_enabled": pick("hat", "enabled", True),
		"head_enabled": pick("head", "enabled", True),
		"calc_enabled": pick("calculator", "enabled", True),
		"join_tip_enabled": pick("join_tip", "enabled", True),
		"motd_enabled": pick("motd", "enabled", True),
		"tips_enabled": pick("tips", "enabled", True),
		"share_permission": pick("share", "permission", perm_default),
		"hat_permission": pick("hat", "permission", perm_default),
		"head_permission": pick("head", "permission", perm_default),
		"calc_permission": pick("calculator", "permission", perm_default),
		"tips_permission": pick("tips", "permission", 2),
		"motd_permission": pick("motd", "permission", perm_default),
		"join_tip_permission": pick("join_tip", "permission", perm_default),
		"share_sound": pick("share", "sound", True),
		"hat_cooldown_seconds": pick("hat", "cooldown_seconds", 3),
		"head_cooldown_seconds": pick("head", "cooldown_seconds", 60),
		"join_tip": pick("join_tip", "enabled", True),
		"join_tip_delay_seconds": pick("join_tip", "delay_seconds", 1.5),
		"motd_enabled": pick("motd", "enabled", True),
		"motd_start_day": pick("motd", "start_day", default_today),
		"motd_lines": list(pick("motd", "lines", []) or []),
		"motd_servers": list(pick("motd", "servers", []) or []),
		"tips_enabled": pick("tips", "enabled", True),
		"tips_interval_seconds": pick("tips", "interval_seconds", 300),
		"tips_source": pick("tips", "source", "cloud"),
		"tips_cache_size": pick("tips", "cache_size", 40),
		"tips_cloud_url": pick("tips", "cloud_url", _BLOCK_DEFAULTS["tips"]["cloud_url"]),
		"tips_prefix": pick("tips", "prefix", "[Tips]"),
		"tips_ignore_prefixes": list(pick("tips", "ignore_prefixes", ["bot"]) or []),
	}


def _ordered_block_data(data: dict, original_text: str):
	"""按默认模板的字段顺序重建分块映射，保留用户值与块内注释。"""
	y = _yaml_rt()
	try:
		source = y.load(StringIO(original_text))
	except Exception:
		source = {}

	ordered = y.map()
	if "force_version" in data:
		ordered["force_version"] = data["force_version"]
	for name, defaults in _BLOCK_DEFAULTS.items():
		block = data.get(name)
		if not _is_block_mapping(block):
			continue
		new_block = y.map()
		src_block = source.get(name) if _is_block_mapping(source) else None
		for field in defaults:
			if field not in block:
				continue
			# 把源块中该字段的注释复制到新 map（支持 # 行注释）
			if _is_block_mapping(src_block) and hasattr(src_block, "ca") and field in src_block.ca.items:
				new_block.ca.items[field] = src_block.ca.items[field]
			new_block[field] = block[field]
		ordered[name] = new_block
	# 兼容字段：供旧代码读取，新配置文件可忽略
	if "permission" in data:
		ordered["permission"] = data["permission"]
	return ordered


def _write_normalized(path: Path, data: dict, server: PluginServerInterface, original_text: str) -> None:
	"""写回规范化后的分块配置，保留原有头部注释与字段注释。"""
	try:
		y = _yaml_rt()
		ordered = _ordered_block_data(data, original_text)
		buf = StringIO()
		y.dump(ordered, buf)
		# 保留文件顶部原有注释（# 开头的行，直到第一个非注释/非空行）
		header = []
		for line in original_text.splitlines():
			if line.strip().startswith("#") or not line.strip():
				header.append(line)
			else:
				break
		result = ("\n".join(header) + "\n\n" if header else "") + buf.getvalue()
		path.write_text(result, encoding="utf-8")
		server.logger.info(f"配置已补齐新字段: {path}")
	except Exception as e:
		server.logger.warning(f"写回配置失败（本次仍使用内存默认值）{path}: {e}")


def load_config(server: PluginServerInterface) -> Config:
	"""
	Load config/iridium/iridium.yml (MCDR data folder).
	Create commented default if missing; migrate legacy JSON if needed.
	"""
	path = config_file_path(server)
	_migrate_legacy_json(server, path)

	if not path.is_file():
		_write_default(path, server)

	if not path.is_file():
		server.logger.warning(f"配置文件不存在且无法创建，使用内存默认值: {path}")
		return Config()

	try:
		raw = path.read_text(encoding="utf-8")
		data = _load_yaml_text(raw)
		if not isinstance(data, dict):
			raise ValueError("YAML root must be a mapping")

		block_data, changed = normalize_to_blocks(data)
		if changed:
			_write_normalized(path, block_data, server, raw)
		flat = config_to_flat(block_data, _today())
		server.logger.info(f"配置已加载: {path}")
		return Config.deserialize(flat)
	except Exception as e:
		server.logger.error(f"读取/解析 YAML 配置失败 {path}: {e}，使用默认值")
		return Config()
