#!/usr/bin/env bash
set -Eeuo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/oasis_env.sh"
# Only the entry point and project wrappers set the explicit root (OASIS_PROJECT_ROOT). Never infer
# it from installed tools.
_project_root=$(oasis_variable PROJECT_ROOT)
if [[ -z "$_project_root" || ! -d "$_project_root" ]]; then
  printf 'OASIS_PROJECT_ROOT must name an existing project directory.\n' >&2
  return 2
fi
_config_output=$(python3 -B "$(dirname "${BASH_SOURCE[0]}")/config.py" "$_project_root") || return $?
unset _project_root
# config.py sets ENTERPRISE_SOURCE only when it is configured: never inherit the caller's.
unset ENTERPRISE_SOURCE
eval "$_config_output"
unset _config_output
# The Odoo series' demo-off options (tools/odoo_versions.py) as words; config.py shell-quoted them.
eval "ODOO_DEMO_OFF_ARGUMENTS=($ODOO_DEMO_OFF_ARGS)"
# Child helpers (test_temp.py -> compact_log_directory) need the logs directory and the checkout slug;
# test_temp.py (also through gc.py) removes filestores under DATA_DIR (the series section's data_dir).
export CHECKOUT_KIND CHECKOUT_SLUG CHECKOUT_MAIN_ROOT LOGS_DIR DATA_DIR

# The single derivation of a checkout's managed database name: the checkout slug goes right
# after the managed prefix (acme_dev_shop_feature_coffee); the main checkout keeps <prefix><rest>.
checkout_database_name() {
  local prefix=$1 rest=$2
  if [[ -n "${CHECKOUT_SLUG:-}" ]]; then
    printf '%s%s_%s\n' "$prefix" "$CHECKOUT_SLUG" "$rest"
  else
    printf '%s%s\n' "$prefix" "$rest"
  fi
}

# A configured test_database belongs to the main checkout's namespace; config.py already
# checked that the slugged name still fits in 56 bytes.
if [[ -n "$TEST_DATABASE" ]]; then
  TEST_DATABASE=$(checkout_database_name "$TEST_PREFIX" "${TEST_DATABASE#"$TEST_PREFIX"}")
fi

# PostgreSQL identifiers hold at most 63 bytes; count bytes, not characters.
database_name_bytes() {
  local LC_ALL=C
  printf '%s\n' "${#1}"
}

compose() {
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"
}

require_source() {
  if ! python3 -B "$(dirname "${BASH_SOURCE[0]}")/config.py" --release "$ODOO_SOURCE/odoo/release.py" "$ODOO_VERSION"; then
    printf 'Odoo source must declare release %s.\n' "$ODOO_VERSION" >&2
    return 2
  fi
}

# The local paths and the Odoo source release of the runtime, without running Odoo (start --print-command);
# require_runtime also checks what odoo-bin --version reports. The environment's Python may be any version
# (v0.22.0 S5: oasis never chooses it; Odoo itself checks the Python it runs on).
require_runtime_paths() {
  local path
  for path in "$PYTHON" "$ODOO_BIN" "$ODOO_CONFIG" "$COMPOSE_FILE" "$ENV_FILE"; do
    if [[ ! -e "$path" ]]; then
      printf 'Missing required local path: %s\n' "$path" >&2
      return 1
    fi
  done
  require_source
}

# The exact command a refusal names (a Tier B one's --confirm, tools/policy.py; the plan of
# create-database for a missing database): `<program> --project <root> <args>`,
# shell-quoted like the Python tools do (shlex.join).
confirm_command() {
  python3 -I -c 'import shlex, sys; print(shlex.join(sys.argv[1:]))' "$(program_name)" --project "$PROJECT_ROOT" "$@"
}

