import SwiftUI
import AVFoundation

final class Studio:NSObject,ObservableObject,AVCaptureVideoDataOutputSampleBufferDelegate {
    let session = AVCaptureSession()
    let output = AVCaptureVideoDataOutput()
    let link = Link()
    lazy var encoder = Encoder(link)
    let recorder = Recorder()
    let q = DispatchQueue(label:"lume.capture",qos:.userInitiated)
    @Published var info = "Permita o uso da câmera"
    @Published var connection = "Escolha uma conexão"
    @Published var script = ""
    @Published var start = Date()
    @Published var speed:CGFloat = 35
    @Published var running = false
    @Published var vertical = false
    @Published var recording = false
    var current = Command(action:"apply",lens:"back",format:"1080p30",portrait:true)
    override init() {
        super.init()
        link.status = { [weak self] text in DispatchQueue.main.async { self?.connection = text } }
        link.onCommand = { [weak self] cmd in self?.command(cmd) }
        recorder.notify = { [weak self] text in
            self?.report(text)
            self?.q.async { [weak self] in self?.refresh() }
        }
    }
    func report(_ text:String) {
        link.sendInfo(text)
        DispatchQueue.main.async { self.info = text }
    }
    func refresh() {
        let rec = recorder.active, v = current.portrait == true, live = session.isRunning
        DispatchQueue.main.async { self.recording = rec; self.vertical = v; self.running = live }
    }
    func open() {
        AVCaptureDevice.requestAccess(for:.video) { allowed in
            if !allowed { self.report("Ative Câmera nos Ajustes"); return }
            self.q.async { self.configure(self.current) }
        }
    }
    func command(_ cmd:Command) {
        q.async { [self] in
            switch cmd.action {
            case "apply": configure(cmd)
            case "flip":
                var c = current
                c.lens = current.lens == "front" ? "back" : "front"
                configure(c)
            case "rec": if session.isRunning { recorder.active = true }
            case "end": recorder.finish()
            case "play","hide":
                DispatchQueue.main.async {
                    self.script = cmd.action == "play" ? (cmd.text ?? "") : ""
                    self.speed = CGFloat(cmd.speed ?? 35)
                    self.start = Date()
                }
            case "stop":
                DispatchQueue.main.async { self.script = "" }
                recorder.finish()
                session.stopRunning()
                encoder.reset()
                report("Pausa")
                link.q.async { self.link.close() }
            default: break
            }
            refresh()
        }
    }
    func configure(_ c:Command) {
        guard !recorder.active else { report("Finalize a gravação para alterar a câmera"); return }
        let width:Int32 = c.format?.hasPrefix("2160") == true ? 3840 : 1920
        let fps:Int32 = c.format?.hasSuffix("60") == true ? 60 : 30
        guard let d = AVCaptureDevice.default(c.lens == "wide" ? .builtInUltraWideCamera : .builtInWideAngleCamera,
                for:.video,position:c.lens == "front" ? .front : .back),
              let f = d.formats.first(where:{ format in
                  let dim = CMVideoFormatDescriptionGetDimensions(format.formatDescription)
                  return dim.width == width && dim.height == width*9/16 &&
                    format.videoSupportedFrameRateRanges.contains(where:{$0.minFrameRate<=Double(fps) && $0.maxFrameRate>=Double(fps)})
              }), let input = try? AVCaptureDeviceInput(device:d) else {
            report("Lente ou formato indisponível. Tente 1080p30."); return
        }
        encoder.reset()
        session.beginConfiguration()
        let old = session.inputs
        old.forEach { session.removeInput($0) }
        guard session.canAddInput(input) else {
            for i in old where session.canAddInput(i) { session.addInput(i) }
            session.commitConfiguration(); report("Erro na entrada de vídeo"); return
        }
        session.addInput(input)
        if session.outputs.isEmpty {
            guard session.canAddOutput(output) else { session.commitConfiguration(); report("Saída indisponível"); return }
            session.addOutput(output)
            output.alwaysDiscardsLateVideoFrames = true
            output.setSampleBufferDelegate(self,queue:q)
        }
        var warnings = [String]()
        do {
            try d.lockForConfiguration()
            defer { d.unlockForConfiguration() }
            d.activeFormat = f
            let frame = CMTime(value:1,timescale:fps)
            d.activeVideoMinFrameDuration = frame
            d.activeVideoMaxFrameDuration = frame
            if c.iso != nil || c.shutter != nil {
                if d.isExposureModeSupported(.custom) {
                    let iso = min(f.maxISO,max(f.minISO,c.iso ?? d.iso))
                    let seconds = min(frame.seconds,f.maxExposureDuration.seconds,max(f.minExposureDuration.seconds,1/Double(max(1,c.shutter ?? Float(fps*2)))))
                    d.setExposureModeCustom(duration:CMTime(seconds:seconds,preferredTimescale:1000000000),iso:iso,completionHandler:nil)
                } else { warnings.append("exposição automática") }
            } else if d.isExposureModeSupported(.continuousAutoExposure) { d.exposureMode = .continuousAutoExposure }
            if let focus = c.focus {
                if d.isLockingFocusWithCustomLensPositionSupported {
                    d.setFocusModeLocked(lensPosition:min(1,max(0,focus/100)),completionHandler:nil)
                } else { warnings.append("foco fixo") }
            } else if d.isFocusModeSupported(.continuousAutoFocus) { d.focusMode = .continuousAutoFocus }
            if let k = c.kelvin, d.isLockingWhiteBalanceWithCustomDeviceGainsSupported {
                var g = d.deviceWhiteBalanceGains(for:.init(temperature:min(8000,max(3000,k)),tint:0))
                func clamp(_ x:Float)->Float { min(d.maxWhiteBalanceGain,max(1,x)) }
                g.redGain = clamp(g.redGain); g.greenGain = clamp(g.greenGain); g.blueGain = clamp(g.blueGain)
                d.setWhiteBalanceModeLocked(with:g,completionHandler:nil)
            } else if d.isWhiteBalanceModeSupported(.continuousAutoWhiteBalance) {
                d.whiteBalanceMode = .continuousAutoWhiteBalance
                if c.kelvin != nil { warnings.append("branco automático") }
            }
        } catch { session.commitConfiguration(); report(error.localizedDescription); return }
        output.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange]
        if let con = output.connection(with:.video),con.isVideoOrientationSupported {
            con.videoOrientation = c.portrait == true ? .portrait : .landscapeRight
        }
        session.commitConfiguration()
        current = c; encoder.fps = Int(fps)
        if !session.isRunning { session.startRunning() }
        refresh()
        report(([d.localizedName,c.format ?? "1080p30"]+warnings).joined(separator:" · "))
    }
    func captureOutput(_ output:AVCaptureOutput,didOutput sampleBuffer:CMSampleBuffer,from connection:AVCaptureConnection) {
        guard let image = CMSampleBufferGetImageBuffer(sampleBuffer), session.isRunning else { return }
        recorder.append(sampleBuffer,image)
        encoder.encode(image,CMSampleBufferGetPresentationTimeStamp(sampleBuffer))
    }
}

