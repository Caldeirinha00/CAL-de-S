import os
import re
import json
import uuid
import random
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = BASE_DIR / "media"
RUNS_DIR = BASE_DIR / "runs"
ENV_PATH = BASE_DIR / ".env"

MEDIA_DIR.mkdir(parents=True, exist_ok=True)
RUNS_DIR.mkdir(parents=True, exist_ok=True)


def mask_key(k: str) -> str:
    if not k or len(k) <= 8:
        return "***"
    return f"{k[:6]}...{k[-4:]}"


def load_env_and_keys():
    env_vars = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                os.environ[k] = v
                env_vars[k] = v

    # Collect all API keys for rotation (supports comma-separated or numbered keys)
    keys = []
    for k, v in os.environ.items():
        if "GEMINI_API_KEY" in k.upper() or "GOOGLE_API_KEY" in k.upper():
            for part in re.split(r"[,;\s]+", v):
                part = part.strip()
                if part and len(part) > 15 and not part.endswith("..."):
                    keys.append(part)

    # Deduplicate while preserving order
    unique_keys = list(dict.fromkeys(keys))
    model = (
        os.environ.get("GEMINI_MODEL")
        or os.environ.get("MODEL_NAME")
        or "models/gemini-4-hydrogen"
    ).strip()
    return unique_keys, model


