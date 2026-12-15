// El oído y la voz de Ónix en tus lentes: el micrófono de los lentes (Bluetooth HFP), el reconocimiento de voz del
// iPhone (en el teléfono mismo, sin gastar nada) y la voz del iPhone saliendo por las bocinas de los lentes.
//
// Dos formas:
//  - Mantener para hablar: todo lo que digas mientras mantienes el botón es la orden.
//  - Manos libres: escucha siempre y solo te hace caso cuando dices «Ónix …». Justo después de contestarte, 6 s
//    sin tener que repetir su nombre (para «sí», «el segundo», «mándamelo»).
import AVFoundation
import Speech

@MainActor
final class OnixVoz: NSObject, ObservableObject {
    enum Estado: Equatable { case quieto, escuchando, pensando, hablando }

    @Published var estado: Estado = .quieto
    @Published var oido = ""                       // lo que va oyendo, para enseñarlo en pantalla
    @Published var manosLibres = false {
        didSet { manosLibres ? escucharSiempre() : detener() }
    }
    @Published var aviso = ""

    /// Lo que se hace con la orden ya completa (la manda a Ónix y regresa lo que hay que decir).
    var alOrdenar: ((String) async -> String)?

    private let motor = AVAudioEngine()
    private let reconocedor = SFSpeechRecognizer(locale: Locale(identifier: "es-MX"))
    private var peticion: SFSpeechAudioBufferRecognitionRequest?
    private var tarea: SFSpeechRecognitionTask?
    private let sintetizador = AVSpeechSynthesizer()
    private var terminoDeHablar: CheckedContinuation<Void, Never>?
    private var reloj: Task<Void, Never>?
    private var reinicio: Task<Void, Never>?
    private var empujando = false                 // mantener para hablar
    private var seguimientoHasta = Date.distantPast
    private var ocupado = false

    override init() {
        super.init()
        sintetizador.delegate = self
    }

    // MARK: permisos y audio
    func pedirPermisos() async -> Bool {
        let habla = await withCheckedContinuation { (c: CheckedContinuation<Bool, Never>) in
            SFSpeechRecognizer.requestAuthorization { c.resume(returning: $0 == .authorized) }
        }
        let micro = await AVAudioApplication.requestRecordPermission()
        if !(habla && micro) { aviso = "Dale permiso de micrófono y de reconocimiento de voz en Ajustes del iPhone." }
        return habla && micro
    }

    private func prepararAudio() throws {
        let s = AVAudioSession.sharedInstance()
        // Bluetooth «manos libres» (HFP): micrófono y bocinas de los lentes. voiceChat cancela el eco de su propia voz.
        try s.setCategory(.playAndRecord, mode: .voiceChat, options: [.allowBluetooth, .duckOthers])
        try s.setActive(true, options: .notifyOthersOnDeactivation)
        if let lentes = s.availableInputs?.first(where: { $0.portType == .bluetoothHFP }) {
            try? s.setPreferredInput(lentes)
        } else {
            aviso = "No veo el micrófono de tus lentes; estoy usando el del iPhone."
        }
    }

    // MARK: escuchar
    func empezarAMantener() {
        empujando = true
        escuchar()
    }

    func soltar() {
        empujando = false
        terminarOrden()
    }

    private func escucharSiempre() {
        guard manosLibres, !ocupado else { return }
        escuchar()
    }

    private func escuchar() {
        detenerReconocimiento()
        sintetizador.stopSpeaking(at: .immediate)
        guard let reconocedor, reconocedor.isAvailable else { aviso = "El reconocimiento de voz no está disponible."; return }
        do { try prepararAudio() } catch { aviso = "No pude abrir el micrófono: \(error.localizedDescription)"; return }
        let p = SFSpeechAudioBufferRecognitionRequest()
        p.shouldReportPartialResults = true
        p.addsPunctuation = true
        if reconocedor.supportsOnDeviceRecognition { p.requiresOnDeviceRecognition = true }
        peticion = p
        Self.ponerToma(en: motor.inputNode, peticion: p)
        motor.prepare()
        do { try motor.start() } catch { aviso = "No pude escuchar: \(error.localizedDescription)"; return }
        tarea = Self.reconocer(con: reconocedor, peticion: p, dueno: self)
        estado = .escuchando
        oido = ""
        // el reconocimiento se cansa después de un rato: en manos libres se reinicia cada 50 s si no hay orden
        reinicio?.cancel()
        reinicio = Task { [weak self] in
            try? await Task.sleep(for: .seconds(50))
            guard let self, !Task.isCancelled, self.manosLibres, !self.empujando, !self.ocupado else { return }
            self.escuchar()
        }
    }