final class Preview:UIView {
    override class var layerClass:AnyClass { AVCaptureVideoPreviewLayer.self }
}
struct CameraView:UIViewRepresentable {
    let session:AVCaptureSession
    let vertical:Bool
    func makeUIView(context:Context)->Preview {
        let view = Preview()
        let layer = view.layer as! AVCaptureVideoPreviewLayer
        layer.session = session
        layer.videoGravity = .resizeAspect
        return view
    }
    func updateUIView(_ view:Preview,context:Context) {
        let layer = view.layer as! AVCaptureVideoPreviewLayer
        layer.connection?.videoOrientation = vertical ? .portrait : .landscapeRight
    }
}

@main
struct LumeApp:App {
    @StateObject var studio = Studio()
    @Environment(\.scenePhase) var phase
    @State var pairing:URL?
    var body:some Scene {
        WindowGroup {
            VStack(spacing:10) {
                HStack { Text("Lume").bold(); Spacer(); Text(studio.connection).font(.caption) }
                CameraView(session:studio.session,vertical:studio.vertical)
                    .overlay {
                        if !studio.script.isEmpty {
                            GeometryReader { geo in
                                TimelineView(.animation(minimumInterval:1/30)) { t in
                                    Text(studio.script).font(.system(size:30,weight:.bold))
                                        .frame(width:geo.size.width-20).fixedSize(horizontal:false,vertical:true)
                                        .shadow(radius:4).padding(10).background(.black.opacity(0.55))
                                        .offset(y:geo.size.height*0.5-CGFloat(t.date.timeIntervalSince(studio.start))*studio.speed)
                                }
                            }.clipped()
                        }
                    }
                Text(studio.info).font(.caption)
                HStack {
                    if studio.running {
                        Button("USB") { studio.link.startUSB() }
                        Button("Virar") { studio.command(Command(action:"flip")) }
                        Button(studio.recording ? "Salvar" : "Gravar") {
                            studio.command(Command(action:studio.recording ? "end" : "rec"))
                        }.tint(.red)
                        Button("Parar") { studio.command(Command(action:"stop")) }
                    } else { Button("Abrir câmera") { studio.open() } }
                }.buttonStyle(.borderedProminent).controlSize(.small)
            }.padding().background(Color.black).foregroundStyle(.white).tint(.teal)
            .onOpenURL { pairing = $0 }
            .alert("Conectar a este PC?",isPresented:Binding(get:{pairing != nil},set:{if !$0 { pairing = nil }}),presenting:pairing) { url in
                Button("Conectar") { studio.open(); studio.link.connect(url) }
                Button("Cancelar",role:.cancel) {}
            } message: { url in Text("O PC \(url.host ?? "") poderá receber vídeo e controlar a câmera. Confirme apenas se leu o QR no seu painel.") }
            .onChange(of:phase) { p in
                UIApplication.shared.isIdleTimerDisabled = p == .active
                if p == .background { studio.command(Command(action:"stop")) }
            }
        }
    }
}
