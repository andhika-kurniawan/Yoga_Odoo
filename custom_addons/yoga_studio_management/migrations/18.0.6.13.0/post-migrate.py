import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Remove website-specific COW view copies so upgraded templates render."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        cow_views = env["ir.ui.view"].with_context(active_test=False).search([
            ("key", "like", "yoga_studio_management.%"),
            ("website_id", "!=", False),
        ])
        if cow_views:
            keys = cow_views.mapped("key")
            cow_views.unlink()
            _logger.info("Cleared %s stale yoga COW view(s): %s", len(keys), keys)
    except Exception as exc:
        _logger.warning("Could not clear yoga COW views cleanly: %s", exc)