# Histórias virais de alta retenção (Casos extremos reais + Curiosidade mórbida + Plot Twist)
HIGH_ENGAGEMENT_POOL = [
    {
        "topic_slug": "rabies_hydrophobia_twist",
        "title": "Why Rabies Makes You Terrified of Water #Shorts",
        "angle": "How the rabies virus hijacks your brainstem to weaponize your own saliva",
        "hook_pattern": "shock_statement",
        "scenes": [
            {
                "n": 1,
                "narration": "If you get bitten by a rabid animal, the moment you suddenly feel afraid of drinking a glass of water, you are already a hundred percent dead.",
                "shots": [
                    {"type": "wide", "direction": "zoom_in", "prompt": "3D medical cutaway of a human hand holding a glass of water while red glowing neural signals panic inside the translucent brain and throat, Zack D Films style, dark studio, 8k octane render"},
                    {"type": "close", "direction": "pan_right", "prompt": "Extreme macro 3D render of bullet-shaped rabies virus particles entering a torn peripheral nerve fiber under human skin"},
                    {"type": "detail", "direction": "zoom_out", "prompt": "3D anatomical view of glowing red virus particles slowly climbing up the spinal cord toward the human brainstem"}
                ]
            },
            {
                "n": 2,
                "narration": "For months, the virus hides inside your nerves without a single symptom, slowly climbing one millimeter a day straight toward your brainstem.",
                "shots": [
                    {"type": "wide", "direction": "pan_left", "prompt": "3D translucent human torso showing the spinal cord glowing red as rabies reaches the base of the skull, Zack D Films 3D animation"},
                    {"type": "close", "direction": "zoom_in", "prompt": "Macro 3D cutaway of the human brainstem and salivary glands being hijacked by glowing red viral clusters"},
                    {"type": "detail", "direction": "pan_right", "prompt": "3D cross-section of a human mouth filling with thick contagious saliva droplets glowing under medical highlight"}
                ]
            },
            {
                "n": 3,
                "narration": "But here's the terrifying part: it doesn't paralyze your throat by accident—the virus intentionally hacks your brain so it can spread.",
                "shots": [
                    {"type": "wide", "direction": "zoom_in", "prompt": "3D cutaway of a human throat clamping shut in violent painful spasm as a single drop of blue water touches the tongue, Zack D Films style"},
                    {"type": "close", "direction": "zoom_out", "prompt": "Macro 3D medical render of laryngeal muscles violently contracting and blocking water from washing down the esophagus"},
                    {"type": "detail", "direction": "pan_left", "prompt": "3D neural cutaway showing the amygdala fear center lighting up in red panic when looking at liquid water"}
                ]
            },
            {
                "n": 4,
                "narration": "If you swallowed water, you would wash the virus down into your stomach acid, so it makes swallowing so agonizing that lethal foam builds up in your mouth.",
                "shots": [
                    {"type": "wide", "direction": "pan_right", "prompt": "3D cross-section comparing virus destruction in green stomach acid versus survival inside foaming mouth saliva, clean 3D educational render"},
                    {"type": "close", "direction": "zoom_in", "prompt": "3D medical syringe injecting post-exposure rabies antibodies into a shoulder muscle before the virus reaches the spine"},
                    {"type": "detail", "direction": "zoom_out", "prompt": "3D cutaway of a human brain in an induced medical coma inside an ICU, matching the dark studio lighting of frame one"}
                ]
            },
            {
                "n": 5,
                "narration": "Once that fear of water begins, not a single medicine on Earth can stop it unless you got the vaccine on day one, because...",
                "shots": [
                    {"type": "wide", "direction": "zoom_in", "prompt": "3D anatomical cutaway of the blood-brain barrier locking out medicine while glowing red nerves fire inside the skull"},
                    {"type": "close", "direction": "pan_left", "prompt": "3D medical cutaway of a human hand trembling while holding a glass of water with red glowing throat nerves, seamless loop to frame one"}
                ]
            }
        ],
        "sources": [
            {"title": "World Health Organization - Rabies Pathogenesis & Hydrophobia", "url": "https://www.who.int/news-room/fact-sheets/detail/rabies"}
        ]
    },
    {
        "topic_slug": "delta_p_underwater_pipe",
        "title": "The Invisible Underwater Force That Kills Divers Instantly #Shorts",
        "angle": "Delta-P differential pressure sucking a commercial diver into a narrow pipe",
        "hook_pattern": "bizarre_disaster",
        "scenes": [
            {
                "n": 1,
                "narration": "If a deep-sea diver gets just two inches too close to an open pipe on the ocean floor, thousands of pounds of water will crush them inside it in a split second.",
                "shots": [
                    {"type": "wide", "direction": "zoom_in", "prompt": "3D engineering cutaway on the dark ocean floor showing a commercial diver in yellow helmet near a steel pipeline intake valve, Zack D Films style, 8k octane render"},
                    {"type": "close", "direction": "pan_right", "prompt": "3D cross-section of a steel underwater pipe showing massive high-pressure blue ocean water outside and empty low-pressure cavity inside"},
                    {"type": "detail", "direction": "zoom_out", "prompt": "3D fluid dynamics visualization of invisible glowing red suction currents pulling furiously into a narrow 10-inch pipe opening"}
                ]
            },
            {
                "n": 2,
                "narration": "It's called Delta-P: when high-pressure ocean water meets a low-pressure pipe, it creates a vacuum with the weight of an entire freight train.",
                "shots": [
                    {"type": "wide", "direction": "pan_left", "prompt": "3D cutaway showing a diver's arm getting pulled against a circular steel pipe flange under 3000 pounds of water pressure, Zack D Films 3D style"},
                    {"type": "close", "direction": "zoom_in", "prompt": "Macro 3D engineering render of water pressure arrows pinning a neoprene diving suit tightly sealing the mouth of a steel pipe"},
                    {"type": "detail", "direction": "pan_right", "prompt": "3D cross-section of two rescuers underwater trying and failing to pry a diver off a pressurized intake valve"}
                ]
            },
            {
                "n": 3,
                "narration": "Here is the terrifying twist: the moment your body plugs the hole, the entire weight of the ocean above pins you there so tightly that not even a crane can pull you off.",
                "shots": [
                    {"type": "wide", "direction": "zoom_in", "prompt": "3D column diagram showing a towering pillar of dark ocean water pressing down on a single diver stuck against a dam drain pipe"},
                    {"type": "close", "direction": "zoom_out", "prompt": "3D engineering cutaway of a metal T-bar grate welded over an underwater intake pipe dispersing suction safely"},
                    {"type": "detail", "direction": "pan_left", "prompt": "3D render of an underwater maintenance crab robot testing pipe suction with a glowing pressure gauge"}
                ]
            },
            {
                "n": 4,
                "narration": "Commercial divers can't even hear the suction coming underwater until they are already trapped against the steel.",
                "shots": [
                    {"type": "wide", "direction": "pan_right", "prompt": "3D cutaway inside a brass diving helmet as the diver reaches desperately for an emergency equalization valve"},
                    {"type": "close", "direction": "zoom_in", "prompt": "3D cross-section of water flooding into the other side of the pipe to equalize pressure and release the suction seal"},
                    {"type": "detail", "direction": "zoom_out", "prompt": "3D ocean floor view of a commercial diver approaching a dark steel pipeline valve, matching frame one"}
                ]
            }
        ],
        "sources": [
            {"title": "International Marine Contractors Association - Delta P Hazards", "url": "https://www.imca-int.com"}
        ]
    },
    {
        "topic_slug": "phineas_gage_iron_rod",
        "title": "How a Man Survived a 3-Foot Iron Rod Through His Brain #Shorts",
        "angle": "1848 Phineas Gage skull blast destroying only the prefrontal cortex while sparing life centers",
        "hook_pattern": "shock_statement",
        "scenes": [
            {
                "n": 1,
                "narration": "In eighteen forty-eight, an explosion shot a thirteen-pound iron rod straight under a man's cheekbone, out the top of his skull, and he stood up talking two minutes later.",
                "shots": [
                    {"type": "wide", "direction": "zoom_in", "prompt": "Translucent 3D medical cutaway of a human skull and brain as a thick iron tamping rod passes upward behind the left eye and out the top of the head, Zack D Films style, 8k"},
                    {"type": "close", "direction": "pan_right", "prompt": "Macro 3D render of the pointed tip of an iron rod missing the optic nerve and brainstem by just millimeters inside a translucent skull"},
                    {"type": "detail", "direction": "zoom_out", "prompt": "3D gunpowder blast simulation inside a rock hole launching a steel tamping iron upward at high speed"}
                ]
            },
            {
                "n": 2,
                "narration": "Because the rod was pointed like a spear and moving so fast, it missed his brainstem and major arteries by less than three millimeters.",
                "shots": [
                    {"type": "wide", "direction": "pan_left", "prompt": "3D anatomical cutaway of the brain showing the red carotid arteries and brainstem completely intact right next to the rod's path"},
                    {"type": "close", "direction": "zoom_in", "prompt": "3D brain illumination highlighting the destroyed left prefrontal cortex at the very front of the skull, Zack D Films style"},
                    {"type": "detail", "direction": "pan_right", "prompt": "3D medical visualization of neural pathways for breathing, heartbeat, and speech still firing normally in the rear brain"}
                ]
            },
            {
                "n": 3,
                "narration": "But here's what freaked out his doctors: even though his memory and speech worked fine, the man who woke up had a completely different soul.",
                "shots": [
                    {"type": "wide", "direction": "zoom_in", "prompt": "Split 3D brain render comparing calm blue neural impulses before injury versus chaotic red emotional impulses after frontal lobe destruction"},
                    {"type": "close", "direction": "zoom_out", "prompt": "3D museum-style medical render of Phineas Gage's healed skull alongside the iron tamping rod under dramatic rim lighting"},
                    {"type": "detail", "direction": "pan_left", "prompt": "Translucent 3D skull cutaway showing the exact entry angle under the left cheekbone, seamless loop to frame one"}
                ]
            }
        ],
        "sources": [
            {"title": "Harvard Medical School Warren Anatomical Museum - Phineas Gage Case", "url": "https://countway.harvard.edu"}
        ]
    }
]


