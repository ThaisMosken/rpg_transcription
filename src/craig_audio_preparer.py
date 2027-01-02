"""
Baixa a gravação de uma sessão do Craig e gera os arquivos de áudio do pipeline:
'<ID>w.wav' (ou '<ID>_parte_NNN.wav') em workbench/ e '<ID>.mp3' e '<ID>_tracks_aac.zip' (pistas separadas) em audio/.

Usa a API do site do Craig, que não é documentada e pode mudar sem aviso.
"""

import glob
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

PART_SECONDS = 120 * 60
JOB_TIMEOUT_SECONDS = 30 * 60
AUDIO_EXTENSIONS = {".aac", ".flac", ".m4a", ".ogg", ".opus", ".wav", ".mp3"}
JOB_OPTIONS = {"container": "zip", "format": "aac", "dynaudnorm": False}


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Falha em {command[0]}:\n{result.stderr[-3000:]}")
    return result.stdout


def parse_link(link):
    url = urlparse(link.strip())
    match = re.fullmatch(r"/rec/([A-Za-z0-9_-]+)/?", url.path)
    key = parse_qs(url.query).get("key", [None])[0]
    if url.hostname != "craig.horse" or not match or not key:
        raise ValueError("Link inválido. Formato esperado: https://craig.horse/rec/<id>?key=<chave>")
    return match.group(1), key


def call_job_api(method, recording_id, key, body=None):
    # A mensagem de erro não inclui a URL, para a chave não ficar na saída da célula
    response = requests.request(
        method,
        f"https://craig.horse/api/v1/recordings/{recording_id}/job",
        params={"key": key}, json=body, timeout=60,
    )
    if not response.ok:
        raise RuntimeError(f"Craig respondeu {response.status_code} ao {method}: {response.text[:500]}")
    return response.json().get("job")


def prepare_zip(recording_id, key):
    job = call_job_api("GET", recording_id, key)
    if job and job["status"] in ("idle", "queued", "running"):
        options = job.get("options", {})
        if options.get("container") != "zip" or options.get("format") != "aac":
            raise RuntimeError("Há outro arquivo sendo preparado no Craig. Espere terminar e rode de novo.")
        print("⏳ Já há um preparo em andamento. Aguardando...")
    else:
        job = call_job_api("POST", recording_id, key, {"type": "recording", "options": JOB_OPTIONS})
        print("✅ Craig aceitou o pedido. Preparando o ZIP...")

    job_id = job["id"]
    deadline = time.time() + JOB_TIMEOUT_SECONDS
    while job["status"] != "complete":
        if job["status"] in ("error", "cancelled"):
            raise RuntimeError(f"O preparo terminou com status '{job['status']}'.")
        if time.time() > deadline:
            raise TimeoutError("O Craig não terminou em 30 minutos.")
        time.sleep(5)
        job = call_job_api("GET", recording_id, key)
        if not job or job["id"] != job_id:
            raise RuntimeError("O preparo foi substituído ou removido no Craig. Rode de novo.")
    return job


def download(job, destination):
    url = f"https://craig.horse/dl/{job['outputFileName']}"
    with requests.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        with open(destination, "wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                file.write(chunk)
    print(f"✅ ZIP baixado ({destination.stat().st_size / 1e6:.1f} MB)")


def copy_to_drive(pairs):
    """
    Copia todos os arquivos com nome temporário e só renomeia depois que todos terminaram,
    para uma queda do Colab não deixar áudio truncado ou partes faltando.
    """
    partials = []
    for source, destination in pairs:
        partial = destination.with_name(destination.name + ".tmp")
        shutil.copyfile(source, partial)
        partials.append((partial, destination))
    for partial, destination in partials:
        os.replace(partial, destination)
        print(f"📦 {destination} ({destination.stat().st_size / 1e6:.1f} MB)")


def get_duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", str(path)]))


def prepare_session_audio(craig_link, session_id, workbench_folder, audio_folder):
    """
    Gera o .wav, o .mp3 e o ZIP das pistas da sessão a partir do link do Craig.

    Se o .wav (ou as partes) da sessão já existir, não faz nada. Nunca sobrescreve arquivos.
    Os arquivos intermediários ficam em uma pasta temporária, apagada ao final.
    """
    workbench = Path(workbench_folder)
    mp3_target = Path(audio_folder) / f"{session_id}.mp3"
    zip_target = Path(audio_folder) / f"{session_id}_tracks_aac.zip"

    existing = list(workbench.glob(f"{glob.escape(session_id)}_parte_*.wav"))
    single_wav = workbench / f"{session_id}w.wav"
    if single_wav.exists():
        existing.append(single_wav)
    if existing:
        print(f"⏭️ O áudio de {session_id} já está em workbench/. Nada foi baixado.")
        return
    leftovers = [str(p) for p in (mp3_target, zip_target) if p.exists()]
    if leftovers:
        raise FileExistsError(
            f"Já existe(m) {', '.join(leftovers)}, mas não há .wav em workbench/. "
            "Confira o ID da sessão ou mova esses arquivos e rode de novo."
        )

    recording_id, key = parse_link(craig_link)
    workbench.mkdir(parents=True, exist_ok=True)
    mp3_target.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        tracks_folder = temp / "tracks"

        job = prepare_zip(recording_id, key)
        zip_path = temp / zip_target.name
        download(job, zip_path)

        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(tracks_folder)
        tracks = sorted(p for p in tracks_folder.rglob("*") if p.suffix.lower() in AUDIO_EXTENSIONS)
        if not tracks:
            raise RuntimeError("Nenhuma pista de áudio encontrada no ZIP.")
        print(f"🎙️ {len(tracks)} pistas: {', '.join(t.stem for t in tracks)}")

        print("🎚️ Mixando as pistas...")
        mixed = temp / "mixed.flac"
        command = ["ffmpeg", "-y", "-v", "error"]
        for track in tracks:
            command += ["-i", str(track)]
        # normalize=0 soma as pistas sem reduzir o volume de cada uma
        command += ["-filter_complex", f"amix=inputs={len(tracks)}:duration=longest:normalize=0",
                    "-ac", "1", str(mixed)]
        run(command)
        duration = get_duration(mixed)
        print(f"⏱️ Duração: {int(duration // 60)}min {int(duration % 60)}s")

        print("🔄 Gerando .mp3 e .wav...")
        mp3_path = temp / mp3_target.name
        run(["ffmpeg", "-y", "-v", "error", "-i", str(mixed),
             "-c:a", "libmp3lame", "-b:a", "128k", str(mp3_path)])

        wav_options = ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"]
        wav_folder = temp / "wav"
        wav_folder.mkdir()
        if duration > PART_SECONDS:
            output = ["-f", "segment", "-segment_time", str(PART_SECONDS), *wav_options,
                      str(wav_folder / f"{session_id}_parte_%03d.wav")]
        else:
            output = [*wav_options, str(wav_folder / f"{session_id}w.wav")]
        run(["ffmpeg", "-y", "-v", "error", "-i", str(mixed), *output])

        print("☁️ Copiando para o Drive...")
        wavs = sorted(wav_folder.glob("*.wav"))
        copy_to_drive(
            [(mp3_path, mp3_target), (zip_path, zip_target)]
            + [(wav, workbench / wav.name) for wav in wavs]
        )

    print("✅ Áudio pronto para o bloco 'Transcrever áudio'.")
