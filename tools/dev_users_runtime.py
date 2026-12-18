#!/usr/bin/env python3
"""Private stdin-only credential transport; invoked by the guarded development CLI (create-database, through
tools/dev_users.py).

It runs only with the payload dev_users.py sends (v0.20.0 L19): its `confirmed` key names the database of its
arguments, the one the user confirmed and dev_users.py checked against the name guards; a call without it (arguments
alone, a terminal on stdin, another payload) is refused with one line and exit 3, and nothing is created.

It runs with the project environment's Python (3.7+ for Odoo 15), so it imports only the standard library
of that version: dev_users.py (the host's Python) reads the configuration and passes the values this needs
(the runtime key of the stdin payload), never config.py, which needs 3.11 (tomllib).
"""
import json
import logging
import subprocess
import sys

# The exits dev_users.py reads: 0 initialized, CREATED_THEN_FAILED the database was created and a later step
# failed, 3 nothing was created; any other (1: an uncaught error) is unknown.
CREATED_THEN_FAILED = 4
NOT_STARTED_BY_DEV_USERS = ('ERROR: dev_users_runtime.py runs only under create-database (tools/dev_users.py), which '
                            'confirms the database; nothing was created.')


def confirmed_payload(database):
    """The payload of stdin when dev_users.py sent it for this database (its `confirmed` key), else None. A terminal on
    stdin is never read."""
    if sys.stdin is None or sys.stdin.isatty():
        return None
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return None
    if not isinstance(payload, dict) or not database or payload.get('confirmed') != database:
        return None
    return payload


def main():
    created = False
    # Do not expose credentials through initialization/authentication exception logs.
    logging.disable(logging.CRITICAL)
    database = sys.argv[3] if len(sys.argv) == 4 else None
    payload = confirmed_payload(database)
    if payload is None:
        print(NOT_STARTED_BY_DEV_USERS, file=sys.stderr)
        return 3
    try:
        module = sys.argv[2]
        declaration = payload['declaration']
        passwords = payload['passwords']
        with_demo = payload['with_demo']
        # The language and the country (None: none) dev_users.py checked against the Odoo source's lists.
        lang, country = payload['lang'], payload['country']
        # Decided by dev_users.py (runtime_values): the demo options and users' groups field of the series,
        # and common.sh's odoo_config_arguments.
        runtime = payload['runtime']
        demo_flags = runtime['demo_flags']
        groups_field = runtime['groups_field']
        config_args = runtime['config_args']
        sys.path.insert(0, runtime['odoo_source'])
        import odoo
        import odoo.service.common
        try:
            import odoo.service.db
            databases = None
        except ModuleNotFoundError as error:
            # A source without odoo/service/db.py creates databases in odoo/modules/db.py (its create; the series
            # are named in tools/odoo_versions.py). Any other missing module is the error it was.
            if error.name != 'odoo.service.db':
                raise
            import odoo.modules.db
            databases = odoo.modules.db
        from odoo.modules.registry import Registry

        odoo.tools.config.parse_config([*config_args, '--no-http',
                                       *demo_flags, '--log-level=critical'])
        # Odoo creates the DB itself, as its database manager form does: an existing name or a concurrent CREATE
        # fails, never reusing another caller's DB.
        if databases is None:
            # exp_create_database of odoo/service/db.py (the same arguments in every series that has it).
            odoo.service.db.exp_create_database(
                database, with_demo, lang, user_password=passwords[0],
                login=declaration['administrator_login'], country_code=country)
            created = True
        else:
            # The two steps of odoo.modules.db.create, with its name check, so that a failed initialization is
            # known to follow the creation: this _initialize_db raises (odoo/service/db.py's logged, and the
            # authentication below failed). Its arguments are keyword-only.
            if not databases.DB_NAME_RE.fullmatch(database):
                raise ValueError('Odoo refuses the database name.')
            # Every step must exist before the first one runs: a release without one fails with nothing changed.
            if not all(callable(getattr(databases, step, None))
                       for step in ('_create_empty_database', '_initialize_db')):
                raise ValueError('Odoo has no database creation steps this runner knows.')
            databases._create_empty_database(database)
            created = True
            databases._initialize_db(
                database, demo=with_demo, user_login=declaration['administrator_login'],
                user_password=passwords[0], lang=lang, country_code=country)
        if not odoo.service.common.exp_authenticate(
                database, declaration['administrator_login'], passwords[0], {}):
            raise ValueError('Administrator initialization could not be verified.')
        # Optional environment modules are installed first so native demo XML can
        # reference their routes without making them mandatory addon dependencies.
        modules = declaration.get('demo_modules', []) if with_demo else []
        for install_module in dict.fromkeys([*modules, module]):
            install = subprocess.run(
                [runtime['python'], runtime['odoo_bin'], *config_args,
                 '-d', database, '-i', install_module, *demo_flags, '--stop-after-init',
                 '--no-http', '--log-level=critical'], capture_output=True)
            if install.returncode:
                raise ValueError('Module installation failed.')
        # Another process installed the addon: reload rather than reuse base's registry.
        registry = Registry.new(database)
        with registry.cursor() as cr:
            env = odoo.api.Environment(cr, odoo.api.SUPERUSER_ID, {})
            users = env['res.users'].with_context(
                no_reset_password=True, mail_create_nosubscribe=True,
                mail_notrack=True, active_test=False)
            prepared = []
            for account, password in zip(declaration.get('users', []), passwords[1:]):
                if users.search([('login', '=', account['login'])], limit=1):
                    raise ValueError('A configured account already exists.')
                groups = [env.ref(xmlid) for xmlid in
                          dict.fromkeys(['base.group_user', *account['groups']])]
                if any(group._name != 'res.groups' for group in groups):
                    raise ValueError('A configured XML ID is not a role.')
                prepared.append({
                    'login': account['login'], 'name': account['name'],
                    'password': password, groups_field: [(6, 0, [g.id for g in groups])],
                    'company_id': env.company.id,
                    'company_ids': [(6, 0, [env.company.id])],
                })
            expected = []
            for account in prepared:
                expected.append((account['login'], account['password'], users.create(account).id))
            cr.commit()
        for login, password, uid in expected:
            if odoo.service.common.exp_authenticate(database, login, password, {}) != uid:
                raise ValueError('Account authentication could not be verified.')
        return 0
    except Exception:
        # The host emits a fixed message, never exception details or database contents. CREATED_THEN_FAILED, not
        # 1: an interpreter error the runner does not catch also exits 1, and says nothing of the database.
        return CREATED_THEN_FAILED if created else 3


if __name__ == '__main__':
    sys.exit(main())
