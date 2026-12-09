"""Send the answer to the user while the model writes it."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from agent.streaming import PlaceholderTail
from events.emitter import RunEmitter
from events.schema import TextBlock, TextDelta
from ports.errors import PortError
from ports.llm_client import ChatMessage, StreamEnd, StreamingLLMClient, TextChunk


@dataclass(frozen=True)
class StreamedText:
    # What the model wrote, as it wrote it (placeholders not restored).
    text: str
    # Zero when the stream gave no count.
    input_tokens: int
    output_tokens: int


async def stream_text(
    llm: StreamingLLMClient,
    messages: Sequence[ChatMessage],
    emitter: RunEmitter,
    restore: Callable[[str], str] | None,
    closing_note: Callable[[str], str],
) -> StreamedText:
    """One text block, filled piece by piece.

    `closing_note(text)` is asked once the model has finished and may return a last piece to
    append (a warning about its citations). If the stream breaks, the pieces already sent stay
    sent, the block is closed, and the error goes on to the caller.
    """
    tail = PlaceholderTail(restore)
    parts: list[str] = []
    end = StreamEnd(0, 0)
    async with emitter.block(TextBlock()) as block_id:
        try:
            async for piece in llm.stream(messages):
                if isinstance(piece, TextChunk):
                    parts.append(piece.text)
                    await _send(emitter, block_id, tail.feed(piece.text))
                else:
                    end = piece
        except PortError:
            # The held end is not part of a placeholder any more; show it, then fail.
            await _send(emitter, block_id, tail.flush())
            raise
        await _send(emitter, block_id, tail.flush())
        text = "".join(parts)
        await _send(emitter, block_id, closing_note(text))
    return StreamedText(text, end.input_tokens, end.output_tokens)


async def _send(emitter: RunEmitter, block_id: str, text: str) -> None:
    if text:
        await emitter.delta(block_id, TextDelta(text=text))
