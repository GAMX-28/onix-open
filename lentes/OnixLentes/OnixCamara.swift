// La cámara de los lentes, solo cuando la pides («¿qué estoy viendo?»): prende el video, toma una foto y lo apaga
// otra vez (así no se gasta la batería de los lentes).
//
// OJO: escrito con la documentación del Wearables Device Access Toolkit (MWDATCore / MWDATCamera). Si al compilar
// algún nombre no coincide con la versión del SDK, el ejemplo oficial CameraAccess del repo tiene el bueno.
import Foundation
import MWDATCamera
import MWDATCore

@MainActor
final class OnixCamara: ObservableObject {
    @Published var aviso = ""
    private var sesion: DeviceSession?

    /// Registro con la app Meta AI (una vez): te manda a Meta AI a confirmar y regresa.
    func registrar() {
        do {
            try Wearables.shared.startRegistration()
        } catch {
            aviso = "No pude conectar los lentes: \(error.localizedDescription)"
        }
    }

    func permisoCamara() async -> Bool {
        do {
            var estado = try await Wearables.shared.checkPermissionStatus(.camera)
            if estado != .granted { estado = try await Wearables.shared.requestPermission(.camera) }
            return estado == .granted
        } catch {
            aviso = "Sin permiso de cámara: \(error.localizedDescription)"
            return false
        }
    }

    private func sesionLista() async throws -> DeviceSession {
        if let s = sesion { return s }
        let s = try Wearables.shared.createSession(deviceSelector: AutoDeviceSelector(wearables: Wearables.shared))
        try s.start()
        for await e in s.stateStream() where e == .started { break }
        sesion = s
        return s
    }

    /// Una foto JPEG de lo que estás viendo, o nil si no se pudo.
    func foto() async -> Data? {
        guard await permisoCamara() else { return nil }
        let s: DeviceSession
        do {
            s = try await sesionLista()
        } catch {
            aviso = "No pude usar la cámara: \(error.localizedDescription)"
            sesion = nil
            return nil
        }
        let config = StreamConfiguration(videoCodec: VideoCodec.raw, resolution: StreamingResolution.high, frameRate: 15)
        guard let camara = try? s.addCamera(config: config) else {
            aviso = "No encontré la cámara de los lentes"
            return nil
        }
        let stream = camara.stream
        let espera = EsperaFoto()
        return await withCheckedContinuation { (c: CheckedContinuation<Data?, Never>) in
            espera.continuacion = c
            espera.alTerminar = { stream.stop() }
            espera.token = stream.photoDataPublisher.listen { foto in
                let datos = foto.data
                Task { @MainActor in espera.fin(datos) }
            }
            stream.start()
            Task { @MainActor in
                try? await Task.sleep(for: .milliseconds(900))    // que la cámara agarre luz
                stream.capturePhoto(format: .jpeg)
                try? await Task.sleep(for: .seconds(8))
                espera.fin(nil)                                   // no llegó: se rinde
            }
        }
    }
}

/// Espera la foto una sola vez (lo que llegue primero: la foto o el tiempo límite).
@MainActor
private final class EsperaFoto {
    var continuacion: CheckedContinuation<Data?, Never>?
    var token: Any?
    var alTerminar: (() -> Void)?

    func fin(_ datos: Data?) {
        guard let c = continuacion else { return }
        continuacion = nil
        alTerminar?()
        token = nil
        c.resume(returning: datos)
    }
}
