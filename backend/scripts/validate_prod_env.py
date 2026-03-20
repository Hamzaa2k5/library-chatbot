import argparse
import os
import re
from pathlib import Path
from urllib.parse import urlparse


REQUIRED_KEYS = [
    "APP_DOMAIN",
    "ACME_EMAIL",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "DJANGO_SECRET_KEY",
    "DJANGO_ALLOWED_HOSTS",
    "DJANGO_CORS_ALLOWED_ORIGINS",
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    "DJANGO_REQUIRE_POSTGRES",
    "DJANGO_EMAIL_BACKEND",
    "DJANGO_EMAIL_HOST",
    "DJANGO_EMAIL_PORT",
    "DJANGO_DEFAULT_FROM_EMAIL",
    "DJANGO_CACHE_URL",
    "CHATBOT_CONTEXT_CACHE_TTL_SECONDS",
    "ML_MODEL_VERSION",
    "ML_MODEL_PATH",
    "DRF_THROTTLE_ML_PREDICT",
    "DRF_THROTTLE_ML_CHAT",
    "CHATBOT_LLM_ENABLED",
    "CHATBOT_LLM_MODEL",
    "CHATBOT_LLM_TIMEOUT_SECONDS",
    "CHATBOT_LLM_MAX_OUTPUT_TOKENS",
    "OPENAI_BASE_URL",
]

PLACEHOLDER_PATTERNS = [
    re.compile(r"replace", re.IGNORECASE),
    re.compile(r"example\\.com", re.IGNORECASE),
    re.compile(r"changeme", re.IGNORECASE),
    re.compile(r"your[_-]", re.IGNORECASE),
]



def parse_env_file(path: Path):
    values = {}
    if not path.exists():
        raise FileNotFoundError(f"Env file not found: {path}")

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        values[key] = value
    return values


def is_placeholder(value: str):
    if not value:
        return True
    for pattern in PLACEHOLDER_PATTERNS:
        if pattern.search(value):
            return True
    return False


