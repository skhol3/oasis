# Setting up a new workspace

From a clone of the project's repository to a passing `oasis doctor` and a development database:
`oasis setup` writes the configuration with a generated database account, and you start the service.
No directory layout is required: setup asks every path, recommending one layout, and by default
everything stays in the clone. The project is the fictional `acme`; replace its names, paths and module
with your own. The reference of every option of `setup` is [Setting up a checkout with oasis setup](setup.md),
the reference of every key is [Workspace file](workspace-file.md).

- [Before you start](#before-you-start): the tools and the Odoo source.
- [Quick path](#quick-path): from the clone to a development database.
- [What setup writes](#what-setup-writes): the files in the clone.
- [Where things go](#where-things-go): two settings files, worktrees, the environment.
- [The example tree](#the-example-tree): one possible layout, a folder per Odoo series.
- [By hand](#by-hand): what setup does for you, step by step.
- [Paths](#paths) and [Environments](#environments): the rules for the values.
- [Adding a worktree](#adding-a-worktree): a second checkout with its own databases.

The workspace file is [workspace_version 3](workspace-file.md#one-section-per-series-workspace_version-3)
(v0.22.0): one `[series."<x.y>"]` section per Odoo series with every path of that series, its Odoo source
included. A `workspace_version` 1 or 2 file of an earlier release is refused by every command, setup included:
oasis setup of oasis v0.36.0 converts it ([workspace_version 1 and 2](setup.md#workspace_version-1-and-2)).

## Before you start

| You need | Why |
| --- | --- |
| The `oasis` CLI, from [Install or update](install.md) | `~/.agents/skills/oasis/oasis` below |
| git 2.31 or newer, Docker with its compose plugin, [uv](https://docs.astral.sh/uv/) or pip | `doctor` checks git and Docker; you create the Python environment with uv or pip (oasis never creates one) |
| The Odoo 19.0 source, and Enterprise if the project uses it | `setup` asks where they are and writes them in the section |

Get the source into any folder; projects of the same series may share it. Enterprise needs access to Odoo's
private repository.

```bash
git clone --branch 19.0 --depth 1 https://github.com/odoo/odoo.git ~/odoo/19.0/source/odoo
git clone --branch 19.0 --depth 1 https://github.com/odoo/enterprise.git ~/odoo/19.0/source/enterprise
```

## Quick path

You or an agent run these: every step is Tier A in the [agent contract](agent-contract.md), so
an agent runs `setup --apply` alone (it creates only what is missing). Inside the clone no
`--project` is needed: the checkout is the git top level of the current directory.

1. Clone the repository (any folder).

   ```bash
   git clone <your repository> ~/src/acme
   cd ~/src/acme
   ```

2. Read the plan; nothing changes.

   ```bash
   ~/.agents/skills/oasis/oasis setup
   ```

   It infers the series from the module manifests (`19.0.1.0.0` gives `19.0`) and asks what it cannot
   infer: where the Odoo source is and whether Enterprise is used (`--community <dir>` and
   `--enterprise <dir>` or `--no-enterprise`), every path of the section (`config`, `env_file`,
   `compose`, `addons_paths`, `logs`, `data_dir`: `--answer <key>=<path>`), and which Python environment
   the series uses: a path, an existing environment or where you will create one (`--environment <path>`).
   Each path and the environment recommend their place in the layout (`.oasis/config/19.0/odoo.conf` in the
   clone); on a terminal Enter takes it, and without one the recommended answer is written (since v0.25.0; the
   plan shows it and `--answer <key>=<path>` or `--environment <path>` changes it). The sources have no answer
   setup takes alone: without a terminal they stay [open questions](setup.md#questions-and-answers), so an agent
   relays them to you. Each piece is one `create <path>` or `kept <path>` line.
   Abridged, with the recommended answers:

   ```text
   checkout: /home/you/src/acme (main)
   series: 19.0 (from the module manifests)
   community: /home/you/odoo/19.0/source/odoo (answered)
   enterprise: none (answered)
   workspace: /home/you/src/acme (new)
   create /home/you/src/acme/oasis-workspace.toml (mode 0600):
   exclude /oasis-workspace.toml and /.oasis/ in /home/you/src/acme/.git/info/exclude (this clone only; .gitignore unchanged)
   create /home/you/src/acme/.oasis/config/19.0/odoo.conf (mode 0600): path-free; db_port 5432; db_user and db_password empty
   create /home/you/src/acme/.oasis/config/19.0/.env (mode 0600): ODOO_DB_USER oasis_acme and a generated ODOO_DB_PASSWORD, unless /home/you/src/acme/.oasis/config/19.0/.env is created first with ODOO_DB_USER and ODOO_DB_PASSWORD set (setup then keeps them)
   not created: the environment /home/you/src/acme/.oasis/venv/19.0 (setup never creates one): create it with your own tool (uv or pip), then run oasis --project /home/you/src/acme doctor
   dry run: nothing changed; run with --apply to set up
   ```

3. Apply it.

   ```bash
   ~/.agents/skills/oasis/oasis setup --apply
   ```

   On a terminal it asks the same questions again; without one, pass the answers to the open questions
   the plan listed (for example `--community /home/you/odoo/19.0/source/odoo --no-enterprise`), or
   `--apply` refuses with each open question and changes nothing.

   It creates only the `create` pieces (an existing file is never replaced), checks that the
   checkout loads its configuration and prints the next steps with your paths: steps 4 to 6 below,
   after creating the Python environment with your own tool (uv or pip) when it does not exist
   (setup never creates one). The database account is in the environment file, which the service and
   Odoo both read: set `ODOO_DB_USER` and `ODOO_DB_PASSWORD` there before `--apply` to choose it, or else setup
   generates it (see [The database account](setup.md#the-database-account)). No step needs a password read,
   copied or typed, and none is printed. Never commit that file.

4. Start the database service. `start-postgres` runs `docker compose up -d --wait` of the
   service with the compose file and the environment file of the configuration, as every database
   command does, prints one line and names no environment file (an agent harness may refuse a
   command that names one).

   ```bash
   ~/.agents/skills/oasis/oasis start-postgres
   ```

5. Run `doctor` until it prints `doctor_failures=0`. Each `FAIL` line is followed by a `fix:`
   line with the command or action that fixes it, and `PASS odoo_source_from=workspace:<file>`
   shows where a value came from (see [The doctor report](checking-environment.md#the-doctor-report)).
   `doctor --environment` says which dependencies the environment is missing, by name.

   ```bash
   ~/.agents/skills/oasis/oasis doctor
   ~/.agents/skills/oasis/oasis doctor --environment
   ```

6. Create a development database. It needs a `[development]` table with an
   `administrator_login` in `oasis-workspace.toml`: a new workspace gets one from setup (the
   question `development`, recommended `add`: `administrator_login = 'admin'`; `--answer
   development=none` leaves it out, and the next steps then name the two lines to add; see
   [the example tree](#the-example-tree) and [Development database](dev-database.md)), and the
   name must start with the `dev_prefix` (`acme_dev_`, from the checkout's name or
   `setup --name`). The administrator keeps Odoo's default password, `admin`, or
   `ODOO_ADMIN_PASSWORD` of `.oasis/config/19.0/.env` when you set one there; it is never asked. No
   password file is written and no password is printed: the output says what each account uses.

   `create-database --plan`, the one command that creates a database, asks only the name after
   `acme_dev_` (or `acme_test_`) and dev, test or both (and the module when the checkout has several),
   applies the recommended module, demo data (no), language (`en_US`) and country (none) unless answered,
   then prints the command of each database ([The plan of a new database](dev-database.md#the-plan-of-a-new-database)).

   ```bash
   ~/.agents/skills/oasis/oasis create-database --plan
   ~/.agents/skills/oasis/oasis create-database acme_sale acme_dev_manual
   ~/.agents/skills/oasis/oasis doctor --environment --full
   ```

Next, run a module's tests on a disposable database ([Tests and test databases](testing.md)):

```bash
~/.agents/skills/oasis/oasis test-module --compact acme_sale
```

## What setup writes

Without an existing workspace file, and with the recommended answers, the workspace is the clone itself.
Both entries are added to the clone's `.git/info/exclude`, so `git status` stays clean and the tracked
`.gitignore` is not touched.

```text
~/src/acme/                        the clone (main checkout)
├── oasis-workspace.toml           workspace file: every checkout of acme reads it
├── .oasis/
│   ├── config/19.0/
│   │   ├── .env               the generated database account: ODOO_DB_USER, ODOO_DB_PASSWORD (0600)
│   │   ├── odoo.conf              path-free and password-free: db_user and db_password empty (0600)
│   │   └── compose.yml            PostgreSQL 17 on 127.0.0.1, the port odoo.conf connects to
│   ├── data/19.0/                 Odoo data directory (filestores)
│   ├── logs/19.0/                 compact runs: main/, then one folder per worktree slug
│   └── venv/19.0/                 the Python environment, which you create
└── acme_sale/                     a module of the project
```

Run `setup` again at any time: it prints `kept` for what exists and creates only what is missing
(`nothing to set up` when nothing is). Every piece and its contents are in
[What it creates and what it keeps](setup.md#what-it-creates-and-what-it-keeps). In a checkout of
another Odoo series (a 15.0 branch of a 19.0 project), it adds that series' section to the same
workspace file instead, every path asked again: see [Another Odoo series](setup.md#another-odoo-series).

## Where things go

Each value lives in one place, and `doctor` names where each layered value came from.

| Level | File | Holds | Where |
| --- | --- | --- | --- |
| Project | `oasis-workspace.toml` ([workspace file](workspace-file.md)) | One section per series: its Odoo source, environment, `odoo.conf`, environment file, compose file, addons paths, database prefixes, logs and data; `[development]`; `agent_destructive` | The clone's root by default; `setup --workspace <dir>` for any directory at or above the clone; an existing file above the clone is adopted |
| Checkout | `oasis-checkout.toml`, optional ([checkout file](workspace-file.md#checkout-file-and-named-environments)) | `odoo_version` (the checkout's series), `checkout_slug` and the chosen named `environment` | The checkout's root |

- Worktrees: a checkout reads the nearest `oasis-workspace.toml` at or above it; a linked worktree
  with none above it reads its main checkout's, found through git, so it can live in any folder.
  Its slug, and so its databases, port and logs, comes from its own folder name
  ([Checkouts and worktrees](checkouts-and-worktrees.md)).
- The Python environment: any folder that is a Python environment (it has `pyvenv.cfg`) or does
  not exist yet, except the checkout, the Odoo source or a folder that contains either
  ([The Python environment](#the-python-environment)). Setup asks its path, recommending
  `.oasis/venv/19.0` (`venv/19.0` outside the clone); you create it with your own tool.

## The example tree

One possible layout, not a requirement: a series folder holds what every Odoo 19.0 project shares
(the source and the environments), and each project keeps its checkouts, configuration, data and
logs below its own folder, one subfolder per series. Here the series folder is `~/odoo/19.0`; any folder works.

```text
~/odoo/19.0/                          series folder: shared by every 19.0 project
├── source/
│   ├── odoo/                         Odoo Community source, branch 19.0        community
│   └── enterprise/                   optional Odoo Enterprise source           enterprise
├── environments/                     the Python environments you create
│   ├── acme/                         Python 3.12 environment of acme           environment
│   └── acme-next/                    optional second environment (Python 3.13) [environments.next]
└── projects/
    └── acme/                         the workspace directory
        ├── oasis-workspace.toml      the workspace file: its paths start here
        ├── codigo/
        │   ├── acme/                 main checkout (git): the modules          addons_paths '.'
        │   │   └── acme_sale/        a module of the project
        │   └── acme-shop-feature/    linked worktree of acme, slug shop_feature
        │       └── oasis-checkout.toml  optional: the slug or environment of this checkout
        ├── config/19.0/              .env, odoo.conf, compose.yml          config, env_file, compose
        ├── data/19.0/                Odoo data directory (filestores)          data_dir
        └── logs/19.0/                main/ and shop_feature/: compact runs     logs
```

With the clone in `codigo/acme`, setup builds the rest; `--workspace` puts the workspace file in the
project folder, and the answers name the shared source and environment:

```bash
cd ~/odoo/19.0/projects/acme/codigo/acme
~/.agents/skills/oasis/oasis setup --workspace ~/odoo/19.0/projects/acme \
  --community ~/odoo/19.0/source/odoo --no-enterprise --environment ~/odoo/19.0/environments/acme
~/.agents/skills/oasis/oasis setup --workspace ~/odoo/19.0/projects/acme \
  --community ~/odoo/19.0/source/odoo --no-enterprise --environment ~/odoo/19.0/environments/acme --apply
```

With `--workspace`, the recommended paths (`config/19.0/odoo.conf`, `logs/19.0`, `data/19.0`, ...) are
directly under that directory, and nothing is added to `.git/info/exclude`. The workspace file it writes,
with the recommended answers and its `[development]` table edited to other logins and a role account
(setup writes `administrator_login = 'admin'` below a comment):

```toml
# projects/acme/oasis-workspace.toml
workspace_version = 3

[development]
administrator_login = 'acme_admin'

[[development.users]]
login = 'acme_sales'
name = 'Acme Sales User'
groups = ['sales_team.group_sale_salesman']

[series."19.0"]
community = '/home/you/odoo/19.0/source/odoo'
environment = '/home/you/odoo/19.0/environments/acme'
config = 'config/19.0/odoo.conf'
env_file = 'config/19.0/.env'
compose = 'config/19.0/compose.yml'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
logs = 'logs/19.0'
data_dir = 'data/19.0'
```

Relative paths resolve from `projects/acme/`, where the file is; `addons_paths` resolves from each
checkout, so `'.'` is `codigo/acme` for the main checkout and `codigo/acme-shop-feature` for the
worktree. `logs/19.0/main/` and `logs/19.0/shop_feature/` are created on the first compact run.

## By hand

What setup does for you, for a layout you build yourself or to understand what it creates. The
steps write [the example tree](#the-example-tree); any other folders work the same way.

| Piece | Setup | By hand |
| --- | --- | --- |
| Workspace file | Asks every path and writes the section; excludes the file from git in the clone | [Step 1](#steps) |
| `odoo.conf`, compose file, environment file | Path-free, one free port for both, names only | [Step 2](#steps) |
| Python environment | Asks its path only; you create it | [Step 3](#steps) |

### Steps

1. Write `oasis-workspace.toml` as in [the example tree](#the-example-tree), at or above the
   checkouts (or in the main checkout: then list it in `.git/info/exclude`, as setup does, since
   [create-worktree](checkouts-and-worktrees.md#create-worktree) refuses a tracked one). It is read only when
   it and its folder are yours and not writable by group or others.

   ```bash
   mkdir -p ~/odoo/19.0/projects/acme/{config,data,logs}/19.0
   chmod go-w ~/odoo/19.0/projects/acme ~/odoo/19.0/projects/acme/oasis-workspace.toml
   ```

2. Write the database service and its account. The compose file needs a top-level `name:`
   (`doctor` checks it); oasis runs it as `docker compose --env-file <env_file> -f <compose>` and
   runs `psql` and `createdb` in the service as `ODOO_DB_USER` with `ODOO_DB_PASSWORD`, on
   `POSTGRES_DB`, so the service carries those variables. `odoo.conf` is
   [path-free](path-free-odoo-conf.md): no `addons_path`, `data_dir` or `db_name`, because oasis
   passes `--addons-path` and `--data-dir` and every checkout shares the file; its `db_port` is
   the port the compose file publishes. It is password-free too: with `db_user` and `db_password`
   empty, every oasis command that starts Odoo gives it the account of the environment file
   ([The database account](setup.md#the-database-account)).

   ```yaml
   # projects/acme/config/19.0/compose.yml
   name: acme
   services:
     db:
       image: postgres:17
       environment:
         POSTGRES_DB: postgres
         POSTGRES_USER: ${ODOO_DB_USER}
         POSTGRES_PASSWORD: ${ODOO_DB_PASSWORD}
         ODOO_DB_USER: ${ODOO_DB_USER}
         ODOO_DB_PASSWORD: ${ODOO_DB_PASSWORD}
       ports:
         - '127.0.0.1:5432:5432'
       volumes:
         - db:/var/lib/postgresql/data
       healthcheck:
         test: ['CMD-SHELL', 'pg_isready -U "$${POSTGRES_USER}" -d postgres']
         interval: 2s
         retries: 30
   volumes:
     db:
   ```

   ```ini
   ; projects/acme/config/19.0/odoo.conf; Odoo gets the account of config/19.0/.env
   [options]
   db_host = 127.0.0.1
   db_port = 5432
   db_user =
   db_password =
   ```

   The environment file holds the database account, one `NAME=value` per line. Generate the
   password straight into the file, so it is never shown (or let `oasis setup --apply` write the
   whole file):

   ```bash
   cd ~/odoo/19.0/projects/acme/config/19.0
   (umask 077 && printf 'ODOO_DB_USER=oasis_acme\nODOO_DB_PASSWORD=%s\n' \
     "$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')" > .env)
   chmod 600 odoo.conf
   ```

3. Create the environment with your own tool, with any Python Odoo 19.0 supports (3.10 to 3.14), and
   install Odoo's requirements and the project's; `doctor --environment` then names any dependency it is
   still missing (Odoo's `requirements.txt`, the modules' `external_dependencies`, and the `runtime.in` and
   `dev.in` of a `requirements` directory the section sets).

   ```bash
   uv venv --python 3.12 ~/odoo/19.0/environments/acme
   uv pip install --python ~/odoo/19.0/environments/acme/bin/python \
     -r ~/odoo/19.0/source/odoo/requirements.txt
   ```

Then continue with [step 4 of the quick path](#quick-path): start the database service, run
`doctor` (`PASS configuration=workspace` shows the workspace file was found and accepted) and
create a development database.

## Paths

- A relative path in the workspace file resolves from its directory, and may go up with `..`.
  The exception is `addons_paths`: each entry resolves from the checkout, so `'.'` is every
  checkout's own folder.
- An absolute path is accepted for every path key (`community`, `enterprise`, `environment`,
  `config`, `env_file`, `compose`, `requirements`, `logs`, `data_dir`, `addons_paths`, the
  `path` of a named environment) and used as written. An absolute addon root is the same folder
  for every checkout.
- `~` and `$HOME` are not expanded: TOML values are taken literally, so `'~/odoo/19.0/source/odoo'`
  is a folder named `~` inside the workspace directory. Write the full path. For the same reason
  `setup` refuses an environment answer that starts with `~` or holds `{series}` and names the path to
  answer instead ([An existing environment](setup.md#an-existing-environment)).
- An empty value, or one that is not a string, is refused with `Invalid tooling path: <key>.`

The example tree's paths, written the other way round (the same folders):

```toml
# Example only: paths of [series."19.0"] in projects/acme/oasis-workspace.toml.
environment = '../../environments/acme'
config = '/home/you/odoo/19.0/projects/acme/config/19.0/odoo.conf'
logs = '/home/you/odoo/19.0/projects/acme/logs/19.0'
```

### The Python environment

The environment's folder (the section's `environment`, or the `path` of a named environment), once
resolved, may be any folder, with any name and in any place, that is a Python environment (it
has `pyvenv.cfg`, as every `uv venv` or `python -m venv` environment does) or does not exist yet
(you create it there). Two guards stay, even for a folder with `pyvenv.cfg`: it may not be or
contain the checkout, and it may not be or contain the Odoo source. Anything else stops every
command with one of:

- `Unsafe tooling environment target: <folder> is or contains the checkout <checkout>.`
- `Unsafe tooling environment target: <folder> is or contains the Odoo source <source>.`
- `Unsafe tooling environment target: <folder> exists and is not a Python environment (no pyvenv.cfg).`

| Value | Result |
| --- | --- |
| `'../../environments/acme'` | accepted: an environment (it has `pyvenv.cfg`), or not created yet |
| `'/home/you/odoo/19.0/environments/acme'` | accepted: absolute, the same folder |
| `'/opt/venvs/acme'` | accepted: any folder name, once it is an environment or before it exists |
| `'../../environments/acme-new'` | accepted: it does not exist yet; you create it |
| `'codigo/acme/.venv'` | accepted: inside the main checkout, and the linked worktrees may use it too |
| `'../../environments'` | refused: it exists and is not an environment (it holds them) |
| `'../../source/odoo'` | refused: it is the Odoo source |
| `'../../source'` | refused: it contains the Odoo source |
| `'.'` or `'codigo'` | refused: it contains the checkout |

A folder you create by hand before the environment (an empty `mkdir`) is refused until it is an
environment: create it with `uv venv` or `python -m venv` instead.

## Environments

Either one environment for every checkout of the series, or named environments that each checkout
chooses from.

- One environment: the section's `environment`, as in the example tree.
- Named environments: `[environments.<name>]` tables with only a `path` (the same rules as the section's
  `environment`). A checkout uses `default`, unless its `oasis-checkout.toml` names another one; a section
  that sets its own `environment` uses it without a name. Any Python the series supports works: oasis reads
  none from the configuration (`PYTHON_VERSION` is the series' default, 3.12 on 19.0).

```toml
# In oasis-workspace.toml, in place of the section's environment:
[environments.default]
path = '../../environments/acme'

[environments.next]
path = '../../environments/acme-next'
```

```toml
# codigo/acme-shop-feature/oasis-checkout.toml
[tooling]
environment = 'next'
```

With these, the main checkout uses `environments/acme` and the worktree `environments/acme-next`;
create the second one as in [step 3](#steps) (with Python 3.13, for example). `oasis-checkout.toml` may set
only `odoo_version`, `checkout_slug` and `environment`; see
[Workspace file](workspace-file.md#checkout-file-and-named-environments).

## Adding a worktree

`create-worktree` only runs `git worktree add`: the new folder reads the same workspace file (above
it, or through git), gets the slug `shop_feature` and its own databases, port and logs (see
[Checkouts and worktrees](checkouts-and-worktrees.md)). By default the folder is
`<main checkout>-<feature>` next to the main checkout; `--path <dir>` puts it anywhere else.
`--dry-run` prints the plan first.

```bash
~/.agents/skills/oasis/oasis create-worktree shop-feature shop-feature --dry-run
~/.agents/skills/oasis/oasis create-worktree shop-feature shop-feature
~/.agents/skills/oasis/oasis --project ~/src/acme-shop-feature doctor
```

In Gentle Shell, `/oasis create-worktree shop-feature shop-feature` shows the same plan and asks before
creating anything.
