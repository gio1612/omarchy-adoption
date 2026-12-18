#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Pushes this checkout out to the running Omarchy setup. This project has
# three copies (see AGENTS.md), and edits here reach neither of the others
# on their own:
#
#   1. this checkout                              edit + test here
#   2. ~/.config/omarchy/plugins/<id>             the shell loads the widget here
#   3. ~/.local/lib/omarchy-adoption-tracker      the systemd service runs here
#
# Copy 2 gets the QML, JS, JSON and backend files, with files this checkout
# no longer has removed. Copy 3, the venv and the unit are updated by
# `scripts/setup.sh --update`, which restarts the service when it is enabled.
# Then, if a file the shell loads (QML, JS, manifest) changed, the shell is
# restarted: a plugin rescan can keep running the previous QML.
#
#   bash scripts/deploy.sh            # deploy, restart the daemon, restart the shell
#   bash scripts/deploy.sh --no-shell # skip the shell restart
#   bash scripts/deploy.sh --dry-run  # say what would happen, change nothing
# ---------------------------------------------------------------------------
set -euo pipefail
shopt -s nullglob

source_root=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
id=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" \
       "$source_root/manifest.json")
slug="omarchy-adoption-tracker"
plugin_dir="${OMARCHY_PLUGIN_DIR:-$HOME/.config/omarchy/plugins/$id}"
unit_file="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$slug.service"

shell_reload=true
dry_run=false
for arg in "$@"; do
  case "$arg" in
    --no-shell) shell_reload=false ;;
    --dry-run)  dry_run=true ;;
    *) echo "deploy.sh: unknown argument: $arg" >&2; exit 2 ;;
  esac
done

run() {
  if $dry_run; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

widget_changed=false

# Makes `dest` hold exactly the files of `src` that match `pattern`. With
# `widget` as a fourth argument, a copied or removed file that differs from
# what was there marks the widget as changed.
mirror() {
  local src=$1 dest=$2 pattern=$3 widget=${4:-} f
  run install -d -m 755 -- "$dest"
  for f in "$src"/$pattern; do
    if [[ -n $widget ]] && ! cmp -s -- "$f" "$dest/${f##*/}"; then
      widget_changed=true
    fi
    run install -m 644 -- "$f" "$dest/"
  done
  for f in "$dest"/$pattern; do
    if [[ ! -e "$src/${f##*/}" ]]; then
      [[ -n $widget ]] && widget_changed=true
      run rm -f -- "$f"
    fi
  done
}

missing=()

if [[ -d $plugin_dir ]]; then
  mirror "$source_root" "$plugin_dir" '*.qml' widget
  mirror "$source_root" "$plugin_dir" '*.js' widget
  cmp -s -- "$source_root/manifest.json" "$plugin_dir/manifest.json" || widget_changed=true
  mirror "$source_root/backend" "$plugin_dir/backend" '*.py'
  mirror "$source_root/scripts" "$plugin_dir/scripts" '*.sh'
  mirror "$source_root/systemd" "$plugin_dir/systemd" '*.service'
  run install -m 644 -- "$source_root/manifest.json" "$plugin_dir/"
  run install -m 644 -- "$source_root/backend/requirements.txt" "$plugin_dir/backend/"
  echo "deploy: synced the widget, backend and install scripts -> $plugin_dir"
else
  missing+=("plugin dir $plugin_dir (omarchy plugin add)")
fi

if [[ -f $unit_file ]]; then
  run bash "$source_root/scripts/setup.sh" --update
else
  missing+=("daemon service $unit_file (bash scripts/setup.sh)")
fi

if ! $shell_reload; then
  :
elif ! $widget_changed; then
  echo "deploy: widget files unchanged -- the shell keeps running"
elif command -v omarchy >/dev/null 2>&1; then
  run omarchy restart shell || true
  echo "deploy: restarted the Omarchy shell so it loads the new widget"
else
  echo "deploy: omarchy not found -- restart the shell to load the new widget"
fi

if (( ${#missing[@]} > 0 )); then
  echo "deploy: not installed, so not deployed:" >&2
  printf '  - %s\n' "${missing[@]}" >&2
fi
