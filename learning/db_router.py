from contextvars import ContextVar

active_department_db = ContextVar("active_department_db", default=None)

class DepartmentDatabaseRouter:
    """Keep the catalogue and accounts central; store learning records per department."""
    CENTRAL_MODELS = {"user", "faculty", "department", "sitepage", "contactmessage"}

    def db_for_read(self, model, **hints):
        if model._meta.app_label == "learning" and model._meta.model_name not in self.CENTRAL_MODELS:
            return active_department_db.get()
        return "default"

    def db_for_write(self, model, **hints):
        return self.db_for_read(model, **hints)

    def allow_relation(self, obj1, obj2, **hints):
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label != "learning":
            return db == "default"
        if model_name is None:
            return db == "default"
        if model_name in self.CENTRAL_MODELS:
            return db == "default"
        return db != "default"
