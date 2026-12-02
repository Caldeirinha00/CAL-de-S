import os
import re
import sys
import json
import wave
import math
import base64
import random
import asyncio
import urllib.parse
import subprocess
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = BASE_DIR / "media"
SHOTS_DIR = MEDIA_DIR / "shots"
ENV_PATH = BASE_DIR / ".env"

MEDIA_DIR.mkdir(parents=True, exist_ok=True)
SHOTS_DIR.mkdir(parents=True, exist_ok=True)


def ensure_ffmpeg_in_path():
    """Automatically adds ffmpeg / ffprobe candidates to PATH."""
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


def load_api_keys() -> list[str]:
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip().strip('"').strip("'")
    keys = []
    for k, v in os.environ.items():
        if "GEMINI_API_KEY" in k.upper() or "GOOGLE_API_KEY" in k.upper():
            for part in re.split(r"[,;\s]+", v):
                part = part.strip()
                if part and len(part) > 15 and not part.endswith("..."):
                    keys.append(part)
    return list(dict.fromkeys(keys))


def is_valid_image_bytes(data: bytes) -> bool:
    if not data or len(data) < 12000:
        return False
    return (
        data[:3] == b"\xff\xd8\xff"
        or data[:8] == b"\x89PNG\r\n\x1a\n"
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def try_hf_video_animatediff(prompt: str, out_mp4: Path, duration: float) -> bool:
    """Attempts to generate a real moving AI video MP4 via public Hugging Face AnimateDiff-Lightning Space."""
    try:
        base_url = "https://bytedance-animatediff-lightning.hf.space"
        call_url = f"{base_url}/gradio_api/call/generate_video"
        styled = f"{prompt}, 3d medical cutaway animation, Zack D Films style, dynamic motion, octane render"
        payload = {"data": [styled, "epiCRealism", 4, 1.2]}
        r = requests.post(call_url, json=payload, timeout=10)
        if r.status_code != 200:
            return False
        event_id = r.json().get("event_id")
        if not event_id:
            return False

        with requests.get(f"{call_url}/{event_id}", stream=True, timeout=28) as sr:
            for line in sr.iter_lines(decode_unicode=True):
                if line and line.startswith("data:"):
                    parsed = json.loads(line[5:].strip())
                    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                        vid_info = parsed[0].get("video") or parsed[0]
                        vid_url = vid_info.get("url") if isinstance(vid_info, dict) else None
                        if vid_url:
                            vr = requests.get(vid_url, timeout=20)
                            if len(vr.content) > 25000:
                                raw_mp4 = out_mp4.with_suffix(".raw.mp4")
                                raw_mp4.write_bytes(vr.content)
                                # Scale & conform to 1080x1920 30fps with exact shot duration
                                cmd = [
                                    "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(raw_mp4),
                                    "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
                                    "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(out_mp4)
                                ]
                                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                                raw_mp4.unlink(missing_ok=True)
                                return True
    except Exception:
        pass
    return False


def try_gemini_image_rotated(prompt: str, api_keys: list[str]) -> bytes | None:
    models = ["gemini-2.5-flash-image", "gemini-3.1-flash-image", "gemini-3-pro-image"]
    for key in api_keys:
        for m in models:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={key}"
                payload = {
                    "contents": [{"parts": [{"text": f"Generate a vertical 9:16 3D cutaway render, no text: {prompt}"}]}],
                    "generationConfig": {"responseModalities": ["IMAGE"]}
                }
                r = requests.post(url, json=payload, timeout=25)
                if r.status_code == 200:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    for p in parts:
                        if "inlineData" in p:
                            img_bytes = base64.b64decode(p["inlineData"]["data"])
                            if is_valid_image_bytes(img_bytes):
                                return img_bytes
            except Exception:
                continue
    return None


def try_pollinations_flux(prompt: str, seed: int) -> bytes | None:
    encoded = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1344&seed={seed}&model=flux&nologo=true"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"
    }
    try:
        r = requests.get(url, headers=headers, timeout=25)
        if r.status_code == 200 and is_valid_image_bytes(r.content):
            return r.content
    except Exception:
        pass
    return None


