from __future__ import annotations

import io
import math
import struct
import wave
from array import array


class AudioFormatError(ValueError):
    pass


def wav_to_iflytek_pcm(content: bytes, target_rate: int = 16000) -> bytes:
    if len(content) < 12 or content[:4] != b"RIFF":
        raise AudioFormatError("讯飞 ASR 当前要求 WAV 音频，请重新录音或转换格式")
    try:
        with wave.open(io.BytesIO(content), "rb") as source:
            channels = source.getnchannels()
            sample_width = source.getsampwidth()
            sample_rate = source.getframerate()
            raw = source.readframes(source.getnframes())
    except (wave.Error, EOFError) as exc:
        raise AudioFormatError(f"WAV 解析失败：{exc}") from exc

    if sample_width != 2:
        raise AudioFormatError("目前仅支持 16-bit PCM WAV 音频")
    if channels not in (1, 2):
        raise AudioFormatError("目前仅支持单声道或双声道 WAV 音频")

    samples = list(struct.unpack(f"<{len(raw) // 2}h", raw))
    if channels == 2:
        samples = [
            int((samples[index] + samples[index + 1]) / 2)
            for index in range(0, len(samples), 2)
        ]

    if sample_rate != target_rate and samples:
        duration = len(samples) / sample_rate
        output_count = max(1, int(duration * target_rate))
        output: list[int] = []
        ratio = sample_rate / target_rate
        for index in range(output_count):
            source_position = index * ratio
            left = min(int(source_position), len(samples) - 1)
            right = min(left + 1, len(samples) - 1)
            fraction = source_position - left
            value = samples[left] * (1 - fraction) + samples[right] * fraction
            output.append(max(-32768, min(32767, int(value))))
        samples = output

    pcm = struct.pack(f"<{len(samples)}h", *samples)
    return normalize_pcm16(pcm)


def normalize_pcm16(
    pcm: bytes, target_rms: int = 1400, max_gain: float = 6.0
) -> bytes:
    if len(pcm) < 320:
        return pcm
    samples = array("h")
    samples.frombytes(pcm)
    if not samples:
        return pcm
    rms = math.sqrt(sum(value * value for value in samples) / len(samples))
    if rms < 20:
        return pcm
    gain = min(max_gain, target_rms / rms)
    if gain <= 1.35:
        return pcm
    normalized = array(
        "h",
        (
            max(-32768, min(32767, int(value * gain)))
            for value in samples
        ),
    )
    return normalized.tobytes()


def demo_tts_wav(text: str, duration_seconds: float = 0.6) -> bytes:
    """Generate a short audible confirmation tone for unconfigured demo mode."""
    del text
    sample_rate = 16000
    count = int(sample_rate * duration_seconds)
    frames = bytearray()
    for index in range(count):
        envelope = min(1.0, index / 400, (count - index) / 400)
        value = int(
            math.sin(2 * math.pi * 440 * index / sample_rate) * 5000 * envelope
        )
        frames.extend(struct.pack("<h", value))
    output = io.BytesIO()
    with wave.open(output, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(sample_rate)
        target.writeframes(bytes(frames))
    return output.getvalue()

