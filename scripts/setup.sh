#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Installs or updates the Omarchy Adoption Tracker daemon. Run it yourself:
# the Omarchy plugin installer never runs plugin code, hooks or sudo.
#
#   bash ~/.config/omarchy/plugins/io.github.gio1612.omarchy-adoption/scripts/setup.sh
#
#   --check    verify prerequisites and exit; changes nothing
#   --force    recreate the venv from scratch
#   --update   install the code, venv and unit, then restart the service if
#              it is enabled; no prerequisite checks (scripts/deploy.sh)
#
# Safe to re-run: every step makes the installed copy match this checkout.
# What it touches, and nothing else:
#   ~/.local/lib/omarchy-adoption-tracker/       daemon code (stale modules removed)
#   $XDG_DATA_HOME/omarchy-adoption-tracker/     venv + SQLite database
#   ~/.config/systemd/user/                      the user service unit
# It never edits ~/.config/hypr/ or any other application's configuration.
# ---------------------------------------------------------------------------
set -euo pipefail
shopt -s nullglob

source_root=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
slug="omarchy-adoption-tracker"

check_only=false
force_venv=false
update_only=false
for arg in "$@"; do
  case "$arg" in
    --check) check_only=true ;;
    --force) force_venv=true ;;
    --update) update_only=true ;;
    -h|--help) sed -n '2,19p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "setup.sh: unknown argument: $arg" >&2; exit 2 ;;
  esac
done

lib_dir="$HOME/.local/lib/$slug"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
data_dir="$data_home/$slug"
venv_dir="$data_dir/venv"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
unit_file="$unit_dir/$slug.service"

# Makes the installed daemon match this checkout. Idempotent.
install_daemon() {
  install -d -m 700 -- "$lib_dir" "$data_dir" "$unit_dir"

  local f
  for f in "$source_root"/backend/*.py; do
    install -m 644 -- "$f" "$lib_dir/"
  done
  for f in "$lib_dir"/*.py; do
    [[ -e "$source_root/backend/${f##*/}" ]] || rm -f -- "$f"
  done
  chmod 755 -- "$lib_dir/daemon.py"

  if $force_venv; then
    rm -rf -- "$venv_dir"
  fi
  if [[ ! -x $venv_dir/bin/python ]]; then
    python3 -m venv "$venv_dir"
  fi
  # Reinstalled only when the requirements changed, so a re-run is offline.
  if ! cmp -s "$source_root/backend/requirements.txt" "$venv_dir/requirements.txt"; then
    "$venv_dir/bin/pip" install --quiet --upgrade pip
    "$venv_dir/bin/pip" install --quiet -r "$source_root/backend/requirements.txt"
    install -m 644 -- "$source_root/backend/requirements.txt" "$venv_dir/requirements.txt"
  fi

  sed -e "s|@PYTHON@|$venv_dir/bin/python|" -e "s|@LIB_DIR@|$lib_dir|" \
      -e "s|@DATA_HOME@|$data_home|" -e "s|@DATA_DIR@|$data_dir|" \
      "$source_root/systemd/$slug.service" > "$unit_file.new"
  chmod 644 -- "$unit_file.new"
  mv -f -- "$unit_file.new" "$unit_file"
  systemctl --user daemon-reload
}

if $update_only; then
  install_daemon
  if systemctl --user is-enabled --quiet "$slug.service" 2>/dev/null; then
    systemctl --user restart "$slug.service"
    echo "setup.sh: updated and restarted $slug.service"
  else
    echo "setup.sh: updated; $slug.service is not enabled (run setup.sh without --update)"
  fi
  exit 0
fi

problems=0
note_problem() { echo "setup.sh: $*" >&2; problems=$((problems + 1)); }

# --- prerequisites -----------------------------------------------------------

for cmd in python3 systemctl install cmp; do
  command -v "$cmd" >/dev/null 2>&1 || note_problem "required command is missing: $cmd"
done

if ! python3 -c 'import venv' >/dev/null 2>&1; then
  note_problem "python3 is missing the 'venv' module (install python-virtualenv / python3-venv)"
fi

# Reading /dev/input/event* needs the `input` group, never root or setuid.
# The group database (`id -nG "$USER"`, what usermod edits) and this login
# session's credentials (`id -nG`, stamped at login) are different facts:
# after `usermod -aG input` nothing running can read input until a re-login.
in_group_db=false
in_session=false
id -nG "$USER" 2>/dev/null | tr ' ' '\n' | grep -qx input && in_group_db=true
id -nG          2>/dev/null | tr ' ' '\n' | grep -qx input && in_session=true

if ! $in_group_db; then
  note_problem "$USER is not in the 'input' group (needed to read /dev/input/event*).
  Run:  sudo usermod -aG input $USER
  then log out and back in, and re-run this script."
elif ! $in_session; then
  note_problem "$USER is in the 'input' group, but this login session predates it.
  Group membership is stamped at login, so nothing running right now -- including
  systemd --user and the tracker daemon -- can read /dev/input/event*.
  Log out and back in (or reboot), then re-run this script."
fi

if ! systemctl --user show-environment >/dev/null 2>&1; then
  note_problem "no systemd --user session is available; cannot install the daemon service"
fi

if $check_only; then
  if (( problems == 0 )); then
    echo "setup.sh: all prerequisites satisfied."
    exit 0
  fi
  echo "setup.sh: $problems prerequisite problem(s); see above." >&2
  exit 1
fi

if (( problems > 0 )); then
  echo "setup.sh: refusing to install with $problems unmet prerequisite(s)." >&2
  exit 1
fi

# --- install -----------------------------------------------------------------

install_daemon
systemctl --user enable "$slug.service"
# restart, not start: a re-run must replace a daemon running older code.
systemctl --user restart "$slug.service"

# --- verify ------------------------------------------------------------------

if ! "$venv_dir/bin/python" "$lib_dir/daemon.py" --self-test; then
  echo "setup.sh: self-test reported problems (see above) -- the daemon may still work" >&2
fi

if systemctl --user is-active --quiet "$slug.service"; then
  echo "Installed. Daemon: $slug.service (enabled at login, running now)."
else
  echo "setup.sh: $slug.service is not active. Check:" >&2
  echo "  journalctl --user -u $slug.service -n 50 --no-pager" >&2
  exit 1
fi

echo "Add the 'Adoption Tracker' bar widget from Omarchy's plugin/widget picker to see stats."
