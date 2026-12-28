# Lume Cam

Use o iPhone como câmera no OBS Studio para Windows. Grave um Reel em pé, acompanhe o roteiro na tela do celular e ajuste a imagem pelo PC.

**English** · Open-source iPhone camera for OBS on Windows. USB streaming, optional local Wi-Fi, a browser fallback, teleprompter and on-device recording. No hosted backend.

## Escolha como filmar

| Modo | O que usar | Fonte de navegador no OBS |
| --- | --- | --- |
| USB | App Lume Community e cabo de dados | http://127.0.0.1:8841/preview |
| Wi-Fi | App Lume Community e QR do painel Pro | http://127.0.0.1:8841/preview |
| Safari | QR do painel Safari, sem instalar o app | http://127.0.0.1:8841/obs |

No app nativo você pode selecionar câmera frontal, traseira ou ultra-angular, ajustar foco, ISO, obturador e balanço de branco, usar o teleprompter e gravar um MOV no iPhone. A disponibilidade depende da lente e do aparelho. O Safari usa WebRTC e oferece controles mais limitados.

**Comece em 1080p a 30 fps.** O app pode solicitar 1080p ou 4K a 30 ou 60 fps. O vídeo para transmissão usa H.264 com compressão. A fonte de navegador reduz 4K para 1080p para aliviar a carga do PC. Se a prévia USB ficar sobrecarregada, o Lume pode voltar a 1080p30. Para preservar a resolução da captura, use a gravação local HEVC no app. Configure o microfone separadamente no OBS. O app nativo grava apenas vídeo.

## 1. Prepare o Windows

Instale Python 3.12 e OBS Studio. Para USB, instale também o suporte a dispositivos móveis da Apple no Windows. Baixe o ZIP do código ou clone o repositório. Na pasta extraída, rode no PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

A instalação das dependências precisa de internet. O uso normal do Lume independe de um serviço hospedado. Quem preferir começar pelo Safari pode ir direto à seção de rede local.

## 2. Prepare o app nativo

O código do app fica em [ios](ios). O projeto requer iOS 16 ou posterior. Cada pessoa compila e assina sua própria cópia.

- **Mac** — instale Xcode e XcodeGen. Defina um identificador de pacote exclusivo em `project.yml`, execute `xcodegen generate`, abra `Lume.xcodeproj`, selecione sua equipe em Signing & Capabilities e execute no iPhone.
- **Só Windows** — faça um fork, abra Actions → Compilar Lume iOS → Run workflow no seu fork. Extraia `Lume-sem-assinatura.ipa` do artefato dentro de três dias. Essa opção usa um Mac do GitHub e a cota da sua conta. Para compilar inteiramente em casa é necessário um Mac.
- **Instalação do IPA** — conecte o iPhone desbloqueado por USB, confirme a confiança no computador e use um assinador de sua escolha, como o iLoader. Selecione seu aparelho e importe o IPA. Conclua a assinatura com sua própria conta no aplicativo escolhido. Ative o Modo de Desenvolvedor se solicitado pelo iOS. O servidor do Lume não pede credenciais Apple.

## 3. Abra o estúdio por USB

1. Conecte um iPhone com um cabo de dados. Abra Lume Community, toque em **Abrir câmera**, autorize a câmera e toque em **USB**. Mantenha o app em primeiro plano.
2. No PC, clique duas vezes em **Lume USB.cmd** ou execute o comando abaixo. O painel Pro abre em http://127.0.0.1:8841/pro e o inicializador tenta abrir o OBS. Se necessário, abra o OBS manualmente ou defina `LUME_OBS` com o caminho completo de `obs64.exe`.
3. Em Configurações → Vídeo do OBS, defina tela base e saída em **1080 × 1920** a **30 fps** para Reels. Para paisagem, use 1920 × 1080 e desative a orientação vertical no painel.
4. Em Ferramentas → Scripts, clique em +, carregue `lume-obs.lua`, clique no botão do modo desejado e selecione a nova cena. O script preserva cenas existentes. Se preferir configurar manualmente, adicione uma fonte **Navegador** com a URL da tabela e as mesmas dimensões da tela. Ajuste à tela com Ctrl+F. Faça uma gravação curta antes da live.
5. Encerre a gravação no painel antes de fechar o app. Use Ctrl+C no terminal para encerrar o servidor.

```powershell
.\.venv\Scripts\python.exe server.py --usb --obs
```

Sem argumentos, `server.py` abre apenas o painel no PC. A opção `--quiet` evita abrir o navegador. Cada usuário mantém suas próprias cenas e perfis do OBS.

## Rede local opcional e Safari

Escolha uma rede privada de confiança compartilhada pelo PC e pelo iPhone. Use `ipconfig` para localizar o IPv4 privado do adaptador usado pelo PC. Também é possível tentar o adaptador do Acesso Pessoal via cabo se ele permitir comunicação entre os aparelhos. Esse modo usa IP mesmo com o cabo conectado.

```powershell
$ip = Read-Host "IPv4 privado deste PC"
.\.venv\Scripts\python.exe server.py --wifi $ip
```

- Para o app nativo, leia o QR do painel Pro e confirme o PC no iPhone.
- Para Safari, abra http://127.0.0.1:8841/ no PC, leia o QR específico do Safari, confira o certificado apresentado com a impressão digital do painel e toque para abrir a câmera. Se não conseguir confirmar o certificado, use USB. A página depende da permissão da câmera e de HTTPS.
- Para transferir seu próprio IPA, acrescente `--share-ipa .\Lume-sem-assinatura.ipa` ao comando de rede. O QR adicional permite baixar o arquivo durante dez minutos após iniciar o servidor. A assinatura continua necessária.

O firewall precisa permitir a comunicação local escolhida para Wi-Fi. O Safari também usa portas dinâmicas do WebRTC. Evite redes públicas e encaminhamento de portas. Saiba [quais dados ficam em cada dispositivo](PRIVACIDADE.md).

## Diagnóstico e saída alternativa

Com a fonte de navegador visível, rode em outro terminal

```powershell
.\.venv\Scripts\python.exe diagnostico.py
.\.venv\Scripts\python.exe diagnostico.py --compare-4k --seconds 15
```

O primeiro comando mostra taxa de quadros, pausas e tempo de processamento no PC. Esse tempo é só uma parte do atraso até a tela. O segundo muda temporariamente a câmera traseira vertical entre 1080p30 e 4K30 por USB. Use fora de lives e gravações. O teste tenta restaurar os ajustes na mesma sessão. Confira o painel se a conexão cair.

- **Travamentos** — volte a 1080p30, teste outra porta e um cabo de dados direto no PC. Verifique se há pausas e se a prévia está ativa.
- **Sem imagem** — confira o modo e a URL da tabela, se o app está aberto e se o serviço Apple Mobile Device está em execução. No Safari, gere um QR novo após reiniciar o servidor.
- **Saída MPEG-TS** — instale FFmpeg no PATH e use `server.py --usb --udp` com o Python do ambiente. No OBS, adicione uma Fonte de mídia, desmarque arquivo local e use `udp://127.0.0.1:8840` como entrada MPEG-TS. Esse modo substitui a prévia de navegador do app nativo.

## Desenvolvimento

Veja [como testar e contribuir](CONTRIBUTING.md). O receptor é escrito em Python, a interface usa HTML e JavaScript e a captura nativa usa Swift, AVFoundation e VideoToolbox. O compilador iOS é opcional para trabalhar no receptor.

[Licença MIT](LICENSE)
