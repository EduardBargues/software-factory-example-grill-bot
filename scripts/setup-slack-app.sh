#!/usr/bin/env bash

set -euo pipefail

if [[ -t 1 ]] && command -v tput >/dev/null 2>&1 && [[ "$(tput colors 2>/dev/null || echo 0)" -ge 8 ]]; then
  BOLD=$(tput bold); DIM=$(tput dim); RESET=$(tput sgr0)
  BLUE=$(tput setaf 4); GREEN=$(tput setaf 2); YELLOW=$(tput setaf 3)
else
  BOLD=""; DIM=""; RESET=""; BLUE=""; GREEN=""; YELLOW=""
fi

TOTAL_STAGES=0

_STAGE_INDEX=0
ENV_FILE="${ENV_FILE:-.env}"
WRITTEN_ENV=()
WRITTEN_SECRET=()
SKIPPED=()

_clear() {
  [[ -t 1 ]] || return 0
  if command -v tput >/dev/null 2>&1 && tput clear 2>/dev/null; then return 0; fi
  printf '\033[2J\033[3J\033[H'
}

banner() {
  _clear
  printf '\n%s%s  %s%s\n' "$BOLD" "$BLUE" "$1" "$RESET"
  printf '%s  %s stages%s\n\n' "$DIM" "$TOTAL_STAGES" "$RESET"
  printf '%s  You drive the browser; this wizard tells you exactly what to do and\n' "$DIM"
  printf '  captures the values you copy back. Stop any time with Ctrl-C and re-run\n'
  printf '  later, since it remembers values already saved.%s\n' "$RESET"
  pause "Ready to start?"
}

stage() {
  _clear
  _STAGE_INDEX=$((_STAGE_INDEX + 1))
  printf '\n%s%s▸ Stage %s/%s · %s%s\n' \
    "$BOLD" "$BLUE" "$_STAGE_INDEX" "$TOTAL_STAGES" "$1" "$RESET"
}

say()  { printf '  %s\n' "$1"; }
step() { printf '  %s•%s %s\n' "$BLUE" "$RESET" "$1"; }
note() { printf '  %s%s%s\n' "$DIM" "$1" "$RESET"; }
warn() { printf '  %s⚠ %s%s\n' "$YELLOW" "$1" "$RESET"; }

open_url() {
  local url="$1"
  printf '  %s↗ opening%s %s\n' "$GREEN" "$RESET" "$url"
  { if   command -v wslview     >/dev/null 2>&1; then wslview "$url"
    elif command -v explorer.exe >/dev/null 2>&1; then explorer.exe "$url"
    elif command -v xdg-open    >/dev/null 2>&1; then xdg-open "$url"
    elif command -v open        >/dev/null 2>&1; then open "$url"
    else false; fi
  } >/dev/null 2>&1 || warn "couldn't open a browser, so visit it manually: $url"
}

pause() {
  printf '  %s%s%s ' "$DIM" "${1:-Press Enter to continue}" "$RESET"
  read -r _ || true
}

confirm() {
  local reply=""
  printf '  %s? %s [y/N] ' "$YELLOW" "$1"
  read -r reply || true
  [[ "$reply" =~ ^[Yy] ]]
}

