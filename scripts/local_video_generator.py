#!/usr/bin/env python3
"""
local_video_generator.py - High-Performance Local AI Video Generation for NVIDIA RTX 5060 (8GB VRAM)

Optimized 2-Phase Architecture for 8GB VRAM + 24GB System RAM:
1. Phase 1 (Text Encoding):
   - Loads ONLY the text encoder (UMT5-XXL / T5-XXL) with CPU offloading, encodes all prompts
     into cached embeddings, and immediately frees the ~11GB text encoder from RAM.
2. Phase 2 (GPU Diffusion):
   - Loads ONLY the 3D DiT transformer (with FP8 layerwise casting) + VAE (with tiling).
   - Fits comfortably in ~4.5-5.5 GB VRAM on the RTX 5060 (no slow PCIe step swapping).
   - Caches the diffusion pipeline in memory across all shots in the run.
3. Supported Engines:
   - wan2.1 (default): Wan-AI/Wan2.1-T2V-1.3B-Diffusers (best quality & coherence for 8GB VRAM)
   - ltx_video: Lightricks/LTX-Video (faster iteration alternative)
   - comfyui: Local ComfyUI REST API if running at COMFYUI_URL
"""

import os
import gc
import sys
import json
import time
import math
import argparse
import subprocess
from pathlib import Path

# Maximize HuggingFace Hub download throughput via Xet high performance transfer
os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

BASE_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = BASE_DIR / "media"
SHOTS_DIR = MEDIA_DIR / "shots"
ENV_PATH = BASE_DIR / ".env"

MEDIA_DIR.mkdir(parents=True, exist_ok=True)
SHOTS_DIR.mkdir(parents=True, exist_ok=True)

NEGATIVE_PROMPT_DEFAULT = (
    "Bright tones, overexposed, static, blurred details, subtitles, style, works, paintings, "
    "images, static, overall gray, worst quality, low quality, JPEG compression residue, ugly, "
    "incomplete, extra fingers, poorly drawn hands, poorly drawn faces, deformed, disfigured, "
    "misshapen limbs, fused fingers, still picture, messy background, watermark, text, logo"
)

# In-process caches so models and prompt embeddings are reused across shots
_PROMPT_CACHE: dict[str, tuple] = {}
_DIFFUSION_PIPE_CACHE: dict[str, object] = {}


def ensure_ffmpeg_in_path():
    """Ensures bundled ffmpeg static binary is in PATH for standalone invocations."""
    extra_dirs = [
        Path.home() / "Downloads" / "bot_music" / "node_modules" / "ffmpeg-static",
        BASE_DIR / "node_modules" / "ffmpeg-static",
        Path("C:/ffmpeg/bin"),
        Path("C:/Program Files/ffmpeg/bin"),
    ]
    path_parts = os.environ.get("PATH", "").split(os.pathsep)
    for d in extra_dirs:
        if d.exists() and str(d) not in path_parts:
            path_parts.insert(0, str(d))
    os.environ["PATH"] = os.pathsep.join(path_parts)


def load_env():
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def is_ac_power_connected() -> bool:
    """Checks Windows AC power status (PowerOnline). Returns True if plugged in or unknown."""
    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-WmiObject -Class BatteryStatus -Namespace root\\wmi -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty PowerOnline)"
            ],
            capture_output=True, text=True, timeout=4
        )
        out = res.stdout.strip().lower()
        if out == "false":
            return False
        return True
    except Exception:
        return True


