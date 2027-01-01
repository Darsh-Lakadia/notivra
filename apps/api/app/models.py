"""Every module with tables.

Each process imports this, because tables refer to each other across modules: SQLAlchemy can only
work out those references once it knows all tables.
"""

from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.comments import models as comment_models  # noqa: F401
from app.modules.databases import models as database_models  # noqa: F401
from app.modules.documents import models as document_models  # noqa: F401
from app.modules.files import models as file_models  # noqa: F401
from app.modules.jobs import models as job_models  # noqa: F401
from app.modules.notifications import models as notification_models  # noqa: F401
from app.modules.pages import models as page_models  # noqa: F401
from app.modules.search import models as search_models  # noqa: F401
from app.modules.sessions import models as session_models  # noqa: F401
from app.modules.users import models as user_models  # noqa: F401
from app.modules.workspaces import models as workspace_models  # noqa: F401