_existing() {
  [[ -f "$ENV_FILE" ]] || return 1
  local line value sq="'\\''"; line=$(grep -E "^${1}=" "$ENV_FILE" | tail -n1) || return 1
  value="${line#*=}"
  if [[ "$value" == \'*\' ]]; then value="${value:1:${#value}-2}"; value="${value//"$sq"/\'}"
  elif [[ "$value" == \"*\" ]]; then
    value="${value:1:${#value}-2}"
    [[ "$value" == *[\\\$\"]* ]] && return 1
  fi
  printf '%s' "$value"
}

ask() {
  local key="$1" prompt="$2" current input rl_ignore_start=$'\001' rl_ignore_end=$'\002' p rc=0
  current=$(_existing "$key" || true)
  p="  $rl_ignore_start$BOLD$rl_ignore_end$prompt$rl_ignore_start$RESET$rl_ignore_end "
  [[ -n "$current" ]] && p+="$rl_ignore_start$DIM${rl_ignore_end}[Enter keeps current]$rl_ignore_start$RESET$rl_ignore_end "
  read -e -r -p "$p" input || rc=1
  if (( rc )) && [[ -z "$input" ]]; then return 1; fi
  [[ -z "$input" && -n "$current" ]] && input="$current"
  printf -v "$key" '%s' "$input"
}

ask_secret() {
  local key="$1" prompt="$2" current input rc=0
  current=$(_existing "$key" || true)
  if [[ -n "$current" ]]; then
    printf '  %s%s%s %s[Enter keeps current]%s ' "$BOLD" "$prompt" "$RESET" "$DIM" "$RESET"
  else
    printf '  %s%s%s ' "$BOLD" "$prompt" "$RESET"
  fi
  read -rs input || rc=1
  printf '\n'
  if (( rc )) && [[ -z "$input" ]]; then return 1; fi
  [[ -z "$input" && -n "$current" ]] && input="$current"
  printf -v "$key" '%s' "$input"
}

write_env() {
  local key="$1" value="$2" tmp sq="'\\''"
  [[ -e "$ENV_FILE" ]] || (umask 077 && : > "$ENV_FILE")
  tmp=$(mktemp)
  grep -vE "^${key}=" "$ENV_FILE" > "$tmp" || true
  printf "%s='%s'\n" "$key" "${value//\'/$sq}" >> "$tmp"
  cat "$tmp" > "$ENV_FILE"
  rm -f "$tmp"
  printf -v "$key" '%s' "$value"
  WRITTEN_ENV+=("$key")
  printf '  %s✓ wrote%s %s → %s\n' "$GREEN" "$RESET" "$key" "$ENV_FILE"
}

set_secret() {
  local name="$1" value="$2"
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    if printf '%s' "$value" | gh secret set "$name" >/dev/null 2>&1; then
      WRITTEN_SECRET+=("$name")
      printf '  %s✓ set%s GitHub secret %s\n' "$GREEN" "$RESET" "$name"
      return
    fi
  fi
  SKIPPED+=("GitHub secret $name (set it manually: gh secret set $name)")
  warn "skipped GitHub secret $name: gh not ready; set it later"
}

set_var() {
  local name="$1" value="$2"
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    if gh variable set "$name" --body "$value" >/dev/null 2>&1; then
      printf '  %s✓ set%s GitHub variable %s\n' "$GREEN" "$RESET" "$name"
      return
    fi
  fi
  SKIPPED+=("GitHub variable $name")
  warn "skipped GitHub variable $name, gh not ready; set it later"
}

finish() {
  _clear
  printf '\n%s%s  ✓ Setup complete%s\n' "$BOLD" "$GREEN" "$RESET"
  (( ${#WRITTEN_ENV[@]} ))    && note "wrote ${#WRITTEN_ENV[@]} value(s) to $ENV_FILE: ${WRITTEN_ENV[*]}"
  (( ${#WRITTEN_SECRET[@]} )) && note "set ${#WRITTEN_SECRET[@]} GitHub secret(s): ${WRITTEN_SECRET[*]}"
  if (( ${#SKIPPED[@]} )); then
    printf '\n'; warn "still to do by hand:"
    for s in "${SKIPPED[@]}"; do note "  - $s"; done
  fi
  printf '\n'
}

run_wizard() {

TOTAL_STAGES=6

banner "Set up the Slack app for the grill-bot"

stage "Create the Slack app from a manifest"
say "The manifest turns on Socket Mode, the bot scopes, and the app_mention"
say "event in one shot -- no manual toggling."
open_url "https://api.slack.com/apps"
step "Click 'Create New App' -> 'From a manifest'."
step "Pick your dedicated (personal) workspace -- not a corporate one."
step "Replace the placeholder with this manifest, then Create:"
cat <<'MANIFEST'
display_information:
  name: grill-bot
features:
  bot_user:
    display_name: grill-bot
    always_online: true
oauth_config:
  scopes:
    bot:
      - app_mentions:read
      - chat:write
      - channels:history
      - groups:history
      - reactions:write
settings:
  event_subscriptions:
    bot_events:
      - app_mention
  socket_mode_enabled: true
MANIFEST
warn "channels:history and groups:history are new scopes — the app must be REINSTALLED"
warn "(Settings → Install App → Reinstall to workspace) to get a fresh xoxb token."
pause "App created? Press Enter."

stage "Generate an app-level token (SLACK_APP_TOKEN)"
say "Socket Mode dials out over a websocket using an app-level token."
step "Left sidebar -> 'Basic Information' -> 'App-Level Tokens' -> 'Generate Token and Scopes'."
step "Name it 'socket', add the scope 'connections:write', then Generate."
step "Copy the token -- it starts with 'xapp-'."
ask_secret SLACK_APP_TOKEN "Paste the app-level token (xapp-...):"
write_env SLACK_APP_TOKEN "$SLACK_APP_TOKEN"

stage "Install the app -> bot token (SLACK_BOT_TOKEN)"
step "Left sidebar -> 'Install App' -> 'Install to <workspace>' -> Allow."
step "Copy the 'Bot User OAuth Token' -- it starts with 'xoxb-'."
ask_secret SLACK_BOT_TOKEN "Paste the bot token (xoxb-...):"
write_env SLACK_BOT_TOKEN "$SLACK_BOT_TOKEN"

stage "Invite the bot to a channel"
say "The bot only sees @mentions in channels it is a member of."
step "In Slack, create or open a channel (e.g. #grill-test)."
step "Invite the bot: type  /invite @grill-bot  in that channel."
pause "Bot invited? Press Enter."

stage "GitHub token for issues"
say "The bot reads the grilling issue, swaps its labels and records approved designs in it."
open_url "https://github.com/settings/personal-access-tokens/new"
step "Create a fine-grained token scoped to the grill-bot repo."
step "Repository permissions: Issues -> Read and write (Metadata read is automatic)."
step "Copy the token -- it starts with 'github_pat_'."
ask_secret GITHUB_TOKEN "Paste the GitHub token (github_pat_...):"
write_env GITHUB_TOKEN "$GITHUB_TOKEN"

stage "Who can approve a one-way door (GRILL_APPROVERS)"
say "Only these people can approve a one-way door. Left empty, nobody can."
step "In Slack, open your profile -> the three dots -> 'Copy member ID' (it starts with 'U')."
ask GRILL_APPROVERS "Slack member IDs, separated by commas:"
write_env GRILL_APPROVERS "$GRILL_APPROVERS"

stage "Run it"
say "Start the bot -- it connects over Socket Mode and listens for @mentions:"
step "uv run python -m grill_bot"
say "Then mention it in that channel:  @grill-bot hello"
say "It replies that this thread is not an active session yet -- that reply"
say "confirms the websocket connected and the bot answers when tagged."

finish
}

run_wizard "$@"; exit
