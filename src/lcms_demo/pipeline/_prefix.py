"""Schema name prefix, read from the ``DATABASE_PREFIX`` environment variable.

Deployments that keep several pipelines in one database server set it, e.g.
``DATABASE_PREFIX=myorg_lcms_``. Unset, schemas are named ``subject``,
``session`` and ``scan``.
"""

import os

DB_PREFIX = os.environ.get("DATABASE_PREFIX", "")
