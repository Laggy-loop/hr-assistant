"""Feature registry (PLATFORM-STANDARDS §2.1): every feature is listed ONCE here.

The app factory mounts only features enabled in config/flags.yaml; adding a
feature never requires editing existing features.
"""

from __future__ import annotations

from hr_assistant.features.alerts.module import MODULE as alerts
from hr_assistant.features.qa.module import MODULE as qa
from hr_assistant.platform.registry import FeatureModule

ALL_MODULES: list[FeatureModule] = [qa, alerts]
# The _template feature is documentation, not a registered feature.
