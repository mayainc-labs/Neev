"""Permission codes of the accounting module."""

from app.modules.platform import register_permissions

ACCOUNTS_EDIT = "accounting.accounts.edit"

register_permissions({ACCOUNTS_EDIT: "Add and change accounts in the chart of accounts"})
