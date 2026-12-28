# Lume Cam on Windows

[Guia em português](README.md)

Use your iPhone as a camera in OBS Studio. Start with USB for a local connection that works without Wi-Fi. If you cannot install an iPhone app, try [Safari](#use-safari-without-installing-an-ipa).

## Download the release

On the repository page, open **Releases → Latest → Assets**. Download **Lume-Windows.zip** for Windows x64 and **Lume-Community.ipa** for iOS 16 or later. Safari users only need the Windows ZIP. The automatically generated source archives are for developers.

You can also download **SHA256SUMS.txt**. In PowerShell, run the following in your downloads folder and compare each hash with the corresponding entry. If a hash differs, discard that file and download it again.

```powershell
Get-FileHash .\Lume-Windows.zip, .\Lume-Community.ipa -Algorithm SHA256
```

## Connect over USB

1. Install [OBS Studio](https://obsproject.com/download) and the Apple USB drivers listed in the [iLoader prerequisites](https://github.com/nab138/iloader#readme).
2. Extract the entire Windows ZIP into a writable folder. Keep the files together. Python is included. The first launch downloads Python packages from PyPI and checks their hashes.
3. Connect your unlocked iPhone with a data cable. Trust the computer only if it is yours or you trust its operator.
4. The IPA is unsigned. In [iLoader](https://github.com/nab138/iloader/releases/latest), select the USB device, sign in with your own Apple account and choose **Import IPA**. Select **Lume-Community.ipa**. Follow any iOS prompts for Developer Mode or developer trust. Lume itself never asks for Apple credentials.
5. Open **Lume Community** on the phone. Tap **Abrir câmera** (Open camera), allow camera access and tap **USB**. Keep the app in the foreground.
6. In the extracted Lume folder, open **Lume USB.cmd**. Leave its window open. The [camera controls](http://127.0.0.1:8841/pro) run on this PC. Start OBS manually if needed.

If iLoader reports the maximum number of installed apps, check your active sideloaded apps. Deleting an app can erase its data. You can test Safari without removing anything or revoking a certificate.

## Set up OBS

For vertical video, set both canvas and output to **1080 × 1920 at 30 fps** in Settings → Video. In Tools → Scripts, add **lume-obs.lua**, choose the button for your connection and select the new scene. Alternatively, add a Browser Source with the same dimensions and the matching URL.

| Connection | Browser Source URL on the OBS computer |
| --- | --- |
| Native app over USB or Wi-Fi | `http://127.0.0.1:8841/preview` |
| Safari | `http://127.0.0.1:8841/obs` |

The address `127.0.0.1` always points to the device opening it. Use these URLs in OBS on the PC. Use the app or QR code on the iPhone.

Configure your microphone separately in OBS. The native app records video only. Its browser preview scales 4K capture down to 1080p. To keep the capture resolution, record locally on the phone. Check a short recording before going live.

## Use Safari without installing an IPA

1. Connect both devices to a trusted private network. Stop any running Lume receiver with Ctrl+C.
2. Open **Lume Wi-Fi.cmd** and enter the private IPv4 address of the PC's active network adapter. You can find it with `ipconfig`.
3. Open the [Safari dashboard](http://127.0.0.1:8841/) on the PC. Scan its QR code on the iPhone. Check the certificate fingerprint against the dashboard before proceeding. If you cannot verify it, stop.
4. Allow camera access and select the Safari scene in OBS. For native Wi-Fi instead, use the QR code in the camera controls and confirm the PC in the app.

Keep pairing codes out of recordings and live streams. Restart the receiver to invalidate them. Other programs on the PC can access local controls and video. Stop recording before closing the app and press Ctrl+C to stop the receiver.

## Check a blank or delayed preview

- **No picture** — confirm the app is in the foreground, the correct scene is visible and the source URL matches the connection. Refresh the Browser Source after restarting the receiver.
- **USB not detected** — unlock the phone, check Apple Mobile Device Service and try a data cable connected directly to the PC.
- **Stuttering** — start at 1080p30 and run **Diagnostico.cmd** with the native preview visible. It reports frame rate, pauses and PC processing time. To measure end-to-end delay, compare a running stopwatch with its image in OBS.
