# MW1 Translation Studio

Ferramenta para traduzir para o português do Brasil o **Call of Duty 4: Modern Warfare** (2007), aproveitando a
tradução oficial em português do **Call of Duty: Modern Warfare Remastered** (2016).

O Studio extrai os textos dos arquivos `.ff` do CoD4, importa as falas já traduzidas do Remastered, traduz o que
faltar com DeepL ou Google, recompila os `.ff` e gera um instalador `.exe` para os jogadores.

> **Nenhum arquivo do jogo vem neste repositório.** Você precisa ter o CoD4 e o Modern Warfare Remastered.

## Só quer jogar em português?

Baixe o instalador da tradução pronta em
[Tradução PT-BR do Call of Duty 4](https://github.com/Caikera94/mw1-translation-studio/releases/tag/traducao-v1.0).
Ele traduz a campanha e também restaura o inglês original.

## Download do Studio

Baixe o `MW1 Translation Studio.exe` pronto na página de
[Releases](https://github.com/Caikera94/mw1-translation-studio/releases). Não precisa instalar o Python para usar o
Studio.

## O que você precisa

1. **Call of Duty 4: Modern Warfare** (versão de PC) com os `.ff` em inglês, em `zone\english`. Também serve uma
   pasta só com os `.ff`.
2. **Os `.ff` de idioma do Modern Warfare Remastered em português** (`por_*.ff`). Os `eng_*.ff` são opcionais e
   ajudam a achar falas cuja chave mudou.
3. **[OpenAssetTools (OAT)](https://github.com/Laupetin/OpenAssetTools)**. Na primeira vez que o Studio abre, ele
   cria a pasta `OAT` ao lado do executável. Copie para lá **todo** o conteúdo do OAT: `Linker.exe`,
   `Unlinker.exe`, `ImageConverter.exe`, as `.dll` (se houver) e a pasta `raw`. Clique em **Verificar** na barra
   superior: o aviso deve virar "✅ OAT pronto".
4. *(Opcional)* Uma chave da API do **DeepL** para a tradução automática. O Google Tradutor funciona sem chave.
5. *(Só para gerar o instalador)* **Python 3** instalado, porque o instalador é compilado com o PyInstaller.

## Como usar

1. **Aba 1 — Arquivos .FF e Textos:** escolha a pasta do CoD4, marque os `.ff` e clique em
   **Extrair Textos dos .FF Marcados**.
2. **Porte do Remastered:** clique em **Portar Tradução Oficial do MW Remastered**, escolha a pasta com os
   `por_*.ff` e revise as linhas propostas ("Antes ➔ Depois") antes de aplicar. Linhas suspeitas (texto de outro
   jogo, tamanho muito diferente) vêm desmarcadas. Numa nova importação, o que já foi importado não aparece de novo,
   e o botão **Não Mostrar Mais** esconde linhas que você recusou.
3. **Traduza o resto** à mão ou em lote (DeepL/Google) e confira com o **Sanity Check**.
4. **Aba 2 — Legendas de Vídeos:** as legendas das cinemáticas (`video/subtitles.csv`, no `code_post_gfx.ff`).
5. **Compile** os `.ff` traduzidos (ficam em `FF_Recompilados`) ou, na **Aba 3**, gere o pacote `.DAT` e o
   instalador `.exe` para os jogadores. O instalador instala e restaura o inglês original, com backup opcional.

Só a campanha é traduzida: os `.ff` do multiplayer ficam de fora.

## Rodar pelo código-fonte

```powershell
pip install pillow deep-translator
python "MW1 TRANSLATION STUDIO.py"
```

## Compilar o executável

Rode o `Compilar Studio EXE.bat`. Ele confere os arquivos, instala o PyInstaller (e o Pillow e o deep-translator, se
faltarem) e gera o `MW1 Translation Studio.exe` nesta pasta.

## Estrutura

| Arquivo | O que faz |
|---|---|
| `MW1 TRANSLATION STUDIO.py` | Ponto de entrada |
| `studio_ui.py` | Interface |
| `studio_strings.py` | Aba 1: `.ff`, textos `.str`, editor e tradução em lote |
| `studio_csv.py` | Aba 2: legendas de vídeo |
| `studio_installer.py` + `installer_template.py` | Aba 3: gerador do instalador e o próprio instalador |
| `studio_port.py` + `mwr_fastfile.py` | Porte do Remastered e leitura dos `.ff` do MWR (LZ4) |
| `studio_build.py` | Extração (Unlinker), compilação (Linker) e pacote `.DAT` |
| `studio_translate.py` + `cod4_dicionario.py` | Motores DeepL/Google, glossário e dicionário |
| `studio_tools.py`, `studio_meta.py`, `studio_persistence.py`, `studio_common.py` | Ferramentas, origem das linhas, configuração e utilitários |

---

Feito por **Caikera**. Call of Duty é uma marca da Activision; este projeto não tem ligação com a Activision.
