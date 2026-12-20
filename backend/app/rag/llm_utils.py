
"""
Utilities for handling LLM response content.

Supports:
- Plain string responses.
- Lists of text blocks.
- Dictionary-based content blocks.
- LangChain-style content objects.
- Preserving Markdown formatting and newline characters.
"""


def content_to_text(content) -> str:
    """
    Convert LLM response content into a plain string.

    Important:
    - Preserve Markdown syntax.
    - Preserve newline characters.
    - Do not normalize whitespace.
    - Do not remove bullet points or headings.

    Args:
        content: LLM response content.

    Returns:
        Extracted text as a string.
    """

    if content is None:
        return ""

    # Case 1: Already a string.
    if isinstance(content, str):
        return content

    # Case 2: List of content blocks.
    if isinstance(content, list):

        parts = []

        for block in content:

            if block is None:
                continue

            # Plain text block.
            if isinstance(block, str):
                parts.append(block)
                continue

            # Dictionary-based content block.
            if isinstance(block, dict):

                block_type = block.get("type", "text")

                if block_type == "text":

                    text = block.get("text", "")

                    if isinstance(text, str):
                        parts.append(text)

                    elif text is not None:
                        parts.append(str(text))

                continue

            # Object-based content block.
            text = getattr(block, "text", None)

            if isinstance(text, str):
                parts.append(text)

        # Join without modifying original formatting.
        return "".join(parts)

    # Case 3: Other objects.
    text = getattr(content, "text", None)

    if isinstance(text, str):
        return text

    return str(content)


