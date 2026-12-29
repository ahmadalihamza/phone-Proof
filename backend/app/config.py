from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator, model_validator
from .healthcheck import select_probe_host


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True, env_file='.env', extra='ignore')
    app_env: str = 'development'
    database_url: str = 'sqlite:///./runtime/phoneproof.db'
    jwt_secret: str = ''
    google_web_client_id: str = Field(default='', pattern=r'^$|^[0-9]+-[a-zA-Z0-9_-]+\.apps\.googleusercontent\.com$')
    public_report_base_url: str = 'http://localhost:8000'
    signing_key_path: str = './runtime/report-signing.pem'
    signing_key_version: str = 'v1'
    media_dir: str = './runtime/media'
    redis_url: str = ''
    redis_max_connections: int = Field(default=50,ge=1,le=1000)
    readiness_timeout_seconds: float = Field(default=5,ge=0.1,le=30)
    healthcheck_host: str = ''
    s3_bucket: str = ''
    s3_endpoint: str = ''
    s3_region: str = 'auto'
    s3_access_key: str = ''
    s3_secret_key: str = ''
    model_manifest: str = ''
    monthly_free_reports: int = Field(default=3, ge=0, le=100)
    trial_enabled: bool = True
    google_browser_origins: str = ''
    condition_min_coverage: int = Field(default=70,ge=0,le=100)
    trial_report_limit: int = 1
    trial_duration_days: int = 14
    development_payments: bool = False
    require_cosmetic: bool = True
    guest_functional_only: bool = False
    allowed_hosts: str = 'localhost,127.0.0.1,testserver,10.0.2.2'
    mfa_encryption_key: str = ''
    easypaisa_number: str = Field(default='', pattern=r'^$|^03[0-9]{9}$')
    smtp_host: str = ''
    smtp_port: int = 587
    smtp_username: str = ''
    smtp_password: str = ''
    smtp_from: str = ''
    smtp_implicit_tls: bool = False
    safepay_api_key: str = ''
    safepay_secret_key: str = ''
    safepay_webhook_secret: str = ''
    safepay_environment: str = 'sandbox'
    creem_test_api_key: str = ''
    creem_test_product_id: str = Field(default='', pattern=r'^$|^prod_[a-zA-Z0-9]+$')
    creem_test_pro_product_id: str = Field(default='', pattern=r'^$|^prod_[a-zA-Z0-9]+$')
    creem_test_pro_plus_product_id: str = Field(default='', pattern=r'^$|^prod_[a-zA-Z0-9]+$')
    creem_test_webhook_secret: str = ''
    creem_live_enabled: bool = False
    creem_live_sales_paused: bool = True
    creem_embedded_worker: bool = False
    creem_live_api_key: str = ''
    creem_live_product_id: str = Field(default='', pattern=r'^$|^prod_[a-zA-Z0-9]+$')
    creem_live_pro_product_id: str = Field(default='', pattern=r'^$|^prod_[a-zA-Z0-9]+$')
    creem_live_pro_plus_product_id: str = Field(default='', pattern=r'^$|^prod_[a-zA-Z0-9]+$')
    creem_live_webhook_secret: str = ''

    @field_validator('safepay_environment')
    @classmethod
    def validate_safepay_environment(cls, value):
        normalized = value.strip().lower()
        if normalized not in {'sandbox', 'production'}:
            raise ValueError('SAFEPAY_ENVIRONMENT must be sandbox or production')
        return normalized

    @field_validator('database_url',mode='before')
    @classmethod
    def normalize_postgres_driver(cls,value):
        # Managed hosts commonly supply native PostgreSQL URLs. This project
        # installs psycopg 3; retain every byte after the scheme (including
        # percent-encoded credentials and connection options).
        if isinstance(value,str):
            for native in ('postgres://','postgresql://'):
                if value.startswith(native):
                    return 'postgresql+psycopg://'+value[len(native):]
        return value

    @property
    def hosted_sandbox(self):
        return self.app_env in ('render-sandbox', 'hosted-sandbox')

    @property
    def hosted(self):
        return self.app_env == 'production' or self.hosted_sandbox

    @property
    def evidence_storage_enabled(self):
        return not self.hosted_sandbox or bool(self.s3_bucket)

    @model_validator(mode='after')
    def secure_production(self):
        test_products = [product for product in (self.creem_test_product_id, self.creem_test_pro_product_id,
                         self.creem_test_pro_plus_product_id) if product]
        if len(test_products) != len(set(test_products)):
            raise ValueError('Each Creem Test Mode offer requires a distinct product')
        live_products = [product for product in (self.creem_live_product_id, self.creem_live_pro_product_id,
                         self.creem_live_pro_plus_product_id) if product]
        if self.app_env == 'production' and (test_products or self.creem_test_api_key or self.creem_test_webhook_secret):
            raise ValueError('Remove Creem test configuration before production')
        if self.creem_live_enabled and not self.creem_live_sales_paused and (
            self.public_report_base_url.rstrip('/') != 'https://phoneoof.site'
            or self.creem_live_product_id
            or self.creem_live_pro_product_id != 'prod_VkIzFMgVcin4JqA1gkjHI'
            or self.creem_live_pro_plus_product_id != 'prod_2nCs0g5ixsKsVmM6ryGPYB'
        ):
            raise ValueError('Check the approved PhoneProof prepaid catalog and origin')
        if self.creem_live_enabled and (
            self.app_env != 'production' or not self.creem_live_api_key.startswith('creem_')
            or self.creem_live_api_key.startswith('creem_test_') or not live_products
            or len(live_products) != len(set(live_products)) or set(live_products).intersection(test_products)
            or not self.creem_live_webhook_secret.strip()
            or self.creem_live_webhook_secret == self.creem_test_webhook_secret
        ):
            raise ValueError('Live Creem requires production and separate live credentials and product')
        if self.hosted:
            hosts=[value.strip() for value in self.allowed_hosts.split(',') if value.strip()]
            if not hosts or '*' in hosts:
                raise ValueError('Production requires specific ALLOWED_HOSTS; a blanket wildcard is prohibited')
            select_probe_host(self.allowed_hosts,self.public_report_base_url,self.healthcheck_host)
            if len(self.jwt_secret) < 48 or not self.database_url.startswith('postgresql'):
                raise ValueError('Production requires PostgreSQL and a 48+ character JWT_SECRET')
            if not self.public_report_base_url.startswith('https://') or not self.redis_url:
                raise ValueError('Production requires HTTPS PUBLIC_REPORT_BASE_URL and REDIS_URL')
            if self.development_payments or not Path(self.signing_key_path).is_file():
                raise ValueError('Production requires provisioned signing key; development payments prohibited')
            if self.app_env == 'production' and not self.s3_bucket:
                raise ValueError('Production requires private S3-compatible object storage')
            if self.hosted_sandbox and self.safepay_environment != 'sandbox':
                raise ValueError('Hosted sandbox requires test-mode payments')
            try:
                mfa_key = bytes.fromhex(self.mfa_encryption_key)
            except ValueError:
                raise ValueError('Production MFA_ENCRYPTION_KEY must be 64 hex characters') from None
            if len(mfa_key) != 32:
                raise ValueError('Production requires a 64-hex-character MFA_ENCRYPTION_KEY')
        return self


settings = Settings()
Path('runtime').mkdir(exist_ok=True)
if not settings.jwt_secret:
    import secrets
    secret_file = Path('runtime/dev-jwt-secret')
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(64))
    settings.jwt_secret = secret_file.read_text().strip()
