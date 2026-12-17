# PyMySQL is a pure-Python MySQL driver, so Windows users do not need a C compiler.
# Django expects the "MySQLdb" module name, so we register PyMySQL under that name.
try:
    import pymysql

    pymysql.version_info = (2, 2, 1, "final", 0)  # satisfy Django's driver version check
    pymysql.install_as_MySQLdb()
except ImportError:  # pragma: no cover - only when running with SQLite and no PyMySQL
    pass
