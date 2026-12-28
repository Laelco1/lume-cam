import AVFoundation
import VideoToolbox

final class Encoder {
    let link: Link
    var session: VTCompressionSession?
    var fps = 30
    private var lastRate = 0
    init(_ link:Link) { self.link = link }
    func reset() {
        if let session {
            VTCompressionSessionCompleteFrames(session,untilPresentationTimeStamp:.invalid)
            VTCompressionSessionInvalidate(session)
        }
        session = nil
    }
    func encode(_ image:CVPixelBuffer,_ time:CMTime) {
        // Skip before encoding so no decoder reference frame is lost.
        let budget = link.videoBudget()
        guard budget.canSend else { return }
        let w = CVPixelBufferGetWidth(image), h = CVPixelBufferGetHeight(image)
        let normal = max(w,h)>2000 ? 34000000 : 14000000
        let rate = normal * (fps == 60 ? 3 : 2) / (budget.reduced ? 4 : 2)
        if session == nil {
            let result = VTCompressionSessionCreate(allocator:nil,width:Int32(w),height:Int32(h),
                codecType:kCMVideoCodecType_H264,encoderSpecification:nil,imageBufferAttributes:nil,
                compressedDataAllocator:nil,outputCallback:nil,refcon:nil,compressionSessionOut:&session)
            guard result == noErr, let session else { link.sendInfo("Erro H.264 \(result)"); return }
            lastRate = rate
            let options: [CFString:Any] = [
                kVTCompressionPropertyKey_RealTime:true,
                kVTCompressionPropertyKey_AllowFrameReordering:false,
                kVTCompressionPropertyKey_ProfileLevel:kVTProfileLevel_H264_High_AutoLevel,
                kVTCompressionPropertyKey_MaxKeyFrameInterval:fps,
                kVTCompressionPropertyKey_ExpectedFrameRate:fps,
                kVTCompressionPropertyKey_AverageBitRate:rate]
            for (key,value) in options {
                if VTSessionSetProperty(session,key:key,value:value as CFTypeRef) != noErr {
                    link.sendInfo("Opção do codificador indisponível: \(key)")
                }
            }
            VTCompressionSessionPrepareToEncodeFrames(session)
        }
        guard let session else { return }
        if lastRate != rate && VTSessionSetProperty(session,key:kVTCompressionPropertyKey_AverageBitRate,value:NSNumber(value:rate)) == noErr {
            lastRate = rate
        }
        let result = VTCompressionSessionEncodeFrame(session,imageBuffer:image,presentationTimeStamp:time,
            duration:CMTime(value:1,timescale:Int32(fps)),frameProperties:nil,infoFlagsOut:nil) {
            [link, fps] status,_,sample in
            guard status == noErr, let sample, let packet = Self.annexB(sample,fps) else { return }
            link.q.async { link.write(packet) }
        }
        if result != noErr { reset(); link.sendInfo("Falha de codificação \(result)") }
    }
    static func annexB(_ sample:CMSampleBuffer,_ fps:Int)->Data? {
        guard let format = CMSampleBufferGetFormatDescription(sample),
              let buffer = CMSampleBufferGetDataBuffer(sample) else { return nil }
        var out = Data([UInt8(fps)])
        let prefix = Data([0,0,0,1])
        var length:Int32 = 0, count = 0
        guard CMVideoFormatDescriptionGetH264ParameterSetAtIndex(format,parameterSetIndex:0,
            parameterSetPointerOut:nil,parameterSetSizeOut:nil,parameterSetCountOut:&count,nalUnitHeaderLengthOut:&length) == 0,
              length == 4 else { return nil }
        let n = CMBlockBufferGetDataLength(buffer)
        var data = Data(count:n)
        guard data.withUnsafeMutableBytes({ raw in
            CMBlockBufferCopyDataBytes(buffer,atOffset:0,dataLength:n,destination:raw.baseAddress!)
        }) == 0 else { return nil }
        var offset = 0
        while offset+4 <= n {
            let size = data[offset..<(offset+4)].reduce(0){ $0*256+Int($1) }
            offset += 4
            guard size>0, offset+size<=n else { return nil }
            if data[offset] & 31 == 5 {
                for index in 0..<count {
                    var ptr:UnsafePointer<UInt8>?
                    var bytes = 0
                    guard CMVideoFormatDescriptionGetH264ParameterSetAtIndex(format,parameterSetIndex:index,
                        parameterSetPointerOut:&ptr,parameterSetSizeOut:&bytes,parameterSetCountOut:nil,
                        nalUnitHeaderLengthOut:nil) == 0, let ptr else { return nil }
                    out.append(prefix); out.append(ptr,count:bytes)
                }
            }
            out.append(prefix); out.append(data[offset..<(offset+size)])
            offset += size
        }
        return out
    }
}

final class Recorder {
    var writer:AVAssetWriter?
    var input:AVAssetWriterInput?
    var active = false
    var notify:(String)->Void = { _ in }
    func append(_ sample:CMSampleBuffer,_ image:CVPixelBuffer) {
        guard active else { return }
        if writer == nil {
            let url = FileManager.default.urls(for:.documentDirectory,in:.userDomainMask)[0]
                .appendingPathComponent("Lume-\(UUID().uuidString).mov")
            do {
                let w = try AVAssetWriter(outputURL:url,fileType:.mov)
                let width = CVPixelBufferGetWidth(image),height = CVPixelBufferGetHeight(image)
                let i = AVAssetWriterInput(mediaType:.video,outputSettings:[
                    AVVideoCodecKey:AVVideoCodecType.hevc,AVVideoWidthKey:width,AVVideoHeightKey:height,
                    AVVideoCompressionPropertiesKey:[AVVideoAverageBitRateKey:max(width,height)>2000 ? 80000000 : 32000000]])
                i.expectsMediaDataInRealTime = true
                guard w.canAdd(i) else { active = false; notify("HEVC indisponível"); return }
                w.add(i)
                guard w.startWriting() else { active = false; notify("Não foi possível gravar"); return }
                w.startSession(atSourceTime:CMSampleBufferGetPresentationTimeStamp(sample))
                writer = w; input = i; notify("● Gravando no iPhone")
            } catch { active = false; notify(error.localizedDescription); return }
        }
        if let input, input.isReadyForMoreMediaData, !input.append(sample) {
            notify(writer?.error?.localizedDescription ?? "Falha de gravação")
            writer?.cancelWriting(); writer = nil; self.input = nil; active = false
        }
    }
    func finish() {
        active = false
        guard let w = writer else { return }
        input?.markAsFinished()
        writer = nil; input = nil
        w.finishWriting { [notify] in
            notify(w.status == .completed ? "Salvo em Arquivos › Lume" : "Erro ao salvar MOV")
        }
    }
}
