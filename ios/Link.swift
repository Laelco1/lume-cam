import Foundation
import Network
import CryptoKit
import Security

struct Command: Codable {
    let action: String
    var lens: String?
    var format: String?
    var portrait: Bool?
    var iso, shutter, kelvin, focus, speed: Float?
    var text: String?
}

final class Pin: NSObject, URLSessionDelegate {
    let digest: String
    init(_ digest: String) { self.digest = digest }
    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              let trust = challenge.protectionSpace.serverTrust,
              let chain = SecTrustCopyCertificateChain(trust) as? [SecCertificate],
              let leaf = chain.first,
              SHA256.hash(data: SecCertificateCopyData(leaf) as Data).map({ String(format:"%02x",$0) }).joined() == digest
        else { completionHandler(.cancelAuthenticationChallenge,nil); return }
        completionHandler(.useCredential,URLCredential(trust:trust))
    }
}

final class Link {
    let q = DispatchQueue(label:"lume.link")
    var onCommand: (Command)->Void = { _ in }
    var status: (String)->Void = { _ in }
    var listener: NWListener?
    var usb: NWConnection?
    var session: URLSession?
    var wifi: URLSessionWebSocketTask?
    var pending = 0
    var generation = 0
    var message = "Câmera pronta"
    var congestedUntil = 0.0
    func videoBudget() -> (canSend: Bool, reduced: Bool) {
        q.sync {
            let now = ProcessInfo.processInfo.systemUptime
            if pending >= 3 { congestedUntil = now + 8 }
            return ((usb != nil || wifi != nil) && pending < 3, now < congestedUntil)
        }
    }
    func close() {
        generation += 1
        pending = 0
        usb?.cancel(); usb = nil
        listener?.cancel(); listener = nil
        wifi?.cancel(with:.goingAway,reason:nil); wifi = nil
        session?.invalidateAndCancel(); session = nil
        status("Desconectado")
    }
    func startUSB() {
        q.async { [self] in
            close()
            let tcp = NWProtocolTCP.Options()
            tcp.noDelay = true
            let params = NWParameters(tls:nil,tcp:tcp)
            params.requiredLocalEndpoint = .hostPort(host:"127.0.0.1",port:8844)
            do {
                let l = try NWListener(using:params)
                listener = l
                l.stateUpdateHandler = { [weak self] state in
                    if case .failed(let e) = state { self?.status(e.localizedDescription) }
                }
                l.newConnectionHandler = { [weak self, weak l] c in
                    guard let self, let l, self.listener === l, self.usb == nil else { c.cancel(); return }
                    self.usb = c
                    c.stateUpdateHandler = { [weak self, weak c] state in
                        guard let self, let c, self.usb === c else { return }
                        switch state {
                        case .ready:
                            self.status("USB conectado")
                            self.sendInfo(self.message)
                            self.read(c,4,true)
                        case .failed, .cancelled: self.disconnected(c)
                        default: break
                        }
                    }
                    c.start(queue:self.q)
                }
                l.start(queue:q)
                status("Aguardando PC via USB")
            } catch { status(error.localizedDescription) }
        }
    }
    func disconnected(_ c:NWConnection) {
        guard usb === c else { return }
        generation += 1
        pending = 0
        usb = nil; c.cancel(); status("USB desconectado · aguardando PC")
    }
    func read(_ c:NWConnection,_ n:Int,_ header:Bool) {
        c.receive(minimumIncompleteLength:n,maximumLength:n) { [weak self] data,_,_,_ in
            guard let self, self.usb === c else { return }
            guard let data, data.count == n else { self.disconnected(c); return }
            if header {
                let size = data.reduce(0){ $0*256 + Int($1) }
                guard (1...12000).contains(size) else { self.disconnected(c); return }
                self.read(c,size,false)
            } else {
                self.decode(data)
                self.read(c,4,true)
            }
        }
    }
    static func isLocal(_ ip:IPv4Address) -> Bool {
        let b = Array(ip.rawValue)
        return b[0] == 10 || (b[0] == 172 && (16...31).contains(b[1])) ||
               (b[0] == 192 && b[1] == 168)
    }
    func connect(_ url:URL) {
        guard url.scheme == "lumecommunity", let host = url.host, url.port == 8842,
              let address = IPv4Address(host), Self.isLocal(address),
              let items = URLComponents(url:url,resolvingAgainstBaseURL:false)?.queryItems,
              let pin = items.first(where:{$0.name=="pin"})?.value, pin.count == 64,
              let key = items.first(where:{$0.name=="key"})?.value, key.count == 32, key.utf8.allSatisfy({ $0 < 128 }),
              key.allSatisfy({ $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" }),
              let endpoint = URL(string:"wss://\(host):8842/native") else { return }
        q.async { [self] in
            close()
            let s = URLSession(configuration:.ephemeral,delegate:Pin(pin),delegateQueue:nil)
            session = s
            var req = URLRequest(url:endpoint)
            req.setValue("Bearer "+key,forHTTPHeaderField:"Authorization")
            let w = s.webSocketTask(with:req)
            wifi = w; w.resume(); status("Conectando Wi-Fi…")
            receive(w); sendInfo(message)
        }
    }
    func receive(_ w:URLSessionWebSocketTask) {
        w.receive { [weak self] result in
            guard let self else { return }
            self.q.async {
                guard self.wifi === w else { return }
                switch result {
                case .success(.data(let data)): self.decode(data); self.receive(w)
                default: self.close(); self.status("Falha Wi-Fi. Leia o QR novamente.")
                }
            }
        }
    }
    func decode(_ data:Data) {
        if let cmd = try? JSONDecoder().decode(Command.self,from:data) { onCommand(cmd) }
    }
    func sendInfo(_ s:String) {
        q.async { [self] in message = s; write(Data([0])+Data(s.utf8)) }
    }
    func write(_ packet:Data) {
        guard usb != nil || wifi != nil else { return }
        if pending > 12 {
            if let usb { disconnected(usb) }
            else { close(); status("Rede lenta. Reduza o formato e reconecte.") }
            return
        }
        pending += 1
        let epoch = generation
        let done: (Error?)->Void = { [weak self] error in
            guard let self else { return }
            self.q.async {
                guard self.generation == epoch else { return }
                self.pending -= 1
                if error != nil {
                    if let usb = self.usb { self.disconnected(usb) }
                    else { self.close(); self.status("Conexão interrompida") }
                }
                else if self.wifi != nil && self.pending == 0 { self.status("Wi-Fi conectado") }
            }
        }
        if let usb {
            var n = UInt32(packet.count).bigEndian
            usb.send(content:Data(bytes:&n,count:4)+packet,completion:.contentProcessed { done($0) })
        } else { wifi?.send(.data(packet),completionHandler:done) }
    }
}
