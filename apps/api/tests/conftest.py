"""Default tests never read a developer's .env, so they stay on fake adapters."""

from app.config import Settings

Settings.model_config["env_file"] = None
# Fake runs must not write a usage ledger into the repository.
Settings.model_fields["usage_ledger_file"].default = None
Settings.model_rebuild(force=True)
