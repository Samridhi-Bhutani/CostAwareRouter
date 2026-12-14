"""Text chunking that respects paragraph, sentence and word boundaries (words are never split)."""
from __future__ import annotations

from typing import List


def chunk_text(text: str, chunk_size: int = 450, overlap: int = 60) -> List[str]:
    """
    Chunks text into approximately chunk_size characters while strictly respecting 
    sentence and word boundaries so words are NEVER split across chunk boundaries.
    """
    chunks = []
    text = text.strip()
    if not text:
        return chunks
    
    text_len = len(text)
    start = 0

    while start < text_len:
        # Snap start to beginning of next word if not at 0 and pointing inside a word
        if start > 0 and start < text_len and not text[start].isspace() and not text[start - 1].isspace():
            next_space = text.find(' ', start)
            if next_space != -1 and next_space < start + 35:
                start = next_space + 1
            else:
                prev_space = text.rfind(' ', max(0, start - 35), start)
                if prev_space != -1:
                    start = prev_space + 1

        # Skip leading whitespace
        while start < text_len and text[start].isspace():
            start += 1
        if start >= text_len:
            break

        target_end = min(start + chunk_size, text_len)
        if target_end >= text_len:
            end = text_len
        else:
            # 1. Try finding paragraph break in upper window
            para_break = text.rfind('\n\n', start + int(chunk_size * 0.5), target_end)
            if para_break != -1:
                end = para_break + 2
            else:
                # 2. Try finding sentence end (. ! ? followed by space or newline) in window
                best_punct = -1
                for punct in ['. ', '.\n', '? ', '!\n', '! ']:
                    idx = text.rfind(punct, start + int(chunk_size * 0.5), target_end)
                    if idx > best_punct:
                        best_punct = idx + len(punct)
                
                if best_punct != -1:
                    end = best_punct
                else:
                    # 3. Try finding newline or semicolon
                    line_break = max(text.rfind('\n', start + int(chunk_size * 0.4), target_end),
                                     text.rfind('; ', start + int(chunk_size * 0.4), target_end))
                    if line_break != -1:
                        end = line_break + 1
                    else:
                        # 4. Fallback: snap to last whitespace before target_end (NEVER cut a word)
                        space_idx = text.rfind(' ', start + int(chunk_size * 0.3), target_end)
                        if space_idx != -1:
                            end = space_idx
                        else:
                            # Look forward for next space
                            next_sp = text.find(' ', target_end)
                            end = next_sp if next_sp != -1 else text_len

        chunk = text[start:end].strip()
        if len(chunk) >= 30:
            chunks.append(chunk)

        if end >= text_len:
            break

        # Calculate next start with overlap, snapping to a clean word boundary
        proposed_start = max(start + 1, end - overlap)
        if proposed_start < end:
            space_pos = text.rfind(' ', max(start, proposed_start - 35), proposed_start)
            if space_pos != -1 and space_pos >= start:
                start = space_pos + 1
            else:
                next_sp = text.find(' ', proposed_start, min(end, proposed_start + 35))
                start = next_sp + 1 if next_sp != -1 else proposed_start
        else:
            start = end

    return chunks
