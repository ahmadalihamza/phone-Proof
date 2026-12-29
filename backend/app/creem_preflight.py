"""Read-only product checks. Never log exceptions, request headers or product payloads."""


def main():
    try:
        from .config import settings
        from .creem import CreemPaymentProvider, LIVE_SUBSCRIPTIONS
        adapter = CreemPaymentProvider(live=True)
        if (settings.app_env != 'production' or settings.public_report_base_url != 'https://phoneoof.site'
                or not adapter.api_key.startswith('creem_') or adapter.api_key.startswith('creem_test_')
                or not adapter.webhook_secret.strip() or adapter.product_id
                or settings.creem_live_pro_product_id != 'prod_VkIzFMgVcin4JqA1gkjHI'
                or settings.creem_live_pro_plus_product_id != 'prod_2nCs0g5ixsKsVmM6ryGPYB'):
            raise ValueError()
        for plan, (_, price, _, field) in LIVE_SUBSCRIPTIONS.items():
            adapter.validate_offer(getattr(settings, field), price)
            print(plan, 'product GET passed')
        print('Webhook secret present. Delivery and signing remain unverified.')
        return 0
    except Exception:
        print('Blocked. Check environment, live credentials and product terms privately.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
