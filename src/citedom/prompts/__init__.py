# ABOUTME: Prompt template loader using Jinja2 for all LLM prompts.
# ABOUTME: Provides load_prompt() to render templates from the prompts/ directory.

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

_PROMPTS_DIR = Path(__file__).parent

_env = Environment(
    loader=FileSystemLoader(_PROMPTS_DIR),
    autoescape=select_autoescape([]),
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


def load_prompt(template_name: str, **kwargs: object) -> str:
    """Load and render a Jinja2 prompt template.

    Args:
        template_name: Filename of the template (e.g. "strategy_eval.j2").
        **kwargs: Template variables to substitute.

    Returns:
        Rendered prompt string.
    """
    template = _env.get_template(template_name)
    return template.render(**kwargs)
