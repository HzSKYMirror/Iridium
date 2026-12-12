# Iridium

MCDReforged plugin: item share / wear on head / player head / calculator / join MOTD / scheduled tips.

**简体中文**: [README.md](README.md)

| | |
|---|---|
| Version | **26.12.11** |
| Author | 云镜之端/SKYMirror |
| License | **GPL-3.0** |
| Requires | MCDReforged `>= 2.6.0` + [OnlinePlayerAPI](https://github.com/AnzhiZhang/MCDReforgedPlugins/tree/master/src/online_player_api) `>= 1.2.0` |
| Minecraft | **1.7.10+** (feature-gated by version) |
| Python deps | None |

## Features

| Command | Description |
|---------|-------------|
| `!!share` | Share held item: name in chat, hover for full data |
| `!!hat` | Swap main-hand item with head slot |
| `!!head [player]` | Get **one** player head (default: yourself), cooldown `head_cooldown_seconds` (default 60s) |
| `!!c <expression>` | In-game calculator: `+ - * / // % ** ^` |
| Join MOTD | Uptime days, custom lines, clickable links, `§` colors |
| Join tips | Command list; click fills chat |
| `!!tips` / `!!tips now` | Show scheduled-tips status / broadcast one now (permission 2) |
| Scheduled tips | Broadcast a tip on a timer, from local `tips.yml` or a cloud API |

### Version support

| Feature | 1.7.10 | 1.8–1.12 | 1.13–1.16 | 1.17–1.20.4 | 1.20.5+ |
|---------|:------:|:--------:|:---------:|:-----------:|:-------:|
| `!!c` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `!!head` | ✅ | ✅ | ✅ | ✅ | ✅ profile |
| `!!share` | ❌ | ✅ entitydata | ✅ data get | ✅ | ✅ |
| `!!hat` | ❌ | ✅ RCON | ✅ RCON | ✅ RCON | ✅ RCON |
| MOTD / tips | ✅ | ✅ | ✅ | ✅ | ✅ |
| Scheduled tips | ✅ | ✅ | ✅ | ✅ | ✅ |

## Install

### Option A: one-line install (recommended)

Run in the server console or in-game:

```text
!!MCDR plugin install iridium
```

MCDR installs the plugin from the catalogue repository and resolves dependencies automatically (including OnlinePlayerAPI).

### Option B: manual install

1. Install [OnlinePlayerAPI](https://github.com/AnzhiZhang/MCDReforgedPlugins/tree/master/src/online_player_api) (`>= 1.2.0`)
2. Download `Iridium-<version>.mcdr` from Releases (current release asset: `Iridium-26.12.11.mcdr`) and put it in MCDR `plugins/`
3. `!!MCDR reload plugin` or restart MCDR

### Option C: build from source

```bash
./pack.sh
```

### RCON (required for `!!hat`)

```properties
enable-rcon=true
rcon.port=25575
rcon.password=your_password
```

## Config

Path: `config/iridium/iridium.yml` (YAML with `#` comments; auto-created on first load; migrates legacy JSON configs)

| Field | Default | Description |
|------|---------|-------------|
| `permission` | `1` | Min permission for commands |
| `head_cooldown_seconds` | `60` | `!!head` cooldown; `0` = none |
| `hat_cooldown_seconds` | `3` | `!!hat` cooldown; `0` = none |
| `share_sound` | `true` | Sound on `!!share` |
| `force_version` | `""` | Force MC version; empty = auto |
| `join_tip` | `true` | Command tips on join |
| `join_tip_delay_seconds` | `1.5` | Join message delay |
| `motd_enabled` | `true` | Send join MOTD |
| `motd_start_day` | today | Server start date `YYYY-MM-DD` (day 1 = that date) |
| `motd_lines` | see file | MOTD lines with placeholders |
| `tips_enabled` | `true` | Enable scheduled tips |
| `tips_interval_seconds` | `300` | Broadcast interval (seconds), default 5 min |
| `tips_source` | `"cloud"` | `cloud` (API) or `local` (`tips.yml`) |
| `tips_cache_size` | `40` | Number of cloud tips to cache at load |
| `tips_cloud_url` | see file | Cloud API; the cache count is appended (`...?limit=40`) |
| `tips_prefix` | `"[Tips]"` | Output prefix, supports `§` color codes |
| `tips_ignore_prefixes` | `["bot"]` | Player-name prefixes ignored when deciding if "real" players are online (they still receive broadcasts) |

Default `motd_lines` (QQ group is clickable):

```text
§6Welcome §e{player}§6 !
§7Server has been open for §b{days}§7 days
§7Website: {link:§bOpen website|https://www.skymirror.top}
§7QQ: {link:§f985402607|https://skymirror.top/qq}
```

### MOTD placeholders

| Token | Meaning |
|-------|---------|
| `{player}` | Joining player |
| `{days}` / `{day}` | Days since `motd_start_day` |
| `{online}` | Online count or `?` |
| `{link:text\|https://url}` | Clickable link |
| `{link:https://url}` | Clickable URL |
| `§` | Vanilla color/style codes |

### Scheduled tips

Broadcasts one tip to **everyone** on the timer. Before sending it checks online players via **OnlinePlayerAPI**, ignoring names with the `tips_ignore_prefixes` prefixes (default `bot`); if no real players are online it skips this round. Two sources, chosen by `tips_source`:

**Local (`tips_source: "local"`)**

- `tips.yml` in the data folder, auto-created on first load and freely editable (supports `§` colors)
- Changes take effect after `!!MCDR reload plugin`

```yaml
tips:
  - "§e[Tip] §fNever dig straight up or down!"
  - "New players should shelter in a 'dig 3, cover 1' hole at night"
```

**Cloud (`tips_source: "cloud"`, default)**

- Fetches and caches `tips_cache_size` tips from `tips_cloud_url` (default 40)
- Requests **only once at plugin load**, then keeps using the cache until `!!MCDR reload plugin`
- Each reload re-fetches randomly, so tips differ every reload
- The API caps a single response (currently ~20 items); to cache 40 the plugin issues a few requests **at load** and de-duplicates
- On cloud failure it falls back to local `tips.yml`, then to built-in defaults

> `!!tips now` broadcasts one immediately; `!!tips` shows the status (both require permission level 2).

## Security

- Calculator: AST whitelist, no arbitrary Python
- Player names sanitized to `[A-Za-z0-9_]` before game commands
- Newlines stripped from console commands
- MOTD links limited to `http(s)` only

## Copyright

Copyright (c) 2026 云镜之端/SKYMirror.

This project is licensed under the **GNU GPL v3.0**. See `LICENSE`.
