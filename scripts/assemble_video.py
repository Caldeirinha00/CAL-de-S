import os
import re
import json
import wave
import subprocess
from pathlib import Path

# Monkeypatch av.open for PyAV 19 compatibility with faster-whisper
try:
    import av
    orig_av_open = av.open
    def patched_av_open(*args, **kwargs):
        kwargs.pop("metadata_errors", None)
        return orig_av_open(*args, **kwargs)
    av.open = patched_av_open
except Exception:
    pass

BASE_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = BASE_DIR / "media"
SHOTS_DIR = MEDIA_DIR / "shots"


def ensure_ffmpeg_in_path():
    extra_dirs = [
        Path.home() / "Downloads" / "bot_music" / "node_modules" / "ffmpeg-static",
        BASE_DIR / "node_modules" / "ffmpeg-static",
        Path("C:/ffmpeg/bin"),
        Path("C:/Program Files/ffmpeg/bin")
    ]
    path_parts = os.environ.get("PATH", "").split(os.pathsep)
    for d in extra_dirs:
        if d.exists() and str(d) not in path_parts:
            path_parts.insert(0, str(d))
    os.environ["PATH"] = os.pathsep.join(path_parts)


def get_audio_duration(wav_path: Path) -> float:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return max(1.0, frames / float(rate))
    except Exception:
        return 1.0


