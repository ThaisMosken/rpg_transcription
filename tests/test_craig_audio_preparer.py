"""Testes da leitura do link de gravação do Craig. Os links são fictícios."""

import pytest

from src.craig_audio_preparer import parse_link


@pytest.mark.parametrize(
    "link",
    [
        "https://craig.horse/rec/abc123?key=xyz789",
        "https://craig.horse/rec/abc123/?key=xyz789",
        "  https://craig.horse/rec/abc123?key=xyz789  ",
    ],
    ids=["link padrao", "barra no fim do caminho", "espacos nas pontas"],
)
def test_parse_link_returns_id_and_key(link):
    assert parse_link(link) == ("abc123", "xyz789")


@pytest.mark.parametrize(
    "link",
    [
        "https://example.com/rec/abc123?key=xyz789",
        "https://craig.horse/rec/abc123",
        "https://craig.horse/rec/abc123?key=",
        "https://craig.horse/dl/abc123?key=xyz789",
        "craig.horse/rec/abc123?key=xyz789",
        "",
    ],
    ids=[
        "outro dominio",
        "sem key",
        "key vazia",
        "caminho diferente",
        "sem https",
        "texto vazio",
    ],
)
def test_parse_link_rejects_invalid_link(link):
    with pytest.raises(ValueError):
        parse_link(link)