def is_local_gpu_ready() -> tuple[bool, str]:
    """Checks if NVIDIA RTX GPU, CUDA, and AC power (if required) are ready."""
    require_ac = os.environ.get("LOCAL_REQUIRE_AC_POWER", "true").lower() in ("true", "1", "yes")
    if require_ac and not is_ac_power_connected():
        return False, "Portátil na bateria (LOCAL_REQUIRE_AC_POWER=true). Liga o cabo de energia."

    try:
        res = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free,power.draw,power.limit",
                "--format=csv,noheader,nounits"
            ],
            capture_output=True, text=True, check=True, timeout=5
        )
        parts = [p.strip() for p in res.stdout.strip().split(",")]
        if len(parts) >= 5:
            name, mem_tot, mem_free, pwr_draw, pwr_lim = parts[:5]
            info = f"{name} | VRAM: {mem_free}/{mem_tot} MiB livres | Energia: {pwr_draw}/{pwr_lim} W"
        else:
            info = res.stdout.strip()
    except Exception as e:
        return False, f"NVIDIA GPU / nvidia-smi não detetada ({e})"

    try:
        import torch
        if not torch.cuda.is_available():
            return False, f"PyTorch sem suporte CUDA ativo ({info})"
    except ImportError:
        return False, f"PyTorch ainda não instalado no .venv ({info})"

    return True, info


def _cleanup_memory():
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except Exception:
        pass


def _style_video_prompt(prompt: str) -> str:
    return (
        f"Dynamic 3D CGI animation video with active camera movement and dramatic physical motion: {prompt}. "
        f"Zack D Films 3D cutaway animation, dark studio background, dramatic volumetric rim light, "
        f"rapid pulsing action, fluid particles moving, glossy 3D textures, smooth cinematic camera orbit, no text."
    )


def generate_video_comfyui(prompt: str, out_mp4: Path, duration: float, comfy_url: str = "http://127.0.0.1:8188") -> bool:
    """Checks if a local ComfyUI server is reachable and dispatches only if configured."""
    import urllib.request
    try:
        req = urllib.request.Request(f"{comfy_url}/system_stats", headers={"User-Agent": "PERNA-Auto"})
        with urllib.request.urlopen(req, timeout=2) as resp:
            if resp.status != 200:
                return False
    except Exception:
        return False
    # ComfyUI custom workflow JSON can be plugged here if the user adopts ComfyUI
    return False


def _preencode_wan_prompts(prompts: list[str], model_id: str):
    """Phase 1 for Wan2.1: Loads UMT5-XXL (4-bit BNB on GPU if available), encodes prompts, and frees RAM/VRAM."""
    import torch
    from diffusers import WanPipeline

    styled_list = [_style_video_prompt(p) for p in prompts]
    missing = [s for s in styled_list if (model_id, s) not in _PROMPT_CACHE]
    if not missing:
        return

    t0 = time.time()
    enc_pipe = None
    used_4bit = False

    try:
        from transformers import UMT5EncoderModel, AutoTokenizer, BitsAndBytesConfig
        free_vram_gb = torch.cuda.mem_get_info(0)[0] / (1024 ** 3)
        if free_vram_gb >= 5.9:
            print(f"  [Wan2.1 Fase 1/2] A carregar UMT5-XXL 4-bit (NF4) na RTX 5060 para {len(missing)} prompt(s)...")
            bnb_cfg = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.bfloat16,
                bnb_4bit_quant_type="nf4",
            )
            tok = AutoTokenizer.from_pretrained(model_id, subfolder="tokenizer")
            enc_4bit = UMT5EncoderModel.from_pretrained(
                model_id,
                subfolder="text_encoder",
                quantization_config=bnb_cfg,
                dtype=torch.bfloat16,
                device_map="cuda:0",
            )
            enc_pipe = WanPipeline.from_pretrained(
                model_id,
                text_encoder=enc_4bit,
                tokenizer=tok,
                transformer=None,
                vae=None,
                dtype=torch.bfloat16,
            )
            used_4bit = True
    except Exception as e:
        print(f"  [Wan2.1 Fase 1/2] Aviso quantização 4-bit ({e}), a usar sequential offload...")
        enc_pipe = None

    if enc_pipe is None:
        print(f"  [Wan2.1 Fase 1/2] A codificar {len(missing)} prompt(s) no UMT5-XXL (offload)...")
        enc_pipe = WanPipeline.from_pretrained(
            model_id,
            transformer=None,
            vae=None,
            dtype=torch.bfloat16,
        )
        enc_pipe.enable_sequential_cpu_offload()

    with torch.no_grad():
        for sp in missing:
            p_emb, n_emb = enc_pipe.encode_prompt(
                prompt=sp,
                negative_prompt=NEGATIVE_PROMPT_DEFAULT,
                do_classifier_free_guidance=True,
                num_videos_per_prompt=1,
                max_sequence_length=226,
                device=torch.device("cuda"),
                dtype=torch.bfloat16,
            )
            _PROMPT_CACHE[(model_id, sp)] = (p_emb.detach().cpu(), n_emb.detach().cpu())

    del enc_pipe
    _cleanup_memory()
    mode_tag = "4-bit GPU" if used_4bit else "bf16 offload"
    print(f"  [Wan2.1 Fase 1/2] {len(missing)} prompt(s) codificados ({mode_tag}) e UMT5-XXL libertado em {time.time() - t0:.1f}s.")


