import time
import requests
import logging
from jose import jwt, JWTError
from fastapi import HTTPException, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.config import settings

logger = logging.getLogger("readnum.security")
security_scheme = HTTPBearer(auto_error=False)

# Cache for Google's public certificates
_public_keys_cache = {}
_public_keys_expire_at = 0

GOOGLE_CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"

def get_google_public_keys():
    """
    Fetch Google's public certificates used for signing Firebase ID tokens.
    Implements a simple caching mechanism based on headers.
    """
    global _public_keys_cache, _public_keys_expire_at
    current_time = time.time()
    
    if _public_keys_cache and current_time < _public_keys_expire_at:
        return _public_keys_cache
        
    try:
        response = requests.get(GOOGLE_CERTS_URL)
        if response.status_code == 200:
            _public_keys_cache = response.json()
            
            # Read Cache-Control header to set expiration
            cache_control = response.headers.get("Cache-Control", "")
            max_age = 3600 # Default to 1 hour
            for part in cache_control.split(","):
                part = part.strip()
                if part.startswith("max-age="):
                    try:
                        max_age = int(part.split("=")[1])
                    except ValueError:
                        pass
            
            _public_keys_expire_at = current_time + max_age
            return _public_keys_cache
    except Exception as e:
        # Fallback to current cache if fetch fails
        if _public_keys_cache:
            return _public_keys_cache
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Could not retrieve authentication certificates: {str(e)}"
        )

def verify_firebase_token(token: str) -> dict:
    """
    Decodes and cryptographically verifies the Firebase ID token (JWT)
    against Google's public keys.
    """
    logger.info(f"Verifying token. Prefix: '{token[:20] if token else 'None'}...' (Length: {len(token) if token else 0})")
    try:
        # 1. Unverified decode to extract the Key ID (kid) from header
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get("kid")
        if not kid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token format: missing key ID (kid)."
            )
            
        # 2. Retrieve google public certificates
        public_keys = get_google_public_keys()
        
        # 3. Find the certificate corresponding to the kid
        cert_pem = public_keys.get(kid)
        if not cert_pem:
            # Maybe the cache is outdated, force refetch once
            global _public_keys_expire_at
            _public_keys_expire_at = 0
            public_keys = get_google_public_keys()
            cert_pem = public_keys.get(kid)
            
            if not cert_pem:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token: unknown signing certificate."
                )
        
        # 4. Verify signature, audience, and issuer
        project_id = settings.FIREBASE_PROJECT_ID
        expected_issuer = f"https://securetoken.google.com/{project_id}"
        
        # jose.jwt.decode can accept the PEM certificate string directly
        decoded_claims = jwt.decode(
            token,
            cert_pem,
            algorithms=["RS256"],
            audience=project_id,
            issuer=expected_issuer
        )
        
        # 5. Additional safety checks
        current_time = time.time()
        if decoded_claims.get("exp", 0) < current_time:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired."
            )
            
        return {
            "uid": decoded_claims.get("sub"),
            "email": decoded_claims.get("email"),
            "name": decoded_claims.get("name", decoded_claims.get("email", "User")),
        }
        
    except JWTError as je:
        logger.error(f"Firebase token signature verification failed: {str(je)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Signature verification failed: {str(je)}"
        )
    except HTTPException as he:
        logger.error(f"HTTPException in token verification: {he.detail}")
        raise
    except Exception as e:
        logger.error(f"Unexpected token verification error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token verification error: {str(e)}"
        )

def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security_scheme)) -> dict:
    """
    FastAPI dependency injection to require authentication on protected routes.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials are required (Bearer token)."
        )
        
    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization scheme must be Bearer."
        )
        
    return verify_firebase_token(credentials.credentials)
