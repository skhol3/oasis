#!/usr/bin/env bash
# The environment checks (v0.16.0 S5): `doctor --environment [--quick|--full]` runs this file with bash. Its helpers
# sit next to it: $(dirname "$0") is the tools directory. The environment is the user's (v0.22.0 S5): oasis never
# creates it nor chooses its Python, so any Python passes and no lock, uv or package check runs. A WARN line (debugpy)
# goes to stdout and never counts.
set -Eeuo pipefail
source "$(dirname "$0")/common.sh"
mode=${1:---quick}
if (( $# > 1 )) || [[ "$mode" != "--quick" && "$mode" != "--full" ]]; then
  printf 'Usage: %s doctor --environment [--quick|--full]\n' "$(usage_name)" >&2
  exit 2
fi
failures=0
pass() { printf 'PASS %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1" >&2; failures=$((failures + 1)); }
fix() { printf '  fix: %s\n' "$1" >&2; }
# The environment is there with its Python (config.py already refused an existing one without pyvenv.cfg). The
# checks that run that Python are left out without it.
environment=false
again=$(confirm_command doctor --environment)
# The runtime files start needs (require_runtime_paths without the environment's Python, checked below): each
# missing one is a counted FAIL, so the checks never pass without them.
for path in "$ODOO_BIN" "$ODOO_CONFIG" "$COMPOSE_FILE" "$ENV_FILE"; do
  if [[ ! -e "$path" ]]; then
    fail "missing_file=$path"
    fix "run $(confirm_command setup --plan) to see what setup would write, or point the workspace file at it"
  fi
done
if [[ -f "$PROJECT_ENVIRONMENT/pyvenv.cfg" && -x "$PYTHON" ]]; then
  environment=true
  pass "environment=$PROJECT_ENVIRONMENT"
elif [[ ! -e "$PROJECT_ENVIRONMENT" ]]; then
  fail "environment=missing"
  fix "create the environment $PROJECT_ENVIRONMENT with your own tool (uv or pip), then run $again"
else
  fail "environment=incomplete"
  fix "repair the environment $PROJECT_ENVIRONMENT with your own tool (uv or pip): it has no executable bin/python; then run $again"
fi
if "$environment"; then
  python_version=$("$PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null) || true
  if [[ -n "$python_version" ]]; then pass "python_version=$python_version"
  else
    fail "python_version=unavailable"
    fix "repair the environment $PROJECT_ENVIRONMENT with your own tool (uv or pip) so that $PYTHON runs, then run $again"
    environment=false
  fi
fi
if "$environment"; then
  version_errors=$(mktemp)
  odoo_version=$("$PYTHON" "$ODOO_BIN" --version 2>"$version_errors" || true)
  version_error=$(grep -v '^[[:space:]]*$' "$version_errors" | tail -n 1 || true)
  rm -f "$version_errors"
  if [[ "$odoo_version" == *"$ODOO_VERSION"* ]]; then pass "odoo_version=$ODOO_VERSION"
  else
    fail "odoo_version=${odoo_version:-unavailable} expected=$ODOO_VERSION"
    # Why odoo-bin could not tell (v0.22.0 field run): its last error line, often a package the environment lacks.
    if [[ -z "$odoo_version" && -n "$version_error" ]]; then
      fix "$PYTHON $ODOO_BIN --version failed: $version_error; install what it names in the environment with your own tool (uv or pip), then run $again"
    fi
  fi
fi
# The dependencies the environment is missing, by name (v0.22.0 S6, tools/dependencies.py): the environment's Python
# reads Odoo's requirements.txt, the project's requirement files and the external_dependencies of the checkout's
# modules, the latter the way the series' Odoo reads them (tools/odoo_versions.py), compares the names with what is
# installed there and installs nothing. An answer it does not print (an error of that Python) is unchecked.
if "$environment"; then
  versions="$(dirname "$0")/odoo_versions.py"
  eval "manifest_names=($(python3 -I -B "$versions" "$ODOO_VERSION" manifest_names))"
  dependency_args=(--environment "$PROJECT_ENVIRONMENT" --again "$again"
    --odoo-requirements "$ODOO_SOURCE/requirements.txt" --project-requirements "$REQUIREMENTS_DIR")
  for name in "${manifest_names[@]}"; do dependency_args+=(--manifest-name "$name"); done
  if [[ "$(python3 -I -B "$versions" "$ODOO_VERSION" manifest_python_markers)" == true ]]; then
    dependency_args+=(--manifest-markers)
  fi
  while IFS= read -r root; do
    if [[ -n "$root" ]]; then dependency_args+=(--addons "$root"); fi
  done <<< "$ADDON_ROOTS"
  answered=0
  dependencies=$("$PYTHON" -I -B "$(dirname "$0")/dependencies.py" "${dependency_args[@]}" 2>/dev/null) || answered=$?
  if [[ "$answered" == 0 && "$dependencies" == "PASS dependencies" ]]; then
    printf '%s\n' "$dependencies"
  elif [[ "$answered" == 1 && "${dependencies%%$'\n'*}" =~ ^FAIL\ missing_dependencies=[1-9][0-9]*$
          && "$dependencies" == *$'\n'* ]]; then
    printf '%s\n' "$dependencies" >&2
    failures=$((failures + 1))
  else
    fail "dependencies=unchecked"
    fix "repair the environment $PROJECT_ENVIRONMENT with your own tool (uv or pip) so that $PYTHON runs tools/dependencies.py, then run $again"
  fi
else
  printf 'SKIP dependencies=no_environment\n'
fi
# debugpy (v0.23.0 S1): optional, only start --debug runs Odoo under it, so a missing one is a WARN that never counts,
# with how to install it into the environment (oasis installs nothing). Left out without a usable environment.
if "$environment"; then
  if debugpy=$(debugpy_version); then pass "debugpy=$debugpy"
  else
    printf 'WARN debugpy=missing\n'
    printf '  fix: optional, only %s start --debug needs it: install debugpy into %s with your own tool, for example %s\n' \
      "$(program_name)" "$PROJECT_ENVIRONMENT" "$(debugpy_install_command)"
  fi
fi
if compose config -q >/dev/null 2>&1; then pass "compose_config=valid"
else fail "compose_config=invalid"
fi
# An account variable Odoo would get from the env file, written with compose interpolation or a double-quoted
# escape, which oasis does not read (tools/db_account.py unsupported): a FAIL naming the file and the variable,
# never its value; the connection is then not tried with another credential.
account_helper="$(dirname "$0")/db_account.py"
unsupported=$(python3 -I -B "$account_helper" unsupported "$ODOO_CONFIG" "$ENV_FILE" 2>/dev/null) || true
if [[ -n "$unsupported" ]]; then
  printf '%s\n' "$unsupported" >&2
  failures=$((failures + 1))
fi
if [[ "$mode" == "--full" ]]; then
  running=false
  if compose ps --status running --services | grep -qx "$DB_SERVICE"; then
    running=true
    pass "postgres_service=running"
  else
    fail "postgres_service=not_running"
    # The oasis command that starts it, which names no env file (v0.16.0 S6).
    fix "$(confirm_command start-postgres)"
  fi
  if "$running" && "$environment" && [[ -z "$unsupported" ]]; then
    # Odoo's own account over the connection odoo.conf names, with the environment's Python and
    # psycopg2 (tools/db_account.py probe): one word, never a value or the server's message. A word
    # the probe does not print (an error of the environment's Python) is reported as unchecked.
    connection=$("$PYTHON" -I -B "$account_helper" probe "$ODOO_CONFIG" "$ENV_FILE" 2>/dev/null || true)
    case "$connection" in
      ready|authentication_failed|not_running|no_driver|failed) ;;
      *) connection=unchecked ;;
    esac
    if [[ "$connection" == ready ]]; then pass "postgres_connection=ready"
    else
      fail "postgres_connection=$connection"
      if [[ "$connection" == authentication_failed ]]; then
        fix "$(python3 -I -B "$account_helper" fix "$ODOO_CONFIG" "$ENV_FILE" "$COMPOSE_FILE" \
          "$(program_name)" "$PROJECT_ROOT")"
      fi
    fi
  fi
else
  printf 'SKIP postgres_connection=use_--full\n'
fi
printf 'environment_mode=%s\n' "${mode#--}"
printf 'environment_failures=%s\n' "$failures"
exit "$((failures > 0))"