def build_soundtrack_and_cut_sfx(manifest: list, total_dur: float, out_bgm_sfx: Path):
    """
    Creates a studio-grade Dark Synth Heartbeat Pulse soundtrack + cinematic sub-thud impacts
    synced to the exact millisecond of every visual cut (ZERO static noise).
    """
    cut_times = []
    t = 0.0
    for item in manifest[:-1]:
        t += float(item["duration"])
        if t < total_dur - 0.2:
            cut_times.append(round(t, 3))

    # 1. Generate clean cinematic sub-thud impact WAV (deep 90Hz->35Hz pitch drop, 0.22s, zero white noise)
    thud_wav = SHOTS_DIR / "sfx_thud.wav"
    thud_expr = "0.7*sin(2*PI*(95*exp(-t*14))*t)*exp(-t*18)"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"aevalsrc={thud_expr}:s=48000:d=0.24",
            "-af", "lowpass=f=180",
            str(thud_wav)
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    # 2. Generate Dark Synth Tension Pulse BGM (clean minor-third warm pulse, zero hiss)
    bgm_wav = SHOTS_DIR / "dark_pulse_bgm.wav"
    pulse_expr = (
        "(0.28*sin(2*PI*65.4*t) + 0.18*sin(2*PI*98.0*t) + 0.10*sin(2*PI*130.8*t))"
        "*(0.55 + 0.45*sin(2*PI*2.2*t))"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"aevalsrc={pulse_expr}:s=48000:d={total_dur:.3f}",
            "-af", "lowpass=f=260,highpass=f=45",
            str(bgm_wav)
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    # 3. Place a crisp sub-thud on every visual cut timestamp and mix with the dark pulse BGM
    inputs = ["-i", str(bgm_wav)]
    filter_parts = ["[0:a]volume=0.14[bgm]"]
    mix_labels = ["[bgm]"]

    for idx, ct in enumerate(cut_times, start=1):
        delay_ms = int(ct * 1000)
        inputs.extend(["-i", str(thud_wav)])
        lbl = f"[s{idx}]"
        filter_parts.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume=0.32{lbl}")
        mix_labels.append(lbl)

    amix_str = f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:normalize=0[outa]"
    filter_complex = ";".join(filter_parts + [amix_str])

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", "[outa]", "-t", f"{total_dur:.3f}",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_bgm_sfx)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def master_full_audio(voice_wav: Path, bgm_sfx_wav: Path, out_master_wav: Path):
    """Mixes studio-EQ voiceover + Dark Pulse + Cut Impacts and masters to -14 LUFS."""
    filter_complex = (
        "[0:a]highpass=f=85,"
        "equalizer=f=150:width_type=o:width=1.2:g=3.0,"
        "equalizer=f=3800:width_type=o:width=1.4:g=2.5,"
        "acompressor=threshold=-16dB:ratio=3.0:attack=8:release=100[v];"
        "[v][1:a]amix=inputs=2:duration=first:weights=1.0 0.28,"
        "loudnorm=I=-14:TP=-1.2:LRA=9[final]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(voice_wav),
        "-i", str(bgm_sfx_wav),
        "-filter_complex", filter_complex,
        "-map", "[final]",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_master_wav)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def get_word_timestamps(wav_path: Path, script_text: str):
    script_words = [w for w in re.split(r"\s+", script_text.strip()) if w]
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(wav_path), word_timestamps=True)
        whisper_words = []
        for seg in segments:
            if seg.words:
                for w in seg.words:
                    tok = w.word.strip()
                    if tok:
                        whisper_words.append({"word": tok, "start": float(w.start), "end": float(w.end)})
        if whisper_words:
            return whisper_words
    except Exception as e:
        print(f"[assemble_video] Aviso Faster-Whisper ({e}). A usar sincronização proporcional...")

    total_dur = get_audio_duration(wav_path)
    step = total_dur / max(1, len(script_words))
    return [{"word": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(script_words)]


def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_viral_ass_subtitles(words: list, out_ass: Path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ViralImpact,Impact,88,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1.5,0,1,6,3,2,90,90,480,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header.strip()]
    chunk_size = 3

    for i in range(0, len(words), chunk_size):
        chunk = words[i:i + chunk_size]
        if not chunk:
            continue

        for active_idx, active_w in enumerate(chunk):
            t_start = format_ass_time(active_w["start"])
            t_end = format_ass_time(active_w["end"])

            rendered_tokens = []
            for j, w in enumerate(chunk):
                clean_tok = w["word"].upper()
                if j == active_idx:
                    rendered_tokens.append(r"{\c&H00FFFF&\fscx110\fscy110}" + clean_tok + r"{\c&HFFFFFF&\fscx100\fscy100}")
                else:
                    rendered_tokens.append(r"{\c&HFFFFFF&}" + clean_tok)

            pop_tag = r"{\fscx82\fscy82\t(0,60,\fscx106\fscy106)\t(60,115,\fscx100\fscy100)}" if active_idx == 0 else ""
            text_line = pop_tag + " ".join(rendered_tokens)
            lines.append(f"Dialogue: 0,{t_start},{t_end},ViralImpact,,0,0,0,,{text_line}")

    out_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ensure_ffmpeg_in_path()
    manifest_path = MEDIA_DIR / "scenes_manifest.json"
    script_path = MEDIA_DIR / "script_output.json"
    voice_path = MEDIA_DIR / "voiceover.wav"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    script_data = json.loads(script_path.read_text(encoding="utf-8"))

    # 1. Concatenate fast-cutting visual shots
    video_concat_txt = SHOTS_DIR / "video_concat.txt"
    video_concat_txt.write_text(
        "\n".join(f"file '{Path(item['video_path']).as_posix()}'" for item in manifest),
        encoding="utf-8"
    )
    merged_video = SHOTS_DIR / "merged_visuals.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(video_concat_txt), "-c", "copy", str(merged_video)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    # 2. Build Dark Synth Heartbeat + Cut Impact Thuds & Mix with Voiceover
    total_dur = get_audio_duration(voice_path)
    bgm_sfx_wav = SHOTS_DIR / "bgm_and_cuts.wav"
    mastered_audio = SHOTS_DIR / "voice_mastered.wav"

    print(f"[assemble_video] A sincronizar impactos sonoros nos {len(manifest)} cortes + pulso de tensão...")
    build_soundtrack_and_cut_sfx(manifest, total_dur, bgm_sfx_wav)
    master_full_audio(voice_path, bgm_sfx_wav, mastered_audio)

    # 3. Generate Karaoke Subtitles from clean voice track
    print("[assemble_video] A alinhar legendas Impact...")
    words = get_word_timestamps(voice_path, script_data["narration_full"])
    ass_path = MEDIA_DIR / "subtitles.ass"
    generate_viral_ass_subtitles(words, ass_path)

    # 4. Final encode
    final_mp4 = MEDIA_DIR / "final_output.mp4"
    ass_escaped = ass_path.as_posix().replace(":", r"\:")

    cmd = [
        "ffmpeg", "-y",
        "-i", str(merged_video),
        "-i", str(mastered_audio),
        "-vf", f"ass='{ass_escaped}'",
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-colorspace", "bt709",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-shortest",
        "-movflags", "+faststart",
        str(final_mp4)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[assemble_video] Vídeo final pronto: {final_mp4}")


if __name__ == "__main__":
    main()
