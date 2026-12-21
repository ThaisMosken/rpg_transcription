"""
Registro do status de cada etapa do pipeline no database "Pipeline Status" do Notion.

Uma linha por sessão (Name = ID da sessão, ex.: "ABC001"). Cada etapa tem um status:
"To do", "Done" ou "Error". A etapa "Chronicle reviewed" é manual: o código só a cria como
"To do" e nunca a altera depois. A coluna "Last updated" é nativa do Notion (Last edited time)
e não é escrita por aqui.

O painel é opcional e nunca interrompe o pipeline:
- Sem token ou sem 'DB_PIPELINE_STATUS' na entrada da mesa em notion_config.json, todas as
  chamadas são ignoradas em silêncio.
- Qualquer falha de rede ou da API do Notion vira apenas um aviso impresso.
"""

import requests

NOTION_API_VERSION = "2022-06-28"
REQUEST_TIMEOUT_SECONDS = 20
MAX_ERROR_LENGTH = 1900  # O Notion aceita até 2000 caracteres por trecho de texto

# Etapas escritas automaticamente (nomes exatos das propriedades do database)
STAGE_TRANSCRIPTION = "Transcription"
STAGE_CHRONICLE_GENERATED = "Chronicle generated"
STAGE_PUBLISHED_TO_NOTION = "Published to Notion"
STAGE_LOG_GENERATED = "Log generated"
STAGE_ARCHIVED = "Archived"

# Etapa manual: só criada como "To do" quando a linha nasce
STAGE_CHRONICLE_REVIEWED = "Chronicle reviewed"

AUTOMATIC_STAGES = (
    STAGE_TRANSCRIPTION,
    STAGE_CHRONICLE_GENERATED,
    STAGE_PUBLISHED_TO_NOTION,
    STAGE_LOG_GENERATED,
    STAGE_ARCHIVED,
)
ALL_STAGES = AUTOMATIC_STAGES + (STAGE_CHRONICLE_REVIEWED,)

STATUS_TO_DO = "To do"
STATUS_DONE = "Done"
STATUS_ERROR = "Error"


class PipelineStatus:
    """Atualiza a linha de uma sessão no database Pipeline Status (melhor esforço)."""

    def __init__(self, token, notion_config, table_id, session_number):
        self.table_id = table_id
        self.session_number = session_number
        self.session_id = f"{table_id}{session_number}"

        table_config = (notion_config or {}).get(table_id, {})
        self.database_id = table_config.get("DB_PIPELINE_STATUS")
        self.enabled = bool(token and self.database_id)

        self._headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Notion-Version": NOTION_API_VERSION,
        }
        self._page_id = None
        self._last_error = ""  # espelho local do campo "Last error" da linha

        if self.enabled:
            print(f"🗂️ Painel de status ativo para {self.session_id}.")
        else:
            print("ℹ️ Painel de status desativado (sem NOTION_TOKEN ou sem 'DB_PIPELINE_STATUS' para esta mesa).")

    # ------------------------------------------------------------------
    # Interface pública
    # ------------------------------------------------------------------

    def ensure_row(self):
        """
        Garante que a linha da sessão existe. Se já existir (ex.: criada à mão), reaproveita-a
        sem alterar os status; se não, cria com todas as etapas em "To do".
        Retorna True se a linha está disponível.
        """
        if not self.enabled:
            return False
        if self._page_id:
            return True

        try:
            existing = self._find_row()
            if existing:
                self._page_id = existing["id"]
                self._last_error = self._read_rich_text(existing, "Last error")
                print(f"🗂️ Linha existente no painel: {self.session_id}")
            else:
                self._page_id = self._create_row()
                print(f"🗂️ Linha criada no painel: {self.session_id}")
            return True
        except Exception as e:
            print(f"⚠️ Painel de status: não foi possível preparar a linha de {self.session_id}: {e}")
            return False

    def mark_done(self, stage):
        """Marca a etapa como "Done" e limpa 'Last error' se o erro era dessa mesma etapa."""
        return self._mark(stage, STATUS_DONE)

    def mark_error(self, stage, error):
        """Marca a etapa como "Error" e grava '<etapa>: <mensagem>' em 'Last error'."""
        return self._mark(stage, STATUS_ERROR, error)

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------

    def _mark(self, stage, status, error=None):
        if not self.enabled:
            return False
        if stage not in AUTOMATIC_STAGES:
            print(f"⚠️ Painel de status: etapa desconhecida ou manual '{stage}'. Nada foi alterado.")
            return False
        if not self.ensure_row():
            return False

        properties = {stage: {"select": {"name": status}}}
        new_last_error = self._last_error

        if status == STATUS_ERROR:
            message = " ".join(str(error).split())
            new_last_error = f"{stage}: {message}"[:MAX_ERROR_LENGTH]
            properties["Last error"] = {"rich_text": [{"text": {"content": new_last_error}}]}
        elif self._last_error.startswith(f"{stage}:"):
            new_last_error = ""
            properties["Last error"] = {"rich_text": []}

        try:
            self._request("PATCH", f"https://api.notion.com/v1/pages/{self._page_id}", {"properties": properties})
            self._last_error = new_last_error
            print(f"🗂️ Painel: {self.session_id} · {stage} → {status}")
            return True
        except Exception as e:
            print(f"⚠️ Painel de status: falha ao atualizar '{stage}' de {self.session_id}: {e}")
            return False

    def _request(self, method, url, payload):
        response = requests.request(
            method, url, headers=self._headers, json=payload, timeout=REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        return response.json()

    def _find_row(self):
        payload = {
            "filter": {"property": "Name", "title": {"equals": self.session_id}},
            "page_size": 1,
        }
        data = self._request(
            "POST", f"https://api.notion.com/v1/databases/{self.database_id}/query", payload
        )
        results = data.get("results", [])
        return results[0] if results else None

    def _create_row(self):
        properties = {
            "Name": {"title": [{"text": {"content": self.session_id}}]},
            "Table": {"rich_text": [{"text": {"content": self.table_id}}]},
        }
        try:
            properties["Session"] = {"number": int(self.session_number)}
        except (TypeError, ValueError):
            pass  # número de sessão não numérico: deixa a propriedade vazia

        for stage in ALL_STAGES:
            properties[stage] = {"select": {"name": STATUS_TO_DO}}

        payload = {"parent": {"database_id": self.database_id}, "properties": properties}
        return self._request("POST", "https://api.notion.com/v1/pages", payload)["id"]

    @staticmethod
    def _read_rich_text(page, property_name):
        items = page.get("properties", {}).get(property_name, {}).get("rich_text", [])
        return "".join(item.get("plain_text", "") for item in items)