# RPG Transcription & Chronicle Generator

[English version](README.en.md)

Pipeline que transforma a gravação de uma sessão de RPG de mesa em material de campanha organizado: **transcrição** do áudio com [faster-whisper](https://github.com/SYSTRAN/faster-whisper), **crônica** narrativa e **log factual** gerados com a Gemini API, e **publicação opcional no Notion**, com um **painel de status** opcional que registra a etapa em que cada sessão está. Tudo roda em notebooks do Google Colab (GPU T4 gratuita) e guarda os arquivos no Google Drive.

Foi pensado para mestres que gravam as sessões e querem manter, para cada campanha, um resumo legível (a crônica) e uma base detalhada para consulta (os logs), sem custo de infraestrutura.

---

## Visão geral do pipeline

```mermaid
flowchart TD
    K["Link do Craig"] -->|"Baixar o áudio do Craig"| B["WAV em workbench/"]
    A["Áudio de outra origem"] -->|"FFmpeg"| B
    B -->|"Transcrever áudio - faster-whisper"| C["Transcrição"]
    C -->|"Gerar crônica - Gemini"| D["Crônica"]
    D -->|"revisão manual"| E["Crônica revisada"]
    E -->|"Publicar no Notion"| F[("Notion")]
    E -->|"Gerar log factual - Gemini"| G["Log factual"]
    C -->|"Gerar log factual - Gemini"| G
    C -->|"Arquivar sessão"| H["archive/"]
    E -->|"Arquivar sessão"| H
    G -->|"Arquivar sessão"| H
```

| Notebook | Para que serve |
|---|---|
| `notebooks/session_pipeline.ipynb` | Pipeline completo de **uma sessão**, bloco a bloco. |
| `notebooks/backlog_notion.ipynb` | Publica no Notion, **em lote**, as crônicas de sessões antigas. |
| `notebooks/backlog_logs.ipynb` | Gera os logs, **em lote**, das sessões antigas que já têm crônica e transcrição. |

---

## Pré-requisitos

- **Conta Google**, para o Colab (GPU T4 gratuita) e o Drive.
- **Chave da Gemini API** (o Free Tier basta, mas tem limites de uso; veja [Limites e solução de problemas](#limites-e-solução-de-problemas)).
- **Integração do Notion** (opcional): só é necessária para publicar crônicas no Notion e para o painel de status. Mesas sem Notion usam o pipeline normalmente, pulando o bloco "Publicar no Notion".
- **FFmpeg** instalado no seu computador, apenas para áudios que não vêm do Craig (o bloco "Baixar o áudio do Craig" faz a conversão no Colab).

---

## Configuração inicial (feita uma vez)

### 1. Abrir os notebooks no Colab
No Colab, use **Arquivo > Abrir notebook > GitHub** e informe o repositório. Os notebooks clonam este repositório sozinhos na primeira execução.

### 2. Estrutura de pastas no Drive
Crie a pasta `rpg-transcription` na raiz do seu Drive (`MyDrive/rpg-transcription`; o caminho está na variável `PROJECT_FOLDER` dos notebooks). O pipeline usa esta estrutura e cria as pastas de `archive/` conforme precisa:

```
rpg-transcription/
├── config/                       notion_config.json e gemini_config.json (opcional)
├── audio/                        .mp3 e ZIP das pistas gerados pelo bloco "Baixar o áudio do Craig"
├── workbench/                    área de trabalho: áudios, transcrição, crônica e log em revisão
└── archive/
    ├── chronicles/<TABLE>/       crônicas arquivadas
    ├── logs/<TABLE>/             logs individuais + consolidados
    └── transcriptions/<TABLE>/   transcrições finais arquivadas
```

No fluxo de uma sessão, o pipeline escreve em `workbench/` durante o processamento, além de `audio/` no bloco "Baixar o áudio do Craig" (o notebook `backlog_logs` é a exceção: grava direto em `archive/logs/<TABLE>/`). Tudo o que está em `workbench/` é descartável depois de arquivar; por isso os arquivos de configuração e o arquivo morto ficam em pastas separadas.

> `<TABLE>` é a **sigla da mesa** (por exemplo, `ABC`). As siglas diferenciam maiúsculas de minúsculas: `ABC` e `Abc` são mesas diferentes e geram pastas diferentes.

### 3. Secrets do Colab
No Colab, abra o painel de **Secrets** (ícone de chave) e cadastre, liberando o acesso para o notebook:

| Secret | Uso |
|---|---|
| `GEMINI_API_KEY` | Obrigatório. Geração de crônicas e logs. Lido no bloco "Configurar sessão" e usado pelos blocos "Gerar crônica" e "Gerar log factual". |
| `NOTION_TOKEN` | Só se for publicar no Notion ou usar o painel de status. |

### 4. Integração com o Notion (opcional)
1. Crie uma integração interna no Notion e copie o token para o secret `NOTION_TOKEN`.
2. Conecte a integração aos databases que serão usados (menu do database > Conexões).
3. Garanta que os databases tenham as propriedades abaixo. Os nomes e tipos precisam ser exatamente estes:

| Database | Propriedade | Tipo |
|---|---|---|
| Sessões | `Nome` | Título |
| Sessões | `Título` | Texto |
| Sessões | `Sessão` | Número |
| Sessões | `Data` | Data |
| Sessões | `NPCs` | Relação (com o database de NPCs) |
| Sessões | `Campanha` | Texto (obrigatória se a mesa usar `DB_CAMPAIGN`) |
| NPCs | `Nome` | Título |

4. **Painel de status (opcional).** Crie um database separado, chamado `Pipeline Status`, e conecte a integração a ele. Ele tem uma linha por sessão e as propriedades abaixo; os nomes e os valores precisam ser exatamente estes:

| Propriedade | Tipo | Valores |
|---|---|---|
| `Name` | Título | ID da sessão (ex.: `ABC001`) |
| `Table` | Texto | Sigla da mesa |
| `Session` | Número | Número da sessão |
| `Transcription` | Select | `To do`, `Done`, `Error` |
| `Chronicle generated` | Select | `To do`, `Done`, `Error` |
| `Chronicle reviewed` | Select | `To do`, `Done` |
| `Published to Notion` | Select | `To do`, `Done`, `Error` |
| `Log generated` | Select | `To do`, `Done`, `Error` |
| `Archived` | Select | `To do`, `Done`, `Error` |
| `Last updated` | Last edited time | Nativa do Notion (o código não escreve nela) |
| `Last error` | Texto | Mensagem da última falha |

5. Crie o arquivo `config/notion_config.json` no Drive (não no repositório), com uma entrada por mesa:

```json
{
  "ABC": {
    "DB_SESSAO": "<id do database de sessões>",
    "DB_NPCS": "<id do database de NPCs>",
    "DB_CAMPAIGN": "<nome da campanha>",
    "DB_PIPELINE_STATUS": "<id do database Pipeline Status>"
  }
}
```

O id de um database é o código de 32 caracteres que aparece na URL dele. **Esse arquivo contém identificadores do seu workspace: nunca o versione.**

Como cada campo funciona:

- `DB_SESSAO` e `DB_NPCS`: databases de sessões e de NPCs da mesa. Podem ser **exclusivos de uma campanha** ou **compartilhados por várias**.
- `DB_CAMPAIGN`: nome da campanha, gravado na propriedade `Campanha` de cada sessão e usado como filtro nas consultas (por exemplo, para os notebooks de backlog descobrirem quais sessões já existem). É opcional em um database exclusivo, mas **deve ser informado quando o database é compartilhado**; sem ele, as sessões de campanhas diferentes se misturam na verificação.
- O database de NPCs é consultado só pela propriedade `Nome`, sem filtro de campanha. Em um database de NPCs compartilhado, um NPC com o mesmo nome em duas campanhas aponta para a mesma página.
- `DB_PIPELINE_STATUS` (opcional): id do database `Pipeline Status`. Pode ser o mesmo id em todas as mesas. Sem ele, ou sem o `NOTION_TOKEN`, o painel fica desativado para a mesa e o pipeline roda normalmente.
- A sigla da mesa precisa ser **igual** à usada em `TABLE_ID` nos notebooks.

### 5. Cadastrar uma mesa nova
1. Escolha a sigla (só letras, respeitando maiúsculas) e use-a em `TABLE_ID`.
2. Crie o glossário da mesa em `lore/glossary_<sigla em minúsculas>.md` e registre-o em `TABLE_CONFIG`, em `utils/glossary_manager.py`.
3. Se a mesa usa o Notion, adicione a entrada em `config/notion_config.json` (inclua `DB_PIPELINE_STATUS` se quiser o painel de status).

**Glossários.** Existe um glossário geral (`lore/glossary.md`) e um por mesa. Os nomes listados servem a dois fins: orientam o Whisper (`initial_prompt`) e são a referência de grafia que o Gemini usa para corrigir nomes na crônica e no log. Mantenha os títulos de seção que os prompts esperam, em especial `# Nomes de personagens de jogadores` e `# Nomes de outros personagens`: o log usa a primeira para listar os personagens dos jogadores, sempre na ordem do glossário.

> A busca do glossário converte a sigla para minúsculas, mas as pastas e o `notion_config.json` não. Se digitar `Abc` em vez de `ABC`, o glossário ainda é encontrado e uma pasta nova é criada. Por isso o bloco "Arquivar sessão" avisa quando uma pasta de mesa é criada.

### 6. Configuração dos modelos e dos prompts
- `config/gemini_config.json` (no repositório) define a fila de modelos, o limite de tokens de saída, os códigos de erro que acionam o próximo modelo da fila (fallback) e os parâmetros de amostragem. Para mudar essa configuração sem alterar o repositório, veja o arquivo opcional no Drive, logo abaixo. Para testar um modelo específico, use `MODEL_OVERRIDE` (na área editável do bloco "Configurar sessão" do `session_pipeline.ipynb` e na célula inicial do `backlog_logs.ipynb`); deixe como `None` para usar a fila padrão.
- **Configuração no Drive (opcional).** Um arquivo `config/gemini_config.json` na pasta do projeto no Drive substitui, **chave por chave**, os valores do arquivo do repositório. Inclua apenas o que quiser mudar; o restante continua vindo do repositório. Para trocar só os modelos:

```json
{
  "default_models": ["<modelo principal>", "<modelo reserva>"]
}
```

  - As chaves aceitas são `default_models`, `max_output_tokens`, `fallback_error_codes`, `no_sampling_prefixes` e `sampling_params` (com `temperature`, `top_p` e `top_k`). O valor de uma chave é substituído por inteiro, inclusive o de `sampling_params`.
  - Se o arquivo for inválido (erro de JSON, chave desconhecida ou tipo errado), ele é **ignorado por inteiro**: o pipeline mostra um aviso com o motivo e usa a configuração do repositório.
  - Os blocos "Gerar crônica" e "Gerar log factual" e o `backlog_logs` informam a origem da configuração e a fila de modelos em uso. O arquivo é lido a cada execução, sem necessidade de commit.
  - `MODEL_OVERRIDE` continua tendo prioridade: o modelo informado é o primeiro da fila, seguido pelos de `default_models`.
  - O nome de cada modelo não é validado ao carregar. Um modelo inexistente gera erro na geração e, como o código 404 não está em `fallback_error_codes`, o próximo da fila não é tentado.
- Os **prompts** (`prompts/`) e os **glossários** (`lore/`) são baixados da branch `main` no GitHub a cada execução: alterações só valem depois do push.
- Quem usar um fork precisa trocar o endereço do repositório nestes pontos: `BASE_URL` em `utils/glossary_manager.py`; a URL do prompt em `src/chronicler.py` e `src/session_logger.py`; e o `git clone` no bloco "Configurar sessão" do `session_pipeline.ipynb`, na segunda célula do `backlog_notion.ipynb` e na célula inicial do `backlog_logs.ipynb`.

### 7. Dependências com versão fixada
Algumas dependências têm versão fixada ou não devem ser instaladas à mão. Os motivos, para saber quando mexer:

- **`av<19`** (teto de versão): o PyAV 19 removeu o argumento `metadata_errors` de `av.open()`, que o faster-whisper 1.2.1 ainda passa. Sem o teto, toda transcrição falha com `TypeError`. Remova o teto quando o faster-whisper lançar uma versão compatível com o PyAV 19.
- **`nvidia-cublas-cu12` e `nvidia-cudnn-cu12==9.*`**: exigidas pelo ctranslate2 (faster-whisper) para rodar na GPU. O pré-carregamento é feito em `utils/cuda_preloader.py`, chamado por `src/transcription_processor.py`.
- **`numpy`, `torch` e `WhisperX`: não instale manualmente.** O Colab já traz o que é preciso, e esses pacotes quebram o ambiente.

Os mesmos pins estão no `pip install` do bloco "Instalar dependências" e no `requirements.txt` (neste, com um comentário em cada um). Ao alterar um, altere o outro.

---

## Preparação do áudio

### Gravações do Craig
Cole o link da gravação (`https://craig.horse/rec/<id>?key=<chave>`) em `CRAIG_LINK`, no bloco "Configurar sessão". O bloco "Baixar o áudio do Craig" pede ao Craig as pistas separadas, mixa tudo em uma faixa mono e gera:

- `workbench/<ID>w.wav`, ou `<ID>_parte_NNN.wav` se passar de 120 minutos;
- `audio/<ID>.mp3` (128 kbps), para guardar no computador;
- `audio/<ID>_tracks_aac.zip`, com uma pista AAC por participante.

Se o `.wav` da sessão já estiver em `workbench/`, o bloco não faz nada. A API do Craig usada aqui não é documentada e pode mudar. O link contém a chave de acesso à gravação: não salve no repositório um notebook com ele preenchido.

### Outras origens (FFmpeg)

O Whisper trabalha melhor com `.wav` mono de 16 kHz. Converta a gravação antes de enviá-la ao Drive. O nome do arquivo é `<SIGLA><NÚMERO>`, igual ao `TABLE_ID` + `SESSION_NUMBER` do notebook (por exemplo, `ABC001`). Os exemplos usam `.mp3`; ajuste a extensão se necessário.

**Áudios acima de 120 minutos devem ser divididos em partes de 120 minutos.** O Colab gratuito costuma falhar ao transcrever áudios muito longos.

### Arquivo único (até 120 minutos)

**Git Bash:**
```bash
cd "<CAMINHO_DA_PASTA_DO_ARQUIVO>"
NOME="ABC001"; ffmpeg -i "$NOME.mp3" -ac 1 -ar 16000 -c:a pcm_s16le "${NOME}w.wav"
```

**PowerShell:**
```PowerShell
cd "<CAMINHO_DA_PASTA_DO_ARQUIVO>"
$nome = "ABC001"; ffmpeg -i "$nome.mp3" -ac 1 -ar 16000 -c:a pcm_s16le "$($nome)w.wav"
```

### Vários arquivos de uma vez

**Git Bash:**
```bash
cd "<CAMINHO_DA_PASTA_DOS_ARQUIVOS>"
for f in *.mp3; do ffmpeg -i "$f" -ac 1 -ar 16000 -c:a pcm_s16le "${f%.mp3}w.wav"; done
```

**PowerShell:**
```PowerShell
cd "<CAMINHO_DA_PASTA_DOS_ARQUIVOS>"
Get-ChildItem *.mp3 | ForEach-Object { ffmpeg -i $_.Name -ac 1 -ar 16000 -c:a pcm_s16le "$($_.BaseName)w.wav" }
```

### Arquivo longo, dividido em partes de 120 minutos

**Git Bash:**
```bash
cd "<CAMINHO_DA_PASTA_DO_ARQUIVO>"
NOME="ABC001"; ffmpeg -i "$NOME.mp3" -f segment -segment_time 02:00:00 -ac 1 -ar 16000 -c:a pcm_s16le "${NOME}_parte_%03d.wav"
```

**PowerShell:**
```PowerShell
cd "<CAMINHO_DA_PASTA_DO_ARQUIVO>"
$nome = "ABC001"; ffmpeg -i "$nome.mp3" -f segment -segment_time 02:00:00 -ac 1 -ar 16000 -c:a pcm_s16le "$($nome)_parte_%03d.wav"
```

Isso gera `ABC001_parte_000.wav`, `ABC001_parte_001.wav` e assim por diante. O bloco "Transcrever áudio" detecta as partes sozinho: cada uma é transcrita (as que já têm transcrição são puladas) e os textos são juntos, em ordem, em um único arquivo.

### Enviar para o Drive (outras origens)
Copie o `.wav` (ou as partes) para `rpg-transcription/workbench/`.

---

## Uso: uma sessão (`session_pipeline.ipynb`)

Antes de começar, ative a GPU: **Ambiente de execução > Alterar tipo de ambiente de execução > T4 GPU**. A transcrição roda apenas em GPU; sem ela, o código para com uma mensagem de erro.

| Bloco | O que faz | O que você edita |
|---|---|---|
| 📦 Instalar dependências | Instala as dependências. Rode uma vez por runtime; não é preciso reiniciar a sessão. | Nada. |
| ⚙️ Configurar sessão | Monta o Drive, lê o secret `GEMINI_API_KEY`, clona o repositório, carrega o glossário e os caminhos da sessão e, se o painel de status estiver configurado, cria a linha da sessão (ou reaproveita a existente). | `TABLE_ID`, `SESSION_NUMBER` (ex.: `"001"`), `SESSION_DATE` (`AAAA-MM-DD`), `FORCE_UPDATE` (`True` para puxar mudanças do repositório), `MODEL_OVERRIDE` (`None` usa a fila padrão; vale para os blocos "Gerar crônica" e "Gerar log factual"), `CRAIG_LINK` (link da gravação; vazio se o `.wav` já estiver em `workbench/`). |
| ⬇️ Baixar o áudio do Craig | Baixa a gravação do Craig e gera o `.wav`, o `.mp3` e o ZIP das pistas. | Nada. |
| 🎙️ Transcrever áudio | Transcreve o áudio (arquivo único ou partes). | Opcionalmente, `model_precision` e `model_name`. |
| 📝 Gerar crônica | Gera a crônica com o Gemini. | `TEMPLATE`: `template_chronicle_v1` para sessões normais, `template_session0_v1` para a Sessão 0. |
| 🌐 Publicar no Notion | Publica a crônica no Notion, criando também as páginas de NPCs. **Pule se a mesa não usa o Notion.** | Nada. |
| 📊 Gerar log factual | Gera o log factual da sessão em `workbench/`, a partir da transcrição, da crônica revisada e do glossário. Usa `SESSION_DATE` como data da sessão. | Nada. |
| 🗄️ Arquivar sessão | Arquiva a sessão e atualiza os logs consolidados (veja abaixo). | Nada. |

**Painel de status.** Se `DB_PIPELINE_STATUS` estiver configurado, cada etapa registra o resultado na linha da sessão: `To do` (ainda não concluída), `Done` ou `Error` (com a mensagem em `Last error`, no formato `<etapa>: <mensagem>`). O bloco "Transcrever áudio" só marca `Transcription` como `Done` depois que todas as partes foram transcritas e juntadas. `Last error` é limpo quando a etapa que falhou é concluída. A etapa `Chronicle reviewed` é **manual**: o código só a cria como `To do`; você a muda para `Done` depois de revisar a crônica. As views `Work queue` (sessões ainda não arquivadas) e `Errors` (qualquer etapa com erro) são sugestões de organização do database. Se o Notion falhar ao atualizar o painel, o pipeline mostra um aviso e continua.

**Revise antes de publicar e gerar o log.** Depois do bloco "Gerar crônica", leia e corrija a crônica em `workbench/`. O bloco "Gerar log factual" trata a crônica revisada como referência de grafia e de fatos, então vale revisá-la antes dos blocos "Publicar no Notion" e "Gerar log factual". Ao revisar, mantenha a primeira linha como título (`# ...`) e a lista sob "NPCs encontrados": o bloco "Publicar no Notion" usa a primeira linha como título da sessão e cria uma página de NPC para cada item dessa lista.

**Bloco "Gerar log factual".** O log é um registro factual com sete seções: linha do tempo e decisões do grupo; inventário, recursos e economia; pistas e mecânicas reveladas; pontas soltas e ameaças ativas; NPCs acompanhantes; engajamento de cada personagem de jogador; e bastidores e planejamento futuro. A transcrição bruta é a fonte de valores, quantidades e falas; o glossário e a crônica revisada definem a grafia dos nomes. O log não é consolidado nesta etapa: isso acontece no bloco "Arquivar sessão".

**Bloco "Arquivar sessão".** Move, e não copia, a transcrição final, a crônica e o log de `workbench/` para as pastas da mesa em `archive/`, e refaz os logs consolidados. Se algum arquivo de destino já existir, ele **não move nada** e lista os conflitos. Se uma pasta de mesa for criada, ele avisa, o que ajuda a perceber siglas digitadas de forma diferente. Os áudios e as partes que sobrarem em `workbench/` são apagados manualmente por você.

**Cuidados ao reexecutar blocos**
- Os blocos "Transcrever áudio", "Gerar crônica" e "Gerar log factual" **sobrescrevem** a saída sem perguntar. Rodar o bloco "Gerar crônica" de novo apaga a crônica que você revisou. O bloco "Transcrever áudio" retoma por parte: as partes já transcritas são puladas.
- O bloco "Publicar no Notion" não verifica se a sessão já existe no Notion: rodá-lo duas vezes cria uma página duplicada.
- O painel de status só registra o resultado: reexecutar um bloco volta a etapa para `Done` (ou `Error`), sem avisar que algo foi sobrescrito, e nunca altera `Chronicle reviewed`.
- Os blocos "Gerar crônica" e "Gerar log factual" não dependem um do outro: ambos usam `GEMINI_API_KEY` e `MODEL_OVERRIDE`, definidos no bloco "Configurar sessão". Se o runtime reiniciar depois da revisão da crônica, rode os blocos "Instalar dependências" e "Configurar sessão" e vá direto ao "Gerar log factual", **sem rodar o "Gerar crônica"**, que sobrescreveria a crônica revisada.
- Depois do bloco "Arquivar sessão", os arquivos da sessão saem de `workbench/`. Para reprocessar uma sessão já arquivada, mova os arquivos de volta para `workbench/` e resolva os conflitos antes de arquivar de novo.

---

## Uso: sessões antigas (backlog)

Para campanhas que já têm crônicas e transcrições guardadas em `archive/` (os notebooks de backlog não usam o painel de status):

- **`backlog_notion.ipynb`** lê as crônicas de `archive/chronicles/<TABLE>/` e publica no Notion as que ainda não existem lá (sessões já cadastradas são puladas, sem sobrescrever). Todas as sessões publicadas recebem a data `DEFAULT_DATE`. Se a consulta ao Notion falhar, nada é publicado.
- **`backlog_logs.ipynb`** lê as crônicas e as transcrições de `archive/` e grava os logs direto em `archive/logs/<TABLE>/`. Com `OVERWRITE_EXISTING = False`, sessões que já têm log são puladas; é um ponto de retomada. As datas vêm do Notion; se a sessão não estiver lá, usa-se a data do arquivo. `MAX_SESSIONS_PER_RUN` e `SLEEP_SECONDS` controlam o ritmo para respeitar os limites do Free Tier. Ao final, os logs consolidados são atualizados.

### Migrar arquivos da estrutura antiga
Quem já tem crônicas e transcrições soltas na raiz do projeto ou na pasta `Crônicas e Transcrições` pode movê-las para a estrutura atual uma única vez, com `migrate_legacy_files` (em `src/session_archiver.py`). A **simulação é o padrão**: ela só lista o que seria movido, por pasta de destino, e aponta conflitos.

```python
from src.session_archiver import migrate_legacy_files

migrate_legacy_files(PROJECT_FOLDER, dry_run=True)   # só lista
migrate_legacy_files(PROJECT_FOLDER, dry_run=False)  # move de fato
```

---

## Arquivos gerados

`<ID>` é a sigla da mesa mais o número da sessão (por exemplo, `ABC001`).

| Arquivo | Gerado por | Onde fica |
|---|---|---|
| `<ID>w.wav` ou `<ID>_parte_NNN.wav` | "Baixar o áudio do Craig" ou FFmpeg | `workbench/` (apagar manualmente) |
| `<ID>.mp3` | "Baixar o áudio do Craig" | `audio/` (mover para o computador) |
| `<ID>_tracks_aac.zip` | "Baixar o áudio do Craig" | `audio/` |
| `<ID>_transcricao_final_parte_NNN.txt` | "Transcrever áudio" (uma por parte; permite retomar) | `workbench/` |
| `<ID>_transcricao_final.txt` | "Transcrever áudio" | `workbench/`, depois `archive/transcriptions/<TABLE>/` |
| `<ID>_cronica.md` | "Gerar crônica" | `workbench/`, depois `archive/chronicles/<TABLE>/` |
| `<ID>_log.md` | "Gerar log factual" | `workbench/`, depois `archive/logs/<TABLE>/` |
| `<TABLE>_Logs_Consolidados_Parte_X.md` | "Arquivar sessão" e `backlog_logs` | `archive/logs/<TABLE>/` |

Os logs consolidados reúnem 20 sessões por arquivo (Parte 1: sessões 1 a 20; Parte 2: 21 a 40; e assim por diante), pensados para serem enviados como fonte a uma ferramenta de consulta de documentos.

## Estrutura do repositório

```
rpg_transcription/
├── config/        gemini_config.json (fila de modelos, limites e fallback)
├── lore/          glossary.md (geral) e glossary_<sigla>.md (por mesa)
├── notebooks/     session_pipeline, backlog_notion, backlog_logs
├── prompts/       templates de prompt da crônica, da Sessão 0 e do log
├── src/           transcrição, crônica, log, arquivamento, painel de status e publicação em lote
├── utils/         glossário, caminhos da sessão, configuração do Gemini, Notion e bibliotecas CUDA
└── requirements.txt
```

O `requirements.txt` lista as dependências para quem for rodar fora do Colab. No Colab, quem as instala é o bloco "Instalar dependências".

---

## Limites e solução de problemas

**Limites do ambiente gratuito**
- O Colab gratuito pode ficar sem GPU disponível em horários de pico; é só tentar de novo mais tarde.
- Áudios acima de 120 minutos devem ser divididos em partes (veja a preparação do áudio).
- O Free Tier do Gemini tem limites de requisições por minuto e por dia. O `backlog_logs` assume cerca de 5 por minuto e 20 por dia; confira os limites atuais da sua conta.

| Sintoma | Causa provável e o que fazer |
|---|---|
| "Craig respondeu ..." no bloco "Baixar o áudio do Craig" | Confira se o link está completo e se a gravação não expirou. Se os dois estiverem certos, a API do Craig pode ter mudado: baixe o áudio pelo site e siga o processo com FFmpeg. |
| "Nenhuma GPU CUDA detectada" | Ative a GPU T4 no tipo de ambiente de execução e rode os blocos de novo. |
| `TypeError` mencionando `metadata_errors` | Versão do PyAV incompatível. O bloco "Instalar dependências" já instala `av<19`; rode-o de novo. |
| Aviso de pacotes `nvidia-cublas-cu12` / `nvidia-cudnn-cu12` não encontrados | Rode o bloco "Instalar dependências" antes do "Transcrever áudio". |
| Colab cai ou falha em um áudio longo | Divida o áudio em partes de 120 minutos. Ao rodar o bloco "Transcrever áudio" de novo, as partes já transcritas são puladas. |
| "Cota excedida ... Tentando fallback" (erro 429 ou 503) | Esperado no Free Tier: o código passa ao próximo modelo da fila. Se todos falharem, aguarde (pode ser o limite diário) e rode de novo; o backlog retoma de onde parou. |
| "Secret 'GEMINI_API_KEY' não encontrado" | Cadastre o secret no painel de Secrets do Colab, libere o acesso para o notebook e rode o bloco "Configurar sessão" de novo. |
| "Erro ao baixar o prompt" | O nome do template não existe na branch `main`, ou o GitHub está indisponível. |
| Aviso "Painel de status: ..." | Falha ao atualizar o painel; o pipeline continua normalmente. Confira o `NOTION_TOKEN`, o `DB_PIPELINE_STATUS`, se a integração está conectada ao database e se os nomes das propriedades e dos valores são exatamente os da tabela de configuração. |
| Painel de status desativado ("ℹ️ Painel de status desativado") | Falta o `NOTION_TOKEN` ou o `DB_PIPELINE_STATUS` na entrada da mesa em `notion_config.json`. |
| "Mesa '...' não encontrada" | A sigla difere da do `notion_config.json` (maiúsculas contam) ou a mesa não usa o Notion; neste caso, pule o bloco "Publicar no Notion". |
| Aviso "Pasta NOVA criada" que você não esperava | A sigla foi digitada diferente da usada antes. Mova os arquivos e corrija o `TABLE_ID`. |
| "Arquivamento cancelado" no bloco "Arquivar sessão" | Já existe um arquivo com o mesmo nome no destino. Nada foi movido; confira antes de repetir. |
| Erros estranhos de biblioteca | Use **Ambiente de execução > Desconectar e excluir ambiente de execução** e comece pelo bloco "Instalar dependências". |

> Não instale `numpy`, `torch` nem `WhisperX` manualmente: o Colab já traz o que é preciso e esses pacotes entram em conflito. O motivo do teto de versão do `av` (`av<19`) está em [Dependências com versão fixada](#7-dependências-com-versão-fixada).

---

## Contribuição

Dúvidas, problemas e sugestões podem ser registrados como issues neste repositório.

## Licença

Este repositório ainda não define uma licença.