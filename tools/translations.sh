#!/usr/bin/env bash
# Shared by export-translations and load-translations (v0.24.0 S1, S2); sourced after common.sh, defines functions
# only. How the series runs Odoo's translation export and import is the translations_command key of
# tools/odoo_versions.py: `i18n` (the i18n subcommand, odoo/cli/i18n.py) or `options` (the server's --i18n-export
# and --i18n-import options, odoo/tools/config.py).

# A language as the user names it: the ISO code of a language of the database, which is the name of its .po file
# (es, es_AR, sr@latin). Checked before it reaches a path or Odoo.
require_language() {
  local language=${1:-}
  if [[ ! "$language" =~ ^[A-Za-z]{2,3}(_[A-Za-z0-9]{2,8})?(@[A-Za-z]+)?$ ]]; then
    printf 'Language must be an ISO code such as es, es_AR or sr@latin: %s\n' "$language" >&2
    return 2
  fi
}

# The directory of the module in this checkout: the first addon root that holds it (require_module checked it).
module_directory() {
  local module=$1 root
  while IFS= read -r root; do
    if [[ -f "$root/$module/__manifest__.py" ]]; then
      printf '%s/%s\n' "$root" "$module"
      return 0
    fi
  done <<< "$ADDON_ROOTS"
  return 2
}

# Odoo reads and writes the terms of an installed module only: anything else is refused before Odoo starts.
require_installed_module() {
  local module=$1 database=$2 state
  state=$(module_state "$module" "$database") || return $?
  if [[ "$state" != installed ]]; then
    printf 'Module %s is not installed in %s (state: %s); install it with: %s\n' "$module" "$database" "$state" \
      "$(confirm_command install-module "$module" "$database")" >&2
    return 2
  fi
}

# language_codes <database> <iso code>...: sets LANGUAGE_CODES to the code (es_ES) of the active language of each ISO
# code (es), in order. Odoo names a .po file by the ISO code (odoo/cli/i18n.py) and loads or exports a language by its
# code (odoo/tools/translate.py), so both series get the code. An ISO code that is not active is refused.
language_codes() {
  local database=$1 rows iso code language found active activation names=()
  shift
  rows=$(database_query "$database" -AtF $'\t' -qc \
    "SELECT iso_code, code FROM res_lang WHERE active AND iso_code IS NOT NULL ORDER BY iso_code") || return $?
  LANGUAGE_CODES=()
  for language in "$@"; do
    found=
    while IFS=$'\t' read -r iso code; do
      if [[ -n "$iso" && "$iso" == "$language" ]]; then found=$code; break; fi
    done <<< "$rows"
    if [[ -z "$found" ]]; then
      while IFS=$'\t' read -r iso code; do
        if [[ -n "$iso" ]]; then names+=("$iso"); fi
      done <<< "$rows"
      printf -v active '%s, ' "${names[@]}"
      active=${active%, }
      printf 'Language %s is not active in %s; its active languages by ISO code (the .po file name): %s\n' \
        "$language" "$database" "${active:-none}" >&2
      # v0.24.0 field finding F7: name how to activate it, through odoo-shell (Odoo's own activation).
      activation="env['res.lang']._activate_lang(env['res.lang'].with_context(active_test=False).search("
      activation+="[('iso_code', '=', '$language')], limit=1).code); env.cr.commit()"
      activation="'${activation//\'/\'\"\'\"\'}'"  # single-quoted for a shell, as shlex.quote does
      printf 'Activate it with: echo %s | %s\n' "$activation" "$(confirm_command odoo-shell "$database")" >&2
      return 2
    fi
    LANGUAGE_CODES+=("$found")
  done
}

# The series' form of the translation commands (translations_command).
translations_command() {
  python3 -I -B "$(dirname "${BASH_SOURCE[0]}")/odoo_versions.py" "$ODOO_VERSION" translations_command
}

# run_odoo_i18n <subcommand> <argument>...: odoo-bin i18n <subcommand> with this checkout's configuration. The
# subcommand takes -c and -d alone (odoo/cli/i18n.py): --addons-path goes before `i18n`, the one place
# odoo/cli/command.py reads it, and --data-dir reaches Odoo as ODOO_DATA_DIR, the variable its configuration reads
# for data_dir over odoo.conf (odoo/tools/config.py, _load_env_options), as --data-dir is.
run_odoo_i18n() {
  local subcommand=$1 argument before=() inside=() data_dir=
  shift
  odoo_config_arguments || return $?
  for argument in "${ODOO_CONFIG_ARGUMENTS[@]}"; do
    case "$argument" in
      --addons-path=*) before+=("$argument") ;;
      --data-dir=*) data_dir=${argument#--data-dir=} ;;
      *) inside+=("$argument") ;;
    esac
  done
  if [[ -n "$data_dir" ]]; then
    ODOO_DATA_DIR=$data_dir "$PYTHON" "$ODOO_BIN" "${before[@]}" i18n "$subcommand" "${inside[@]}" "$@"
  else
    "$PYTHON" "$ODOO_BIN" "${before[@]}" i18n "$subcommand" "${inside[@]}" "$@"
  fi
}
