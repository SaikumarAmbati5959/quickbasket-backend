# Shared security helpers re-exported for convenience.
# Source-of-truth implementations remain in the original modules to avoid behavior drift:
# - Admin:  app.modules.admin.core.security
# - Mobile: app.modules.mobile.security
# - Web:    app.modules.web.security
from app.modules.admin.core import security as admin_security  # noqa: F401
from app.modules.mobile import security as mobile_security  # noqa: F401
from app.modules.web import security as web_security  # noqa: F401
