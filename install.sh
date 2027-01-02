#!/usr/bin/env bash
# Install the committed oasis bundle and its skills.
#
# Copies the files of HEAD (never uncommitted edits): the bundle (entry point, tools/, docs/, pi/ ...) into the
# target and each odoo-* skill as a directory beside it (v0.33.0 S2), with --claude also into the Claude Code skills
# directory (S3). Builds the program of `oasis tui` when Go is present. Leaves out repository-only files, rewrites the
# links that cross between the bundle and the skills, records the installed commit and skills and keeps what it replaces
# as a backup outside any skill discovery directory.
set -euo pipefail

usage() {
  echo 'usage: install.sh [--target /absolute/path] [--claude]' >&2
  echo 'default target: $HOME/.agents/skills/oasis; the odoo-* skills install beside the target' >&2
  echo 'the default target also links $HOME/.local/bin/oasis to its oasis entry point' >&2
  echo '--claude also copies the skills to $HOME/.claude/skills (or $OASIS_CLAUDE_SKILLS_DIR)' >&2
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

# Whether a path overlaps the repository (one inside the other).
overlaps_repo() {
  case "$1/" in "$repo"/*) return 0 ;; esac
  case "$repo/" in "$1"/*) return 0 ;; esac
  return 1
}

# A backup path not taken yet: <state>/backups/<name>-<stamp>, then -2, -3 ... (installs within one second).
# <state> is the state directory of the default target, or the one beside another target (below).
free_backup() {
  local base="$state/backups/$1-$stamp" path n=1
  path=$base
  while [[ -e $path || -L $path ]]; do
    n=$((n + 1))
    path="$base-$n"
  done
  printf '%s\n' "$path"
}

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
default_target="$HOME/.agents/skills/oasis"
target=$default_target
explicit_target=
claude=
# v0.22.1 S2: the default target puts `oasis` on the PATH through this link (never another target: tests and trial
# installs use scratch targets and leave the user's ~/.local/bin alone).
link_dir="$HOME/.local/bin"
state=${OASIS_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/oasis}
# The plans (odd/), the designs, the test suites and the CI workflow (.github) stay in the repository: nothing installed
# reads them.
repo_only=(AGENTS.md .gitignore install.sh odd design tests pi/tests .github)

while (($#)); do
  case $1 in
    --target)
      (($# >= 2)) || { usage; exit 2; }
      target=$2
      explicit_target=1
      shift 2
      ;;
    --claude)
      claude=1
      shift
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
overlaps_repo "$target" && die "target overlaps the repository: $target"
# v0.33.0 S3: the Claude Code skills directory, only with --claude (OASIS_CLAUDE_SKILLS_DIR points it elsewhere).
claude_dir=
if [[ -n $claude ]]; then
  claude_dir=${OASIS_CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}
  [[ $claude_dir == /* ]] || die "the Claude Code skills directory must be an absolute path: $claude_dir"
  claude_dir=$(physical "${claude_dir%/}")
  [[ $claude_dir != "$parent" ]] ||
    die "the Claude Code skills directory is the skills directory of the target: $claude_dir"
  ! overlaps_repo "$claude_dir" || die "the Claude Code skills directory overlaps the repository: $claude_dir"
fi

git -C "$repo" rev-parse --verify -q HEAD >/dev/null || die 'repository has no commit to install'
commit=$(git -C "$repo" rev-parse HEAD)
# v0.33.0 S2: the skills are the top-level odoo-* directories of HEAD that have a SKILL.md.
skills=()
while IFS= read -r name; do
  if [[ $name == odoo-* ]] && git -C "$repo" cat-file -e "$commit:$name/SKILL.md" 2>/dev/null; then
    skills+=("$name")
  fi
done < <(git -C "$repo" ls-tree --name-only "$commit")
for name in ${skills[@]+"${skills[@]}"}; do
  ! overlaps_repo "$parent/$name" || die "skill directory overlaps the repository: $parent/$name"
done
if [[ -n $create_parent ]]; then
  mkdir -p "$create_parent" || die "could not create the target parent: $create_parent"
fi
default_parent=$(cd "$(dirname "$default_target")" 2>/dev/null && pwd -P) || default_parent=
link_oasis=
[[ -n $default_parent && $target == "$default_parent/$(basename "$default_target")" ]] && link_oasis=1
# v0.34.0 S4: another target keeps its staging and backups beside its skills directory, in <its parent>/.oasis-state
# (outside the skills directory, a discovery directory, and out of $HOME and $XDG_STATE_HOME unless the target is
# there), so a scratch install leaves nothing in the user's state; OASIS_STATE_DIR still names them.
if [[ -z $link_oasis && -z ${OASIS_STATE_DIR:-} ]]; then
  state="$(dirname "$parent")/.oasis-state"
fi
if [[ -n $(git -C "$repo" status --porcelain) ]]; then
  echo 'install.sh: warning: uncommitted changes are not installed' >&2
fi

stamp=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$state/staging" "$state/backups"
staging=$(mktemp -d "$state/staging/$stamp-XXXXXX")
trap 'rm -rf "$staging"' EXIT
tree="$staging/bundle"
mkdir "$tree" "$staging/skills" "$staging/claude"

git -C "$repo" archive --format=tar "$commit" | tar -xf - -C "$tree"
for name in "${repo_only[@]}"; do
  rm -rf "${tree:?}/$name"
done
# v0.38.0 S8: `oasis tui` is a Go program, built from the staged sources when Go is present; only the program is
# installed in tui/. Without it the install goes on, and the reason is a warning. GOTOOLCHAIN=local: a Go that is too
# old fails instead of downloading another one.
if [[ -f $tree/tui/go.mod ]]; then
  program="$staging/oasis-tui"
  reason=
  if ! command -v go >/dev/null; then
    reason='Go is not installed'
  elif (cd "$tree/tui" && CGO_ENABLED=0 GOTOOLCHAIN=local go build -o "$program" .) >"$staging/go.log" 2>&1; then
    [[ -f $program && -x $program ]] || reason='go build: it left no program'
  else
    reason="go build: exit code $?"
    while IFS= read -r line; do
      case $line in
        ''|'#'*|'go: downloading '*) ;;
        *) reason="go build: $line"; break ;;
      esac
    done <"$staging/go.log"
  fi
  rm -rf "$tree/tui"
  if [[ -z $reason ]]; then
    mkdir "$tree/tui"
    mv "$program" "$tree/tui/oasis-tui"
  else
    echo "install.sh: warning: oasis tui is not built ($reason); every other command works without it" >&2
  fi
fi
# The installed version is the committed package.json version (SemVer).
version=$(python3 -I -B - "$tree/package.json" <<'PY'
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

# v0.33.0 S2-S3: the skills leave the bundle for directories beside the target (and, with --claude, copies in the
# Claude Code skills directory). Every relative Markdown link that resolves in the repository is rewritten to reach
# the same file in the installed layout: between skills it stays as written (siblings), from a skill to the bundle it
# goes through the target's name (../oasis/docs/...), from the bundle to a skill one level up (../../odoo-*/... from
# docs/); from a Claude Code copy to the bundle it is the target's absolute path. Links to repository-only or missing
# files are left as written.
python3 -I -B - "$staging" "$target" "$claude_dir" ${skills[@]+"${skills[@]}"} <<'PY' || die 'could not lay out the skills'
import os, re, shutil, sys
staging, target, claude_dir, *skills = sys.argv[1:]
tree = os.path.join(staging, 'bundle')
parent = os.path.dirname(target)
names = set(skills)
LINK = re.compile(r'(\]\()([^)\s]+)(\))')
SCHEME = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*:')
for name in skills:
    os.rename(os.path.join(tree, name), os.path.join(staging, 'skills', name))
    if claude_dir:
        shutil.copytree(os.path.join(staging, 'skills', name), os.path.join(staging, 'claude', name), symlinks=True)


def in_skill(path):
    return path.split('/')[0] in names


def staged(path):
    """Where a repository path is staged now."""
    return os.path.join(staging, 'skills', path) if in_skill(path) else os.path.join(tree, path)


def installed(path, skills_root):
    return os.path.join(skills_root, path) if in_skill(path) else os.path.join(target, path)


def rewrite(source, text, skills_root, absolute_bundle):
    here = os.path.dirname(source) or '.'

    def link(match):
        written = match.group(2)
        if SCHEME.match(written) or written.startswith(('#', '/', '<')):
            return match.group(0)
        name, mark, fragment = written.partition('#')
        if not name:
            return match.group(0)
        resolved = os.path.normpath(os.path.join(here, name))
        if resolved == '..' or resolved.startswith('../') or not os.path.lexists(staged(resolved)):
            return match.group(0)
        destination = installed(resolved, skills_root)
        if absolute_bundle and not in_skill(resolved):
            new = destination
        else:
            new = os.path.relpath(destination, installed(here, skills_root))
        if name.endswith('/') and not new.endswith('/'):
            new += '/'
        return match.group(1) + new + mark + fragment + match.group(3)

    return LINK.sub(link, text)


def rewrite_tree(root, prefix, skills_root, absolute_bundle):
    for directory, _, files in os.walk(root):
        for file in files:
            path = os.path.join(directory, file)
            if not file.endswith('.md') or os.path.islink(path):
                continue
            source = os.path.normpath(os.path.join(prefix, os.path.relpath(path, root)))
            with open(path, encoding='utf-8') as handle:
                text = handle.read()
            new = rewrite(source, text, skills_root, absolute_bundle)
            if new != text:
                with open(path, 'w', encoding='utf-8') as handle:
                    handle.write(new)


rewrite_tree(tree, '', parent, False)
for name in skills:
    rewrite_tree(os.path.join(staging, 'skills', name), name, parent, False)
    if claude_dir:
        rewrite_tree(os.path.join(staging, 'claude', name), name, claude_dir, True)
PY

# The skill names the previous install recorded (odoo-* names only, never a path), in the target and in its Claude
# Code record: those no longer shipped are moved out (a directory with a shipped skill's name is replaced, recorded or
# not; any other directory oasis did not record is never touched).
skill_name='^odoo-[A-Za-z0-9_-]+$'
previous=()
previous_claude=()
previous_claude_dir=
claude_record=null
if [[ -f $target/.oasis-install.json && ! -L $target/.oasis-install.json ]]; then
  while IFS=$'\t' read -r kind value; do
    case $kind in
      skill) previous+=("$value") ;;
      claude-dir) previous_claude_dir=$value ;;
      claude-skill) previous_claude+=("$value") ;;
      claude-record) claude_record=$value ;;
    esac
  done < <(python3 -I -B - "$target/.oasis-install.json" "$skill_name" <<'PY'
import json, re, sys
try:
    with open(sys.argv[1], encoding='utf-8') as handle:
        record = json.load(handle)
except (OSError, ValueError):
    sys.exit(0)
pattern = re.compile(sys.argv[2])


def valid(values):
    return [v for v in values if isinstance(v, str) and pattern.match(v)] if isinstance(values, list) else []


if isinstance(record, dict):
    for skill in valid(record.get('skills')):
        print(f'skill\t{skill}')
    claude = record.get('claude')
    if isinstance(claude, dict) and isinstance(claude.get('dir'), str) and claude['dir'].startswith('/') \
            and '\t' not in claude['dir'] and '\n' not in claude['dir']:
        print(f'claude-dir\t{claude["dir"]}')
        for skill in valid(claude.get('skills')):
            print(f'claude-skill\t{skill}')
        print('claude-record\t' + json.dumps({'dir': claude['dir'], 'skills': valid(claude.get('skills'))}))
PY
)
fi
# Without --claude the previous Claude Code record is carried over: those copies are still oasis's.
if [[ -n $claude_dir ]]; then
  claude_record=$(python3 -I -B -c 'import json, sys; print(json.dumps({"dir": sys.argv[1], "skills": sys.argv[2:]}))' \
    "$claude_dir" ${skills[@]+"${skills[@]}"})
