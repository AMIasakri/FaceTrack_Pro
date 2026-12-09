"""Print production secrets for a trusted shell without writing them to disk."""

import secrets

print("POSTGRES_PASSWORD=" + secrets.token_hex(32))
print("REDIS_PASSWORD=" + secrets.token_hex(32))
print("JWT_SECRET_KEY=" + secrets.token_urlsafe(48))
