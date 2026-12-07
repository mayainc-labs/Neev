"""Customers, suppliers, transporters, labour contractors, employees, associates, business groups, sites.

Prefix: pty_

Public interface for other modules.
"""

from app.modules.parties import permissions as permissions
from app.modules.parties.models import Driver, Party, PartyGstin, Site, Vehicle

__all__ = ["Driver", "Party", "PartyGstin", "Site", "Vehicle", "permissions"]
