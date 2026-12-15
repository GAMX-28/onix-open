// La pantalla de Ónix en la app de los lentes: entrar a tu Ónix, conectar los lentes, mantener para hablar,
// manos libres y «¿qué estoy viendo?».
import Combine
import SwiftUI

@MainActor
final class OnixFlujo: ObservableObject {
    let cliente = OnixCliente()
    let voz = OnixVoz()
    let camara = OnixCamara()
    @Published var respuesta = ""

    // «¿qué estoy viendo?», «lee esto», «qué dice aquí»: va con foto
    private let conFoto = try! Regex(#"(?i)\b(qu[eé]\s+(es\s+esto|estoy\s+viendo|ves|dice|tengo\s+enfrente)|l[eé]e(me)?\s+(esto|eso|lo\s+que)|mira\s+(esto|eso)|describe|traduce\s+(esto|eso|lo\s+que)|toma(me)?\s+(una\s+)?foto)\b"#)

    private var avisos = Set<AnyCancellable>()

    init() {
        // que la pantalla se actualice cuando cambia cualquiera de las tres piezas
        for cambio in [cliente.objectWillChange.eraseToAnyPublisher(), voz.objectWillChange.eraseToAnyPublisher(),
                       camara.objectWillChange.eraseToAnyPublisher()] {
            cambio.receive(on: RunLoop.main).sink { [weak self] _ in self?.objectWillChange.send() }.store(in: &avisos)
        }
        voz.alOrdenar = { [weak self] orden in
            guard let self else { return "" }
            return await self.ordenar(orden)
        }
    }

    func ordenar(_ orden: String) async -> String {
        do {
            if orden.contains(conFoto), let jpeg = await camara.foto() {
                respuesta = "Viendo…"
                let r = try await cliente.foto(jpeg, pregunta: orden)
                respuesta = r
                return r
            }
            let r = try await cliente.preguntar(orden)
            respuesta = r
            return r
        } catch {
            respuesta = error.localizedDescription
            return error.localizedDescription
        }
    }
}

struct OnixPanel: View {
    @StateObject private var f = OnixFlujo()
    @State private var clave = ""
    @State private var entrando = false
    @State private var error = ""
    @State private var manteniendo = false

    var body: some View {
        VStack(spacing: 20) {
            if !f.cliente.conectado {
                entrar
            } else {
                principal
            }
        }
        .padding(24)
        .task { _ = await f.cliente.revisar(); _ = await f.voz.pedirPermisos() }
    }

    private var entrar: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Conecta tus lentes con Ónix").font(.title2.weight(.semibold))
            Text("La misma contraseña de tu app de Ónix. Necesitas Tailscale prendido en el iPhone.")
                .font(.subheadline).foregroundStyle(.secondary)
            TextField("Dirección de tu Ónix", text: Binding(get: { f.cliente.direccion }, set: { f.cliente.direccion = $0 }))
                .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                .textFieldStyle(.roundedBorder)
            SecureField("Contraseña de tu app", text: $clave).textFieldStyle(.roundedBorder)
            if !error.isEmpty { Text(error).foregroundStyle(.red).font(.footnote) }
            Button(entrando ? "Entrando…" : "Entrar") {
                entrando = true
                Task {
                    do { try await f.cliente.entrar(clave: clave); clave = ""; error = "" }
                    catch { self.error = error.localizedDescription }
                    entrando = false
                }
            }
            .buttonStyle(.borderedProminent).disabled(clave.isEmpty || entrando)
        }
    }

    private var estadoTexto: String {
        switch f.voz.estado {
        case .quieto: return f.voz.manosLibres ? "Di «Ónix…»" : "Mantén el botón y habla"
        case .escuchando: return "Te escucho…"
        case .pensando: return "Pensando…"
        case .hablando: return "Hablando…"
        }
    }

    private var principal: some View {
        VStack(spacing: 18) {
            Text(estadoTexto).font(.headline)
            if !f.voz.oido.isEmpty { Text("«\(f.voz.oido)»").font(.body).multilineTextAlignment(.center) }
            if !f.respuesta.isEmpty {
                Text(f.respuesta).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center).lineLimit(8)
            }
            Spacer()
            Circle()
                .fill(manteniendo ? Color.purple : Color.primary)
                .frame(width: 150, height: 150)
                .overlay(Text(manteniendo ? "Suelta para mandar" : "Mantén para hablar")
                    .font(.subheadline.weight(.semibold)).foregroundStyle(Color(.systemBackground)).multilineTextAlignment(.center).padding())
                .gesture(DragGesture(minimumDistance: 0)
                    .onChanged { _ in if !manteniendo { manteniendo = true; f.voz.empezarAMantener() } }
                    .onEnded { _ in manteniendo = false; f.voz.soltar() })
            Toggle("Manos libres (di «Ónix…»)", isOn: Binding(get: { f.voz.manosLibres }, set: { f.voz.manosLibres = $0 }))
            HStack {
                Button("¿Qué estoy viendo?") { Task { let r = await f.ordenar("¿Qué estoy viendo?"); await f.voz.decir(r) } }
                Spacer()
                Button("Conectar lentes") { f.camara.registrar() }
            }
            ForEach([f.voz.aviso, f.camara.aviso].filter { !$0.isEmpty }, id: \.self) { Text($0).font(.footnote).foregroundStyle(.orange) }
        }
    }
}