fi
python3 -I -B - "$tree/.oasis-install.json" "$commit" "$version" "$stamp" "$repo" "$claude_record" \
  ${skills[@]+"${skills[@]}"} <<'PY'
import json, sys
path, commit, version, stamp, source, claude, *skills = sys.argv[1:]
record = {'commit': commit, 'version': version, 'installed_at': stamp, 'source': source, 'skills': skills}
claude = json.loads(claude)
if claude is not None:
    record['claude'] = claude
with open(path, 'w', encoding='utf-8') as handle:
    json.dump(record, handle)
    handle.write('\n')
PY

# v0.33.0 T2b: from here every move is journaled; when one fails the journal is undone in reverse (the new files go
# back to the staging directory, the previous ones out of the backups), so the install is either the new one, whole,
# or the previous one. The output is kept until it has succeeded.
journal_from=()
journal_to=()
made_dirs=()
out=()
failure=
kept=
kept_name=

move() {
  mv "$1" "$2" || return 1
  journal_from+=("$1")
  journal_to+=("$2")
}

# Move <root>/<name> into the current backup directory ($kept, named after $kept_name, created on first use).
set_aside() {
  local root=$1 name=$2
  if [[ -z $kept ]]; then
    kept=$(free_backup "$kept_name")
    mkdir -p "$kept" || { failure="could not create the backup directory $kept"; return 1; }
    made_dirs+=("$kept")
  fi
  move "$root/$name" "$kept/$name" || { failure="could not move $root/$name to $kept/$name"; return 1; }
}