def _get_wan_diffusion_pipeline(model_id: str):
    """Phase 2 for Wan2.1: Loads native bfloat16 1.3B Transformer + FirstBlockCache + tiled VAE onto GPU."""
    if model_id in _DIFFUSION_PIPE_CACHE:
        return _DIFFUSION_PIPE_CACHE[model_id]

    import torch
    from diffusers import AutoencoderKLWan, WanPipeline, WanTransformer3DModel
    from diffusers.schedulers.scheduling_unipc_multistep import UniPCMultistepScheduler

    use_fp8_cast = os.environ.get("LOCAL_VIDEO_FP8_CAST", "false").lower() in ("true", "1", "yes")
    fbc_threshold = float(os.environ.get("LOCAL_VIDEO_FBC_THRESHOLD", "0.06"))

    print(f"  [Wan2.1 Fase 2/2] A carregar Transformer 1.3B (bf16 nativo) + VAE na RTX 5060...")
    vae = AutoencoderKLWan.from_pretrained(
        model_id,
        subfolder="vae",
        dtype=torch.float32,
    )
    if hasattr(vae, "enable_tiling"):
        vae.enable_tiling()
    if hasattr(vae, "enable_slicing"):
        vae.enable_slicing()

    transformer = WanTransformer3DModel.from_pretrained(
        model_id,
        subfolder="transformer",
        dtype=torch.bfloat16,
    )

    if use_fp8_cast and hasattr(transformer, "enable_layerwise_casting"):
        transformer.enable_layerwise_casting(
            storage_dtype=torch.float8_e4m3fn,
            compute_dtype=torch.bfloat16,
        )
        print("  [Wan2.1] Layerwise FP8 casting ativado.")

    if fbc_threshold > 0.0:
        try:
            from diffusers.hooks import FirstBlockCacheConfig, apply_first_block_cache
            apply_first_block_cache(transformer, FirstBlockCacheConfig(threshold=fbc_threshold))
            print(f"  [Wan2.1] FirstBlockCache ativado (threshold={fbc_threshold}) para aceleração de inferência.")
        except Exception as e:
            print(f"  [Wan2.1] Aviso FirstBlockCache ({e}), a continuar sem cache de blocos.")

    pipe = WanPipeline.from_pretrained(
        model_id,
        vae=vae,
        transformer=transformer,
        text_encoder=None,
        tokenizer=None,
        dtype=torch.bfloat16,
    )
    # flow_shift=5.0 enhances camera & physical motion dynamics in Wan2.1
    pipe.scheduler = UniPCMultistepScheduler.from_config(pipe.scheduler.config, flow_shift=5.0)
    pipe.enable_model_cpu_offload()

    _DIFFUSION_PIPE_CACHE[model_id] = pipe
    return pipe