def try_hf_flux_schnell(prompt: str) -> bytes | None:
    spaces = [
        "https://black-forest-labs-flux-1-schnell.hf.space",
        "https://multimodalart-flux-1-merged.hf.space"
    ]
    for base_url in spaces:
        try:
            call_url = f"{base_url}/gradio_api/call/infer"
            payload = {"data": [prompt, random.randint(1, 9999999), True, 768, 1344, 4]}
            r = requests.post(call_url, json=payload, timeout=15)
            if r.status_code != 200:
                continue
            event_id = r.json().get("event_id")
            if not event_id:
                continue
            with requests.get(f"{call_url}/{event_id}", stream=True, timeout=40) as sr:
                for line in sr.iter_lines(decode_unicode=True):
                    if line and line.startswith("data:"):
                        try:
                            parsed = json.loads(line[5:].strip())
                            if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                                img_url = parsed[0].get("url")
                                if img_url:
                                    ir = requests.get(img_url, timeout=20)
                                    if is_valid_image_bytes(ir.content):
                                        return ir.content
                        except Exception:
                            continue
        except Exception:
            continue
    return None


def fetch_3d_render(prompt: str, out_img: Path, api_keys: list[str], fallback_img: Path | None = None):
    styled = (
        f"{prompt}, 3D cutaway anatomical engineering animation, Zack D Films style, "
        f"dark studio background, dramatic rim lighting, Octane Render, Cinema4D, 8k, no text"
    )
    # 1. Try Gemini Image API
    img_bytes = try_gemini_image_rotated(styled, api_keys)
    if img_bytes:
        out_img.write_bytes(img_bytes)
        print("  [OK] Imagem 3D gerada via Gemini Image!")
        return

    # 2. Try Pollinations Flux
    seed = random.randint(10000, 9999999)
    img_bytes = try_pollinations_flux(styled, seed)
    if img_bytes:
        out_img.write_bytes(img_bytes)
        print("  [OK] Imagem 3D gerada via Pollinations Flux!")
        return

    # 3. Try Hugging Face Flux.1-schnell
    img_bytes = try_hf_flux_schnell(styled)
    if img_bytes:
        out_img.write_bytes(img_bytes)
        print("  [OK] Imagem 3D gerada via HF Flux.1-Schnell!")
        return

    # 4. If scene's primary image exists: create dynamic macro crop
    if fallback_img and fallback_img.exists():
        cmd = [
            "ffmpeg", "-y", "-i", str(fallback_img),
            "-vf", "crop=iw*0.72:ih*0.72:iw*0.14:ih*0.10,scale=1080:1920,eq=contrast=1.08:saturation=1.15",
            str(out_img)
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("  [OK] Corte macro 3D gerado a partir do plano anterior!")
        return

    # 5. Check any existing 3D render in SHOTS_DIR
    existing = sorted(list(SHOTS_DIR.glob("*.jpg")), key=lambda p: p.stat().st_mtime, reverse=True)
    if existing:
        source_img = existing[0]
        cmd = [
            "ffmpeg", "-y", "-i", str(source_img),
            "-vf", "crop=iw*0.80:ih*0.80:iw*0.10:ih*0.10,scale=1080:1920,eq=contrast=1.05:saturation=1.10",
            str(out_img)
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [OK] Macro 3D derivado de {source_img.name}!")
        return

    raise RuntimeError(f"Não foi possível gerar imagem 3D para: {prompt[:50]}")


def render_dynamic_handheld_shot(img_path: Path, out_mp4: Path, duration: float, direction: str):
    """
    Replaces boring zoom-in/zoom-out with:
    1. Initial whip-impact camera shake on the cut (first 0.18s)
    2. Diagonal parallax pan + subtle handheld organic camera drift (sine/cosine motion)
    3. Subtle flash-in on frame 1 so every cut feels physical and dynamic
    """
    fps = 30
    frames = max(12, int(math.ceil(duration * fps)))

    if direction == "pan_right":
        z_expr = "1.18+0.0006*on"
        x_expr = "iw*0.02 + (iw*0.12)*(on/{f}) + 8*sin(on*0.35)*exp(-on*0.12)".format(f=frames)
        y_expr = "ih/2-(ih/zoom/2) + 6*cos(on*0.25)"
    elif direction == "pan_left":
        z_expr = "1.20+0.0005*on"
        x_expr = "iw*0.14 - (iw*0.12)*(on/{f}) + 8*sin(on*0.35)*exp(-on*0.12)".format(f=frames)
        y_expr = "ih/2-(ih/zoom/2) + 6*sin(on*0.25)"
    elif direction == "zoom_out":
        z_expr = "if(eq(on,1),1.32,max(1.06,zoom-0.0045))"
        x_expr = "iw/2-(iw/zoom/2) + 12*sin(on*0.45)*exp(-on*0.15) + 4*sin(on*0.15)"
        y_expr = "ih/2-(ih/zoom/2) + 10*cos(on*0.45)*exp(-on*0.15)"
    else:  # Fast punch-in with impact shake
        z_expr = "min(1.06+0.0048*on,1.34)"
        x_expr = "iw/2-(iw/zoom/2) + 14*sin(on*0.5)*exp(-on*0.16) + 4*cos(on*0.18)"
        y_expr = "ih/2-(ih/zoom/2) + 12*cos(on*0.5)*exp(-on*0.16)"

    zp = f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s=1080x1920:fps={fps}"

    vf = (
        f"scale=2160:3840:force_original_aspect_ratio=increase,"
        f"crop=2160:3840,"
        f"{zp},"
        f"fade=t=in:st=0:d=0.08:c=white,"
        f"eq=contrast=1.08:saturation=1.16,"
        f"vignette=PI/5,"
        f"format=yuv420p"
    )

    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", str(img_path),
        "-vf", vf, "-t", f"{duration:.3f}", "-r", str(fps),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


async def synthesize_tight_scene_voice(text: str, out_wav: Path):
    """Generates punchy neural narration (+13% speed) with multi-voice retry + local Kokoro fallback, then trims silence."""
    import edge_tts
    tmp_mp3 = out_wav.with_suffix(".mp3")
    raw_wav = out_wav.with_suffix(".raw.wav")
    tmp_mp3.unlink(missing_ok=True)
    raw_wav.unlink(missing_ok=True)

    voices = [
        "en-US-AndrewMultilingualNeural",
        "en-US-BrianNeural",
        "en-US-ChristopherNeural",
        "en-US-GuyNeural",
    ]
    audio_source = None

    for round_idx in range(2):
        for v in voices:
            try:
                communicate = edge_tts.Communicate(text, voice=v, rate="+13%")
                await communicate.save(str(tmp_mp3))
                if tmp_mp3.exists() and tmp_mp3.stat().st_size > 1000:
                    audio_source = tmp_mp3
                    break
            except Exception:
                await asyncio.sleep(0.5)
        if audio_source:
            break
        await asyncio.sleep(0.8)

    if audio_source is None:
        # Local Kokoro-82M neural voice fallback (100% offline, never fails on websocket drops)
        models_dir = BASE_DIR / "scripts" / "models" / "kokoro"
        model_p = models_dir / "kokoro-v0_19.onnx"
        voices_p = models_dir / "voices.bin"
        if model_p.exists() and voices_p.exists():
            print("  [TTS Fallback] edge-tts indisponível no momento; a usar voz neural local Kokoro-82M (am_adam)...")
            from kokoro_onnx import Kokoro
            import soundfile as sf
            kokoro = Kokoro(str(model_p), str(voices_p))
            samples, sr = kokoro.create(text, voice="am_adam", speed=1.12, lang="en-us")
            sf.write(str(raw_wav), samples, sr)
            audio_source = raw_wav
        else:
            raise RuntimeError("Falha no edge-tts e modelo local Kokoro não encontrado.")

    # Convert and strip dead silence at both edges so pacing is fast and breathless
    trim_filter = (
        "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-42dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-42dB,"
        "areverse"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(audio_source), "-af", trim_filter, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    tmp_mp3.unlink(missing_ok=True)
    raw_wav.unlink(missing_ok=True)


def get_audio_duration(wav_path: Path) -> float:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return max(1.0, frames / float(rate))
    except Exception:
        return 1.0


def main():
    ensure_ffmpeg_in_path()
    api_keys = load_api_keys()

    script_path = MEDIA_DIR / "script_output.json"
    script_data = json.loads(script_path.read_text(encoding="utf-8"))
    scenes = script_data["scenes"]

    manifest = []
    audio_concat_list = []
    directions_cycle = ["zoom_in", "pan_right", "zoom_out", "pan_left"]

    local_enabled = os.environ.get("LOCAL_VIDEO_ENABLED", "false").lower() in ("true", "1", "yes")
    local_mode = os.environ.get("LOCAL_VIDEO_MODE", "all").strip().lower()

    # Ensure every scene has 3 shots and pre-encode prompts ONCE if local GPU video is active
    all_local_prompts = []
    for scene in scenes:
        shots = scene.get("shots", [])
        if len(shots) < 3:
            while len(shots) < 3:
                shots.append({
                    "type": "detail",
                    "direction": directions_cycle[len(shots) % 4],
                    "prompt": f"Extreme macro 3D cutaway detail of {shots[0]['prompt']}"
                })
        scene["shots"] = shots
        if local_enabled:
            for idx, sh in enumerate(shots, start=1):
                if local_mode == "all" or idx == 1:
                    all_local_prompts.append(sh["prompt"])

    if local_enabled and all_local_prompts:
        try:
            from local_video_generator import preencode_local_prompts
            preencode_local_prompts(all_local_prompts)
        except Exception as e:
            print(f"[GPU Aviso] Pré-codificação de prompts ignorada ({e}).")

    print(f"[generate_visuals] A processar {len(scenes)} cenas rápidas (cortes ~1.5s + movimento dinâmico)...")

    for scene in scenes:
        n = scene["n"]
        narration = scene["narration"].strip()
        scene_wav = SHOTS_DIR / f"scene_{n:02d}.wav"

        asyncio.run(synthesize_tight_scene_voice(narration, scene_wav))
        scene_dur = get_audio_duration(scene_wav)
        audio_concat_list.append(scene_wav)

        shots = scene["shots"]
        shot_dur = scene_dur / len(shots)
        primary_scene_img = None
        primary_scene_video = None

        for idx, shot in enumerate(shots, start=1):
            shot_id = f"scene_{n:02d}_shot_{idx:02d}"
            img_path = SHOTS_DIR / f"{shot_id}.jpg"
            mp4_path = SHOTS_DIR / f"{shot_id}.mp4"
            direction = shot.get("direction") or directions_cycle[(n + idx) % 4]

            print(f"[Cena {n} | Corte {idx}/{len(shots)}] ({shot_dur:.2f}s | {direction}) -> {shot['prompt'][:58]}...")

            # 1. Try local GPU video generation (RTX 5060) if LOCAL_VIDEO_ENABLED=true in .env
            used_ai_video = False
            if local_enabled:
                try:
                    from local_video_generator import generate_local_shot_video, create_dynamic_subclip
                    if local_mode == "all":
                        used_ai_video = generate_local_shot_video(shot["prompt"], mp4_path, shot_dur)
                        if used_ai_video:
                            print("  [OK] Vídeo IA gerado localmente na NVIDIA RTX 5060!")
                    elif idx == 1:
                        hero_mp4 = SHOTS_DIR / f"scene_{n:02d}_hero.mp4"
                        hero_dur = min(3.5, max(2.6, scene_dur * 0.65))
                        used_ai_video = generate_local_shot_video(
                            shot["prompt"], mp4_path, shot_dur, hero_out=hero_mp4, hero_duration=hero_dur
                        )
                        if used_ai_video:
                            primary_scene_video = hero_mp4
                            print("  [OK] Vídeo IA principal gerado na RTX 5060 (interpolado a 30fps)!")
                    elif primary_scene_video is not None:
                        used_ai_video = create_dynamic_subclip(primary_scene_video, mp4_path, shot_dur, idx, direction)
                        if used_ai_video:
                            print("  [OK] Sub-corte deslizante 30fps extraído do vídeo IA da cena!")
                except Exception as e:
                    print(f"  [GPU Aviso] Falha na geração local ({e}). A reverter para motor rápido...")

            # 2. Try cloud AnimateDiff on opening hook if local GPU is not active
            if not used_ai_video and n == 1 and idx == 1:
                used_ai_video = try_hf_video_animatediff(shot["prompt"], mp4_path, shot_dur)
                if used_ai_video:
                    print("  [OK] Vídeo 3D animado real gerado via AnimateDiff-Lightning!")

            # 3. Fallback to fast 3D render + handheld motion
            if not used_ai_video:
                fetch_3d_render(shot["prompt"], img_path, api_keys, fallback_img=primary_scene_img)
                if primary_scene_img is None and img_path.exists():
                    primary_scene_img = img_path
                render_dynamic_handheld_shot(img_path, mp4_path, shot_dur, direction)

            manifest.append({
                "scene": n,
                "shot": idx,
                "duration": round(shot_dur, 3),
                "direction": direction,
                "video_path": str(mp4_path)
            })

    concat_txt = SHOTS_DIR / "audio_concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in audio_concat_list), encoding="utf-8")

    master_wav = MEDIA_DIR / "voiceover.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:a", "pcm_s16le", str(master_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    manifest_path = MEDIA_DIR / "scenes_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[generate_visuals] Concluído! {len(manifest)} cortes dinâmicos renderizados.")


if __name__ == "__main__":
    main()
