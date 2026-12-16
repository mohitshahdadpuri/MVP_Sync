"""MVP_Sync: Android target-SDK readiness scanner."""

__version__ = "0.1.0"

# The Google Play target API level that new app updates must meet.
# Kept as a single default so moving to the next yearly level is a one-line change;
# every command also takes --target-sdk.
DEFAULT_REQUIRED_TARGET_SDK = 36
