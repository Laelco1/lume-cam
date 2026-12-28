# Contribuindo com o Lume

Para testar o receptor sem iPhone, prepare o ambiente do README, instale FFmpeg e ffprobe no PATH e execute na raiz

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
foreach ($test in 'test_local.py','test_preview.py','test_wifi.py','test_bridge.py','test_cam.py','test_diagnostico.py') {
    .\.venv\Scripts\python.exe $test
    if ($LASTEXITCODE) { throw $test }
}
```

Para usar o Edge instalado, defina `$env:LUME_BROWSER='msedge'` em vez de instalar Chromium. Os testes usam vídeo sintético, USB simulado e serviços de teste no próprio PC. O teste de navegador exercita WebRTC em Chromium. A validação do Safari real requer um iPhone.

Mantenha cada alteração focada em um problema. Explique o efeito para quem grava e inclua um teste reproduzível. Ao alterar a captura, informe resolução, fps, orientação, modo e se comparou com o aparelho físico. Diferencie tempo de processamento no PC de atraso medido filmando um cronômetro.

Antes de enviar, revise `git diff --cached`. Exclua vídeos pessoais, QRs, logs brutos, caminhos de usuário, IPs reais, IDs de aparelhos, contas, certificados e perfis de provisionamento. Para relatar um problema de privacidade, evite publicar dados sensíveis e use o canal privado do repositório se disponível.