def validate(values):
    errors = []
    warnings = []

    for key in REQUIRED_KEYS:
        if not values.get(key):
            errors.append(f"Missing required value: {key}")

    for key in [
        "POSTGRES_PASSWORD",
        "DJANGO_SECRET_KEY",
        "DJANGO_EMAIL_HOST",
        "DJANGO_EMAIL_HOST_PASSWORD",
        "APP_DOMAIN",
        "ML_MODEL_PATH",
    ]:
        value = values.get(key, "")
        if value and is_placeholder(value):
            errors.append(f"Placeholder value detected: {key}")

    debug_value = values.get("DJANGO_DEBUG", "False").strip().lower()
    if debug_value in {"1", "true", "yes", "on"}:
        errors.append("DJANGO_DEBUG must be False in production")

    secret = values.get("DJANGO_SECRET_KEY", "")
    if secret and len(secret) < 50:
        errors.append("DJANGO_SECRET_KEY must be at least 50 characters")

    require_postgres = values.get("DJANGO_REQUIRE_POSTGRES", "True").strip().lower()
    if require_postgres not in {"1", "true", "yes", "on"}:
        warnings.append("DJANGO_REQUIRE_POSTGRES is not True")

    allowed_hosts = values.get("DJANGO_ALLOWED_HOSTS", "")
    if "localhost" in allowed_hosts or "127.0.0.1" in allowed_hosts:
        warnings.append("DJANGO_ALLOWED_HOSTS still contains localhost values")

    app_domain = values.get("APP_DOMAIN", "")
    if app_domain and "." not in app_domain:
        errors.append("APP_DOMAIN must be a valid domain")

    cors = values.get("DJANGO_CORS_ALLOWED_ORIGINS", "")
    csrf = values.get("DJANGO_CSRF_TRUSTED_ORIGINS", "")
    if cors and not cors.startswith("https://"):
        errors.append("DJANGO_CORS_ALLOWED_ORIGINS must use https://")
    if csrf and not csrf.startswith("https://"):
        errors.append("DJANGO_CSRF_TRUSTED_ORIGINS must use https://")

    port = values.get("DJANGO_EMAIL_PORT", "")
    if port:
        try:
            p = int(port)
            if p <= 0 or p > 65535:
                raise ValueError
        except ValueError:
            errors.append("DJANGO_EMAIL_PORT must be a valid TCP port")

    email_backend = values.get("DJANGO_EMAIL_BACKEND", "")
    email_host = values.get("DJANGO_EMAIL_HOST", "")
    if "smtp" in email_backend.lower() and not email_host:
        errors.append("SMTP backend requires DJANGO_EMAIL_HOST")

    cache_url = values.get("DJANGO_CACHE_URL", "")
    if cache_url:
        if not (cache_url.startswith("redis://") or cache_url.startswith("rediss://")):
            errors.append("DJANGO_CACHE_URL must use redis:// or rediss://")
    else:
        errors.append("Missing required value: DJANGO_CACHE_URL")

    ttl = values.get("CHATBOT_CONTEXT_CACHE_TTL_SECONDS", "")
    if ttl:
        try:
            ttl_val = int(ttl)
            if ttl_val <= 0:
                raise ValueError
        except ValueError:
            errors.append("CHATBOT_CONTEXT_CACHE_TTL_SECONDS must be a positive integer")

    llm_enabled = values.get("CHATBOT_LLM_ENABLED", "False").strip().lower() in {"1", "true", "yes", "on"}
    llm_timeout = values.get("CHATBOT_LLM_TIMEOUT_SECONDS", "")
    if llm_timeout:
        try:
            timeout_val = float(llm_timeout)
            if timeout_val <= 0:
                raise ValueError
        except ValueError:
            errors.append("CHATBOT_LLM_TIMEOUT_SECONDS must be a positive number")

    llm_max_tokens = values.get("CHATBOT_LLM_MAX_OUTPUT_TOKENS", "")
    if llm_max_tokens:
        try:
            tok_val = int(llm_max_tokens)
            if tok_val <= 0:
                raise ValueError
        except ValueError:
            errors.append("CHATBOT_LLM_MAX_OUTPUT_TOKENS must be a positive integer")

    openai_base_url = values.get("OPENAI_BASE_URL", "")
    if openai_base_url and not openai_base_url.startswith("https://"):
        errors.append("OPENAI_BASE_URL must use https://")

    if llm_enabled:
        openai_api_key = values.get("OPENAI_API_KEY", "")
        if not openai_api_key:
            errors.append("CHATBOT_LLM_ENABLED=True requires OPENAI_API_KEY")
        elif is_placeholder(openai_api_key):
            errors.append("Placeholder value detected: OPENAI_API_KEY")

    for key in ["DRF_THROTTLE_ML_PREDICT", "DRF_THROTTLE_ML_CHAT"]:
        value = values.get(key, "")
        if value and "/" not in value:
            errors.append(f"{key} must use DRF throttle syntax like '60/minute'")

    sso_keys = ["SSO_CLIENT_ID", "SSO_CLIENT_SECRET", "SSO_ISSUER_URL", "SSO_REDIRECT_URI"]
    any_sso = any(values.get(k) for k in ["SSO_CLIENT_ID", "SSO_CLIENT_SECRET", "SSO_ISSUER_URL"])
    if any_sso:
        for key in sso_keys:
            if not values.get(key):
                errors.append(f"SSO is partially configured. Missing: {key}")
        issuer = values.get("SSO_ISSUER_URL", "")
        if issuer:
            parsed = urlparse(issuer)
            if parsed.scheme != "https":
                errors.append("SSO_ISSUER_URL must use https")

    return errors, warnings


def main():
    parser = argparse.ArgumentParser(description="Validate production environment file")
    parser.add_argument("--env-file", default="deploy/.env.prod", help="Path to env file")
    args = parser.parse_args()

    env_file = Path(args.env_file)
    if not env_file.is_absolute():
        env_file = Path(__file__).resolve().parents[2] / env_file

    try:
        values = parse_env_file(env_file)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc))

    merged = dict(values)
    merged.update({k: v for k, v in os.environ.items() if k in merged or k in REQUIRED_KEYS})

    errors, warnings = validate(merged)

    print(f"[prod-env] file: {env_file}")
    if warnings:
        for item in warnings:
            print(f"[prod-env][warn] {item}")
    if errors:
        for item in errors:
            print(f"[prod-env][error] {item}")
        raise SystemExit(1)

    print("[prod-env] validation passed")


if __name__ == "__main__":
    main()