def get_next_pool_script():
    used_file = RUNS_DIR / "used_topics.json"
    used = []
    if used_file.exists():
        try:
            used = json.loads(used_file.read_text(encoding="utf-8"))
        except Exception:
            used = []

    available = [s for s in HIGH_ENGAGEMENT_POOL if s["topic_slug"] not in used]
    if not available:
        used = []
        available = HIGH_ENGAGEMENT_POOL

    chosen = available[0]
    used.append(chosen["topic_slug"])
    used_file.write_text(json.dumps(used, indent=2), encoding="utf-8")
    return chosen


def generate_via_gemini_rotated(api_keys: list[str], model: str):
    used_file = RUNS_DIR / "used_topics.json"
    used = []
    if used_file.exists():
        try:
            used = json.loads(used_file.read_text(encoding="utf-8"))
        except Exception:
            used = []

    prompt = f"""You are the head viral scriptwriter for Zack D. Films (15M+ views per Short).
Write a 24-to-28 second YouTube Short script that triggers intense morbid curiosity, shock, and comments.

FORBIDDEN BORING TOPICS: No grease fires, no sand grains, no basic school science lessons.
REQUIRED HIGH-RETENTION TOPICS: Choose a bizarre real human survival incident, a terrifying medical anomaly (like rabies hydrophobia, iron lung, brain parasite, radiation exposure, decompression sickness), a lethal engineering trap (Delta-P, submarine implosion), or a dark historical invention NOT in this list: {used}.

MANDATORY 4-BEAT RETENTION STRUCTURE:
- Scene 1 (0-4s): Visceral, shocking statement or bizarre true incident that sounds impossible.
- Scene 2 (4-11s): The hidden internal 3D mechanism inside the human body or machine.
- Scene 3 (11-18s): THE PLOT TWIST ("But here is the terrifying part..." / "Here's what doctors discovered...").
- Scene 4 (18-25s): The climax + seamless grammatical loop ending with 'because...', 'which is why...', or 'until...' leading right back into Scene 1.

Return ONLY valid JSON with this exact structure:
{{
  "topic_slug": "unique_snake_case_id",
  "title": "Shocking viral title under 58 chars #Shorts",
  "angle": "The terrifying twist or bizarre mechanism",
  "hook_pattern": "shock_statement",
  "scenes": [
    {{
      "n": 1,
      "narration": "Fast, punchy sentence (18-24 words, conversational, zero fluff).",
      "shots": [
        {{"type": "wide", "direction": "zoom_in", "prompt": "3D anatomical/engineering cutaway render of [exact visceral action], Zack D Films style, dark studio lighting, 8k octane render"}},
        {{"type": "close", "direction": "pan_right", "prompt": "Macro 3D cutaway inside [internal organ/mechanism], glowing highlights, hyper-detailed 3D animation"}},
        {{"type": "detail", "direction": "zoom_out", "prompt": "Extreme close-up 3D cross-section of [specific physical impact], Zack D Films style"}}
      ]
    }}
  ],
  "sources": [{{"title": "Medical/Historical Source", "url": "https://..."}}]
}}
Include 4 scenes, each with 3 distinct shots (12 fast-cutting shots total)."""

    # Normalize and deduplicate models: try target model across all keys first, then active fallbacks
    raw_models = [model, "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    models_to_try = list(dict.fromkeys(m.removeprefix("models/").strip() for m in raw_models if m and m.strip()))

    last_err = None
    for clean_m in models_to_try:
        for idx, key in enumerate(api_keys, start=1):
            masked = mask_key(key)
            try:
                print(f"[generate_script] A tentar chave #{idx} ({masked}) com modelo '{clean_m}'...")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{clean_m}:generateContent?key={key}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.9,
                        "responseMimeType": "application/json"
                    }
                }
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=45) as resp:
                    res_data = json.loads(resp.read().decode("utf-8"))
                raw_text = res_data["candidates"][0]["content"]["parts"][0]["text"]
                script_data = json.loads(raw_text)

                slug = script_data.get("topic_slug", f"viral_{uuid.uuid4().hex[:6]}")
                used.append(slug)
                used_file.write_text(json.dumps(used, indent=2), encoding="utf-8")
                print(f"[generate_script] [SUCESSO] Guião gerado via Chave #{idx} ({masked}) com modelo {clean_m}!")
                return script_data
            except urllib.error.HTTPError as he:
                last_err = f"HTTP {he.code} ({he.reason})"
                print(f"  [Aviso] Chave #{idx} ({masked}) em '{clean_m}' falhou: {last_err}")
                continue
            except Exception as e:
                last_err = str(e)
                print(f"  [Aviso] Chave #{idx} ({masked}) em '{clean_m}' falhou: {last_err}")
                continue

    raise RuntimeError(f"Todas as chaves/modelos Gemini falharam ({last_err})")