# confirmed_compose_project <command>: prints the compose project a Tier B command confirmed with
# --confirm <compose project> acts on (recreate-postgres-volume, stop --postgres; v0.25.0 S10): the top-level name: of
# the compose file. Fails (status 2, nothing changed) when the file has none, or when a COMPOSE_PROJECT_NAME (in the
# environment, else in the env file) makes docker compose use another project; <command> is what the refusal tells
# the user to run again. Call it in an assignment (`project=$(confirmed_compose_project ...)`), so errexit stops there.
confirmed_compose_project() {
  local again=$1 helper project selected where='in the environment'
  helper="$(dirname "${BASH_SOURCE[0]}")/db_account.py"
  project=$(python3 -I -B "$helper" compose-project "$COMPOSE_FILE") || return $?
  if [[ -z "$project" ]]; then
    printf 'ERROR: %s has no top-level name: add one (%s doctor checks it), then run %s again.\n' \
      "$COMPOSE_FILE" "$(program_name)" "$again" >&2
    return 2
  fi
  # docker compose ranks COMPOSE_PROJECT_NAME (the environment's, else the env file's) above the top-level
  # name: the other oasis commands then run another project, which the confirmed command must not leave behind.
  selected=${COMPOSE_PROJECT_NAME:-}
  if [[ -z "$selected" && -e "$ENV_FILE" ]]; then
    selected=$(python3 -I -B "$helper" compose-project-name "$ENV_FILE") || return $?
    where="in $ENV_FILE"
  fi
  if [[ -n "$selected" && "$selected" != "$project" ]]; then
    printf 'ERROR: COMPOSE_PROJECT_NAME %s makes docker compose use the compose project %s, not %s (the top-level name: of %s); nothing changed: unset it or set it to %s, then run %s again.\n' \
      "$where" "$selected" "$project" "$COMPOSE_FILE" "$project" "$again" >&2
    return 2
  fi
  printf '%s\n' "$project"
}

require_runtime() {
  local odoo_version series
  require_runtime_paths
  odoo_version=$("$PYTHON" "$ODOO_BIN" --version 2>/dev/null) || return $?
  # The configured series as a whole number in what odoo-bin --version prints.
  series="(^|[^0-9])${ODOO_VERSION//./\\.}([^0-9]|\$)"
  if [[ ! "$odoo_version" =~ $series ]]; then
    printf 'Odoo runtime %s is required; %s reports: %s.\n' "$ODOO_VERSION" "$ODOO_BIN" "${odoo_version%%$'\n'*}" >&2
    printf 'Point community under [series."%s"] at an Odoo %s source, then check it with %s doctor.\n' \
      "$ODOO_VERSION" "$ODOO_VERSION" "$(program_name)" >&2
    return 2
  fi
}

# debugpy_version: the version of debugpy that the environment's Python imports, run as it runs Odoo (start --debug runs
# `$PYTHON -m debugpy ...`, v0.23.0 S1); fails, printing nothing, when it imports none. debugpy is optional and the
# environment is the user's: oasis never installs it (doctor --environment says whether it is there).
debugpy_version() {
  local version
  version=$("$PYTHON" -c 'import debugpy; print(debugpy.__version__)' 2>/dev/null) || return 1
  version=${version%%$'\n'*}
  if [[ -z "$version" ]]; then return 1; fi
  printf '%s\n' "$version"
}

# debugpy_install_command: how the user installs debugpy into the environment with their own tool, the way doctor
# --environment names a missing dependency (tools/dependencies.py): `uv pip install --python <python> debugpy or
# <python> -m pip install debugpy`, the path shell-quoted.
debugpy_install_command() {
  local python
  python=$(python3 -I -c 'import shlex, sys; print(shlex.quote(sys.argv[1]))' "$PYTHON")
  printf 'uv pip install --python %s debugpy or %s -m pip install debugpy\n' "$python" "$python"
}

# The single source of the configuration options of every Odoo command line, set right before
# Odoo starts: "$PYTHON" "$ODOO_BIN" [shell] "${ODOO_CONFIG_ARGUMENTS[@]}" ...
# -c <odoo.conf>, then --addons-path and --data-dir when they apply; the decision is
# odoo_addons_path.config_arguments, which dev_users_runtime.py imports for its in-process
# Odoo configuration. An odoo.conf without addons_path gets one composed from the Enterprise
# source, the checkout's addon roots and the Community addons (every kind of checkout). With
# one, a linked worktree that shares the main checkout's odoo.conf gets that addons_path with
# the main checkout's root replaced by its own root; the main checkout and a project outside
# git keep -c alone. The series section's data_dir adds --data-dir=<DATA_DIR>. When git failed in a linked
# worktree whose oasis-checkout.toml sets checkout_slug, config.py reports no main checkout: an odoo.conf
# inside the worktree is used as it is, a shared one with an addons_path is refused.
odoo_config_arguments() {
  local output root roots=()
  while IFS= read -r root; do roots+=("$root"); done <<< "$ADDON_ROOTS"
  output=$(python3 -I -B "$(dirname "${BASH_SOURCE[0]}")/odoo_addons_path.py" --arguments \
    "$ODOO_CONFIG" "${CHECKOUT_KIND:-}" "${CHECKOUT_MAIN_ROOT:-}" "$PROJECT_ROOT" "$ODOO_SOURCE" \
    "${ENTERPRISE_SOURCE:-}" "${DATA_DIR:-}" "${roots[@]}") || return $?
  # odoo_addons_path.py shell-quoted every word.
  eval "ODOO_CONFIG_ARGUMENTS=($output)"
  export_database_account
}

