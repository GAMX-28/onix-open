// Habla con tu Ónix (el mismo servidor de la app del cel): entra con la contraseña de la app una vez y luego
// le manda lo que dices y las fotos de los lentes. Funciona con tu PC prendida o apagada (la nube se encarga).
import Foundation

@MainActor
final class OnixCliente: ObservableObject {
    @Published var conectado = false
    @Published var direccion: String {
        didSet { UserDefaults.standard.set(direccion, forKey: "onix.direccion") }
    }

    private let sesion: URLSession

    init() {
        direccion = UserDefaults.standard.string(forKey: "onix.direccion") ?? "http://100.64.0.10:8780"
        let c = URLSessionConfiguration.default
        c.httpCookieStorage = .shared            // la galleta de la app dura 180 días y sobrevive a cerrar la app
        c.httpShouldSetCookies = true
        c.timeoutIntervalForRequest = 75
        sesion = URLSession(configuration: c)
    }

    enum Falla: LocalizedError {
        case contrasena, sinRespuesta(Int), direccion
        var errorDescription: String? {
            switch self {
            case .contrasena: return "Esa no es la contraseña de tu app."
            case .sinRespuesta(let c): return "Ónix no contestó bien (\(c)). ¿Está prendido Tailscale?"
            case .direccion: return "Revisa la dirección de Ónix."
            }
        }
    }

    private func url(_ ruta: String) throws -> URL {
        guard let u = URL(string: direccion.trimmingCharacters(in: .whitespaces).trimmingCharacters(in: CharacterSet(charactersIn: "/")) + ruta)
        else { throw Falla.direccion }
        return u
    }

    /// Entra con la contraseña de tu app de Ónix. Solo se guarda la galleta, nunca la contraseña.
    func entrar(clave: String) async throws {
        var r = URLRequest(url: try url("/entrar"))
        r.httpMethod = "POST"
        r.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        var permitidos = CharacterSet.alphanumerics
        permitidos.insert(charactersIn: "-._~")
        r.httpBody = ("clave=" + (clave.addingPercentEncoding(withAllowedCharacters: permitidos) ?? "")).data(using: .utf8)
        let (_, resp) = try await sesion.data(for: r)
        let codigo = (resp as? HTTPURLResponse)?.statusCode ?? 0
        if codigo == 401 { throw Falla.contrasena }
        guard codigo < 400 else { throw Falla.sinRespuesta(codigo) }
        conectado = await revisar()
        if !conectado { throw Falla.contrasena }
    }

    /// ¿Ya hay sesión? (pregunta algo que solo contesta con la galleta puesta)
    func revisar() async -> Bool {
        guard let u = try? url("/app/conector") else { return false }
        var r = URLRequest(url: u)
        r.setValue("1", forHTTPHeaderField: "X-Onix")
        guard let (_, resp) = try? await sesion.data(for: r), let h = resp as? HTTPURLResponse else { return false }
        let ok = h.statusCode == 200 && (h.value(forHTTPHeaderField: "Content-Type") ?? "").contains("json")
        conectado = ok
        return ok
    }

    /// Lo que le dijiste: regresa lo que contestó Ónix (para decirlo en los lentes).
    func preguntar(_ texto: String) async throws -> String {
        var r = URLRequest(url: try url("/app/orden"))
        r.httpMethod = "POST"
        r.setValue("1", forHTTPHeaderField: "X-Onix")
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        r.httpBody = try JSONSerialization.data(withJSONObject: ["texto": texto, "desde": "lentes"])
        return try await mandar(r)
    }

    /// Una foto de los lentes con lo que preguntaste («¿qué estoy viendo?», «léelo»).
    func foto(_ jpeg: Data, pregunta: String) async throws -> String {
        var c = URLComponents(url: try url("/app/archivo"), resolvingAgainstBaseURL: false)!
        let f = DateFormatter()
        f.dateFormat = "yyyy-MM-dd HH.mm.ss"
        c.queryItems = [URLQueryItem(name: "nombre", value: "Lentes \(f.string(from: Date())).jpg"),
                        URLQueryItem(name: "nota", value: pregunta)]
        var r = URLRequest(url: c.url!)
        r.httpMethod = "POST"
        r.setValue("1", forHTTPHeaderField: "X-Onix")
        r.setValue("image/jpeg", forHTTPHeaderField: "Content-Type")
        r.httpBody = jpeg
        r.timeoutInterval = 120
        return try await mandar(r)
    }

    private func mandar(_ r: URLRequest) async throws -> String {
        let (datos, resp) = try await sesion.data(for: r)
        let codigo = (resp as? HTTPURLResponse)?.statusCode ?? 0
        if codigo == 401 { conectado = false; throw Falla.contrasena }
        guard codigo < 400 else { throw Falla.sinRespuesta(codigo) }
        let texto = String(decoding: datos, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        // la app a veces recibe {"texto": "..."}; normalmente es texto plano
        if texto.hasPrefix("{"), let j = try? JSONSerialization.jsonObject(with: datos) as? [String: Any],
           let t = (j["texto"] ?? j["error"]) as? String {
            return t
        }
        return texto.isEmpty ? "Listo." : texto
    }
}