shipped() {
  local other
  for other in ${skills[@]+"${skills[@]}"}; do [[ $other != "$1" ]] || return 0; done
  return 1
}

# Install the staged skills into a root: <root> <staged dir> <backup name> <label> <previously recorded names...>.
# The recorded ones no longer shipped and the ones replaced are moved into one backup directory of the state.
install_skills() {
  local root=$1 from=$2 label=$4 name
  kept=
  kept_name=$3
  shift 4
  for name in "$@"; do
    ! shipped "$name" && [[ -e $root/$name || -L $root/$name ]] || continue
    set_aside "$root" "$name" || return 1
    out+=("skill no longer shipped: $root/$name moved to $kept/$name")
  done
  for name in ${skills[@]+"${skills[@]}"}; do
    if [[ -e $root/$name || -L $root/$name ]]; then
      set_aside "$root" "$name" || return 1
    fi
    move "$from/$name" "$root/$name" || { failure="could not install the skill $root/$name"; return 1; }
  done
  out+=("$label $root: ${skills[*]+${skills[*]}}")
  [[ -z $kept ]] || out+=("previous skills kept in $kept")
}

# --claude with another directory than the recorded one: the copies recorded there are oasis's, moved to the backups.
retire_claude_copies() {
  local root=$previous_claude_dir name
  kept=
  kept_name="$(basename "$target")-claude-skills"
  for name in ${previous_claude[@]+"${previous_claude[@]}"}; do
    [[ -e $root/$name || -L $root/$name ]] || continue
    set_aside "$root" "$name" || return 1
    out+=("Claude Code skills directory changed: $root/$name moved to $kept/$name")
  done
}