# Odoo's database account (v0.16.0 S2, tools/db_account.py): what odoo.conf leaves empty of db_user
# and db_password comes from ODOO_DB_USER and ODOO_DB_PASSWORD of the env file, exported as PGUSER
# and PGPASSWORD (libpq reads them), never on Odoo's command line; what odoo.conf sets is kept.
# The values travel through a pipe into this shell; nothing is printed.
export_database_account() {
  local output
  output=$(python3 -I -B "$(dirname "${BASH_SOURCE[0]}")/db_account.py" exports "$ODOO_CONFIG" "$ENV_FILE") || return $?
  # db_account.py shell-quoted every value.
  eval "$output"
}

# One option of the configured odoo.conf (http_port, gevent_port, longpolling_port or http_interface),
# or nothing.
odoo_conf_option() {
  python3 -I -B "$(dirname "${BASH_SOURCE[0]}")/odoo_addons_path.py" --option "$1" "$ODOO_CONFIG"
}

# This checkout's server record and port probes, outside the repository (tools/runtime_state.py).
runtime_state() {
  python3 -I -B "$(dirname "${BASH_SOURCE[0]}")/runtime_state.py" "$@"
}

require_module() {
  local module=${1:-} root
  if [[ -z "$module" || ! "$module" =~ ^[A-Za-z0-9_]+$ ]]; then
    printf 'Module must use only letters, numbers, and underscores.\n' >&2
    return 2
  fi
  while IFS= read -r root; do
    if [[ -f "$root/$module/__manifest__.py" ]]; then return 0; fi
  done <<< "$ADDON_ROOTS"
  printf 'Module not found in this repository: %s\n' "$module" >&2
  return 2
}

require_database_name() {
  local database=${1:-}
  if [[ -z "$database" || ! "$database" =~ ^[A-Za-z0-9_]+$ ]]; then
    printf 'Database name must use only letters, numbers, and underscores.\n' >&2
    return 2
  fi
}

# A managed name of this checkout's namespace (prefix, slug, 63 bytes), trash names included:
# the trash commands and the session helpers use it; every other command calls
# require_managed_database_name, which also refuses trash names.
require_namespace_database_name() {
  local database=${1:-}
  require_database_name "$database"
  if [[ "$database" != "$DEV_PREFIX"* && "$database" != "$TEST_PREFIX"* ||
        "$database" == "$DEV_PREFIX" || "$database" == "$TEST_PREFIX" ]]; then
    printf 'Managed databases must use %s<name> or %s<name>: %s\n' "$DEV_PREFIX" "$TEST_PREFIX" "$database" >&2
    return 2
  fi
  if [[ -n "${CHECKOUT_SLUG:-}" ]]; then
    local dev_namespace="$DEV_PREFIX${CHECKOUT_SLUG}_" test_namespace="$TEST_PREFIX${CHECKOUT_SLUG}_"
    if [[ "$database" != "$dev_namespace"* && "$database" != "$test_namespace"* ||
          "$database" == "$dev_namespace" || "$database" == "$test_namespace" ]]; then
      printf 'Databases of checkout %s must use %s<name> or %s<name>: %s\n' \
        "$CHECKOUT_SLUG" "$dev_namespace" "$test_namespace" "$database" >&2
      return 2
    fi
  fi
  if (( $(database_name_bytes "$database") > 63 )); then
    printf 'Database names must be at most 63 bytes: %s\n' "$database" >&2
    return 2
  fi
}

# Trash names (drop-database, tools/trash.py) end in _trash_<YYYYMMDD>_<HHMMSS>: reserved for the
# trash, so no normal command creates, uses or drops one; `trash restore` and `trash empty` take them.
is_trash_database_name() {
  [[ "${1:-}" =~ _trash_[0-9]{8}_[0-9]{6}$ ]]
}

