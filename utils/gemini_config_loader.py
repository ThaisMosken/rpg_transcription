"""
Carrega a configuração dos modelos Gemini.

A base é o config/gemini_config.json do repositório. Um gemini_config.json opcional na pasta
config/ do Drive substitui, chave por chave, os valores da base: basta incluir nele o que se
quer mudar. Se o arquivo do Drive for inválido, ele é ignorado por inteiro, com um aviso.
"""

import json
import os

CONFIG_FILE_NAME = "gemini_config.json"
SAMPLING_PARAM_NAMES = {"temperature", "top_p", "top_k"}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_text_list(value):
    return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)


# chave -> (teste de validade, descrição do formato esperado)
_RULES = {
    "default_models": (
        lambda v: _is_text_list(v) and len(v) > 0,
        "lista não vazia de nomes de modelos",
    ),
    "max_output_tokens": (
        lambda v: _is_int(v) and v > 0,
        "número inteiro maior que zero",
    ),
    "fallback_error_codes": (
        lambda v: isinstance(v, list) and all(_is_int(item) for item in v),
        "lista de números inteiros",
    ),
    "no_sampling_prefixes": (
        _is_text_list,
        "lista de textos",
    ),
    "sampling_params": (
        lambda v: isinstance(v, dict)
        and set(v) <= SAMPLING_PARAM_NAMES
        and all(_is_number(item) for item in v.values()),
        f"objeto com valores numéricos, usando apenas {', '.join(sorted(SAMPLING_PARAM_NAMES))}",
    ),
}


def _read_json(path):
    # 'utf-8-sig' aceita arquivos salvos com BOM, comum em editores do Windows
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _validate(config):
    """Levanta ValueError se o conteúdo do arquivo do Drive não estiver no formato esperado."""
    if not isinstance(config, dict):
        raise ValueError("o conteúdo precisa ser um objeto JSON, entre chaves")

    for key, value in config.items():
        if key not in _RULES:
            raise ValueError(f"chave desconhecida '{key}' (aceitas: {', '.join(_RULES)})")
        is_valid, expected = _RULES[key]
        if not is_valid(value):
            raise ValueError(f"'{key}' precisa ser: {expected}")


def load_gemini_config(config_folder=None):
    """
    Retorna a configuração efetiva e imprime de onde ela veio.

    config_folder: pasta config/ do Drive. Se for None, usa apenas o arquivo do repositório.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config = _read_json(os.path.join(repo_root, "config", CONFIG_FILE_NAME))
    source = "repositório"

    if config_folder:
        drive_path = os.path.join(config_folder, CONFIG_FILE_NAME)
        if os.path.exists(drive_path):
            try:
                drive_config = _read_json(drive_path)
                _validate(drive_config)
            except (OSError, ValueError) as e:
                print("!" * 60)
                print(f"⚠️ ATENÇÃO: {drive_path} é inválido e foi IGNORADO.")
                print(f"   Motivo: {e}")
                print("   Usando a configuração do repositório.")
                print("!" * 60)
            else:
                config.update(drive_config)
                replaced = ", ".join(drive_config) or "nenhuma chave"
                source = f"repositório + Drive (substituído pelo Drive: {replaced})"

    print(f"⚙️ Configuração do Gemini: {source}")
    print(f"   Fila padrão de modelos: {' → '.join(config.get('default_models', []))}")
    return config