def _preencode_ltx_prompts(prompts: list[str], model_id: str):
    """Phase 1 for LTX-Video: Loads T5-XXL, encodes prompts, and frees RAM."""
    import torch
    from diffusers import LTXPipeline

    styled_list = [_style_video_prompt(p) for p in prompts]
    missing = [s for s in styled_list if (model_id, s) not in _PROMPT_CACHE]
    if not missing:
        return

    print(f"  [LTX Fase 1/2] A codificar {len(missing)} prompt(s)...")
    t0 = time.time()
    enc_pipe = LTXPipeline.from_pretrained(
        model_id,
        transformer=None,
        vae=None,
        torch_dtype=torch.bfloat16,
    )
    enc_pipe.enable_sequential_cpu_offload()

    with torch.no_grad():
        for sp in missing:
            p_emb, p_mask, n_emb, n_mask = enc_pipe.encode_prompt(
                prompt=sp,
                negative_prompt="worst quality, inconsistent motion, blurry, jittery, distorted, text, watermark",
                do_classifier_free_guidance=True,
                num_videos_per_prompt=1,
                max_sequence_length=128,
                device=torch.device("cuda"),
                dtype=torch.bfloat16,
            )
            _PROMPT_CACHE[(model_id, sp)] = (
                p_emb.detach().cpu(),
                p_mask.detach().cpu(),
                n_emb.detach().cpu(),
                n_mask.detach().cpu(),
            )

    del enc_pipe
    _cleanup_memory()
    print(f"  [LTX Fase 1/2] Prompts codificados e libertados em {time.time() - t0:.1f}s.")


def _get_ltx_diffusion_pipeline(model_id: str):
    if model_id in _DIFFUSION_PIPE_CACHE:
        return _DIFFUSION_PIPE_CACHE[model_id]

    import torch
    from diffusers import LTXPipeline, AutoModel

    print(f"  [LTX Fase 2/2] A carregar Transformer 2B (FP8) + VAE na RTX 5060...")
    transformer = AutoModel.from_pretrained(
        model_id,
        subfolder="transformer",
        torch_dtype=torch.bfloat16,
    )
    if hasattr(transformer, "enable_layerwise_casting"):
        try:
            transformer.enable_layerwise_casting(
                storage_dtype=torch.float8_e4m3fn,
                compute_dtype=torch.bfloat16,
            )
        except Exception:
            pass

    pipe = LTXPipeline.from_pretrained(
        model_id,
        transformer=transformer,
        text_encoder=None,
        tokenizer=None,
        torch_dtype=torch.bfloat16,
    )
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    pipe.enable_model_cpu_offload()

    _DIFFUSION_PIPE_CACHE[model_id] = pipe
    return pipe


def preencode_local_prompts(prompts: list[str]):
    """
    Pre-encodes all prompts in a single pass so the massive T5 text encoder is loaded
    only ONCE per video run.
    """
    load_env()
    if os.environ.get("LOCAL_VIDEO_ENABLED", "false").lower() not in ("true", "1", "yes"):
        return
    gpu_ok, _ = is_local_gpu_ready()
    if not gpu_ok or not prompts:
        return

    engine = os.environ.get("LOCAL_VIDEO_ENGINE", "wan2.1").strip().lower()
    if engine == "ltx_video":
        model_id = os.environ.get("LOCAL_VIDEO_MODEL", "Lightricks/LTX-Video").strip()
        _preencode_ltx_prompts(prompts, model_id)
    else:
        model_id = os.environ.get("LOCAL_VIDEO_MODEL", "Wan-AI/Wan2.1-T2V-1.3B-Diffusers").strip()
        _preencode_wan_prompts(prompts, model_id)


def _get_video_duration(mp4_path: Path) -> float:
    """Reads actual video duration in seconds via ffprobe/ffmpeg."""
    ensure_ffmpeg_in_path()
    try:
        res = subprocess.run(
            ["ffmpeg", "-i", str(mp4_path)],
            capture_output=True, text=True, timeout=5
        )
        for line in res.stderr.splitlines():
            if "Duration:" in line:
                t_str = line.split("Duration:")[1].split(",")[0].strip()
                h, m, s = t_str.split(":")
                return float(h) * 3600 + float(m) * 60 + float(s)
    except Exception:
        pass
    return 2.0