require_managed_database_name() {
  local database=${1:-}
  require_namespace_database_name "$database"
  if is_trash_database_name "$database"; then
    printf 'Database names ending in _trash_<YYYYMMDD>_<HHMMSS> are reserved for the trash: %s\n' "$database" >&2
    return 2
  fi
}

require_trash_database_name() {
  local database=${1:-}
  require_namespace_database_name "$database"
  if ! is_trash_database_name "$database"; then
    printf 'Not a trash database of this checkout: %s\n' "$database" >&2
    return 2
  fi
}

# Names ending in the disposable run suffix (_r<6 hex>, optionally _update) belong to the
# disposable runs of test-module and verify-module. The commands that create or reuse a
# database for normal work (create-database, install-module, update-module, odoo-shell,
# start -d, and test-module/verify-module with an explicit or configured
# database) call this guard instead of require_managed_database_name and refuse them;
# drop-database, module-state and prune-test-databases accept them. The phases of a disposable verify-module
# run (its children) use the run's names: accepted while the parent process holds their live
# run lock in this checkout.
require_working_database_name() {
  local database=${1:-}
  require_managed_database_name "$database"
  if [[ "$database" =~ _r[0123456789abcdef]{6}(_update)?$ ]] &&
      ! runtime_state run-owned "$PROJECT_ROOT" "$database" "$PPID"; then
    printf 'Database names ending in _r<6 hex> are reserved for disposable runs: %s\n' "$database" >&2
    return 2
  fi
}

# A database that gets an _update sibling must leave room for it within 63 bytes.
require_update_sibling_room() {
  local database=$1
  if (( $(database_name_bytes "$database") > 56 )); then
    printf 'Test databases with an _update sibling must be at most 56 bytes: %s\n' "$database" >&2
    return 2
  fi
}

# install-module, update-module and odoo-shell operate on existing databases only; they never create one
# (v0.20.0 S12): create-database is the one command that does, through its plan.
require_existing_database() {
  local database=$1
  # Outside the condition, so an unavailable service fails instead of looking missing.
  wait_for_database >/dev/null
  if ! database_exists "$database"; then
    printf 'Database %s does not exist; create it with: %s\n' "$database" "$(confirm_command create-database --plan)" >&2
    return 2
  fi
}

# Checkouts that share a compose file share its database service: two simultaneous `compose up`
# calls race (Docker's container name conflict), so `up` runs under an exclusive flock of
# that compose file's lock in the user's runtime root (tools/runtime_state.py compose-lock),
# waiting at most 120 s. Once the first caller finished, the next `up` finds the service
# running. The lock descriptor is closed before returning, so Odoo never inherits it.
# OASIS_COMPOSE_LOCK_TIMEOUT (seconds) exists for the tests only. Every step checks its own status and returns it (never errexit), so a
# caller may run it in a condition or a `||` list, where errexit is off, and still get a non-zero
# status on any failure (recreate-postgres-volume does; tests/test_credentials.py covers each one).
wait_for_database() {
  local lock lock_fd timeout=120 status=0
  if ! command -v flock >/dev/null 2>&1; then
    printf 'WARNING: flock not found; starting the database service without the cross-checkout lock.\n' >&2
    compose up -d --wait --wait-timeout 60 "$DB_SERVICE"
    return
  fi
  local configured
  configured=$(oasis_variable COMPOSE_LOCK_TIMEOUT)
  if [[ "$configured" =~ ^[0-9]+([.][0-9]+)?$ ]]; then
    timeout=$configured
  fi
  lock=$(runtime_state compose-lock "$COMPOSE_FILE") || return $?
  exec {lock_fd}>>"$lock" || return 1
  flock -w "$timeout" "$lock_fd" || status=$?
  if (( status != 0 )); then
    exec {lock_fd}>&-
    if (( status == 1 )); then
      printf 'Timed out waiting for another checkout to start the database service.\n' >&2
    fi
    return 1
  fi
  compose up -d --wait --wait-timeout 60 "$DB_SERVICE" || status=$?
  exec {lock_fd}>&-
  return "$status"
}

