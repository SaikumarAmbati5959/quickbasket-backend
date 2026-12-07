# Authentication is handled per-surface to preserve existing token formats:
# - Admin: JWT (sub=user_id int) via app.modules.admin.routers.auth
# - Mobile: JWT (sub=user_id str) + guest/OTP via app.modules.mobile.routers.auth
# - Web: JWT (sub=customer_id str) + OTP via app.modules.web.routers.auth
# See app/api/v1/auth.py and app/main.py for mounts.
