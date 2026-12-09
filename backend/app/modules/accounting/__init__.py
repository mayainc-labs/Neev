"""Chart of accounts, vouchers, receipts, payments, allocations, cheques, bank reconciliation. Prefix: acc_

Public interface for other modules.
"""

from app.modules.accounting import permissions as permissions
from app.modules.accounting.models import Account
from app.modules.accounting.service import account_by_code, check_posting_account, create_account

__all__ = ["Account", "account_by_code", "check_posting_account", "create_account", "permissions"]