# read_print_command <argument>...: for install-module, update-module, test-module and stop (v0.38.0 S14): sets
# print_odoo to true when --print-command is the first argument (the caller shifts it); anywhere else it is refused
# (exit 2), as start does. Then nothing runs: no Odoo, no database service.
print_odoo=false
read_print_command() {
  if [[ ${1:-} == --print-command ]]; then
    print_odoo=true
    shift
    source "$(dirname "${BASH_SOURCE[0]}")/server_args.sh"  # print_server_command
  fi
  local argument
  for argument in "$@"; do
    if [[ "$argument" == --print-command ]]; then
      printf -- '--print-command must be the first argument.\n' >&2
      exit 2
    fi
  done
}

# Runs Odoo with this checkout's configuration, or prints that command line (read_print_command).
run_odoo() {
  odoo_config_arguments || return $?
  set -- "$PYTHON" "$ODOO_BIN" "${ODOO_CONFIG_ARGUMENTS[@]}" "$@"
  if "$print_odoo"; then print_server_command "$@"; else "$@"; fi
}

database_psql() {
  compose exec -T "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    exec psql -U "$ODOO_DB_USER" -d "$POSTGRES_DB" "$@"
  ' sh "$@"
}

database_query() {
  local database=$1
  shift
  require_database_name "$database"
  compose exec -T "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    database=$1
    shift
    exec psql -U "$ODOO_DB_USER" -d "$database" "$@"
  ' sh "$database" "$@"
}

# Whether the database exists. A probe that fails ends the command: callers use this as a
# condition, where a failure would otherwise look like a missing database.
database_exists() {
  local database=$1 found
  require_database_name "$database"
  wait_for_database >/dev/null
  if ! found=$(database_psql -Atqc "SELECT 1 FROM pg_database WHERE datname = '$database'"); then
    printf 'Cannot check whether database %s exists.\n' "$database" >&2
    exit 1
  fi
  [[ "$found" == 1 ]]
}

# The state of a module in an existing database: ir_module_module.state, `uninitialized` when
# Odoo never initialized the database, `not_found` when it has no such module. A query that
# fails returns its status: callers run this in a command substitution, where errexit is off.
module_state() {
  local module=$1 database=$2 initialized row
  initialized=$(database_query "$database" -Atqc "SELECT to_regclass('public.ir_module_module') IS NOT NULL") || return $?
  if [[ "$initialized" != t ]]; then
    printf 'uninitialized\n'
    return 0
  fi
  row=$(database_query "$database" -AtF $'\t' -qc "SELECT state, COALESCE(latest_version, '') FROM ir_module_module WHERE name = '$module'") || return $?
  if [[ -z "$row" ]]; then
    printf 'not_found\n'
    return 0
  fi
  printf '%s\n' "${row%%$'\t'*}"
}

list_managed_databases() {
  wait_for_database >/dev/null
  query_managed_databases
}

