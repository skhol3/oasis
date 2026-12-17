#!/usr/bin/env bash
# Install the committed oasis bundle as the agent skill directory.
#
# Copies the files of HEAD (never uncommitted edits) into the target, removes
# repository-only files, records the installed commit and keeps the previous
# install as a backup outside any skill discovery directory.
set -euo pipefail

usage() {
  echo 'usage: install.sh [--target /absolute/path]' >&2
  echo 'default target: $HOME/.agents/skills/oasis' >&2
  echo 'the default target also links $HOME/.local/bin/oasis to its oasis entry point' >&2
}

die() {
  echo "install.sh: $*" >&2
  exit 1
}

# The physical path of a directory that may not exist yet: its deepest existing ancestor resolved, the rest appended.
physical() {
  local path=$1 rest=
  while [[ ! -d $path ]]; do
    rest="/$(basename "$path")$rest"
    path=$(dirname "$path")
  done
  path=$(cd "$path" && pwd -P)
  printf '%s%s\n' "${path%/}" "$rest"
}

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
default_target="$HOME/.agents/skills/oasis"
target=$default_target
explicit_target=
# v0.22.1 S2: the default target puts `oasis` on the PATH through this link (never another target: tests and trial
# installs use scratch targets and leave the user's ~/.local/bin alone).
link_dir="$HOME/.local/bin"
state=${OASIS_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/oasis}
# The plans (odd/), the test suites and the CI workflow (.github) stay in the repository: nothing installed reads them.
repo_only=(AGENTS.md .gitignore install.sh odd tests pi/tests .github)

while (($#)); do
  case $1 in
    --target)
      (($# >= 2)) || { usage; exit 2; }
      target=$2
      explicit_target=1
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      usage
      exit 2
      ;;
  esac
done

[[ $target == /* ]] || die 'target must be an absolute path'
target=${target%/}
parent=$(dirname "$target")
# v0.22.2 S4: on a new machine the default target's parent (~/.agents/skills) is created, once every check below has
# passed (a refused install leaves nothing); --target keeps requiring its parent, so a mistyped path is refused rather
# than created.
create_parent=
if [[ ! -d $parent ]]; then
  [[ -z $explicit_target ]] || die "target parent does not exist: $parent"
  create_parent=$parent
fi
parent=$(physical "$parent")
target="$parent/$(basename "$target")"
case "$target/" in
  "$repo"/*) die "target overlaps the repository: $target" ;;
esac
case "$repo/" in
  "$target"/*) die "target overlaps the repository: $target" ;;
esac

git -C "$repo" rev-parse --verify -q HEAD >/dev/null || die 'repository has no commit to install'
commit=$(git -C "$repo" rev-parse HEAD)
if [[ -n $create_parent ]]; then
  mkdir -p "$create_parent" || die "could not create the target parent: $create_parent"
fi
default_parent=$(cd "$(dirname "$default_target")" 2>/dev/null && pwd -P) || default_parent=
link_oasis=
[[ -n $default_parent && $target == "$default_parent/$(basename "$default_target")" ]] && link_oasis=1
if [[ -n $(git -C "$repo" status --porcelain) ]]; then
  echo 'install.sh: warning: uncommitted changes are not installed' >&2
fi

stamp=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$state/staging" "$state/backups"
staging=$(mktemp -d "$state/staging/$stamp-XXXXXX")
trap 'rm -rf "$staging"' EXIT

git -C "$repo" archive --format=tar "$commit" | tar -xf - -C "$staging"
for name in "${repo_only[@]}"; do
  rm -rf "${staging:?}/$name"
done
# The installed version is the committed package.json version (SemVer).
version=$(python3 -I -B - "$staging/package.json" <<'PY'
import json, re, sys
try:
    version = json.load(open(sys.argv[1], encoding='utf-8'))['version']
except (OSError, ValueError, KeyError):
    sys.exit(1)
if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?', version):
    sys.exit(1)
print(version)
PY
) || die 'package.json has no valid SemVer version'
python3 -I -B - "$staging/.oasis-install.json" "$commit" "$version" "$stamp" "$repo" <<'PY'
import json, sys
path, commit, version, stamp, source = sys.argv[1:]
with open(path, 'w', encoding='utf-8') as handle:
    json.dump({'commit': commit, 'version': version, 'installed_at': stamp, 'source': source}, handle)
    handle.write('\n')
PY

backup=
if [[ -e $target || -L $target ]]; then
  backup="$state/backups/$(basename "$target")-$stamp"
  mv "$target" "$backup"
fi
if ! mv "$staging" "$target"; then
  [[ -n $backup ]] && mv "$backup" "$target"
  die "could not install into $target; previous install restored"
fi
trap - EXIT

echo "oasis $version (${commit:0:12}) installed in $target"
[[ -z $backup ]] || echo "previous install kept in $backup"

# The link is created only where nothing is (a link already pointing at the entry point is left); anything else
# there is the user's and is left, named in a warning. The install above has succeeded whatever happens here.
entry="$target/oasis"
if [[ -n $link_oasis && -f $entry ]]; then
  link="$link_dir/oasis"
  if [[ -L $link && $link -ef $entry ]]; then
    :
  elif [[ -e $link || -L $link ]]; then
    echo "install.sh: warning: $link exists and is not a link to $entry: left as it is; run $entry, or replace it: ln -sfn $entry $link" >&2
  elif mkdir -p "$link_dir" 2>/dev/null && ln -s "$entry" "$link" 2>/dev/null; then
    echo "linked $link -> $entry"
  else
    echo "install.sh: warning: could not create the link $link -> $entry; run $entry" >&2
  fi
  case ":$PATH:" in
    *":$link_dir:"*|*":$link_dir/:"*) ;;
    *) echo "install.sh: warning: $link_dir is not on PATH: add it to your shell profile (for example ~/.bashrc): export PATH=\"\$HOME/.local/bin:\$PATH\", or run $entry" >&2 ;;
  esac
fi
