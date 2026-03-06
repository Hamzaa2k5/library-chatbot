# Production Readiness Checklist

## Environment and Security
- [ ] `DJANGO_DEBUG=False`
- [ ] Strong `DJANGO_SECRET_KEY`
- [ ] Correct `DJANGO_ALLOWED_HOSTS`
- [ ] Strict `DJANGO_CORS_ALLOWED_ORIGINS`
- [ ] `DJANGO_CSRF_TRUSTED_ORIGINS` configured
- [ ] Database credentials in secrets manager/env, not in repo

## Edge and TLS
- [ ] Domain DNS configured
- [ ] TLS certificates active
- [ ] Reverse proxy forwarding `X-Forwarded-Proto=https`
- [ ] Static/media routes verified

## Database and Backup
- [ ] Automated daily backups
- [ ] Restore drill tested
- [ ] Migration rollback strategy documented

## Monitoring and Alerting
- [ ] Error tracking enabled (4xx/5xx breakdown)
- [ ] Auth failure alerts (spike thresholds)
- [ ] API latency and error-rate dashboards
- [ ] Uptime health checks configured

## Release Safety
- [ ] Staging signoff complete
- [ ] Rollback artifact/tag ready
- [ ] On-call owner assigned for release window