# The names under both managed prefixes, every namespace, in name order; the service must be up.
query_managed_databases() {
  local dev_like=${DEV_PREFIX//_/\\_} test_like=${TEST_PREFIX//_/\\_}
  database_psql -Atqc "SELECT datname FROM pg_database WHERE datname LIKE '$dev_like%' ESCAPE '\\' OR datname LIKE '$test_like%' ESCAPE '\\' ORDER BY datname"
}

# This checkout's databases (list-databases, and so the menu's database choices), in query order:
# the prefix query above (every namespace, as prune-test-databases --all-checkouts needs it), then the namespace
# rule prune-test-databases and the trash apply (tools/trash.py owned): a checkout with a slug keeps
# <prefix><slug>_<name>; the main checkout (or a project outside git) keeps <prefix><name>
# except the namespaces of its existing linked worktrees (`git worktree list`). The names are
# filtered in Python, so no slug reaches SQL. Trash names are listed like any other name.
list_checkout_databases() {
  local databases
  # Explicit statuses: errexit does not apply inside a command substitution or an || list.
  wait_for_database >/dev/null || return $?
  databases=$(query_managed_databases) || return $?
  python3 -I -B -c '
import sys
from pathlib import Path
tools, root, dev, test, slug = sys.argv[1:]
sys.path.insert(0, tools)
import trash
try:
    slugs = trash.gc.checkout_slugs(Path(root))
except trash.config.InvalidConfig as exc:
    print(f"ERROR: {exc}", file=sys.stderr)
    raise SystemExit(2)
for line in sys.stdin:
    name = line.strip()
    if name and trash.owned(name, dev, test, slug, slugs):
        print(name)
' "$(dirname "${BASH_SOURCE[0]}")" "$PROJECT_ROOT" "$DEV_PREFIX" "$TEST_PREFIX" "${CHECKOUT_SLUG:-}" <<< "$databases"
}

managed_database_session_count() {
  local database=$1
  require_namespace_database_name "$database"
  database_session_count "$database"
}

terminate_managed_database_sessions() {
  local database=$1
  require_namespace_database_name "$database"
  terminate_database_sessions "$database"
}

# The size of an existing database in bytes (pg_database_size).
database_size() {
  local database=$1
  require_namespace_database_name "$database"
  any_database_size "$database"
}

# The queries behind the three helpers above, for a name its caller already checked: they check only that it is
# safe to quote (require_database_name). The managed_* helpers and database_size check the namespace first;
# adopt-database checks require_adoptable_database_name.
database_session_count() {
  local database=$1
  require_database_name "$database" || return $?
  wait_for_database >/dev/null
  database_psql -Atqc "SELECT count(*) FROM pg_stat_activity WHERE datname = '$database' AND pid <> pg_backend_pid()"
}

terminate_database_sessions() {
  local database=$1
  require_database_name "$database" || return $?
  wait_for_database >/dev/null
  database_psql -Atqc "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$database' AND pid <> pg_backend_pid()" >/dev/null
}

any_database_size() {
  local database=$1
  require_database_name "$database" || return $?
  database_psql -Atqc "SELECT pg_database_size('$database')"
}

# adopt-database (v0.23.0 S4) renames a database made before oasis into this checkout's namespace.
# tools/adopt_database.py already refused PostgreSQL's system names, trash names, other series' prefixes and the
# namespaces of every checkout it knows; these helpers check again that the name is safe to quote, is no trash name and
# lies outside this checkout's namespace.
require_adoptable_database_name() {
  local database=${1:-}
  require_database_name "$database" || return $?
  if is_trash_database_name "$database" || require_namespace_database_name "$database" 2>/dev/null; then
    printf 'Not a database to adopt: %s\n' "$database" >&2
    return 2
  fi
}

# `t` when the database is a template or the database the service's psql connects to (the maintenance database),
# else `f`; nothing when it does not exist.
adoptable_database_reserved() {
  local database=$1
  require_adoptable_database_name "$database" || return $?
  wait_for_database >/dev/null
  database_psql -Atqc "SELECT datistemplate OR datname = current_database() FROM pg_database WHERE datname = '$database'"
}

adoptable_database_session_count() {
  require_adoptable_database_name "$1" || return $?
  database_session_count "$1"
}

terminate_adoptable_database_sessions() {
  require_adoptable_database_name "$1" || return $?
  terminate_database_sessions "$1"
}

adoptable_database_size() {
  require_adoptable_database_name "$1" || return $?
  any_database_size "$1"
}

# Renames the database to adopt to a managed name of this checkout; its comment stays. PostgreSQL refuses to rename a
# database with open sessions or onto an existing name.
adopt_database_rename() {
  local from=$1 to=$2
  require_adoptable_database_name "$from" || return $?
  require_managed_database_name "$to" || return $?
  rename_database "$from" "$to"
}

# The comment of a trash database: `oasis-trash original=<name>` names the database it was.
trash_database_comment() {
  local database=$1
  require_trash_database_name "$database"
  database_psql -Atqc "SELECT coalesce(shobj_description(oid, 'pg_database'), '') FROM pg_database WHERE datname = '$database'"
}

# The trash databases under both managed prefixes: <name>\t<size in bytes>\t<comment> per line.
# tools/trash.py keeps the entries of this checkout whose comment matches their name.
list_trash_databases() {
  local dev_like=${DEV_PREFIX//_/\\_} test_like=${TEST_PREFIX//_/\\_}
  wait_for_database >/dev/null
  database_psql -AtF $'\t' -qc "SELECT datname, pg_database_size(oid), coalesce(shobj_description(oid, 'pg_database'), '') FROM pg_database WHERE (datname LIKE '$dev_like%' ESCAPE '\\' OR datname LIKE '$test_like%' ESCAPE '\\') AND datname ~ '_trash_[0-9]{8}_[0-9]{6}\$' ORDER BY datname"
}

# Renames a database and sets its comment in one statement list (one transaction): to the
# trash with `oasis-trash original=<name>`, or back from it with no comment. PostgreSQL refuses
# to rename a database with open sessions or onto an existing name.
rename_managed_database() {
  local from=$1 to=$2 comment
  if is_trash_database_name "$to"; then
    require_managed_database_name "$from"
    require_trash_database_name "$to"
    comment="'oasis-trash original=$from'"
  else
    require_trash_database_name "$from"
    require_managed_database_name "$to"
    comment=NULL
  fi
  rename_database "$from" "$to" "COMMENT ON DATABASE \"$to\" IS $comment"
}

# ALTER DATABASE <from> RENAME TO <to>, then the optional statement in the same statement list (one transaction); the
# callers checked both names (rename_managed_database, adopt_database_rename).
rename_database() {
  local from=$1 to=$2 after=${3:-}
  wait_for_database >/dev/null
  database_psql -v ON_ERROR_STOP=1 -qc "ALTER DATABASE \"$from\" RENAME TO \"$to\"${after:+; $after}" >/dev/null
}

# copy-database (v0.24.0 S3): CREATE DATABASE <target> TEMPLATE <source>, the source only read. PostgreSQL refuses it
# while another session is connected to the source or when the target exists; the copy has no database comment.
# <application> (new_copy_application_name) is the application_name of the session that runs it (PGAPPNAME of the
# exec), so pg_stat_activity tells this run's statement from any other (cancel_database_copy). psql's error output
# (VERBOSITY=verbose: with the SQLSTATE) goes to stderr once the statement ends. Returns 4 when PostgreSQL refused it
# because the target exists (SQLSTATE 42P04): something else created it and this statement created nothing. Any other
# failure returns another non-zero status (a 4 of docker or psql becomes 1).
copy_managed_database() {
  local source=$1 target=$2 application=$3 output status=0
  require_managed_database_name "$source" || return $?
  require_working_database_name "$target" || return $?
  require_copy_application_name "$application" || return $?
  wait_for_database >/dev/null || return $?
  output=$(compose exec -T -e "PGAPPNAME=$application" "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    exec psql -U "$ODOO_DB_USER" -d "$POSTGRES_DB" "$@"
  ' sh -v ON_ERROR_STOP=1 -v VERBOSITY=verbose -qc "$(database_copy_statement "$source" "$target")" 2>&1 >/dev/null) ||
    status=$?
  if [[ -n "$output" ]]; then
    printf '%s\n' "$output" >&2
  fi
  if (( status != 0 )) && [[ "$output" == *':  42P04: '* ]]; then
    return 4
  fi
  if (( status == 4 )); then
    return 1
  fi
  return "$status"
}

# A new application_name for copy-database's statement: oasis-copy-<pid of the run>-<8 random hex digits>.
new_copy_application_name() {
  local random
  random=$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n') || return 1
  require_copy_application_name "oasis-copy-$$-$random" || return $?
  printf 'oasis-copy-%s-%s\n' "$$" "$random"
}

# The digits are listed: in a UTF-8 locale a range such as [0-9] may match other characters.
require_copy_application_name() {
  if [[ ! "$1" =~ ^oasis-copy-[0123456789]+-[0123456789abcdef]{8}$ ]]; then
    printf 'Invalid copy application name: %s\n' "$1" >&2
    return 2
  fi
}

# The statement copy_managed_database sends (pg_stat_activity.query holds this exact text while it runs).
database_copy_statement() {
  printf 'CREATE DATABASE "%s" TEMPLATE "%s"' "$2" "$1"
}

# copy-database after copy_managed_database did not succeed (it failed or was interrupted): Ctrl-C (or TERM, HUP)
# stops the docker CLI, not psql in the container, so the statement may still run and commit later. Cancels the active
# backend of this run's statement only: the one whose application_name is <application>, the name copy_managed_database
# gave it (pg_cancel_backend; never this query's own backend, never another run's or tool's statement), and polls
# until none runs, at most OASIS_COPY_CANCEL_TIMEOUT seconds (10; the tests set it). 0 when none runs; 1 when it still
# runs at the end or a query fails: whether the database was created cannot be told yet.
cancel_database_copy() {
  local application=$1 timeout=10 configured running attempt
  require_copy_application_name "$application" || return $?
  configured=$(oasis_variable COPY_CANCEL_TIMEOUT)
  if [[ "$configured" =~ ^[0-9]+$ ]]; then
    timeout=$configured
  fi
  for (( attempt = 0; ; attempt++ )); do
    running=$(database_psql -Atqc "SELECT count(pg_cancel_backend(pid)) FROM pg_stat_activity WHERE application_name = '$application' AND state = 'active' AND pid <> pg_backend_pid()") || return 1
    if [[ "$running" == 0 ]]; then
      return 0
    fi
    if (( attempt >= timeout * 5 )); then
      return 1
    fi
    sleep 0.2
  done
}

# Closes the sessions of the database copy-database just created and drops it, when its filestore could not be
# copied; prints nothing.
drop_copied_database() {
  local database=$1
  require_working_database_name "$database" || return $?
  terminate_managed_database_sessions "$database" || return $?
  compose exec -T "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    exec dropdb -U "$ODOO_DB_USER" "$1"
  ' sh "$database"
}

# Closes a trash database's sessions and drops it (trash empty --confirm); prints nothing.
drop_trash_database() {
  local database=$1
  require_trash_database_name "$database"
  terminate_managed_database_sessions "$database"
  compose exec -T "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    exec dropdb --if-exists -U "$ODOO_DB_USER" "$1"
  ' sh "$database"
}

# Disposable test databases (test-module and verify-module without an explicit or configured
# database): <test_prefix>[<slug>_]<module>_r<6 hex>, at most 56 bytes, new for every run and
# dropped at its end (tools/test_temp.py); `prune-test-databases` drops the ones an interrupted run left behind.
new_disposable_database_name() {
  runtime_state run-name "$(checkout_database_name "$TEST_PREFIX" '')" "$1"
}

require_disposable_database_name() {
  local database=${1:-}
  require_managed_database_name "$database"
  if [[ "$database" != "$TEST_PREFIX"* || ! "$database" =~ _r[0-9a-f]{6}(_update)?$ ]]; then
    printf 'Not a disposable test database: %s\n' "$database" >&2
    return 2
  fi
}

# A disposable database is always new: an existing database of that name is never reused.
require_free_disposable_database() {
  local database=$1
  require_disposable_database_name "$database"
  # Outside the condition, so an unavailable service fails instead of looking free.
  wait_for_database >/dev/null
  if database_exists "$database"; then
    printf 'Disposable test database already exists: %s; it was left as it is.\n' "$database" >&2
    printf 'Run the command again for a new name; %s prune-test-databases --apply drops what interrupted runs left.\n' \
      "$(program_name)" >&2
    return 2
  fi
}

create_disposable_database() {
  local database=$1
  require_disposable_database_name "$database"
  compose exec -T "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    exec createdb -U "$ODOO_DB_USER" "$1"
  ' sh "$database"
}

# Closes the database's sessions and drops it (a missing database is fine); prints nothing.
drop_disposable_database() {
  local database=$1
  require_disposable_database_name "$database"
  terminate_managed_database_sessions "$database"
  compose exec -T "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    exec dropdb --if-exists -U "$ODOO_DB_USER" "$1"
  ' sh "$database"
}

reset_test_database() {
  local database=$1
  require_managed_database_name "$database"
  if [[ "$database" != "$TEST_PREFIX"* ]]; then
    printf 'Refusing to reset database outside the %s namespace: %s\n' "$TEST_PREFIX" "$database" >&2
    return 2
  fi
  wait_for_database >/dev/null
  if database_exists "$database"; then
    local session_count
    session_count=$(managed_database_session_count "$database")
    if (( session_count > 0 )); then
      printf 'Refusing to reset database with %s active session(s): %s\n' "$session_count" "$database" >&2
      printf 'Close those sessions or explicitly drop the database with --terminate.\n' >&2
      return 3
    fi
  fi
  compose exec -T "$DB_SERVICE" sh -c '
    set -eu
    export PGPASSWORD="$ODOO_DB_PASSWORD"
    dropdb --if-exists -U "$ODOO_DB_USER" "$1"
    createdb -U "$ODOO_DB_USER" "$1"
  ' sh "$database"
}

# report_cap <option> <value>: test-module's and update-module's --max-failures and --trace-lines (v0.33.0 S4); exits
# 2 with `<option> takes a number from 0 to 999.` unless tools/test_summary.py cap, which owns the range, accepts it.
report_cap() {
  python3 -I -B "$(dirname "${BASH_SOURCE[0]}")/test_summary.py" cap "$1" "$2" || exit 2
}

# require_compact_caps <compact> <number of cap words>: the caps shape only the compact report.
require_compact_caps() {
  if (( $2 )) && ! "$1"; then
    printf -- '--max-failures and --trace-lines need --compact.\n' >&2
    exit 2
  fi
}
