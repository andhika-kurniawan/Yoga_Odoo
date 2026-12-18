{
    "name": "Yoga Studio Management",
    "version": "18.0.6.13.0",
    "category": "Services/Wellness",
    "summary": "Integrated ERP for Yoga Studio: Class Pass Wallet (FEFO), Online QRIS Checkout, POS/Invoice Auto-Pass, Portal Booking & Commission",
    "description": """
        Custom module implementing Yoga Studio ERP based on PRD v1.0:
        - Sprint 1: Master Studio Rooms, Class Types, Member 360° Health & Waiver Profile, RBAC Security.
        - Sprint 2: Class Pass Wallet Engine, FEFO Credit Consumption, Freeze Pass Wizard, Product Template Config.
        - Sprint 3: Class Scheduling, Conflict Detection, Recurring Generator, Booking & Waitlist Engine, Front Desk Check-in Console.
        - Sprint 4: 3-Tier Instructor Commission & Payout Engine, PDF Payslip Report, WhatsApp Automated Triggers (WA-01..07), Cron Jobs & BI Pivot/Graph Views.
        - Fase 2: Auto-generate Member Pass on POS & Invoice Payment, Online Checkout & QRIS Payment (Midtrans/Xendit + Sandbox Simulator), Deferred Revenue Valuation & Liability BI, Minimalist Website, Self-Service Auth & Member Portal (/my/yoga).
    """,
    "author": "Yoga Studio ERP Team",
    "website": "https://localhost:8069",
    "license": "LGPL-3",
    "depends": [
        "base",
        "mail",
        "contacts",
        "product",
        "hr",
        "account",
        "sale_management",
        "crm",
        "point_of_sale",
        "portal",
        "website",
        "website_event",
        "auth_signup",
    ],
    "data": [
        "security/yoga_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/yoga_default_data.xml",
        "data/ir_cron_data.xml",
        "wizards/yoga_freeze_pass_wizard_views.xml",
        "wizards/yoga_schedule_generator_wizard_views.xml",
        "reports/yoga_instructor_payout_report.xml",
        "views/yoga_studio_room_views.xml",
        "views/yoga_class_type_views.xml",
        "views/product_template_views.xml",
        "views/yoga_member_pass_views.xml",
        "views/yoga_class_session_views.xml",
        "views/yoga_class_booking_views.xml",
        "views/yoga_instructor_commission_views.xml",
        "views/yoga_whatsapp_views.xml",
        "views/yoga_payment_transaction_views.xml",
        "views/yoga_website_templates.xml",
        "views/yoga_auth_templates.xml",
        "views/yoga_checkout_templates.xml",
        "views/yoga_portal_templates.xml",
        "views/res_partner_views.xml",
        "views/hr_employee_views.xml",
        "views/res_config_settings_views.xml",
        "views/yoga_menus.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "yoga_studio_management/static/src/css/yoga_website.css",
            "yoga_studio_management/static/src/js/yoga_mobile_drawer.js",
        ],
        "web.assets_backend": [
            "yoga_studio_management/static/src/css/yoga_backend_theme.css",
            "yoga_studio_management/static/src/js/yoga_home_menu.js",
            "yoga_studio_management/static/src/xml/yoga_home_menu.xml",
        ],
    },
    "application": True,
    "installable": True,
    "auto_install": False,
}
