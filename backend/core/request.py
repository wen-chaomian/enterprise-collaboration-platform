"""Request capabilities; no socket server or method-based business dispatch."""
from core.access import AccessMixin
from core.http import HttpCompatMixin
from modules.repair.service import OrderServiceMixin
from shared.attachment_access import AttachmentAccess
from shared.list_queries import ListQueries

class RequestSupport(AccessMixin, HttpCompatMixin, OrderServiceMixin, AttachmentAccess, ListQueries):
    pass
