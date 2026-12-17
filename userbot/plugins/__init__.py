"""Register all plugins. Readable order, nothing hidden."""
from . import afk_pm, assistant, core, fun_tools, moderation, system, youtube_vc


def register_all(ctx) -> None:
    core.register(ctx)
    system.register(ctx)
    afk_pm.register(ctx)
    moderation.register(ctx)
    fun_tools.register(ctx)
    youtube_vc.register(ctx)
    assistant.register_assistant(ctx)
