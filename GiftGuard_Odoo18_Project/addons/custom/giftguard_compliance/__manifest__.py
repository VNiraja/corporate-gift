{
    "name": "GiftGuard Compliance",
    "version": "18.0.1.6.0",
    "category": "Services",
    "summary": "Organisation-authorised corporate gifting policy checks",
    "description": """
GiftGuard evaluates gifting requests against organisation-authorised policies,
records explainable decisions, and routes exceptions for compliance review.
This module is a prototype and does not provide legal or compliance certification.
    """,
    "author": "Systema Ops",
    "depends": ["base", "mail", "web", "resource"],
    "data": [
        "security/giftguard_security.xml",
        "security/ir.model.access.csv",
        "data/sequence.xml",
        "views/organisation_views.xml",
        "views/policy_views.xml",
        "views/request_views.xml",
        "views/registration_request_views.xml",
        "views/dashboard_views.xml",
        "views/menu_views.xml",
        "views/company_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "giftguard_compliance/static/src/js/dashboard.js",
            "giftguard_compliance/static/src/xml/dashboard.xml",
            "giftguard_compliance/static/src/scss/dashboard.scss",
        ],
    },
    "application": True,
    "auto_install": False,
    "installable": True,
    "license": "LGPL-3",
}
