from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Modo demo (#22): graba y reproduce respuestas de IA y clima (ver app/ia/demo.py)
    demo: bool = False
    demo_cache_dir: str = "demo_cache"  # relativo a backend/

    # URLs base
    app_base_url: str = "http://localhost:3000"
    backend_base_url: str = "http://localhost:8000"
    cors_origins: str = ""  # orígenes CORS extra separados por coma (opcional, #53)

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "fotos"

    # Mistral AI
    mistral_api_key: str = ""
    mistral_vision_model: str = "mistral-medium-latest"
    mistral_text_model: str = "mistral-small-latest"

    # Visión: proveedores en orden de preferencia; si uno falla se usa el siguiente
    # Gemini es el único por defecto: Mistral responde 402 (billing_wallet_depleted) pese al crédito.
    # Para volver a usarlo: VISION_PROVIDERS=mistral,gemini
    vision_providers: str = "gemini"

    # Gemini (respaldo de visión, cobrado a los créditos de Google Cloud)
    gemini_api_key: str = ""
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    gemini_text_model: str = "gemini-3.5-flash-lite"  # redacción del resumen del oficio (#15)

    # Oficio PDF (#15)
    oficio_municipalidad: str = "Ilustre Municipalidad"

    # WhatsApp: "meta" (Cloud API, por defecto) o "twilio" (requiere cuenta Twilio pagada)
    whatsapp_provider: str = "meta"

    # WhatsApp (Meta WhatsApp Cloud API)
    whatsapp_token: str = ""  # token permanente de usuario del sistema
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = ""  # valida X-Hub-Signature-256
    whatsapp_verify_token: str = ""  # lo inventamos nosotros; se repite en la consola de Meta
    whatsapp_graph_version: str = "v25.0"

    # Twilio (voz; WhatsApp solo si WHATSAPP_PROVIDER=twilio)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_number: str = "whatsapp:+14155238886"
    twilio_voice_number: str = ""
    cuadrilla_whatsapp_phone: str = ""

    # ElevenLabs
    elevenlabs_api_key: str = ""
    elevenlabs_agent_id: str = ""
    elevenlabs_agent_phone_number_id: str = ""
    jefe_cuadrilla_phone: str = ""
    jefe_cuadrilla_empresa_id: int = 1
    tool_secret: str = ""
    admin_secret: str = ""
    gamificacion_secret: str = ""

    # Comuna asignada a los tickets que llegan por WhatsApp (demo: 1 = comuna del seed)
    comuna_id_por_defecto: int = 1
    comuna_nombre_por_defecto: str = ""

    # Nominatim (OpenStreetMap)
    nominatim_user_agent: str = "GuardaRed-HackInfraFuturo/0.1"


settings = Settings()
