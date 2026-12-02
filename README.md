# 🚀 YT Auto Sandbox — Criador Automático de Vídeos Curtos

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python&logoColor=white)
![GPU](https://img.shields.io/badge/Local%20AI-NVIDIA%20RTX%20%7C%20Cloud-76B900?logo=nvidia&logoColor=white)
![TTS](https://img.shields.io/badge/Voice-Kokoro%20%7C%20ElevenLabs-purple)
![Format](https://img.shields.io/badge/Format-Shorts%20%7C%20TikTok%20%7C%20Reels-ff0050)

Pipeline automatizado para criar **vídeos verticais completos (9:16)** do início ao fim — do guião ao vídeo final com narração, efeitos sonoros e legendas animadas:

| Etapa | O que faz |
| :--- | :--- |
| **1. Guião IA** | Escreve uma história curiosa e envolvente (com rotação automática de chaves Gemini). |
| **2. Visuais 3D / IA** | Gera animações na tua placa gráfica NVIDIA (`LOCAL_VIDEO_ENABLED=true`) ou em modo rápido cloud (`false`). |
| **3. Áudio & SFX** | Grava voz natural (**Kokoro** local gratuito ou **ElevenLabs**), música de suspense e efeitos sonoros nos cortes. |
| **4. Legendas & Exportação** | Adiciona legendas sincronizadas palavra por palavra (**Faster-Whisper**) e exporta para `media/final_output.mp4`. |

Não precisas de saber programar para usar — segue apenas este guia.

> **📦 Primeira vez a clonar do GitHub?** Copia o ficheiro modelo `.env.example` para `.env` (`Copy-Item .env.example .env` no PowerShell) antes de começar e segue a secção **6. Instalação num Computador Novo** lá em baixo.

---

## 1. Como criar um vídeo (no dia a dia)

Depois de configurado pela primeira vez, só tens de fazer isto sempre que quiseres um vídeo novo:

1. **Liga o portátil à tomada** (se quiseres usar a placa gráfica do computador para gerar vídeos 3D reais).
2. Abre a pasta **`yt-auto-sandbox`** no Explorador de Ficheiros do Windows.
3. Clica com o **botão direito do rato** num espaço em branco dentro da pasta e escolhe **"Abrir no Terminal"** (ou *Open in Terminal* / *PowerShell*).
4. Copia e cola o comando abaixo na janela preta/azul que abriu e carrega na tecla **Enter**:

```powershell
cd pasta\onde\esta\o\projeto ; .\scripts\.venv\Scripts\python.exe .\scripts\run_all.py
```

5. **Aguarda até terminar:**
   - **Modo Placa Gráfica Local (`true`):** demora cerca de **12 a 15 minutos** (as ventoinhas do portátil vão rodar mais rápido — é normal).
   - **Modo Rápido pela Internet (`false`):** demora cerca de **1 minuto**.
6. Quando aparecer a mensagem **`PIPELINE CONCLUIDO COM SUCESSO!`**, abre a pasta **`media`** e clica duas vezes no ficheiro:

   👉 **`media\final_output.mp4`**

> **Importante:** Cada vez que crias um vídeo novo, ele substitui o ficheiro `final_output.mp4` anterior. Se gostares de um vídeo, **copia-o ou muda-lhe o nome** antes de gerar o seguinte.

---

## 2. Onde está o Título e a Descrição para o YouTube?

Além do vídeo, o programa cria automaticamente o título viral, a descrição e as etiquetas para colares no YouTube/TikTok:

1. Vai à pasta **`media`**.
2. Abre o ficheiro **`script_output.json`** com o **Bloco de Notas** (botão direito $\rightarrow$ *Abrir com* $\rightarrow$ *Bloco de Notas*).
3. Perto do início e do fim desse texto encontras `"title"` (o título) e `"description"` (a descrição pronta a copiar).

---

## 3. Como ligar ou desligar opções simples (ficheiro `.env`)

Todas as escolhas funcionam num único ficheiro chamado **`.env`** que está dentro da pasta `yt-auto-sandbox`.  
Para alterar qualquer coisa, clica nele com o botão direito $\rightarrow$ **Abrir com** $\rightarrow$ **Bloco de Notas**, muda o valor, guarda (**Ctrl + S**) e fecha.

> **Nota do Windows:** Se não vires o ficheiro `.env` na pasta, vai ao menu **Ver** (*View*) no topo da janela $\rightarrow$ **Mostrar** $\rightarrow$ ativa **Itens ocultos** e **Extensões de nomes de ficheiros**.

### Opções principais que podes mudar

| O que queres fazer | O que escrever no ficheiro `.env` | Explicação simples |
| :--- | :--- | :--- |
| **Vídeos 3D gerados no teu PC** *(máxima qualidade)* | `LOCAL_VIDEO_ENABLED=true` | Usa a tua placa gráfica (NVIDIA RTX) para criar movimento 3D real. Precisa de estar ligado à corrente. |
| **Modo Rápido pela Internet** *(mais leve)* | `LOCAL_VIDEO_ENABLED=false` | Não pesa no computador e fica pronto em ~1 minuto. Bom quando estás na bateria. |
| **Equilíbrio Rapidez vs. Qualidade** *(recomendado)* | `LOCAL_VIDEO_MODE=scene_heads` | Cria 1 vídeo 3D real por cena e faz cortes dinâmicos a partir dele (~12–15 min no total). |
| **Qualidade Máxima Absoluta** *(muito lento)* | `LOCAL_VIDEO_MODE=all` | Cria um vídeo 3D diferente para cada corte de 1,5 segundos (~40 min no total). |
| **Proteger a Bateria** | `LOCAL_REQUIRE_AC_POWER=true` | Se te esqueceres do carregador desligado, não deixa o PC gastar bateria na placa gráfica e muda sozinho para o modo rápido. |

---

## 4. Como colocar chaves gratuitas do Google (para histórias sempre inéditas)

O programa usa o Google Gemini para inventar histórias novas e nunca repetir temas.  
Podes usar chaves gratuitas do Google. Melhor ainda: **podes pôr várias chaves seguidas** — quando uma atingir o limite diário gratuito, o programa passa automaticamente para a seguinte sem parar.

### Como obter uma chave gratuita (demora 2 minutos):
1. Entra no site **[Google AI Studio](https://aistudio.google.com/app/apikey)** com a tua conta Google.
2. Clica no botão **"Create API key"** e copia o código gerado.
3. Abre o ficheiro **`.env`** com o Bloco de Notas.
4. Procura a linha `GEMINI_API_KEY=...` ou `GEMINI_API_KEYS=...` e cola as tuas chaves **separadas por vírgula** (sem espaços):

```env
GEMINI_API_KEYS=cola_aqui_a_primeira_chave,cola_aqui_a_segunda_chave
```

5. Guarda o ficheiro (**Ctrl + S**).

> **E se todas as chaves acabarem ou estiveres sem internet?** O programa não bloqueia — escolhe automaticamente uma história de reserva já guardada no sistema.

---

## 5. Perguntas Frequentes e Resolução de Problemas

### "O computador está a fazer barulho de ventoinha e demora vários minutos"
É perfeitamente normal quando **`LOCAL_VIDEO_ENABLED=true`**. Criar vídeo com Inteligência Artificial no próprio computador exige muito da placa gráfica.  
Se precisares de um vídeo urgente em ~1 minuto, abre o `.env`, muda para `LOCAL_VIDEO_ENABLED=false` e guarda.

### "Apareceu aviso a dizer que estou na bateria e mudou para o modo rápido"
O programa tem uma proteção ligada (`LOCAL_REQUIRE_AC_POWER=true`) para não descarregar nem aquecer o portátil fora da tomada. Liga o carregador à corrente e volta a correr o comando.

### "Deu erro porque não encontrou o comando `python` ou o ambiente"
Confirma que abriste o Terminal **dentro da pasta `yt-auto-sandbox`** e que copiaste exatamente o comando:
```powershell
.\scripts\.venv\Scripts\python.exe .\scripts\run_all.py
```

### "Como testar apenas 1 pequeno vídeo de 2 segundos na minha placa gráfica?"
Se quiseres testar só a placa gráfica sem fazer um vídeo completo:
```powershell
.\scripts\.venv\Scripts\python.exe .\scripts\local_video_generator.py --test
```
O clipe de teste aparece em `media\test_local_gpu_shot.mp4`.

---

## 6. Instalação num Computador Novo (só se mudares de PC)

Se algum dia copiares esta pasta para outro computador Windows:
1. Instala o **Python** (marcar a opção *"Add Python to PATH"* durante a instalação).
2. Abre o Terminal dentro da pasta `yt-auto-sandbox` e corre primeiro o instalador base:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup_env.ps1
   ```
3. Se esse computador tiver uma placa gráfica NVIDIA (ex.: RTX 4060/5060 com pelo menos 8 GB de memória) e quiseres vídeos locais, corre também o instalador da placa gráfica:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup_local_gpu.ps1
   ```
   *(Na primeira vez que criares um vídeo local, o computador vai descarregar os ficheiros do modelo de IA — cerca de 14 GB — por isso certifica-te de que tens boa ligação à internet e ~20 GB livres no disco).*
