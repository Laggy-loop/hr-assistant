"""HR Assistant backend entrypoint (PLATFORM-STANDARDS §1)."""

from hr_assistant.api.app import create_app

app = create_app()