def build_final_schema(raw: dict) -> dict:
    scenes = raw["scenes"]
    full_narration = " ".join(s["narration"].strip() for s in scenes)
    sources_text = "\n".join(f"- {s['title']}: {s['url']}" for s in raw.get("sources", []))

    return {
        "brief": {
            "topic_id": raw.get("topic_slug", uuid.uuid4().hex[:8]),
            "angle": raw.get("angle", "3D cutaway mechanism"),
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        },
        "hook_pattern": raw.get("hook_pattern", "shock_statement"),
        "title": raw["title"],
        "narration_full": full_narration,
        "scenes": scenes,
        "sources": raw.get("sources", []),
        "metadata": {
            "title": raw["title"],
            "description": f"{raw['title']}\n\n{raw.get('angle', '')}\n\nSources:\n{sources_text}\n\n#Shorts #3DAnimation #WhatHappens #MedicalMystery",
            "tags": ["shorts", "zack d films style", "3d animation", "what happens if", "bizarre stories", "survival"]
        }
    }


def main():
    api_keys, model = load_env_and_keys()
    print(f"[generate_script] Detetadas {len(api_keys)} chave(s) API em rotação | Modelo alvo: {model}")

    raw_script = None
    if api_keys:
        try:
            raw_script = generate_via_gemini_rotated(api_keys, model)
        except Exception as e:
            print(f"[generate_script] Aviso API ({e}). A carregar história viral de alta retenção da fila...")
    else:
        print("[generate_script] Sem chaves válidas no .env. A carregar história viral de alta retenção da fila...")

    if not raw_script:
        raw_script = get_next_pool_script()

    final_json = build_final_schema(raw_script)
    out_path = MEDIA_DIR / "script_output.json"
    out_path.write_text(json.dumps(final_json, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[generate_script] Novo guião pronto: '{final_json['title']}' ({len(final_json['scenes'])} cenas)")


if __name__ == "__main__":
    main()
