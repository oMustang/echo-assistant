"""Explicit runtime choice during migration. Never fall back after an error."""
def provider(settings):
    runtime = settings["runtime"]
    if runtime == "llamacpp":
        from .llamacpp import LlamaCpp
        return LlamaCpp()
    if runtime == "ollama":
        from .ollama import Ollama
        return Ollama()
    raise ValueError(f"Unsupported inference runtime: {runtime}")
