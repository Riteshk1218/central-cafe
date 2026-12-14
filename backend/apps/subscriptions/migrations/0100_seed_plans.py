from django.db import migrations


def seed(apps, schema_editor):
    from apps.subscriptions.features import DEFAULT_PLANS, FEATURE_TYPES, LIMIT

    Plan = apps.get_model("subscriptions", "SubscriptionPlan")
    Feature = apps.get_model("subscriptions", "PlanFeature")
    Settings = apps.get_model("subscriptions", "PlatformSettings")
    for p in DEFAULT_PLANS:
        plan, created = Plan.objects.get_or_create(
            code=p["code"],
            defaults={"name": p["name"], "price_monthly": p["price"], "price_yearly": p["price"] * 10 if p["price"] else None,
                      "description": p["description"], "sort_order": p["sort"],
                      "is_custom_pricing": p.get("custom", False)},
        )
        if created:
            for key, value in p["features"].items():
                if FEATURE_TYPES[key] == LIMIT:
                    Feature.objects.create(plan=plan, key=key, enabled=True, limit_value=value)
                else:
                    Feature.objects.create(plan=plan, key=key, enabled=bool(value))
    Settings.objects.get_or_create(pk=1, defaults={"reminder_days": [7, 3, 1, 0, -1, -3]})


class Migration(migrations.Migration):
    dependencies = [("subscriptions", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
