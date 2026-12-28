# Privacidade no Lume Cam

Cada instalação é independente. O receptor não tem cadastro central, telemetria, descoberta de servidores na internet ou servidor do mantenedor. O código distribuído não traz certificados, endereços de usuários, perfis do OBS, vídeos, sessões ou pareamentos prontos.

| Componente | Alcance e dados |
| --- | --- |
| Painel e OBS | HTTP e WebSocket em `127.0.0.1:8841`. Outros processos no mesmo PC podem acessar o vídeo e os controles. Use um computador de confiança. |
| USB | Com `--usb`, a ponte consulta o serviço Apple em `127.0.0.1:27015` e seleciona uma conexão USB. No iPhone, o app escuta em loopback na porta 8844 após o toque em USB. Conecte um aparelho por vez. |
| Wi-Fi | Com `--wifi`, HTTPS na interface privada indicada, porta 8842. O QR nativo inclui uma chave aleatória e a impressão digital do certificado da sessão. A tela de controle fica no PC. |
| Safari | A página de câmera fica disponível nessa interface. O QR contém uma chave de sessão para sinalização. WebRTC troca endereços de conexão entre os participantes, sem STUN ou TURN externos configurados. |
| Transferência de IPA | Opcional. Qualquer pessoa com o link e acesso à interface pode baixar o arquivo escolhido enquanto o link é válido. |
| MPEG-TS | Com `--udp`, a saída vai para `127.0.0.1:8840`. |

O PC guarda ajustes da câmera em `camera-local.json`. Feche o servidor e apague esse arquivo para redefini-los. O servidor processa vídeo e roteiro em memória. O certificado e a chave TLS são gerados por execução e carregados por meio de um arquivo temporário. Os vídeos gravados pelo app ficam nos documentos do app no iPhone. O OBS grava no destino escolhido pelo usuário e pode transmitir para serviços configurados por ele. Navegadores, backups, ferramentas de assinatura e serviços da Apple seguem suas próprias configurações.

Trate os QRs como privados. Não os exiba na live. Reinicie o servidor para invalidar os códigos. Para encerrar o uso, pare a gravação, feche o app e encerre o receptor. Desconecte o cabo quando terminar. O Lume não revoga a confiança concedida ao Windows pelo iOS.

Baixar dependências, compilar pelo GitHub e assinar o app são etapas separadas. Nunca envie credenciais, chaves de assinatura ou dados do aparelho em issues ou commits.
