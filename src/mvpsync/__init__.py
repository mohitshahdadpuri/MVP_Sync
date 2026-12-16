"""MVP_Sync: Android target-SDK readiness scanner."""

__version__ = "0.1.0"

# The target API level we check against by default: the next Google Play round.
# API 37 (Android 17) is expected around Aug 2027; Google has not announced it yet.
# Kept as a single default so moving to the next yearly level is a one-line change;
# every command also takes --target-sdk.
DEFAULT_REQUIRED_TARGET_SDK = 37
