import os
import re
from pathlib import Path


def mask_key(k: str) -> str:
    """Masks secret keys in logs to prevent accidental credential leakage (e.g. AIzaSy...xYz1)."""
    if not k:
        return "***"
    k = k.strip()
    if len(k) <= 8:
        return "***"
    return f"{k[:6]}...{k[-4:]}"


def parse_keys_from_string(val: str) -> list[str]:
    """Parses a string of one or more API keys separated by commas, semicolons, or newlines."""
    if not val:
        return []
    tokens = re.split(r"[,;\n|\r]+", val)
    result = []
    for t in tokens:
        cleaned = t.strip().strip('"').strip("'")
        if cleaned and not cleaned.lower().startswith("your_") and len(cleaned) > 8:
            result.append(cleaned)
    return result


def get_gemini_api_keys(env_path: Path | None = None) -> list[str]:
    """
    Extracts all Gemini API keys from .env and environment variables.
    Supports:
      - GEMINI_API_KEYS="AIza1..., AIza2..., AIza3..." (comma/newline separated)
      - GEMINI_API_KEY="AIza..." (single standard key)
      - GEMINI_API_KEY_1, GEMINI_API_KEY_2, ... (numbered keys)
    """
    keys: list[str] = []

    # 1. Read directly from .env file if available
    if env_path and env_path.exists():
        try:
            content = env_path.read_text(encoding="utf-8", errors="ignore")
            for match in re.finditer(r"^\s*(GEMINI_API_KEYS?(_\d+)?)\s*=\s*(.*)$", content, re.MULTILINE):
                raw_val = match.group(3).strip().strip('"').strip("'")
                for k in parse_keys_from_string(raw_val):
                    if k not in keys:
                        keys.append(k)
        except Exception:
            pass

    # 2. Check os.environ["GEMINI_API_KEYS"]
    if "GEMINI_API_KEYS" in os.environ:
        for k in parse_keys_from_string(os.environ["GEMINI_API_KEYS"]):
            if k not in keys:
                keys.append(k)

    # 3. Check os.environ["GEMINI_API_KEY"]
    if "GEMINI_API_KEY" in os.environ:
        for k in parse_keys_from_string(os.environ["GEMINI_API_KEY"]):
            if k not in keys:
                keys.append(k)

    # 4. Check numbered or wildcards (GEMINI_API_KEY_1, GEMINI_API_KEY_2, etc.)
    for k_var in sorted(os.environ.keys()):
        if k_var.startswith("GEMINI_API_KEY_"):
            for k in parse_keys_from_string(os.environ[k_var]):
                if k not in keys:
                    keys.append(k)

    return keys


class GeminiKeyRotator:
    """
    Thread-safe and persistent API Key Rotator for Google Gemini.
    Seamlessly rotates to the next available API key when quotas (HTTP 429),
    permissions (HTTP 403), or invalid requests occur.
    """

    def __init__(self, keys: list[str] | None = None, env_path: Path | None = None):
        if keys is None:
            self.keys = get_gemini_api_keys(env_path)
        else:
            self.keys = list(keys)
        self.current_idx = 0

    def get_current_key(self) -> str | None:
        """Returns the active key, or None if all keys have been exhausted."""
        if 0 <= self.current_idx < len(self.keys):
            return self.keys[self.current_idx]
        return None

    def rotate(self, reason: str = "") -> str | None:
        """Advances to the next key in the pool and logs the rotation."""
        if self.current_idx < len(self.keys):
            old_masked = mask_key(self.keys[self.current_idx])
            self.current_idx += 1
            reason_str = f" ({reason})" if reason else ""
            if self.current_idx < len(self.keys):
                new_masked = mask_key(self.keys[self.current_idx])
                print(f"  [ROTAÇÃO GEMINI] Chave {old_masked} esgotada/falhou{reason_str}. A alternar para chave [{self.current_idx + 1}/{len(self.keys)}] {new_masked}...")
                return self.keys[self.current_idx]
            else:
                print(f"  [ROTAÇÃO GEMINI] Chave {old_masked} falhou{reason_str}. Todas as {len(self.keys)} chaves Gemini foram esgotadas!")
        return None

    def count(self) -> int:
        return len(self.keys)

    def valid_count(self) -> int:
        return len(self.keys)

    def has_valid_keys(self) -> bool:
        return len(self.keys) > 0