install_all() {
  if [[ -e $target || -L $target ]]; then
    backup=$(free_backup "$(basename "$target")")
    move "$target" "$backup" || { failure="could not move $target to $backup"; return 1; }
  fi
  move "$tree" "$target" || { failure="could not install into $target"; return 1; }
  out+=("oasis $version (${commit:0:12}) installed in $target")
  [[ -z $backup ]] || out+=("previous install kept in $backup")
  if ((${#skills[@]})); then
    install_skills "$parent" "$staging/skills" "$(basename "$target")-skills" 'skills installed in' \
      ${previous[@]+"${previous[@]}"} || return 1
  fi
  [[ -n $claude_dir ]] || return 0
  if [[ -n $previous_claude_dir && $previous_claude_dir != "$claude_dir" && $previous_claude_dir != "$parent" ]] &&
      ! overlaps_repo "$previous_claude_dir"; then
    retire_claude_copies || return 1
  fi
  ((${#skills[@]})) || return 0
  if [[ ! -d $claude_dir ]]; then
    mkdir -p "$claude_dir" || { failure="could not create the Claude Code skills directory: $claude_dir"; return 1; }
    made_dirs+=("$claude_dir")
  fi
  local stale=()
  [[ $previous_claude_dir != "$claude_dir" ]] || stale=(${previous_claude[@]+"${previous_claude[@]}"})
  install_skills "$claude_dir" "$staging/claude" "$(basename "$target")-claude-skills" 'skills copied to' \
    ${stale[@]+"${stale[@]}"} || return 1
}

# Undo the journal in reverse and exit, naming the previous paths put back.
rollback() {
  local i restored=() missed= path message
  for ((i = ${#journal_to[@]} - 1; i >= 0; i--)); do
    if mv "${journal_to[i]}" "${journal_from[i]}"; then
      [[ ${journal_from[i]} == "$staging"/* ]] || restored=("${journal_from[i]}" ${restored[@]+"${restored[@]}"})
    else
      missed+=" ${journal_from[i]} (in ${journal_to[i]})"
    fi
  done
  for path in ${made_dirs[@]+"${made_dirs[@]}"}; do rmdir "$path" 2>/dev/null || true; done
  if ((${#restored[@]})); then
    message="previous install restored: ${restored[*]+${restored[*]}}"
  else
    message='nothing to restore: the new install is taken back'
  fi
  [[ -z $missed ]] || message+="; could not restore:$missed"
  die "${failure:-the install failed}; $message"
}

backup=
install_all || rollback
printf '%s\n' ${out[@]+"${out[@]}"}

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
