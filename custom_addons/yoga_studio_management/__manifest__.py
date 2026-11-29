{
    "name": "Yoga Studio Management",
    "version": "18.0.3.0.0",
    "category": "Services/Wellness",
    "summary": "Integrated ERP for Yoga Studio: Class Pass Wallet (FEFO), Hybrid Booking, Check-in & Instructor Commission",
    "description": """
        Custom module implementing Yoga Studio ERP based on PRD v1.0:
        - Sprint 1: Master Studio Rooms, Class Types, Member 360° Health & Waiver Profile, RBAC Security.
        - Sprint 2: Class Pass Wallet Engine, FEFO Credit Consumption, Freeze Pass Wizard, Product Template Config.
        - Sprint 3: Class Scheduling, Conflict Detection, Recurring Generator, Booking & Waitlist Engine, Front Desk Check-in Console.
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
    ],
    "data": [
        "security/yoga_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "wizards/yoga_freeze_pass_wizard_views.xml",
        "wizards/yoga_schedule_generator_wizard_views.xml",
        "views/yoga_studio_room_views.xml",
        "views/yoga_class_type_views.xml",
        "views/product_template_views.xml",
        "views/yoga_member_pass_views.xml",
        "views/yoga_class_session_views.xml",
        "views/yoga_class_booking_views.xml",
        "views/res_partner_views.xml",
        "views/hr_employee_views.xml",
        "views/res_config_settings_views.xml",
        "views/yoga_menus.xml",
    ],
    "application": True,
    "installable": True,
    "auto_install": False,
}
