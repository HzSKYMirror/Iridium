# Iridium

MCDReforged plugin: item share / wear on head / player head / calculator / join MOTD / scheduled tips.

**简体中文**: [README.md](README.md)

| | |
|---|---|
| Version | **26.12.18** |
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
| `!!head [player]` | Get **one** player head (default: yourself), cooldown `head.cooldown_seconds` (default 60s) |
| `!!c <expression>` | In-game calculator: `+ - * / // % ** ^` |
| Join MOTD | Uptime days, custom lines, clickable links, `§` colors |
| Join tips | Click to fill chat with an enabled command the player has permission to use |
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

Run in the server console or in-game (OnlinePlayerAPI is installed automatically):

```text
# install
!!MCDR plugin install iridium
# update to the latest version
!!MCDR plugin install -U iridium
```

MCDR installs / updates the plugin from the catalogue repository.

### Option B: manual install

1. Install [OnlinePlayerAPI](https://github.com/AnzhiZhang/MCDReforgedPlugins/tree/master/src/online_player_api) (`>= 1.2.0`)
2. Download `Iridium-<version>.mcdr` from Releases (current release asset: `Iridium-26.12.18.mcdr`) and put it in MCDR `plugins/`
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

Config is grouped **by feature**. Each block has a consistent structure:

- `enabled`: enable/disable this feature (disabled features do not register commands/listeners)
- `permission`: permission level required by this feature (`0` guest / `1` user / `2` helper / `3` admin / `4` owner)
- remaining fields: feature-specific settings

On plugin updates, newly added config keys are **automatically written into the existing iridium.yml** without losing your values.

```yaml
force_version: ""

share:
  enabled: true
  permission: 1
  sound: true

hat:
  enabled: true
  permission: 1
  cooldown_seconds: 3

head:
  enabled: true
  permission: 1
  cooldown_seconds: 60

calculator:
  enabled: true
  permission: 1

join_tip:
  enabled: true
  permission: 1
  delay_seconds: 1.5

motd:
  enabled: true
  permission: 1
  start_day: "2026-12-16"
  lines:
    - "§6Welcome §e{player}§6 !"
    - "§7Server has been open for §b{days}§7 days"
    - "§7Website: {link:§bOpen website|https://www.skymirror.top}"
    - "§7QQ: {link:§f985402607|https://skymirror.top/qq}"
  servers:
    - name: "lobby"
      display: "Lobby"
      color: "b"

tips:
  enabled: true
  permission: 2
  interval_seconds: 300
  source: "cloud"
  cache_size: 40
  cloud_url: "https://www.skymirror.top/apis/public.api.hitokotohub.puresky.top/v1alpha1/sentence/random?limit="
  prefix: "[Tips]"
  ignore_prefixes:
    - "bot"
```

| Block | Field | Default | Description |
|-------|-------|---------|-------------|
| common | `force_version` | `""` | Force MC version; empty = auto |
| `share` | `enabled` / `permission` | `true` / `1` | Item-share toggle and permission |
| `share` | `sound` | `true` | Sound on `!!share` |
| `hat` | `enabled` / `permission` | `true` / `1` | Hand/head swap toggle and permission |
| `hat` | `cooldown_seconds` | `3` | `!!hat` cooldown; `0` = none |
| `head` | `enabled` / `permission` | `true` / `1` | Player-head toggle and permission |
| `head` | `cooldown_seconds` | `60` | `!!head` cooldown; `0` = none |
| `calculator` | `enabled` / `permission` | `true` / `1` | Calculator toggle and permission |
| `join_tip` | `enabled` / `permission` | `true` / `1` | Join command-tip toggle and permission |
| `join_tip` | `delay_seconds` | `1.5` | Join message delay; `0` = immediate |
| `motd` | `enabled` / `permission` | `true` / `1` | MOTD toggle and permission |
| `motd` | `start_day` | today | Server start date `YYYY-MM-DD` (day 1 = that date) |
| `motd` | `lines` | see above | MOTD lines with placeholders |
| `motd` | `servers` | see above | Clickable server-switch list |
| `tips` | `enabled` / `permission` | `true` / `2` | Scheduled tips toggle and command permission |
| `tips` | `interval_seconds` | `300` | Broadcast interval (seconds), default 5 min |
| `tips` | `source` | `"cloud"` | `cloud` (API) or `local` (`tips.yml`) |
| `tips` | `cache_size` | `40` | Number of cloud tips to cache at load |
| `tips` | `cloud_url` | see above | Cloud API; the cache count is appended (`...?limit=40`) |
| `tips` | `prefix` | `"[Tips]"` | Output prefix, supports `§` color codes |
| `tips` | `ignore_prefixes` | `["bot"]` | Player-name prefixes ignored when deciding if "real" players are online (they still receive broadcasts) |

After editing, run `!!MCDR reload plugin`.

Default MOTD lines (`motd.lines`, QQ group is clickable):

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
| `{days}` / `{day}` | Days since `motd.start_day` |
| `{online}` | Online count or `?` |
| `{link:text\|https://url}` | Clickable link |
| `{link:https://url}` | Clickable URL |
| `{server:name}` | Clickable server-switch text, runs `/server name` (name must be listed in `motd.servers`) |
| `§` | Vanilla color/style codes |

### Scheduled tips

Broadcasts one tip to **everyone** on the timer. Before sending it checks online players via **OnlinePlayerAPI**, ignoring names with the `tips.ignore_prefixes` prefixes (default `bot`); if no real players are online it skips this round. Two sources, chosen by `tips.source`:

**Local (`tips.source: "local"`)**

- `tips.yml` in the data folder, auto-created on first load and freely editable (supports `§` colors)
- Changes take effect after `!!MCDR reload plugin`

```yaml
tips:
  - "§e[Tip] §fNever dig straight up or down!"
  - "New players should shelter in a 'dig 3, cover 1' hole at night"
```

**Cloud (`tips.source: "cloud"`, default)**

- Fetches and caches `tips.cache_size` tips from `tips.cloud_url` (default 40)
- Requests **only once at plugin load**, then keeps using the cache until `!!MCDR reload plugin`
- Each reload re-fetches randomly, so tips differ every reload
- The API caps a single response (currently ~20 items); to cache 40 the plugin issues a few requests **at load** and de-duplicates
- On cloud failure it falls back to local `tips.yml`, then to built-in defaults

> `!!tips now` broadcasts one immediately; `!!tips` shows the status (both require permission level 2).

## Security

- The calculator accepts finite real numbers and limits absolute exponents to 64 and integer results to 2048 bits.
- Player names sanitized to `[A-Za-z0-9_]` before game commands
- Newlines stripped from console commands
- MOTD links limited to `http(s)` only

## Copyright

Copyright (c) 2026 云镜之端/SKYMirror.

This project is licensed under the **GNU GPL v3.0**. See `LICENSE`.
