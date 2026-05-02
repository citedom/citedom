# Prompt Templates

The OSS package keeps only the prompt-loading framework and one simple example prompt.

## How it works

Templates are loaded via `load_prompt()` from `__init__.py`:

```python
from citedom.prompts import load_prompt

prompt = load_prompt(
    "example_summary.j2",
    domain="example.com",
    ai_visibility="42.0",
    pages_analyzed=1,
    strengths="Strong citations",
    weaknesses="Low structured data",
    site_type="general",
)
```

Variables use Jinja2 syntax: `{{ variable_name }}`. Standard Jinja2 features (conditionals, loops, filters) are available if needed.

## OSS inventory

| Template | Purpose | Variables |
|----------|---------|-----------|
| `example_summary.j2` | Example summary prompt used by OSS `--llm` mode | `domain`, `ai_visibility`, `pages_analyzed`, `strengths`, `weaknesses`, `site_type` |

## Commercial split

Commercial prompts for SWOT, uniqueness, competitor discovery, prioritization, and richer reports belong in `rest-api/src/analysis/prompts/`.
