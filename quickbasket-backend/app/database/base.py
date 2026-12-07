# Per-surface declarative bases (kept separate to avoid cross-metadata conflicts).
from app.modules.admin.database import Base as AdminBase  # noqa
from app.modules.mobile.database import Base as MobileBase  # noqa
from app.modules.web.database import Base as WebBase  # noqa
