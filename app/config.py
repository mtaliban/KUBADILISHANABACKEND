from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # MongoDB
    mongo_uri: str = "mongodb://admin:changeme@localhost:27017/kubadilishana_vituo?authSource=admin"

    # MQTT — self-hosted Mosquitto kwenye docker-compose yako mwenyewe.
    # (Hakuna cloud broker — kila kitu kinakaa kwenye backend/EC2 yako.)
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_use_tls: bool = False
    mqtt_client_prefix: str = "kv-backend"

    # Redis (cache)
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 3600

    # JWT
    jwt_secret: str = "change-me-in-production"
    jwt_alg: str = "HS256"
    jwt_expire_hours: int = 8760

    # CORS
    cors_origins: str = "http://localhost:3000,http://localhost:5173,https://exchangefrontend-c6tm.vercel.app,https://exchangefrontend-kubadilishana.vercel.app,https://esstranfer.com,http://13.51.176.163:3000"

    # Files
    csv_output_dir: str = "/app/csv_output"
    log_file: str = "/app/csv_output/backend.log"

    # Donations — manual verification flow.
    # Donors pay this mobile-money number (any network), then paste the SMS
    # confirmation on the donate page; the admin verifies and approves.
    donation_phone: str = "0763795801"
    payment_currency: str = "TZS"

    # Admin login — admins authenticate with email (never phone). The email
    # must be verified by code before admin access is granted.
    admin_email: str = "admin@kubadilishana.go.tz"

    # Email sending (OTP/2FA + email verification). Works with ANY SMTP
    # provider (Gmail app-password, MailerSend SMTP, Resend SMTP, Zoho, ...).
    # If unset, codes are logged to backend stdout (dev mode).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "Kubadilishana Vituo <no-reply@kubadilishana.go.tz>"
    smtp_use_tls: bool = True
    # Send-only API key (optional): if SMTP unset but this is set, use
    # MailerSend REST API (https://developers.mailersend.com) via httpx.
    mailersend_api_key: str = ""
    mailersend_from: str = "Kubadilishana Vituo <no-reply@kubadilishana.go.tz>"

    # Africa's Talking (https://africastalking.com) — SMS notifications kwa
    # watumiaji hasa wakiwa OFFLINE. Key: dashboard → Settings → API Key.
    # Ikiwa key haijawekwa → hakuna SMS inatuma (system inaendelea na
    # notifications za mfumo tu — haivunjiki).
    at_username: str = "Kubdportal"
    at_api_key: str = ""
    at_sender_id: str = "KUBADPORTAL"  # Sender ID iliyosajiliwa kwenye AT
    at_base_url: str = "https://api.africastalking.com"

    # Africa's Talking WhatsApp (chat.africastalking.com). HAITUMIKI kwa sasa:
    # namba ya WhatsApp haijaunganishwa kwenye akaunti ya AT, hivyo ujumbe
    # wote hutumwa kwa SMS tu. Fields zinabaki tayari kwa siku zijazo.
    at_wa_number: str = "+255627104501"
    at_wa_base_url: str = "https://chat.africastalking.com"

    # Tovuti ya mbele — inatumika kujenga link za SMS/WhatsApp (mfano link ya
    # "Nimepata mtu wa kubadilishana").
    public_web_url: str = "https://esstranfer.com"

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


settings = Settings()