    // fuera del actor: el micrófono llama desde su propio hilo
    nonisolated private static func ponerToma(en entrada: AVAudioInputNode, peticion: SFSpeechAudioBufferRecognitionRequest) {
        entrada.removeTap(onBus: 0)
        let formato = entrada.outputFormat(forBus: 0)
        entrada.installTap(onBus: 0, bufferSize: 1024, format: formato) { buffer, _ in
            peticion.append(buffer)
        }
    }

    nonisolated private static func reconocer(con r: SFSpeechRecognizer, peticion: SFSpeechAudioBufferRecognitionRequest,
                                              dueno: OnixVoz) -> SFSpeechRecognitionTask {
        r.recognitionTask(with: peticion) { resultado, error in
            let texto = resultado?.bestTranscription.formattedString
            let final = resultado?.isFinal ?? false
            let fallo = error != nil
            Task { @MainActor in dueno.oyo(texto, final: final, fallo: fallo) }
        }
    }

    private func oyo(_ texto: String?, final: Bool, fallo: Bool) {
        if let texto, !texto.isEmpty {
            oido = texto
            // sin oír nada nuevo por un ratito, la orden ya terminó
            reloj?.cancel()
            reloj = Task { [weak self] in
                try? await Task.sleep(for: .milliseconds(self?.empujando == true ? 2500 : 1300))
                guard let self, !Task.isCancelled else { return }
                if !self.empujando { self.terminarOrden() }
            }
        }
        if (final || fallo) && !empujando && !ocupado && manosLibres && oido.isEmpty {
            escucharSiempre()          // se cortó sin oír nada: a seguir escuchando
        }
    }

    /// De lo que oyó, la orden: en manos libres lo que va después de «Ónix» (o todo, si está en el ratito de seguimiento).
    private func ordenDe(_ texto: String) -> String? {
        if empujando || Date() < seguimientoHasta { return texto }
        let plano = texto.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "es_MX"))
        guard let r = plano.range(of: #"\b(onix|onyx|oni[xs]|ionix|honix)\b[,.!]?"#, options: [.regularExpression, .backwards])
        else { return nil }
        let desde = plano.distance(from: plano.startIndex, to: r.upperBound)
        let resto = String(texto.dropFirst(desde)).trimmingCharacters(in: .whitespacesAndNewlines.union(.punctuationCharacters))
        return resto
    }

    private func terminarOrden() {
        reloj?.cancel()
        let texto = oido.trimmingCharacters(in: .whitespacesAndNewlines)
        detenerReconocimiento()
        guard !texto.isEmpty, let orden = ordenDe(texto) else {
            estado = .quieto
            escucharSiempre()
            return
        }
        if orden.isEmpty {                         // dijo nada más «Ónix»
            Task { await decir("Dime"); seguimientoHasta = Date().addingTimeInterval(6); escucharSiempre() }
            return
        }
        ocupado = true
        estado = .pensando
        Task {
            let respuesta = await alOrdenar?(orden) ?? "No estoy conectado a Ónix."
            await decir(respuesta)
            ocupado = false
            seguimientoHasta = Date().addingTimeInterval(6)
            estado = .quieto
            escucharSiempre()
        }
    }

    private func detenerReconocimiento() {
        if motor.isRunning { motor.stop() }
        motor.inputNode.removeTap(onBus: 0)
        peticion?.endAudio()
        tarea?.cancel()
        peticion = nil
        tarea = nil
    }

    func detener() {
        reinicio?.cancel()
        reloj?.cancel()
        detenerReconocimiento()
        sintetizador.stopSpeaking(at: .immediate)
        estado = .quieto
    }

    // MARK: hablar
    /// Lo dice por las bocinas de los lentes y espera a que termine.
    func decir(_ texto: String) async {
        let limpio = texto.replacingOccurrences(of: #"[*_#`>\[\]]"#, with: "", options: .regularExpression)
            .replacingOccurrences(of: #"https?://\S+"#, with: "el link", options: .regularExpression)
        guard !limpio.isEmpty else { return }
        try? prepararAudio()
        estado = .hablando
        let u = AVSpeechUtterance(string: limpio)
        u.voice = AVSpeechSynthesisVoice(language: "es-MX")
        u.rate = AVSpeechUtteranceDefaultSpeechRate * 1.05
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in
            terminoDeHablar = c
            sintetizador.speak(u)
        }
        estado = .quieto
    }

    fileprivate func acaboDeHablar() {
        terminoDeHablar?.resume()
        terminoDeHablar = nil
    }
}

extension OnixVoz: AVSpeechSynthesizerDelegate {
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) {
        Task { @MainActor in self.acaboDeHablar() }
    }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didCancel u: AVSpeechUtterance) {
        Task { @MainActor in self.acaboDeHablar() }
    }
}
