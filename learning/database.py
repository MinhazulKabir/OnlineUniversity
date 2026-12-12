from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

from django.conf import settings
from django.db import connections
from .db_router import active_department_db

def configure_department_database(department):
    alias = department.database_alias
    database_dir = Path(settings.BASE_DIR) / "department_databases"
    database_dir.mkdir(parents=True, exist_ok=True)
    config = deepcopy(connections.databases["default"])
    config["NAME"] = database_dir / f"{department.slug}.sqlite3"
    connections.databases[alias] = config
    return alias

@contextmanager
def use_department_database(department):
    alias = configure_department_database(department)
    token = active_department_db.set(alias)
    try:
        yield alias
    finally:
        active_department_db.reset(token)
