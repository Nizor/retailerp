PLANS = {
    "standard": {
        "name": "Standard",
        "monthly_price_ngn": 8000,
        "features": ("sales", "inventory", "purchases", "customers", "suppliers"),
    },
    "premium": {
        "name": "Premium",
        "monthly_price_ngn": 10000,
        "features": (
            "sales",
            "inventory",
            "purchases",
            "customers",
            "suppliers",
            "expenses",
            "accounting",
        ),
    },
    "ultimate": {
        "name": "Ultimate",
        "monthly_price_ngn": 12000,
        "features": (
            "sales",
            "inventory",
            "purchases",
            "customers",
            "suppliers",
            "expenses",
            "accounting",
            "reports",
        ),
    },
}

ANNUAL_BILLING_PERIODS = 12
SUBSCRIPTION_GRACE_DAYS = 7