def _upscale_and_conform_video(
    raw_mp4: Path,
    out_mp4: Path,
    duration: float,
    interpolate: bool = True,
    start_offset: float = 0.0,
):
    """
    Smoothly interpolates 16fps AI video to true 30fps at native resolution (fast & accurate),
    then upscales 2.25x to crisp 1080x1920 with Lanczos + Contrast Adaptive Sharpen (CAS).
    """
    ensure_ffmpeg_in_path()
    use_interp = interpolate and os.environ.get("LOCAL_VIDEO_INTERPOLATE", "true").lower() in ("true", "1", "yes")
    interp_stage = (
        "minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,"
        if use_interp else "fps=30,"
    )
    vf = (
        f"{interp_stage}"
        "scale=1080:1920:flags=lanczos+accurate_rnd:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "cas=0.35,"
        "eq=contrast=1.06:saturation=1.12,"
        "format=yuv420p"
    )
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start_offset:.3f}",
        "-stream_loop", "-1", "-i", str(raw_mp4),
        "-vf", vf,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-an",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def create_dynamic_subclip(src_mp4: Path, out_mp4: Path, duration: float, subclip_idx: int, direction: str) -> bool:
    """
    Slices a distinct non-overlapping temporal window from the scene's 30fps AI hero video
    with dynamic macro framing and CAS sharpening (no repetitive looping or reversing).
    """
    if not src_mp4.exists():
        return False
    ensure_ffmpeg_in_path()

    src_dur = _get_video_duration(src_mp4)
    # Advance smoothly along the hero clip for Shot 2, Shot 3, etc.
    max_start = max(0.0, src_dur - duration - 0.05)
    start_offset = min(max_start, (subclip_idx - 1) * (src_dur / 3.1))

    if direction in ("pan_right", "close"):
        crop_expr = "crop=iw*0.78:ih*0.78:iw*0.16:ih*0.11"
    elif direction in ("pan_left", "detail"):
        crop_expr = "crop=iw*0.76:ih*0.76:iw*0.08:ih*0.14"
    else:
        crop_expr = "crop=iw*0.80:ih*0.80:iw*0.10:ih*0.10"

    vf = (
        f"{crop_expr},"
        "scale=1080:1920:flags=lanczos+accurate_rnd,"
        "cas=0.32,"
        "eq=contrast=1.06:saturation=1.12,"
        "format=yuv420p"
    )
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start_offset:.3f}",
        "-stream_loop", "-1", "-i", str(src_mp4),
        "-vf", vf,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-an",
        str(out_mp4)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_mp4.exists()


def generate_video_wan_local(
    prompt: str,
    out_mp4: Path,
    duration: float,
    hero_out: Path | None = None,
    hero_duration: float | None = None,
) -> bool:
    """Generates vertical 9:16 video using Wan2.1-T2V-1.3B (native bf16 + FirstBlockCache) on RTX 5060."""
    try:
        import torch
        from diffusers.utils import export_to_video

        model_id = os.environ.get("LOCAL_VIDEO_MODEL", "Wan-AI/Wan2.1-T2V-1.3B-Diffusers").strip()
        steps = int(os.environ.get("LOCAL_VIDEO_STEPS", "20"))
        width = int(os.environ.get("LOCAL_VIDEO_WIDTH", "480"))
        height = int(os.environ.get("LOCAL_VIDEO_HEIGHT", "832"))

        styled = _style_video_prompt(prompt)
        if (model_id, styled) not in _PROMPT_CACHE:
            _preencode_wan_prompts([prompt], model_id)

        p_emb_cpu, n_emb_cpu = _PROMPT_CACHE[(model_id, styled)]
        pipe = _get_wan_diffusion_pipeline(model_id)

        gen_dur = hero_duration if hero_duration and hero_duration > duration else duration
        # Wan2.1 native fps is 16 and requires num_frames = 4*k + 1
        target_frames = max(21, int(math.ceil(gen_dur * 16)) + 1)
        num_frames = ((target_frames - 1 + 3) // 4) * 4 + 1
        num_frames = max(25, min(57, num_frames))

        t0 = time.time()
        print(f"  [Wan2.1 RTX 5060] A gerar {width}x{height} ({num_frames} frames @16fps -> 30fps, {steps} passos)...")
        with torch.no_grad():
            output = pipe(
                prompt=None,
                negative_prompt=None,
                prompt_embeds=p_emb_cpu.to(device="cuda", dtype=torch.bfloat16),
                negative_prompt_embeds=n_emb_cpu.to(device="cuda", dtype=torch.bfloat16),
                width=width,
                height=height,
                num_frames=num_frames,
                num_inference_steps=steps,
                guidance_scale=6.0,
            ).frames[0]

        raw_tmp_mp4 = out_mp4.with_suffix(".raw.mp4")
        export_to_video(output, str(raw_tmp_mp4), fps=16)

        if hero_out is not None:
            actual_gen_dur = num_frames / 16.0
            _upscale_and_conform_video(raw_tmp_mp4, hero_out, actual_gen_dur, interpolate=True)
            # Slice Shot 1 from [0.0 .. duration] without repeating interpolation
            cmd_slice = [
                "ffmpeg", "-y", "-ss", "0", "-i", str(hero_out),
                "-t", f"{duration:.3f}", "-c:v", "copy", "-an", str(out_mp4)
            ]
            subprocess.run(cmd_slice, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            _upscale_and_conform_video(raw_tmp_mp4, out_mp4, duration, interpolate=True)

        raw_tmp_mp4.unlink(missing_ok=True)
        _cleanup_memory()
        print(f"  [Wan2.1 RTX 5060] Concluído em {time.time() - t0:.1f}s -> {out_mp4.name}")
        return True
    except Exception as e:
        print(f"  [Local Wan2.1] Erro na inferência ({e})")
        _cleanup_memory()
        return False


def generate_video_ltx_diffusers(prompt: str, out_mp4: Path, duration: float) -> bool:
    """Generates vertical 9:16 video using Lightricks/LTX-Video on RTX 5060."""
    try:
        import torch
        from diffusers.utils import export_to_video

        model_id = os.environ.get("LOCAL_VIDEO_MODEL", "Lightricks/LTX-Video").strip()
        steps = int(os.environ.get("LOCAL_VIDEO_STEPS", "24"))
        width = int(os.environ.get("LOCAL_VIDEO_WIDTH", "512"))
        height = int(os.environ.get("LOCAL_VIDEO_HEIGHT", "768"))

        styled = _style_video_prompt(prompt)
        if (model_id, styled) not in _PROMPT_CACHE:
            _preencode_ltx_prompts([prompt], model_id)

        p_emb, p_mask, n_emb, n_mask = _PROMPT_CACHE[(model_id, styled)]
        pipe = _get_ltx_diffusion_pipeline(model_id)

        # LTX requires frame count = 8*k + 1
        target_frames = max(25, int(math.ceil(duration * 24)) + 1)
        num_frames = ((target_frames - 1 + 7) // 8) * 8 + 1
        num_frames = max(25, min(97, num_frames))

        t0 = time.time()
        print(f"  [LTX-Video RTX 5060] A gerar {width}x{height} ({num_frames} frames, {steps} passos)...")
        with torch.no_grad():
            output = pipe(
                prompt=None,
                negative_prompt=None,
                prompt_embeds=p_emb.to(device="cuda", dtype=torch.bfloat16),
                prompt_attention_mask=p_mask.to(device="cuda"),
                negative_prompt_embeds=n_emb.to(device="cuda", dtype=torch.bfloat16),
                negative_prompt_attention_mask=n_mask.to(device="cuda"),
                width=width,
                height=height,
                num_frames=num_frames,
                num_inference_steps=steps,
                guidance_scale=3.0,
            ).frames[0]

        raw_tmp_mp4 = out_mp4.with_suffix(".raw.mp4")
        export_to_video(output, str(raw_tmp_mp4), fps=24)
        _upscale_and_conform_video(raw_tmp_mp4, out_mp4, duration)
        raw_tmp_mp4.unlink(missing_ok=True)
        _cleanup_memory()
        print(f"  [LTX-Video RTX 5060] Concluído em {time.time() - t0:.1f}s -> {out_mp4.name}")
        return True
    except Exception as e:
        print(f"  [Local LTX-Video] Erro na inferência ({e})")
        _cleanup_memory()
        return False


def generate_local_shot_video(
    prompt: str,
    out_mp4: Path,
    duration: float,
    hero_out: Path | None = None,
    hero_duration: float | None = None,
) -> bool:
    """
    Master entrypoint called by generate_visuals.py when LOCAL_VIDEO_ENABLED=true.
    Tries ComfyUI (if running & configured), then configured local engine (wan2.1 / ltx_video).
    """
    load_env()
    enabled = os.environ.get("LOCAL_VIDEO_ENABLED", "false").lower() in ("true", "1", "yes")
    if not enabled:
        return False

    gpu_ok, info = is_local_gpu_ready()
    if not gpu_ok:
        print(f"  [GPU Check] {info}. A reverter para motor híbrido rápido...")
        return False

    comfy_url = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")
    if generate_video_comfyui(prompt, out_mp4, duration, comfy_url):
        return True

    engine = os.environ.get("LOCAL_VIDEO_ENGINE", "wan2.1").strip().lower()
    if engine == "ltx_video":
        return generate_video_ltx_diffusers(prompt, out_mp4, duration)
    return generate_video_wan_local(prompt, out_mp4, duration, hero_out=hero_out, hero_duration=hero_duration)


def main():
    parser = argparse.ArgumentParser(description="Testador e Gerador Local de Vídeo para RTX 5060")
    parser.add_argument("--test", action="store_true", help="Gera um clipe de teste de 2 segundos com a GPU")
    parser.add_argument("--engine", type=str, default="", help="Força motor: wan2.1 ou ltx_video")
    parser.add_argument("--steps", type=int, default=0, help="Passos de inferência (ex: 20 ou 25)")
    parser.add_argument(
        "--prompt",
        type=str,
        default="3D anatomical cutaway render of a human heart pumping glowing crimson blood under dramatic dark studio lighting"
    )
    args = parser.parse_args()

    load_env()
    if args.engine:
        os.environ["LOCAL_VIDEO_ENGINE"] = args.engine
    if args.steps > 0:
        os.environ["LOCAL_VIDEO_STEPS"] = str(args.steps)

    gpu_ok, info = is_local_gpu_ready()
    print("==================================================")
    print("   DIAGNÓSTICO GPU LOCAL (NVIDIA RTX 5060)        ")
    print("==================================================")
    print(f"Disponibilidade GPU: {'[OK]' if gpu_ok else '[AVISO]'}")
    print(f"Hardware / Energia:  {info}")
    print(f"LOCAL_VIDEO_ENABLED: {os.environ.get('LOCAL_VIDEO_ENABLED', 'false')}")
    print(f"LOCAL_VIDEO_ENGINE:  {os.environ.get('LOCAL_VIDEO_ENGINE', 'wan2.1')}")
    print("==================================================")

    if args.test:
        # Allow --test to run even if LOCAL_VIDEO_ENABLED is still false in .env
        os.environ["LOCAL_VIDEO_ENABLED"] = "true"
        test_out = MEDIA_DIR / "test_local_gpu_shot.mp4"
        print(f"\nA gerar clipe de teste real na RTX 5060 -> {test_out}")
        success = generate_local_shot_video(args.prompt, test_out, duration=2.0)
        if success and test_out.exists():
            print(f"\n[SUCESSO] Clipe IA real gerado: {test_out} ({test_out.stat().st_size // 1024} KB)")
        else:
            print("\n[ERRO] Falha ao gerar clipe local. Verifica os logs acima.")
            sys.exit(1)


if __name__ == "__main__":
    main()
